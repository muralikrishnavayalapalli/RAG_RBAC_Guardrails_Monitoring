"""Who sent this request? Used by all protected routes."""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer

from app.auth.security import decode_jwt_token
from app.auth.users import get_user_role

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
