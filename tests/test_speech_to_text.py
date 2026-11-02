import io
import unittest
import wave
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from config.settings import Settings
from voice.microphone import MicrophoneManager
from voice.speech_to_text import SpeechToTextEngine
from voice.vad import VoiceActivityDetector
from voice.wake_word import WakeWordDetector


def make_wav(samples, sample_rate=16000):
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(np.asarray(samples, dtype="<i2").tobytes())
    output.seek(0)
    return output


class SpeechToTextTests(unittest.TestCase):
    def setUp(self):
        SpeechToTextEngine._cached_model = None
        SpeechToTextEngine._cached_model_params = None

    def test_default_model_is_small_en(self):
        self.assertEqual(Settings.STT_MODEL, "small.en")

    def test_loads_configured_model_once(self):
        with patch("voice.speech_to_text.WhisperModel") as model_factory:
            engine = SpeechToTextEngine()
            with patch.object(engine, "_determine_device_and_compute", return_value=("cpu", "int8")):
                engine.load_model()
                engine.load_model()
            model_factory.assert_called_once_with("small.en", device="cpu", compute_type="int8")

    def test_empty_silent_and_too_short_audio_are_rejected(self):
        engine = SpeechToTextEngine()
        cases = [
            (make_wav([]), "no samples"),
            (make_wav(np.zeros(16000, dtype=np.int16)), "silent"),
            (make_wav(np.ones(800, dtype=np.int16) * 1000), "too short"),
        ]
        with patch("voice.speech_to_text.WhisperModel") as model_factory:
            for audio, expected in cases:
                text, error = engine.transcribe_audio(audio)
                self.assertIsNone(text)
                self.assertIn(expected, error.lower())
            model_factory.assert_not_called()

    def test_technical_terms_use_english_beam_search_without_previous_context(self):
        model = SimpleNamespace(transcribe=unittest.mock.Mock(return_value=(
            [SimpleNamespace(text=" Run CUDA with PyTorch on the RTX 3050.", no_speech_prob=0.01)],
            SimpleNamespace(),
        )))
        SpeechToTextEngine._cached_model = model
        SpeechToTextEngine._cached_model_params = ("small.en", "cuda", "float16")
        engine = SpeechToTextEngine()
        with patch.object(engine, "_determine_device_and_compute", return_value=("cuda", "float16")):
            text, error = engine.transcribe_audio(make_wav(np.ones(16000, dtype=np.int16) * 1000))
        self.assertIsNone(error)
        self.assertEqual(text, "Run CUDA with PyTorch on the RTX 3050.")
        args = model.transcribe.call_args.kwargs
        self.assertEqual(args["language"], "en")
        self.assertEqual(args["beam_size"], Settings.STT_BEAM_SIZE)
        self.assertFalse(args["condition_on_previous_text"])

    def test_repeated_calls_transcribe_fresh_audio_buffers(self):
        model = SimpleNamespace(transcribe=unittest.mock.Mock(side_effect=[
            ([SimpleNamespace(text="first phrase", no_speech_prob=0)], SimpleNamespace()),
            ([SimpleNamespace(text="second phrase", no_speech_prob=0)], SimpleNamespace()),
        ]))
        SpeechToTextEngine._cached_model = model
        SpeechToTextEngine._cached_model_params = ("small.en", "cpu", "int8")
        engine = SpeechToTextEngine()
        with patch.object(engine, "_determine_device_and_compute", return_value=("cpu", "int8")):
            first, _ = engine.transcribe_audio(make_wav(np.ones(16000, dtype=np.int16) * 1000))
            second, _ = engine.transcribe_audio(make_wav(np.ones(16000, dtype=np.int16) * 2000))
        self.assertEqual((first, second), ("first phrase", "second phrase"))
        self.assertEqual(model.transcribe.call_count, 2)

    def test_cuda_failure_is_logged_and_cpu_fallback_is_controlled(self):
        model = object()
        with patch("voice.speech_to_text.WhisperModel", side_effect=[RuntimeError("CUDA unavailable"), model]) as factory:
            engine = SpeechToTextEngine()
            with patch.object(engine, "_determine_device_and_compute", return_value=("cuda", "float16")):
                with patch("voice.speech_to_text.console.print") as log:
                    self.assertIs(engine.load_model(), model)
                    self.assertIs(engine.load_model(), model)
            self.assertEqual(factory.call_count, 2)
            self.assertEqual(engine.device, "cpu")
            self.assertTrue(any("runtimeerror" in str(call).lower() for call in log.call_args_list))

    def test_microphone_capture_uses_default_device_at_configured_rate(self):
        with patch.object(Settings, "MICROPHONE_DEVICE_INDEX", None):
            with patch("voice.microphone.sd") as sounddevice:
                sounddevice.default.device = (7, 0)
                sounddevice.query_devices.return_value = [
                    {"name": "Configured Input", "max_input_channels": 1, "default_samplerate": 16000}
                ]
                sounddevice.rec.return_value = np.ones((1600, 1), dtype=np.int16) * 500
                microphone = MicrophoneManager(sample_rate=16000)
                audio, metadata = microphone.record_seconds(0.1)
        self.assertEqual(len(audio), 1600)
        self.assertTrue(metadata["valid"])
        self.assertEqual(metadata["sample_rate"], 16000)
        self.assertEqual(metadata["device_index"], 7)
        self.assertEqual(sounddevice.rec.call_args.kwargs["samplerate"], 16000)
        self.assertEqual(sounddevice.rec.call_args.kwargs["device"], 7)

    def test_wake_word_and_vad_share_the_confirmed_configured_microphone(self):
        with patch.object(Settings, "MICROPHONE_DEVICE_INDEX", 3):
            with patch("voice.wake_word.HAS_OPENWAKEWORD", False):
                vad = VoiceActivityDetector()
                wake_word = WakeWordDetector()
            self.assertEqual(vad.device_index, 3)
            self.assertEqual(wake_word.device_index, 3)
            self.assertEqual(vad.sample_rate, 16000)
            self.assertEqual(wake_word.sample_rate, 16000)


if __name__ == "__main__":
    unittest.main()
