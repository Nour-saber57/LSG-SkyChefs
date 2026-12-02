"""Request statistics shared by the HR dashboard, the stats endpoint and
reports. Always limited to the request categories the viewer may see."""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import workflow
from .models import HRRequest

try:
    from .. import business_calendar
    from ..database import User
except ImportError:  # started from inside backend/ (legacy layout)
    import business_calendar
    from database import User


def request_stats(db: Session, categories: list[str], days: int = 30) -> dict:
    now = business_calendar.now()
    today = business_calendar.today()
    scope = HRRequest.category.in_(categories)
    open_ = HRRequest.status.not_in(workflow.FINAL_STATUSES)

    def count(*conditions) -> int:
        return db.scalar(select(func.count()).select_from(HRRequest).where(scope, *conditions)) or 0

    by_status = dict(db.execute(select(HRRequest.status, func.count()).where(scope).group_by(HRRequest.status)).all())
    by_category = dict(db.execute(select(HRRequest.category, func.count()).where(scope)
                                  .group_by(HRRequest.category)).all())
    open_by_category = dict(db.execute(select(HRRequest.category, func.count()).where(scope, open_)
                                       .group_by(HRRequest.category)).all())
    overdue = count(HRRequest.due_at.is_not(None), HRRequest.due_at < now, HRRequest.status.in_(workflow.AWAITING_HR))
    finished = (HRRequest.completed_at.is_not(None), HRRequest.status != workflow.CANCELLED,
                HRRequest.legacy_source.is_(None))
    average = db.scalar(select(func.avg(HRRequest.completed_at - HRRequest.created_at)).where(scope, *finished))
    # Within target: closed requests that had a deadline and where HR finished
    # its part by it. HR's part ends at its decision (for documents: "ready for
    # collection"), so the time an employee takes to collect is not counted.
    hr_finished = func.coalesce(HRRequest.decided_at, HRRequest.completed_at)
    with_target = count(*finished, HRRequest.due_at.is_not(None))
    on_time = count(*finished, HRRequest.due_at.is_not(None), hr_finished <= HRRequest.due_at)
    workload = [{"id": i, "name": n, "open": c} for i, n, c in db.execute(
        select(User.id, User.name, func.count(HRRequest.id)).join(HRRequest, HRRequest.assigned_to_id == User.id)
        .where(scope, open_).group_by(User.id, User.name).order_by(func.count(HRRequest.id).desc()))]
    start_day = today - timedelta(days=days - 1)
    trend = {(start_day + timedelta(days=i)).isoformat(): 0 for i in range(days)}
    for (created_at,) in db.execute(select(HRRequest.created_at).where(
            scope, HRRequest.created_at >= business_calendar.day_start(start_day))):
        key = datetime.fromtimestamp(created_at, business_calendar.tz()).date().isoformat()
        if key in trend:
            trend[key] += 1
    total = sum(by_status.values())
    final = sum(by_status.get(s, 0) for s in workflow.FINAL_STATUSES)
    return {
        "total": total,
        "open": total - final,
        "new_today": count(HRRequest.created_at >= business_calendar.day_start(today)),
        "pending": by_status.get(workflow.PENDING, 0),
        "under_review": by_status.get(workflow.UNDER_REVIEW, 0),
        "awaiting_clarification": by_status.get(workflow.AWAITING_CLARIFICATION, 0),
        "ready_for_collection": by_status.get(workflow.READY_FOR_COLLECTION, 0),
        "completed": final,
        "overdue": overdue,
        "unassigned_open": count(HRRequest.assigned_to_id.is_(None), open_),
        "average_processing_hours": round(average / 3600, 1) if average else None,
        "closed_with_target": with_target,
        "closed_within_target": on_time,
        "within_target_percent": round(on_time * 100 / with_target) if with_target else None,
        "by_status": by_status,
        "by_category": by_category,
        "open_by_category": open_by_category,
        "workload": workload,
        "trend": [{"date": d, "count": c} for d, c in trend.items()],
        "categories": categories,
    }
