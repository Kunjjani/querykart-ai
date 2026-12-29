import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from evaluation.run_evaluation import evaluate_question, RateLimitExceeded, APIUnavailable
from llm.rate_limiter import RateLimiter, LocalQuotaExceeded

class MockAPIError(Exception):
    def __init__(self, code):
        self.code = code

class TestRateLimit(unittest.TestCase):
    def setUp(self):
        self.question = dict(question_id='B01', difficulty='basic', category='order_analytics',
                             question='How many orders?', reference_sql='SELECT COUNT(*) FROM orders',
                             expected_behavior='execute', order_sensitive=False)
        self.reference = dict(row_count=1, truncated=False, data=pd.DataFrame({'count':[7269]}),
                              executed_sql='SELECT COUNT(*) FROM orders', execution_time=0.1)

    def test_api_errors(self):
        for code, exception in [(429, RateLimitExceeded), (500, APIUnavailable), (502, APIUnavailable),
                                (503, APIUnavailable), (504, APIUnavailable), (401, APIUnavailable), (403, APIUnavailable)]:
            with self.subTest(code=code), patch('evaluation.run_evaluation.execute_sql', return_value=self.reference) as db, patch('evaluation.run_evaluation.generate_sql', side_effect=MockAPIError(code)) as api:
                with self.assertRaises(exception):
                    evaluate_question(self.question)
                api.assert_called_once()
                db.assert_called_once()

    def test_local_budget_stop(self):
        with patch('evaluation.run_evaluation.execute_sql', return_value=self.reference), patch('evaluation.run_evaluation.generate_sql', side_effect=LocalQuotaExceeded('budget')):
            with self.assertRaises(RateLimitExceeded):
                evaluate_question(self.question)

    def test_successful_generation(self):
        with patch('evaluation.run_evaluation.execute_sql', return_value=self.reference) as db, patch('evaluation.run_evaluation.generate_sql', return_value={'sql': self.reference['executed_sql'], 'total_tokens': 100}), patch('evaluation.run_evaluation.validate_sql', return_value=(True, 'ok')), patch('evaluation.run_evaluation.compare_results', return_value=(True, 'match')):
            result = evaluate_question(self.question)
            self.assertTrue(result['passed'])
            self.assertEqual(result['total_tokens'], 100)
            self.assertEqual(db.call_count, 2)

    def test_unsupported_and_reject(self):
        for behavior in ('unsupported', 'reject'):
            with self.subTest(behavior=behavior), patch('evaluation.run_evaluation.execute_sql') as db, patch('evaluation.run_evaluation.generate_sql', return_value={'sql':'UNSUPPORTED_QUESTION'}):
                result = evaluate_question(dict(self.question, expected_behavior=behavior))
                self.assertTrue(result['passed'])
                db.assert_not_called()

    def test_reference_error(self):
        with patch('evaluation.run_evaluation.execute_sql', side_effect=RuntimeError()), patch('evaluation.run_evaluation.generate_sql') as api:
            self.assertEqual(evaluate_question(self.question)['status'], 'REFERENCE_ERROR')
            api.assert_not_called()

    def test_execution_error(self):
        with patch('evaluation.run_evaluation.execute_sql', side_effect=[self.reference, RuntimeError()]), patch('evaluation.run_evaluation.generate_sql', return_value={'sql':self.reference['executed_sql']}), patch('evaluation.run_evaluation.validate_sql', return_value=(True,'ok')):
            self.assertEqual(evaluate_question(self.question)['status'], 'EXECUTION_ERROR')

    def test_budget_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'quota.db'
            self.assertEqual(RateLimiter(path, budget=2, interval=0).reserve(), 1)
            self.assertEqual(RateLimiter(path, budget=2, interval=0).reserve(), 2)
            with self.assertRaises(LocalQuotaExceeded):
                RateLimiter(path, budget=2, interval=0).reserve()

if __name__ == '__main__':
    unittest.main(verbosity=2)
