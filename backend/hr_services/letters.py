"""Document services the employee collects at the HR office:
salary certificate (مفردات المرتب), embassy letter, social insurance letter
and job title change letter.

All four are ordinary HR requests (``hr_requests/workflow.py``), so the
timeline, deadlines, audit log, notifications and HR inbox are shared. This
module only validates what each service asks the employee for.

Nothing here changes employee data: a job title letter is a request for a
letter, it never edits ``users.job_title``. HR marks a document ready by hand;
nothing becomes ready automatically.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.orm import Session

try:
    from .. import business_calendar
    from ..database import User
    from ..hr_requests.schemas import RequestSubmitted, submitted
    from ..hr_requests.service import acknowledgement
    from ..i18n import t
except ImportError:  # started from inside backend/ (legacy layout)
    import business_calendar
    from database import User
    from hr_requests.schemas import RequestSubmitted, submitted
    from hr_requests.service import acknowledgement
    from i18n import t

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class SalaryCertificateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Optional: what the certificate is for (bank, visa...). Not required by HR.
    purpose: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class EmbassyLetterCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    embassy: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)]
    appointment_date: date
    appointment_time: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
    purpose: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    message: Text = ""


class InsuranceLetterCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # No employee number field: it is taken from the signed-in account.
    message: Text = ""


class JobTitleLetterCreate(BaseModel):
    # A one-click request: nothing to fill in.
    model_config = ConfigDict(extra="forbid")


def create_letters_router(get_db, require_user, require_csrf, service) -> APIRouter:
    router = APIRouter(tags=["HR services"])

    def done(db: Session, entry) -> RequestSubmitted:
        return submitted(entry, acknowledgement(db, entry))

    @router.post("/api/v1/hr/services/salary-certificate/requests", response_model=RequestSubmitted,
                 status_code=201, dependencies=[Depends(require_csrf)])
    def salary_certificate(payload: SalaryCertificateCreate, http_request: Request,
                           employee: User = Depends(require_user), db: Session = Depends(get_db)):
        details = {"purpose": payload.purpose} if payload.purpose else {}
        # The purpose is kept as a detail only (shown once, labelled).
        entry = service.submit(db, employee, "salary_certificate", "", details=details,
                               http_request=http_request)
        return done(db, entry)

    @router.post("/api/v1/hr/services/embassy-letter/requests", response_model=RequestSubmitted,
                 status_code=201, dependencies=[Depends(require_csrf)])
    def embassy_letter(payload: EmbassyLetterCreate, http_request: Request,
                       employee: User = Depends(require_user), db: Session = Depends(get_db)):
        if payload.appointment_date < business_calendar.today():
            raise HTTPException(status_code=422, detail=t("appointment_past"))
        details = {
            "embassy": payload.embassy,
            "appointment_date": payload.appointment_date.isoformat(),
            "appointment_time": payload.appointment_time,
        }
        if payload.purpose:
            details["purpose"] = payload.purpose
        # Supporting documents are uploaded to the request right after
        # (POST /api/v1/requests/{id}/documents), like every other request.
        entry = service.submit(db, employee, "embassy_letter", payload.message, details=details,
                               subject=f"{t('category.embassy_letter')} — {payload.embassy}",
                               http_request=http_request)
        return done(db, entry)

    @router.post("/api/v1/hr/services/insurance-letter/requests", response_model=RequestSubmitted,
                 status_code=201, dependencies=[Depends(require_csrf)])
    def insurance_letter(payload: InsuranceLetterCreate, http_request: Request,
                         employee: User = Depends(require_user), db: Session = Depends(get_db)):
        # The employee number is the verified login identity, never a typed value.
        details = {"employee_number": employee.identity.upper()}
        entry = service.submit(db, employee, "insurance_letter", payload.message, details=details,
                               http_request=http_request)
        return done(db, entry)

    @router.post("/api/v1/hr/services/job-title-letter/requests", response_model=RequestSubmitted,
                 status_code=201, dependencies=[Depends(require_csrf)])
    def job_title_letter(http_request: Request, payload: JobTitleLetterCreate | None = None,
                         employee: User = Depends(require_user), db: Session = Depends(get_db)):
        # Snapshot of the title on record when asked; the account is not changed.
        details = {"employee_number": employee.identity.upper(), "job_title_on_record": employee.job_title or ""}
        entry = service.submit(db, employee, "job_title_letter", "", details=details, http_request=http_request)
        return done(db, entry)

    return router
