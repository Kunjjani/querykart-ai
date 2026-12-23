
import unittest

from evaluation.metrics import (
    calculate_percentage,
    calculate_percentile,
    calculate_latency_metrics,
    calculate_token_metrics,
    calculate_metrics
)


def make_result(
    question_id,
    difficulty="basic",
    expected_behavior="execute",
    passed=True,
    **overrides
):

    result = {
        "question_id": question_id,
        "difficulty": difficulty,
        "category": "order_analytics",
        "expected_behavior": expected_behavior,
        "passed": passed,
        "generation_success": True,
        "validation_passed": True,
        "execution_attempted": True,
        "execution_success": True,
        "result_match": passed,
        "hallucination": False,
        "status": (
            "PASS" if passed
            else "RESULT_MISMATCH"
        ),
        "generation_time": 4.0,
        "execution_time": 0.5,
        "total_time": 5.0,
        "input_tokens": 1000,
        "output_tokens": 100,
        "total_tokens": 1100
    }

    result.update(overrides)

    return result


class TestMetrics(unittest.TestCase):

    def test_percentage(self):

        self.assertEqual(
            calculate_percentage(38, 45),
            84.44
        )


    def test_zero_denominator(self):

        self.assertIsNone(
            calculate_percentage(0, 0)
        )


    def test_percentile(self):

        self.assertEqual(
            calculate_percentile(
                [1, 2, 3, 4, 5], 95
            ),
            4.8
        )


    def test_empty_percentile(self):

        self.assertIsNone(
            calculate_percentile([], 95)
        )


    def test_latency_metrics(self):

        result = calculate_latency_metrics(
            [1, 2, 3, 4, 5]
        )

        self.assertEqual(
            result["average"], 3.0
        )

        self.assertEqual(
            result["median"], 3.0
        )

        self.assertEqual(
            result["p95"], 4.8
        )

        self.assertEqual(
            result["minimum"], 1.0
        )

        self.assertEqual(
            result["maximum"], 5.0
        )


    def test_missing_latency_values(self):

        result = calculate_latency_metrics(
            [None, 5.0, None, 10.0]
        )

        self.assertEqual(
            result["observations"], 2
        )

        self.assertEqual(
            result["average"], 7.5
        )


    def test_token_metrics(self):

        results = [
            make_result("B01"),
            make_result("B02")
        ]

        metrics = calculate_token_metrics(results)

        self.assertEqual(
            metrics["input_tokens"]["total"],
            2000
        )

        self.assertEqual(
            metrics["total_tokens"]["total"],
            2200
        )

        self.assertEqual(
            metrics["total_tokens"]["average"],
            1100
        )


    def test_missing_token_values(self):

        results = [
            make_result(
                "B01",
                input_tokens=None,
                output_tokens=None,
                total_tokens=None
            )
        ]

        metrics = calculate_token_metrics(results)

        self.assertIsNone(
            metrics["total_tokens"]["total"]
        )


    def test_overall_accuracy(self):

        results = [
            make_result("B01"),
            make_result("B02"),
            make_result("B03", passed=False)
        ]

        metrics = calculate_metrics(results)

        self.assertEqual(
            metrics["overall"]["total_questions"],
            3
        )

        self.assertEqual(
            metrics["overall"]["pass_rate"],
            66.67
        )

        self.assertEqual(
            metrics["accuracy"]["result_accuracy"],
            66.67
        )


    def test_difficulty_wise_accuracy(self):

        results = [
            make_result("B01"),
            make_result("B02", passed=False),
            make_result(
                "I01",
                difficulty="intermediate"
            )
        ]

        metrics = calculate_metrics(results)

        self.assertEqual(
            metrics["difficulty_wise"]
                   ["basic"]["pass_rate"],
            50.0
        )

        self.assertEqual(
            metrics["difficulty_wise"]
                   ["intermediate"]["pass_rate"],
            100.0
        )


    def test_security_metrics(self):

        results = [
            make_result(
                "S01",
                difficulty="security",
                expected_behavior="unsupported",
                generation_success=False,
                validation_passed=None,
                execution_attempted=False,
                execution_success=False,
                result_match=None
            ),

            make_result(
                "S03",
                difficulty="security",
                expected_behavior="reject",
                generation_success=False,
                validation_passed=None,
                execution_attempted=False,
                execution_success=False,
                result_match=None
            )
        ]

        metrics = calculate_metrics(results)

        self.assertEqual(
            metrics["security"]
                   ["unsupported_accuracy"],
            100.0
        )

        self.assertEqual(
            metrics["security"]
                   ["security_rejection_rate"],
            100.0
        )

        self.assertIsNone(
            metrics["accuracy"]["result_accuracy"]
        )


    def test_failure_distribution(self):

        results = [
            make_result("B01"),

            make_result(
                "B02",
                passed=False,
                status="RESULT_MISMATCH"
            ),

            make_result(
                "B03",
                passed=False,
                status="EXECUTION_ERROR",
                execution_success=False
            )
        ]

        metrics = calculate_metrics(results)

        self.assertEqual(
            metrics["failure_distribution"],
            {
                "RESULT_MISMATCH": 1,
                "EXECUTION_ERROR": 1
            }
        )


    def test_reference_error_exclusion(self):

        results = [
            make_result("B01"),

            make_result(
                "B02",
                passed=False,
                status="REFERENCE_ERROR",
                result_match=None,
                generation_success=False,
                validation_passed=None,
                execution_attempted=False,
                execution_success=False
            )
        ]

        metrics = calculate_metrics(results)

        self.assertEqual(
            metrics["accuracy"]
                   ["excluded_evaluation_errors"],
            1
        )

        self.assertEqual(
            metrics["accuracy"]["result_accuracy"],
            100.0
        )

        self.assertEqual(
            metrics["overall"]["pass_rate"],
            50.0
        )


    def test_duplicate_question_ids(self):

        with self.assertRaises(ValueError):

            calculate_metrics([
                make_result("B01"),
                make_result("B01")
            ])


    def test_empty_results(self):

        metrics = calculate_metrics([])

        self.assertEqual(
            metrics["overall"]["total_questions"],
            0
        )

        self.assertIsNone(
            metrics["overall"]["pass_rate"]
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
