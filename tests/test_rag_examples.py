"""Run from the project root: python -m tests.test_rag_examples -v.
Uses the existing read-only MySQL executor; does not call Gemini.
A truncated result is flagged for separate full-result review, not treated as a complete validation.
"""
import json
import unittest
from pathlib import Path

from database.executor import execute_sql
from security.sql_validator import validate_sql

PATH = Path(__file__).resolve().parents[1] / "knowledge" / "rag_examples.json"
EXPECTED_COLUMNS = {'RAG_E1': ['purchase_month', 'total_orders', 'canceled_orders', 'cancellation_pct'], 'RAG_E2': ['order_status', 'total_orders', 'orders_missing_approval'], 'RAG_E3': ['seller_id', 'item_count', 'merchandise_sales'], 'RAG_E4': ['payment_type', 'payment_entries', 'distinct_orders', 'total_payment_value'], 'RAG_E5': ['purchase_month', 'delivered_orders_with_date', 'avg_delivery_days'], 'RAG_M1': ['customer_state', 'delivered_orders', 'state_avg_order_value', 'overall_avg_order_value'], 'RAG_M2': ['purchase_month', 'seller_id', 'merchandise_sales', 'distinct_orders'], 'RAG_M3': ['customer_state', 'delivered_orders'], 'RAG_M4': ['purchase_month', 'delivered_orders', 'split_payment_orders', 'split_payment_pct'], 'RAG_M5': ['customer_unique_id', 'first_order_id', 'first_purchase_timestamp', 'latest_order_id', 'latest_purchase_timestamp'], 'RAG_H1': ['cohort_month', 'cohort_customers', 'converted_customers', 'conversion_pct'], 'RAG_H2': ['first_decline_month', 'last_decline_month', 'consecutive_declines'], 'RAG_H3': ['purchase_month', 'delivered_orders', 'missing_detail_orders', 'matched_orders', 'mismatched_orders'], 'RAG_H4': ['purchase_month', 'active_customers', 'new_customers', 'retained_customers', 'reactivated_customers'], 'RAG_H5': ['purchase_month', 'seller_id', 'seller_rank', 'seller_sales', 'cumulative_sales_pct']}

class TestRAGExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = json.loads(PATH.read_text(encoding="utf-8"))

    def test_dataset(self):
        ids = [e["example_id"] for e in self.examples]
        self.assertEqual(len(ids), 15)
        self.assertEqual(set(ids), set(EXPECTED_COLUMNS))
        for e in self.examples:
            self.assertTrue(e["question"].strip())
            self.assertTrue(e["sql"].strip())

    def test_reference_queries(self):
        truncated_ids = []
        for e in self.examples:
            eid = e["example_id"]
            with self.subTest(example=eid):
                valid, message = validate_sql(e["sql"])
                self.assertTrue(valid, message)
                result = execute_sql(e["sql"])
                df = result["data"]
                self.assertEqual(
                    [str(c).lower() for c in df.columns],
                    EXPECTED_COLUMNS[eid],
                )
                if eid == "RAG_H3":
                    self.assertTrue((
                        df["missing_detail_orders"] + df["matched_orders"]
                        + df["mismatched_orders"] == df["delivered_orders"]
                    ).all())
                if eid == "RAG_H4":
                    self.assertEqual(df["purchase_month"].tolist(),
                                     [f"2018-{m:02d}" for m in range(1, 13)])
                    self.assertTrue((
                        df["new_customers"] + df["retained_customers"]
                        + df["reactivated_customers"] == df["active_customers"]
                    ).all())
                if eid == "RAG_H2":
                    self.assertTrue((df["consecutive_declines"] >= 2).all())
                if result["truncated"]:
                    truncated_ids.append(eid)
                    label = "PARTIAL - full result review needed"
                else:
                    label = "EXECUTION PASS"
                print(f"{eid}: {label} | rows={result['row_count']}", flush=True)
        if truncated_ids:
            print("Full result review in MySQL Workbench required for: "
                  + ", ".join(truncated_ids), flush=True)

if __name__ == "__main__":
    unittest.main(verbosity=2)
