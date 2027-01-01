"""The document page of the website."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.auth.current_user import get_current_user
from app.documents import store
from app.utils.audit_logger import log_audit_event

router = APIRouter(prefix="/api/v1/documents")


class Upload(BaseModel):
    """There is no department field: it always comes from the signed-in user."""

    name: str = Field(max_length=300)
    text: str = Field(default="", max_length=200_000)
    file: str | None = Field(default=None, max_length=4_300_000)  # base64, for PDF and Word files
    company: bool = False
    policy: bool = False
    replaces: str | None = Field(default=None, max_length=40)


class Review(BaseModel):
    approve: bool


def _record(user: dict, action: str, status: str, names: list) -> None:
    log_audit_event(user["username"], user["role"], action, "", status.upper(), names)


@router.get("")
def list_documents(user=Depends(get_current_user)):
    store.clean_up_demo()
    return store.list_documents(user)


@router.post("")
def upload(request: Upload, user=Depends(get_current_user)):
    store.clean_up_demo()
    document = store.upload(user, **request.model_dump())
    _record(user, "UPLOAD", document["status"], [document["name"]])
    return document


@router.get("/{document_id}")
def read(document_id: str, user=Depends(get_current_user)):
    return store.read(user, document_id)


@router.post("/{document_id}/review")
def review(document_id: str, request: Review, user=Depends(get_current_user)):
    document = store.review(user, document_id, request.approve)
    _record(user, "REVIEW", document["status"], [document["name"]])
    return document


@router.delete("/by-user/{username}")
def delete_from_user(username: str, user=Depends(get_current_user)):
    names = store.delete_from_user(user, username)
    _record(user, "DELETE", "DELETED", names)
    return {"deleted": len(names)}


@router.delete("/{document_id}")
def delete(document_id: str, user=Depends(get_current_user)):
    name = store.delete(user, document_id)
    _record(user, "DELETE", "DELETED", [name])
    return {"deleted": 1}
