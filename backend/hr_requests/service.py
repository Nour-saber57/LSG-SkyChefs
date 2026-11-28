"""Business operations on HR requests.

All state changes go through this module so that validation, the timeline,
the audit log and notifications stay consistent for every HR service.
"""

import time
from datetime import datetime, timezone

from fastapi import HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import workflow
from .models import HRRequest, RequestEvent

try:
    from .. import audit
    from ..automation.events import emit, on
    from ..database import User
    from ..notifications import notify
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from automation.events import emit, on
    from database import User
    from notifications import notify


def _now() -> int:
    return int(time.time())


class RequestService:
    def __init__(self, sla_hours: dict[str, int] | None = None):
        unknown = set(sla_hours or {}) - set(workflow.CATEGORIES)
        if unknown:
            raise ValueError(f"Unknown request categories in REQUEST_SLA_HOURS: {sorted(unknown)}")
        self.sla_hours = dict(sla_hours or {})

    # ------------------------------------------------------------------
    # Submission
    # ------------------------------------------------------------------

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
        spec = workflow.CATEGORIES[category]
        now = _now()
        sla = self.sla_hours.get(category)
        entry = HRRequest(
            employee_id=employee.id,
            category=category,
            status=workflow.PENDING,
            priority="normal",
            subject=(subject or spec.label)[:200],
            message=message,
            details=details or {},
            created_at=now,
            updated_at=now,
            due_at=now + sla * 3600 if sla else None,
        )
        db.add(entry)
        db.flush()
        entry.reference = workflow.make_reference(
            category, entry.id, datetime.fromtimestamp(now, tz=timezone.utc).year
        )
        db.add(
            RequestEvent(
                request_id=entry.id,
                actor_id=employee.id,
                kind="created",
                to_status=workflow.PENDING,
                internal=False,
                created_at=now,
            )
        )
        audit.record(
            db,
            "request.created",
            actor=employee,
            entity_type="hr_request",
            entity_id=entry.id,
            request=http_request,
            details={"category": category, "reference": entry.reference},
        )
        emit(db, "request.created", request=entry, actor=employee)
        db.commit()
        return entry

    # ------------------------------------------------------------------
    # Lookup with object-level authorization
    # ------------------------------------------------------------------

    @staticmethod
    def get_for_employee(db: Session, request_id: int, employee: User) -> HRRequest:
        entry = db.get(HRRequest, request_id)
        # A request owned by someone else is reported as missing so that
        # employees cannot discover other employees' request ids.
        if entry is None or entry.employee_id != employee.id:
            raise HTTPException(status_code=404, detail="Request not found.")
        return entry

    @staticmethod
    def get_for_admin(db: Session, request_id: int) -> HRRequest:
        entry = db.get(HRRequest, request_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="Request not found.")
        return entry

    # ------------------------------------------------------------------
    # Status changes
    # ------------------------------------------------------------------

    def transition(
        self,
        db: Session,
        entry: HRRequest,
        actor: User,
        to_status: str,
        message: str | None = None,
        http_request: Request | None = None,
    ) -> HRRequest:
        by_employee = actor.role != "admin"
        if by_employee and entry.employee_id != actor.id:
            raise HTTPException(status_code=404, detail="Request not found.")
        allowed = workflow.allowed_transitions(entry.category, entry.status, by_employee=by_employee)
        if to_status not in allowed:
            current = workflow.STATUS_LABELS.get(entry.status, entry.status)
            raise HTTPException(
                status_code=409,
                detail=f"This request is {current.lower()} and cannot be moved to "
                f"{workflow.STATUS_LABELS.get(to_status, to_status).lower()}.",
            )
        message = (message or "").strip() or None
        if to_status in workflow.MESSAGE_REQUIRED and not message:
            raise HTTPException(
                status_code=422,
                detail="Write a message to the employee explaining this decision.",
            )

        now = _now()
        from_status = entry.status
        # Conditional update: if someone else changed the request since it was
        # loaded, nothing is updated and the caller is asked to reload.
        result = db.execute(
            update(HRRequest)
            .where(HRRequest.id == entry.id, HRRequest.status == from_status)
            .values(
                status=to_status,
                updated_at=now,
                completed_at=now if to_status in workflow.FINAL_STATUSES else None,
            )
        )
        if not result.rowcount:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="This request was updated by someone else. Reload it and try again.",
            )
        event = RequestEvent(
            request_id=entry.id,
            actor_id=actor.id,
            kind="status_changed",
            from_status=from_status,
            to_status=to_status,
            body=message,
            internal=False,
            created_at=now,
        )
        db.add(event)
        db.flush()
        audit.record(
            db,
            f"request.{to_status}" if to_status != workflow.UNDER_REVIEW else "request.review_started",
            actor=actor,
            entity_type="hr_request",
            entity_id=entry.id,
            request=http_request,
            details={"reference": entry.reference, "from": from_status, "to": to_status},
        )
        db.refresh(entry)
        emit(db, "request.status_changed", request=entry, actor=actor, event=event)
        db.commit()
        return entry

    # ------------------------------------------------------------------
    # Messages, assignment, priority and deadline (HR only)
    # ------------------------------------------------------------------

    def add_message(
        self,
        db: Session,
        entry: HRRequest,
        actor: User,
        body: str,
        *,
        internal: bool,
        http_request: Request | None = None,
    ) -> RequestEvent:
        body = body.strip()
        if not body:
            raise HTTPException(status_code=422, detail="Write a message first.")
        if not internal and entry.status in workflow.FINAL_STATUSES:
            raise HTTPException(
                status_code=409, detail="This request is closed. Add an internal note instead."
            )
        now = _now()
        event = RequestEvent(
            request_id=entry.id,
            actor_id=actor.id,
            kind="note" if internal else "reply",
            body=body,
            internal=internal,
            created_at=now,
        )
        db.add(event)
        entry.updated_at = now
        db.flush()
        audit.record(
            db,
            "request.note_added" if internal else "request.replied",
            actor=actor,
            entity_type="hr_request",
            entity_id=entry.id,
            request=http_request,
            details={"reference": entry.reference},
        )
        if not internal:
            emit(db, "request.replied", request=entry, actor=actor, event=event)
        db.commit()
        return event

    def assign(
        self,
        db: Session,
        entry: HRRequest,
        actor: User,
        assignee_id: int | None,
        http_request: Request | None = None,
    ) -> HRRequest:
        assignee = None
        if assignee_id is not None:
            assignee = db.get(User, assignee_id)
            if assignee is None or assignee.role != "admin" or not assignee.active:
                raise HTTPException(
                    status_code=422, detail="Requests can only be assigned to active HR staff."
                )
        if entry.assigned_to_id == assignee_id:
            return entry
        now = _now()
        entry.assigned_to_id = assignee_id
        entry.updated_at = now
        event = RequestEvent(
            request_id=entry.id,
            actor_id=actor.id,
            kind="assigned" if assignee else "unassigned",
            body=assignee.name if assignee else None,
            internal=True,
            created_at=now,
        )
        db.add(event)
        db.flush()
        audit.record(
            db,
            "request.assigned",
            actor=actor,
            entity_type="hr_request",
            entity_id=entry.id,
            request=http_request,
            details={"reference": entry.reference, "assignee_id": assignee_id},
        )
        if assignee:
            emit(db, "request.assigned", request=entry, actor=actor, assignee=assignee, event=event)
        db.commit()
        return entry

    def update_tracking(
        self,
        db: Session,
        entry: HRRequest,
        actor: User,
        *,
        priority: str | None = None,
        due_at: int | None = None,
        clear_due: bool = False,
        http_request: Request | None = None,
    ) -> HRRequest:
        changes = {}
        if priority is not None and priority != entry.priority:
            if priority not in workflow.PRIORITIES:
                raise HTTPException(status_code=422, detail="Choose a valid priority.")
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
        descriptions = []
        if "priority" in changes:
            descriptions.append(f"Priority set to {entry.priority}.")
        if "due_at" in changes:
            descriptions.append(
                "Deadline removed."
                if entry.due_at is None
                else "Deadline set to "
                + datetime.fromtimestamp(entry.due_at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                + "."
            )
        db.add(
            RequestEvent(
                request_id=entry.id,
                actor_id=actor.id,
                kind="tracking_updated",
                body=" ".join(descriptions),
                internal=True,
                created_at=now,
            )
        )
        audit.record(
            db,
            "request.tracking_updated",
            actor=actor,
            entity_type="hr_request",
            entity_id=entry.id,
            request=http_request,
            details={"reference": entry.reference, "changes": changes},
        )
        db.commit()
        return entry


def is_overdue(entry: HRRequest, now: int | None = None) -> bool:
    return (
        entry.due_at is not None
        and entry.status in workflow.AWAITING_HR
        and entry.due_at < (now or _now())
    )


# ----------------------------------------------------------------------
# Notification rules (in-app channel)
# ----------------------------------------------------------------------


def _employee_link(entry: HRRequest) -> str:
    return f"/requests?id={entry.id}"


def _admin_link(entry: HRRequest) -> str:
    return f"/admin/requests?id={entry.id}"


# Employee-facing wording for each status change.
STATUS_MESSAGES = {
    workflow.UNDER_REVIEW: "HR is reviewing your request {ref}",
    workflow.RESPONDED: "HR responded to your request {ref}",
    workflow.RESOLVED: "Your request {ref} was resolved",
    workflow.APPROVED: "Your request {ref} was approved",
    workflow.REJECTED: "Your request {ref} was not approved",
    workflow.COMPLETED: "Your request {ref} was completed",
    workflow.CANCELLED: "Your request {ref} was cancelled",
}


@on("request.created")
def _notify_created(db: Session, request: HRRequest, actor: User, **_):
    label = workflow.CATEGORIES[request.category].label
    notify(
        db,
        request.employee_id,
        "request.created",
        f"We received your request {request.reference} ({label})",
        "HR will review it and you will be notified when it is updated.",
        _employee_link(request),
        dedupe_key=f"request:{request.id}:created:employee",
    )
    staff = db.scalars(select(User.id).where(User.role == "admin", User.active.is_(True))).all()
    for admin_id in staff:
        notify(
            db,
            admin_id,
            "request.created",
            f"New request {request.reference} ({label}) from {actor.name}",
            request.subject,
            _admin_link(request),
            dedupe_key=f"request:{request.id}:created:admin:{admin_id}",
        )


@on("request.status_changed")
def _notify_status(db: Session, request: HRRequest, actor: User, event: RequestEvent, **_):
    status = workflow.STATUS_LABELS[request.status]
    if actor.id != request.employee_id:
        notify(
            db,
            request.employee_id,
            "request.status_changed",
            STATUS_MESSAGES[request.status].format(ref=request.reference),
            event.body or "",
            _employee_link(request),
            dedupe_key=f"request:{request.id}:event:{event.id}:employee",
        )
    elif request.assigned_to_id:
        notify(
            db,
            request.assigned_to_id,
            "request.status_changed",
            f"{request.reference} was {status.lower()} by the employee",
            "",
            _admin_link(request),
            dedupe_key=f"request:{request.id}:event:{event.id}:assignee",
        )


@on("request.replied")
def _notify_reply(db: Session, request: HRRequest, event: RequestEvent, **_):
    notify(
        db,
        request.employee_id,
        "request.replied",
        f"HR replied to your request {request.reference}",
        event.body or "",
        _employee_link(request),
        dedupe_key=f"request:{request.id}:event:{event.id}:employee",
    )


@on("request.assigned")
def _notify_assigned(db: Session, request: HRRequest, actor: User, assignee: User, event: RequestEvent, **_):
    if assignee.id == actor.id:
        return
    notify(
        db,
        assignee.id,
        "request.assigned",
        f"{actor.name} assigned {request.reference} to you",
        request.subject,
        _admin_link(request),
        dedupe_key=f"request:{request.id}:event:{event.id}:assignee",
    )
