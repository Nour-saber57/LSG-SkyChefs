"""Employment contract renewals (تجديد العقود).

Confirmed scope: HR (``contracts`` permission) selects employees, sends them a
renewal notice and follows each case's status.

Proposed extensions implemented with conservative defaults (see
docs/OPEN_QUESTIONS.md): contract end date per case, an expiry view, optional
reminders to HR (``contract_expiry_reminder_days``, empty = off), the
employee's acknowledgement, documents and history.

* The employee's acknowledgement only confirms the notice was seen. It is not
  a signature and not consent to new terms.
* Nothing renews or ends a contract automatically: HR records the outcome
  (renewed / not renewed) after the real decision is taken outside the portal.
* Employees never see cases HR has not sent yet, internal notes or internal
  documents. Final outcomes are shown to the employee as "closed — contact
  HR" so a decision is communicated in person (provisional).
"""

import time
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import Date, ForeignKey, Integer, String, Text, func, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from . import audit, business_calendar
    from .cases import EMPLOYEE_ACCESS, add_event, attach_document, employee_ref, make_reference, timeline
    from .database import Base, Department, User
    from .documents import document_views
    from .exports import csv_response
    from .i18n import t
    from .notifications import notify
    from .permissions import holders
    from .policies import template
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    import business_calendar
    from cases import EMPLOYEE_ACCESS, add_event, attach_document, employee_ref, make_reference, timeline
    from database import Base, Department, User
    from documents import document_views
    from exports import csv_response
    from i18n import t
    from notifications import notify
    from permissions import holders
    from policies import template

CASE = "contract_renewal"

PENDING, NOTIFIED, ACKNOWLEDGED, PROCESSING = "pending", "notified", "acknowledged", "processing"
RENEWED, NOT_RENEWED, CANCELLED = "renewed", "not_renewed", "cancelled"
STATUSES = (PENDING, NOTIFIED, ACKNOWLEDGED, PROCESSING, RENEWED, NOT_RENEWED, CANCELLED)
FINAL = frozenset({RENEWED, NOT_RENEWED, CANCELLED})
# HR transitions (sending the notice and the acknowledgement have their own endpoints).
HR_FLOW = {
    PENDING: {CANCELLED},
    NOTIFIED: {PROCESSING, RENEWED, NOT_RENEWED, CANCELLED},
    ACKNOWLEDGED: {PROCESSING, RENEWED, NOT_RENEWED, CANCELLED},
    PROCESSING: {RENEWED, NOT_RENEWED, CANCELLED},
}


class ContractRenewal(Base):
    __tablename__ = "contract_renewals"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str | None] = mapped_column(String(32), unique=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    contract_end_date: Mapped[date | None] = mapped_column(Date)
    # Optional text added to the notice by HR (shown to the employee).
    message: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[int] = mapped_column(Integer)
    notified_at: Mapped[int | None] = mapped_column(Integer)
    acknowledged_at: Mapped[int | None] = mapped_column(Integer)
    closed_at: Mapped[int | None] = mapped_column(Integer)


def _employee_sees(db: Session, case_id: int, user: User) -> bool:
    case = db.get(ContractRenewal, case_id)
    return bool(case and case.employee_id == user.id and case.notified_at is not None)


EMPLOYEE_ACCESS[CASE] = _employee_sees


def employee_status(case: ContractRenewal) -> str:
    return "closed" if case.status in FINAL else case.status


# ----------------------------------------------------------------------
# Schemas
# ----------------------------------------------------------------------

Message = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


def open_counts(db: Session) -> dict:
    """Dashboard figures: open renewal cases and those ending within 30 days."""
    open_ = ContractRenewal.status.not_in(FINAL)
    return {"open": db.scalar(select(func.count()).select_from(ContractRenewal).where(open_)) or 0,
            "expiring_30": db.scalar(select(func.count()).select_from(ContractRenewal).where(
                open_, ContractRenewal.contract_end_date.is_not(None),
                ContractRenewal.contract_end_date <= business_calendar.today() + timedelta(days=30))) or 0}


class CreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_ids: list[int] = Field(min_length=1, max_length=500)
    contract_end_date: date | None = None
    message: Message = ""
    send_now: bool = False


class UpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contract_end_date: date | None = None
    message: Message | None = None


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to_status: Literal["processing", "renewed", "not_renewed", "cancelled"]
    note: Message = ""


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]


# ----------------------------------------------------------------------
# Service
# ----------------------------------------------------------------------


def _now() -> int:
    return int(time.time())


def send_notice(db: Session, case: ContractRenewal, actor: User, request: Request | None) -> None:
    now = _now()
    first = case.notified_at is None
    body = template(db, "contract.notice", reference=case.reference)
    if case.message:
        body = f"{body}\n{case.message}"
    notify(db, case.employee_id, "contract.notice", t("n.contract_notice.title"), body, f"/contracts?id={case.id}",
           dedupe_key=f"contract:{case.id}:notice:{now}")
    if first:
        add_event(db, CASE, case.id, actor, "status_changed", from_status=case.status, to_status=NOTIFIED)
        case.status, case.notified_at = NOTIFIED, now
    else:
        add_event(db, CASE, case.id, actor, "notice_resent")
    case.updated_at = now
    audit.record(db, "contract.notified" if first else "contract.notice_resent", actor=actor, entity_type=CASE,
                 entity_id=case.id, request=request, details={"reference": case.reference})


def case_summary(db: Session, case: ContractRenewal, today: date) -> dict:
    days_left = (case.contract_end_date - today).days if case.contract_end_date else None
    return {
        "id": case.id, "reference": case.reference, "status": case.status,
        "employee": employee_ref(db, case.employee_id),
        "contract_end_date": case.contract_end_date.isoformat() if case.contract_end_date else None,
        "days_left": days_left, "created_at": case.created_at, "updated_at": case.updated_at,
        "notified_at": case.notified_at, "acknowledged_at": case.acknowledged_at, "closed_at": case.closed_at,
    }


# ----------------------------------------------------------------------
# API
# ----------------------------------------------------------------------


def create_contracts_router(get_db, require_user, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Contract renewals"])

    def case_or_404(db: Session, case_id: int, *, lock: bool = False) -> ContractRenewal:
        if lock:  # serialise concurrent changes to the same case (SQLite too)
            db.execute(update(ContractRenewal).where(ContractRenewal.id == case_id)
                       .values(updated_at=ContractRenewal.updated_at))
        case = db.get(ContractRenewal, case_id)
        if case is None:
            raise HTTPException(status_code=404, detail=t("not_found"))
        return case

    def detail(db: Session, case: ContractRenewal) -> dict:
        return {**case_summary(db, case, business_calendar.today()), "message": case.message,
                "allowed_transitions": sorted(HR_FLOW.get(case.status, set())),
                "can_send": case.status not in FINAL,
                "timeline": timeline(db, CASE, case.id, owner_id=case.employee_id, for_employee=False),
                "documents": document_views(db, owner=(CASE, case.id), include_internal=True)}

    def filtered(status: str | None, q: str | None, expiring: int | None):
        query = select(ContractRenewal).join(User, User.id == ContractRenewal.employee_id)
        if status == "open":
            query = query.where(ContractRenewal.status.not_in(FINAL))
        elif status == "closed":
            query = query.where(ContractRenewal.status.in_(FINAL))
        elif status:
            query = query.where(ContractRenewal.status == status)
        if expiring is not None:
            limit = business_calendar.today() + timedelta(days=expiring)
            query = query.where(ContractRenewal.contract_end_date.is_not(None),
                                ContractRenewal.contract_end_date <= limit,
                                ContractRenewal.status.not_in(FINAL))
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            query = query.where(or_(User.name.ilike(pattern, escape="\\"), User.identity.ilike(pattern.casefold(), escape="\\"),
                                    ContractRenewal.reference.ilike(pattern, escape="\\")))
        return query

    @router.get("/api/v1/admin/contracts")
    def list_cases(admin: User = Depends(require_admin), db: Session = Depends(get_db),
                   status: Annotated[str | None, Query(max_length=20)] = None,
                   q: Annotated[str | None, Query(max_length=100)] = None,
                   expiring: Annotated[int | None, Query(ge=0, le=366)] = None,
                   page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 25):
        query = filtered(status, q, expiring)
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        order = (ContractRenewal.contract_end_date.is_(None), ContractRenewal.contract_end_date, ContractRenewal.id.desc())
        cases = db.scalars(query.order_by(*order).offset((page - 1) * page_size).limit(page_size)).all()
        today = business_calendar.today()
        by_status = dict(db.execute(select(ContractRenewal.status, func.count()).group_by(ContractRenewal.status)).all())
        expiring_counts = {}
        for days in (30, 60, 90):
            expiring_counts[str(days)] = db.scalar(select(func.count()).select_from(ContractRenewal).where(
                ContractRenewal.contract_end_date.is_not(None),
                ContractRenewal.contract_end_date <= today + timedelta(days=days),
                ContractRenewal.status.not_in(FINAL))) or 0
        return {"items": [case_summary(db, c, today) for c in cases], "total": total, "page": page,
                "page_size": page_size, "by_status": by_status, "expiring": expiring_counts}

    @router.get("/api/v1/admin/contracts.csv")
    def export_cases(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db),
                     status: Annotated[str | None, Query(max_length=20)] = None,
                     expiring: Annotated[int | None, Query(ge=0, le=366)] = None):
        cases = db.scalars(filtered(status, None, expiring).order_by(ContractRenewal.id)).all()
        audit.record(db, "contract.exported", actor=admin, entity_type=CASE, request=request,
                     details={"rows": len(cases)})
        db.commit()
        today = business_calendar.today()
        rows = []
        for case in cases:
            s = case_summary(db, case, today)
            rows.append([case.reference, s["employee"]["identity"], s["employee"]["name"], s["employee"]["department"] or "",
                         s["contract_end_date"] or "", t(f"contract.status.{case.status}"),
                         business_calendar.local(case.created_at).strftime("%Y-%m-%d")])
        header = [t("csv.reference"), t("csv.employee_number"), t("csv.name"), t("csv.department"),
                  t("csv.contract_end"), t("csv.status"), t("csv.created_at")]
        return csv_response("contract-renewals.csv", header, rows)

    @router.post("/api/v1/admin/contracts", status_code=201, dependencies=[Depends(require_csrf)])
    def create_cases(payload: CreateIn, request: Request, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
        ids = sorted(set(payload.employee_ids))
        found = set(db.scalars(select(User.id).where(User.id.in_(ids), User.role == "user", User.active.is_(True))))
        if found != set(ids):
            raise HTTPException(status_code=422, detail=t("audience_invalid"))
        busy = set(db.scalars(select(ContractRenewal.employee_id).where(
            ContractRenewal.employee_id.in_(ids), ContractRenewal.status.not_in(FINAL))))
        created, now = [], _now()
        for uid in ids:
            if uid in busy:
                continue  # one open renewal case per employee
            case = ContractRenewal(employee_id=uid, status=PENDING, contract_end_date=payload.contract_end_date,
                                   message=payload.message, created_by=admin.id, created_at=now, updated_at=now)
            db.add(case)
            db.flush()
            case.reference = make_reference("CNR", case.id, now)
            add_event(db, CASE, case.id, admin, "created", to_status=PENDING)
            audit.record(db, "contract.created", actor=admin, entity_type=CASE, entity_id=case.id, request=request,
                         details={"reference": case.reference})
            if payload.send_now:
                send_notice(db, case, admin, request)
            created.append(case)
        db.commit()
        today = business_calendar.today()
        return {"created": [case_summary(db, c, today) for c in created],
                "skipped": [employee_ref(db, uid) for uid in ids if uid in busy]}

    @router.get("/api/v1/admin/contracts/{case_id}")
    def get_case(case_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        return detail(db, case_or_404(db, case_id))

    @router.patch("/api/v1/admin/contracts/{case_id}", dependencies=[Depends(require_csrf)])
    def update_case(case_id: int, payload: UpdateIn, request: Request, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
        case = case_or_404(db, case_id, lock=True)
        if case.status in FINAL:
            raise HTTPException(status_code=409, detail=t("case_closed"))
        changes = {}
        if "contract_end_date" in payload.model_fields_set and payload.contract_end_date != case.contract_end_date:
            changes["contract_end_date"] = [str(case.contract_end_date or ""), str(payload.contract_end_date or "")]
            case.contract_end_date = payload.contract_end_date
        if payload.message is not None and payload.message != case.message:
            changes["message"] = True
            case.message = payload.message
        if changes:
            case.updated_at = _now()
            add_event(db, CASE, case.id, admin, "updated", internal=True)
            audit.record(db, "contract.updated", actor=admin, entity_type=CASE, entity_id=case.id, request=request,
                         details={"reference": case.reference, "changes": changes})
            db.commit()
        return detail(db, case)

    @router.post("/api/v1/admin/contracts/{case_id}/notify", dependencies=[Depends(require_csrf)])
    def notify_case(case_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        case = case_or_404(db, case_id, lock=True)
        if case.status in FINAL:
            raise HTTPException(status_code=409, detail=t("case_closed"))
        send_notice(db, case, admin, request)
        db.commit()
        return detail(db, case)

    @router.post("/api/v1/admin/contracts/{case_id}/status", dependencies=[Depends(require_csrf)])
    def change_status(case_id: int, payload: StatusIn, request: Request, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
        case = case_or_404(db, case_id, lock=True)
        if payload.to_status not in HR_FLOW.get(case.status, set()):
            raise HTTPException(status_code=409, detail=t("case_transition"))
        now = _now()
        add_event(db, CASE, case.id, admin, "status_changed", from_status=case.status, to_status=payload.to_status,
                  body=payload.note or None, internal=True)
        before, case.status, case.updated_at = case.status, payload.to_status, now
        if case.status in FINAL:
            case.closed_at = now
            if case.notified_at is not None:
                # The outcome itself is discussed in person; the portal only says the case closed.
                notify(db, case.employee_id, "contract.closed", t("n.contract_closed.title"), "",
                       f"/contracts?id={case.id}", dedupe_key=f"contract:{case.id}:closed")
        audit.record(db, "contract.status_changed", actor=admin, entity_type=CASE, entity_id=case.id, request=request,
                     details={"reference": case.reference, "from": before, "to": case.status})
        db.commit()
        return detail(db, case)

    @router.post("/api/v1/admin/contracts/{case_id}/notes", dependencies=[Depends(require_csrf)])
    def add_note(case_id: int, payload: NoteIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        case = case_or_404(db, case_id)
        add_event(db, CASE, case.id, admin, "note", body=payload.body, internal=True)
        case.updated_at = _now()
        db.commit()
        return detail(db, case)

    @router.post("/api/v1/admin/contracts/{case_id}/documents", status_code=201, dependencies=[Depends(require_csrf)])
    async def add_document(case_id: int, request: Request, file: Annotated[UploadFile, File()],
                           internal: Annotated[bool, Form()] = True,
                           admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        case = case_or_404(db, case_id)
        await attach_document(db, CASE, case.id, admin, file, internal=internal, request=request)
        if not internal and case.notified_at is not None:
            notify(db, case.employee_id, "contract.document", t("n.contract_document.title"), "",
                   f"/contracts?id={case.id}", dedupe_key=f"contract:{case.id}:document:{_now()}")
        case.updated_at = _now()
        db.commit()
        return detail(db, case)

    # ---------------- Employees ----------------

    def employee_case(db: Session, case: ContractRenewal) -> dict:
        return {"id": case.id, "reference": case.reference, "status": employee_status(case),
                "contract_end_date": case.contract_end_date.isoformat() if case.contract_end_date else None,
                "notice": template(db, "contract.notice", reference=case.reference), "message": case.message,
                "notified_at": case.notified_at, "acknowledged_at": case.acknowledged_at,
                "can_acknowledge": case.status == NOTIFIED,
                "timeline": timeline(db, CASE, case.id, owner_id=case.employee_id, for_employee=True),
                "documents": document_views(db, owner=(CASE, case.id), include_internal=False)}

    def my_case(db: Session, case_id: int, employee: User) -> ContractRenewal:
        case = db.get(ContractRenewal, case_id)
        if case is None or not _employee_sees(db, case_id, employee):
            raise HTTPException(status_code=404, detail=t("not_found"))
        return case

    @router.get("/api/v1/contracts")
    def my_cases(employee: User = Depends(require_user), db: Session = Depends(get_db)):
        cases = db.scalars(select(ContractRenewal).where(ContractRenewal.employee_id == employee.id,
                                                         ContractRenewal.notified_at.is_not(None))
                           .order_by(ContractRenewal.id.desc())).all()
        return [employee_case(db, c) for c in cases]

    @router.get("/api/v1/contracts/{case_id}")
    def my_case_detail(case_id: int, employee: User = Depends(require_user), db: Session = Depends(get_db)):
        return employee_case(db, my_case(db, case_id, employee))

    @router.post("/api/v1/contracts/{case_id}/acknowledge", dependencies=[Depends(require_csrf)])
    def acknowledge(case_id: int, request: Request, employee: User = Depends(require_user),
                    db: Session = Depends(get_db)):
        my_case(db, case_id, employee)
        now = _now()
        # Conditional update: a double click acknowledges once.
        result = db.execute(update(ContractRenewal).where(ContractRenewal.id == case_id,
                                                          ContractRenewal.status == NOTIFIED)
                            .values(status=ACKNOWLEDGED, acknowledged_at=now, updated_at=now))
        if not result.rowcount:
            db.rollback()
            raise HTTPException(status_code=409, detail=t("case_transition"))
        case = db.get(ContractRenewal, case_id)
        db.refresh(case)
        add_event(db, CASE, case.id, employee, "acknowledged", from_status=NOTIFIED, to_status=ACKNOWLEDGED)
        audit.record(db, "contract.acknowledged", actor=employee, entity_type=CASE, entity_id=case.id,
                     request=request, details={"reference": case.reference})
        for uid in holders(db, "contracts"):
            notify(db, uid, "contract.acknowledged", t("n.contract_ack.title", reference=case.reference, name=employee.name),
                   "", f"/admin/contracts?id={case.id}", dedupe_key=f"contract:{case.id}:ack:{uid}")
        db.commit()
        return employee_case(db, case)

    return router
