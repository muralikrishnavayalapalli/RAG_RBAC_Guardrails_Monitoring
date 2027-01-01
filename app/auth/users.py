import os
from typing import Dict, List

from app.auth.database import Base, engine, SessionLocal
from app.auth.models import DepartmentOwner, RoleEnum, User
from app.auth.security import hash_password, needs_rehash, verify_password, create_jwt_token

# Keep the current lightweight local bootstrap. Schema evolution will be handled
# separately through migrations; create_all does not replace a migration system.
Base.metadata.create_all(bind=engine)

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
# DEMO_MODE is for a public demo with invented data: the demo accounts also exist in production.
DEMO_MODE = os.getenv("DEMO_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}
ENABLE_DEMO_USERS = os.getenv("ENABLE_DEMO_USERS", "true").strip().lower() in {"1", "true", "yes", "on"}


def demo_users_allowed() -> bool:
    return DEMO_MODE or (APP_ENV in {"development", "test"} and ENABLE_DEMO_USERS)


def seed_default_users():
    """Create the demo accounts, but never in production without DEMO_MODE."""
    if not demo_users_allowed():
        return

    demo_accounts = [
        ("alice", "finance123", RoleEnum.FINANCE, False),
        ("bob", "hr123", RoleEnum.HR, False),
        ("david", "engineering123", RoleEnum.ENGINEERING, False),
        ("charlie", "marketing123", RoleEnum.MARKETING, False),
        ("eve", "general123", RoleEnum.GENERAL, False),
        ("sagar", "admin123", RoleEnum.ADMIN, False),
        # Department owners: they review documents
        ("farah", "financeowner123", RoleEnum.FINANCE, True),
        ("hana", "hrowner123", RoleEnum.HR, True),
        ("esha", "engineeringowner123", RoleEnum.ENGINEERING, True),
        ("mira", "marketingowner123", RoleEnum.MARKETING, True),
        ("gita", "generalowner123", RoleEnum.GENERAL, True),
    ]
    db = SessionLocal()
    try:
        existing = {name for (name,) in db.query(User.username)}
        for username, password, role, owner in demo_accounts:
            if username in existing:
                continue
            db.add(User(username=username, hashed_password=hash_password(password), role=role))
            if owner:
                db.merge(DepartmentOwner(username=username, department=role.value))
        db.commit()
    finally:
        db.close()


seed_default_users()


def create_access_token(username: str, role: str) -> str:
    """Creates a signed access token carrying identity and an informational role claim."""
    return create_jwt_token({"sub": username, "role": role})


def verify_credentials(username: str, password: str) -> bool:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username.lower()).first()
        if not user or not verify_password(password, user.hashed_password):
            return False
        if needs_rehash(user.hashed_password):
            user.hashed_password = hash_password(password)
            db.commit()
        return True
    finally:
        db.close()


def get_user_role(username: str) -> str:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username.lower()).first()
        return user.role.value if user else None
    finally:
        db.close()


def get_all_demo_users() -> List[Dict[str, str]]:
    """Retrieves usernames and roles. Does not return credentials or password hashes."""
    db = SessionLocal()
    try:
        users = db.query(User).all()
        return [{"username": user.username, "role": user.role.value} for user in users]
    finally:
        db.close()


if __name__ == "__main__":
    seed_default_users()
    for username in ["alice", "sagar", "unknown_user"]:
        print(f"User: {username} -> Role: {get_user_role(username)}")
