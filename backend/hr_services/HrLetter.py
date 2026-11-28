from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.orm import Session

try:
    from ..database import User
    from ..hr_requests.schemas import RequestSubmitted, submitted
except ImportError:  # started from inside backend/ (legacy layout)
    from database import User
    from hr_requests.schemas import RequestSubmitted, submitted


class HRLetterRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=3000),
    ]


def create_hr_letter_router(get_db, require_user, require_csrf, service) -> APIRouter:
    router = APIRouter(tags=["HR services"])

    @router.post(
        "/api/v1/hr/services/hr-letter/requests",
        response_model=RequestSubmitted,
        status_code=201,
        dependencies=[Depends(require_csrf)],
    )
    def create_hr_letter_request(
        payload: HRLetterRequestCreate,
        http_request: Request,
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        # Letter types and templates are not modelled yet (pending the
        # company's list of letters); the employee describes the letter.
        entry = service.submit(
            db, employee, "hr_letter", payload.message, http_request=http_request
        )
        return submitted(entry, "Your HR letter request was sent to HR.")

    return router
