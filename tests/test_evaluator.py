import unittest
import pandas as pd

from decimal import Decimal
from evaluation.evaluator import compare_results


class TestEvaluator(unittest.TestCase):

    def test_exact_match(self):

        expected = pd.DataFrame({
            "orders": [7269]
        })

        actual = expected.copy()

        passed, message = compare_results(
            expected, actual
        )

        self.assertTrue(passed, message)


    def test_different_column_aliases(self):

        expected = pd.DataFrame({
            "total_orders": [7269]
        })

        actual = pd.DataFrame({
            "order_count": [7269]
        })

        passed, message = compare_results(
            expected, actual
        )

        self.assertTrue(passed, message)


    def test_unordered_results(self):

        expected = pd.DataFrame({
            "state": ["SP", "RJ", "MG"],
            "sales": [1000, 500, 300]
        })

        actual = expected.iloc[::-1]

        passed, message = compare_results(
            expected,
            actual,
            order_sensitive=False
        )

        self.assertTrue(passed, message)


    def test_ordered_results_mismatch(self):

        expected = pd.DataFrame({
            "state": ["SP", "RJ", "MG"]
        })

        actual = expected.iloc[::-1]

        passed, message = compare_results(
            expected,
            actual,
            order_sensitive=True
        )

        self.assertFalse(passed, message)


    def test_numeric_tolerance(self):

        expected = pd.DataFrame({
            "sales": [100.1234]
        })

        actual = pd.DataFrame({
            "sales": [100.12]
        })

        passed, message = compare_results(
            expected, actual
        )

        self.assertTrue(passed, message)


    def test_numeric_mismatch(self):

        expected = pd.DataFrame({
            "sales": [100]
        })

        actual = pd.DataFrame({
            "sales": [110]
        })

        passed, message = compare_results(
            expected, actual
        )

        self.assertFalse(passed, message)


    def test_null_values(self):

        expected = pd.DataFrame({
            "sales": [None]
        })

        actual = pd.DataFrame({
            "sales": [float("nan")]
        })

        passed, message = compare_results(
            expected, actual
        )

        self.assertTrue(passed, message)


    def test_decimal_and_float(self):

        expected = pd.DataFrame({
            "sales": [Decimal("100.25")]
        })

        actual = pd.DataFrame({
            "sales": [100.25]
        })

        passed, message = compare_results(
            expected, actual
        )

        self.assertTrue(passed, message)


    def test_row_count_mismatch(self):

        expected = pd.DataFrame({
            "orders": [10, 20, 30]
        })

        actual = pd.DataFrame({
            "orders": [10, 20]
        })

        passed, message = compare_results(
            expected, actual
        )

        self.assertFalse(passed, message)


    def test_column_count_mismatch(self):

        expected = pd.DataFrame({
            "state": ["SP"],
            "sales": [100]
        })

        actual = pd.DataFrame({
            "state": ["SP"]
        })

        passed, message = compare_results(
            expected, actual
        )

        self.assertFalse(passed, message)


    def test_duplicate_rows(self):

        expected = pd.DataFrame({
            "value": [10, 10, 20]
        })

        actual = pd.DataFrame({
            "value": [10, 20, 20]
        })

        passed, message = compare_results(
            expected, actual
        )

        self.assertFalse(passed, message)


    def test_empty_results(self):

        expected = pd.DataFrame(columns=["orders"])
        actual = pd.DataFrame(columns=["total_orders"])

        passed, message = compare_results(
            expected, actual
        )

        self.assertTrue(passed, message)


if __name__ == "__main__":
    unittest.main(verbosity=2)