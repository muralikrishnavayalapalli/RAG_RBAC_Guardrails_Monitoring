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
IDENTITY_RESPONSE = "I am a RAG-powered assistant specialized in company policies. I'm here to assist you."

SMALL_TALK_RESPONSES = {greeting: GREETING_RESPONSE for greeting in GREETINGS}
SMALL_TALK_RESPONSES["who are you"] = IDENTITY_RESPONSE


def get_small_talk_response(message: str):
    """Return a fixed response only for exact greeting or identity messages."""
    normalized = message.strip().lower().rstrip("!?.,")
    return SMALL_TALK_RESPONSES.get(normalized)
