"""Shared timeline for HR cases that are not employee requests:
contract renewals, disciplinary notices and complaints.

``internal`` entries (private HR notes, assignments) are never shown to the
employee. Bodies of confidential cases are never copied into notifications
or the audit log.
"""

import time
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, UploadFile
from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, or_, select
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from . import audit
    from .database import Base, Department, User
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from database import Base, Department, User


class CaseEvent(Base):
    __tablename__ = "case_events"
    __table_args__ = (Index("ix_case_events_case", "case_type", "case_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    case_type: Mapped[str] = mapped_column(String(30))
    case_id: Mapped[int] = mapped_column(Integer)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(30))
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str | None] = mapped_column(String(30))
    body: Mapped[str | None] = mapped_column(Text)
    internal: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[int] = mapped_column(Integer)


def add_event(db: Session, case_type: str, case_id: int, actor: User | None, kind: str, *,
              from_status: str | None = None, to_status: str | None = None, body: str | None = None,
              internal: bool = False) -> CaseEvent:
    event = CaseEvent(case_type=case_type, case_id=case_id, actor_id=actor.id if actor else None, kind=kind,
                      from_status=from_status, to_status=to_status, body=body, internal=internal,
                      created_at=int(time.time()))
    db.add(event)
    db.flush()
    return event


def timeline(db: Session, case_type: str, case_id: int, *, owner_id: int, for_employee: bool) -> list[dict]:
    query = (select(CaseEvent, User.name, User.role).outerjoin(User, User.id == CaseEvent.actor_id)
             .where(CaseEvent.case_type == case_type, CaseEvent.case_id == case_id).order_by(CaseEvent.id))
    if for_employee:
        query = query.where(CaseEvent.internal.is_(False))
    items = []
    for event, name, role in db.execute(query):
        if for_employee:
            actor = "you" if event.actor_id == owner_id else ("hr" if role else "system")
        else:
            actor = name or "system"
        items.append({"id": event.id, "kind": event.kind, "from_status": event.from_status,
                      "to_status": event.to_status, "body": event.body, "internal": event.internal,
                      "actor_name": actor, "created_at": event.created_at})
    return items


def make_reference(prefix: str, case_id: int, timestamp: int) -> str:
    from datetime import datetime, timezone

    return f"{prefix}-{datetime.fromtimestamp(timestamp, tz=timezone.utc).year}-{case_id:06d}"


# owner_type -> callable(db, case_id, user) -> bool: may this employee see the case
# and its non-internal documents? Registered by each case module on import.
EMPLOYEE_ACCESS: dict = {}


def employee_owns(db: Session, owner_type: str | None, owner_id: int | None, user: User) -> bool:
    check = EMPLOYEE_ACCESS.get(owner_type)
    return bool(check and owner_id is not None and check(db, owner_id, user))


# Audit entity type of documents per case type (confidential ones are hidden
# from HR staff without the permission, see permissions.CONFIDENTIAL_ENTITIES).
DOCUMENT_ENTITY = {"complaint": "complaint_document", "disciplinary_notice": "disciplinary_document",
                   "contract_renewal": "document"}


async def attach_document(db: Session, case_type: str, case_id: int, uploader: User, upload: UploadFile, *,
                          internal: bool, request: Request | None, description: str = ""):
    """Validate and store a file for a case, with a timeline entry and an
    audit record (file names of confidential cases are not logged)."""
    try:
        from .documents import save_document, store_upload
    except ImportError:  # legacy layout
        from documents import save_document, store_upload
    name, extension, data = await store_upload(db, upload)
    document = save_document(db, name=name, extension=extension, data=data, uploader=uploader,
                             description=description, internal=internal, owner_type=case_type, owner_id=case_id)
    add_event(db, case_type, case_id, uploader, "document_added", body=name, internal=internal)
    entity = DOCUMENT_ENTITY.get(case_type, "document")
    details = {"case_type": case_type, "case_id": case_id, "internal": internal}
    if entity == "document":
        details["name"] = name
    audit.record(db, "document.uploaded", actor=uploader, entity_type=entity, entity_id=document.id,
                 request=request, details=details)
    return document


def employee_ref(db: Session, user_id: int) -> dict | None:
    row = db.execute(select(User.id, User.name, User.identity, User.job_title, Department.name)
                     .outerjoin(Department, Department.id == User.department_id).where(User.id == user_id)).first()
    if row is None:
        return None
    return {"id": row[0], "name": row[1], "identity": row[2].upper(), "job_title": row[3], "department": row[4]}


def create_people_router(get_db, require_admin) -> APIRouter:
    """Employee picker for HR forms (contracts, disciplinary notices)."""
    router = APIRouter(tags=["People"])

    @router.get("/api/v1/admin/people")
    def people(admin: User = Depends(require_admin), db: Session = Depends(get_db),
               q: Annotated[str | None, Query(max_length=100)] = None,
               department_id: Annotated[int | None, Query(gt=0)] = None,
               limit: Annotated[int, Query(ge=1, le=200)] = 50):
        conditions = [User.role == "user", User.active.is_(True)]
        if department_id:
            conditions.append(User.department_id == department_id)
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            conditions.append(or_(User.name.ilike(pattern, escape="\\"), User.identity.ilike(pattern.casefold(), escape="\\")))
        rows = db.execute(select(User.id, User.name, User.identity, Department.name)
                          .outerjoin(Department, Department.id == User.department_id)
                          .where(*conditions).order_by(User.name, User.id).limit(limit))
        return [{"id": i, "name": n, "identity": ident.upper(), "department": d} for i, n, ident, d in rows]

    return router
