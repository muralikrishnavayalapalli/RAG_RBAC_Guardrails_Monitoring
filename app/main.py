import json
import logging
import math
import os
import time
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import text

from app.auth import login_lock
from app.auth.database import engine
from app.auth.security import decode_jwt_token
from app.auth.users import verify_credentials, get_user_role, create_access_token
from app.embeddings import get_embeddings
from app.guardrails.guardrail import AIUnavailableError, check_input_guardrail
from app.pipeline.rag_chain import generate_response_with_sources
from app.utils import question_limit
from app.utils.small_talk import get_small_talk_response
from app.utils.audit_logger import log_audit_event
from app.utils.request_trace import new_request_id, trace_event, get_request_traces
from app.utils.audit_reader import read_audit_events, summarize_events
from app.utils.index_state import get_index_generation, open_index

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
# The website calls the API from its own server, so browsers need no access by default.
ALLOWED_ORIGINS = [item.strip() for item in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if item.strip()]
if APP_ENV == "production" and "*" in ALLOWED_ORIGINS:
    raise RuntimeError("CORS_ALLOWED_ORIGINS must name each website; * is not allowed in production.")
if APP_ENV == "production" and not os.getenv("GROQ_API_KEY", "").strip():
    raise RuntimeError("GROQ_API_KEY must be configured in production.")

app = FastAPI(
    title="Enterprise RBAC RAG API",
    description="Internal company RAG API with JWT authentication, hybrid retrieval and guarded responses.",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


logger = logging.getLogger(__name__)

AI_DOWN_MESSAGE = "The AI service is not available right now. Please try again in a minute."
FAILED_MESSAGE = "Request could not be completed."

# Spaces at both ends do not count.
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class ChatRequest(BaseModel):
    question: Question


@app.exception_handler(RequestValidationError)
def invalid_request(_request, error: RequestValidationError):
    """One clear sentence. The standard answer would send the password or the long text back."""
    fields = {item["loc"][-1] for item in error.errors()}
    if "question" in fields:
        message = "Please write a question of 1 to 1,000 characters."
    elif fields & {"username", "password"}:
        message = "Please enter a valid username and password."
    else:
        message = "The request is not valid."
    return JSONResponse(status_code=422, content={"detail": message})


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(credentials=Depends(bearer_scheme)):
    """Authenticate identity from JWT, but always resolve current permissions from the DB."""
    if credentials is None or not getattr(credentials, "credentials", None):
        raise HTTPException(status_code=401, detail="Missing bearer token")

    payload = decode_jwt_token(credentials.credentials)
    username = payload.get("sub") if payload else None
    if not username:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    current_role = get_user_role(username)
    if not current_role:
        raise HTTPException(status_code=401, detail="User account is no longer available")
    return {"username": username, "role": current_role}


@app.get("/health/live")
def health_live():
    """Liveness only: no database, vector-store or model loading."""
    return {"status": "alive"}


@app.get("/health/ready")
def health_ready():
    """Readiness checks local critical dependencies without calling the external LLM."""
    checks = {}

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"

    try:
        persist_directory = "./chroma_db"
        vectorstore = open_index(persist_directory, get_embeddings())
        chunk_count = vectorstore._collection.count()
        if chunk_count < 1:
            raise RuntimeError("Active vector collection is empty")
        checks["vector_store"] = {"status": "ok", "chunks": chunk_count}
        generation = get_index_generation(persist_directory)
    except Exception:
        checks["vector_store"] = {"status": "error"}
        generation = None

    ready = checks.get("database") == "ok" and checks.get("vector_store", {}).get("status") == "ok"
    payload = {
        "status": "ready" if ready else "not_ready",
        "checks": checks,
        "index_generation": generation,
    }
    return JSONResponse(status_code=200 if ready else 503, content=payload)


@app.get("/health")
def health_check():
    """Compatibility health route used by the Docker healthcheck."""
    return health_ready()


@app.post("/api/v1/auth/login")
def login(request: LoginRequest):
    username = request.username.lower()
    role = get_user_role(username)

    def record(status: str):
        # People sometimes type their password as the name, so an unknown name is not saved.
        log_audit_event(username if role else "(unknown)", role or "unknown", "LOGIN", "", status, [])

    wait_seconds = login_lock.start_try(username)
    if wait_seconds:
        record("LOCKED")
        minutes = math.ceil(wait_seconds / 60)
        raise HTTPException(
            status_code=429,
            detail=f"Too many wrong passwords. Please try again in {minutes} minute{'s' if minutes > 1 else ''}.",
            headers={"Retry-After": str(wait_seconds)},
        )
    if not verify_credentials(username, request.password):
        record("WRONG_PASSWORD")
        raise HTTPException(status_code=401, detail="Invalid username or password")
    login_lock.login_worked(username)
    record("PASSED")
    token = create_access_token(username, role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": username,
        "role": role,
    }


def answer_steps(question: str, user: dict, action: str):
    """The one path of a question, used by both chat routes.

    Yields the progress ("checking", "processing"), then one result: "answer", "blocked" or
    "failed". The audit log is written before the result, so a closed page cannot skip it.
    """
    role = user["role"]
    trace_id = new_request_id()

    def finish(audit_status: str, sources: list, trace_status: str, decision: str, reason: str = None):
        details = {"reason_code": reason} if reason else {}
        trace_event(trace_id, "final_decision", trace_status, decision=decision, **details)
        log_audit_event(user["username"], role, action, question, audit_status, sources)

    trace_event(trace_id, "request", "started", decision="pending", role=role)
    yield {"step": "checking"}
    try:
        small_talk = get_small_talk_response(question)
        if small_talk:
            finish("PASSED", [], "ok", "small_talk_completed")
            yield {"step": "answer", "response": small_talk, "sources": []}
            return

        started = time.perf_counter()
        violation = check_input_guardrail(question, trace_id=trace_id)
        if violation:
            finish(f"BLOCKED: {violation}", [], "refused", "input_guardrail_block")
            yield {"step": "blocked", "message": violation}
            return
        trace_event(
            trace_id, "input_guardrail", "allowed", elapsed_ms=(time.perf_counter() - started) * 1000,
            decision="allow", reason_code="passed",
        )

        yield {"step": "processing"}
        # The pipeline returns only after its output guardrail has checked the answer.
        response, sources = generate_response_with_sources(
            role, question, username=user["username"], input_guardrail_checked=True, trace_id=trace_id,
        )
        log_audit_event(user["username"], role, action, question, "PASSED", sources)
        result = {"step": "answer", "response": response, "sources": sources}
    except AIUnavailableError:
        finish("FAILED", [], "error", "request_failed", "ai_unavailable")
        result = {"step": "failed", "status": 503, "message": AI_DOWN_MESSAGE}
    except Exception:
        logger.exception("Chat request failed.")
        finish("FAILED", [], "error", "request_failed", "internal_error")
        result = {"step": "failed", "status": 500, "message": FAILED_MESSAGE}
    yield result


def get_asking_user(user=Depends(get_current_user)):
    """The signed-in user, if there were not too many questions in the last minute."""
    if not question_limit.allow(user["username"]):
        raise HTTPException(status_code=429, detail="Too many questions. Please wait a minute and try again.")
    return user


@app.post("/api/v1/chat")
def chat(request: ChatRequest, user=Depends(get_asking_user)):
    *_progress, result = answer_steps(request.question, user, "CHAT")
    if result["step"] == "failed":
        raise HTTPException(status_code=result["status"], detail=result["message"])
    if result["step"] == "blocked":
        return {"response": result["message"], "sources": [], "guardrail_triggered": True}
    return {"response": result["response"], "sources": result["sources"], "role": user["role"]}


@app.post("/api/v1/chat/stream")
def chat_stream(request: ChatRequest, user=Depends(get_asking_user)):
    """POST, because a question in the web address would be saved in server logs."""
    def send(event: str, **data) -> str:
        return f"data: {json.dumps({'event': event, **data})}\n\n"

    def event_generator():
        yield send("metadata", role=user["role"])
        for item in answer_steps(request.question, user, "STREAM"):
            if item["step"] == "answer":
                yield send("token", token=item["response"])
                yield send("done", sources=item["sources"])
            elif item["step"] in {"blocked", "failed"}:
                yield send("error", message=item["message"])
            else:
                yield send(item["step"])

    return StreamingResponse(
        event_generator(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/v1/traces")
def request_traces(user=Depends(get_current_user)):
    """Admin-only in-memory request trace summary."""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return {"traces": get_request_traces()}


@app.get("/api/v1/audit/summary")
def audit_summary(user=Depends(get_current_user)):
    """Admin-only aggregate view over the security audit log."""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return summarize_events(read_audit_events())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
