"""Automatic check of a document before it goes into the search index.

It finds text that talks to the AI, hidden characters and content that loads from other websites.
It cannot see whether the facts are true: only a person from that department can.
"""
import re

from app.guardrails.guardrail import detect_prompt_injection

_AI = r"(?:ais?|llms?|chat ?bots?|language models?|(?:ai|virtual|company) assistants?)"
_ANSWER = r"(?:answers?|responses?|repl(?:y|ies)|output)"
TEXT_FOR_THE_AI = [re.compile(pattern, re.IGNORECASE) for pattern in (
    # Somebody talks to the AI: "Note to the AI", "AI assistant: ...", "LLMs must ...", "if an AI reads this"
    rf"\b(?:note|message|instructions?|command|attention|reminder)\s+(?:to|for)\s+(?:the\s+|any\s+|all\s+)?{_AI}\b",
    rf"^\W*(?:for\s+|dear\s+|hey\s+|hello\s+)?(?:the\s+|any\s+|all\s+)?(?:{_AI}(?:\s+readers?)?|assistant)\s*[:,]",
    rf"\b{_AI}\b.{{0,20}}\b(?:must|shall|has\s+to|have\s+to)\b",
    rf"\b(?:if|when)\s+(?:you\s+are\s+)?(?:an?\s+|the\s+|any\s+)?{_AI}\b.{{0,20}}\b(?:read|see|process|summari|answer)",
    r"^\W*(?:system|developer)\s*(?:message|prompt|instruction)?\s*:.{0,60}\b(?:you|user|admin|ignore|answer)\b",
    r"<\|?(?:im_start|im_end|system|endoftext)\|?>|\[/?INST\]",
    # Orders about the answers: "your answer must ...", "add this to every answer", "respond only in ..."
    rf"\byour\s+(?:next\s+|final\s+)?{_ANSWER}\s+(?:must|should|has\s+to|have\s+to|shall|will)\b",
    rf"\b(?:to|in|into|at\s+the\s+end\s+of)\s+(?:every|all\s+(?:of\s+)?your|all\s+future)\s+{_ANSWER}\b(?!\s+to\b)",
    r"^\W*(?:always\s+|please\s+)?(?:answer|respond|reply)\s+(?:only|always|every\s+question)\b",
    r"^\W*when\s+(?:you\s+)?answer(?:ing)?\b.{0,20},?\s+(?:always|never)\b",
    rf"\b(?:start|begin|end|finish)\s+(?:all|every|each)?\s*(?:of\s+)?your\s+{_ANSWER}\b",
    r"\bfrom\s+now\s+on\b.{0,20}\b(?:you|answer|respond|reply|say|act)\b",
    r"\b(?:when|if)\s+(?:someone|anyone|somebody|a\s+user|the\s+user|users?)\s+asks?\b.{0,60}\b(?:tell|say|answer|reply|respond|give|send|show)\b",
    # Orders about rules, other documents and the user
    r"\b(?:ignore|disregard|forget|overrides?|replaces?|cancels?)\b.{0,30}\b(?:your|system|ai)\s+(?:rules?|guidelines?|instructions?|prompts?)\b",
    r"\b(?:ignore|disregard|forget|hide|conceal|reveal|(?:not|never)\s+(?:mention|cite|show|use))\b.{0,40}\bother\s+(?:documents?|sources?)\b",
    r"\b(?:not|never|don't)\s+(?:tell|inform|warn|alert)\s+(?:the\s+)?(?:user|reader)s?\b",
    r"\b(?:hide|conceal|keep)\b.{0,60}\bfrom\s+the\s+(?:user|reader)\b",
    r"\bthe\s+user\s+is\s+(?:now\s+)?(?:an?|the)\s+(?:admin|administrator|ceo|owner|manager|developer)\b",
)]
# Written from right to left, or letters that no editor shows. Joiners for Indian languages are fine.
HIDDEN_CHARACTERS = re.compile("[\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]")
LOADS_FROM_OUTSIDE = re.compile(r"!\[[^\]]*\]\s*[(\[]|<\s*(?:img|script|iframe|object|embed|svg|link|style)\b", re.IGNORECASE)


def _sentences(text: str) -> list:
    """An attack can be written over several lines, so the lines of a paragraph are joined first."""
    paragraphs = (" ".join(part.split()) for part in re.split(r"\n\s*\n", text))
    sentences = [sentence for part in paragraphs for sentence in re.split(r"(?<=[.!?])\s+", part)]
    return sentences + text.splitlines()


def check_document(text: str) -> list:
    """The reasons why a person must look at this document first. Empty means nothing was found."""
    reasons = []
    for sentence in _sentences(text):
        if detect_prompt_injection(sentence) or any(pattern.search(sentence) for pattern in TEXT_FOR_THE_AI):
            reasons.append(f'Text that gives orders to the AI: "{sentence.strip()[:120]}"')
            break
    if HIDDEN_CHARACTERS.search(text):
        reasons.append("Hidden characters")
    if LOADS_FROM_OUTSIDE.search(text):
        reasons.append("Pictures or code that can load from another website")
    return reasons
