import os
import json


def _float_env(name, default):
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return float(default)


def _int_env(name, default):
    try:
        return max(0, int(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return int(default)


class Settings:
    """
    JARVIS Central Configuration.
    Stores customizable settings for Voice State, VAD, STT, TTS, Wake-Word, Conversational Window,
    NLP Routing, Safety Confirmation Gates, and Hardware parameters.
    Allows easy customization via code or external settings.json file.
    """

    # Voice Activation & Wake Word
    WAKE_WORD = "hey jarvis"
    WAKE_WORD_ALIASES = ["hey jarvis", "hey jardvis", "jarvis", "jardvis", "hey jarvius", "hi jarvis", "namaste jarvis", "hola jarvis"]
    WAKE_WORD_ENABLED = True
    WAKE_WORD_THRESHOLD = 0.20

    # Speech-to-Text (STT) Settings
    # English-only model for conversational English and technical vocabulary.
    STT_MODEL = "small.en"
    STT_LANGUAGE = "en"          # "en" for instant English/Hindi-English precision; or "auto", "hi", "es", "fr", "de"
    STT_DEVICE = "auto"          # "auto" detects CUDA GPU vs CPU automatically
    STT_COMPUTE_TYPE_GPU = "float16"
    STT_COMPUTE_TYPE_CPU = "int8"
    STT_BEAM_SIZE = 5            # Beam search improves accuracy with reasonable local latency.
    STT_INITIAL_PROMPT = (
        "JARVIS, Jarvius, Chrome, Notepad, YouTube, GitHub, Windows, "
        "Rudrapur, Uttarakhand, India, Python, PyTorch, CUDA, RTX 3050, "
        "system health, CPU, RAM, battery, location, news, analyze, weather."
    )

    # Text-to-Speech (TTS) Settings
    # Supported TTS_ENGINE options: "kokoro", "pyttsx3", "auto"
    TTS_ENGINE = "kokoro"
    # Uses a locally installed masculine voice when the system provides one;
    # falls back to its first available voice otherwise.
    TTS_VOICE = "male"
    TTS_RATE = 160
    TTS_VOLUME = 1.0
    ENABLE_BARGE_IN = True       # Allows immediate user speech interrupt during TTS output

    # Cloned Voice Assets Settings
    CLONED_VOICE_ENABLED = True
    CLONED_STARTUP_AUDIO = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "voice", "assets", "jarvis_cloned_voice.wav"
    )

    # Voice Activity Detection (VAD) & Adaptive Silence Thresholds
    SILENCE_TIMEOUT = 0.6        # Sustained trailing silence (seconds) before stopping recording
    PAUSE_THRESHOLD = 0.5        # Brief pause allowance (seconds) within speech
    MAX_RECORDING_TIME = 10.0    # Maximum recording duration (seconds)
    MIN_SPEECH_DURATION = 0.2    # Minimum speech duration (seconds) to catch short commands like "yes" / "hi"
    VAD_SENSITIVITY = 0.001      # Ultra-sensitive threshold to capture whispers and quiet mic inputs
    SAMPLE_RATE = 16000          # 16 kHz sampling rate for Whisper STT
    MICROPHONE_DEVICE_INDEX = None  # None for OS default; or specify an input device index

    # Conversational Listening (Active Window)
    CONVERSATIONAL_WINDOW_ENABLED = True
    CONVERSATIONAL_WINDOW_TIMEOUT = 8.0  # Seconds to keep microphone active after response without wake word

    # Tool Execution Safety Gates
    REQUIRES_CONFIRMATION_INTENTS = ["clear_history", "delete_file", "shutdown_pc"]

    # Application Behavior
    VOICE_ENABLED = True
    LOG_LEVEL = "INFO"

    # Optional local Ollama integration. Model loading is on-demand by Ollama;
    # checking /api/tags does not load or download a model.
    OLLAMA_BASE_URL = os.environ.get("JARVIUS_OLLAMA_URL", "http://localhost:11434")
    OLLAMA_MODEL = os.environ.get("JARVIUS_OLLAMA_MODEL", "qwen2.5-coder:3b")
    OLLAMA_CONNECT_TIMEOUT = _float_env("JARVIUS_OLLAMA_CONNECT_TIMEOUT", "2")
    OLLAMA_READ_TIMEOUT = _float_env("JARVIUS_OLLAMA_READ_TIMEOUT", "180")
    OLLAMA_KEEP_ALIVE = os.environ.get("JARVIUS_OLLAMA_KEEP_ALIVE", "5m")
    OLLAMA_HISTORY_TURNS = _int_env("JARVIUS_OLLAMA_HISTORY_TURNS", "4")

    # Multilingual World Languages Reference Dictionary
    SUPPORTED_LANGUAGES = {
        "auto": "Auto Detect Language",
        "en": "English",
        "hi": "Hindi (हिंदी)",
        "es": "Spanish (Español)",
        "fr": "French (Français)",
        "de": "German (Deutsch)",
        "ja": "Japanese (日本語)",
        "zh": "Chinese (中文)",
        "ru": "Russian (Русский)",
        "ar": "Arabic (العربية)",
        "pt": "Portuguese (Português)",
        "it": "Italian (Italiano)",
        "nl": "Dutch (Nederlands)",
        "ko": "Korean (한국어)",
        "tr": "Turkish (Türkçe)",
        "pl": "Polish (Polski)",
        "uk": "Ukrainian (Українська)",
        "vi": "Vietnamese (Tiếng Việt)",
        "th": "Thai (ไทย)",
        "id": "Indonesian (Bahasa Indonesia)",
        "sv": "Swedish (Svenska)",
        "cs": "Czech (Čeština)",
        "el": "Greek (Ελληνικά)",
        "he": "Hebrew (עברית)",
        "ro": "Romanian (Română)",
        "hu": "Hungarian (Magyar)",
        "da": "Dansk",
        "fi": "Finnish",
        "no": "Norwegian"
    }

    @classmethod
    def load_custom_config(cls, config_file="config/settings.json"):
        """Loads optional custom configuration overrides from a JSON file."""
        if not os.path.isabs(config_file):
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            config_file = os.path.join(base_dir, config_file)

        if os.path.exists(config_file):
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for key, val in data.items():
                        if hasattr(cls, key.upper()):
                            setattr(cls, key.upper(), val)
            except Exception as e:
                print(f"[Settings] Warning loading {config_file}: {e}")

    @classmethod
    def get_summary(cls):
        """Returns a formatted summary dictionary of current voice configuration."""
        return {
            "wake_word": cls.WAKE_WORD,
            "wake_word_enabled": cls.WAKE_WORD_ENABLED,
            "stt_model": cls.STT_MODEL,
            "stt_language": cls.STT_LANGUAGE,
            "stt_device": cls.STT_DEVICE,
            "tts_engine": cls.TTS_ENGINE,
            "silence_timeout": cls.SILENCE_TIMEOUT,
            "conversational_window": cls.CONVERSATIONAL_WINDOW_TIMEOUT,
            "max_recording_time": cls.MAX_RECORDING_TIME,
            "vad_sensitivity": cls.VAD_SENSITIVITY
        }

# Automatically load overrides if present
Settings.load_custom_config()
