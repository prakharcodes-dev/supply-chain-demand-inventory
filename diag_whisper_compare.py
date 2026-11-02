"""Record one phrase and compare local base.en and small.en without routing it."""

import gc
import time

from config.settings import Settings
from voice.speech_to_text import SpeechToTextEngine
from voice.vad import VoiceActivityDetector


def main():
    detector = VoiceActivityDetector()
    print("Speak one short phrase after the prompt. The recording stays in memory.")
    wav_io, error = detector.record_until_silence()
    if error or wav_io is None:
        print(f"Recording failed: {error or 'no audio captured'}")
        return 1

    results = {}
    for model_size in ("base.en", "small.en"):
        engine = SpeechToTextEngine(model_size=model_size)
        started = time.perf_counter()
        text, error = engine.transcribe_audio(wav_io)
        results[model_size] = text if text else f"[error: {error}]"
        print(f"{model_size} ({time.perf_counter() - started:.2f}s): {results[model_size]}")

        # Release the one-model cache before constructing the next model.
        SpeechToTextEngine._cached_model = None
        SpeechToTextEngine._cached_model_params = None
        del engine
        gc.collect()

    print("Compare these transcripts with what you said; neither is sent to Jarvius routing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
