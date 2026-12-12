"""Dashboards and reports. Every figure is computed from the database."""

import csv
import io
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

try:
    from . import business_calendar, complaints, contracts, disciplinary
    from .audit import AuditLog
    from .courses.activities import Activity, ActivityDepartment, ActivityRecipient
    from .courses.audience import visible_condition
    from .courses.dashboard import Course, CourseDepartment, CourseRecipient, course_closed, course_stats
    from .database import Department, User
    from .exports import csv_safe
    from .hr_requests import workflow
    from .hr_requests.models import HRRequest, RequestEvent
    from .hr_requests.service import visible_categories
    from .hr_requests.stats import request_stats
    from .i18n import t
    from .notifications import Notification
    from .permissions import audit_visibility, effective_permissions
except ImportError:  # started from inside backend/ (legacy layout)
    import business_calendar
    import complaints
    import contracts
    import disciplinary
    from audit import AuditLog
    from courses.activities import Activity, ActivityDepartment, ActivityRecipient
    from courses.audience import visible_condition
    from courses.dashboard import Course, CourseDepartment, CourseRecipient, course_closed, course_stats
    from database import Department, User
    from exports import csv_safe
    from hr_requests import workflow
    from hr_requests.models import HRRequest, RequestEvent
    from hr_requests.service import visible_categories
    from hr_requests.stats import request_stats
    from i18n import t
    from notifications import Notification
    from permissions import audit_visibility, effective_permissions


def _dt(value):
    return datetime.fromtimestamp(value, tz=timezone.utc) if value else None


def _range(start: date | None, end: date | None) -> list:
    conditions = []
    if start:
        conditions.append(HRRequest.created_at >= business_calendar.day_start(start))
    if end:
        conditions.append(HRRequest.created_at < business_calendar.day_start(end + timedelta(days=1)))
    return conditions


def _csv_safe(value) -> str:
    # Prevent spreadsheet formula injection (shared with every export).
    return csv_safe(value)


def create_reports_router(get_db, require_user, require_admin) -> APIRouter:
    router = APIRouter(tags=["Dashboards"])

    # ------------------------------------------------------------------
    # HR dashboard
    # ------------------------------------------------------------------

    @router.get("/api/v1/admin/dashboard")
    def admin_dashboard(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        today = business_calendar.today()
        granted = effective_permissions(admin)
        employees = dict(db.execute(select(User.active, func.count()).where(User.role == "user").group_by(User.active)).all())
        requests = request_stats(db, visible_categories(admin))

        # Courses that have not ended yet (training permission only).
        courses = [] if "training" not in granted else db.scalars(select(Course).where(
            Course.archived_at.is_(None), Course.deleted_at.is_(None),
            func.coalesce(Course.end_date, Course.start_date) >= today.isoformat()).order_by(Course.start_date)).all()
        course_rows, totals = [], {"assigned": 0, "accepted": 0, "declined": 0, "no_response": 0}
        for course in courses:
            stats = course_stats(db, course)
            for key in totals:
                totals[key] += stats[key]
            course_rows.append({"id": course.id, "title": course.title, "start_date": course.start_date,
                                "responses_closed": course_closed(course, today), **stats})

        recent = db.execute(select(AuditLog, User.name).outerjoin(User, User.id == AuditLog.actor_id)
                            .where(~AuditLog.action.like("auth.%"), ~AuditLog.action.like("document.downloaded"),
                                   audit_visibility(admin))
                            .order_by(AuditLog.id.desc()).limit(10)).all()
        return {
            "employees": {"total": sum(employees.values()), "active": employees.get(True, 0),
                          "inactive": employees.get(False, 0)},
            "requests": requests,
            "permissions": sorted(granted),
            # Employee-affairs work, only for the areas this account holds.
            "cases": {
                **({"complaints": complaints.open_counts(db, admin)} if "complaints" in granted else {}),
                **({"disciplinary": disciplinary.open_counts(db)} if "disciplinary" in granted else {}),
                **({"contracts": contracts.open_counts(db)} if "contracts" in granted else {}),
            },
            "courses": {"upcoming": len(courses), **totals, "items": course_rows[:8]},
            "recent_actions": [
                {"action": a.action, "actor_name": name, "reference": (a.details or {}).get("reference"),
                 "created_at": _dt(a.created_at)} for a, name in recent
            ],
        }

    # ------------------------------------------------------------------
    # Employee dashboard
    # ------------------------------------------------------------------

    @router.get("/api/v1/dashboard")
    def employee_dashboard(employee: User = Depends(require_user), db: Session = Depends(get_db)):
        today = business_calendar.today()
        counts = dict(db.execute(select(HRRequest.status, func.count()).where(HRRequest.employee_id == employee.id)
                                 .group_by(HRRequest.status)).all())
        completed = sum(counts.get(s, 0) for s in workflow.FINAL_STATUSES)
        responder = aliased(User)
        responses = db.execute(
            select(RequestEvent, HRRequest.reference, HRRequest.id)
            .join(HRRequest, HRRequest.id == RequestEvent.request_id)
            .join(responder, responder.id == RequestEvent.actor_id)
            .where(HRRequest.employee_id == employee.id, RequestEvent.internal.is_(False),
                   responder.role == "admin", RequestEvent.kind.in_(("reply", "status_changed", "document_added")))
            .order_by(RequestEvent.id.desc()).limit(5)
        ).all()
        courses = db.scalars(select(Course).where(
            Course.archived_at.is_(None), Course.deleted_at.is_(None), Course.start_date >= today.isoformat(),
            visible_condition(Course.id, Course.audience, CourseRecipient.__table__, CourseDepartment.__table__, "course_id", employee),
        ).order_by(Course.start_date).limit(3)).all()
        activities = db.scalars(select(Activity).where(
            Activity.archived_at.is_(None), Activity.end_date >= today,
            visible_condition(Activity.id, Activity.audience, ActivityRecipient.__table__, ActivityDepartment.__table__, "activity_id", employee),
        ).order_by(Activity.start_date).limit(3)).all()
        unread = db.scalar(select(func.count()).select_from(Notification).where(
            Notification.user_id == employee.id, Notification.read_at.is_(None))) or 0
        department = db.get(Department, employee.department_id) if employee.department_id else None
        return {
            "name": employee.name,
            "department": department.name if department else None,
            "requests": {"total": sum(counts.values()), "open": sum(counts.values()) - completed, "completed": completed},
            "recent_responses": [
                {"request_id": rid, "reference": ref, "kind": e.kind, "to_status": e.to_status,
                 "status_label": t(f"status.{e.to_status}") if e.to_status else None,
                 "body": e.body if e.kind != "document_added" else e.body, "created_at": _dt(e.created_at)}
                for e, ref, rid in responses
            ],
            "upcoming_courses": [{"id": c.id, "title": c.title, "start_date": c.start_date, "location": c.location} for c in courses],
            "upcoming_activities": [{"id": a.id, "title": a.title, "kind": a.kind, "start_date": a.start_date,
                                     "location": a.location} for a in activities],
            "unread_notifications": unread,
        }

    # ------------------------------------------------------------------
    # Reports
    # ------------------------------------------------------------------

    @router.get("/api/v1/admin/reports/requests")
    def request_report(admin: User = Depends(require_admin), db: Session = Depends(get_db),
                       date_from: date | None = None, date_to: date | None = None):
        now = business_calendar.now()
        visible = visible_categories(admin)
        conditions = _range(date_from, date_to) + [HRRequest.category.in_(visible)]
        rows = {}
        for category, status, count in db.execute(select(HRRequest.category, HRRequest.status, func.count())
                                                  .where(*conditions).group_by(HRRequest.category, HRRequest.status)):
            rows.setdefault(category, {})[status] = count
        averages = dict(db.execute(select(HRRequest.category, func.avg(HRRequest.completed_at - HRRequest.created_at))
                                   .where(*conditions, HRRequest.completed_at.is_not(None),
                                          HRRequest.status != workflow.CANCELLED, HRRequest.legacy_source.is_(None))
                                   .group_by(HRRequest.category)).all())
        # HR's part ends at its decision (for documents: "ready for collection"),
        # so time spent waiting for the employee to collect is not "late".
        hr_finished = func.coalesce(HRRequest.decided_at, HRRequest.completed_at)
        late = dict(db.execute(select(HRRequest.category, func.count()).where(*conditions, HRRequest.due_at.is_not(None), or_(
            (HRRequest.completed_at.is_not(None)) & (hr_finished > HRRequest.due_at),
            (HRRequest.status.in_(workflow.AWAITING_HR)) & (HRRequest.due_at < now)))
            .group_by(HRRequest.category)).all())
        closed_with_target = (*conditions, HRRequest.completed_at.is_not(None), HRRequest.status != workflow.CANCELLED,
                              HRRequest.legacy_source.is_(None), HRRequest.due_at.is_not(None))
        targeted = dict(db.execute(select(HRRequest.category, func.count()).where(*closed_with_target)
                                   .group_by(HRRequest.category)).all())
        on_time = dict(db.execute(select(HRRequest.category, func.count())
                                  .where(*closed_with_target, hr_finished <= HRRequest.due_at)
                                  .group_by(HRRequest.category)).all())
        decider = aliased(User)
        decisions = [{"name": n, "count": c} for n, c in db.execute(
            select(decider.name, func.count()).join(HRRequest, HRRequest.decided_by_id == decider.id)
            .where(*conditions).group_by(decider.name).order_by(func.count().desc()))]
        return {
            "categories": [
                {"category": key, "label": t(f"category.{key}"), "by_status": rows.get(key, {}),
                 "total": sum(rows.get(key, {}).values()),
                 "average_processing_hours": round(averages[key] / 3600, 1) if averages.get(key) else None,
                 "late": late.get(key, 0),
                 "closed_with_target": targeted.get(key, 0),
                 "closed_within_target": on_time.get(key, 0),
                 "within_target_percent": round(on_time.get(key, 0) * 100 / targeted[key]) if targeted.get(key) else None}
                for key in workflow.CATEGORIES if key in visible
            ],
            "decisions_by_admin": decisions,
        }

    @router.get("/api/v1/admin/reports/requests.csv")
    def request_csv(admin: User = Depends(require_admin), db: Session = Depends(get_db),
                    date_from: date | None = None, date_to: date | None = None):
        Employee, Assignee, Decider = aliased(User), aliased(User), aliased(User)
        rows = db.execute(
            select(HRRequest, Employee, Department.name, Assignee.name, Decider.name)
            .join(Employee, Employee.id == HRRequest.employee_id)
            .outerjoin(Department, Department.id == Employee.department_id)
            .outerjoin(Assignee, Assignee.id == HRRequest.assigned_to_id)
            .outerjoin(Decider, Decider.id == HRRequest.decided_by_id)
            .where(*_range(date_from, date_to), HRRequest.category.in_(visible_categories(admin)))
            .order_by(HRRequest.id)
        )
        fmt = lambda ts: business_calendar.local(ts).strftime("%Y-%m-%d %H:%M") if ts else ""  # noqa: E731
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["الرقم المرجعي", "نوع الطلب", "الحالة", "رقم الموظف", "اسم الموظف", "القسم",
                         "تاريخ التقديم", "الموعد المستهدف", "تاريخ الإغلاق", "المسؤول المكلف", "صاحب القرار",
                         # Appended (existing column positions unchanged).
                         "تاريخ القرار", "ضمن الموعد المستهدف"])
        for entry, employee, department, assignee, decider in rows:
            finished = entry.decided_at or entry.completed_at
            within = "" if not (entry.due_at and entry.completed_at and entry.status != workflow.CANCELLED) \
                else t("csv.yes") if finished <= entry.due_at else t("csv.no")
            writer.writerow([_csv_safe(v) for v in (
                entry.reference, t(f"category.{entry.category}"), t(f"status.{entry.status}"), employee.identity,
                employee.name, department, fmt(entry.created_at), fmt(entry.due_at), fmt(entry.completed_at),
                assignee, decider, fmt(entry.decided_at), within)])
        # BOM so Excel opens the Arabic text correctly.
        return Response("﻿" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="hr-requests.csv"'})

    @router.get("/api/v1/admin/reports/courses", dependencies=[Depends(require_admin)])
    def course_report(db: Session = Depends(get_db), include_archived: bool = True):
        conditions = [Course.deleted_at.is_(None)]
        if not include_archived:
            conditions.append(Course.archived_at.is_(None))
        today = business_calendar.today()
        return [
            {"id": c.id, "title": c.title, "start_date": c.start_date, "end_date": c.end_date,
             "archived": c.archived_at is not None, "responses_closed": course_closed(c, today), **course_stats(db, c)}
            for c in db.scalars(select(Course).where(*conditions).order_by(Course.start_date.desc()))
        ]

    return router
