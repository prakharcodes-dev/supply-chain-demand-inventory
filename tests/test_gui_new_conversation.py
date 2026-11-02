import tkinter as tk
import io
import unittest
import uuid
from contextlib import redirect_stdout
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import patch

from jarvius_gui import JarviusDesktop


class FakeConversationDb:
    def __init__(self):
        self.active_id = "existing-conversation"
        self.created_ids = []
        self.existing_messages = [{
            "id": 1,
            "timestamp": "2026-10-18 10:00:00",
            "query": "Saved question from the earlier chat",
            "response": "Saved answer from the earlier chat",
        }]

    def start_conversation(self):
        self.active_id = uuid.uuid4().hex
        self.created_ids.append(self.active_id)
        return self.active_id

    def get_conversation(self, conversation_id):
        if conversation_id == "existing-conversation":
            return {"id": conversation_id, "messages": list(self.existing_messages)}
        return None


class NewConversationRenderingTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display is unavailable: {exc}")
        self.root.geometry("1000x680")
        self.desktop = JarviusDesktop.__new__(JarviusDesktop)
        self.desktop.root = self.root
        self.desktop.assistant = SimpleNamespace(db=FakeConversationDb())
        self.desktop.active_conversation_id = "existing-conversation"
        self.desktop.events = None
        self.desktop.voice_on = False
        self.desktop.busy = False
        self.desktop.current_page = "Home"
        self.desktop.messages = []
        self.desktop.page_title = tk.Label(self.root, text="Home")
        self.desktop.page_title.pack()
        self.desktop.nav_buttons = {}
        self.desktop.content = tk.Frame(self.root, bg="#080d16")
        self.desktop.content.pack(fill="both", expand=True)
        self.desktop.content.grid_columnconfigure(0, weight=7, uniform="col")
        self.desktop.content.grid_columnconfigure(1, weight=4, uniform="col")
        self.desktop.content.grid_rowconfigure(0, weight=1)
        ttk.Style(self.root).theme_use("clam")
        self.callback_errors = []
        self.root.report_callback_exception = lambda exc, value, tb: self.callback_errors.append(str(value))

    def tearDown(self):
        if getattr(self, "root", None):
            try:
                self.root.destroy()
            except tk.TclError:
                pass

    def test_start_new_conversation_keeps_input_mapped_after_dashboard_layout(self):
        self.desktop._render_page("Chat")
        self.root.update()
        self.assertTrue(self.desktop.command_entry.winfo_viewable())
        self.assertTrue(self.desktop.chat.winfo_viewable())
        self.assertGreater(self.desktop.command_entry.winfo_width(), 200)

        self.desktop._new_conversation()
        self.root.update()

        self.assertTrue(self.desktop.command_entry.winfo_viewable())
        self.assertTrue(self.desktop.chat.winfo_viewable())
        self.assertTrue(self.desktop.active_conversation_id)
        self.assertIn("This is a new conversation", self.desktop.chat.get("1.0", "end"))
        self.assertEqual(len(self.desktop.content.winfo_children()), 1)
        self.assertEqual(len(self.desktop.assistant.db.created_ids), 1)
        self.assertFalse(self.callback_errors, self.callback_errors)

    def test_repeated_new_conversations_do_not_duplicate_panels_or_ids(self):
        self.desktop._render_page("Chat")
        self.root.update()

        for _ in range(3):
            self.desktop._new_conversation()
            self.root.update()
            self.assertTrue(self.desktop.command_entry.winfo_viewable())
            self.assertTrue(self.desktop.chat.winfo_viewable())
            self.assertEqual(len(self.desktop.content.winfo_children()), 1)

        self.assertEqual(len(set(self.desktop.assistant.db.created_ids)), 3)
        self.assertEqual(len(self.desktop.assistant.db.created_ids), 3)
        self.assertFalse(self.callback_errors, self.callback_errors)

    def test_existing_messages_remain_intact_and_do_not_leak_into_new_chat(self):
        saved_before = list(self.desktop.assistant.db.existing_messages)
        self.desktop._render_page("Chat")
        self.root.update()
        original_transcript = self.desktop.chat.get("1.0", "end")
        self.assertIn("Saved question from the earlier chat", original_transcript)
        self.assertIn("Saved answer from the earlier chat", original_transcript)

        self.desktop._new_conversation()
        self.root.update()
        new_transcript = self.desktop.chat.get("1.0", "end")
        self.assertIn("This is a new conversation", new_transcript)
        self.assertNotIn("Saved question from the earlier chat", new_transcript)
        self.assertNotIn("Saved answer from the earlier chat", new_transcript)
        self.assertEqual(self.desktop.assistant.db.existing_messages, saved_before)

    def test_render_failure_shows_recovery_screen_instead_of_blank_content(self):
        def fail_render():
            raise RuntimeError("test rendering failure")

        self.desktop._chat_page = fail_render
        with redirect_stdout(io.StringIO()):
            self.desktop._render_page("Chat")
        self.root.update()
        labels = []
        buttons = []

        def collect(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Label):
                    labels.append(child.cget("text"))
                if isinstance(child, tk.Button):
                    buttons.append(child.cget("text"))
                collect(child)

        collect(self.desktop.content)
        self.assertIn("Chat could not be opened", labels)
        self.assertIn("Retry", buttons)
        self.assertEqual(len(self.desktop.content.winfo_children()), 1)

    def test_send_callback_accepts_button_and_return_event_invocation(self):
        self.desktop._render_page("Chat")
        self.root.update()
        with patch("jarvius_gui.threading.Thread") as thread:
            self.desktop.command_entry.delete("1.0", "end")
            self.desktop.command_entry.insert("1.0", "button message")
            self.desktop.send_btn.invoke()
            self.assertEqual(thread.call_count, 1)

            self.desktop._set_busy(False)
            self.desktop.command_entry.delete("1.0", "end")
            self.desktop.command_entry.insert("1.0", "return message")
            self.desktop._send_command(tk.Event())

        self.assertEqual(thread.call_count, 2)
        self.assertEqual(thread.call_args_list[1].kwargs["args"][0], "return message")
        self.assertFalse(self.callback_errors, self.callback_errors)

    def test_each_assistant_response_has_an_independent_copy_button(self):
        self.desktop._render_page("Chat")
        self.desktop._append_message("Jarvius", "Second response\nwith two lines", "10:05")
        self.root.update()
        buttons = self.desktop.response_copy_buttons
        self.assertEqual(len(buttons), 2)
        self.assertTrue(all(button.cget("takefocus") for button in buttons))

        copied = []
        with patch.object(self.root, "clipboard_clear"), \
                patch.object(self.root, "clipboard_append", side_effect=copied.append), \
                patch.object(self.root, "update_idletasks"):
            buttons[0].invoke()
            self.assertEqual(copied, ["Saved answer from the earlier chat"])
            self.assertEqual(buttons[0].cget("text"), "Copied!")
            buttons[1].invoke()

        self.assertEqual(copied, [
            "Saved answer from the earlier chat",
            "Second response\nwith two lines",
        ])

    def test_copy_preserves_long_multiline_code_and_indentation_exactly(self):
        self.desktop._render_page("Chat")
        response = "```python\n" + "def example():\n    return 'ok'\n\n" * 3500 + "```\nDone."
        self.desktop._append_message("Jarvius", response, "10:06")
        self.root.update()
        copied = []
        with patch.object(self.root, "clipboard_clear"), \
                patch.object(self.root, "clipboard_append", side_effect=copied.append), \
                patch.object(self.root, "update_idletasks"):
            self.desktop.response_copy_buttons[-1].invoke()
        self.assertEqual(copied, [response])
        self.assertIn("\n    return 'ok'\n", copied[0])
        self.assertGreater(len(copied[0]), 100_000)

    def test_copy_button_handles_clipboard_failure_without_callback_error(self):
        self.desktop._render_page("Chat")
        self.root.update()
        button = self.desktop.response_copy_buttons[0]
        with patch.object(self.root, "clipboard_clear", side_effect=tk.TclError("clipboard denied")):
            button.invoke()
        self.assertEqual(button.cget("text"), "Copy failed")
        self.assertFalse(self.callback_errors, self.callback_errors)


if __name__ == "__main__":
    unittest.main()
