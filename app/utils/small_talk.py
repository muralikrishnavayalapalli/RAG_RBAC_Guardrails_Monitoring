SMALL_TALK_RESPONSES = {
    "hi": "Hello! I'm your company assistant. How can I help you today?",
    "hello": "Hello! I'm your company assistant. How can I help you today?",
    "hii": "Hello! I'm your company assistant. How can I help you today?",
    "who are you": "I am a RAG-powered assistant specialized in company policies. I'm here to assist you.",
}


def get_small_talk_response(message: str):
    """Return a fixed response only for exact greeting or identity messages."""
    normalized = message.strip().lower().rstrip("!?.,")
    return SMALL_TALK_RESPONSES.get(normalized)
