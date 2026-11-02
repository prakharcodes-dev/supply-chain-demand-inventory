import os
import sys
import io
import time
import threading
import wave
import numpy as np
from core.console_io import console
from config.settings import Settings

# Ensure DLL path environment setup for CTranslate2 / CUDA cuBLAS DLLs on Windows
if sys.platform == 'win32':
    try:
        venv_base = os.path.dirname(os.path.dirname(sys.executable))
        site_packages = os.path.join(venv_base, 'Lib', 'site-packages')
        dll_paths = [
            os.path.join(site_packages, 'ctranslate2'),
            os.path.join(site_packages, 'torch', 'lib'),
            os.path.join(site_packages, 'nvidia', 'cublas', 'bin'),
            os.path.join(site_packages, 'nvidia', 'cudnn', 'bin'),
        ]
        for p in dll_paths:
            if os.path.exists(p):
                os.environ['PATH'] = p + os.pathsep + os.environ.get('PATH', '')
                if hasattr(os, 'add_dll_directory'):
                    try:
                        os.add_dll_directory(p)
                    except Exception:
                        pass
        # Add virtualenv Library/bin if present
        lib_bin = os.path.join(venv_base, 'Library', 'bin')
        if os.path.exists(lib_bin):
            os.environ['PATH'] = lib_bin + os.pathsep + os.environ.get('PATH', '')
            if hasattr(os, 'add_dll_directory'):
                try:
                    os.add_dll_directory(lib_bin)
                except Exception:
                    pass
    except Exception:
        pass

try:
    from faster_whisper import WhisperModel
    HAS_WHISPER = True
except ImportError:
    HAS_WHISPER = False

try:
    import speech_recognition as sr
    HAS_SR = True
except ImportError:
    HAS_SR = False

class SpeechToTextEngine:
    """
    GPU-Accelerated Speech-to-Text Engine for JARVIS (Phase 5).
    Features:
    - Cached singleton model loading (loads model ONCE, never reloads per command).
    - CUDA GPU acceleration on NVIDIA RTX 3050 (float16) with automatic CPU fallback (int8).
    - Custom Initial Prompt Vocabulary Injection (biases Whisper logits toward JARVIS terms).
    - Configurable STT model selection (default: "small.en").
    - Explicit language lock to eliminate language auto-detect misclassifications.
    """

    _cached_model = None
    _cached_model_params = None
    _model_lock = threading.Lock()

    def __init__(self, model_size=None, device=None, language=None):
        self.model_size = model_size or Settings.STT_MODEL
        self.preferred_device = device or Settings.STT_DEVICE
        self.language = language or Settings.STT_LANGUAGE
        self.device = "cpu"
        self.compute_type = "int8"
        self._cuda_available = None

    def _has_cuda_device(self):
        """Checks for CUDA availability; model initialization verifies runtime support."""
        if self._cuda_available is not None:
            return self._cuda_available

        if not HAS_WHISPER:
            self._cuda_available = False
            return False

        try:
            import ctranslate2
            self._cuda_available = ctranslate2.get_cuda_device_count() > 0
            return self._cuda_available
        except Exception:
            self._cuda_available = False
            return False

    def _determine_device_and_compute(self):
        """Determines whether CUDA float16 or CPU int8 should be used."""
        if self.preferred_device == "cpu":
            return "cpu", Settings.STT_COMPUTE_TYPE_CPU

        if self._has_cuda_device():
            return "cuda", Settings.STT_COMPUTE_TYPE_GPU

        return "cpu", Settings.STT_COMPUTE_TYPE_CPU

    @staticmethod
    def _validate_audio(wav_io):
        """Reject malformed, effectively silent, and too-short WAV input before decoding."""
        try:
            if hasattr(wav_io, "getvalue"):
                payload = wav_io.getvalue()
            else:
                current = wav_io.tell() if hasattr(wav_io, "tell") else 0
                if hasattr(wav_io, "seek"):
                    wav_io.seek(0)
                payload = wav_io.read()
                if hasattr(wav_io, "seek"):
                    wav_io.seek(current)
            with wave.open(io.BytesIO(payload), "rb") as audio:
                channels = audio.getnchannels()
                width = audio.getsampwidth()
                frames = audio.getnframes()
                rate = audio.getframerate()
                if channels < 1 or rate < 1 or frames < 1:
                    return "Audio contains no samples."
                if frames / rate < 0.1:
                    return "Audio is too short to transcribe."
                if width != 2:
                    return "Audio must be 16-bit PCM WAV."
                samples = np.frombuffer(audio.readframes(frames), dtype="<i2")
                if samples.size == 0 or float(np.sqrt(np.mean((samples.astype(np.float32) / 32768.0) ** 2))) < 0.00005:
                    return "Audio is silent."
        except (wave.Error, EOFError, OSError, ValueError, TypeError):
            return "Audio is not a valid PCM WAV recording."
        return None

    def load_model(self):
        """Loads the shared Faster-Whisper model once, safely across voice threads."""
        with SpeechToTextEngine._model_lock:
            return self._load_model_locked()

    def _load_model_locked(self):
        """Loads and caches the Faster-Whisper model singleton."""
        if not HAS_WHISPER:
            console.print("[bold red]faster-whisper package unavailable.[/bold red]")
            return None

        target_device, target_compute = self._determine_device_and_compute()
        cache_key = (self.model_size, target_device, target_compute)

        if SpeechToTextEngine._cached_model is not None and SpeechToTextEngine._cached_model_params == cache_key:
            self.device = target_device
            self.compute_type = target_compute
            return SpeechToTextEngine._cached_model

        # A prior CUDA initialization failure has already loaded this same
        # model on CPU. Reuse it instead of retrying CUDA and reloading per turn.
        cpu_fallback_key = (self.model_size, "cpu", Settings.STT_COMPUTE_TYPE_CPU)
        if (
            target_device == "cuda"
            and SpeechToTextEngine._cached_model is not None
            and SpeechToTextEngine._cached_model_params == cpu_fallback_key
        ):
            self.device = "cpu"
            self.compute_type = Settings.STT_COMPUTE_TYPE_CPU
            return SpeechToTextEngine._cached_model

        if target_device == "cuda":
            try:
                console.print(f"[dim cyan][STT] Loading Faster-Whisper on NVIDIA RTX 3050 CUDA GPU (model: '{self.model_size}', compute: '{target_compute}')...[/dim cyan]")
                model = WhisperModel(self.model_size, device="cuda", compute_type=target_compute)
                SpeechToTextEngine._cached_model = model
                SpeechToTextEngine._cached_model_params = cache_key
                self.device = "cuda"
                self.compute_type = target_compute
                return model
            except Exception as cuda_err:
                console.print(f"[bold yellow][STT] CUDA initialization failed ({type(cuda_err).__name__}); retrying the same model on CPU.[/bold yellow]")
        elif self.preferred_device != "cpu":
            console.print("[bold yellow][STT] CUDA device unavailable; using the same model on CPU.[/bold yellow]")

        # Fallback to CPU execution
        try:
            console.print(f"[dim cyan][STT] Loading Faster-Whisper on CPU (model: '{self.model_size}', compute: '{Settings.STT_COMPUTE_TYPE_CPU}')...[/dim cyan]")
            model = WhisperModel(self.model_size, device="cpu", compute_type=Settings.STT_COMPUTE_TYPE_CPU)
            SpeechToTextEngine._cached_model = model
            SpeechToTextEngine._cached_model_params = (self.model_size, "cpu", Settings.STT_COMPUTE_TYPE_CPU)
            self.device = "cpu"
            self.compute_type = Settings.STT_COMPUTE_TYPE_CPU
            return model
        except Exception as cpu_err:
            console.print(f"[bold red][STT] Whisper model load failed ({type(cpu_err).__name__}).[/bold red]")
            return None

    def transcribe_audio(self, wav_io, language=None):
        """
        Transcribes WAV audio buffer using local high-precision Whisper STT model
        with custom initial prompt vocabulary injection.
        Returns (transcription_text, err_msg).
        """
        if wav_io is None:
            return None, "No audio input provided for transcription."

        validation_error = self._validate_audio(wav_io)
        if validation_error:
            return None, validation_error

        if isinstance(wav_io, io.BytesIO):
            wav_io.seek(0)

        target_lang = language or self.language
        if target_lang in ["auto", "default"] or "en" in self.model_size:
            target_lang = "en"

        start_stt_time = time.time()
        model = self.load_model()
        if model is not None:
            try:
                initial_prompt = getattr(Settings, "STT_INITIAL_PROMPT", None)
                transcribe_args = {
                    "beam_size": Settings.STT_BEAM_SIZE,
                    "temperature": 0.0,
                    "condition_on_previous_text": False,
                    "vad_filter": False,
                    "language": target_lang,
                    "task": "transcribe",
                }
                if initial_prompt:
                    transcribe_args["initial_prompt"] = initial_prompt

                segments, info = model.transcribe(wav_io, **transcribe_args)
                accepted_segments = []
                for segment in segments:
                    segment_text = str(getattr(segment, "text", "") or "").strip()
                    if not segment_text:
                        continue
                    no_speech_prob = getattr(segment, "no_speech_prob", None)
                    try:
                        if no_speech_prob is not None and float(no_speech_prob) >= 0.6:
                            continue
                    except (TypeError, ValueError):
                        pass
                    accepted_segments.append(segment_text)
                text = " ".join(accepted_segments).strip()
                stt_latency = round(time.time() - start_stt_time, 2)
                
                if text:
                    console.print(f"[dim cyan][STT Latency: {stt_latency}s | Device: {self.device.upper()} ({self.compute_type})][/dim cyan]")
                    return text, None
                else:
                    return None, "Speech was too quiet to transcribe. Please speak clearly into your microphone."
            except Exception as e:
                console.print(f"[bold red][STT] Transcription failed ({type(e).__name__}).[/bold red]")
                return None, f"Whisper transcription error: {type(e).__name__}"

        return None, "STT Model unavailable."

if __name__ == "__main__":
    stt = SpeechToTextEngine()
    print("STT Engine Hardware:", stt._determine_device_and_compute())
