import os
import json
import datetime
from rich.console import Console

console = Console()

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
        try:
            with open(self.json_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            console.print(f"[bold red]Failed to save JSON chat history: {e}[/bold red]")
            return False

    def save_chat(self, mode, query, response, intent="general", topic_context=None):
        """Saves a single conversation turn into the JSON file."""
        if not query or not query.strip():
            return False

        try:
            chats = self._load_data()
            next_id = chats[-1]["id"] + 1 if chats else 1
            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            new_record = {
                "id": next_id,
                "timestamp": now_str,
                "mode": mode.upper(),
                "query": query.strip(),
                "intent": intent,
                "response": response.strip(),
                "topic_context": topic_context
            }

            chats.append(new_record)
            return self._save_data(chats)
        except Exception as e:
            console.print(f"[bold red]Failed to append chat record to JSON: {e}[/bold red]")
            return False

    def get_recent_history(self, limit=10):
        """Retrieves the most recent N conversation logs."""
        chats = self._load_data()
        return chats[-limit:] if len(chats) >= limit else chats

    def get_recent_chats(self, limit=10):
        """Alias for get_recent_history to support get_recent_chats callers."""
        return self.get_recent_history(limit=limit)

    def search_history(self, keyword, limit=15):
        """Searches conversation history in JSON file for matching keyword or phrase."""
        if not keyword or not keyword.strip():
            return []

        clean_kw = keyword.strip().lower()
        chats = self._load_data()
        
        matches = []
        for record in chats:
            q = record.get("query", "").lower()
            r = record.get("response", "").lower()
            i = record.get("intent", "").lower()

            if clean_kw in q or clean_kw in r or clean_kw in i:
                matches.append(record)

        return matches[-limit:] if len(matches) >= limit else matches

    def clear_history(self):
        """Clears all logged conversation records in JSON file."""
        return self._save_data([])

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
