"""Employee complaints (الشكاوى).

* Employees submit a complaint (subject, details, optional attachments), get a
  reference, follow its status, answer HR's clarification requests and add
  files. Complaints are **not anonymous**: authorised HR staff see who filed
  it, and the form says so.
* HR side: a restricted inbox for accounts holding the sensitive
  ``complaints`` permission: assignment, internal notes, messages to the
  employee, status and resolution.
* Conflict of interest: the complainant may name HR staff the complaint
  concerns, and HR can add more names later (names can be added, never
  removed). Excluded accounts cannot open, list, be assigned or be notified
  about that complaint, even if they hold the permission.
* Lifecycle: submitted -> under_review -> awaiting_clarification |
  under_investigation -> resolved -> closed (a resolved complaint can be
  reopened for review). Nothing is decided automatically.
* Notifications use ``private.`` kinds with empty bodies; audit entries use
  the ``complaint`` / ``complaint_document`` entity types and never contain
  the subject or text.
"""

import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import JSON, ForeignKey, Integer, String, Text, func, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from . import audit
    from .cases import EMPLOYEE_ACCESS, add_event, attach_document, employee_ref, make_reference, timeline
    from .database import Base, User
    from .documents import document_views
    from .i18n import t
    from .notifications import notify
    from .permissions import holders
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from cases import EMPLOYEE_ACCESS, add_event, attach_document, employee_ref, make_reference, timeline
    from database import Base, User
    from documents import document_views
    from i18n import t
    from notifications import notify
    from permissions import holders

CASE = "complaint"
SUBMITTED, UNDER_REVIEW, AWAITING = "submitted", "under_review", "awaiting_clarification"
INVESTIGATION, RESOLVED, CLOSED = "under_investigation", "resolved", "closed"
STATUSES = (SUBMITTED, UNDER_REVIEW, AWAITING, INVESTIGATION, RESOLVED, CLOSED)
FLOW = {
    SUBMITTED: {UNDER_REVIEW},
    UNDER_REVIEW: {AWAITING, INVESTIGATION, RESOLVED},
    AWAITING: {UNDER_REVIEW},
    INVESTIGATION: {AWAITING, RESOLVED},
    RESOLVED: {CLOSED, UNDER_REVIEW},
    CLOSED: set(),
}
MESSAGE_REQUIRED = {AWAITING, RESOLVED}
MAX_FILES = 5


class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str | None] = mapped_column(String(32), unique=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), index=True)
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    # HR accounts that must not handle this complaint (conflict of interest).
    excluded_user_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[int] = mapped_column(Integer, index=True)
    updated_at: Mapped[int] = mapped_column(Integer)
    resolved_at: Mapped[int | None] = mapped_column(Integer)
    closed_at: Mapped[int | None] = mapped_column(Integer)


def _employee_sees(db: Session, case_id: int, user: User) -> bool:
    case = db.get(Complaint, case_id)
    return bool(case and case.employee_id == user.id)


EMPLOYEE_ACCESS[CASE] = _employee_sees


def may_handle(case: Complaint, user: User) -> bool:
    """Complaint holders except the complainant and anyone excluded."""
    return user.id != case.employee_id and user.id not in (case.excluded_user_ids or [])


def handlers(db: Session, case: Complaint) -> list[int]:
    return [uid for uid in holders(db, "complaints") if uid != case.employee_id and uid not in (case.excluded_user_ids or [])]


Text5000 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


def open_counts(db: Session, user: User) -> dict:
    """Dashboard figures for a complaints holder: only complaints they may handle."""
    cases = [c for c in db.scalars(select(Complaint).where(Complaint.status != CLOSED)) if may_handle(c, user)]
    return {"open": len(cases),
            "new": sum(1 for c in cases if c.status == SUBMITTED),
            "unassigned": sum(1 for c in cases if c.assigned_to_id is None)}


class TransitionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to_status: Literal["under_review", "awaiting_clarification", "under_investigation", "resolved", "closed"]
    message: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] = ""


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: Text5000
    internal: bool = False


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assignee_id: int | None = Field(default=None, gt=0)


class ExcludeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_ids: list[int] = Field(min_length=1, max_length=50)


class ReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: Text5000


def _now() -> int:
    return int(time.time())


def create_complaints_router(get_db, require_user, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Complaints"])

    def notify_handlers(db: Session, case: Complaint, title_key: str, suffix: str) -> None:
        recipients = [case.assigned_to_id] if case.assigned_to_id in handlers(db, case) else handlers(db, case)
        for uid in recipients:
            notify(db, uid, "private.complaint.update", t(title_key, reference=case.reference), "",
                   f"/admin/complaints?id={case.id}", dedupe_key=f"complaint:{case.id}:{suffix}:{uid}")

    def notify_employee(db: Session, case: Complaint, title_key: str, suffix: str) -> None:
        notify(db, case.employee_id, "private.complaint.update", t(title_key, reference=case.reference), "",
               f"/complaints?id={case.id}", dedupe_key=f"complaint:{case.id}:{suffix}:employee")

    # ---------------- HR ----------------

    def case_for_hr(db: Session, case_id: int, admin: User, *, lock: bool = False) -> Complaint:
        if lock:
            db.execute(update(Complaint).where(Complaint.id == case_id).values(updated_at=Complaint.updated_at))
        case = db.get(Complaint, case_id)
        if case is None or not may_handle(case, admin):
            raise HTTPException(status_code=404, detail=t("not_found"))
        return case

    def hr_summary(db: Session, case: Complaint) -> dict:
        assignee = db.get(User, case.assigned_to_id) if case.assigned_to_id else None
        return {"id": case.id, "reference": case.reference, "subject": case.subject, "status": case.status,
                "employee": employee_ref(db, case.employee_id),
                "assigned_to": {"id": assignee.id, "name": assignee.name} if assignee else None,
                "created_at": case.created_at, "updated_at": case.updated_at}

    def hr_detail(db: Session, case: Complaint) -> dict:
        excluded = [{"id": u.id, "name": u.name} for u in db.scalars(
            select(User).where(User.id.in_(case.excluded_user_ids or [])))] if case.excluded_user_ids else []
        team = [{"id": u.id, "name": u.name} for u in db.scalars(
            select(User).where(User.id.in_(handlers(db, case))).order_by(User.name))]
        return {**hr_summary(db, case), "body": case.body, "resolution": case.resolution,
                "allowed_transitions": sorted(FLOW[case.status]), "excluded": excluded, "assignable": team,
                "resolved_at": case.resolved_at, "closed_at": case.closed_at,
                "timeline": timeline(db, CASE, case.id, owner_id=case.employee_id, for_employee=False),
                "documents": document_views(db, owner=(CASE, case.id), include_internal=True)}

    def visible_to(admin: User):
        # Excluded staff do not even see that the complaint exists.
        return [Complaint.employee_id != admin.id]

    @router.get("/api/v1/admin/complaints")
    def list_cases(admin: User = Depends(require_admin), db: Session = Depends(get_db),
                   status: Annotated[str | None, Query(max_length=30)] = None,
                   assigned: Annotated[str | None, Query(max_length=20)] = None,
                   q: Annotated[str | None, Query(max_length=100)] = None,
                   page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 25):
        query = select(Complaint).join(User, User.id == Complaint.employee_id).where(*visible_to(admin))
        if status == "open":
            query = query.where(Complaint.status != CLOSED)
        elif status:
            query = query.where(Complaint.status == status)
        if assigned == "me":
            query = query.where(Complaint.assigned_to_id == admin.id)
        elif assigned == "unassigned":
            query = query.where(Complaint.assigned_to_id.is_(None))
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            query = query.where(or_(Complaint.reference.ilike(pattern, escape="\\"), User.name.ilike(pattern, escape="\\"),
                                    Complaint.subject.ilike(pattern, escape="\\")))
        # JSON exclusion lists are filtered in Python (portable across SQLite and PostgreSQL).
        cases = [c for c in db.scalars(query.order_by(Complaint.id.desc())) if may_handle(c, admin)]
        start = (page - 1) * page_size
        counts: dict[str, int] = {}
        for c in db.scalars(select(Complaint).where(*visible_to(admin))):
            if may_handle(c, admin):
                counts[c.status] = counts.get(c.status, 0) + 1
        return {"items": [hr_summary(db, c) for c in cases[start:start + page_size]], "total": len(cases),
                "page": page, "page_size": page_size, "by_status": counts}

    @router.get("/api/v1/admin/complaints/{case_id}")
    def get_case(case_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        case = case_for_hr(db, case_id, admin)
        audit.record(db, "complaint.viewed", actor=admin, entity_type=CASE, entity_id=case.id, request=request)
        db.commit()
        return hr_detail(db, case)

    @router.post("/api/v1/admin/complaints/{case_id}/transition", dependencies=[Depends(require_csrf)])
    def transition(case_id: int, payload: TransitionIn, request: Request, admin: User = Depends(require_admin),
                   db: Session = Depends(get_db)):
        case = case_for_hr(db, case_id, admin, lock=True)
        to = payload.to_status
        if to not in FLOW[case.status]:
            raise HTTPException(status_code=409, detail=t("case_transition"))
        if to in MESSAGE_REQUIRED and not payload.message:
            raise HTTPException(status_code=422, detail=t("message_required"))
        now = _now()
        event = add_event(db, CASE, case.id, admin, "status_changed", from_status=case.status, to_status=to,
                          body=payload.message or None)
        before, case.status, case.updated_at = case.status, to, now
        if to == RESOLVED:
            case.resolution, case.resolved_at = payload.message, now
        elif to == CLOSED:
            case.closed_at = now
        elif before == RESOLVED:
            case.resolved_at = None  # reopened
        if case.assigned_to_id is None:
            case.assigned_to_id = admin.id  # whoever starts handling it owns it
        notify_employee(db, case, f"n.complaint.status.{to}", f"event:{event.id}")
        audit.record(db, "complaint.status_changed", actor=admin, entity_type=CASE, entity_id=case.id,
                     request=request, details={"reference": case.reference, "from": before, "to": to})
        db.commit()
        return hr_detail(db, case)

    @router.post("/api/v1/admin/complaints/{case_id}/messages", dependencies=[Depends(require_csrf)])
    def message(case_id: int, payload: MessageIn, request: Request, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
        case = case_for_hr(db, case_id, admin)
        if case.status == CLOSED and not payload.internal:
            raise HTTPException(status_code=409, detail=t("case_closed"))
        event = add_event(db, CASE, case.id, admin, "note" if payload.internal else "reply", body=payload.body,
                          internal=payload.internal)
        case.updated_at = _now()
        if not payload.internal:
            notify_employee(db, case, "n.complaint.reply", f"event:{event.id}")
        audit.record(db, "complaint.note_added" if payload.internal else "complaint.replied", actor=admin,
                     entity_type=CASE, entity_id=case.id, request=request, details={"reference": case.reference})
        db.commit()
        return hr_detail(db, case)

    @router.post("/api/v1/admin/complaints/{case_id}/assign", dependencies=[Depends(require_csrf)])
    def assign(case_id: int, payload: AssignIn, request: Request, admin: User = Depends(require_admin),
               db: Session = Depends(get_db)):
        case = case_for_hr(db, case_id, admin, lock=True)
        if payload.assignee_id is not None and payload.assignee_id not in handlers(db, case):
            raise HTTPException(status_code=422, detail=t("assign_no_permission"))
        if payload.assignee_id == case.assigned_to_id:
            return hr_detail(db, case)
        case.assigned_to_id, case.updated_at = payload.assignee_id, _now()
        assignee = db.get(User, payload.assignee_id) if payload.assignee_id else None
        event = add_event(db, CASE, case.id, admin, "assigned" if assignee else "unassigned",
                          body=assignee.name if assignee else None, internal=True)
        if assignee and assignee.id != admin.id:
            notify(db, assignee.id, "private.complaint.assigned", t("n.complaint.assigned", reference=case.reference),
                   "", f"/admin/complaints?id={case.id}", dedupe_key=f"complaint:{case.id}:event:{event.id}:assignee")
        audit.record(db, "complaint.assigned", actor=admin, entity_type=CASE, entity_id=case.id, request=request,
                     details={"reference": case.reference, "assignee_id": payload.assignee_id})
        db.commit()
        return hr_detail(db, case)

    @router.post("/api/v1/admin/complaints/{case_id}/exclusions", dependencies=[Depends(require_csrf)])
    def exclude(case_id: int, payload: ExcludeIn, request: Request, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
        case = case_for_hr(db, case_id, admin, lock=True)
        staff = set(db.scalars(select(User.id).where(User.id.in_(payload.user_ids), User.role == "admin")))
        if staff != set(payload.user_ids):
            raise HTTPException(status_code=422, detail=t("audience_invalid"))
        if admin.id in staff:
            raise HTTPException(status_code=422, detail=t("complaint_exclude_self"))
        case.excluded_user_ids = sorted(set(case.excluded_user_ids or []) | staff)
        if case.assigned_to_id in staff:
            case.assigned_to_id = None
        case.updated_at = _now()
        add_event(db, CASE, case.id, admin, "exclusions_updated", internal=True)
        audit.record(db, "complaint.exclusions_updated", actor=admin, entity_type=CASE, entity_id=case.id,
                     request=request, details={"reference": case.reference, "added": sorted(staff)})
        db.commit()
        return hr_detail(db, case)

    @router.post("/api/v1/admin/complaints/{case_id}/documents", status_code=201, dependencies=[Depends(require_csrf)])
    async def hr_document(case_id: int, request: Request, file: Annotated[UploadFile, File()],
                          internal: Annotated[bool, Form()] = True,
                          admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        case = case_for_hr(db, case_id, admin)
        document = await attach_document(db, CASE, case.id, admin, file, internal=internal, request=request)
        case.updated_at = _now()
        if not internal:
            notify_employee(db, case, "n.complaint.document", f"document:{document.id}")
        db.commit()
        return hr_detail(db, case)

    # ---------------- Employees ----------------

    def mine(db: Session, case_id: int, employee: User) -> Complaint:
        case = db.get(Complaint, case_id)
        if case is None or case.employee_id != employee.id:
            raise HTTPException(status_code=404, detail=t("not_found"))
        return case

    def employee_view(db: Session, case: Complaint) -> dict:
        return {"id": case.id, "reference": case.reference, "subject": case.subject, "body": case.body,
                "status": case.status, "resolution": case.resolution, "created_at": case.created_at,
                "updated_at": case.updated_at, "can_reply": case.status == AWAITING,
                "can_attach": case.status not in (RESOLVED, CLOSED),
                "timeline": timeline(db, CASE, case.id, owner_id=case.employee_id, for_employee=True),
                "documents": document_views(db, owner=(CASE, case.id), include_internal=False)}

    @router.get("/api/v1/complaints/handlers")
    def complaint_handlers(employee: User = Depends(require_user), db: Session = Depends(get_db)):
        """HR staff who may handle complaints, so the employee can say if the
        complaint concerns one of them (names only)."""
        return [{"id": u.id, "name": u.name} for u in db.scalars(
            select(User).where(User.id.in_(holders(db, "complaints"))).order_by(User.name))]

    @router.get("/api/v1/complaints")
    def my_complaints(employee: User = Depends(require_user), db: Session = Depends(get_db)):
        cases = db.scalars(select(Complaint).where(Complaint.employee_id == employee.id).order_by(Complaint.id.desc()))
        return [{"id": c.id, "reference": c.reference, "subject": c.subject, "status": c.status,
                 "created_at": c.created_at, "updated_at": c.updated_at} for c in cases]

    @router.post("/api/v1/complaints", status_code=201, dependencies=[Depends(require_csrf)])
    async def submit(request: Request,
                     subject: Annotated[str, Form(min_length=3, max_length=200)],
                     body: Annotated[str, Form(min_length=10, max_length=5000)],
                     concerns: Annotated[list[int] | None, Form()] = None,
                     files: Annotated[list[UploadFile] | None, File()] = None,
                     employee: User = Depends(require_user), db: Session = Depends(get_db)):
        try:
            from .documents import save_document, store_upload
        except ImportError:  # legacy layout
            from documents import save_document, store_upload
        uploads = [f for f in (files or []) if f is not None and (f.filename or "")]
        if len(uploads) > MAX_FILES:
            raise HTTPException(status_code=422, detail=t("too_many_files", max=MAX_FILES))
        excluded = sorted(set(concerns or []))
        if excluded and set(db.scalars(select(User.id).where(User.id.in_(excluded), User.role == "admin"))) != set(excluded):
            raise HTTPException(status_code=422, detail=t("audience_invalid"))
        checked = [await store_upload(db, upload) for upload in uploads]  # validate all first
        now = _now()
        case = Complaint(employee_id=employee.id, subject=subject.strip(), body=body.strip(), status=SUBMITTED,
                         excluded_user_ids=excluded, created_at=now, updated_at=now)
        db.add(case)
        db.flush()
        case.reference = make_reference("CMP", case.id, now)
        add_event(db, CASE, case.id, employee, "created", to_status=SUBMITTED)
        for name, extension, data in checked:
            document = save_document(db, name=name, extension=extension, data=data, uploader=employee,
                                     description="", internal=False, owner_type=CASE, owner_id=case.id)
            add_event(db, CASE, case.id, employee, "document_added", body=name)
            audit.record(db, "document.uploaded", actor=employee, entity_type="complaint_document",
                         entity_id=document.id, request=request, details={"case_id": case.id})
        audit.record(db, "complaint.created", actor=employee, entity_type=CASE, entity_id=case.id, request=request,
                     details={"reference": case.reference, "files": len(checked), "exclusions": len(excluded)})
        notify_handlers(db, case, "n.complaint.new", "created")
        notify(db, employee.id, "private.complaint.update", t("n.complaint.received", reference=case.reference),
               t("complaint.received_body"), f"/complaints?id={case.id}", dedupe_key=f"complaint:{case.id}:received")
        db.commit()
        return employee_view(db, case)

    @router.get("/api/v1/complaints/{case_id}")
    def my_complaint(case_id: int, employee: User = Depends(require_user), db: Session = Depends(get_db)):
        return employee_view(db, mine(db, case_id, employee))

    @router.post("/api/v1/complaints/{case_id}/reply", dependencies=[Depends(require_csrf)])
    def reply(case_id: int, payload: ReplyIn, request: Request, employee: User = Depends(require_user),
              db: Session = Depends(get_db)):
        mine(db, case_id, employee)
        now = _now()
        result = db.execute(update(Complaint).where(Complaint.id == case_id, Complaint.status == AWAITING)
                            .values(status=UNDER_REVIEW, updated_at=now))
        if not result.rowcount:
            db.rollback()
            raise HTTPException(status_code=409, detail=t("request_no_clarification"))
        case = db.get(Complaint, case_id)
        db.refresh(case)
        event = add_event(db, CASE, case.id, employee, "employee_reply", from_status=AWAITING, to_status=UNDER_REVIEW,
                          body=payload.body)
        notify_handlers(db, case, "n.complaint.clarified", f"event:{event.id}")
        audit.record(db, "complaint.clarified", actor=employee, entity_type=CASE, entity_id=case.id,
                     request=request, details={"reference": case.reference})
        db.commit()
        return employee_view(db, case)

    @router.post("/api/v1/complaints/{case_id}/documents", status_code=201, dependencies=[Depends(require_csrf)])
    async def employee_document(case_id: int, request: Request, file: Annotated[UploadFile, File()],
                                employee: User = Depends(require_user), db: Session = Depends(get_db)):
        case = mine(db, case_id, employee)
        if case.status in (RESOLVED, CLOSED):
            raise HTTPException(status_code=409, detail=t("case_closed"))
        document = await attach_document(db, CASE, case.id, employee, file, internal=False, request=request)
        case.updated_at = _now()
        notify_handlers(db, case, "n.complaint.document_added", f"document:{document.id}")
        db.commit()
        return employee_view(db, case)

    return router
