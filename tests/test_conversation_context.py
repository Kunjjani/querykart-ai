
import json
import unittest
from conversation.memory import ConversationMemory
from conversation.context_builder import (
    build_conversation_context
)


class TestConversationContext(unittest.TestCase):

    def setUp(self):

        self.memory = ConversationMemory()

    def test_empty_context(self):

        result = build_conversation_context(
            self.memory
        )

        self.assertEqual(result["context"], "")

        self.assertEqual(
            result["selected_turns"], 0
        )

    def test_single_turn(self):

        self.memory.add_turn(
            "Show monthly sales in 2018",
            "SELECT SUM(price) FROM order_items",
            12
        )

        result = build_conversation_context(
            self.memory
        )

        self.assertEqual(
            result["selected_turns"], 1
        )

        self.assertIn(
            "Show monthly sales in 2018",
            result["context"]
        )

    def test_chronological_order(self):

        for i in range(3):

            self.memory.add_turn(
                f"Question {i}",
                f"SELECT {i}",
                1
            )

        result = build_conversation_context(
            self.memory
        )

        entries = json.loads(
            result["context"]
        )

        self.assertEqual(
            entries[0]["previous_question"],
            "Question 0"
        )

        self.assertEqual(
            entries[-1]["previous_question"],
            "Question 2"
        )

    def test_context_budget(self):

        self.memory.add_turn(
            "Show sales",
            "SELECT 1",
            1
        )

        result = build_conversation_context(
            self.memory,
            max_context_chars=10
        )

        self.assertEqual(
            result["selected_turns"], 0
        )

        self.assertEqual(
            result["excluded_turns"], 1
        )

    def test_latest_turn_priority(self):

        self.memory.add_turn(
            "Old question " + "x" * 5000,
            "SELECT 1",
            1
        )

        self.memory.add_turn(
            "Latest question",
            "SELECT 2",
            1
        )

        result = build_conversation_context(
            self.memory,
            max_context_chars=500
        )

        self.assertEqual(
            result["selected_turns"], 1
        )

        self.assertIn(
            "Latest question",
            result["context"]
        )

    def test_complete_sql_preserved(self):

        sql = "SELECT SUM(price) FROM order_items"

        self.memory.add_turn(
            "Total sales",
            sql,
            1
        )

        result = build_conversation_context(
            self.memory
        )

        entries = json.loads(
            result["context"]
        )

        self.assertEqual(
            entries[0]["previous_sql"],
            sql
        )

    def test_invalid_budget(self):

        with self.assertRaises(ValueError):

            build_conversation_context(
                self.memory,
                max_context_chars=0
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
