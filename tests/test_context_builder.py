
import json
import unittest

from unittest.mock import patch

from rag.context_builder import build_rag_context


class TestContextBuilder(unittest.TestCase):

    def setUp(self):

        self.example = {
            "example_id": "RAG_E1",
            "question": "Monthly cancellation rate",
            "sql": "SELECT COUNT(*) FROM orders",
            "similarity": 0.75,
            "business_rules": []
        }

    @patch("rag.context_builder.retrieve_examples")
    def test_relevant_example(self, mock_retrieve):

        mock_retrieve.return_value = [self.example]

        result = build_rag_context(
            "Show cancellation percentage"
        )

        self.assertEqual(
            result["selected_count"], 1
        )

        self.assertIn(
            "RAG_E1", result["context"]
        )

        self.assertIn(
            self.example["sql"],
            result["context"]
        )

    @patch("rag.context_builder.retrieve_examples")
    def test_no_relevant_examples(self, mock_retrieve):

        mock_retrieve.return_value = []

        result = build_rag_context("Weather tomorrow")

        self.assertEqual(
            result["selected_count"], 0
        )

        self.assertEqual(
            result["context"], ""
        )

    @patch("rag.context_builder.retrieve_examples")
    def test_context_budget(self, mock_retrieve):

        mock_retrieve.return_value = [
            self.example
        ]

        result = build_rag_context(
            "Monthly cancellation rate",
            max_context_chars=10
        )

        self.assertEqual(
            result["selected_count"], 0
        )

        self.assertEqual(
            result["skipped_ids"], ["RAG_E1"]
        )

    @patch("rag.context_builder.retrieve_examples")
    def test_default_retrieval_settings(
        self, mock_retrieve
    ):

        mock_retrieve.return_value = []

        build_rag_context("Show monthly sales")

        mock_retrieve.assert_called_once_with(
            "Show monthly sales",
            top_k=3,
            min_similarity=0.50
        )

    @patch("rag.context_builder.retrieve_examples")
    def test_complete_sql_preserved(
        self, mock_retrieve
    ):

        mock_retrieve.return_value = [
            self.example
        ]

        result = build_rag_context(
            "Show cancellation rate"
        )

        entries = json.loads(result["context"])

        self.assertEqual(
            entries[0]["reference_sql"],
            self.example["sql"]
        )

    def test_invalid_context_budget(self):

        with self.assertRaises(ValueError):

            build_rag_context(
                "Show monthly sales",
                max_context_chars=0
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
