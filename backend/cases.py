"""Shared timeline for HR cases that are not employee requests:
contract renewals, disciplinary notices and complaints.

``internal`` entries (private HR notes, assignments) are never shown to the
employee. Bodies of confidential cases are never copied into notifications
or the audit log.
"""

import time

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from .database import Base, User
except ImportError:  # started from inside backend/ (legacy layout)
    from database import Base, User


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
