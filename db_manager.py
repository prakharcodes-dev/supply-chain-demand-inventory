import os
import json
import datetime
import re
import threading
import uuid
from contextlib import contextmanager
from core.console_io import console
from core.input_quality import validate_voice_transcript

class DatabaseManager:
    """
    Conversation History Manager for JARVIUS (JSON File Storage).
    Logs all user interactions in JSON format (`jarvius_history.json`),
    supports keyword searching, loading past chats, and maintaining persistence across sessions.
    """

    def __init__(self, json_path="jarvius_history.json"):
        if not os.path.isabs(json_path):
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.json_path = os.path.join(base_dir, json_path)
        else:
            self.json_path = json_path

        self.undo_path = self.json_path + ".undo.json"
        self._lock = threading.RLock()
        self._active_conversation_id = None
        self._conversation_local = threading.local()
        
        self._init_file()

    def _init_file(self):
        """Creates the JSON file if it does not exist."""
        if not os.path.exists(self.json_path):
            self._save_data([])

    def _load_data(self):
        """Loads and parses JSON chat history."""
        try:
            if not os.path.exists(self.json_path):
                return []
            with open(self.json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception as e:
            console.print(f"[bold yellow]JSON History Load Warning: {e}. Re-initializing history file.[/bold yellow]")
            return []

    def _save_data(self, data):
        """Writes chat history list to JSON file."""
        temp_path = self.json_path + ".tmp"
        with self._lock:
            try:
                with open(temp_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                os.replace(temp_path, self.json_path)
                return True
            except Exception as e:
                console.print(f"[bold red]Failed to save JSON chat history: {e}[/bold red]")
                try:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                except OSError:
                    pass
                return False

    def save_chat(self, mode, query, response, intent="general", topic_context=None):
        """Saves a single conversation turn into the JSON file."""
        if not query or not query.strip():
            return False

        with self._lock:
            try:
                chats = self._load_data()
                next_id = chats[-1]["id"] + 1 if chats else 1
                now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conversation_id = self.active_conversation_id
                if not conversation_id:
                    self.start_conversation()
                    conversation_id = self.active_conversation_id

                new_record = {
                    "id": next_id,
                    "timestamp": now_str,
                    "mode": mode.upper(),
                    "query": query.strip(),
                    "intent": intent,
                    "response": response.strip(),
                    "user_message": {"type": "user_message", "content": query.strip()},
                    "assistant_message": {
                        "type": "assistant_response" if intent in {"general_topic", "greeting", "ollama_error", "project_implementation", "project_error", "project_test"} else "tool_result",
                        "content": response.strip(),
                    },
                    "code_artifacts": [
                        {"language": match.group(1).strip(), "content": match.group(2).rstrip("\n")}
                        for match in re.finditer(r"```([^\n`]*)\n([\s\S]*?)```", response or "")
                    ],
                    "topic_context": topic_context,
                    "conversation_id": conversation_id,
                }

                chats.append(new_record)
                return self._save_data(chats)
            except Exception as e:
                console.print(f"[bold red]Failed to append chat record to JSON: {e}[/bold red]")
                return False

    def get_recent_history(self, limit=10):
        """Retrieves the most recent N conversation logs."""
        chats = [record for record in self._load_data() if self._displayable_record(record)]
        return chats[-limit:] if len(chats) >= limit else chats

    @staticmethod
    def _displayable_record(record):
        if not isinstance(record, dict):
            return False
        if str(record.get("mode", "")).upper() != "VOICE":
            return True
        accepted, _ = validate_voice_transcript(record.get("query", record.get("user", "")))
        return accepted is not None

    def get_recent_chats(self, limit=10):
        """Alias for get_recent_history to support get_recent_chats callers."""
        return self.get_recent_history(limit=limit)

    def start_conversation(self, conversation_id=None):
        self._active_conversation_id = conversation_id or uuid.uuid4().hex
        return self._active_conversation_id

    @property
    def active_conversation_id(self):
        return getattr(self._conversation_local, "conversation_id", self._active_conversation_id)

    @contextmanager
    def conversation_scope(self, conversation_id):
        missing = object()
        previous = getattr(self._conversation_local, "conversation_id", missing)
        self._conversation_local.conversation_id = conversation_id
        try:
            yield
        finally:
            if previous is missing:
                del self._conversation_local.conversation_id
            else:
                self._conversation_local.conversation_id = previous

    @staticmethod
    def _conversation_title(query):
        line = " ".join(str(query or "").split())
        return line[:64] + ("…" if len(line) > 64 else "") or "New conversation"

    def get_conversations(self, search="", limit=100):
        records = self._load_data()
        groups = {}
        legacy_id = None
        legacy_time = None
        for record in records:
            if not isinstance(record, dict):
                continue
            if not self._displayable_record(record):
                continue
            timestamp = str(record.get("timestamp") or "")
            stored_id = record.get("conversation_id")
            if stored_id:
                key = str(stored_id)
                legacy_id = None
                legacy_time = None
            else:
                try:
                    parsed_time = datetime.datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    parsed_time = None
                if legacy_id is None or parsed_time is None or legacy_time is None or parsed_time.date() != legacy_time.date() or (parsed_time - legacy_time).total_seconds() > 1800:
                    legacy_id = f"legacy-{record.get('id', len(groups) + 1)}"
                key = legacy_id
                legacy_time = parsed_time
            group = groups.setdefault(key, {"id": key, "messages": [], "title": "", "preview": "", "last_activity": timestamp})
            query = record.get("query") or record.get("user") or ""
            response = record.get("response") or record.get("jarvis") or ""
            if not group["title"]:
                group["title"] = self._conversation_title(query)
            group["messages"].append({
                "id": record.get("id"),
                "timestamp": timestamp,
                "mode": record.get("mode", "TEXT"),
                "query": query,
                "response": response,
                "intent": record.get("intent", "general"),
            })
            group["last_activity"] = timestamp
            group["preview"] = " ".join(str(response).split())[:120]

        items = list(groups.values())
        needle = str(search or "").strip().casefold()
        if needle:
            items = [item for item in items if needle in item["title"].casefold() or any(
                needle in str(message["query"]).casefold() or needle in str(message["response"]).casefold()
                for message in item["messages"]
            )]
        items.sort(key=lambda item: item["last_activity"], reverse=True)
        return items[:max(0, int(limit))]

    def get_conversation(self, conversation_id):
        return next((item for item in self.get_conversations(limit=10000) if item["id"] == str(conversation_id)), None)

    def get_recent_conversation_history(self, limit=4, conversation_id=None):
        try:
            limit = max(0, int(limit))
        except (TypeError, ValueError):
            limit = 4
        if limit == 0:
            return []
        turns = []
        if conversation_id:
            conversation = self.get_conversation(conversation_id)
            candidates = conversation["messages"] if conversation else []
        else:
            candidates = self._load_data()
        for record in candidates:
            if not isinstance(record, dict) or record.get("intent") not in {"general_topic", "project_implementation"}:
                continue
            if not self._displayable_record(record):
                continue
            user_text = record.get("query") or record.get("user")
            assistant_text = record.get("response") or record.get("jarvis")
            if (
                isinstance(user_text, str) and user_text.strip()
                and isinstance(assistant_text, str) and assistant_text.strip()
                and not assistant_text.startswith((
                    "I can't reach Ollama", "Ollama is taking", "Ollama did not",
                    "Ollama model ", "Ollama setup issue", "Ollama returned",
                    "Ollama request failed",
                ))
            ):
                turns.append({"user": user_text.strip(), "assistant": assistant_text.strip()})
        return turns[-limit:]

    def search_history(self, keyword, limit=15):
        """Searches conversation history in JSON file for matching keyword or phrase."""
        if not keyword or not keyword.strip():
            return []

        clean_kw = keyword.strip().lower()
        chats = self._load_data()
        
        matches = []
        for record in chats:
            if not self._displayable_record(record):
                continue
            q = record.get("query", "").lower()
            r = record.get("response", "").lower()
            i = record.get("intent", "").lower()

            if clean_kw in q or clean_kw in r or clean_kw in i:
                matches.append(record)

        return matches[-limit:] if len(matches) >= limit else matches

    def clear_history(self):
        """Backs up and clears conversation history so the action can be undone."""
        with self._lock:
            chats = self._load_data()
            try:
                with open(self.undo_path, 'w', encoding='utf-8') as f:
                    json.dump(chats, f, indent=2, ensure_ascii=False)
            except Exception as e:
                console.print(f"[bold red]Could not create history undo backup: {e}[/bold red]")
                return False
            return self._save_data([])

    def undo_clear_history(self):
        """Restores the most recent history snapshot created by clear_history."""
        with self._lock:
            if not os.path.exists(self.undo_path):
                return False, "There is no recent history clear to undo."
            try:
                with open(self.undo_path, 'r', encoding='utf-8') as f:
                    backup = json.load(f)
                if not isinstance(backup, list):
                    return False, "The history backup is invalid, so nothing was restored."
                newer = self._load_data()
                restored = backup + newer
                for record_id, record in enumerate(restored, 1):
                    record["id"] = record_id
                if not self._save_data(restored):
                    return False, "I couldn't restore the history backup."
                os.remove(self.undo_path)
                return True, f"Restored {len(backup)} earlier entries and kept {len(newer)} newer entries."
            except Exception as e:
                console.print(f"[bold red]History restore failed: {e}[/bold red]")
                return False, "I couldn't restore the history backup."

    def get_stats(self):
        """Returns total conversation count and mode breakdown from JSON file."""
        chats = self._load_data()
        total = len(chats)
        voice_cnt = sum(1 for c in chats if c.get("mode") == "VOICE")
        text_cnt = sum(1 for c in chats if c.get("mode") == "TEXT")

        return {
            "total_chats": total,
            "voice_chats": voice_cnt,
            "text_chats": text_cnt
        }

if __name__ == "__main__":
    db = DatabaseManager()
    db.save_chat("TEXT", "hello jarvius", "Hello! How can I assist you today?", intent="greeting")
    db.save_chat("VOICE", "analyze system", "System health is OPTIMAL. CPU is 12%. RAM is 45%.", intent="system_health")
    print("Recent History:", len(db.get_recent_history(5)))
    print("Search Result:", len(db.search_history("system")))
    print("Stats:", db.get_stats())
