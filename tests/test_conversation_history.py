import os
import tempfile
import unittest

from db_manager import DatabaseManager


class ConversationHistoryTests(unittest.TestCase):
    def test_legacy_turns_group_search_reopen_and_continue_without_migration(self):
        with tempfile.TemporaryDirectory(dir=os.path.dirname(__file__)) as directory:
            path = os.path.join(directory, "history.json")
            db = DatabaseManager(path)
            legacy = [
                {"id": 1, "timestamp": "2026-10-18 10:00:00", "mode": "TEXT", "query": "Explain closures", "response": "A closure captures its environment.", "intent": "general_topic"},
                {"id": 2, "timestamp": "2026-10-18 10:05:00", "mode": "TEXT", "query": "Give me an example", "response": "Here is a Python example.", "intent": "general_topic"},
                {"id": 3, "timestamp": "2026-10-18 12:00:00", "mode": "TEXT", "query": "Check my battery", "response": "Battery is 80%.", "intent": "system_health"},
            ]
            db._save_data(legacy)

            conversations = db.get_conversations()
            self.assertEqual(len(conversations), 2)
            older = next(item for item in conversations if item["id"] == "legacy-1")
            self.assertEqual(older["title"], "Explain closures")
            self.assertEqual(len(older["messages"]), 2)
            self.assertEqual(db.get_conversations(search="python EXAMPLE")[0]["id"], "legacy-1")

            db.start_conversation(older["id"])
            db.save_chat("TEXT", "What does it capture?", "Its surrounding variables.", intent="general_topic")
            saved = db._load_data()[-1]
            self.assertEqual(saved["user_message"]["type"], "user_message")
            self.assertEqual(saved["assistant_message"]["type"], "assistant_response")
            continued = db.get_conversation(older["id"])
            self.assertEqual([message["query"] for message in continued["messages"]], [
                "Explain closures", "Give me an example", "What does it capture?"
            ])
            self.assertEqual(len(db.get_recent_conversation_history(limit=4, conversation_id=older["id"])), 3)
            self.assertNotIn("conversation_id", db._load_data()[0])
            reopened_db = DatabaseManager(path)
            restarted_conversation = reopened_db.get_conversation(older["id"])
            self.assertEqual(
                [message["query"] for message in restarted_conversation["messages"]],
                ["Explain closures", "Give me an example", "What does it capture?"],
            )

    def test_search_with_special_characters_is_literal(self):
        with tempfile.TemporaryDirectory(dir=os.path.dirname(__file__)) as directory:
            db = DatabaseManager(os.path.join(directory, "history.json"))
            db.save_chat("TEXT", "How does C++ differ from C?", "C++ has additional language features.", intent="general_topic")
            self.assertEqual(len(db.get_conversations(search="C++")), 1)
            self.assertEqual(db.get_conversations(search="[missing]"), [])


if __name__ == "__main__":
    unittest.main()
