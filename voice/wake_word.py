import os
import time
import threading
import numpy as np
from core.console_io import console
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

class WakeWordDetector:
    """
    Local Neural Wake-Word Engine for JARVIS (Phase 4).
    Uses pre-trained OpenWakeWord neural classifier ('hey_jarvis') running in low-power mode.
    Does NOT invoke expensive Whisper STT during wake-word listening.
    Energy-based fallback active if OpenWakeWord model package is unavailable.
    """

    def __init__(self, wake_word=None, threshold=None, device_index=None):
        self.wake_word = wake_word or Settings.WAKE_WORD
        self.aliases = Settings.WAKE_WORD_ALIASES
        self.threshold = threshold if threshold is not None else getattr(Settings, "WAKE_WORD_THRESHOLD", 0.20)
        self.sample_rate = Settings.SAMPLE_RATE
        self.device_index = device_index if device_index is not None else Settings.MICROPHONE_DEVICE_INDEX

        self._model = None
        self._engine_lock = threading.Lock()
        self.engine_name = "Energy Trigger Fallback"
        self._is_listening = False


    def load_engine(self):
        """Lazy loads OpenWakeWord ONNX neural classifier."""
        with self._engine_lock:
            if self._model is not None:
                return True
            if HAS_OPENWAKEWORD:
                try:
                    self._model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
                    self.engine_name = "OpenWakeWord Neural Engine ('hey_jarvis')"
                    console.print("[dim cyan][WakeWord] OpenWakeWord neural engine loaded ('hey_jarvis').[/dim cyan]")
                    return True
                except Exception as e:
                    console.print(f"[dim yellow][WakeWord] OpenWakeWord init notice: {type(e).__name__}. Using energy fallback.[/dim yellow]")
        return False

    def _prepare_chunk(self, audio_chunk):
        """Applies clean linear pre-amplification without distorting the temporal envelope."""
        audio = audio_chunk.astype(np.float32) * 2.0
        return np.clip(audio, -32768, 32767).astype(np.int16)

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
        target_dev_idx = self.device_index
        if target_dev_idx is None and HAS_SOUNDDEVICE:
            default_dev = sd.default.device[0]
            devices = MicrophoneManager.list_devices()
            matched = next((m for m in devices if m["index"] == default_dev), None)
            if matched and any(vk in matched["name"].lower() for vk in ["iriun", "virtual", "camo", "droidcam", "obs"]):
                best = MicrophoneManager.get_best_input_device()
                target_dev_idx = best["index"] if best else default_dev
            else:
                target_dev_idx = default_dev

        if target_dev_idx is not None:
            input_args["device"] = target_dev_idx

        try:
            with sd.InputStream(**input_args) as stream:
                while self._is_listening:
                    if (time.time() - start_time) > timeout:
                        break

                    chunk, overflow = stream.read(chunk_samples)
                    chunk_flat = chunk.flatten()

                    prepared = self._prepare_chunk(chunk_flat)

                    # 1. Neural OpenWakeWord evaluation
                    if self._model is not None:
                        try:
                            prediction = self._model.predict(prepared)
                            for model_name, score in prediction.items():
                                if score >= self.threshold:
                                    console.print(f"\n[bold green][+] [WakeWord] Neural trigger detected ('{model_name}' score: {round(score, 2)})![/bold green]")
                                    self._model.reset()
                                    return True
                        except Exception:
                            pass

                    # 2. Energy trigger fallback when model is unavailable
                    if self._model is None:
                        float_chunk = chunk_flat.astype(np.float32) / 32768.0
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
