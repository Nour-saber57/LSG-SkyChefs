"""Secure document attachments for HR requests and courses.

* Only file types the server can verify are accepted (PDF, Word, images);
  the extension must match the file's actual content.
* Files are stored under random names outside the web root and are only
  served through an authorization check, always as downloads.
* Employees can only reach documents of their own requests (not HR-internal
  ones) or of courses assigned to them.
* Removal is a soft delete; the file and its history are kept.
"""

import hashlib
import io
import os
import re
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import Boolean, ForeignKey, Integer, LargeBinary, String, func, or_, select
from sqlalchemy.orm import Mapped, Session, aliased, mapped_column

try:
    from . import audit
    from .config import BACKEND_DIR
    from .database import Base, User
    from .hr_requests import workflow
    from .hr_requests.models import HRRequest, RequestEvent
    from .i18n import t
    from .notifications import notify
    from .permissions import effective_permissions
    from .policies import get_policies
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from config import BACKEND_DIR
    from database import Base, User
    from hr_requests import workflow
    from hr_requests.models import HRRequest, RequestEvent
    from i18n import t
    from notifications import notify
    from permissions import effective_permissions
    from policies import get_policies

DOCUMENTS_DIR = Path(os.environ.get("DOCUMENTS_DIR", str(BACKEND_DIR / "uploads" / "documents"))).resolve()

# Set from the application settings at start-up (see configure()).
STORAGE = "filesystem"
UPLOAD_CAP_MB = 0.0


def configure(settings) -> None:
    global STORAGE, UPLOAD_CAP_MB
    STORAGE = settings.file_storage
    UPLOAD_CAP_MB = settings.upload_cap_mb


def upload_limit_mb(policy_mb: float) -> float:
    return min(policy_mb, UPLOAD_CAP_MB) if UPLOAD_CAP_MB else policy_mb


CONTENT_TYPES = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("hr_requests.id"), index=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"), index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(80), unique=True)
    extension: Mapped[str] = mapped_column(String(10))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(String(500), default="")
    # True = visible to HR only (never to the employee).
    internal: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[int] = mapped_column(Integer, index=True)
    deleted_at: Mapped[int | None] = mapped_column(Integer)
    deleted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # Attachments of other records (complaint, disciplinary_notice,
    # contract_renewal); access follows that record's permission.
    owner_type: Mapped[str | None] = mapped_column(String(30))
    owner_id: Mapped[int | None] = mapped_column(Integer)
    # File bytes when FILE_STORAGE=database (hosts without a persistent disk).
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)


class DocumentView(BaseModel):
    id: int
    name: str
    extension: str
    size: int
    description: str
    internal: bool
    uploaded_by_name: str | None
    uploaded_by_hr: bool
    created_at: datetime
    download_url: str


# ----------------------------------------------------------------------
# Validation and storage
# ----------------------------------------------------------------------


def safe_filename(name: str) -> str:
    base = Path(name.replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip().strip(".")
    return (base or "document")[:200]


def verify_content(extension: str, data: bytes) -> bool:
    if extension == "pdf":
        return data.startswith(b"%PDF-")
    if extension == "png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in ("jpg", "jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if extension == "webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if extension == "doc":
        return data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if extension == "docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
        except (zipfile.BadZipFile, ValueError):
            return False
        # A real Word document, and no macros (those belong in .docm files).
        return "word/document.xml" in names and "[Content_Types].xml" in names and not any(
            n.lower().endswith("vbaproject.bin") for n in names
        )
    return False


async def store_upload(db: Session, upload: UploadFile) -> tuple[str, str, bytes]:
    """Validate an upload against the current policy; returns (name, extension, data)."""
    policies = get_policies(db)
    name = safe_filename(upload.filename or "")
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    allowed = policies.document_allowed_types
    if extension not in allowed:
        raise HTTPException(status_code=415, detail=t("doc_type_not_allowed", types=", ".join(allowed)))
    max_mb = upload_limit_mb(policies.document_max_mb)
    limit = int(max_mb * 1024 * 1024)
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=t("doc_too_large", max_mb=f"{max_mb:g}"))
    if not data:
        raise HTTPException(status_code=422, detail=t("doc_empty"))
    if not verify_content(extension, data):
        raise HTTPException(status_code=415, detail=t("doc_content_mismatch"))
    return name, extension, data


# Documents of other records: owner_type -> HR permission needed.
OWNER_PERMISSIONS = {
    "complaint": "complaints",
    "disciplinary_notice": "disciplinary",
    "contract_renewal": "contracts",
}


def save_document(db: Session, *, name: str, extension: str, data: bytes, uploader: User,
                  description: str, internal: bool, request_id: int | None = None,
                  course_id: int | None = None, owner_type: str | None = None,
                  owner_id: int | None = None) -> Document:
    stored_name = uuid.uuid4().hex
    if STORAGE != "database":
        DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
        (DOCUMENTS_DIR / stored_name).write_bytes(data)
    document = Document(
        content=data if STORAGE == "database" else None,
        request_id=request_id, course_id=course_id, owner_type=owner_type, owner_id=owner_id,
        uploaded_by=uploader.id,
        original_name=name, stored_name=stored_name, extension=extension, size=len(data),
        sha256=hashlib.sha256(data).hexdigest(), description=(description or "").strip()[:500],
        internal=internal, created_at=int(time.time()),
    )
    db.add(document)
    db.flush()
    return document


def document_views(db: Session, *, request_id: int | None = None, course_id: int | None = None,
                   owner: tuple[str, int] | None = None, include_internal: bool) -> list[DocumentView]:
    query = (
        select(Document, User.name, User.role)
        .outerjoin(User, User.id == Document.uploaded_by)
        .where(Document.deleted_at.is_(None))
        .order_by(Document.id)
    )
    if request_id is not None:
        query = query.where(Document.request_id == request_id)
    if course_id is not None:
        query = query.where(Document.course_id == course_id)
    if owner is not None:
        query = query.where(Document.owner_type == owner[0], Document.owner_id == owner[1])
    if not include_internal:
        query = query.where(Document.internal.is_(False))
    return [
        DocumentView(
            id=d.id, name=d.original_name, extension=d.extension, size=d.size,
            description=d.description, internal=d.internal,
            # Employees see "HR" rather than staff names (see request timeline).
            uploaded_by_name=name if include_internal else None,
            uploaded_by_hr=role == "admin",
            created_at=datetime.fromtimestamp(d.created_at, tz=timezone.utc),
            download_url=f"/api/v1/documents/{d.id}/download",
        )
        for d, name, role in db.execute(query)
    ]


def request_permission(db: Session, request_id: int) -> tuple[str | None, bool]:
    """(permission, sensitive) of the request a document belongs to."""
    category = db.scalar(select(HRRequest.category).where(HRRequest.id == request_id))
    meta = workflow.CATEGORIES.get(category)
    return (meta.permission, meta.sensitive) if meta else (None, False)


def hr_can_access(db: Session, document: Document, user: User) -> bool:
    """HR access follows the permission of the record the file belongs to."""
    granted = effective_permissions(user)
    if document.request_id is not None:
        return request_permission(db, document.request_id)[0] in granted
    if document.course_id is not None:
        return "training" in granted
    if document.owner_type is not None:
        return OWNER_PERMISSIONS.get(document.owner_type) in granted
    return False


def owner_can_access(db: Session, document: Document, user: User) -> bool:
    """Employee access to documents of other records (checked by their module)."""
    try:
        from .cases import employee_owns
    except ImportError:  # legacy layout
        from cases import employee_owns
    return employee_owns(db, document.owner_type, document.owner_id, user)


def can_download(db: Session, document: Document, user: User) -> bool:
    if document.deleted_at is not None:
        return False
    if user.role == "admin":
        return hr_can_access(db, document, user)
    if document.internal:
        return False
    if document.request_id is not None:
        owner = db.scalar(select(HRRequest.employee_id).where(HRRequest.id == document.request_id))
        return owner == user.id
    if document.course_id is not None:
        try:
            from .courses.dashboard import employee_can_see_course
        except ImportError:  # legacy layout
            from courses.dashboard import employee_can_see_course
        return employee_can_see_course(db, document.course_id, user)
    if document.owner_type is not None:
        return owner_can_access(db, document, user)
    return False


def audit_entity_for(db: Session, document: Document) -> str:
    """Documents of confidential records are logged under their own entity type."""
    if document.request_id is not None and request_permission(db, document.request_id)[1]:
        return "medical_document"
    if document.owner_type in ("complaint", "disciplinary_notice"):
        return f"{document.owner_type.split('_')[0]}_document"
    return "document"


def confidential(db: Session, document: Document) -> bool:
    return audit_entity_for(db, document) != "document"


# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------


def create_documents_router(get_db, get_current_user, require_user, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Documents"])

    async def attach_to_request(db: Session, entry: HRRequest, uploader: User, file: UploadFile,
                                description: str, internal: bool, request: Request) -> Document:
        name, extension, data = await store_upload(db, file)
        document = save_document(db, name=name, extension=extension, data=data, uploader=uploader,
                                 description=description, internal=internal, request_id=entry.id)
        now = int(time.time())
        entry.updated_at = now
        db.add(RequestEvent(request_id=entry.id, actor_id=uploader.id, kind="document_added",
                            body=name, internal=internal, created_at=now))
        details = {"reference": entry.reference, "internal": internal}
        if not confidential(db, document):
            details["name"] = name  # file names of confidential records may reveal content
        audit.record(db, "document.uploaded", actor=uploader, entity_type=audit_entity_for(db, document),
                     entity_id=document.id, request=request, details=details)
        return document

    @router.post("/api/v1/requests/{request_id}/documents", response_model=DocumentView, status_code=201,
                 dependencies=[Depends(require_csrf)])
    async def employee_upload(
        request_id: int,
        request: Request,
        file: Annotated[UploadFile, File()],
        description: Annotated[str, Form(max_length=500)] = "",
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
    ):
        entry = db.get(HRRequest, request_id)
        if entry is None or entry.employee_id != employee.id:
            raise HTTPException(status_code=404, detail=t("request_not_found"))
        if entry.status in workflow.FINAL_STATUSES:
            raise HTTPException(status_code=409, detail=t("doc_request_closed"))
        document = await attach_to_request(db, entry, employee, file, description, False, request)
        db.commit()
        return document_views(db, request_id=entry.id, include_internal=False)[-1] if document else None

    @router.post("/api/v1/admin/requests/{request_id}/documents", response_model=DocumentView, status_code=201,
                 dependencies=[Depends(require_csrf)])
    async def admin_upload(
        request_id: int,
        request: Request,
        file: Annotated[UploadFile, File()],
        description: Annotated[str, Form(max_length=500)] = "",
        internal: Annotated[bool, Form()] = False,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        entry = db.get(HRRequest, request_id)
        meta = workflow.CATEGORIES.get(entry.category) if entry else None
        if entry is None or meta.permission not in effective_permissions(admin):
            raise HTTPException(status_code=404, detail=t("request_not_found"))
        document = await attach_to_request(db, entry, admin, file, description, internal, request)
        if not internal:
            notify(db, entry.employee_id, "private.request.document" if meta.sensitive else "request.document",
                   t("n.document", reference=entry.reference),
                   "" if meta.sensitive else document.original_name, f"/requests?id={entry.id}",
                   dedupe_key=f"document:{document.id}:employee")
        db.commit()
        return next(v for v in document_views(db, request_id=entry.id, include_internal=True) if v.id == document.id)

    @router.get("/api/v1/documents/{document_id}/download")
    def download(document_id: int, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
        document = db.get(Document, document_id)
        if document is None or not can_download(db, document, user):
            raise HTTPException(status_code=404, detail=t("doc_not_found"))
        content = document.content
        path = None
        if content is None:
            path = (DOCUMENTS_DIR / document.stored_name).resolve()
            if path.parent != DOCUMENTS_DIR or not path.is_file():
                raise HTTPException(status_code=404, detail=t("doc_not_found"))
        audit.record(db, "document.downloaded", actor=user, entity_type=audit_entity_for(db, document),
                     entity_id=document.id, request=request)
        db.commit()
        ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", document.original_name) or "document"
        media_type = CONTENT_TYPES.get(document.extension, "application/octet-stream")
        headers = {
                # Always a download, never rendered inline in our origin.
                "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(document.original_name)}",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
                "Content-Security-Policy": "default-src 'none'; sandbox",
        }
        if content is not None:
            return Response(content, media_type=media_type, headers=headers)
        return FileResponse(path, media_type=media_type, headers=headers)

    @router.delete("/api/v1/admin/documents/{document_id}", status_code=204, dependencies=[Depends(require_csrf)])
    def remove(document_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        document = db.get(Document, document_id)
        if document is None or document.deleted_at is not None or not hr_can_access(db, document, admin):
            raise HTTPException(status_code=404, detail=t("doc_not_found"))
        now = int(time.time())
        document.deleted_at, document.deleted_by = now, admin.id
        if document.request_id:
            db.add(RequestEvent(request_id=document.request_id, actor_id=admin.id, kind="document_removed",
                                body=document.original_name, internal=True, created_at=now))
        audit.record(db, "document.removed", actor=admin, entity_type=audit_entity_for(db, document),
                     entity_id=document.id, request=request,
                     details={} if confidential(db, document) else {"name": document.original_name})
        db.commit()

    @router.get("/api/v1/admin/documents")
    def list_documents(
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
        q: Annotated[str | None, Query(max_length=100)] = None,
        kind: Annotated[str | None, Query(pattern="^(request|course)$")] = None,
        include_removed: bool = False,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    ):
        Uploader = aliased(User)
        Employee = aliased(User)
        conditions = [] if include_removed else [Document.deleted_at.is_(None)]
        # Only documents this HR account may open: requests of visible categories,
        # course files with the training permission, other records by owner type.
        granted = effective_permissions(admin)
        visible = workflow.categories_for(granted)
        owners = [o for o, p in OWNER_PERMISSIONS.items() if p in granted]
        scope = [HRRequest.category.in_(visible), Document.owner_type.in_(owners)]
        if "training" in granted:
            scope.append(Document.course_id.is_not(None))
        conditions.append(or_(*scope))
        if kind == "request":
            conditions.append(Document.request_id.is_not(None))
        elif kind == "course":
            conditions.append(Document.course_id.is_not(None))
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            conditions.append(or_(
                Document.original_name.ilike(pattern, escape="\\"),
                Document.description.ilike(pattern, escape="\\"),
                HRRequest.reference.ilike(pattern, escape="\\"),
                Employee.name.ilike(pattern, escape="\\"),
            ))
        base = (
            select(Document, Uploader.name, HRRequest.reference, Employee.name)
            .outerjoin(Uploader, Uploader.id == Document.uploaded_by)
            .outerjoin(HRRequest, HRRequest.id == Document.request_id)
            .outerjoin(Employee, Employee.id == HRRequest.employee_id)
            .where(*conditions)
        )
        total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
        rows = db.execute(base.order_by(Document.id.desc()).offset((page - 1) * page_size).limit(page_size))
        return {
            "items": [
                {
                    "id": d.id, "name": d.original_name, "extension": d.extension, "size": d.size,
                    "description": d.description, "internal": d.internal,
                    "uploaded_by_name": uploader, "request_id": d.request_id, "reference": reference,
                    "employee_name": employee, "course_id": d.course_id,
                    "created_at": datetime.fromtimestamp(d.created_at, tz=timezone.utc),
                    "removed": d.deleted_at is not None,
                    "download_url": f"/api/v1/documents/{d.id}/download",
                }
                for d, uploader, reference, employee in rows
            ],
            "total": total, "page": page, "page_size": page_size,
        }

    return router
