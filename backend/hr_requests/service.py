"""Business operations on HR requests.

All state changes go through this module so that validation, the timeline,
the audit log and notifications stay consistent for every HR service.
"""

from datetime import datetime, timezone

from fastapi import HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import workflow
from .models import HRRequest, RequestEvent

try:
    from .. import audit, business_calendar
    from ..automation.events import emit, on
    from ..database import User
    from ..i18n import t
    from ..notifications import notify
    from ..policies import get_policies
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    import business_calendar
    from automation.events import emit, on
    from database import User
    from i18n import t
    from notifications import notify
    from policies import get_policies


def _now() -> int:
    return business_calendar.now()


def status_label(status: str) -> str:
    return t(f"status.{status}")


def category_label(category: str) -> str:
    return t(f"category.{category}")


class RequestService:
    # ------------------------------------------------------------------
    # Submission
    # ------------------------------------------------------------------

    @staticmethod
    def ensure_submissions_open(db: Session) -> None:
        """Ordinary HR requests are not accepted on non-working days."""
        policies = get_policies(db)
        today = business_calendar.today()
        if policies.block_requests_on_non_working_days and not business_calendar.is_working_day(today, policies):
            next_day = business_calendar.next_working_day(today, policies)
            raise HTTPException(
                status_code=409,
                detail=t("non_working_day", next_day=t(f"weekday.{next_day.weekday()}"), next_date=next_day.isoformat()),
            )

    def submit(
        self,
        db: Session,
        employee: User,
        category: str,
        message: str,
        *,
        details: dict | None = None,
        subject: str | None = None,
        http_request: Request | None = None,
    ) -> HRRequest:
        self.ensure_submissions_open(db)
        policies = get_policies(db)
        now = _now()
        sla = policies.request_sla_working_days.get(category)
        entry = HRRequest(
            employee_id=employee.id,
            category=category,
            status=workflow.PENDING,
            priority="normal",
            subject=(subject or category_label(category))[:200],
            message=message,
            details=details or {},
            created_at=now,
            updated_at=now,
            due_at=business_calendar.add_working_days(now, sla, policies) if sla else None,
        )
        db.add(entry)
        db.flush()
        entry.reference = workflow.make_reference(
            category, entry.id, datetime.fromtimestamp(now, tz=timezone.utc).year
        )
        db.add(RequestEvent(request_id=entry.id, actor_id=employee.id, kind="created",
                            to_status=workflow.PENDING, internal=False, created_at=now))
        audit.record(db, "request.created", actor=employee, entity_type="hr_request", entity_id=entry.id,
                     request=http_request, details={"category": category, "reference": entry.reference})
        emit(db, "request.created", request=entry, actor=employee)
        db.commit()
        return entry

    # ------------------------------------------------------------------
    # Lookup with object-level authorization
    # ------------------------------------------------------------------

    @staticmethod
    def get_for_employee(db: Session, request_id: int, employee: User) -> HRRequest:
        entry = db.get(HRRequest, request_id)
        # Someone else's request is reported as missing so that employees
        # cannot discover other employees' request ids.
        if entry is None or entry.employee_id != employee.id:
            raise HTTPException(status_code=404, detail=t("request_not_found"))
        return entry

    @staticmethod
    def get_for_admin(db: Session, request_id: int) -> HRRequest:
        entry = db.get(HRRequest, request_id)
        if entry is None:
            raise HTTPException(status_code=404, detail=t("request_not_found"))
        return entry

    # ------------------------------------------------------------------
    # Status changes
    # ------------------------------------------------------------------

    def transition(self, db: Session, entry: HRRequest, actor: User, to_status: str,
                   message: str | None = None, http_request: Request | None = None) -> HRRequest:
        by_employee = actor.role != "admin"
        if by_employee and entry.employee_id != actor.id:
            raise HTTPException(status_code=404, detail=t("request_not_found"))
        allowed = workflow.allowed_transitions(entry.category, entry.status, by_employee=by_employee)
        if to_status not in allowed:
            raise HTTPException(status_code=409, detail=t(
                "request_bad_transition", current=status_label(entry.status),
                target=status_label(to_status) if to_status in workflow.STATUS_LABELS else to_status,
            ))
        message = (message or "").strip() or None
        if to_status in workflow.MESSAGE_REQUIRED and not message:
            raise HTTPException(status_code=422, detail=t("request_message_required"))

        now = _now()
        from_status = entry.status
        values = {
            "status": to_status,
            "updated_at": now,
            "completed_at": now if to_status in workflow.FINAL_STATUSES else None,
        }
        if not by_employee and to_status in workflow.DECISION_STATUSES:
            values.update(decided_by_id=actor.id, decided_at=now)
        # Conditional update: a stale page cannot overwrite a newer change.
        result = db.execute(
            update(HRRequest).where(HRRequest.id == entry.id, HRRequest.status == from_status).values(**values)
        )
        if not result.rowcount:
            db.rollback()
            raise HTTPException(status_code=409, detail=t("request_conflict"))
        event = RequestEvent(request_id=entry.id, actor_id=actor.id, kind="status_changed",
                             from_status=from_status, to_status=to_status, body=message,
                             internal=False, created_at=now)
        db.add(event)
        db.flush()
        audit.record(
            db,
            f"request.{to_status}" if to_status != workflow.UNDER_REVIEW else "request.review_started",
            actor=actor, entity_type="hr_request", entity_id=entry.id, request=http_request,
            details={"reference": entry.reference, "from": from_status, "to": to_status},
        )
        db.refresh(entry)
        emit(db, "request.status_changed", request=entry, actor=actor, event=event)
        db.commit()
        return entry

    # ------------------------------------------------------------------
    # Messages, assignment, priority and deadline (HR only)
    # ------------------------------------------------------------------

    def add_message(self, db: Session, entry: HRRequest, actor: User, body: str, *,
                    internal: bool, http_request: Request | None = None) -> RequestEvent:
        body = body.strip()
        if not body:
            raise HTTPException(status_code=422, detail=t("message_required"))
        if not internal and entry.status in workflow.FINAL_STATUSES:
            raise HTTPException(status_code=409, detail=t("request_closed_note_only"))
        now = _now()
        event = RequestEvent(request_id=entry.id, actor_id=actor.id, kind="note" if internal else "reply",
                             body=body, internal=internal, created_at=now)
        db.add(event)
        entry.updated_at = now
        db.flush()
        audit.record(db, "request.note_added" if internal else "request.replied", actor=actor,
                     entity_type="hr_request", entity_id=entry.id, request=http_request,
                     details={"reference": entry.reference})
        if not internal:
            emit(db, "request.replied", request=entry, actor=actor, event=event)
        db.commit()
        return event

    def assign(self, db: Session, entry: HRRequest, actor: User, assignee_id: int | None,
               http_request: Request | None = None) -> HRRequest:
        assignee = None
        if assignee_id is not None:
            assignee = db.get(User, assignee_id)
            if assignee is None or assignee.role != "admin" or not assignee.active:
                raise HTTPException(status_code=422, detail=t("assign_hr_only"))
        if entry.assigned_to_id == assignee_id:
            return entry
        now = _now()
        entry.assigned_to_id = assignee_id
        entry.updated_at = now
        event = RequestEvent(request_id=entry.id, actor_id=actor.id,
                             kind="assigned" if assignee else "unassigned",
                             body=assignee.name if assignee else None, internal=True, created_at=now)
        db.add(event)
        db.flush()
        audit.record(db, "request.assigned", actor=actor, entity_type="hr_request", entity_id=entry.id,
                     request=http_request, details={"reference": entry.reference, "assignee_id": assignee_id})
        if assignee:
            emit(db, "request.assigned", request=entry, actor=actor, assignee=assignee, event=event)
        db.commit()
        return entry

    def update_tracking(self, db: Session, entry: HRRequest, actor: User, *, priority: str | None = None,
                        due_at: int | None = None, clear_due: bool = False,
                        http_request: Request | None = None) -> HRRequest:
        changes = {}
        if priority is not None and priority != entry.priority:
            if priority not in workflow.PRIORITIES:
                raise HTTPException(status_code=422, detail=t("priority_invalid"))
            changes["priority"] = [entry.priority, priority]
            entry.priority = priority
        if clear_due and entry.due_at is not None:
            changes["due_at"] = [entry.due_at, None]
            entry.due_at = None
        elif due_at is not None and due_at != entry.due_at:
            changes["due_at"] = [entry.due_at, due_at]
            entry.due_at = due_at
        if not changes:
            return entry
        now = _now()
        entry.updated_at = now
        db.add(RequestEvent(request_id=entry.id, actor_id=actor.id, kind="tracking_updated",
                            body=None, internal=True, created_at=now))
        audit.record(db, "request.tracking_updated", actor=actor, entity_type="hr_request", entity_id=entry.id,
                     request=http_request, details={"reference": entry.reference, "changes": changes})
        db.commit()
        return entry


def is_overdue(entry: HRRequest, now: int | None = None) -> bool:
    return entry.due_at is not None and entry.status in workflow.AWAITING_HR and entry.due_at < (now or _now())


# ----------------------------------------------------------------------
# Notification rules
# ----------------------------------------------------------------------


def _employee_link(entry: HRRequest) -> str:
    return f"/requests?id={entry.id}"


def _admin_link(entry: HRRequest) -> str:
    return f"/admin/requests?id={entry.id}"


def active_hr_ids(db: Session) -> list[int]:
    return list(db.scalars(select(User.id).where(User.role == "admin", User.active.is_(True))))


@on("request.created")
def _notify_created(db: Session, request: HRRequest, actor: User, **_):
    category = category_label(request.category)
    notify(db, request.employee_id, "request.created",
           t("n.request_created.employee.title", reference=request.reference, category=category),
           t("n.request_created.employee.body"), _employee_link(request),
           dedupe_key=f"request:{request.id}:created:employee")
    for admin_id in active_hr_ids(db):
        notify(db, admin_id, "request.created",
               t("n.request_created.admin.title", reference=request.reference, category=category, name=actor.name),
               request.subject, _admin_link(request),
               dedupe_key=f"request:{request.id}:created:admin:{admin_id}")


@on("request.status_changed")
def _notify_status(db: Session, request: HRRequest, actor: User, event: RequestEvent, **_):
    if actor.id != request.employee_id:
        notify(db, request.employee_id, "request.status_changed",
               t(f"n.status.{request.status}", reference=request.reference),
               event.body or "", _employee_link(request),
               dedupe_key=f"request:{request.id}:event:{event.id}:employee")
    elif request.assigned_to_id:
        notify(db, request.assigned_to_id, "request.status_changed",
               t("n.employee_cancelled", reference=request.reference), "", _admin_link(request),
               dedupe_key=f"request:{request.id}:event:{event.id}:assignee")


@on("request.replied")
def _notify_reply(db: Session, request: HRRequest, event: RequestEvent, **_):
    notify(db, request.employee_id, "request.replied", t("n.reply", reference=request.reference),
           event.body or "", _employee_link(request),
           dedupe_key=f"request:{request.id}:event:{event.id}:employee")


@on("request.assigned")
def _notify_assigned(db: Session, request: HRRequest, actor: User, assignee: User, event: RequestEvent, **_):
    if assignee.id != actor.id:
        notify(db, assignee.id, "request.assigned", t("n.assigned", name=actor.name, reference=request.reference),
               request.subject, _admin_link(request),
               dedupe_key=f"request:{request.id}:event:{event.id}:assignee")
