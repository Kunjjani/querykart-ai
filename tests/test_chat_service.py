import unittest
from unittest.mock import patch
from types import SimpleNamespace
from conversation.memory import ConversationMemory
from services.chat_service import process_question
from llm.rate_limiter import LocalQuotaExceeded
from llm.sql_generator import RAGContextError


class TestChatService(unittest.TestCase):
    def setUp(self):
        self.memory = ConversationMemory()
        for name in ("generate_sql", "validate_sql", "execute_sql"):
            p = patch("services.chat_service." + name)
            setattr(self, name, p.start()); self.addCleanup(p.stop)
        self.generate_sql.return_value = {"sql":"SELECT 1", "total_tokens":130}
        self.validate_sql.return_value = (True, "ok")
        self.execute_sql.return_value = dict(data=[], row_count=1, truncated=False,
                                             execution_time=0.01, executed_sql="SELECT 1")

    def ask(self, question="Show orders", **kwargs):
        return process_question(question, self.memory, **kwargs)

    def test_success(self):
        r = self.ask(); self.assertEqual(r["status"], "SUCCESS")
        self.assertEqual(len(self.memory), 1); self.assertEqual(r["total_tokens"], 130)
        self.validate_sql.assert_called_once_with("SELECT 1")
        self.execute_sql.assert_called_once_with("SELECT 1")

    def test_followup(self):
        self.ask("Show sales in 2018"); r = self.ask("What about 2017?")
        self.assertEqual(r["memory_turns_used"], 1)
        self.assertIn("Show sales in 2018", self.generate_sql.call_args.kwargs["conversation_context"])
        self.assertEqual(self.generate_sql.call_count, 2)

    def test_memory_disabled(self):
        self.ask(); self.ask(use_memory=False, use_rag=False)
        self.assertEqual(len(self.memory), 1)
        self.assertEqual(self.generate_sql.call_args.kwargs["conversation_context"], "")
        self.assertFalse(self.generate_sql.call_args.kwargs["use_rag"])

    def test_unsupported(self):
        self.generate_sql.return_value = {"sql":"UNSUPPORTED_QUESTION"}
        self.assertEqual(self.ask()["status"], "UNSUPPORTED")
        self.validate_sql.assert_not_called(); self.execute_sql.assert_not_called()
        self.assertEqual(len(self.memory), 0)

    def test_unsafe(self):
        self.validate_sql.return_value = (False, "blocked")
        self.assertEqual(self.ask()["status"], "VALIDATION_ERROR")
        self.execute_sql.assert_not_called(); self.assertEqual(len(self.memory), 0)

    def test_execution_error(self):
        self.execute_sql.side_effect = RuntimeError()
        self.assertEqual(self.ask()["status"], "EXECUTION_ERROR")
        self.assertEqual(len(self.memory), 0)

    def test_quota(self):
        self.generate_sql.side_effect = LocalQuotaExceeded()
        self.assertEqual(self.ask()["status"], "RATE_LIMIT")
        self.execute_sql.assert_not_called(); self.assertEqual(len(self.memory), 0)

    def test_api_unavailable(self):
        error = RuntimeError(); error.code = 503
        self.generate_sql.side_effect = error
        self.assertEqual(self.ask()["status"], "API_UNAVAILABLE")
        self.assertEqual(len(self.memory), 0)

    def test_rag_error(self):
        self.generate_sql.side_effect = RAGContextError()
        self.assertEqual(self.ask()["status"], "RAG_ERROR")
        self.execute_sql.assert_not_called()

    def test_zero_rows(self):
        self.execute_sql.return_value["row_count"] = 0
        self.assertEqual(self.ask()["status"], "SUCCESS")
        self.assertEqual(self.memory.get_latest_turn()["row_count"], 0)

    def test_truncation(self):
        self.execute_sql.return_value.update(truncated=True, executed_sql="SELECT 1 LIMIT 1000")
        self.assertTrue(self.ask()["truncated"])
        self.assertEqual(self.memory.get_latest_turn()["sql"], "SELECT 1")

    def test_empty_question(self):
        self.assertEqual(self.ask("")["status"], "INVALID_QUESTION")
        self.generate_sql.assert_not_called()
