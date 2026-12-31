import json
import logging
import math
import os
import time
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import text
from langchain_chroma import Chroma

from app.auth import login_lock
from app.auth.database import engine
from app.auth.security import decode_jwt_token
from app.auth.users import verify_credentials, get_user_role, create_access_token
from app.embeddings import get_embeddings
from app.guardrails.guardrail import AIUnavailableError, check_input_guardrail
from app.pipeline.rag_chain import generate_response_with_sources
from app.utils.small_talk import get_small_talk_response
from app.utils.audit_logger import log_audit_event
from app.utils.request_trace import new_request_id, trace_event, get_request_traces
from app.utils.audit_reader import read_audit_events, summarize_events
from app.utils.index_state import get_active_collection_name, get_index_generation

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
_configured_origins = os.getenv("CORS_ALLOWED_ORIGINS", "").strip()
if _configured_origins:
    ALLOWED_ORIGINS = [origin.strip() for origin in _configured_origins.split(",") if origin.strip()]
elif APP_ENV == "production":
    raise RuntimeError("CORS_ALLOWED_ORIGINS must be configured in production.")
else:
    ALLOWED_ORIGINS = ["http://localhost:8501", "http://127.0.0.1:8501"]

if APP_ENV == "production" and ("*" in ALLOWED_ORIGINS or not ALLOWED_ORIGINS):
    raise RuntimeError("Production CORS origins must be explicit; wildcard origins are not allowed.")
if APP_ENV == "production" and not os.getenv("GROQ_API_KEY", "").strip():
    raise RuntimeError("GROQ_API_KEY must be configured in production.")

app = FastAPI(
    title="Enterprise RBAC RAG API",
    description="Internal company RAG API with JWT authentication, hybrid retrieval and guarded responses.",
    version="2.1.0",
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
        if not os.path.isdir(persist_directory):
            raise RuntimeError("Vector store directory is missing")
        vectorstore = Chroma(
            collection_name=get_active_collection_name(persist_directory),
            persist_directory=persist_directory,
            embedding_function=get_embeddings(),
        )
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
    wait_seconds = login_lock.start_try(request.username)
    if wait_seconds:
        minutes = math.ceil(wait_seconds / 60)
        raise HTTPException(
            status_code=429,
            detail=f"Too many wrong passwords. Please try again in {minutes} minute{'s' if minutes > 1 else ''}.",
            headers={"Retry-After": str(wait_seconds)},
        )
    if not verify_credentials(request.username, request.password):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    login_lock.login_worked(request.username)
    role = get_user_role(request.username)
    token = create_access_token(request.username, role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": request.username,
        "role": role,
    }


def record_failure(trace_id: str, user: dict, action: str, question: str, error: Exception):
    """Close the trace, write the audit log and return (HTTP status, message for the user)."""
    ai_down = isinstance(error, AIUnavailableError)
    if not ai_down:
        logger.error("Chat request failed.", exc_info=error)
    trace_event(
        trace_id, "final_decision", "error", decision="request_failed",
        reason_code="ai_unavailable" if ai_down else "internal_error",
    )
    log_audit_event(user["username"], user["role"], action, question, "FAILED", [])
    return (503, AI_DOWN_MESSAGE) if ai_down else (500, FAILED_MESSAGE)


@app.post("/api/v1/chat")
def chat(request: ChatRequest, user=Depends(get_current_user)):
    username = user["username"]
    role = user["role"]

    small_talk_response = get_small_talk_response(request.question)
    if small_talk_response:
        log_audit_event(username, role, "CHAT", request.question, "PASSED", [])
        return {"response": small_talk_response, "sources": [], "role": role}

    trace_id = new_request_id()
    trace_event(trace_id, "request", "started", decision="pending", role=role)
    guardrail_started = time.perf_counter()
    try:
        violation = check_input_guardrail(request.question, trace_id=trace_id)
    except Exception as error:
        status, message = record_failure(trace_id, user, "CHAT", request.question, error)
        raise HTTPException(status_code=status, detail=message)
    trace_event(
        trace_id, "input_guardrail", "refused" if violation else "allowed",
        elapsed_ms=(time.perf_counter() - guardrail_started) * 1000,
        decision="refuse" if violation else "allow",
        reason_code="guardrail_block" if violation else "passed",
    )
    if violation:
        trace_event(trace_id, "final_decision", "refused", decision="input_guardrail_block")
        log_audit_event(username, role, "CHAT", request.question, f"BLOCKED: {violation}", [])
        return {"response": violation, "sources": [], "guardrail_triggered": True}

    try:
        response, sources = generate_response_with_sources(
            role,
            request.question,
            username=username,
            input_guardrail_checked=True,
            trace_id=trace_id,
        )
    except Exception as error:
        status, message = record_failure(trace_id, user, "CHAT", request.question, error)
        raise HTTPException(status_code=status, detail=message)
    log_audit_event(username, role, "CHAT", request.question, "PASSED", sources)
    return {"response": response, "sources": sources, "role": role}


@app.get("/api/v1/chat/stream")
def chat_stream(question: Annotated[Question, Query()], user=Depends(get_current_user)):
    username = user["username"]
    role = user["role"]

    def event_generator():
        trace_id = new_request_id()
        trace_event(trace_id, "request", "started", decision="pending", role=role)
        yield f"data: {json.dumps({'event': 'metadata', 'role': role})}\n\n"
        yield f"data: {json.dumps({'event': 'checking'})}\n\n"

        small_talk_response = get_small_talk_response(question)
        if small_talk_response:
            log_audit_event(username, role, "STREAM", question, "PASSED", [])
            trace_event(trace_id, "final_decision", "ok", decision="small_talk_completed")
            yield f"data: {json.dumps({'event': 'token', 'token': small_talk_response})}\n\n"
            yield f"data: {json.dumps({'event': 'done', 'sources': []})}\n\n"
            return

        guardrail_started = time.perf_counter()
        try:
            violation = check_input_guardrail(question, trace_id=trace_id)
        except Exception as error:
            trace_event(trace_id, "input_guardrail", "error", elapsed_ms=(time.perf_counter() - guardrail_started) * 1000, decision="error", reason_code="guardrail_error")
            _status, message = record_failure(trace_id, user, "STREAM", question, error)
            yield f"data: {json.dumps({'event': 'error', 'message': message})}\n\n"
            return

        trace_event(
            trace_id, "input_guardrail", "refused" if violation else "allowed",
            elapsed_ms=(time.perf_counter() - guardrail_started) * 1000,
            decision="refuse" if violation else "allow",
            reason_code="guardrail_block" if violation else "passed",
        )
        if violation:
            trace_event(trace_id, "final_decision", "refused", decision="input_guardrail_block")
            log_audit_event(username, role, "STREAM", question, f"BLOCKED: {violation}", [])
            yield f"data: {json.dumps({'event': 'error', 'message': violation})}\n\n"
            return

        yield f"data: {json.dumps({'event': 'processing'})}\n\n"
        try:
            response, sources = generate_response_with_sources(
                role, question, username=username,
                input_guardrail_checked=True, trace_id=trace_id,
            )
        except Exception as error:
            trace_event(trace_id, "pipeline", "error", decision="request_failed", reason_code="pipeline_error")
            _status, message = record_failure(trace_id, user, "STREAM", question, error)
            yield f"data: {json.dumps({'event': 'error', 'message': message})}\n\n"
            return

        # The pipeline returns only after its output guardrail has checked the answer.
        yield f"data: {json.dumps({'event': 'token', 'token': response})}\n\n"
        log_audit_event(username, role, "STREAM", question, "PASSED", sources)
        yield f"data: {json.dumps({'event': 'done', 'sources': sources})}\n\n"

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
