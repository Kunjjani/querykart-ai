import json
import unittest
from pathlib import Path

from database.executor import execute_sql


BENCHMARK_PATH = (
    Path(__file__).resolve().parent.parent
    / "evaluation"
    / "benchmark_questions.json"
)


class TestBenchmark(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        with open(
            BENCHMARK_PATH, "r", encoding="utf-8"
        ) as file:

            cls.questions = json.load(file)

    def test_unique_question_ids(self):

        question_ids = [
            item["question_id"]
            for item in self.questions
        ]

        self.assertEqual(
            len(question_ids),
            len(set(question_ids))
        )

        print("\nQuestion IDs are unique.")

    def test_reference_queries(self):

        for item in self.questions:

            question_id = item["question_id"]

            if item["expected_behavior"] != "execute":
                continue

            with self.subTest(question_id=question_id):

                result = execute_sql(
                    item["reference_sql"]
                )

                self.assertFalse(
                    result["truncated"],
                    "Reference results were truncated."
                )

                print(
                    f"PASS - {question_id} | "
                    f"Rows: {result['row_count']} | "
                    f"Time: "
                    f"{result['execution_time']:.3f}s"
                )

    def test_january_order_count(self):

        question = next(
            item for item in self.questions
            if item["question_id"] == "B01"
        )

        result = execute_sql(
            question["reference_sql"]
        )

        actual_count = int(
            result["data"].iloc[0, 0]
        )

        self.assertEqual(actual_count, 7269)

        print(
            f"\nB01 reference count: {actual_count}"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)