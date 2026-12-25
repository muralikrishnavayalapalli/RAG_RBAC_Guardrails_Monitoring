import re

GREETINGS = (
    "hi",
    "hello",
    "hii",
    "hii there",
    "hi there",
    "hello there",
    "hey",
    "good morning",
    "good afternoon",
    "hola",
)

GREETING_RESPONSE = "Hello! I'm your company assistant. How can I help you today?"
IDENTITY_RESPONSE = "I am a company knowledge assistant. I'm here to help with company policies and operations."
SMALL_TALK_RESPONSES = {greeting: GREETING_RESPONSE for greeting in GREETINGS}
SMALL_TALK_RESPONSES["who are you"] = IDENTITY_RESPONSE

_POLITE_SMALL_TALK = re.compile(
    r"^(?:(?:hi|hello|hey|hii|hola|good morning|good afternoon|good evening)"
    r"(?: there)?(?:,?\s+(?:how are you|how's it going|hope you are well))?"
    r"|(?:how are you|how's it going|hope you are well)"
    r"|(?:thanks|thank you|thx)(?:\s+(?:you too|and you))?"
    r"|(?:bye|goodbye|see you|take care)"
    r"|(?:thank you bye|bye take care)"
    r"|(?:you are welcome|no problem|cheers))"
    r"(?:\s+(?:and|also)\s+(?:thanks|thank you|bye|goodbye|take care|see you|hi|hello|hey))?$",
    re.IGNORECASE,
)


def get_small_talk_response(message: str):
    """Return a fixed reply only when the entire message is conversational small talk."""
    normalized = re.sub(r"[!?.,]+", "", message.strip().lower())
    normalized = re.sub(r"\s+", " ", normalized)
    if normalized in SMALL_TALK_RESPONSES:
        return SMALL_TALK_RESPONSES[normalized]
    if _POLITE_SMALL_TALK.fullmatch(normalized):
        if normalized.startswith(("thanks", "thank you", "thx", "bye", "goodbye", "see you", "take care", "you are welcome", "no problem", "cheers")):
            return "You're welcome! Feel free to ask me a company knowledge question anytime."
        return GREETING_RESPONSE
    return None
