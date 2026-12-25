import re

GREETINGS = (
    "hi", "hello", "hii", "hii there", "hi there", "hello there", "hey",
    "good morning", "good afternoon", "hola",
)
GREETING_RESPONSE = "Hello! I'm your company assistant. How can I help you today?"
IDENTITY_RESPONSE = "I am a company knowledge assistant. I'm here to help with company policies and operations."
FAREWELL_RESPONSE = "Goodbye! Take care, and feel free to come back with any company questions."
FRIENDLY_ACKNOWLEDGEMENT_RESPONSE = "Glad to hear it! How can I help with company knowledge?"
THANK_YOU_RESPONSE = "You're welcome! Feel free to ask me a company knowledge question anytime."
SMALL_TALK_RESPONSES = {greeting: GREETING_RESPONSE for greeting in GREETINGS}
SMALL_TALK_RESPONSES["who are you"] = IDENTITY_RESPONSE
SMALL_TALK_RESPONSES.update({
    "bye": FAREWELL_RESPONSE,
    "take care": FAREWELL_RESPONSE,
    "see you": FAREWELL_RESPONSE,
    "that's great": FRIENDLY_ACKNOWLEDGEMENT_RESPONSE,
    "thats great": FRIENDLY_ACKNOWLEDGEMENT_RESPONSE,
    "nice": FRIENDLY_ACKNOWLEDGEMENT_RESPONSE,
    "ok": FRIENDLY_ACKNOWLEDGEMENT_RESPONSE,
    "okay": FRIENDLY_ACKNOWLEDGEMENT_RESPONSE,
})

_POLITE_SMALL_TALK = re.compile(
    r"^(?:(?:hi|hello|hey|hii|hola|good morning|good afternoon|good evening)"
    r"(?: there)?(?:,?\s+(?:how are you|how's it going|hope you are well))?"
    r"|(?:how are you|how's it going|hope you are well)"
    r"|(?:thanks|thank you|thx)(?:\s+(?:you too|and you|bye))?"
    r"|(?:ok|okay)(?:\s+thanks)?"
    r"|(?:bye|goodbye|see you|take care)"
    r"|(?:thank you bye|thanks bye|bye take care)"
    r"|(?:you are welcome|no problem|cheers))"
    r"(?:\s+(?:and|also)\s+(?:thanks|thank you|bye|goodbye|take care|see you|hi|hello|hey))?$",
    re.IGNORECASE,
)


def get_small_talk_response(message: str):
    """Return a fixed reply only when the entire message is conversational small talk."""
    normalized = re.sub(r"[!?.,]+", "", message.strip().lower().replace("’", "'"))
    normalized = re.sub(r"\s+", " ", normalized)
    if normalized in {"okay thanks", "ok thanks"}:
        return THANK_YOU_RESPONSE
    if normalized in SMALL_TALK_RESPONSES:
        if normalized in {"bye", "take care", "see you"}:
            return FAREWELL_RESPONSE
        if normalized in {"that's great", "thats great", "nice", "ok", "okay"}:
            return FRIENDLY_ACKNOWLEDGEMENT_RESPONSE
        return SMALL_TALK_RESPONSES[normalized]
    if _POLITE_SMALL_TALK.fullmatch(normalized):
        if normalized in {"bye", "goodbye", "see you", "take care", "bye take care"}:
            return FAREWELL_RESPONSE
        if normalized.startswith(("thanks", "thank you", "thx", "you are welcome", "no problem", "cheers")):
            return THANK_YOU_RESPONSE
        return GREETING_RESPONSE
    return None
