import threading
from enum import Enum, auto
from core.console_io import console, safe_console_print

class VoiceState(Enum):
    IDLE = auto()
    WAITING_FOR_WAKE = auto()
    LISTENING = auto()
    PROCESSING = auto()
    EXECUTING = auto()
    SPEAKING = auto()
    CONVERSATION = auto()
    INTERRUPTED = auto()
    ERROR = auto()

class StateManager:
    """
    Thread-Safe 8-State Voice Machine for JARVIS.
    Enforces validated transitions across IDLE, WAITING_FOR_WAKE, LISTENING, PROCESSING, EXECUTING, SPEAKING, CONVERSATION, INTERRUPTED, and ERROR.
    Prevents invalid transitions, race conditions, concurrent recordings, or simultaneous playback.
    """

    ALLOWED_TRANSITIONS = {
        VoiceState.IDLE: [VoiceState.WAITING_FOR_WAKE, VoiceState.LISTENING, VoiceState.ERROR],
        VoiceState.WAITING_FOR_WAKE: [VoiceState.LISTENING, VoiceState.SPEAKING, VoiceState.IDLE, VoiceState.ERROR],
        VoiceState.LISTENING: [VoiceState.PROCESSING, VoiceState.IDLE, VoiceState.INTERRUPTED, VoiceState.ERROR],
        VoiceState.PROCESSING: [VoiceState.EXECUTING, VoiceState.SPEAKING, VoiceState.WAITING_FOR_WAKE, VoiceState.IDLE, VoiceState.ERROR],
        VoiceState.EXECUTING: [VoiceState.SPEAKING, VoiceState.IDLE, VoiceState.ERROR],
        VoiceState.SPEAKING: [VoiceState.CONVERSATION, VoiceState.IDLE, VoiceState.INTERRUPTED, VoiceState.LISTENING, VoiceState.ERROR],
        VoiceState.CONVERSATION: [VoiceState.LISTENING, VoiceState.SPEAKING, VoiceState.WAITING_FOR_WAKE, VoiceState.IDLE, VoiceState.ERROR],
        VoiceState.INTERRUPTED: [VoiceState.IDLE, VoiceState.LISTENING, VoiceState.WAITING_FOR_WAKE, VoiceState.ERROR],
        VoiceState.ERROR: [VoiceState.IDLE, VoiceState.WAITING_FOR_WAKE, VoiceState.LISTENING]
    }

    def __init__(self, initial_state=VoiceState.IDLE):
        self._state = initial_state
        self._lock = threading.Lock()
        self._callbacks = []

    @property
    def current_state(self):
        with self._lock:
            return self._state

    def add_callback(self, callback_fn):
        """Registers a listener callback function(old_state, new_state)."""
        if callable(callback_fn) and callback_fn not in self._callbacks:
            self._callbacks.append(callback_fn)

    def transition_to(self, new_state, reason=None):
        """
        Safely transitions to a new state if valid.
        Returns True if transition succeeded, False otherwise.
        """
        with self._lock:
            old_state = self._state
            if old_state == new_state:
                return True

            allowed = self.ALLOWED_TRANSITIONS.get(old_state, [])
            if new_state not in allowed:
                console.print(f"[dim yellow][JARVIS State] Invalid transition blocked: {old_state.name} -> {new_state.name}[/dim yellow]")
                return False

            self._state = new_state
            state_desc = f"{new_state.name}" + (f" ({reason})" if reason else "")
            console.print(f"[dim cyan][JARVIS State] {old_state.name} -> {state_desc}[/dim cyan]")

        # Dispatch callbacks outside lock to prevent deadlock
        for callback in self._callbacks:
            try:
                callback(old_state, new_state)
            except Exception as e:
                console.print(f"[dim yellow]State callback error: {e}[/dim yellow]")

        return True

    def is_listening(self):
        return self.current_state in [VoiceState.LISTENING, VoiceState.CONVERSATION]

    def is_speaking(self):
        return self.current_state == VoiceState.SPEAKING

    def is_processing(self):
        return self.current_state in [VoiceState.PROCESSING, VoiceState.EXECUTING]

    def is_idle(self):
        return self.current_state in [VoiceState.IDLE, VoiceState.WAITING_FOR_WAKE]

    def force_reset(self, target_state=VoiceState.IDLE):
        """Forces state back to IDLE or WAITING_FOR_WAKE in emergency recovery."""
        with self._lock:
            old_state = self._state
            self._state = target_state
            console.print(f"[bold yellow][JARVIS State] Forced reset to {target_state.name}.[/bold yellow]")
        
        for callback in self._callbacks:
            try:
                callback(old_state, target_state)
            except Exception:
                pass

if __name__ == "__main__":
    sm = StateManager()
    print("Current State:", sm.current_state)
    sm.transition_to(VoiceState.WAITING_FOR_WAKE)
    sm.transition_to(VoiceState.LISTENING)
    sm.transition_to(VoiceState.PROCESSING)
    sm.transition_to(VoiceState.EXECUTING)
    sm.transition_to(VoiceState.SPEAKING)
    sm.transition_to(VoiceState.CONVERSATION)
    sm.transition_to(VoiceState.IDLE)
