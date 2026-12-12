"""Administrative audit log.

Records who did what and when. Never store passwords, password hashes,
session tokens, CSRF tokens or private HR message bodies in ``details``.
"""

import os
import time
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import JSON, ForeignKey, Integer, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from .database import Base, User
except ImportError:  # started from inside backend/ (legacy layout)
    from database import Base, User


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[int] = mapped_column(Integer, index=True)


def client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    if os.environ.get("VERCEL"):
        # Vercel's edge sets this header (client-supplied values are replaced).
        forwarded = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64]
    return request.client.host if request.client else None


def record(
    db: Session,
    action: str,
    *,
    actor: User | None = None,
    entity_type: str | None = None,
    entity_id: int | str | None = None,
    request: Request | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Add an audit entry to the current transaction (the caller commits)."""
    entry = AuditLog(
        actor_id=actor.id if actor is not None else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        ip_address=client_ip(request),
        details=details or {},
        created_at=int(time.time()),
    )
    db.add(entry)
    return entry


class AuditLogView(BaseModel):
    id: int
    actor_id: int | None
    actor_name: str | None
    action: str
    entity_type: str | None
    entity_id: str | None
    ip_address: str | None
    details: dict[str, Any]
    created_at: datetime


class AuditLogPage(BaseModel):
    items: list[AuditLogView]
    total: int
    page: int
    page_size: int


def create_audit_router(get_db, require_admin) -> APIRouter:
    router = APIRouter(tags=["Audit"])

    @router.get(
        "/api/v1/admin/audit-logs",
        response_model=AuditLogPage,
        dependencies=[Depends(require_admin)],
    )
    def list_audit_logs(
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
        action: Annotated[str | None, Query(max_length=80)] = None,
        actor_id: Annotated[int | None, Query(gt=0)] = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 50,
    ):
        try:
            from .permissions import audit_visibility
        except ImportError:  # legacy layout
            from permissions import audit_visibility
        # Entries about confidential records are only listed to holders of that permission.
        conditions = [audit_visibility(admin)]
        if action:
            conditions.append(AuditLog.action == action)
        if actor_id:
            conditions.append(AuditLog.actor_id == actor_id)
        total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions))
        rows = db.execute(
            select(AuditLog, User.name)
            .outerjoin(User, User.id == AuditLog.actor_id)
            .where(*conditions)
            .order_by(AuditLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return AuditLogPage(
            items=[
                AuditLogView(
                    id=entry.id,
                    actor_id=entry.actor_id,
                    actor_name=name,
                    action=entry.action,
                    entity_type=entry.entity_type,
                    entity_id=entry.entity_id,
                    ip_address=entry.ip_address,
                    details=entry.details or {},
                    created_at=datetime.fromtimestamp(entry.created_at, tz=timezone.utc),
                )
                for entry, name in rows
            ],
            total=total or 0,
            page=page,
            page_size=page_size,
        )

    return router
