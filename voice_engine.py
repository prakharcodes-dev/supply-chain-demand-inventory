from voice.voice_assistant import VoiceAssistant

class VoiceEngine:
    """
    JARVIS Voice Engine Wrapper.
    Wraps Phase 1 - 17 voice modules (VoiceAssistant, VoiceActivityDetector, SpeechToTextEngine, TextToSpeechEngine)
    to preserve 100% backward compatibility for existing scripts.
    """

    def __init__(self, voice_rate=None, volume=None, whisper_model_size=None, assistant=None):
        self.assistant = assistant if assistant is not None else VoiceAssistant()
        # The assistant already owns these heavyweight voice components. Reuse
        # them instead of creating duplicate TTS, STT and microphone pipelines.
        self.tts = self.assistant.tts
        self.stt = self.assistant.stt
        self.vad = self.assistant.vad
        self._mic_available = None
        self._mic_name = "Default Microphone"

    def speak(self, text, block=True):
        """Speaks out loud using local non-blocking interruptible TTS."""
        if not text or not text.strip():
            return
        self.tts.speak(text, block=block)

    def play_audio(self, file_path, block=False, on_complete=None):
        """Plays a pre-recorded audio file (e.g. cloned voice greeting)."""
        self.tts.play_audio(file_path, block=block, on_complete=on_complete)

    def stop_speaking(self):
        """Interrupts ongoing speech playback immediately."""
        self.tts.stop_speaking()

    def check_microphone(self):
        """Checks hardware microphone availability."""
        mics = self.vad.list_microphones()
        if mics:
            self._mic_name = mics[0]["name"]
            self._mic_available = True
            return True

        self._mic_available = False
        return False

    def list_microphones(self):
        """Returns list of available audio input devices."""
        return self.vad.list_microphones()

    def preprocess_audio(self, audio_data, sample_rate=16000):
        """Applies high-pass filter, AGC volume boost, and noise gate."""
        return self.vad.preprocess_audio(audio_data)

    def listen_from_mic(self, timeout=6, phrase_time_limit=10):
        """
        Captures microphone input using adaptive VAD silence detection
        and transcribes with GPU-accelerated Whisper STT.
        """
        wav_io, vad_err = self.vad.record_until_silence()
        if vad_err or not wav_io:
            return None, vad_err or "No speech captured."

        text, stt_err = self.stt.transcribe_audio(wav_io)
        if stt_err or not text:
            return None, stt_err or "Speech not recognized."

        return text, None

    def respond(self, message, is_voice_input=True):
        """Adaptive Response: Spoken audio if voice input, silent terminal if text."""
        if is_voice_input and message:
            self.speak(message, block=False)
        return message

if __name__ == "__main__":
    ve = VoiceEngine()
    print("Mic available:", ve.check_microphone())
    print("STT Device:", ve.stt.device)
