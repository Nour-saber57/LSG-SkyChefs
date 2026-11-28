"""In-app notifications.

The first delivery channel of the automation system. Other channels
(email, Microsoft Teams, ...) can be added later as additional senders
without changing the code that raises notifications.
"""

import time
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import ForeignKey, Integer, String, Text, func, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from .database import Base, User
except ImportError:  # started from inside backend/ (legacy layout)
    from database import Base, User


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str | None] = mapped_column(String(300))
    # Prevents the same notification from being delivered twice, e.g. when a
    # scheduled reminder job is retried.
    dedupe_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    created_at: Mapped[int] = mapped_column(Integer, index=True)
    read_at: Mapped[int | None] = mapped_column(Integer, index=True)


def notify(
    db: Session,
    user_id: int,
    kind: str,
    title: str,
    body: str = "",
    link: str | None = None,
    dedupe_key: str | None = None,
) -> Notification | None:
    """Queue a notification in the current transaction.

    Returns ``None`` when a notification with the same ``dedupe_key`` exists.
    """
    if dedupe_key and db.scalar(
        select(Notification.id).where(Notification.dedupe_key == dedupe_key)
    ):
        return None
    entry = Notification(
        user_id=user_id,
        kind=kind,
        title=title[:200],
        body=body,
        link=link,
        dedupe_key=dedupe_key,
        created_at=int(time.time()),
    )
    # The unique constraint on dedupe_key is the final guard against a
    # concurrent duplicate; in that rare case the surrounding transaction
    # fails and the job that raised it is retried.
    db.add(entry)
    return entry


def notify_many(
    db: Session,
    user_ids: list[int],
    kind: str,
    title: str,
    body: str = "",
    link: str | None = None,
    dedupe_prefix: str | None = None,
) -> int:
    """Notify many users with a few queries (e.g. publishing to all employees).

    With ``dedupe_prefix`` each user's key is ``<prefix>:<user_id>``; users
    who already received it are skipped. Returns the number created.
    """
    if not user_ids:
        return 0
    existing: set[str] = set()
    if dedupe_prefix:
        keys = [f"{dedupe_prefix}:{uid}" for uid in user_ids]
        for start in range(0, len(keys), 500):
            existing.update(db.scalars(select(Notification.dedupe_key).where(Notification.dedupe_key.in_(keys[start:start + 500]))))
    now = int(time.time())
    created = 0
    for uid in user_ids:
        key = f"{dedupe_prefix}:{uid}" if dedupe_prefix else None
        if key and key in existing:
            continue
        db.add(Notification(user_id=uid, kind=kind, title=title[:200], body=body, link=link,
                            dedupe_key=key, created_at=now))
        created += 1
    return created


class NotificationView(BaseModel):
    id: int
    kind: str
    title: str
    body: str
    link: str | None
    created_at: datetime
    read: bool


class NotificationPage(BaseModel):
    items: list[NotificationView]
    total: int
    unread: int
    page: int
    page_size: int


def _view(entry: Notification) -> NotificationView:
    return NotificationView(
        id=entry.id,
        kind=entry.kind,
        title=entry.title,
        body=entry.body,
        link=entry.link,
        created_at=datetime.fromtimestamp(entry.created_at, tz=timezone.utc),
        read=entry.read_at is not None,
    )


def create_notifications_router(get_db, get_current_user, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Notifications"])

    def unread_count(db: Session, user: User) -> int:
        return db.scalar(
            select(func.count()).select_from(Notification).where(
                Notification.user_id == user.id, Notification.read_at.is_(None)
            )
        ) or 0

    @router.get("/api/v1/notifications", response_model=NotificationPage)
    def list_notifications(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
        unread_only: bool = False,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        conditions = [Notification.user_id == user.id]
        if unread_only:
            conditions.append(Notification.read_at.is_(None))
        total = db.scalar(select(func.count()).select_from(Notification).where(*conditions))
        items = db.scalars(
            select(Notification)
            .where(*conditions)
            .order_by(Notification.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return NotificationPage(
            items=[_view(item) for item in items],
            total=total or 0,
            unread=unread_count(db, user),
            page=page,
            page_size=page_size,
        )

    @router.get("/api/v1/notifications/unread-count")
    def get_unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
        return {"unread": unread_count(db, user)}

    @router.post(
        "/api/v1/notifications/{notification_id}/read",
        status_code=204,
        dependencies=[Depends(require_csrf)],
    )
    def mark_read(
        notification_id: int,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ):
        entry = db.get(Notification, notification_id)
        # Same response for "missing" and "someone else's" to avoid leaking ids.
        if entry is None or entry.user_id != user.id:
            raise HTTPException(status_code=404, detail="Notification not found.")
        if entry.read_at is None:
            entry.read_at = int(time.time())
            db.commit()

    @router.post(
        "/api/v1/notifications/read-all",
        status_code=204,
        dependencies=[Depends(require_csrf)],
    )
    def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
        db.execute(
            update(Notification)
            .where(Notification.user_id == user.id, Notification.read_at.is_(None))
            .values(read_at=int(time.time()))
        )
        db.commit()

    return router
