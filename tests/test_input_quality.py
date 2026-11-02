import json
import os
import unittest
from pathlib import Path
import uuid

from core.input_quality import validate_voice_transcript
from db_manager import DatabaseManager
from core.console_io import safe_console_print
from unittest.mock import patch


class InputQualityTests(unittest.TestCase):
    def test_gui_console_filters_routine_output_but_keeps_errors_and_debug(self):
        with patch.dict(os.environ, {"JARVIUS_GUI_MODE": "1"}, clear=False):
            os.environ.pop("JARVIUS_DEBUG", None)
            with patch("core.console_io._raw_console.print") as output:
                safe_console_print("Preparing conversational response")
                safe_console_print("Voice initialization failed")
                self.assertEqual(output.call_count, 1)
                with patch.dict(os.environ, {"JARVIUS_DEBUG": "1"}):
                    safe_console_print("Internal state transition")
                self.assertEqual(output.call_count, 2)

    def test_repeated_transcription_loop_is_rejected(self):
        transcript = "JARVIS, Chrome, Notepad, Linux, " + ", ".join(["Windows"] * 60)
        accepted, reason = validate_voice_transcript(transcript)
        self.assertIsNone(accepted)
        self.assertIn("loop", reason.lower())

    def test_short_legitimate_commands_and_technical_sentences_are_preserved(self):
        for transcript in ("yes", "open Chrome", "Run CUDA with PyTorch on the RTX 3050"):
            accepted, reason = validate_voice_transcript(transcript)
            self.assertEqual(accepted, transcript)
            self.assertIsNone(reason)
        self.assertEqual(validate_voice_transcript("No, no, no, I said no")[0], "No, no, no, I said no")

    def test_wake_word_loop_is_rejected(self):
        accepted, reason = validate_voice_transcript("Jarvis, Jarvis, Jarvis, Jarvis, open Chrome")
        self.assertIsNone(accepted)
        self.assertIsNotNone(reason)

    def test_existing_garbage_voice_turn_is_hidden_from_conversation_history(self):
        path = Path(__file__).with_name(f"history-{uuid.uuid4().hex}.json")
        try:
            path.write_text(json.dumps([
                {"id": 1, "timestamp": "2026-10-19 10:00:00", "mode": "VOICE", "query": "Windows, " + ", ".join(["Windows"] * 50), "response": "noise", "intent": "general_topic", "conversation_id": "c1"},
                {"id": 2, "timestamp": "2026-10-19 10:01:00", "mode": "TEXT", "query": "hello", "response": "Hi", "intent": "greeting", "conversation_id": "c1"},
            ]), encoding="utf-8")
            database = DatabaseManager(str(path))
            conversation = database.get_conversation("c1")
            self.assertEqual(len(conversation["messages"]), 1)
            self.assertEqual(conversation["messages"][0]["query"], "hello")
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
