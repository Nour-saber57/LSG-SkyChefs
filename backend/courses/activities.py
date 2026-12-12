"""Activities and programs: published by HR, read-only for employees.

Audience: all employees, or selected employees and/or departments. Employees
only see what is addressed to them. Archiving hides an item from employees.
"""

import time
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, Text, delete, func, or_, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .audience import audience_summary, eligible_employee_ids, validate_audience, visible_condition

try:
    from .. import audit, business_calendar
    from ..database import Base, Department, User
    from ..i18n import t
    from ..notifications import notify_many
    from ..policies import get_policies
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    import business_calendar
    from database import Base, Department, User
    from i18n import t
    from notifications import notify_many
    from policies import get_policies


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (
        CheckConstraint("kind IN ('activity', 'program')", name="ck_activity_kind"),
        CheckConstraint("end_date >= start_date", name="ck_activity_dates"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    location: Mapped[str] = mapped_column(String(150))
    audience: Mapped[str] = mapped_column(String(10), default="all")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[int | None] = mapped_column(Integer)
    archived_at: Mapped[int | None] = mapped_column(Integer, index=True)


class ActivityRecipient(Base):
    __tablename__ = "activity_recipients"
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)


class ActivityDepartment(Base):
    __tablename__ = "activity_departments"
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), primary_key=True)


# Changes employees are told about.
MATERIAL_FIELDS = ("title", "start_date", "end_date", "location")

Text150 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


class ActivityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Text150
    kind: Literal["activity", "program"]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    start_date: date
    end_date: date
    location: Text150
    # When omitted: "selected" if employees/departments are given, else "all"
    # (the behaviour of the original API).
    audience: Literal["all", "selected"] | None = None
    employee_ids: list[int] | None = Field(default=None, max_length=5000)
    department_ids: list[int] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def check(self):
        if self.end_date < self.start_date:
            raise ValueError(t("course_dates"))
        if self.audience is None:
            self.audience = "selected" if (self.employee_ids or self.department_ids) else "all"
        return self


class ActivityView(BaseModel):
    id: int
    title: str
    kind: str
    description: str
    start_date: date
    end_date: date
    location: str


class AdminActivityView(ActivityView):
    audience: str
    targets: dict
    recipient_count: int
    created_at: int
    updated_at: int | None
    archived_at: int | None
    # Kept for compatibility with the original API.
    employee_ids: list[int]
    all_employees: bool


def _view(activity: Activity) -> dict:
    return dict(id=activity.id, title=activity.title, kind=activity.kind, description=activity.description,
                start_date=activity.start_date, end_date=activity.end_date, location=activity.location)


def activity_targets(db: Session, activity_id: int) -> tuple[list[int], list[int]]:
    employees = list(db.scalars(select(ActivityRecipient.employee_id).where(ActivityRecipient.activity_id == activity_id)))
    departments = list(db.scalars(select(ActivityDepartment.department_id).where(ActivityDepartment.activity_id == activity_id)))
    return employees, departments


def activity_eligible_ids(db: Session, activity: Activity) -> list[int]:
    employees, departments = activity_targets(db, activity.id)
    return eligible_employee_ids(db, activity.audience, employees, departments)


def _admin_view(db: Session, activity: Activity) -> AdminActivityView:
    employees, departments = activity_targets(db, activity.id)
    return AdminActivityView(
        **_view(activity), audience=activity.audience, targets=audience_summary(db, employees, departments),
        recipient_count=len(eligible_employee_ids(db, activity.audience, employees, departments)),
        created_at=activity.created_at, updated_at=activity.updated_at, archived_at=activity.archived_at,
        employee_ids=employees, all_employees=activity.audience == "all",
    )


def _when_condition(when: str):
    today = business_calendar.today()
    if when == "upcoming":
        return [Activity.end_date >= today]
    if when == "past":
        return [Activity.end_date < today]
    return []


def create_activities_router(get_db, require_user, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Activities"])

    def get_activity(db: Session, activity_id: int) -> Activity:
        activity = db.get(Activity, activity_id)
        if activity is None:
            raise HTTPException(status_code=404, detail=t("activity_not_found"))
        return activity

    def set_targets(db: Session, activity: Activity, payload: ActivityIn):
        employees, departments = validate_audience(db, payload.audience, payload.employee_ids or [], payload.department_ids)
        activity.audience = payload.audience
        db.execute(delete(ActivityRecipient).where(ActivityRecipient.activity_id == activity.id))
        db.execute(delete(ActivityDepartment).where(ActivityDepartment.activity_id == activity.id))
        db.add_all([ActivityRecipient(activity_id=activity.id, employee_id=e) for e in employees])
        db.add_all([ActivityDepartment(activity_id=activity.id, department_id=d) for d in departments])

    def announce(db: Session, activity: Activity) -> int:
        if not get_policies(db).notify_on_publish:
            return 0
        return notify_many(
            db, activity_eligible_ids(db, activity), "activity.published",
            t("n.activity_published.title", title=activity.title),
            t("n.activity_published.body", start=activity.start_date.isoformat(), location=activity.location),
            f"/activities?id={activity.id}", dedupe_prefix=f"activity:{activity.id}:published",
        )

    @router.post("/api/v1/admin/activities", status_code=201, response_model=AdminActivityView,
                 dependencies=[Depends(require_csrf)])
    def create_activity(payload: ActivityIn, request: Request, admin: User = Depends(require_admin),
                        db: Session = Depends(get_db)):
        validate_audience(db, payload.audience, payload.employee_ids or [], payload.department_ids)
        now = int(time.time())
        activity = Activity(**payload.model_dump(exclude={"audience", "employee_ids", "department_ids"}),
                            audience=payload.audience, created_by=admin.id, created_at=now, updated_at=now)
        db.add(activity)
        db.flush()
        set_targets(db, activity, payload)
        db.flush()
        notified = announce(db, activity)
        audit.record(db, "activity.created", actor=admin, entity_type="activity", entity_id=activity.id,
                     request=request, details={"title": activity.title, "notified": notified})
        db.commit()
        return _admin_view(db, activity)

    @router.put("/api/v1/admin/activities/{activity_id}", response_model=AdminActivityView,
                dependencies=[Depends(require_csrf)])
    def update_activity(activity_id: int, payload: ActivityIn, request: Request,
                        admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        activity = get_activity(db, activity_id)
        before = {f: getattr(activity, f) for f in MATERIAL_FIELDS}
        already_told = set(activity_eligible_ids(db, activity))
        for field in ("title", "kind", "description", "start_date", "end_date", "location"):
            setattr(activity, field, getattr(payload, field))
        set_targets(db, activity, payload)
        activity.updated_at = int(time.time())
        db.flush()
        notified = announce(db, activity)  # only newly added recipients
        changed = [f for f in MATERIAL_FIELDS if before[f] != getattr(activity, f)]
        if changed and activity.archived_at is None and activity.end_date >= business_calendar.today():
            # People already invited learn about a new date, place or title.
            still = [uid for uid in activity_eligible_ids(db, activity) if uid in already_told]
            notified += notify_many(
                db, still, "activity.updated", t("n.activity_updated.title", title=activity.title),
                t("n.activity_published.body", start=activity.start_date.isoformat(), location=activity.location),
                f"/activities?id={activity.id}", dedupe_prefix=f"activity:{activity.id}:updated:{activity.updated_at}")
        audit.record(db, "activity.updated", actor=admin, entity_type="activity", entity_id=activity.id,
                     request=request, details={"title": activity.title, "notified": notified, "changed": changed})
        db.commit()
        return _admin_view(db, activity)

    @router.get("/api/v1/admin/activities/recipients", dependencies=[Depends(require_admin)])
    def activity_recipients(db: Session = Depends(get_db)):
        rows = db.execute(
            select(User.id, User.name, User.identity, User.department_id, Department.name)
            .outerjoin(Department, Department.id == User.department_id)
            .where(User.role == "user", User.active.is_(True)).order_by(User.name, User.id)
        )
        return [{"id": i, "name": n, "identity": ident, "department_id": d, "department": dn}
                for i, n, ident, d, dn in rows]

    @router.get("/api/v1/admin/activities", dependencies=[Depends(require_admin)])
    def admin_activities(
        db: Session = Depends(get_db),
        archived: bool = False,
        when: Literal["upcoming", "past", "all"] = "all",
        q: Annotated[str | None, Query(max_length=100)] = None,
        kind: Literal["activity", "program"] | None = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        conditions = [Activity.archived_at.is_not(None) if archived else Activity.archived_at.is_(None)]
        conditions += _when_condition(when)
        if kind:
            conditions.append(Activity.kind == kind)
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            conditions.append(or_(Activity.title.ilike(pattern, escape="\\"), Activity.location.ilike(pattern, escape="\\")))
        total = db.scalar(select(func.count()).select_from(Activity).where(*conditions)) or 0
        order = Activity.start_date.asc() if when == "upcoming" else Activity.start_date.desc()
        items = db.scalars(select(Activity).where(*conditions).order_by(order, Activity.id.desc())
                           .offset((page - 1) * page_size).limit(page_size)).all()
        return {"items": [_admin_view(db, a) for a in items], "total": total, "page": page, "page_size": page_size}

    @router.get("/api/v1/activities")
    def employee_activities(
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
        when: Literal["upcoming", "past", "all"] = "upcoming",
        q: Annotated[str | None, Query(max_length=100)] = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        conditions = [
            Activity.archived_at.is_(None),
            visible_condition(Activity.id, Activity.audience, ActivityRecipient.__table__,
                              ActivityDepartment.__table__, "activity_id", employee),
        ] + _when_condition(when)
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            conditions.append(or_(Activity.title.ilike(pattern, escape="\\"), Activity.description.ilike(pattern, escape="\\")))
        total = db.scalar(select(func.count()).select_from(Activity).where(*conditions)) or 0
        order = Activity.start_date.asc() if when == "upcoming" else Activity.start_date.desc()
        items = db.scalars(select(Activity).where(*conditions).order_by(order, Activity.id)
                           .offset((page - 1) * page_size).limit(page_size)).all()
        return {"items": [ActivityView(**_view(a)) for a in items], "total": total, "page": page, "page_size": page_size}

    @router.delete("/api/v1/admin/activities/{activity_id}", status_code=204, dependencies=[Depends(require_csrf)])
    def archive_activity(activity_id: int, request: Request, admin: User = Depends(require_admin),
                         db: Session = Depends(get_db)):
        activity = get_activity(db, activity_id)
        if activity.archived_at is not None:
            raise HTTPException(status_code=404, detail=t("activity_not_found"))
        activity.archived_at = int(time.time())
        notified = 0
        if activity.end_date >= business_calendar.today():
            # Withdrawn before it ended: tell the invited employees it is cancelled.
            notified = notify_many(
                db, activity_eligible_ids(db, activity), "activity.cancelled",
                t("n.activity_cancelled.title", title=activity.title),
                t("n.activity_cancelled.body", start=activity.start_date.isoformat()), "/activities",
                dedupe_prefix=f"activity:{activity.id}:cancelled:{activity.archived_at}")
        audit.record(db, "activity.archived", actor=admin, entity_type="activity", entity_id=activity.id, request=request,
                     details={"notified": notified})
        db.commit()

    @router.post("/api/v1/admin/activities/{activity_id}/restore", response_model=AdminActivityView,
                 dependencies=[Depends(require_csrf)])
    def restore_activity(activity_id: int, request: Request, admin: User = Depends(require_admin),
                         db: Session = Depends(get_db)):
        activity = get_activity(db, activity_id)
        activity.archived_at = None
        audit.record(db, "activity.restored", actor=admin, entity_type="activity", entity_id=activity.id, request=request)
        db.commit()
        return _admin_view(db, activity)

    return router
