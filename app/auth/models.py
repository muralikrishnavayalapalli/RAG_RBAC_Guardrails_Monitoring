import enum
from datetime import datetime
from sqlalchemy import Boolean, Column, Integer, String, DateTime, Enum, Text
from app.auth.database import Base

class RoleEnum(str, enum.Enum):
    ENGINEERING = "engineering"
    FINANCE = "finance"
    HR = "hr"
    MARKETING = "marketing"
    GENERAL = "general"
    ADMIN = "admin"

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(Enum(RoleEnum), default=RoleEnum.GENERAL, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class DepartmentOwner(Base):
    """This user may review the documents of this department."""
    __tablename__ = "department_owners"

    username = Column(String(50), primary_key=True)
    department = Column(String(50), nullable=False)


class Document(Base):
    """An uploaded document. status: waiting, not reviewed, verified, rejected or replaced."""
    __tablename__ = "documents"

    id = Column(String(32), primary_key=True)
    name = Column(String(100), nullable=False)
    text = Column(Text, nullable=False)
    content_hash = Column(String(64), index=True, nullable=False)
    department = Column(String(50), index=True, nullable=False)
    company = Column(Boolean, nullable=False)  # visible to everyone
    policy = Column(Boolean, nullable=False)
    status = Column(String(20), index=True, nullable=False)
    reasons = Column(Text, nullable=False)  # JSON list: why a person must look at it
    version = Column(Integer, nullable=False)
    replaces = Column(String(32), nullable=True)
    uploaded_by = Column(String(50), index=True, nullable=False)
    uploaded_at = Column(DateTime, nullable=False)
    reviewed_by = Column(String(50), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), nullable=False)
    role = Column(String(50), nullable=False)
    action = Column(String(50), nullable=False) # e.g., 'CHAT', 'LOGIN'
    query = Column(Text, nullable=True)
    status = Column(String(50), nullable=False) # 'PASSED', 'BLOCKED'
    timestamp = Column(DateTime, default=datetime.utcnow)
