"""HTTP API for tracking and processing HR requests.

Employees: list and read their own requests, cancel pending ones.
HR administrators: unified inbox, assignment, decisions, replies, notes,
priorities, deadlines and statistics.

Requests are created by each HR service's own endpoint (salary, holidays,
...), which call ``RequestService.submit``.
"""

import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Annotated, Any, Generic, Literal, TypeVar
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from . import workflow
from .models import HRRequest, RequestEvent
from .service import RequestService, category_label, is_overdue, status_label

try:
    from .. import business_calendar
    from ..database import User
    from ..documents import DocumentView, document_views
    from ..policies import get_policies
except ImportError:  # started from inside backend/ (legacy layout)
    import business_calendar
    from database import User
    from documents import DocumentView, document_views
    from policies import get_policies


def _dt(value: int | None) -> datetime | None:
    return datetime.fromtimestamp(value, tz=timezone.utc) if value is not None else None


# ----------------------------------------------------------------------
# Schemas
# ----------------------------------------------------------------------


class PersonRef(BaseModel):
    id: int
    name: str


class EmployeeRef(PersonRef):
    identity: str


class TimelineEntry(BaseModel):
    id: int
    kind: str
    from_status: str | None
    to_status: str | None
    body: str | None
    internal: bool
    actor_name: str | None
    created_at: datetime


class RequestSummary(BaseModel):
    id: int
    reference: str
    category: str
    category_label: str
    status: str
    status_label: str
    subject: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class EmployeeRequestDetail(RequestSummary):
    message: str
    details: dict[str, Any]
    can_cancel: bool
    can_attach: bool
    documents: list[DocumentView]
    timeline: list[TimelineEntry]


class AdminRequestSummary(RequestSummary):
    employee: EmployeeRef
    priority: str
    assigned_to: PersonRef | None
    due_at: datetime | None
    overdue: bool


class AdminRequestDetail(AdminRequestSummary):
    message: str
    details: dict[str, Any]
    legacy_source: str | None
    allowed_transitions: list[str]
    decided_by: PersonRef | None
    decided_at: datetime | None
    documents: list[DocumentView]
    timeline: list[TimelineEntry]


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class TransitionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to_status: Annotated[str, StringConstraints(max_length=30)]
    message: Annotated[str | None, StringConstraints(max_length=5000)] = None


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    internal: bool = False


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assignee_id: int | None = Field(default=None, gt=0)


class TrackingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    due_at: datetime | None = None
    clear_due: bool = False


class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Annotated[str | None, StringConstraints(max_length=2000)] = None


# ----------------------------------------------------------------------
# Serialization helpers
# ----------------------------------------------------------------------


def _summary_fields(entry: HRRequest) -> dict:
    return dict(
        id=entry.id,
        reference=entry.reference,
        category=entry.category,
        category_label=category_label(entry.category),
        status=entry.status,
        status_label=status_label(entry.status),
        subject=entry.subject,
        created_at=_dt(entry.created_at),
        updated_at=_dt(entry.updated_at),
        completed_at=_dt(entry.completed_at),
    )


def _timeline(db: Session, entry: HRRequest, *, for_employee: bool) -> list[TimelineEntry]:
    query = (
        select(RequestEvent, User.name, User.role)
        .outerjoin(User, User.id == RequestEvent.actor_id)
        .where(RequestEvent.request_id == entry.id)
        .order_by(RequestEvent.id)
    )
    if for_employee:
        query = query.where(RequestEvent.internal.is_(False))
    items = []
    for event, name, role in db.execute(query):
        if for_employee:
            # Employees see "You" or "HR", not individual staff names.
            actor_name = "you" if event.actor_id == entry.employee_id else ("hr" if role else "system")
        else:
            actor_name = name or "system"
        items.append(
            TimelineEntry(
                id=event.id,
                kind=event.kind,
                from_status=event.from_status,
                to_status=event.to_status,
                body=event.body,
                internal=event.internal,
                actor_name=actor_name,
                created_at=_dt(event.created_at),
            )
        )
    return items


def _day_bounds(value: date, tz: ZoneInfo) -> tuple[int, int]:
    start = datetime.combine(value, dtime.min, tzinfo=tz)
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())


def create_requests_router(
    get_db,
    require_user,
    require_admin,
    require_csrf,
    service: RequestService,
    business_timezone: str = "Africa/Cairo",
) -> APIRouter:
    router = APIRouter(tags=["HR requests"])
    tz = ZoneInfo(business_timezone)

    def view_conditions(db: Session, view: str | None) -> list:
        """'active' = open, or closed within the retention window; 'history' = the rest."""
        if view not in ("active", "history"):
            return []
        cutoff = business_calendar.now() - get_policies(db).active_request_days * 86400
        active = or_(HRRequest.status.not_in(workflow.FINAL_STATUSES), HRRequest.updated_at >= cutoff)
        return [active] if view == "active" else [~active]

    def date_conditions(submitted_from: date | None, submitted_to: date | None) -> list:
        conditions = []
        if submitted_from:
            conditions.append(HRRequest.created_at >= _day_bounds(submitted_from, tz)[0])
        if submitted_to:
            conditions.append(HRRequest.created_at < _day_bounds(submitted_to, tz)[1])
        return conditions

    # ==================================================================
    # Employee
    # ==================================================================

    @router.get("/api/v1/requests", response_model=Page[RequestSummary])
    def my_requests(
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
        category: Annotated[str | None, Query(max_length=30)] = None,
        status: Annotated[str | None, Query(max_length=30)] = None,
        submitted_from: date | None = None,
        submitted_to: date | None = None,
        view: Literal["active", "history", "all"] = "all",
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        conditions = [HRRequest.employee_id == employee.id] + view_conditions(db, view)
        if category:
            conditions.append(HRRequest.category == category)
        if status == "open":
            conditions.append(HRRequest.status.not_in(workflow.FINAL_STATUSES))
        elif status:
            conditions.append(HRRequest.status == status)
        conditions += date_conditions(submitted_from, submitted_to)
        total = db.scalar(select(func.count()).select_from(HRRequest).where(*conditions)) or 0
        entries = db.scalars(
            select(HRRequest)
            .where(*conditions)
            .order_by(HRRequest.created_at.desc(), HRRequest.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return Page[RequestSummary](
            items=[RequestSummary(**_summary_fields(e)) for e in entries],
            total=total,
            page=page,
            page_size=page_size,
        )

    @router.get("/api/v1/requests/summary")
    def my_request_summary(employee: User = Depends(require_user), db: Session = Depends(get_db)):
        rows = db.execute(
            select(HRRequest.status, func.count())
            .where(HRRequest.employee_id == employee.id)
            .group_by(HRRequest.status)
        ).all()
        counts = dict(rows)
        total = sum(counts.values())
        completed = sum(counts.get(s, 0) for s in workflow.FINAL_STATUSES)
        return {"total": total, "open": total - completed, "completed": completed, "by_status": counts}

    @router.get("/api/v1/requests/{request_id}", response_model=EmployeeRequestDetail)
    def my_request(
        request_id: int,
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        entry = service.get_for_employee(db, request_id, employee)
        return EmployeeRequestDetail(
            **_summary_fields(entry),
            message=entry.message,
            details=entry.details or {},
            can_cancel=bool(
                workflow.allowed_transitions(entry.category, entry.status, by_employee=True)
            ),
            can_attach=entry.status not in workflow.FINAL_STATUSES,
            documents=document_views(db, request_id=entry.id, include_internal=False),
            timeline=_timeline(db, entry, for_employee=True),
        )

    @router.post(
        "/api/v1/requests/{request_id}/cancel",
        response_model=EmployeeRequestDetail,
        dependencies=[Depends(require_csrf)],
    )
    def cancel_my_request(
        request_id: int,
        http_request: Request,
        payload: CancelIn | None = None,
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        entry = service.get_for_employee(db, request_id, employee)
        service.transition(
            db,
            entry,
            employee,
            workflow.CANCELLED,
            payload.message if payload else None,
            http_request,
        )
        return my_request(request_id, employee, db)

    # ==================================================================
    # HR administrators
    # ==================================================================

    Employee = aliased(User)
    Assignee = aliased(User)

    def admin_summary(entry, employee, assignee, now) -> dict:
        return dict(
            **_summary_fields(entry),
            employee=EmployeeRef(id=employee.id, name=employee.name, identity=employee.identity),
            priority=entry.priority,
            assigned_to=PersonRef(id=assignee.id, name=assignee.name) if assignee else None,
            due_at=_dt(entry.due_at),
            overdue=is_overdue(entry, now),
        )

    @router.get(
        "/api/v1/admin/requests",
        response_model=Page[AdminRequestSummary],
        dependencies=[Depends(require_admin)],
    )
    def admin_requests(
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
        category: Annotated[str | None, Query(max_length=30)] = None,
        status: Annotated[str | None, Query(max_length=30)] = None,
        priority: Annotated[str | None, Query(max_length=10)] = None,
        assigned: Annotated[str | None, Query(pattern=r"^(me|unassigned|\d+)$")] = None,
        overdue: bool = False,
        q: Annotated[str | None, Query(max_length=100)] = None,
        submitted_from: date | None = None,
        submitted_to: date | None = None,
        sort: Literal["newest", "oldest", "due", "updated"] = "newest",
        view: Literal["active", "history", "all"] = "all",
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    ):
        now = business_calendar.now()
        conditions = view_conditions(db, view)
        if category:
            conditions.append(HRRequest.category == category)
        if status == "open":
            conditions.append(HRRequest.status.not_in(workflow.FINAL_STATUSES))
        elif status:
            conditions.append(HRRequest.status == status)
        if priority:
            conditions.append(HRRequest.priority == priority)
        if assigned == "me":
            conditions.append(HRRequest.assigned_to_id == admin.id)
        elif assigned == "unassigned":
            conditions.append(HRRequest.assigned_to_id.is_(None))
        elif assigned:
            conditions.append(HRRequest.assigned_to_id == int(assigned))
        if overdue:
            conditions += [
                HRRequest.due_at.is_not(None),
                HRRequest.due_at < now,
                HRRequest.status.in_(workflow.AWAITING_HR),
            ]
        if q and q.strip():
            # Bound parameter: user text never becomes SQL.
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            conditions.append(
                or_(
                    HRRequest.reference.ilike(pattern, escape="\\"),
                    HRRequest.subject.ilike(pattern, escape="\\"),
                    HRRequest.message.ilike(pattern, escape="\\"),
                    Employee.name.ilike(pattern, escape="\\"),
                    Employee.identity.ilike(pattern, escape="\\"),
                )
            )
        conditions += date_conditions(submitted_from, submitted_to)

        base = (
            select(HRRequest, Employee, Assignee)
            .join(Employee, Employee.id == HRRequest.employee_id)
            .outerjoin(Assignee, Assignee.id == HRRequest.assigned_to_id)
            .where(*conditions)
        )
        order = {
            "newest": (HRRequest.created_at.desc(), HRRequest.id.desc()),
            "oldest": (HRRequest.created_at.asc(), HRRequest.id.asc()),
            # Requests without a deadline go last.
            "due": (HRRequest.due_at.is_(None), HRRequest.due_at.asc(), HRRequest.id.asc()),
            "updated": (HRRequest.updated_at.desc(), HRRequest.id.desc()),
        }[sort]
        total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
        rows = db.execute(base.order_by(*order).offset((page - 1) * page_size).limit(page_size))
        return Page[AdminRequestSummary](
            items=[AdminRequestSummary(**admin_summary(e, emp, asg, now)) for e, emp, asg in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    @router.get(
        "/api/v1/admin/requests/stats",
        dependencies=[Depends(require_admin)],
    )
    def admin_request_stats(db: Session = Depends(get_db), days: Annotated[int, Query(ge=7, le=365)] = 30):
        now = business_calendar.now()
        by_status = dict(db.execute(select(HRRequest.status, func.count()).group_by(HRRequest.status)).all())
        by_category = dict(
            db.execute(select(HRRequest.category, func.count()).group_by(HRRequest.category)).all()
        )
        open_by_category = dict(
            db.execute(
                select(HRRequest.category, func.count())
                .where(HRRequest.status.not_in(workflow.FINAL_STATUSES))
                .group_by(HRRequest.category)
            ).all()
        )
        overdue = db.scalar(
            select(func.count()).select_from(HRRequest).where(
                HRRequest.due_at.is_not(None),
                HRRequest.due_at < now,
                HRRequest.status.in_(workflow.AWAITING_HR),
            )
        ) or 0
        unassigned_open = db.scalar(
            select(func.count()).select_from(HRRequest).where(
                HRRequest.assigned_to_id.is_(None),
                HRRequest.status.not_in(workflow.FINAL_STATUSES),
            )
        ) or 0
        average_seconds = db.scalar(
            select(func.avg(HRRequest.completed_at - HRRequest.created_at)).where(
                HRRequest.completed_at.is_not(None),
                HRRequest.status != workflow.CANCELLED,
                HRRequest.legacy_source.is_(None),
            )
        )
        workload = [
            {"id": uid, "name": name, "open": count}
            for uid, name, count in db.execute(
                select(User.id, User.name, func.count(HRRequest.id))
                .join(HRRequest, HRRequest.assigned_to_id == User.id)
                .where(HRRequest.status.not_in(workflow.FINAL_STATUSES))
                .group_by(User.id, User.name)
                .order_by(func.count(HRRequest.id).desc())
            )
        ]
        # Daily submissions in the business timezone.
        start_day = business_calendar.today() - timedelta(days=days - 1)
        start_ts = _day_bounds(start_day, tz)[0]
        trend = {(start_day + timedelta(days=i)).isoformat(): 0 for i in range(days)}
        for (created_at,) in db.execute(
            select(HRRequest.created_at).where(HRRequest.created_at >= start_ts)
        ):
            key = datetime.fromtimestamp(created_at, tz).date().isoformat()
            if key in trend:
                trend[key] += 1
        total = sum(by_status.values())
        final = sum(by_status.get(s, 0) for s in workflow.FINAL_STATUSES)
        return {
            "total": total,
            "open": total - final,
            "pending": by_status.get(workflow.PENDING, 0),
            "under_review": by_status.get(workflow.UNDER_REVIEW, 0),
            "completed": final,
            "overdue": overdue,
            "unassigned_open": unassigned_open,
            "average_processing_hours": round(average_seconds / 3600, 1) if average_seconds else None,
            "by_status": by_status,
            "by_category": by_category,
            "open_by_category": open_by_category,
            "workload": workload,
            "trend": [{"date": d, "count": c} for d, c in trend.items()],
            "timezone": business_timezone,
        }

    @router.get(
        "/api/v1/admin/staff",
        response_model=list[PersonRef],
        dependencies=[Depends(require_admin)],
    )
    def hr_staff(db: Session = Depends(get_db)):
        return [
            PersonRef(id=u.id, name=u.name)
            for u in db.scalars(
                select(User).where(User.role == "admin", User.active.is_(True)).order_by(User.name)
            )
        ]

    @router.get(
        "/api/v1/admin/requests/meta",
        dependencies=[Depends(require_admin)],
    )
    def request_meta():
        return {
            "categories": [
                {"key": c.key, "label": category_label(c.key), "flow": c.flow} for c in workflow.CATEGORIES.values()
            ],
            "statuses": {s: status_label(s) for s in workflow.STATUS_LABELS},
            "priorities": list(workflow.PRIORITIES),
            "message_required": sorted(workflow.MESSAGE_REQUIRED),
        }

    def admin_detail(db: Session, entry: HRRequest) -> AdminRequestDetail:
        employee = db.get(User, entry.employee_id)
        assignee = db.get(User, entry.assigned_to_id) if entry.assigned_to_id else None
        decider = db.get(User, entry.decided_by_id) if entry.decided_by_id else None
        return AdminRequestDetail(
            **admin_summary(entry, employee, assignee, business_calendar.now()),
            decided_by=PersonRef(id=decider.id, name=decider.name) if decider else None,
            decided_at=_dt(entry.decided_at),
            documents=document_views(db, request_id=entry.id, include_internal=True),
            message=entry.message,
            details=entry.details or {},
            legacy_source=entry.legacy_source,
            allowed_transitions=workflow.allowed_transitions(
                entry.category, entry.status, by_employee=False
            ),
            timeline=_timeline(db, entry, for_employee=False),
        )

    @router.get(
        "/api/v1/admin/requests/{request_id}",
        response_model=AdminRequestDetail,
        dependencies=[Depends(require_admin)],
    )
    def admin_request(request_id: int, db: Session = Depends(get_db)):
        return admin_detail(db, service.get_for_admin(db, request_id))

    @router.post(
        "/api/v1/admin/requests/{request_id}/transition",
        response_model=AdminRequestDetail,
        dependencies=[Depends(require_csrf)],
    )
    def admin_transition(
        request_id: int,
        payload: TransitionIn,
        http_request: Request,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        entry = service.get_for_admin(db, request_id)
        service.transition(db, entry, admin, payload.to_status, payload.message, http_request)
        return admin_detail(db, entry)

    @router.post(
        "/api/v1/admin/requests/{request_id}/messages",
        response_model=AdminRequestDetail,
        status_code=201,
        dependencies=[Depends(require_csrf)],
    )
    def admin_message(
        request_id: int,
        payload: MessageIn,
        http_request: Request,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        entry = service.get_for_admin(db, request_id)
        service.add_message(db, entry, admin, payload.body, internal=payload.internal, http_request=http_request)
        return admin_detail(db, entry)

    @router.post(
        "/api/v1/admin/requests/{request_id}/assign",
        response_model=AdminRequestDetail,
        dependencies=[Depends(require_csrf)],
    )
    def admin_assign(
        request_id: int,
        payload: AssignIn,
        http_request: Request,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        entry = service.get_for_admin(db, request_id)
        service.assign(db, entry, admin, payload.assignee_id, http_request)
        return admin_detail(db, entry)

    @router.patch(
        "/api/v1/admin/requests/{request_id}",
        response_model=AdminRequestDetail,
        dependencies=[Depends(require_csrf)],
    )
    def admin_update_tracking(
        request_id: int,
        payload: TrackingIn,
        http_request: Request,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        entry = service.get_for_admin(db, request_id)
        due_at = None
        if payload.due_at is not None:
            value = payload.due_at
            if value.tzinfo is None:
                value = value.replace(tzinfo=tz)
            due_at = int(value.timestamp())
        service.update_tracking(
            db,
            entry,
            admin,
            priority=payload.priority,
            due_at=due_at,
            clear_due=payload.clear_due,
            http_request=http_request,
        )
        return admin_detail(db, entry)

    return router
