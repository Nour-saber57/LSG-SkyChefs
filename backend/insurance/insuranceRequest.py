from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from ..database import Base, User
    from ..hr_requests.schemas import RequestSubmitted, submitted
except ImportError:  # started from inside backend/ (legacy layout)
    from database import Base, User
    from hr_requests.schemas import RequestSubmitted, submitted


class InsuranceRequest(Base):
    """Original insurance storage, kept read-only after migration 0002."""

    __tablename__ = "insurance_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    employee_code: Mapped[str] = mapped_column(String(50))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[int] = mapped_column(Integer)


class InsuranceRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Kept for compatibility with the existing form. It is stored as
    # "provided by the employee": the request is always tied to the signed-in
    # account, which is the verified identity HR should rely on.
    employee_code: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, max_length=50),
    ] = None
    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=3000),
    ]


def create_insurance_router(get_db, require_user, require_csrf, service) -> APIRouter:
    router = APIRouter(tags=["HR services"])

    @router.post(
        "/api/v1/hr/services/insurance/requests",
        response_model=RequestSubmitted,
        status_code=201,
        dependencies=[Depends(require_csrf)],
    )
    def create_insurance_request(
        payload: InsuranceRequestCreate,
        http_request: Request,
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        details = {"account_identity": employee.identity}
        if payload.employee_code:
            details["employee_code_provided"] = payload.employee_code
        entry = service.submit(
            db, employee, "insurance", payload.message, details=details, http_request=http_request
        )
        return submitted(entry, "Your insurance request has been submitted.")

    return router
