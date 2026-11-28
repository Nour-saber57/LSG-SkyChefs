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
    from . import business_calendar
    from .audit import AuditLog
    from .courses.activities import Activity, ActivityDepartment, ActivityRecipient
    from .courses.audience import visible_condition
    from .courses.dashboard import Course, CourseDepartment, CourseRecipient, course_closed, course_stats
    from .database import Department, User
    from .hr_requests import workflow
    from .hr_requests.models import HRRequest, RequestEvent
    from .i18n import t
    from .notifications import Notification
except ImportError:  # started from inside backend/ (legacy layout)
    import business_calendar
    from audit import AuditLog
    from courses.activities import Activity, ActivityDepartment, ActivityRecipient
    from courses.audience import visible_condition
    from courses.dashboard import Course, CourseDepartment, CourseRecipient, course_closed, course_stats
    from database import Department, User
    from hr_requests import workflow
    from hr_requests.models import HRRequest, RequestEvent
    from i18n import t
    from notifications import Notification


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
    text = "" if value is None else str(value)
    # Prevent spreadsheet formula injection.
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def create_reports_router(get_db, require_user, require_admin) -> APIRouter:
    router = APIRouter(tags=["Dashboards"])

    # ------------------------------------------------------------------
    # HR dashboard
    # ------------------------------------------------------------------

    @router.get("/api/v1/admin/dashboard", dependencies=[Depends(require_admin)])
    def admin_dashboard(db: Session = Depends(get_db)):
        now = business_calendar.now()
        today = business_calendar.today()
        employees = dict(db.execute(select(User.active, func.count()).where(User.role == "user").group_by(User.active)).all())
        by_status = dict(db.execute(select(HRRequest.status, func.count()).group_by(HRRequest.status)).all())
        by_category = dict(db.execute(select(HRRequest.category, func.count()).group_by(HRRequest.category)).all())
        open_by_category = dict(db.execute(select(HRRequest.category, func.count())
                                           .where(HRRequest.status.not_in(workflow.FINAL_STATUSES))
                                           .group_by(HRRequest.category)).all())
        overdue = db.scalar(select(func.count()).select_from(HRRequest).where(
            HRRequest.due_at.is_not(None), HRRequest.due_at < now, HRRequest.status.in_(workflow.AWAITING_HR))) or 0
        new_today = db.scalar(select(func.count()).select_from(HRRequest)
                              .where(HRRequest.created_at >= business_calendar.day_start(today))) or 0
        average = db.scalar(select(func.avg(HRRequest.completed_at - HRRequest.created_at)).where(
            HRRequest.completed_at.is_not(None), HRRequest.status != workflow.CANCELLED, HRRequest.legacy_source.is_(None)))
        unassigned = db.scalar(select(func.count()).select_from(HRRequest).where(
            HRRequest.assigned_to_id.is_(None), HRRequest.status.not_in(workflow.FINAL_STATUSES))) or 0
        workload = [{"id": i, "name": n, "open": c} for i, n, c in db.execute(
            select(User.id, User.name, func.count(HRRequest.id)).join(HRRequest, HRRequest.assigned_to_id == User.id)
            .where(HRRequest.status.not_in(workflow.FINAL_STATUSES)).group_by(User.id, User.name)
            .order_by(func.count(HRRequest.id).desc()))]
        start_day = today - timedelta(days=29)
        trend = {(start_day + timedelta(days=i)).isoformat(): 0 for i in range(30)}
        for (created_at,) in db.execute(select(HRRequest.created_at).where(HRRequest.created_at >= business_calendar.day_start(start_day))):
            key = business_calendar.local(created_at).date().isoformat()
            if key in trend:
                trend[key] += 1

        # Courses that have not ended yet.
        courses = db.scalars(select(Course).where(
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
                            .where(~AuditLog.action.like("auth.%"), ~AuditLog.action.like("document.downloaded"))
                            .order_by(AuditLog.id.desc()).limit(10)).all()
        total = sum(by_status.values())
        final = sum(by_status.get(s, 0) for s in workflow.FINAL_STATUSES)
        return {
            "employees": {"total": sum(employees.values()), "active": employees.get(True, 0),
                          "inactive": employees.get(False, 0)},
            "requests": {
                "total": total, "open": total - final, "new_today": new_today,
                "pending": by_status.get(workflow.PENDING, 0), "under_review": by_status.get(workflow.UNDER_REVIEW, 0),
                "completed": final, "overdue": overdue, "unassigned_open": unassigned,
                "average_processing_hours": round(average / 3600, 1) if average else None,
                "by_status": by_status, "by_category": by_category, "open_by_category": open_by_category,
                "workload": workload, "trend": [{"date": d, "count": c} for d, c in trend.items()],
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

    @router.get("/api/v1/admin/reports/requests", dependencies=[Depends(require_admin)])
    def request_report(db: Session = Depends(get_db), date_from: date | None = None, date_to: date | None = None):
        now = business_calendar.now()
        conditions = _range(date_from, date_to)
        rows = {}
        for category, status, count in db.execute(select(HRRequest.category, HRRequest.status, func.count())
                                                  .where(*conditions).group_by(HRRequest.category, HRRequest.status)):
            rows.setdefault(category, {})[status] = count
        averages = dict(db.execute(select(HRRequest.category, func.avg(HRRequest.completed_at - HRRequest.created_at))
                                   .where(*conditions, HRRequest.completed_at.is_not(None),
                                          HRRequest.status != workflow.CANCELLED, HRRequest.legacy_source.is_(None))
                                   .group_by(HRRequest.category)).all())
        late = dict(db.execute(select(HRRequest.category, func.count()).where(*conditions, HRRequest.due_at.is_not(None), or_(
            (HRRequest.completed_at.is_not(None)) & (HRRequest.completed_at > HRRequest.due_at),
            (HRRequest.status.in_(workflow.AWAITING_HR)) & (HRRequest.due_at < now)))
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
                 "late": late.get(key, 0)}
                for key in workflow.CATEGORIES
            ],
            "decisions_by_admin": decisions,
        }

    @router.get("/api/v1/admin/reports/requests.csv", dependencies=[Depends(require_admin)])
    def request_csv(db: Session = Depends(get_db), date_from: date | None = None, date_to: date | None = None):
        Employee, Assignee, Decider = aliased(User), aliased(User), aliased(User)
        rows = db.execute(
            select(HRRequest, Employee, Department.name, Assignee.name, Decider.name)
            .join(Employee, Employee.id == HRRequest.employee_id)
            .outerjoin(Department, Department.id == Employee.department_id)
            .outerjoin(Assignee, Assignee.id == HRRequest.assigned_to_id)
            .outerjoin(Decider, Decider.id == HRRequest.decided_by_id)
            .where(*_range(date_from, date_to)).order_by(HRRequest.id)
        )
        fmt = lambda ts: business_calendar.local(ts).strftime("%Y-%m-%d %H:%M") if ts else ""  # noqa: E731
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["الرقم المرجعي", "نوع الطلب", "الحالة", "رقم الموظف", "اسم الموظف", "القسم",
                         "تاريخ التقديم", "الموعد المستهدف", "تاريخ الإغلاق", "المسؤول المكلف", "صاحب القرار"])
        for entry, employee, department, assignee, decider in rows:
            writer.writerow([_csv_safe(v) for v in (
                entry.reference, t(f"category.{entry.category}"), t(f"status.{entry.status}"), employee.identity,
                employee.name, department, fmt(entry.created_at), fmt(entry.due_at), fmt(entry.completed_at),
                assignee, decider)])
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
