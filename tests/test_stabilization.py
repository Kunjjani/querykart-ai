import unittest
from decimal import Decimal
from unittest.mock import patch, MagicMock
import pandas as pd
import httpx
from ui_helpers import chart_frame, csv_bytes, should_pause_live
from conversation.memory import ConversationMemory
from services.chat_service import process_question
from llm.sql_generator import generate_sql


class TestStabilization(unittest.TestCase):
    def test_decimal_chart_preserves_data(self):
        frame = pd.DataFrame({"month": ["2018-01", "2018-02"], "sales": [Decimal("12.345"), Decimal("20.01")]})
        plot = chart_frame(frame)
        self.assertEqual(plot.sales.dtype.kind, "f")
        self.assertEqual(frame.sales.iloc[0], Decimal("12.345"))
        self.assertIn(b"12.345", csv_bytes(frame))

    def test_numeric_strings_not_converted(self):
        frame = pd.DataFrame({"id": ["001", "002"]})
        self.assertEqual(chart_frame(frame).id.tolist(), ["001", "002"])

    def test_decimal_null(self):
        frame = pd.DataFrame({"sales": [Decimal("1.2"), None]})
        self.assertTrue(pd.isna(chart_frame(frame).sales.iloc[1]))

    def test_pause_policy(self):
        for status in ("API_TIMEOUT", "API_UNAVAILABLE", "RATE_LIMIT", "API_AUTH_ERROR", "GENERATION_ERROR", "APP_ERROR"):
            self.assertTrue(should_pause_live({"status": status}))
        for status in ("SUCCESS", "UNSUPPORTED", "VALIDATION_ERROR", "RAG_ERROR", "EXECUTION_ERROR"):
            self.assertFalse(should_pause_live({"status": status}))

    def test_timeout_preserves_history(self):
        memory = ConversationMemory()
        memory.add_turn("Sales", "SELECT 1", 1)
        with patch("services.chat_service.generate_sql", side_effect=httpx.ReadTimeout("mock")), patch("services.chat_service.execute_sql") as execute:
            result = process_question("What about 2017?", memory)
        self.assertEqual(result["status"], "API_TIMEOUT")
        self.assertEqual(len(memory), 1)
        execute.assert_not_called()

    def test_transport_error(self):
        with patch("services.chat_service.generate_sql", side_effect=httpx.ConnectError("mock")):
            result = process_question("Sales", ConversationMemory())
        self.assertEqual(result["status"], "API_UNAVAILABLE")

    def test_no_retry_and_logging(self):
        client = MagicMock()
        client.models.generate_content.side_effect = httpx.ReadTimeout("mock")
        with patch.dict("os.environ", {"GEMINI_API_KEY":"mock", "GEMINI_MODEL":"mock", "GEMINI_HTTP_TIMEOUT_MS":"30000"}), patch("llm.sql_generator.genai.Client", return_value=client), patch("llm.sql_generator.build_sql_prompt", return_value="mock prompt"), patch("llm.sql_generator.RateLimiter") as quota:
            with self.assertRaises(httpx.ReadTimeout):
                generate_sql("Sales", progress=lambda message: None)
        client.models.generate_content.assert_called_once()
        quota.return_value.reserve.assert_called_once()
        client.close.assert_called_once()
