"""Disciplinary notices (الإشعارات التأديبية).

Only HR accounts holding the sensitive ``disciplinary`` permission can reach
anything here. The portal is a delivery and tracking tool, not a decision
engine: it never decides, calculates or applies a penalty.

Flow: HR selects an employee and creates a record (internal reference,
optional internal notes and documents) -> sends the fixed private notice
"يرجى التوجه إلى قسم الموارد البشرية لاستلام المستند الخاص بك." -> the
employee may confirm they saw it (if ``disciplinary_acknowledgement_enabled``)
-> HR records that the employee collected the document in person.

What the employee sees: the reference, the fixed notice text and dates. Never
the internal reference, notes or documents (the paper is handed over at HR).
Notifications use ``private.`` kinds (generic email/SMS text); audit entries
use the ``disciplinary_notice`` entity type and carry no content.
"""

import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import ForeignKey, Integer, String, Text, func, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from . import audit
    from .cases import EMPLOYEE_ACCESS, add_event, attach_document, employee_ref, make_reference, timeline
    from .database import Base, User
    from .documents import document_views
    from .i18n import t
    from .notifications import notify
    from .permissions import holders
    from .policies import get_policies, template
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from cases import EMPLOYEE_ACCESS, add_event, attach_document, employee_ref, make_reference, timeline
    from database import Base, User
    from documents import document_views
    from i18n import t
    from notifications import notify
    from permissions import holders
    from policies import get_policies, template

CASE = "disciplinary_notice"
DRAFT, NOTIFIED, ACKNOWLEDGED, COLLECTED, CANCELLED = "draft", "notified", "acknowledged", "collected", "cancelled"
FINAL = frozenset({COLLECTED, CANCELLED})


class DisciplinaryNotice(Base):
    __tablename__ = "disciplinary_notices"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str | None] = mapped_column(String(32), unique=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # HR's own file number (e.g. of the paper memo). Never shown to the employee.
    internal_reference: Mapped[str] = mapped_column(String(100), default="")
    internal_notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[int] = mapped_column(Integer)
    notified_at: Mapped[int | None] = mapped_column(Integer)
    acknowledged_at: Mapped[int | None] = mapped_column(Integer)
    collected_at: Mapped[int | None] = mapped_column(Integer)
    collected_recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[int | None] = mapped_column(Integer)


def _employee_sees(db: Session, case_id: int, user: User) -> bool:
    # Employees never download disciplinary documents (all are internal), but
    # the check keeps documents.can_download consistent.
    case = db.get(DisciplinaryNotice, case_id)
    return bool(case and case.employee_id == user.id and case.notified_at is not None)


EMPLOYEE_ACCESS[CASE] = _employee_sees

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)]


def open_counts(db: Session) -> dict:
    """Dashboard figures: notices not yet collected or cancelled."""
    by_status = dict(db.execute(select(DisciplinaryNotice.status, func.count())
                                .where(DisciplinaryNotice.status.not_in(FINAL)).group_by(DisciplinaryNotice.status)).all())
    return {"open": sum(by_status.values()), "draft": by_status.get(DRAFT, 0)}


class CreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_id: int
    internal_reference: Short = ""
    internal_notes: Notes = ""
    send_now: bool = False


class UpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    internal_reference: Short | None = None
    internal_notes: Notes | None = None


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["notify", "collected", "cancel"]
    note: Notes = ""


def _now() -> int:
    return int(time.time())


def create_disciplinary_router(get_db, require_user, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Disciplinary notices"])

    def case_or_404(db: Session, case_id: int, *, lock: bool = False) -> DisciplinaryNotice:
        if lock:
            db.execute(update(DisciplinaryNotice).where(DisciplinaryNotice.id == case_id)
                       .values(updated_at=DisciplinaryNotice.updated_at))
        case = db.get(DisciplinaryNotice, case_id)
        if case is None:
            raise HTTPException(status_code=404, detail=t("not_found"))
        return case

    def summary(db: Session, case: DisciplinaryNotice) -> dict:
        return {"id": case.id, "reference": case.reference, "status": case.status,
                "employee": employee_ref(db, case.employee_id), "internal_reference": case.internal_reference,
                "created_at": case.created_at, "updated_at": case.updated_at, "notified_at": case.notified_at,
                "acknowledged_at": case.acknowledged_at, "collected_at": case.collected_at,
                "cancelled_at": case.cancelled_at}

    def actions_for(case: DisciplinaryNotice) -> list[str]:
        if case.status == DRAFT:
            return ["notify", "cancel"]
        if case.status in (NOTIFIED, ACKNOWLEDGED):
            return ["notify", "collected", "cancel"]
        return []

    def detail(db: Session, case: DisciplinaryNotice) -> dict:
        recorder = db.get(User, case.collected_recorded_by) if case.collected_recorded_by else None
        return {**summary(db, case), "internal_notes": case.internal_notes, "actions": actions_for(case),
                "collected_recorded_by": recorder.name if recorder else None,
                "notice": template(db, "disciplinary.notice", reference=case.reference),
                "timeline": timeline(db, CASE, case.id, owner_id=case.employee_id, for_employee=False),
                "documents": document_views(db, owner=(CASE, case.id), include_internal=True)}

    def send(db: Session, case: DisciplinaryNotice, actor: User, request: Request) -> None:
        now = _now()
        first = case.notified_at is None
        # Fixed, content-free text: the matter itself is discussed in person.
        notify(db, case.employee_id, "private.disciplinary.notice", t("n.disciplinary.title"),
               template(db, "disciplinary.notice", reference=case.reference), f"/notices?id={case.id}",
               dedupe_key=f"disciplinary:{case.id}:notice:{now}")
        if first:
            add_event(db, CASE, case.id, actor, "status_changed", from_status=case.status, to_status=NOTIFIED)
            case.status, case.notified_at = NOTIFIED, now
        else:
            add_event(db, CASE, case.id, actor, "notice_resent")
        case.updated_at = now
        audit.record(db, "disciplinary.notified" if first else "disciplinary.notice_resent", actor=actor,
                     entity_type=CASE, entity_id=case.id, request=request, details={"reference": case.reference})

    @router.get("/api/v1/admin/disciplinary")
    def list_cases(admin: User = Depends(require_admin), db: Session = Depends(get_db),
                   status: Annotated[str | None, Query(max_length=20)] = None,
                   q: Annotated[str | None, Query(max_length=100)] = None,
                   page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 25):
        query = select(DisciplinaryNotice).join(User, User.id == DisciplinaryNotice.employee_id)
        if status == "open":
            query = query.where(DisciplinaryNotice.status.not_in(FINAL))
        elif status:
            query = query.where(DisciplinaryNotice.status == status)
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            query = query.where(or_(User.name.ilike(pattern, escape="\\"), User.identity.ilike(pattern.casefold(), escape="\\"),
                                    DisciplinaryNotice.reference.ilike(pattern, escape="\\"),
                                    DisciplinaryNotice.internal_reference.ilike(pattern, escape="\\")))
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        cases = db.scalars(query.order_by(DisciplinaryNotice.id.desc()).offset((page - 1) * page_size).limit(page_size))
        by_status = dict(db.execute(select(DisciplinaryNotice.status, func.count())
                                    .group_by(DisciplinaryNotice.status)).all())
        return {"items": [summary(db, c) for c in cases], "total": total, "page": page, "page_size": page_size,
                "by_status": by_status}

    @router.post("/api/v1/admin/disciplinary", status_code=201, dependencies=[Depends(require_csrf)])
    def create_case(payload: CreateIn, request: Request, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
        employee = db.get(User, payload.employee_id)
        if employee is None or employee.role != "user" or not employee.active:
            raise HTTPException(status_code=422, detail=t("audience_invalid"))
        now = _now()
        case = DisciplinaryNotice(employee_id=employee.id, internal_reference=payload.internal_reference,
                                  internal_notes=payload.internal_notes, status=DRAFT, created_by=admin.id,
                                  created_at=now, updated_at=now)
        db.add(case)
        db.flush()
        case.reference = make_reference("DSC", case.id, now)
        add_event(db, CASE, case.id, admin, "created", to_status=DRAFT, internal=True)
        audit.record(db, "disciplinary.created", actor=admin, entity_type=CASE, entity_id=case.id, request=request,
                     details={"reference": case.reference})
        if payload.send_now:
            send(db, case, admin, request)
        db.commit()
        return detail(db, case)

    @router.get("/api/v1/admin/disciplinary/{case_id}")
    def get_case(case_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        case = case_or_404(db, case_id)
        # Opening a disciplinary record is itself logged.
        audit.record(db, "disciplinary.viewed", actor=admin, entity_type=CASE, entity_id=case.id, request=request)
        db.commit()
        return detail(db, case)

    @router.patch("/api/v1/admin/disciplinary/{case_id}", dependencies=[Depends(require_csrf)])
    def update_case(case_id: int, payload: UpdateIn, request: Request, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
        case = case_or_404(db, case_id, lock=True)
        changed = []
        for field in ("internal_reference", "internal_notes"):
            value = getattr(payload, field)
            if value is not None and value != getattr(case, field):
                setattr(case, field, value)
                changed.append(field)
        if changed:
            case.updated_at = _now()
            add_event(db, CASE, case.id, admin, "updated", internal=True)
            audit.record(db, "disciplinary.updated", actor=admin, entity_type=CASE, entity_id=case.id,
                         request=request, details={"reference": case.reference, "fields": changed})
            db.commit()
        return detail(db, case)

    @router.post("/api/v1/admin/disciplinary/{case_id}/actions", dependencies=[Depends(require_csrf)])
    def act(case_id: int, payload: ActionIn, request: Request, admin: User = Depends(require_admin),
            db: Session = Depends(get_db)):
        case = case_or_404(db, case_id, lock=True)
        if payload.action not in actions_for(case):
            raise HTTPException(status_code=409, detail=t("case_transition"))
        now = _now()
        if payload.action == "notify":
            send(db, case, admin, request)
        else:
            to = COLLECTED if payload.action == "collected" else CANCELLED
            add_event(db, CASE, case.id, admin, "status_changed", from_status=case.status, to_status=to,
                      body=payload.note or None, internal=True)
            case.status, case.updated_at = to, now
            if to == COLLECTED:
                case.collected_at, case.collected_recorded_by = now, admin.id
            else:
                case.cancelled_at = now
            audit.record(db, f"disciplinary.{payload.action}", actor=admin, entity_type=CASE, entity_id=case.id,
                         request=request, details={"reference": case.reference})
        db.commit()
        return detail(db, case)

    @router.post("/api/v1/admin/disciplinary/{case_id}/documents", status_code=201, dependencies=[Depends(require_csrf)])
    async def add_document(case_id: int, request: Request, file: Annotated[UploadFile, File()],
                           admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        case = case_or_404(db, case_id)
        # Always internal: the employee receives the paper at the HR office.
        await attach_document(db, CASE, case.id, admin, file, internal=True, request=request)
        case.updated_at = _now()
        db.commit()
        return detail(db, case)

    # ---------------- Employees ----------------

    def employee_view(db: Session, case: DisciplinaryNotice) -> dict:
        enabled = get_policies(db).disciplinary_acknowledgement_enabled
        return {"id": case.id, "reference": case.reference,
                "status": case.status if case.status != DRAFT else NOTIFIED,
                "notice": template(db, "disciplinary.notice", reference=case.reference),
                "notified_at": case.notified_at, "acknowledged_at": case.acknowledged_at,
                "collected_at": case.collected_at,
                "can_acknowledge": enabled and case.status == NOTIFIED}

    @router.get("/api/v1/notices")
    def my_notices(employee: User = Depends(require_user), db: Session = Depends(get_db)):
        cases = db.scalars(select(DisciplinaryNotice).where(
            DisciplinaryNotice.employee_id == employee.id, DisciplinaryNotice.notified_at.is_not(None),
            DisciplinaryNotice.status != CANCELLED).order_by(DisciplinaryNotice.id.desc())).all()
        return [employee_view(db, c) for c in cases]

    @router.post("/api/v1/notices/{case_id}/acknowledge", dependencies=[Depends(require_csrf)])
    def acknowledge(case_id: int, request: Request, employee: User = Depends(require_user),
                    db: Session = Depends(get_db)):
        case = db.get(DisciplinaryNotice, case_id)
        if case is None or case.employee_id != employee.id or case.notified_at is None or case.status == CANCELLED:
            raise HTTPException(status_code=404, detail=t("not_found"))
        if not get_policies(db).disciplinary_acknowledgement_enabled:
            raise HTTPException(status_code=409, detail=t("case_transition"))
        now = _now()
        result = db.execute(update(DisciplinaryNotice).where(DisciplinaryNotice.id == case_id,
                                                             DisciplinaryNotice.status == NOTIFIED)
                            .values(status=ACKNOWLEDGED, acknowledged_at=now, updated_at=now))
        if not result.rowcount:
            db.rollback()
            raise HTTPException(status_code=409, detail=t("case_transition"))
        db.refresh(case)
        add_event(db, CASE, case.id, employee, "acknowledged", from_status=NOTIFIED, to_status=ACKNOWLEDGED)
        audit.record(db, "disciplinary.acknowledged", actor=employee, entity_type=CASE, entity_id=case.id,
                     request=request, details={"reference": case.reference})
        for uid in holders(db, "disciplinary"):
            notify(db, uid, "private.disciplinary.acknowledged", t("n.disciplinary_ack.title", reference=case.reference),
                   "", f"/admin/disciplinary?id={case.id}", dedupe_key=f"disciplinary:{case.id}:ack:{uid}")
        db.commit()
        return employee_view(db, case)

    return router
