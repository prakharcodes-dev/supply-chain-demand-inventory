"""Small, local-only Ollama API client with lazy model loading."""
import threading
import time
import os
from urllib.parse import urlparse

import requests

from config.settings import Settings
from core.console_io import console


class OllamaClient:
    """Checks local Ollama availability in the background and generates on demand."""

    def __init__(self):
        self.base_url = str(os.environ.get("JARVIUS_OLLAMA_URL", Settings.OLLAMA_BASE_URL)).rstrip("/")
        self.model = str(os.environ.get("JARVIUS_OLLAMA_MODEL", Settings.OLLAMA_MODEL))
        self.connect_timeout = self._timeout_value("JARVIUS_OLLAMA_CONNECT_TIMEOUT", Settings.OLLAMA_CONNECT_TIMEOUT)
        self.read_timeout = self._timeout_value("JARVIUS_OLLAMA_READ_TIMEOUT", Settings.OLLAMA_READ_TIMEOUT)
        self.keep_alive = os.environ.get("JARVIUS_OLLAMA_KEEP_ALIVE", Settings.OLLAMA_KEEP_ALIVE)
        self._status_lock = threading.Lock()
        self._generation_lock = threading.Lock()
        self._check_thread = None
        self._status = "not_checked"
        self._status_message = "Ollama availability has not been checked yet."
        self._startup_check_seconds = None
        self._first_response_reported = False

    @staticmethod
    def _timeout_value(env_name, configured_value):
        try:
            return max(0.1, float(os.environ.get(env_name, configured_value)))
        except (TypeError, ValueError):
            return 2.0 if "CONNECT" in env_name else 180.0

    def start_background_check(self):
        """Start one non-blocking API check; this never loads/downloads a model."""
        with self._status_lock:
            if self._check_thread is not None:
                return self._check_thread
            self._check_thread = threading.Thread(
                target=self._check_server, name="jarvius-ollama-check", daemon=True
            )
            self._check_thread.start()
            return self._check_thread

    def _validate_local_url(self):
        parsed = urlparse(self.base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Ollama must use a local HTTP URL (localhost or 127.0.0.1).")

    def _check_server(self):
        started = time.perf_counter()
        try:
            self._validate_local_url()
            response = requests.get(
                f"{self.base_url}/api/tags",
                timeout=(self.connect_timeout, min(self.read_timeout, 5.0)),
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("Ollama returned an invalid model list.")
            models = payload.get("models", [])
            if not isinstance(models, list):
                models = []
            available = any(
                isinstance(item, dict)
                and (item.get("name") == self.model or item.get("model") == self.model)
                for item in models
            )
            if available:
                status, message = "ready", f"Ollama is available; {self.model} is installed."
            else:
                status = "model_missing"
                message = f"Ollama is running, but {self.model} is not installed. Run: ollama pull {self.model}"
        except (requests.RequestException, ValueError) as exc:
            status = "unavailable"
            message = f"Ollama is unavailable at {self.base_url}. Start Ollama and try again. ({exc})"
        elapsed = time.perf_counter() - started
        with self._status_lock:
            self._status = status
            self._status_message = message
            self._startup_check_seconds = elapsed
        console.print(f"[dim cyan][Ollama] Background status check completed in {elapsed:.2f}s: {message} (model not loaded).[/dim cyan]")

    @property
    def status(self):
        with self._status_lock:
            return self._status, self._status_message

    def generate(self, prompt, history=None):
        """Generate one answer. Ollama loads the model on demand, never at app startup."""
        started = time.perf_counter()
        try:
            self._validate_local_url()
        except ValueError as exc:
            return f"Ollama setup issue: {exc}"

        # Serialize local model requests to avoid duplicate concurrent cold loads
        # and reduce competition with Faster-Whisper on constrained GPUs.
        messages = [{"role": "system", "content": "You are Jarvius, a concise personal assistant. Answer the user's complete request clearly. Follow requested formatting, length, sentence-count, and exact-output constraints precisely whenever possible. Do not claim to perform actions on the computer."}]
        for turn in history or []:
            if not isinstance(turn, dict):
                continue
            user_text = turn.get("user")
            assistant_text = turn.get("assistant")
            if isinstance(user_text, str) and user_text.strip() and isinstance(assistant_text, str) and assistant_text.strip():
                messages.extend((
                    {"role": "user", "content": user_text.strip()},
                    {"role": "assistant", "content": assistant_text.strip()},
                ))
        messages.append({"role": "user", "content": str(prompt)})

        with self._generation_lock:
            try:
                response = requests.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model,
                        "messages": messages,
                        "stream": False,
                        "keep_alive": self.keep_alive,
                        "options": {"num_ctx": 2048, "num_predict": 256},
                    },
                    timeout=(self.connect_timeout, self.read_timeout),
                )
                if response.status_code == 404:
                    with self._status_lock:
                        self._status = "model_missing"
                        self._status_message = f"Ollama model {self.model} is not installed. Run: ollama pull {self.model}"
                    return self._status_message
                response.raise_for_status()
                payload = response.json()
                message = payload.get("message", {}) if isinstance(payload, dict) else {}
                content = message.get("content", "") if isinstance(message, dict) else ""
                answer = content.strip() if isinstance(content, str) else ""
                if not answer:
                    return "Ollama returned an empty answer. Please try again."
                with self._status_lock:
                    self._status = "ready"
                    self._status_message = f"Ollama is available; {self.model} is installed."
                    if not self._first_response_reported:
                        self._first_response_reported = True
                        elapsed = time.perf_counter() - started
                        console.print(f"[bold cyan][Ollama] First AI response ready in {elapsed:.2f}s (includes any cold model load).[/bold cyan]")
                return answer
            except requests.ConnectTimeout:
                message = "Ollama did not respond in time. It may be starting; please try again."
            except requests.ConnectionError:
                message = "I can't reach Ollama on this computer. Start Ollama, then try your question again."
            except requests.ReadTimeout:
                message = "Ollama is taking longer than expected to answer. The model may still be loading; please try again."
            except requests.RequestException as exc:
                message = f"Ollama request failed: {exc}"
            except (ValueError, KeyError, TypeError):
                message = "Ollama returned an invalid response. Please try again."
            with self._status_lock:
                self._status = "unavailable"
                self._status_message = message
            return message
