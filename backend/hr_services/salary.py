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


class HRMessage(Base):
    """Original salary / HR letter storage.

    Read-only since the request lifecycle was introduced: existing rows were
    copied into ``hr_requests`` by migration 0002 and are kept for reference.
    """

    __tablename__ = "hr_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    service: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[int] = mapped_column(Integer)


class SalaryMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=3000),
    ]


def create_salary_router(get_db, require_user, require_csrf, service) -> APIRouter:
    router = APIRouter(tags=["HR services"])

    @router.post(
        "/api/v1/hr/services/salary/messages",
        response_model=RequestSubmitted,
        status_code=201,
        dependencies=[Depends(require_csrf)],
    )
    def send_salary_message(
        payload: SalaryMessageCreate,
        http_request: Request,
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        entry = service.submit(
            db, employee, "salary", payload.message, http_request=http_request
        )
        return submitted(entry, "Your salary inquiry was sent to HR.")

    return router
