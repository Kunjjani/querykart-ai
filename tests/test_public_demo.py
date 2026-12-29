"""Public UI checks using real Streamlit, synthetic fixtures only."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


class TestPublicDemo(unittest.TestCase):
    def public_app(self):
        app = AppTest.from_file(str(ROOT / "cloud/streamlit_app.py"), default_timeout=20)
        app.run()
        self.assertFalse(app.exception)
        return app

    def assert_public_only(self, app):
        self.assertFalse(app.exception)
        self.assertFalse(any(r.label == "Execution mode" for r in app.radio))
        self.assertFalse(any(c.label == "I understand — enable live requests" for c in app.checkbox))
        self.assertFalse(any(c.label == "Use RAG" for c in app.checkbox))

    def test_public_mode_has_no_live_controls(self):
        self.assert_public_only(self.public_app())

    def test_public_followup_without_live_service(self):
        with patch.dict(sys.modules, {"services.chat_service": None}):
            app = self.public_app()
            app.chat_input[0].set_value("Show monthly sales in 2018").run()
            self.assertFalse(app.exception)
            first = app.session_state["turns"][-1]["result"]
            self.assertEqual(first["status"], "SUCCESS")
            self.assertEqual(first["row_count"], 12)
            self.assertIsNone(first["total_tokens"])
            app.chat_input[0].set_value("What about 2017?").run()
            self.assertFalse(app.exception)
            result = app.session_state["turns"][-1]["result"]
            self.assertEqual(result["status"], "SUCCESS")
            self.assertEqual(result["memory_turns_used"], 1)
            self.assertFalse(result["rag_enabled"])
            self.assertEqual(result["data"].iloc[0]["month"], "2017-01")

    def test_public_ignores_stale_live_state(self):
        with patch.dict(sys.modules, {"services.chat_service": None}):
            app = self.public_app()
            app.session_state["mode"] = "Live Gemini + MySQL"
            app.session_state["live_ack"] = True
            app.session_state["use_rag"] = True
            app.run()
            self.assert_public_only(app)
            app.chat_input[0].set_value("Show monthly sales in 2018").run()
            self.assertFalse(app.exception)
            result = app.session_state["turns"][-1]["result"]
            self.assertEqual(result["status"], "SUCCESS")
            self.assertFalse(result["rag_enabled"])
            self.assertIsNone(result["total_tokens"])

    def test_public_unsupported_question(self):
        with patch.dict(sys.modules, {"services.chat_service": None}):
            app = self.public_app()
            app.chat_input[0].set_value("Delete all orders").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["turns"][-1]["result"]["status"], "UNSUPPORTED")
            self.assertEqual(len(app.session_state["memory"]), 0)

    def test_local_mode_keeps_live_option(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
        self.assertFalse(app.exception)
        mode = next(r for r in app.radio if r.label == "Execution mode")
        self.assertIn("Live Gemini + MySQL", mode.options)
        mode.set_value("Live Gemini + MySQL").run()
        self.assertFalse(app.exception)
        self.assertTrue(any(c.label == "I understand — enable live requests" for c in app.checkbox))
        self.assertFalse(app.session_state["live_ack"])


if __name__ == "__main__":
    unittest.main()
