import sys
import io
import wave
import numpy as np
import pyttsx3
import speech_recognition as sr
from rich.console import Console

# Import scipy signal for noise filtering
try:
    import scipy.signal as signal
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

# Import sounddevice for WASAPI/MME audio recording
try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except ImportError:
    HAS_SOUNDDEVICE = False

# Import faster_whisper for local AI speech recognition
try:
    from faster_whisper import WhisperModel
    HAS_WHISPER = True
except ImportError:
    HAS_WHISPER = False

console = Console()

class VoiceEngine:
    """
    Advanced Voice Engine with:
    - High-sensitivity microphone capture (sounddevice)
    - Dynamic gain amplification (Auto Volume Booster for whispered/low-volume speech)
    - Noise filtering (High-pass filter & noise gate via SciPy)
    - Local OpenAI Whisper AI STT model (faster-whisper) + Google Speech fallback
    - Adaptive TTS audio response
    """

    def __init__(self, voice_rate=175, volume=1.0, whisper_model_size="base.en"):
        self.voice_rate = voice_rate
        self.volume = volume
        self._mic_available = None
        self._mic_name = "Default Microphone"
        self._whisper_model = None
        self._whisper_model_size = whisper_model_size
        self._init_tts_engine()

    def _init_tts_engine(self):
        """Initializes pyttsx3 engine safely."""
        try:
            self.tts = pyttsx3.init()
            self.tts.setProperty('rate', self.voice_rate)
            self.tts.setProperty('volume', self.volume)
            voices = self.tts.getProperty('voices')
            if len(voices) > 0:
                self.tts.setProperty('voice', voices[0].id)
        except Exception as e:
            console.print(f"[bold yellow]TTS notice: {e}[/bold yellow]")
            self.tts = None

    def _get_whisper_model(self):
        """Lazy loader for faster-whisper model."""
        if not HAS_WHISPER:
            return None
        
        if self._whisper_model is None:
            try:
                console.print(f"[dim cyan]Loading Whisper AI model ({self._whisper_model_size})...[/dim cyan]")
                # Use CPU with int8 quantization for ultra-fast local inference
                self._whisper_model = WhisperModel(self._whisper_model_size, device="cpu", compute_type="int8")
            except Exception as e:
                console.print(f"[yellow]Whisper load warning: {e}. Falling back to Google STT.[/yellow]")
                self._whisper_model = None
                
        return self._whisper_model

    def speak(self, text):
        """Speaks out loud using PyTTSx3."""
        if not text or not text.strip():
            return
        
        try:
            engine = pyttsx3.init()
            engine.setProperty('rate', self.voice_rate)
            engine.setProperty('volume', self.volume)
            voices = engine.getProperty('voices')
            if voices:
                engine.setProperty('voice', voices[0].id)
            engine.say(text)
            engine.runAndWait()
            engine.stop()
        except Exception:
            try:
                if self.tts:
                    self.tts.say(text)
                    self.tts.runAndWait()
            except Exception:
                pass

    def check_microphone(self):
        """Checks hardware microphone availability."""
        if self._mic_available is not None:
            return self._mic_available

        if HAS_SOUNDDEVICE:
            try:
                devices = sd.query_devices()
                for d in devices:
                    if d.get('max_input_channels', 0) > 0:
                        self._mic_name = d.get('name', 'Laptop Microphone')
                        self._mic_available = True
                        return True
            except Exception:
                pass

        try:
            mics = sr.Microphone.list_microphone_names()
            if len(mics) > 0:
                self._mic_name = mics[0]
                self._mic_available = True
                return True
        except Exception:
            pass

        self._mic_available = False
        return False

    def preprocess_audio(self, audio_data, sample_rate=16000):
        """
        Enhances microphone sensitivity & removes background noise:
        1. High-Pass Filter (Butterworth cutoff @ 80Hz) to cut fan/laptop rumble.
        2. Dynamic Gain Amplification (Auto Gain Control to boost low-volume / whispered speech up to 10x).
        3. Soft Noise Gate to eliminate low amplitude background static.
        """
        audio = audio_data.astype(np.float32)

        # Normalize 16-bit integer array to float range [-1.0, 1.0] if needed
        if np.max(np.abs(audio)) > 1.0:
            audio = audio / 32768.0

        # 1. Noise Filter: High-Pass Butterworth Filter @ 80Hz
        if HAS_SCIPY:
            try:
                nyquist = sample_rate / 2.0
                cutoff = 80.0 / nyquist
                b, a = signal.butter(4, cutoff, btype='high')
                audio = signal.filtfilt(b, a, audio)
            except Exception:
                pass

        # 2. Dynamic Volume Gain Booster (Microphone Sensitivity Enhancement)
        max_amp = np.max(np.abs(audio))
        if max_amp > 1e-4:
            # Target peak volume = 0.85 (Boost quiet speech up to 10x max gain)
            target_peak = 0.85
            gain = min(target_peak / max_amp, 10.0)
            audio = audio * gain

        # 3. Soft Noise Gate
        noise_floor = 0.015
        audio[np.abs(audio) < noise_floor] *= 0.1

        # Clip to safe limits [-1.0, 1.0]
        audio = np.clip(audio, -1.0, 1.0)
        
        # Convert back to 16-bit int PCM audio for WAV encoding
        audio_pcm = (audio * 32767.0).astype(np.int16)
        return audio_pcm

    def listen_from_mic(self, timeout=6, phrase_time_limit=8):
        """
        Captures low-volume speech, applies noise filtering + gain boosting,
        and transcribes using Whisper AI model (with Google STT fallback).
        """
        if not self.check_microphone():
            return None, "No active microphone device detected."

        fs = 16000

        if HAS_SOUNDDEVICE:
            try:
                console.print(f"[bold cyan]🎤 Jarvius listening (Whisper AI + High Sensitivity)...[/bold cyan]", end="\r")
                
                # Record raw audio buffer
                audio_raw = sd.rec(int(phrase_time_limit * fs), samplerate=fs, channels=1, dtype='int16')
                sd.wait()

                console.print("[bold blue]⚡ Processing & filtering audio...[/bold blue]", end="\r")

                # Apply Noise Filter + Gain Boost
                audio_clean = self.preprocess_audio(audio_raw.flatten(), sample_rate=fs)

                # Save clean audio to in-memory WAV stream
                wav_io = io.BytesIO()
                with wave.open(wav_io, 'wb') as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(fs)
                    wf.writeframes(audio_clean.tobytes())
                wav_io.seek(0)

                # Attempt Whisper AI Speech Recognition
                whisper = self._get_whisper_model()
                if whisper:
                    try:
                        # Transcribe in-memory WAV buffer using Whisper
                        segments, info = whisper.transcribe(wav_io, beam_size=5, vad_filter=True)
                        transcription = " ".join([segment.text for segment in segments]).strip()
                        
                        if transcription:
                            return transcription, None
                    except Exception as we:
                        console.print(f"[dim yellow]Whisper inference fallback: {we}[/dim yellow]")

                # Fallback to Google Speech API
                r = sr.Recognizer()
                wav_io.seek(0)
                with sr.AudioFile(wav_io) as source:
                    audio_data = r.record(source)
                
                text = r.recognize_google(audio_data)
                return text.strip(), None

            except sr.UnknownValueError:
                return None, "Could not understand audio. Please speak clearly into your microphone."
            except sr.RequestError as e:
                return None, f"Speech recognition service error: {e}"
            except Exception as e:
                return None, f"Microphone error: {e}"

        # Standard SpeechRecognition fallback if sounddevice is missing
        r = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                console.print("[bold cyan]🎤 Jarvius listening...[/bold cyan]", end="\r")
                r.adjust_for_ambient_noise(source, duration=0.5)
                audio = r.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)

            console.print("[bold blue]⚡ Processing speech...[/bold blue]", end="\r")
            text = r.recognize_google(audio)
            return text.strip(), None
        except Exception as e:
            return None, f"Microphone error: {e}"

    def respond(self, message, is_voice_input=True):
        """
        Adaptive Response:
        - Voice Input -> Spoken audio response via TTS + Terminal display.
        - Text Input -> Silent terminal display only.
        """
        if is_voice_input:
            self.speak(message)
        return message

if __name__ == "__main__":
    ve = VoiceEngine()
    print("Mic available:", ve.check_microphone())
    print("Mic name:", ve._mic_name)
