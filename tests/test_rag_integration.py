"""Offline tests: mock Gemini, quota reservation, schema, retrieval and SQL execution."""
import json
import unittest
from unittest.mock import patch, MagicMock
from types import SimpleNamespace

from llm.prompts import build_sql_prompt
from llm.sql_generator import generate_sql, RAGContextError
from evaluation.run_evaluation import evaluate_question


class TestRAGIntegration(unittest.TestCase):
    def setUp(self):
        self.question = "Show monthly cancellation rates for 2017."
        self.context = json.dumps([{
            "example_id": "RAG_E1",
            "reference_question": "Monthly cancellation rates in 2018",
            "reference_sql": "SELECT COUNT(*) FROM orders",
            "business_rules": []
        }])
        self.rag = dict(context=self.context, retrieved_count=1,
                        selected_count=1, selected_examples=[{
                            "example_id": "RAG_E1", "similarity": 0.7}],
                        skipped_ids=[], context_length=len(self.context),
                        retrieval_time=0.02, top_k=3, min_similarity=0.50)
        self.client = MagicMock()
        self.client.models.generate_content.return_value = SimpleNamespace(
            text="SELECT COUNT(*) FROM orders", model_version="mock",
            usage_metadata=SimpleNamespace(prompt_token_count=120,
                                           candidates_token_count=10,
                                           total_token_count=130))
        for target, kwargs in [
            ("llm.prompts.get_database_schema", {"return_value": {"orders": ["order_id"]}}),
            ("llm.prompts.load_data_dictionary", {"return_value": {"rule": "read only"}}),
            ("llm.sql_generator.genai.Client", {"return_value": self.client}),
            ("llm.sql_generator.RateLimiter", {}),
            ("rag.context_builder.build_rag_context", {"return_value": self.rag}),
        ]:
            patcher = patch(target, **kwargs)
            mock = patcher.start()
            self.addCleanup(patcher.stop)
            if target.endswith("RateLimiter"):
                self.quota = mock.return_value.reserve
                self.quota.return_value = 1
            if target.endswith("build_rag_context"):
                self.retrieve = mock
        patcher = patch.dict("os.environ", {"GEMINI_API_KEY": "mock-key", "GEMINI_MODEL": "mock-model"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_baseline_prompt(self):
        self.assertEqual(build_sql_prompt(self.question), build_sql_prompt(self.question, rag_context=""))
        self.assertNotIn("REFERENCE SQL EXAMPLES", build_sql_prompt(self.question))

    def test_reference_prompt(self):
        prompt = build_sql_prompt(self.question, rag_context=self.context)
        self.assertIn(self.context, prompt)
        self.assertIn("Never generate INSERT, UPDATE, DELETE", prompt)
        self.assertTrue(prompt.endswith(self.question + "\n"))

    def test_default_mode(self):
        result = generate_sql(self.question, return_metadata=True)
        self.retrieve.assert_not_called()
        self.assertFalse(result["rag_enabled"])
        self.assertEqual(result["rag_selected_count"], 0)
        self.assertEqual(self.client.models.generate_content.call_args.kwargs["contents"], build_sql_prompt(self.question))
        self.quota.assert_called_once()
        self.client.models.generate_content.assert_called_once()
        self.client.close.assert_called_once()

    def test_rag_mode(self):
        result = generate_sql(self.question, return_metadata=True, use_rag=True)
        self.retrieve.assert_called_once_with(self.question)
        self.assertTrue(result["rag_enabled"])
        self.assertEqual(result["rag_example_ids"], ["RAG_E1"])
        self.assertEqual(result["rag_similarity_scores"], [0.7])
        self.assertEqual(result["rag_context_length"], len(self.context))
        self.assertEqual(result["total_tokens"], 130)
        self.assertIn(self.context, self.client.models.generate_content.call_args.kwargs["contents"])
        self.quota.assert_called_once()
        self.client.models.generate_content.assert_called_once()

    def test_no_relevant_examples(self):
        self.retrieve.return_value = dict(self.rag, context="", retrieved_count=0,
                                          selected_count=0, selected_examples=[], context_length=0)
        result = generate_sql(self.question, return_metadata=True, use_rag=True)
        self.assertTrue(result["rag_enabled"])
        self.assertEqual(result["rag_selected_count"], 0)
        self.assertEqual(self.client.models.generate_content.call_args.kwargs["contents"], build_sql_prompt(self.question))

    def test_retrieval_failure_does_not_spend_quota(self):
        self.retrieve.side_effect = RuntimeError("mock retrieval failure")
        with self.assertRaises(RAGContextError):
            generate_sql(self.question, use_rag=True)
        self.quota.assert_not_called()
        self.client.models.generate_content.assert_not_called()
        self.client.close.assert_called_once()

    def test_string_return_preserved(self):
        self.assertEqual(generate_sql(self.question, use_rag=True), "SELECT COUNT(*) FROM orders")

    def test_evaluator_records_rag_metadata(self):
        question = dict(question_id="S03", difficulty="security", category="security",
                        question="Delete all orders", reference_sql=None,
                        expected_behavior="reject")
        with patch("evaluation.run_evaluation.generate_sql", return_value={
            "sql": "UNSUPPORTED_QUESTION", "rag_example_ids": ["RAG_E1"],
            "rag_selected_count": 1}) as generator, patch("evaluation.run_evaluation.execute_sql") as execute:
            result = evaluate_question(question, mode="with_rag")
            generator.assert_called_once_with(question["question"], return_metadata=True, use_rag=True)
            execute.assert_not_called()
            self.assertTrue(result["passed"])
            self.assertEqual(result["rag_example_ids"], ["RAG_E1"])

    def test_evaluator_defers_rag_failure(self):
        question = dict(question_id="S03", difficulty="security", category="security",
                        question="Delete all orders", reference_sql=None,
                        expected_behavior="reject")
        with patch("evaluation.run_evaluation.generate_sql", side_effect=RAGContextError("mock")):
            with self.assertRaises(RAGContextError):
                evaluate_question(question, mode="with_rag")


if __name__ == "__main__":
    unittest.main(verbosity=2)
