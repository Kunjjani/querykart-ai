import json
import unittest
from unittest.mock import patch, MagicMock
from types import SimpleNamespace
from llm.prompts import build_sql_prompt
from llm.sql_generator import generate_sql, build_retrieval_question
from llm.rate_limiter import RateLimiter, STATE_PATH


class TestConversationIntegration(unittest.TestCase):
    def setUp(self):
        self.history = json.dumps([{"previous_question":"Show monthly sales in 2018",
                                    "previous_sql":"SELECT SUM(price) FROM order_items", "row_count":8}])
        self.client = MagicMock()
        self.client.models.generate_content.return_value = SimpleNamespace(text="SELECT 1", usage_metadata=None)
        self.rag = dict(context="", retrieved_count=0, selected_count=0, selected_examples=[],
                        retrieval_time=0, min_similarity=.5, top_k=3)
        for target, value in [("llm.prompts.get_database_schema", {}),
                              ("llm.prompts.load_data_dictionary", {}),
                              ("llm.sql_generator.genai.Client", self.client),
                              ("rag.context_builder.build_rag_context", self.rag)]:
            p = patch(target, return_value=value); m=p.start(); self.addCleanup(p.stop)
            if target.endswith("build_rag_context"): self.retrieve=m
        p=patch("llm.sql_generator.RateLimiter"); self.quota=p.start(); self.addCleanup(p.stop)
        self.quota.return_value.reserve.return_value=1
        p=patch.dict("os.environ", {"GEMINI_API_KEY":"mock", "GEMINI_MODEL":"mock"}); p.start(); self.addCleanup(p.stop)

    def test_original_prompt(self):
        self.assertEqual(build_sql_prompt("Q"), build_sql_prompt("Q", conversation_context=""))

    def test_history_prompt(self):
        prompt=build_sql_prompt("What about 2017?", conversation_context=self.history)
        self.assertIn(self.history, prompt); self.assertTrue(prompt.endswith("What about 2017?\n"))
        self.assertIn("Never generate INSERT, UPDATE, DELETE", prompt)

    def test_followup_retrieval(self):
        generate_sql("What about 2017?", use_rag=True, conversation_context=self.history)
        self.assertIn("Show monthly sales in 2018", self.retrieve.call_args.args[0])
        self.assertIn("What about 2017?", self.retrieve.call_args.args[0])
        self.client.models.generate_content.assert_called_once()
        self.quota.return_value.reserve.assert_called_once()

    def test_independent_question(self):
        question="How many orders were canceled?"
        self.assertEqual(build_retrieval_question(question, self.history), question)

    def test_memory_without_rag(self):
        generate_sql("What about 2017?", conversation_context=self.history)
        self.retrieve.assert_not_called()
        self.assertIn(self.history, self.client.models.generate_content.call_args.kwargs["contents"])

    def test_shared_quota_path(self):
        self.assertEqual(STATE_PATH.parent.parent.name, "querykart-ai")
        self.assertEqual(RateLimiter().path, STATE_PATH.resolve())

    def test_oversized_context(self):
        with self.assertRaises(ValueError):
            generate_sql("Q", conversation_context="x"*8001)
        self.quota.return_value.reserve.assert_not_called()
