import time
import io
import wave
import numpy as np
from core.console_io import console
from config.settings import Settings
from voice.microphone import MicrophoneManager

try:
    import scipy.signal as signal
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except ImportError:
    HAS_SOUNDDEVICE = False

class VoiceActivityDetector:
    """
    Real-Time Voice Activity Detection (VAD) & Adaptive Silence Detector for JARVIS.
    Features:
    - Multi-microphone query and configured/default device selection via MicrophoneManager.
    - Microphones disconnection and automatic fallback recovery.
    - Distinguishes silence, background noise, speech onset, intra-sentence pauses, and sustained end-of-speech.
    - RMS-based speech gating while preserving the captured PCM for transcription.
    """

    def __init__(self, sample_rate=None, sensitivity=None, silence_timeout=None, max_duration=None, device_index=None):
        self.sample_rate = sample_rate or Settings.SAMPLE_RATE
        self.sensitivity = sensitivity if sensitivity is not None else Settings.VAD_SENSITIVITY
        self.silence_timeout = silence_timeout if silence_timeout is not None else Settings.SILENCE_TIMEOUT
        self.pause_threshold = Settings.PAUSE_THRESHOLD
        self.max_duration = max_duration if max_duration is not None else Settings.MAX_RECORDING_TIME
        self.min_speech_duration = Settings.MIN_SPEECH_DURATION
        
        self.device_index = device_index if device_index is not None else Settings.MICROPHONE_DEVICE_INDEX
        self.mic_manager = MicrophoneManager(sample_rate=self.sample_rate, device_index=self.device_index)

    @classmethod
    def list_microphones(cls):
        """Returns list of available audio input devices via MicrophoneManager."""
        return MicrophoneManager.list_devices()

    def preprocess_audio(self, audio_data):
        """
        Filters background rumble, applies Auto Gain Control to boost low/whispered speech,
        and cuts static noise using a soft noise gate.
        """
        audio = audio_data.astype(np.float32)

        # Normalize 16-bit integer array to float range [-1.0, 1.0] if needed
        if np.max(np.abs(audio)) > 1.0:
            audio = audio / 32768.0

        # 1. High-Pass Butterworth Filter @ 80Hz to eliminate fan/laptop rumble
        if HAS_SCIPY:
            try:
                nyquist = self.sample_rate / 2.0
                cutoff = 80.0 / nyquist
                b, a = signal.butter(4, cutoff, btype='high')
                audio = signal.filtfilt(b, a, audio)
            except Exception:
                pass

        # 2. Dynamic Volume Gain Booster (Auto Gain Control for quiet speech)
        max_amp = np.max(np.abs(audio))
        if max_amp > 1e-4:
            target_peak = 0.85
            gain = min(target_peak / max_amp, 10.0)
            audio = audio * gain

        # 3. Soft Noise Gate calibrated for quiet microphones
        noise_floor = 0.002
        audio[np.abs(audio) < noise_floor] *= 0.1

        audio = np.clip(audio, -1.0, 1.0)
        audio_pcm = (audio * 32767.0).astype(np.int16)
        return audio_pcm

    def calculate_energy(self, chunk):
        """Calculates normalized RMS energy of an audio chunk."""
        return self.mic_manager.calculate_rms_energy(chunk)

    def record_until_silence(self, status_callback=None, cancel_event=None):
        """
        Streams audio from microphone using adaptive silence detection.
        Allows intra-sentence pauses (< PAUSE_THRESHOLD) while terminating cleanly upon sustained silence.
        Returns (wav_io_stream, err_message).
        """
        if not HAS_SOUNDDEVICE:
            return None, "sounddevice package unavailable."

        chunk_duration = 0.1  # 100ms chunks
        chunk_samples = int(self.sample_rate * chunk_duration)
        
        audio_chunks = []
        speech_detected = False
        speech_start_time = None
        silence_start_time = None
        start_time = time.time()

        try:
            if status_callback:
                status_callback("waiting_speech")

            console.print("[bold cyan][*] JARVIS listening (Speak now)...[/bold cyan]", end="\r")

            input_args = {
                "samplerate": self.sample_rate,
                "channels": 1,
                "dtype": 'int16',
                "blocksize": chunk_samples
            }
            target_dev_idx = self.device_index
            if target_dev_idx is None and HAS_SOUNDDEVICE:
                default_dev = sd.default.device[0]
                devices = self.list_microphones()
                matched = next((m for m in devices if m["index"] == default_dev), None)
                if matched and any(vk in matched["name"].lower() for vk in ["iriun", "virtual", "camo", "droidcam", "obs"]):
                    best = MicrophoneManager.get_best_input_device()
                    target_dev_idx = best["index"] if best else default_dev
                else:
                    target_dev_idx = default_dev

            if target_dev_idx is not None:
                input_args["device"] = target_dev_idx

            with sd.InputStream(**input_args) as stream:
                while True:
                    if cancel_event and cancel_event.is_set():
                        return None, "Recording interrupted by user."

                    elapsed = time.time() - start_time
                    if elapsed > self.max_duration:
                        if not speech_detected:
                            return None, "No speech detected (timeout)."
                        break

                    chunk, overflow = stream.read(chunk_samples)
                    chunk_flat = chunk.flatten()
                    if overflow:
                        console.print("[dim yellow][Mic] Input buffer overflow; captured audio may have a gap.[/dim yellow]")
                    energy = self.calculate_energy(chunk_flat)

                    if energy > self.sensitivity:
                        if not speech_detected:
                            speech_detected = True
                            speech_start_time = time.time()
                            if status_callback:
                                status_callback("speech_detected")
                            console.print("[bold green][+] Speech detected! Recording...[/bold green]", end="\r")
                        
                        # Reset silence timer when active speech energy is detected
                        silence_start_time = None
                        audio_chunks.append(chunk_flat)
                    
                    elif speech_detected:
                        audio_chunks.append(chunk_flat)
                        if silence_start_time is None:
                            silence_start_time = time.time()
                        else:
                            current_pause = time.time() - silence_start_time
                            if current_pause >= self.silence_timeout:
                                console.print("[bold blue][+] End of speech detected. Processing...[/bold blue]", end="\r")
                                break
                    else:
                        # Keep a rolling pre-speech buffer of 3 chunks (300ms) to capture initial word onset
                        audio_chunks.append(chunk_flat)
                        if len(audio_chunks) > 3:
                            audio_chunks.pop(0)

            if not speech_detected or not audio_chunks:
                return None, "No speech detected."

            full_pcm = np.concatenate(audio_chunks)
            total_speech_len = len(full_pcm) / float(self.sample_rate)

            if total_speech_len < self.min_speech_duration:
                return None, f"Speech duration too short ({round(total_speech_len, 2)}s)."

            # Package into WAV BytesIO stream
            wav_io = MicrophoneManager.save_to_wav(full_pcm, sample_rate=self.sample_rate)
            return wav_io, None

        except Exception as e:
            return None, f"VAD Recording Error: {str(e)}"

if __name__ == "__main__":
    vad = VoiceActivityDetector()
    print("Available Microphones:", vad.list_microphones())
