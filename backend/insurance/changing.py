from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from ..database import Base, User
    from ..hr_requests.schemas import RequestSubmitted, submitted
except ImportError:  # started from inside backend/ (legacy layout)
    from database import Base, User
    from hr_requests.schemas import RequestSubmitted, submitted


class InsuranceChangeRequest(Base):
    """Original insurance-change storage, kept read-only after migration 0002."""

    __tablename__ = "insurance_change_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[int] = mapped_column(Integer)


class InsuranceChangeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Previously the request carried no information at all, which left HR
    # nothing to act on. The employee now describes the change.
    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=3000),
    ]


def create_insurance_change_router(get_db, require_user, require_csrf, service) -> APIRouter:
    router = APIRouter(tags=["HR services"])

    @router.post(
        "/api/v1/hr/services/insurance/changes",
        response_model=RequestSubmitted,
        status_code=201,
        dependencies=[Depends(require_csrf)],
    )
    def create_insurance_change_request(
        payload: InsuranceChangeCreate,
        http_request: Request,
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        entry = service.submit(
            db, employee, "insurance_change", payload.message, http_request=http_request
        )
        return submitted(entry, "Your insurance change request has been submitted.")

    return router
