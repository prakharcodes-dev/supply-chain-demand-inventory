import os
import time
import numpy as np
from rich.console import Console
from config.settings import Settings
from voice.microphone import MicrophoneManager

try:
    from openwakeword.model import Model
    HAS_OPENWAKEWORD = True
except ImportError:
    HAS_OPENWAKEWORD = False

try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except ImportError:
    HAS_SOUNDDEVICE = False

console = Console()

class WakeWordDetector:
    """
    Local Neural Wake-Word Engine for JARVIS (Phase 4).
    Uses pre-trained OpenWakeWord neural classifier ('hey_jarvis') running in low-power mode.
    Does NOT invoke expensive Whisper STT during wake-word listening.
    Energy-based fallback active if OpenWakeWord model package is unavailable.
    """

    def __init__(self, wake_word=None, threshold=0.3, device_index=None):
        self.wake_word = wake_word or Settings.WAKE_WORD
        self.aliases = Settings.WAKE_WORD_ALIASES
        self.threshold = threshold
        self.sample_rate = Settings.SAMPLE_RATE
        
        # Auto-select physical hardware microphone if device_index is not explicitly specified
        if device_index is None and Settings.MICROPHONE_DEVICE_INDEX is None:
            best_dev = MicrophoneManager.get_best_input_device()
            self.device_index = best_dev["index"] if best_dev else None
        else:
            self.device_index = device_index if device_index is not None else Settings.MICROPHONE_DEVICE_INDEX

        self._model = None
        self.engine_name = "Energy Trigger Fallback"
        self._is_listening = False

        self.load_engine()

    def load_engine(self):
        """Lazy loads OpenWakeWord ONNX neural classifier."""
        if HAS_OPENWAKEWORD:
            try:
                self._model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
                self.engine_name = "OpenWakeWord Neural Engine ('hey_jarvis')"
                console.print(f"[dim cyan][WakeWord] OpenWakeWord neural engine loaded ('hey_jarvis').[/dim cyan]")
                return True
            except Exception as e:
                console.print(f"[dim yellow][WakeWord] OpenWakeWord init notice: {e}. Using energy fallback.[/dim yellow]")
        return False

    def _boost_chunk(self, audio_chunk):
        """Applies dynamic volume pre-amplification to audio frame."""
        audio = audio_chunk.astype(np.float32)
        if np.max(np.abs(audio)) > 1.0:
            audio = audio / 32768.0

        max_amp = np.max(np.abs(audio))
        if max_amp > 1e-4:
            target_peak = 0.85
            gain = min(target_peak / max_amp, 10.0)
            audio = audio * gain

        return (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16)

    def detect_wake_word_sync(self, timeout=2.0):
        """
        Synchronously monitors microphone stream in low-power mode for wake word.
        Returns True if wake word is detected within timeout, False otherwise.
        """
        if not HAS_SOUNDDEVICE:
            return False

        chunk_samples = 1280  # 80ms audio frames for OpenWakeWord
        start_time = time.time()
        self._is_listening = True

        input_args = {
            "samplerate": self.sample_rate,
            "channels": 1,
            "dtype": 'int16',
            "blocksize": chunk_samples
        }
        if self.device_index is not None:
            input_args["device"] = self.device_index

        try:
            with sd.InputStream(**input_args) as stream:
                while self._is_listening:
                    if (time.time() - start_time) > timeout:
                        break

                    chunk, overflow = stream.read(chunk_samples)
                    chunk_flat = chunk.flatten()

                    boosted = self._boost_chunk(chunk_flat)

                    # 1. Neural OpenWakeWord evaluation
                    if self._model is not None:
                        try:
                            prediction = self._model.predict(boosted)
                            for model_name, score in prediction.items():
                                if score >= self.threshold:
                                    console.print(f"\n[bold green][+] [WakeWord] Neural trigger detected ('{model_name}' score: {round(score, 2)})![/bold green]")
                                    self._model.reset()
                                    return True
                        except Exception:
                            pass

                    # Energy is only a fallback when the neural detector could
                    # not be initialized; it must not bypass a failed neural score.
                    if self._model is None:
                        float_chunk = boosted.astype(np.float32) / 32768.0
                        energy = float(np.sqrt(np.mean(float_chunk ** 2)))
                        if energy > (Settings.VAD_SENSITIVITY * 4.0):
                            time.sleep(0.05)
                            return True

            return False

        except Exception as e:
            return False
        finally:
            self._is_listening = False

    def listen_for_wake_word(self, timeout=2.0):
        """Alias for detect_wake_word_sync."""
        return self.detect_wake_word_sync(timeout=timeout)

    def stop_listening(self):
        """Stops active wake-word listening loop."""
        self._is_listening = False

if __name__ == "__main__":
    ww = WakeWordDetector()
    print("WakeWord Engine:", ww.engine_name)
