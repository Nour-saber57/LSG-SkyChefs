"""Medical certificates (الشهادة المرضية).

Health data: only HR accounts with the ``medical`` permission see these
requests and their files; notification texts and email/SMS copies are
generic; audit entries use the ``medical_certificate`` / ``medical_document``
entity types (hidden from HR staff without the permission) and never contain
file names or notes.

HR reviews the certificate (accept, reject with a reason, or ask for
clarification). Nothing is accepted automatically and nothing here affects
leave balances or payroll.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

try:
    from ..database import User
    from ..documents import save_document, store_upload
    from ..hr_requests.models import RequestEvent
    from ..hr_requests.schemas import RequestSubmitted, submitted
    from ..hr_requests.service import acknowledgement
    from ..i18n import t
except ImportError:  # started from inside backend/ (legacy layout)
    from database import User
    from documents import save_document, store_upload
    from hr_requests.models import RequestEvent
    from hr_requests.schemas import RequestSubmitted, submitted
    from hr_requests.service import acknowledgement
    from i18n import t

MAX_FILES = 5


def create_medical_router(get_db, require_user, require_csrf, service) -> APIRouter:
    router = APIRouter(tags=["HR services"])

    @router.post("/api/v1/hr/services/medical-certificate/requests", response_model=RequestSubmitted,
                 status_code=201, dependencies=[Depends(require_csrf)])
    async def medical_certificate(
        http_request: Request,
        files: Annotated[list[UploadFile] | None, File()] = None,
        absence_start: Annotated[date | None, Form()] = None,
        absence_end: Annotated[date | None, Form()] = None,
        notes: Annotated[str, Form(max_length=1000)] = "",
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        uploads = [f for f in (files or []) if f is not None and (f.filename or "")]
        if not uploads:
            raise HTTPException(status_code=422, detail=t("medical_file_required"))
        if len(uploads) > MAX_FILES:
            raise HTTPException(status_code=422, detail=t("too_many_files", max=MAX_FILES))
        if absence_start and absence_end and absence_end < absence_start:
            raise HTTPException(status_code=422, detail=t("date_range_invalid"))
        # Validate every file (type, size, content) before anything is saved.
        checked = [await store_upload(db, upload) for upload in uploads]
        details = {}
        if absence_start:
            details["absence_start"] = absence_start.isoformat()
        if absence_end:
            details["absence_end"] = absence_end.isoformat()

        def attach(entry):
            # Same transaction as the request: no certificate without its file.
            for name, extension, data in checked:
                save_document(db, name=name, extension=extension, data=data, uploader=employee,
                              description="", internal=False, request_id=entry.id)
                db.add(RequestEvent(request_id=entry.id, actor_id=employee.id, kind="document_added",
                                    body=name, internal=False, created_at=entry.created_at))

        entry = service.submit(db, employee, "medical_certificate", notes.strip(), details=details,
                               http_request=http_request, on_created=attach)
        return submitted(entry, acknowledgement(db, entry))

    return router
