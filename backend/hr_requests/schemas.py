from datetime import datetime, timezone

from pydantic import BaseModel

from .models import HRRequest


class RequestSubmitted(BaseModel):
    """Returned by every HR service when an employee submits a request."""

    id: int
    reference: str
    service: str
    status: str
    created_at: datetime
    confirmation: str
    track_url: str


def submitted(entry: HRRequest, confirmation: str) -> RequestSubmitted:
    return RequestSubmitted(
        id=entry.id,
        reference=entry.reference,
        service=entry.category,
        status=entry.status,
        created_at=datetime.fromtimestamp(entry.created_at, tz=timezone.utc),
        confirmation=f"{confirmation} Your reference is {entry.reference}.",
        track_url=f"/requests?id={entry.id}",
    )
