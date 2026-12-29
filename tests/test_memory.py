
import unittest

from conversation.memory import ConversationMemory


class TestConversationMemory(unittest.TestCase):

    def setUp(self):

        self.memory = ConversationMemory()

    def test_empty_memory(self):

        self.assertTrue(self.memory.is_empty())

        self.assertEqual(len(self.memory), 0)

        self.assertIsNone(
            self.memory.get_latest_turn()
        )

    def test_add_turn(self):

        self.memory.add_turn(
            "Show total orders",
            "SELECT COUNT(*) FROM orders",
            1
        )

        self.assertEqual(len(self.memory), 1)

        self.assertFalse(self.memory.is_empty())

    def test_latest_turn(self):

        self.memory.add_turn(
            "Show monthly sales",
            "SELECT SUM(price) FROM order_items",
            1
        )

        latest = self.memory.get_latest_turn()

        self.assertEqual(
            latest["question"],
            "Show monthly sales"
        )

    def test_history_order(self):

        for i in range(3):

            self.memory.add_turn(
                f"Question {i}",
                f"SELECT {i}",
                1
            )

        questions = [
            turn["question"]
            for turn in self.memory.get_history()
        ]

        self.assertEqual(
            questions,
            ["Question 0", "Question 1", "Question 2"]
        )

    def test_maximum_turns(self):

        for i in range(7):

            self.memory.add_turn(
                f"Question {i}",
                f"SELECT {i}",
                1
            )

        self.assertEqual(len(self.memory), 5)

        self.assertEqual(
            self.memory.get_history()[0]["question"],
            "Question 2"
        )

    def test_clear_memory(self):

        self.memory.add_turn(
            "Show sales",
            "SELECT SUM(price) FROM order_items",
            1
        )

        self.memory.clear()

        self.assertTrue(self.memory.is_empty())

    def test_invalid_question(self):

        with self.assertRaises(ValueError):

            self.memory.add_turn(
                "",
                "SELECT 1",
                1
            )

    def test_invalid_sql(self):

        with self.assertRaises(ValueError):

            self.memory.add_turn(
                "Show sales",
                "",
                1
            )

    def test_invalid_row_count(self):

        with self.assertRaises(ValueError):

            self.memory.add_turn(
                "Show sales",
                "SELECT 1",
                -1
            )

    def test_unsupported_question(self):

        with self.assertRaises(ValueError):

            self.memory.add_turn(
                "Show employee salaries",
                "UNSUPPORTED_QUESTION",
                0
            )

    def test_zero_rows(self):

        self.memory.add_turn(
            "Show matching orders",
            "SELECT * FROM orders WHERE 1=0",
            0
        )

        self.assertEqual(len(self.memory), 1)

    def test_session_isolation(self):

        other_memory = ConversationMemory()

        self.memory.add_turn(
            "Show sales",
            "SELECT 1",
            1
        )

        self.assertTrue(
            other_memory.is_empty()
        )

    def test_history_copy(self):

        self.memory.add_turn(
            "Original question",
            "SELECT 1",
            1
        )

        history = self.memory.get_history()

        history[0]["question"] = "Modified"

        self.assertEqual(
            self.memory.get_latest_turn()["question"],
            "Original question"
        )

    def test_invalid_max_turns(self):

        with self.assertRaises(ValueError):

            ConversationMemory(max_turns=0)


if __name__ == "__main__":

    unittest.main(verbosity=2)
