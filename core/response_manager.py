import re

class ResponseManager:
    """
    JARVIS Voice Personality & Response Formatter.
    Formats raw command outputs and system states into concise, natural spoken responses.
    
    Examples:
      - Raw: "Successfully launched Notepad." -> Spoken: "Done. Opening Notepad."
      - Raw: "No speech detected" -> Spoken: "I didn't catch that. Could you repeat it?"
      - Activation -> Spoken: "Yes?"
    """

    ACTIVATION_RESPONSES = ["Yes?", "Listening.", "How can I help?"]
    CONFIRMATION_RESPONSES = ["Sure.", "Done.", "On it."]
    ERROR_RESPONSES = [
        "I didn't catch that. Could you repeat it?",
        "I couldn't complete that request.",
        "Pardon me, could you say that again?"
    ]

    @classmethod
    def get_activation_phrase(cls):
        """Returns a short activation greeting when wake word is detected."""
        import random
        return random.choice(cls.ACTIVATION_RESPONSES)

    @classmethod
    def format_spoken_response(cls, text, intent="general"):
        """
        Converts verbose terminal responses into concise, natural spoken phrases.
        """
        if not text or not text.strip():
            return "Done."

        clean = text.strip()

        # Handle fallback / unknown commands
        if "could not understand" in clean.lower() or "no speech detected" in clean.lower():
            return "I didn't catch that. Could you repeat it?"

        if "unable to" in clean.lower() or "failed to" in clean.lower() or "error" in clean.lower():
            return "I couldn't complete that request."

        # Simplify launcher responses
        if clean.startswith("Successfully launched ") or clean.startswith("Opening "):
            app = clean.replace("Successfully launched ", "").replace("Opening ", "").replace(".", "").strip()
            return f"Opening {app}."

        if clean.startswith("Opened drive "):
            drv = clean.replace("Opened drive ", "").replace(".", "").strip()
            return f"Opening drive {drv}."

        if clean.startswith("Opened folder ") or clean.startswith("Opened file "):
            return f"Done. {clean}"

        # Truncate overly verbose responses to 2 sentences max for voice output
        sentences = re.split(r'(?<=[.!?]) +', clean)
        if len(sentences) > 2:
            return " ".join(sentences[:2])

        return clean

if __name__ == "__main__":
    rm = ResponseManager()
    print("Activation:", rm.get_activation_phrase())
    print("Formatted:", rm.format_spoken_response("Successfully launched Notepad."))
