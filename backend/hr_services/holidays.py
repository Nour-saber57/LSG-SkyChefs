from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import Date, ForeignKey, Integer, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from ..database import Base, User
    from ..hr_requests import workflow
    from ..hr_requests.models import HRRequest
    from ..hr_requests.schemas import RequestSubmitted, submitted
except ImportError:  # started from inside backend/ (legacy layout)
    from database import Base, User
    from hr_requests import workflow
    from hr_requests.models import HRRequest
    from hr_requests.schemas import RequestSubmitted, submitted

MAX_HOLIDAY_DAYS = 366

# A new holiday may not overlap one that is waiting for HR or already granted.
BLOCKING_STATUSES = (workflow.PENDING, workflow.UNDER_REVIEW, workflow.APPROVED, workflow.COMPLETED)


class HolidayRequest(Base):
    """Original holiday storage, kept read-only after migration 0002."""

    __tablename__ = "holiday_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[int] = mapped_column(Integer)


class HolidayRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    reason: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=3000),
    ]

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.end_date < self.start_date:
            raise ValueError("The end date must be on or after the start date.")
        if (self.end_date - self.start_date).days + 1 > MAX_HOLIDAY_DAYS:
            raise ValueError("A holiday request cannot be longer than one year.")
        return self


def find_overlap(db: Session, employee_id: int, start: date, end: date) -> HRRequest | None:
    candidates = db.scalars(
        select(HRRequest).where(
            HRRequest.employee_id == employee_id,
            HRRequest.category == "holiday",
            HRRequest.status.in_(BLOCKING_STATUSES),
        )
    )
    for entry in candidates:
        try:
            other_start = date.fromisoformat(entry.details["start_date"])
            other_end = date.fromisoformat(entry.details["end_date"])
        except (KeyError, TypeError, ValueError):
            continue
        if other_start <= end and start <= other_end:
            return entry
    return None


def create_holidays_router(get_db, require_user, require_csrf, service) -> APIRouter:
    router = APIRouter(tags=["HR services"])

    @router.post(
        "/api/v1/hr/services/holidays/requests",
        response_model=RequestSubmitted,
        status_code=201,
        dependencies=[Depends(require_csrf)],
    )
    def create_holiday_request(
        payload: HolidayRequestCreate,
        http_request: Request,
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        overlap = find_overlap(db, employee.id, payload.start_date, payload.end_date)
        if overlap:
            raise HTTPException(
                status_code=409,
                detail=f"These dates overlap your holiday request {overlap.reference}.",
            )
        days = (payload.end_date - payload.start_date).days + 1
        entry = service.submit(
            db,
            employee,
            "holiday",
            payload.reason,
            details={
                "start_date": payload.start_date.isoformat(),
                "end_date": payload.end_date.isoformat(),
                "calendar_days": days,
            },
            subject=f"Holiday {payload.start_date.isoformat()} to {payload.end_date.isoformat()} ({days} day{'s' if days != 1 else ''})",
            http_request=http_request,
        )
        return submitted(entry, "Your holiday request was sent to HR.")

    return router
