from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[int] = mapped_column(Integer)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Login identifier: the employee ID (e.g. E1001) for employees. Older
    # accounts may use a work email here. Always stored case-folded.
    identity: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150))
    password_hash: Mapped[str] = mapped_column(String(512))
    # "user" (employee) or "admin" (HR staff; what they may do: permissions.py).
    role: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Contact details confirmed by HR; the employee may also sign in with email.
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(30))
    # Contact details proposed by the employee, waiting for HR validation.
    pending_email: Mapped[str | None] = mapped_column(String(254))
    pending_phone: Mapped[str | None] = mapped_column(String(30))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    job_title: Mapped[str | None] = mapped_column(String(150))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[int | None] = mapped_column(Integer)
    last_login_at: Mapped[int | None] = mapped_column(Integer)
    password_changed_at: Mapped[int | None] = mapped_column(Integer)
    # HR permissions (backend/permissions.py). NULL = the standard set.
    permissions: Mapped[list[str] | None] = mapped_column(JSON)


Index("uq_users_email", User.email, unique=True)
Index("ix_users_department_id", User.department_id)


class LoginSession(Base):
    __tablename__ = "login_sessions"

    # SHA-256 of the session cookie value; the raw token is never stored.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[int] = mapped_column(Integer, index=True)


class LoginLimit(Base):
    __tablename__ = "login_limits"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[int] = mapped_column(Integer, index=True)
