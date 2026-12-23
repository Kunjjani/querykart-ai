import unittest
import pandas as pd
from conversation.memory import ConversationMemory
from ui_helpers import as_frame, csv_bytes, demo_question, session_metrics


class TestUIHelpers(unittest.TestCase):
    def test_dataframe_copy(self):
        original = pd.DataFrame({'a': [1]})
        frame = as_frame(original)
        frame.iloc[0, 0] = 2
        self.assertEqual(original.iloc[0, 0], 1)

    def test_duplicate_columns(self):
        frame = as_frame(pd.DataFrame([[1, 2, 3]], columns=['a', 'a', 'a_2']))
        self.assertEqual(len(set(frame.columns)), 3)
        self.assertEqual(frame.iloc[0].tolist(), [1, 2, 3])

    def test_empty_frame(self):
        self.assertTrue(as_frame([]).empty)

    def test_csv(self):
        value = csv_bytes(pd.DataFrame({'a': ['=1+1'], 'b': [-2]})).decode('utf-8-sig')
        self.assertIn("'=1+1", value)
        self.assertIn('-2', value)

    def test_metrics(self):
        values = [{'result': {'status': 'SUCCESS', 'total_tokens': 130}},
                  {'result': {'status': 'RATE_LIMIT'}}]
        self.assertEqual(session_metrics(values), {'questions': 2, 'successful': 1, 'tokens': 130})
        self.assertIsNone(session_metrics([])['tokens'])

    def test_demo_followup(self):
        memory = ConversationMemory()
        a = demo_question('Show monthly sales in 2018', memory)
        b = demo_question('What about 2017?', memory)
        self.assertEqual(a['status'], 'SUCCESS')
        self.assertEqual(b['status'], 'SUCCESS')
        self.assertEqual(b['row_count'], 12)
        self.assertTrue(b['data']['month'].str.startswith('2017').all())
        self.assertEqual(len(memory), 2)

    def test_demo_memory_disabled(self):
        memory = ConversationMemory()
        demo_question('Show monthly sales in 2018', memory, False)
        self.assertEqual(len(memory), 0)
        self.assertEqual(demo_question('What about 2017?', memory, False)['status'], 'UNSUPPORTED')

    def test_demo_unrelated(self):
        memory = ConversationMemory()
        self.assertEqual(demo_question('Delete all orders', memory)['status'], 'UNSUPPORTED')
        self.assertEqual(len(memory), 0)


if __name__ == '__main__':
    unittest.main()
