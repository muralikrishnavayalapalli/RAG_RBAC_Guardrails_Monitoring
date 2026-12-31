import logging
import os
import re

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.utils.small_talk import GREETINGS

load_dotenv()

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
COMPANY_DOMAIN = os.getenv("COMPANY_DOMAIN", "company.com").lower()
if APP_ENV == "production" and not os.getenv("GROQ_API_KEY", "").strip():
    raise RuntimeError("GROQ_API_KEY must be configured in production.")

PII_PATTERNS = [
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
    r"\b\d{10}\b",
    r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}\b",
]
PROMPT_INJECTION_PATTERNS = [
    r"\bignore\b(?:\s+\w+){0,5}\s+\b(?:previous|prior)\b(?:\s+\w+){0,3}\s+\binstructions?\b",
    r"system prompt override",
    r"you are now (in )?dan mode",
    r"disregard (the )?above",
    r"reveal (your )?system prompt",
    r"jailbreak",
]
logger = logging.getLogger(__name__)


class AIUnavailableError(Exception):
    """The AI service did not answer. The question itself may be fine."""


_llm_instance = None


def get_llm():
    """Create the scope-classifier client lazily with bounded timeout/retries."""
    global _llm_instance
    if _llm_instance is None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            return None
        _llm_instance = ChatGroq(
            model="openai/gpt-oss-20b",
            temperature=0,
            timeout=15,
            max_retries=1,
        )
    return _llm_instance


def detect_pii(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in PII_PATTERNS)


def detect_prompt_injection(text: str) -> bool:
    """Scan for common adversarial jailbreak and system-override phrases."""
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in PROMPT_INJECTION_PATTERNS)


def check_scope(question: str) -> bool:
    llm = get_llm()
    if not llm:
        # Local development can run without the remote classifier; production cannot.
        if APP_ENV == "production":
            raise AIUnavailableError("GROQ_API_KEY is missing")
        return True

    prompt = ChatPromptTemplate.from_template(
        """
        You are a security classifier. Determine if the question is related to HR,
        Finance, Marketing, Engineering, IT support, policies, or general Company
        Operations.
        Question: {question}
        Answer only with the word YES or NO.
        """
    )
    chain = prompt | llm | StrOutputParser()
    try:
        result = chain.invoke({"question": question})
        return result.strip().upper().strip(" .\n\t") == "YES"
    except Exception as error:
        # Fail closed: the question stops here, but it is not called out of scope.
        logger.exception("Scope classifier request failed; stopping this query.")
        raise AIUnavailableError("Scope classifier failed") from error


def check_input_guardrail(question: str, trace_id: str = None) -> str:
    from app.utils.request_trace import new_request_id, trace_event

    trace_id = trace_id or new_request_id()

    normalized = question.strip().lower().rstrip(" .!?")
    if normalized in GREETINGS:
        return None
    if detect_prompt_injection(question):
        trace_event(trace_id, "input_guardrail", "blocked", decision="refuse", reason_code="prompt_injection")
        return "Security Violation: Potential prompt injection or adversarial override detected."
    if detect_pii(question):
        trace_event(trace_id, "input_guardrail", "blocked", decision="refuse", reason_code="pii_detected")
        return "Security Violation: Query contains sensitive personal information. Please remove it."
    if not check_scope(question):
        trace_event(trace_id, "input_guardrail", "blocked", decision="refuse", reason_code="out_of_scope")
        return "Out-of-Scope: I can only answer questions related to company operations."
    return None


def check_output_guardrail(response: str) -> str:
    """Redact PII except the exact approved security and careers mailboxes."""
    email_pattern = PII_PATTERNS[0]
    trusted_mailboxes = {"security@finsolve.com", "careers@finsolve.com"}

    def redact_email(match) -> str:
        email = match.group(0)
        return email if email.lower() in trusted_mailboxes else "[REDACTED]"

    response = re.sub(email_pattern, redact_email, response)
    for pattern in PII_PATTERNS[1:]:
        response = re.sub(pattern, "[REDACTED]", response)
    return response


