import sys
import time
import threading
import os
from rich.console import Console

_raw_console = Console()
_lock = threading.Lock()
_active_prompt = ""
_active_buffer = []
_in_cli_input = False

def set_cli_input_state(prompt, buffer_list, is_active):
    global _active_prompt, _active_buffer, _in_cli_input
    with _lock:
        _active_prompt = prompt
        _active_buffer = buffer_list
        _in_cli_input = is_active

def is_user_actively_typing():
    with _lock:
        return _in_cli_input and len(_active_buffer) > 0

def safe_console_print(*args, **kwargs):
    """
    Thread-safe console print helper for Rich output.
    Ensures background threads never corrupt active CLI input lines on terminal.
    """
    if not os.environ.get("JARVIUS_DEBUG"):
        message = " ".join(str(arg) for arg in args).casefold()
        if os.environ.get("JARVIUS_GUI_MODE"):
            essential_markers = ("error", "failed", "failure", "unavailable", "warning", "could not", "cannot", "can't", "not found")
            if not any(marker in message for marker in essential_markers):
                return
        routine_markers = (
            "[jarvis state]", "invalid transition blocked", "[stt] loading faster-whisper",
            "[wakeword] openwakeword neural engine loaded", "[ollama] background status check completed",
            "[ollama] first ai response ready", "preparing conversational response",
            "command received (", "jarvis advanced voice pipeline started",
            "jarvis voice pipeline stopped", "listening (speak now)", "speech detected! recording",
            "end of speech detected. processing", "stt latency:",
        )
        if any(marker in message for marker in routine_markers):
            return
    with _lock:
        if _in_cli_input:
            typed_str = "".join(_active_buffer)
            line_len = len(_active_prompt) + len(typed_str) + 5
            sys.stdout.write('\r' + ' ' * line_len + '\r')
            sys.stdout.flush()
            
            _raw_console.print(*args, **kwargs)
            
            sys.stdout.write(_active_prompt + typed_str)
            sys.stdout.flush()
        else:
            _raw_console.print(*args, **kwargs)

class ThreadSafeConsole:
    """
    Thread-Safe Proxy for Rich Console.
    Delegates all Rich Console methods (clear, rule, status, input, etc.)
    and intercepts print() to use thread-safe line protection during CLI input.
    """
    def __init__(self, raw_console=None):
        self._raw_console = raw_console or _raw_console

    def print(self, *args, **kwargs):
        safe_console_print(*args, **kwargs)

    def clear(self, *args, **kwargs):
        with _lock:
            self._raw_console.clear(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._raw_console, name)

console = ThreadSafeConsole()

def safe_cli_input(prompt="\n[JARVIUS CLI] > "):
    """
    Thread-safe non-corrupting terminal input reader for Windows CLI.
    """
    buf = []
    set_cli_input_state(prompt.lstrip('\n'), buf, True)
    
    with _lock:
        sys.stdout.write(prompt)
        sys.stdout.flush()

    try:
        if sys.platform == 'win32':
            import msvcrt
            while True:
                if msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    with _lock:
                        if ch in ('\r', '\n'):
                            sys.stdout.write('\n')
                            sys.stdout.flush()
                            return "".join(buf).strip()
                        elif ch == '\x08':  # Backspace
                            if buf:
                                buf.pop()
                                sys.stdout.write('\b \b')
                                sys.stdout.flush()
                        elif ch in ('\x00', '\xe0'):  # Arrow / Function keys prefix
                            if msvcrt.kbhit():
                                msvcrt.getwch()  # Consume key code
                        elif ch == '\x03':  # Ctrl+C
                            raise KeyboardInterrupt
                        elif ord(ch) >= 32:  # Printable ASCII / Unicode
                            buf.append(ch)
                            sys.stdout.write(ch)
                            sys.stdout.flush()
                time.sleep(0.01)
        else:
            return input(prompt).strip()
    finally:
        set_cli_input_state("", [], False)
