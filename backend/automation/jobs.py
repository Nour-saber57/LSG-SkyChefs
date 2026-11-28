"""Persistent job queue stored in the application database.

* Jobs are rows: nothing is lost on restart.
* ``idempotency_key`` (unique) prevents the same job from being queued twice.
* A job is *claimed* with a conditional UPDATE, so several workers (or a
  worker plus the web process) never run the same job concurrently. A job
  whose worker died is picked up again after ``locked_until``.
* Failures are retried with exponential backoff up to ``max_attempts``;
  every attempt is written to ``automation_runs``.
"""

import logging
import time
import traceback
from collections.abc import Callable
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from .. import business_calendar
    from ..database import Base
except ImportError:  # started from inside backend/ (legacy layout)
    import business_calendar
    from database import Base

log = logging.getLogger("skychef.automation")

LOCK_SECONDS = 300


class AutomationJob(Base):
    __tablename__ = "automation_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(80), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    # queued | running | done | failed
    status: Mapped[str] = mapped_column(String(20), index=True)
    run_at: Mapped[int] = mapped_column(Integer, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    locked_until: Mapped[int | None] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[int] = mapped_column(Integer)
    finished_at: Mapped[int | None] = mapped_column(Integer)


class AutomationRun(Base):
    """Execution log: one row per attempt."""

    __tablename__ = "automation_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("automation_jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20))  # success | error
    message: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[int] = mapped_column(Integer, index=True)
    finished_at: Mapped[int] = mapped_column(Integer)


class NotificationDelivery(Base):
    """An email or SMS copy of an in-app notification."""

    __tablename__ = "notification_deliveries"
    __table_args__ = (UniqueConstraint("notification_id", "channel", name="uq_delivery_channel"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id"), index=True)
    channel: Mapped[str] = mapped_column(String(10))  # email | sms
    destination: Mapped[str] = mapped_column(String(254))
    # pending | sent | simulated (development log, NOT delivered) | failed
    status: Mapped[str] = mapped_column(String(20), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[int] = mapped_column(Integer)
    sent_at: Mapped[int | None] = mapped_column(Integer)


Handler = Callable[[Session, dict], str]
HANDLERS: dict[str, Handler] = {}


def job(kind: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        HANDLERS[kind] = handler
        return handler

    return register


def enqueue(db: Session, kind: str, payload: dict | None = None, *, run_at: int | None = None,
            key: str | None = None, max_attempts: int = 5) -> AutomationJob | None:
    """Queue a job in the current transaction; returns None if the key exists."""
    if key and db.scalar(select(AutomationJob.id).where(AutomationJob.idempotency_key == key)):
        return None
    now = business_calendar.now()
    entry = AutomationJob(kind=kind, payload=payload or {}, idempotency_key=key, status="queued",
                          run_at=run_at or now, attempts=0, max_attempts=max_attempts, created_at=now)
    db.add(entry)
    return entry


def _claim(db: Session, job_id: int, now: int) -> bool:
    result = db.execute(
        update(AutomationJob)
        .where(
            AutomationJob.id == job_id,
            or_(
                AutomationJob.status == "queued",
                (AutomationJob.status == "running") & (AutomationJob.locked_until < now),
            ),
        )
        .values(status="running", locked_until=now + LOCK_SECONDS, attempts=AutomationJob.attempts + 1)
    )
    db.commit()
    return bool(result.rowcount)


def run_due_jobs(session_factory, limit: int = 50) -> dict:
    now = business_calendar.now()
    with session_factory() as db:
        candidates = db.scalars(
            select(AutomationJob.id)
            .where(AutomationJob.run_at <= now, or_(
                AutomationJob.status == "queued",
                (AutomationJob.status == "running") & (AutomationJob.locked_until < now),
            ))
            .order_by(AutomationJob.run_at, AutomationJob.id).limit(limit)
        ).all()
    summary = {"succeeded": 0, "failed": 0, "retrying": 0}
    for job_id in candidates:
        with session_factory() as db:
            if not _claim(db, job_id, now):
                continue  # another worker took it
        outcome = _execute(session_factory, job_id)
        summary[outcome] += 1
    return summary


def _execute(session_factory, job_id: int) -> str:
    started = business_calendar.now()
    with session_factory() as db:
        entry = db.get(AutomationJob, job_id)
        handler = HANDLERS.get(entry.kind)
        try:
            if handler is None:
                raise LookupError(f"No handler registered for job kind {entry.kind!r}")
            message = handler(db, entry.payload or {}) or ""
            finished = business_calendar.now()
            entry.status, entry.finished_at, entry.locked_until, entry.last_error = "done", finished, None, None
            db.add(AutomationRun(job_id=entry.id, kind=entry.kind, status="success", message=message[:2000],
                                 started_at=started, finished_at=finished))
            db.commit()
            return "succeeded"
        except Exception as error:  # noqa: BLE001 - every failure is recorded and retried
            db.rollback()
            log.exception("Automation job %s (%s) failed", job_id, entry.kind if entry else "?")
            failure = f"{type(error).__name__}: {error}"
    with session_factory() as db:
        entry = db.get(AutomationJob, job_id)
        finished = business_calendar.now()
        if entry.attempts >= entry.max_attempts:
            entry.status, entry.finished_at = "failed", finished
            outcome = "failed"
        else:
            entry.status = "queued"
            entry.run_at = finished + 60 * 2 ** (entry.attempts - 1)  # 1, 2, 4, 8 minutes
            outcome = "retrying"
        entry.locked_until, entry.last_error = None, failure[:2000]
        db.add(AutomationRun(job_id=entry.id, kind=entry.kind, status="error",
                             message=(failure + "\n" + traceback.format_exc(limit=3))[:2000],
                             started_at=started, finished_at=finished))
        db.commit()
    return outcome
