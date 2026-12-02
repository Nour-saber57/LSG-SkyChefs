from datetime import datetime, timezone

from pydantic import BaseModel

from .models import HRRequest

try:
    from ..i18n import t
except ImportError:  # started from inside backend/ (legacy layout)
    from i18n import t


class RequestSubmitted(BaseModel):
    """Returned by every HR service when an employee submits a request."""

    id: int
    reference: str
    service: str
    status: str
    created_at: datetime
    confirmation: str
    track_url: str


def submitted(entry: HRRequest, confirmation: str | None = None) -> RequestSubmitted:
    confirmation = confirmation or t(f"submitted.{entry.category}")
    return RequestSubmitted(
        id=entry.id,
        reference=entry.reference,
        service=entry.category,
        status=entry.status,
        created_at=datetime.fromtimestamp(entry.created_at, tz=timezone.utc),
        confirmation=f"{confirmation} {t('submitted.reference', reference=entry.reference)}",
        track_url=f"/requests?id={entry.id}",
    )
