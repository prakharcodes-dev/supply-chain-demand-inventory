import re
from collections import Counter
from itertools import groupby


_SHORT_VALID = {
    "yes", "no", "yeah", "yep", "nope", "cancel", "stop", "help", "hi", "hello",
    "thanks", "thank you", "goodbye", "bye", "confirm", "repeat", "undo",
}


def validate_voice_transcript(value):
    text = " ".join(str(value or "").split()).strip()
    if not text:
        return None, "I didn't catch that. Please speak again."
    words = re.findall(r"[\w+#.-]+", text.casefold())
    if not words:
        return None, "I didn't catch that. Please speak again."
    if len(words) <= 3 and " ".join(words).strip(".,!?;:") in _SHORT_VALID:
        return text, None
    if len(words) < 2:
        return None, "I didn't catch that. Please speak again."
    counts = Counter(words)
    repeated_run = max((len(list(group)) for _, group in groupby(words)), default=0)
    unique_ratio = len(counts) / len(words)
    wake_tokens = {"jarvis", "jarvius", "jardvis"}
    wake_count = sum(counts[token] for token in wake_tokens)
    if (len(words) >= 8 and repeated_run >= 5) or (len(words) >= 12 and unique_ratio < 0.35):
        return None, "That sounded like a transcription loop. Please speak again."
    if wake_count >= 2 and (wake_count / len(words) >= 0.2 or len(words) >= 8):
        return None, "I heard repeated wake-word audio. Please say your request again."
    if len(words) >= 10 and any(count >= max(6, len(words) // 3) for count in counts.values()):
        return None, "That sounded like a transcription loop. Please speak again."
    return text, None
