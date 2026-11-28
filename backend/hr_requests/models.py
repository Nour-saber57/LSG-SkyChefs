from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

try:
    from ..database import Base
except ImportError:  # started from inside backend/ (legacy layout)
    from database import Base


class HRRequest(Base):
    """One employee request to HR, whatever the service."""

    __tablename__ = "hr_requests"
    __table_args__ = (
        UniqueConstraint("legacy_source", "legacy_id", name="uq_hr_requests_legacy"),
        CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')", name="ck_hr_requests_priority"
        ),
        Index("ix_hr_requests_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Human-friendly reference such as SAL-2026-000123. Assigned right after
    # the row receives its id, inside the same transaction.
    reference: Mapped[str | None] = mapped_column(String(32), unique=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str] = mapped_column(String(30), index=True)
    status: Mapped[str] = mapped_column(String(30), index=True)
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text, default="")
    # Service-specific fields, validated by each service before saving
    # (e.g. holiday start_date/end_date).
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[int] = mapped_column(Integer, index=True)
    updated_at: Mapped[int] = mapped_column(Integer)
    due_at: Mapped[int | None] = mapped_column(Integer, index=True)
    completed_at: Mapped[int | None] = mapped_column(Integer)
    # HR administrator who took the latest decision (approve/reject/respond).
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[int | None] = mapped_column(Integer)
    # Where a record migrated from the original per-service tables came from.
    legacy_source: Mapped[str | None] = mapped_column(String(40))
    legacy_id: Mapped[int | None] = mapped_column(Integer)


class RequestEvent(Base):
    """Timeline entry: status changes, assignments, HR replies and notes.

    ``internal`` entries (private HR notes, assignments, priority changes)
    are never returned to employees.
    """

    __tablename__ = "request_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("hr_requests.id"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(30))
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str | None] = mapped_column(String(30))
    body: Mapped[str | None] = mapped_column(Text)
    internal: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[int] = mapped_column(Integer)
