"""The rules for uploaded documents.

A normal team file is checked automatically and is then searchable at once, marked "not reviewed".
Policies, files for the whole company and suspicious files wait for the owner of the department.
"""
import base64
import json
import logging
import re
import threading
import unicodedata
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.auth import database
from app.auth.models import DepartmentOwner, Document
from app.auth.users import DEMO_MODE
from app.documents import indexer
from app.documents.readers import FILE_TYPES, UnreadableFile, read_file
from app.guardrails.document_check import check_document
from app.guardrails.guardrail import detect_pii

MAX_CHARACTERS = 50_000
UPLOADS_PER_HOUR = 10
MAX_FILE_BYTES = 3 * 1024 * 1024  # Vercel accepts 4.5 MB, and base64 makes a file one third larger
DEMO_MINUTES = 60

logger = logging.getLogger(__name__)
_change = threading.RLock()  # one change at a time, so two reviews cannot cross


class DocumentError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def is_owner(user: dict) -> bool:
    with database.SessionLocal() as db:
        return db.query(DepartmentOwner).filter_by(username=user["username"], department=user["role"]).first() is not None


def _clean_name(name: str) -> str:
    name = unicodedata.normalize("NFKC", name).replace("\\", "/").rsplit("/", 1)[-1]
    name = " ".join(re.sub(r"[^\w .,()&-]", " ", name).split())[-100:].strip()
    if not name.lower().endswith(FILE_TYPES) or len(name) < 4:
        raise DocumentError(422, f"Please choose a file of this type: {', '.join(FILE_TYPES)}.")
    return name


def _reasons(name: str, text: str, company: bool, policy: bool, replaces_verified: bool) -> list:
    reasons = check_document(f"{name.rsplit('.', 1)[0]}\n\n{text}")
    if any(detect_pii(line) for line in text.splitlines()):
        reasons.append("Private data (phone, email, Aadhaar, PAN or card number)")
    if company:
        reasons.append("Visible to the whole company")
    if policy:
        reasons.append("Official policy")
    if replaces_verified:
        reasons.append("New version of a verified document")
    return reasons


def _publish(**change) -> None:
    try:
        indexer.publish(**change)
    except Exception as error:
        logger.exception("The search index could not be changed.")
        raise DocumentError(503, "The document could not be added to the search. Please try again.") from error


def _text_from(name: str, file: str) -> str:
    try:
        data = base64.b64decode(file, validate=True)
    except ValueError as error:
        raise DocumentError(422, "The file could not be read.") from error
    if len(data) > MAX_FILE_BYTES:
        raise DocumentError(413, f"The file is too large. The limit is {MAX_FILE_BYTES // 1024 // 1024} MB.")
    try:
        return read_file(name, data)
    except UnreadableFile as error:
        raise DocumentError(422, str(error)) from error


def _check_hourly_limit(db, user: dict) -> None:
    recent = db.query(Document).filter(
        Document.uploaded_by == user["username"], Document.uploaded_at > now() - timedelta(hours=1),
    ).count()
    if recent >= UPLOADS_PER_HOUR:
        raise DocumentError(429, f"You can upload {UPLOADS_PER_HOUR} files in one hour. Please try again later.")


def upload(user: dict, name: str, file: str = None, text: str = "", company: bool = False, policy: bool = False, replaces: str = None) -> dict:
    if user["role"] == "admin":
        raise DocumentError(403, "Admins manage the system. Documents are uploaded by the departments.")
    name = _clean_name(name)
    if file is not None:
        with database.SessionLocal() as db:
            _check_hourly_limit(db, user)  # before the expensive reading
        text = _text_from(name, file)
    text = text.replace("\r\n", "\n").strip()
    if not text or len(text) > MAX_CHARACTERS or "\x00" in text:
        raise DocumentError(422, f"The file must contain text, at most {MAX_CHARACTERS:,} characters.")
    company = company or user["role"] == "general"  # everyone reads general documents
    content_hash = indexer._sha(text)

    with _change, database.SessionLocal() as db:
        _check_hourly_limit(db, user)
        same = db.query(Document).filter(
            Document.department == user["role"], Document.content_hash == content_hash,
            Document.status.in_((*indexer.IN_THE_SEARCH, "waiting")),
        ).first()
        if same:
            raise DocumentError(409, f'This text is already there: "{same.name}".')

        old = None
        if replaces:
            old = _visible(db, user, replaces)
            if old.uploaded_by != user["username"]:
                raise DocumentError(403, "You can replace only your own documents.")
            if old.status not in indexer.IN_THE_SEARCH:
                raise DocumentError(409, "Only a document that is in the search can be replaced.")

        # Without the last point, a verified policy could be swapped with an unchecked text.
        reasons = _reasons(name, text, company, policy, bool(old and old.status == "verified"))
        document = Document(
            id=uuid4().hex, name=name, text=text, content_hash=content_hash, department=user["role"],
            company=company, policy=policy, status="waiting" if reasons else "not reviewed",
            reasons=json.dumps(reasons), uploaded_by=user["username"], uploaded_at=now(),
            version=old.version + 1 if old else 1, replaces=old.id if old else None,
        )
        db.add(document)
        if not reasons:
            if old:
                old.status = "replaced"
            _publish(add=document, remove=[old.id] if old else [])
        db.commit()
        return describe(document, user, owner=False)


def review(user: dict, document_id: str, approve: bool) -> dict:
    with _change, database.SessionLocal() as db:
        document = _visible(db, user, document_id)
        if document.department != user["role"] or not is_owner(user):
            raise DocumentError(403, "Only the owner of this department can review its documents.")
        if document.uploaded_by == user["username"]:
            raise DocumentError(403, "You cannot review your own document. Another owner must do it.")
        allowed = ("waiting", "not reviewed") if approve else ("waiting", "not reviewed", "verified")
        if document.status not in allowed:
            raise DocumentError(409, f"This document is already {document.status}.")

        was_in_search = document.status in indexer.IN_THE_SEARCH
        document.status = "verified" if approve else "rejected"
        document.reviewed_by, document.reviewed_at = user["username"], now()
        if approve:
            old = db.get(Document, document.replaces) if document.replaces else None
            replace_old = old is not None and old.status in indexer.IN_THE_SEARCH
            if replace_old:
                old.status = "replaced"
            _publish(add=document, remove=[old.id] if replace_old else [])
        elif was_in_search:
            _publish(remove=[document.id])
        db.commit()
        return describe(document, user, owner=True)


def _delete(db, documents: list) -> list:
    names = [document.name for document in documents]
    in_search = [document.id for document in documents if document.status in indexer.IN_THE_SEARCH]
    if in_search:
        _publish(remove=in_search)
    for document in documents:
        db.delete(document)
    db.commit()
    return names


def delete(user: dict, document_id: str) -> str:
    _only_admin(user)
    with _change, database.SessionLocal() as db:
        return _delete(db, [_visible(db, user, document_id)])[0]


def delete_from_user(user: dict, username: str) -> list:
    """After a hacked account: remove everything that it uploaded."""
    _only_admin(user)
    with _change, database.SessionLocal() as db:
        return _delete(db, db.query(Document).filter(Document.uploaded_by == username.lower()).all())


def remove_expired(now: datetime) -> None:
    with _change, database.SessionLocal() as db:
        old = db.query(Document).filter(Document.uploaded_at < now - timedelta(minutes=DEMO_MINUTES)).all()
        if old:
            _delete(db, old)


def clean_up_demo() -> None:
    """Everybody can sign in to the public demo, so uploads stay there for one hour only."""
    if DEMO_MODE:
        try:
            remove_expired(now())
        except Exception:
            logger.exception("Old demo documents could not be removed.")


def list_documents(user: dict) -> dict:
    owner = is_owner(user)
    with database.SessionLocal() as db:
        documents = db.query(Document).filter(Document.status != "replaced").order_by(Document.uploaded_at.desc()).limit(200)
        return {
            "can_upload": user["role"] != "admin",
            "is_owner": owner,
            "is_admin": user["role"] == "admin",
            "max_characters": MAX_CHARACTERS,
            "max_file_bytes": MAX_FILE_BYTES,
            "file_types": list(FILE_TYPES),
            "deleted_after_minutes": DEMO_MINUTES if DEMO_MODE else None,
            "documents": [describe(item, user, owner) for item in documents if _may_see(item, user, owner)],
        }


def read(user: dict, document_id: str) -> dict:
    owner = is_owner(user)
    with database.SessionLocal() as db:
        document = _visible(db, user, document_id, owner)
        return {**describe(document, user, owner), "text": document.text}


def _may_see(document: Document, user: dict, owner: bool) -> bool:
    if user["role"] == "admin" or document.uploaded_by == user["username"]:
        return True
    if document.status in indexer.IN_THE_SEARCH:
        return document.company or document.department == user["role"]
    return owner and document.department == user["role"]


def _visible(db, user: dict, document_id: str, owner: bool = None) -> Document:
    """A document of another department looks like one that does not exist."""
    document = db.get(Document, document_id)
    if document is None or not _may_see(document, user, is_owner(user) if owner is None else owner):
        raise DocumentError(404, "This document was not found.")
    return document


def _only_admin(user: dict) -> None:
    if user["role"] != "admin":
        raise DocumentError(403, "Only the admin can delete documents.")


def describe(document: Document, user: dict, owner: bool) -> dict:
    mine = document.uploaded_by == user["username"]
    return {
        "id": document.id,
        "name": document.name,
        "department": document.department,
        "company": document.company,
        "policy": document.policy,
        "status": document.status,
        "reasons": json.loads(document.reasons),
        "version": document.version,
        "uploaded_by": document.uploaded_by,
        "uploaded_at": document.uploaded_at.isoformat() + "Z",
        "reviewed_by": document.reviewed_by,
        "can_review": owner and not mine and document.department == user["role"] and document.status != "rejected",
        "can_replace": mine and document.status in indexer.IN_THE_SEARCH,
        "can_delete": user["role"] == "admin",
    }
