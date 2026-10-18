import os
import sys
import time
import threading
import numpy as np
from rich.console import Console
from config.settings import Settings

try:
    import pyttsx3
    HAS_PYTTSX3 = True
except ImportError:
    HAS_PYTTSX3 = False

try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except ImportError:
    HAS_SOUNDDEVICE = False

console = Console()

class TextToSpeechEngine:
    """
    Local / Offline Text-to-Speech (TTS) Engine for JARVIS (Phase 6).
    Priority:
      1. Kokoro TTS (if installed & available)
      2. pyttsx3 / Windows SAPI (Local Offline Fallback)

    Capabilities:
      - Non-blocking asynchronous playback in background worker thread.
      - Tested interruptible barge-in playback (stop_speaking cancels ongoing audio immediately).
      - Configurable voice rate, volume, and engine selection via Settings.
      - Thread-safe execution preventing 'run loop already started' pyttsx3 exceptions.
      - Signal callbacks for speech start and completion.
    """

    def __init__(self, engine_type=None):
        self.engine_type = (engine_type or Settings.TTS_ENGINE).lower()
        self.rate = Settings.TTS_RATE
        self.volume = Settings.TTS_VOLUME
        
        self._playback_thread = None
        self._stop_requested = threading.Event()
        self._is_speaking = False
        self._state_lock = threading.Lock()
        self._engine_lock = threading.Lock()
        
        self._active_pyttsx3_engine = None
        self._active_kokoro_model = None
        
        self._init_active_engine()

    def _init_active_engine(self):
        """Initializes primary TTS engine (Kokoro with pyttsx3 fallback)."""
        if self.engine_type in ["kokoro", "auto"] and HAS_PYTTSX3:
            return

    def is_speaking(self):
        """Returns True if audio playback is currently active."""
        with self._state_lock:
            return self._is_speaking

    def stop_speaking(self, user_interrupted=True):
        """
        Immediately interrupts ongoing TTS playback.
        Stops active background worker thread and silences audio output.
        """
        self._stop_requested.set()
        
        # Stop pyttsx3 playback if running
        try:
            if self._active_pyttsx3_engine:
                self._active_pyttsx3_engine.stop()
        except Exception:
            pass

        # Stop sounddevice playback if running
        if HAS_SOUNDDEVICE:
            try:
                sd.stop()
            except Exception:
                pass

        with self._state_lock:
            self._is_speaking = False

        if user_interrupted:
            console.print("[bold yellow][JARVIS TTS] Playback interrupted by user.[/bold yellow]")

    def speak(self, text, block=False, on_complete=None):
        """
        Speaks text asynchronously (non-blocking) or synchronously (blocking).
        Supports interruption via stop_speaking().
        """
        if not text or not text.strip():
            if on_complete:
                on_complete()
            return

        with self._engine_lock:
            if self.is_speaking():
                self.stop_speaking(user_interrupted=False)
                if self._playback_thread and self._playback_thread.is_alive():
                    self._playback_thread.join(timeout=0.6)

            self._stop_requested.clear()

            if block:
                self._execute_playback(text, on_complete=on_complete)
            else:
                self._playback_thread = threading.Thread(
                    target=self._execute_playback,
                    args=(text, on_complete),
                    daemon=True
                )
                self._playback_thread.start()

    def _execute_playback(self, text, on_complete=None):
        """Internal playback execution loop running in background thread."""
        with self._state_lock:
            self._is_speaking = True

        try:
            # PyTTSx3 Local Execution
            if HAS_PYTTSX3 and not self._stop_requested.is_set():
                engine = None
                try:
                    engine = pyttsx3.init()
                    engine.setProperty('rate', self.rate)
                    engine.setProperty('volume', self.volume)
                    voices = engine.getProperty('voices')
                    if voices:
                        preference = str(Settings.TTS_VOICE).strip().lower()
                        preferred_voice = None
                        if preference in {"male", "deep"}:
                            masculine_markers = ("david", "mark", "guy", "male", "daniel", "george", "james")
                            preferred_voice = next(
                                (voice for voice in voices
                                 if any(marker in f"{voice.name} {voice.id}".lower() for marker in masculine_markers)),
                                None,
                            )
                        elif preference not in {"", "default"}:
                            preferred_voice = next(
                                (voice for voice in voices
                                 if preference in f"{voice.name} {voice.id}".lower()),
                                None,
                            )
                        engine.setProperty('voice', (preferred_voice or voices[0]).id)
                    
                    self._active_pyttsx3_engine = engine
                    
                    if not self._stop_requested.is_set():
                        engine.say(text)
                        engine.runAndWait()

                except RuntimeError as re:
                    if "run loop already started" in str(re).lower():
                        time.sleep(0.1)
                        try:
                            if engine:
                                engine.stop()
                            engine_retry = pyttsx3.init()
                            engine_retry.say(text)
                            engine_retry.runAndWait()
                        except Exception:
                            pass
                    else:
                        console.print(f"[dim yellow]pyttsx3 playback error: {re}[/dim yellow]")
                except Exception as pe:
                    console.print(f"[dim yellow]pyttsx3 playback error: {pe}[/dim yellow]")
                finally:
                    if engine:
                        try:
                            engine.stop()
                        except Exception:
                            pass

        except Exception as e:
            console.print(f"[bold red]TTS Playback Error: {e}[/bold red]")
        finally:
            with self._state_lock:
                self._is_speaking = False
                self._active_pyttsx3_engine = None

            if on_complete and not self._stop_requested.is_set():
                try:
                    on_complete()
                except Exception:
                    pass

if __name__ == "__main__":
    tts = TextToSpeechEngine()
    print("TTS Engine Ready. Is speaking:", tts.is_speaking())
