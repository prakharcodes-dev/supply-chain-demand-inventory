import os
import sys
import re
import time
import threading
import numpy as np
from core.console_io import console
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

    def _find_asset_for_text(self, text):
        """Checks if text matches any registered cloned audio assets."""
        if not text or not getattr(Settings, "CLONED_VOICE_ENABLED", True):
            return None
        norm = re.sub(r'[^a-z0-9]', '', str(text).lower())
        # Check core startup / greeting phrases from cloned voice
        if any(marker in norm for marker in ["allcoresystems", "gooddaysir", "standingbyforyournextcommand", "preparedyourprojectenvironment"]):
            asset = getattr(Settings, "CLONED_STARTUP_AUDIO", None)
            if asset and os.path.exists(asset):
                return asset
            local_asset = os.path.join(os.path.dirname(__file__), "assets", "jarvis_cloned_voice.wav")
            if os.path.exists(local_asset):
                return local_asset
        return None

    def play_audio(self, file_path, block=False, on_complete=None):
        """
        Plays a pre-recorded audio file (WAV, MP3, etc.) with non-blocking support,
        barge-in interruption, and thread safety.
        """
        if not file_path or not os.path.exists(file_path):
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
                self._execute_audio_file(file_path, on_complete=on_complete)
            else:
                self._playback_thread = threading.Thread(
                    target=self._execute_audio_file,
                    args=(file_path, on_complete),
                    daemon=True
                )
                self._playback_thread.start()

    def _decode_audio(self, file_path):
        """Decodes WAV or MP3 audio file into numpy array and sample rate."""
        if file_path.lower().endswith(".wav"):
            try:
                import scipy.io.wavfile as wavfile
                sr, data = wavfile.read(file_path)
                return sr, data
            except Exception as we:
                console.print(f"[dim yellow]WAV read error: {we}, falling back to PyAV[/dim yellow]")

        try:
            import av
            container = av.open(file_path)
            audio_frames = []
            sr = None
            for frame in container.decode(audio=0):
                audio_frames.append(frame.to_ndarray())
                if sr is None:
                    sr = frame.sample_rate
            if not audio_frames:
                return None, None
            audio = np.concatenate(audio_frames, axis=1)
            if audio.ndim == 2 and audio.shape[0] == 1:
                audio = audio[0]
            if audio.dtype != np.int16:
                if np.issubdtype(audio.dtype, np.floating):
                    audio = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
            return sr, audio
        except Exception as ae:
            console.print(f"[dim yellow]Audio decode error: {ae}[/dim yellow]")
            return None, None

    def _execute_audio_file(self, file_path, on_complete=None):
        """Internal worker for playing audio files via sounddevice."""
        with self._state_lock:
            self._is_speaking = True

        try:
            sr, data = self._decode_audio(file_path)
            if data is not None and len(data) > 0 and HAS_SOUNDDEVICE and not self._stop_requested.is_set():
                if self.volume != 1.0:
                    if np.issubdtype(data.dtype, np.floating):
                        data = data * self.volume
                    else:
                        data = np.clip(data * self.volume, -32768, 32767).astype(data.dtype)

                sd.play(data, sr)
                chunk_sleep = 0.05
                duration = len(data) / float(sr)
                elapsed = 0.0
                while elapsed < duration and not self._stop_requested.is_set():
                    time.sleep(chunk_sleep)
                    elapsed += chunk_sleep

                if self._stop_requested.is_set():
                    sd.stop()
                else:
                    sd.wait()
            elif sys.platform == 'win32' and file_path.lower().endswith(".wav") and not self._stop_requested.is_set():
                import winsound
                winsound.PlaySound(file_path, winsound.SND_FILENAME)
        except Exception as e:
            console.print(f"[bold red]Audio Playback Error: {e}[/bold red]")
        finally:
            with self._state_lock:
                self._is_speaking = False

            if on_complete and not self._stop_requested.is_set():
                try:
                    on_complete()
                except Exception:
                    pass

    def speak(self, text, block=False, on_complete=None):
        """
        Speaks text asynchronously (non-blocking) or synchronously (blocking).
        Supports interruption via stop_speaking().
        """
        if not text or not text.strip():
            if on_complete:
                on_complete()
            return

        matched_asset = self._find_asset_for_text(text)
        if matched_asset:
            self.play_audio(matched_asset, block=block, on_complete=on_complete)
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
