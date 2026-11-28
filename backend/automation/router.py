"""HR view of the automation system (Workflow Automation page)."""

from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import delivery, scans
from .jobs import AutomationJob, AutomationRun, NotificationDelivery
from .worker import tick

try:
    from .. import audit, business_calendar
    from ..database import User
    from ..i18n import t
    from ..notifications import Notification
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    import business_calendar
    from database import User
    from i18n import t
    from notifications import Notification


def _dt(value):
    return datetime.fromtimestamp(value, tz=timezone.utc) if value else None


def create_automation_router(get_db, require_admin, require_csrf, session_factory) -> APIRouter:
    router = APIRouter(tags=["Automation"])

    @router.get("/api/v1/admin/automation/overview", dependencies=[Depends(require_admin)])
    def overview(db: Session = Depends(get_db)):
        jobs = dict(db.execute(select(AutomationJob.status, func.count()).group_by(AutomationJob.status)).all())
        deliveries = [
            {"channel": c, "status": s, "count": n}
            for c, s, n in db.execute(select(NotificationDelivery.channel, NotificationDelivery.status, func.count())
                                      .group_by(NotificationDelivery.channel, NotificationDelivery.status))
        ]
        last_run = db.scalar(select(func.max(AutomationRun.finished_at)))
        runs = db.scalars(select(AutomationRun).order_by(AutomationRun.id.desc()).limit(25)).all()
        return {
            "jobs": jobs,
            "last_run_at": _dt(last_run),
            "channels": delivery.channel_modes(),
            "periodic": [{"kind": k, "interval_seconds": v} for k, v in scans.PERIODIC.items()],
            "deliveries": deliveries,
            "recent_runs": [
                {"id": r.id, "job_id": r.job_id, "kind": r.kind, "status": r.status,
                 "message": r.message.splitlines()[0] if r.message else "", "finished_at": _dt(r.finished_at)}
                for r in runs
            ],
        }

    @router.get("/api/v1/admin/automation/jobs", dependencies=[Depends(require_admin)])
    def list_jobs(
        db: Session = Depends(get_db),
        status: Literal["queued", "running", "done", "failed"] | None = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    ):
        conditions = [AutomationJob.status == status] if status else []
        total = db.scalar(select(func.count()).select_from(AutomationJob).where(*conditions)) or 0
        items = db.scalars(select(AutomationJob).where(*conditions).order_by(AutomationJob.id.desc())
                           .offset((page - 1) * page_size).limit(page_size)).all()
        return {
            "items": [
                {"id": j.id, "kind": j.kind, "status": j.status, "attempts": j.attempts, "max_attempts": j.max_attempts,
                 "run_at": _dt(j.run_at), "finished_at": _dt(j.finished_at), "last_error": j.last_error}
                for j in items
            ],
            "total": total, "page": page, "page_size": page_size,
        }

    @router.post("/api/v1/admin/automation/jobs/{job_id}/retry", dependencies=[Depends(require_csrf)])
    def retry(job_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        entry = db.get(AutomationJob, job_id)
        if entry is None:
            raise HTTPException(status_code=404, detail=t("job_not_found"))
        if entry.status != "failed":
            raise HTTPException(status_code=409, detail=t("job_not_failed"))
        entry.status, entry.attempts, entry.run_at = "queued", 0, business_calendar.now()
        audit.record(db, "automation.job_retried", actor=admin, entity_type="automation_job", entity_id=job_id, request=request)
        db.commit()
        return {"id": entry.id, "status": entry.status}

    @router.post("/api/v1/admin/automation/run", dependencies=[Depends(require_csrf)])
    def run_now(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        audit.record(db, "automation.run_now", actor=admin, request=request)
        db.commit()
        return tick(session_factory)

    @router.get("/api/v1/admin/automation/deliveries", dependencies=[Depends(require_admin)])
    def deliveries(
        db: Session = Depends(get_db),
        channel: Literal["email", "sms"] | None = None,
        status: Literal["pending", "sent", "simulated", "failed"] | None = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    ):
        conditions = []
        if channel:
            conditions.append(NotificationDelivery.channel == channel)
        if status:
            conditions.append(NotificationDelivery.status == status)
        total = db.scalar(select(func.count()).select_from(NotificationDelivery).where(*conditions)) or 0
        rows = db.execute(select(NotificationDelivery, Notification.title)
                          .join(Notification, Notification.id == NotificationDelivery.notification_id)
                          .where(*conditions).order_by(NotificationDelivery.id.desc())
                          .offset((page - 1) * page_size).limit(page_size))
        return {
            "items": [
                {"id": d.id, "channel": d.channel, "destination": delivery.mask(d.destination), "status": d.status,
                 "attempts": d.attempts, "title": title, "created_at": _dt(d.created_at), "sent_at": _dt(d.sent_at),
                 "last_error": d.last_error}
                for d, title in rows
            ],
            "total": total, "page": page, "page_size": page_size,
        }

    return router
