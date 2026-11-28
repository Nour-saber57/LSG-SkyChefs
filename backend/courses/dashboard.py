"""Courses: HR publishes, assigned employees accept or decline (with a reason).

* Audience: all employees, or selected employees and/or departments.
* Start date required; end date and response deadline optional.
* Responses close at the response deadline when one is set, otherwise
  when the course ends (or starts, if it has no end date).
* "Archive" keeps a finished course in HR's history; "remove" hides a
  course from everyone. Both are soft: responses are never deleted.
"""

import os
import time
import uuid
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import CheckConstraint, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .audience import audience_summary, eligible_employee_ids, validate_audience, visible_condition

try:
    from .. import audit, business_calendar
    from ..database import Base, Department, User
    from .. import documents as document_store
    from ..documents import DocumentView, document_views, save_document, store_upload
    from ..i18n import t
    from ..notifications import notify_many
    from ..policies import get_policies
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    import business_calendar
    from database import Base, Department, User
    import documents as document_store
    from documents import DocumentView, document_views, save_document, store_upload
    from i18n import t
    from notifications import notify_many
    from policies import get_policies


COURSE_IMAGES_DIR = Path(os.environ.get("COURSE_IMAGES_DIR", str(Path(__file__).resolve().parents[1] / "course_images"))).resolve()
MAX_IMAGE_SIZE = 5 * 1024 * 1024
IMAGE_SIGNATURES = {
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
    "image/webp": (None, ".webp"),
}


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    start_date: Mapped[str] = mapped_column(String(10))
    end_date: Mapped[str | None] = mapped_column(String(10))
    response_deadline: Mapped[str | None] = mapped_column(String(10))
    archived_at: Mapped[int | None] = mapped_column(Integer, index=True)
    deleted_at: Mapped[int | None] = mapped_column(Integer, index=True)
    duration: Mapped[str] = mapped_column(String(100))
    location: Mapped[str] = mapped_column(String(150))
    image_path: Mapped[str | None] = mapped_column(String(100))
    # Image bytes when FILE_STORAGE=database (hosts without a persistent disk).
    image_data: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    image_type: Mapped[str | None] = mapped_column(String(20))
    audience: Mapped[str] = mapped_column(String(10), default="all")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[int | None] = mapped_column(Integer)


class CourseRecipient(Base):
    __tablename__ = "course_recipients"
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)


class CourseDepartment(Base):
    __tablename__ = "course_departments"
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), primary_key=True)


class CourseDecision(Base):
    __tablename__ = "course_decisions"
    __table_args__ = (
        UniqueConstraint("course_id", "employee_id", name="uq_course_employee"),
        # "enrolled" = accepted participation, "excused" = declined (reason required).
        CheckConstraint("decision IN ('enrolled', 'excused')", name="ck_course_decision"),
        CheckConstraint("decision <> 'excused' OR (reason IS NOT NULL AND length(trim(reason)) > 0)", name="ck_course_excuse_reason"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    decision: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[int] = mapped_column(Integer)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------


def _parse_day(value: str | None, *, required: bool = False) -> date | None:
    value = (value or "").strip()
    if not value:
        if required:
            raise HTTPException(status_code=422, detail=t("course_dates"))
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as error:
        raise HTTPException(status_code=422, detail=t("course_dates")) from error


def course_closed(course: Course, today: date) -> bool:
    last_day = course.response_deadline or course.end_date or course.start_date
    try:
        return datetime.strptime(last_day, "%Y-%m-%d").date() < today
    except (TypeError, ValueError):
        return False


def course_targets(db: Session, course_id: int) -> tuple[list[int], list[int]]:
    employees = list(db.scalars(select(CourseRecipient.employee_id).where(CourseRecipient.course_id == course_id)))
    departments = list(db.scalars(select(CourseDepartment.department_id).where(CourseDepartment.course_id == course_id)))
    return employees, departments


def course_eligible_ids(db: Session, course: Course) -> list[int]:
    employees, departments = course_targets(db, course.id)
    return eligible_employee_ids(db, course.audience, employees, departments)


def _visible_to(user: User):
    return visible_condition(Course.id, Course.audience, CourseRecipient.__table__,
                             CourseDepartment.__table__, "course_id", user)


def employee_can_see_course(db: Session, course_id: int, user: User) -> bool:
    return bool(db.scalar(select(Course.id).where(
        Course.id == course_id, Course.archived_at.is_(None), Course.deleted_at.is_(None), _visible_to(user)
    )))


def course_stats(db: Session, course: Course) -> dict:
    eligible = course_eligible_ids(db, course)
    counts = dict(db.execute(
        select(CourseDecision.decision, func.count())
        .where(CourseDecision.course_id == course.id, CourseDecision.employee_id.in_(eligible))
        .group_by(CourseDecision.decision)
    ).all()) if eligible else {}
    accepted, declined = counts.get("enrolled", 0), counts.get("excused", 0)
    return {"assigned": len(eligible), "accepted": accepted, "declined": declined,
            "no_response": len(eligible) - accepted - declined}


def _image_extension(content_type: str, data: bytes) -> str:
    signature, extension = IMAGE_SIGNATURES.get(content_type, (None, None))
    valid = (
        data.startswith(signature)
        if signature is not None
        else content_type == "image/webp" and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    )
    if not valid:
        raise HTTPException(status_code=415, detail=t("course_image_invalid"))
    try:
        with Image.open(BytesIO(data)) as image:
            if image.width * image.height > 20_000_000 or image.format != {".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[extension]:
                raise ValueError("Invalid image dimensions or format")
            image.verify()
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError, UnidentifiedImageError) as error:
        raise HTTPException(status_code=415, detail=t("course_image_invalid")) from error
    return extension


IMAGE_TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


async def _read_image(image: UploadFile | None) -> tuple[str, bytes] | None:
    """Validate an uploaded course image; returns (stored name, bytes)."""
    if not image or not image.filename:
        return None
    limit = int(document_store.upload_limit_mb(MAX_IMAGE_SIZE / 1024 / 1024) * 1024 * 1024)
    data = await image.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=t("course_image_large"))
    return f"{uuid.uuid4().hex}{_image_extension(image.content_type or '', data)}", data


def _store_image(course: Course, image: tuple[str, bytes] | None) -> None:
    if image is None:
        return
    name, data = image
    course.image_path = name
    course.image_type = IMAGE_TYPES[Path(name).suffix]
    if document_store.STORAGE == "database":
        course.image_data = data
    else:
        course.image_data = None
        COURSE_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        (COURSE_IMAGES_DIR / name).write_bytes(data)


# ----------------------------------------------------------------------
# Schemas
# ----------------------------------------------------------------------


class CourseDecisionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["enrolled", "excused"]
    reason: Annotated[str | None, StringConstraints(max_length=2000)] = None

    @model_validator(mode="after")
    def validate_reason(self):
        if self.decision == "excused" and not (self.reason and self.reason.strip()):
            raise ValueError(t("course_decline_reason"))
        return self


class EmployeeCourse(BaseModel):
    id: int
    title: str
    description: str
    start_date: str
    end_date: str | None
    response_deadline: str | None
    duration: str
    location: str
    image_url: str | None
    decision: str | None
    reason: str | None
    responses_closed: bool = False
    documents: list[DocumentView] = []


class AdminCourse(BaseModel):
    id: int
    title: str
    description: str
    start_date: str
    end_date: str | None
    response_deadline: str | None
    duration: str
    location: str
    image_url: str | None
    audience: str
    targets: dict
    stats: dict
    created_at: datetime
    updated_at: datetime | None
    archived_at: datetime | None
    removed_at: datetime | None
    documents: list[DocumentView] = []


def _dt(value: int | None) -> datetime | None:
    return datetime.fromtimestamp(value, tz=timezone.utc) if value else None


def _employee_course(db: Session, course: Course, decision: CourseDecision | None, today: date, with_documents=False) -> EmployeeCourse:
    return EmployeeCourse(
        id=course.id, title=course.title, description=course.description, start_date=course.start_date,
        end_date=course.end_date, response_deadline=course.response_deadline, duration=course.duration or "",
        location=course.location, image_url=f"/api/v1/courses/{course.id}/image" if course.image_path else None,
        decision=decision.decision if decision else None, reason=decision.reason if decision else None,
        responses_closed=course_closed(course, today),
        documents=document_views(db, course_id=course.id, include_internal=False) if with_documents else [],
    )


def _admin_course(db: Session, course: Course, with_documents=False) -> AdminCourse:
    employees, departments = course_targets(db, course.id)
    return AdminCourse(
        id=course.id, title=course.title, description=course.description, start_date=course.start_date,
        end_date=course.end_date, response_deadline=course.response_deadline, duration=course.duration or "",
        location=course.location, image_url=f"/api/v1/courses/{course.id}/image" if course.image_path else None,
        audience=course.audience, targets=audience_summary(db, employees, departments), stats=course_stats(db, course),
        created_at=_dt(course.created_at), updated_at=_dt(course.updated_at), archived_at=_dt(course.archived_at),
        removed_at=_dt(course.deleted_at),
        documents=document_views(db, course_id=course.id, include_internal=True) if with_documents else [],
    )


def publish_course_notifications(db: Session, course: Course) -> int:
    """Notify assigned employees who have not been told about this course yet."""
    if not get_policies(db).notify_on_publish:
        return 0
    return notify_many(
        db, course_eligible_ids(db, course), "course.published",
        t("n.course_published.title", title=course.title),
        t("n.course_published.body", start=course.start_date),
        f"/courses?id={course.id}", dedupe_prefix=f"course:{course.id}:published",
    )


# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------


def create_courses_router(get_db, require_user, require_admin, require_course_viewer, require_csrf,
                          business_timezone: str = "Africa/Cairo") -> APIRouter:
    router = APIRouter(tags=["Courses"])

    def get_course(db: Session, course_id: int) -> Course:
        course = db.get(Course, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail=t("course_not_found"))
        return course

    def apply_fields(course: Course, title, description, start_date, end_date, response_deadline, duration, location):
        start = _parse_day(start_date, required=True)
        end = _parse_day(end_date)
        deadline = _parse_day(response_deadline)
        if end and end < start:
            raise HTTPException(status_code=422, detail=t("course_dates"))
        if deadline and deadline > start:
            raise HTTPException(status_code=422, detail=t("course_deadline_after_start"))
        course.title, course.description = title.strip(), description.strip()
        course.duration, course.location = (duration or "").strip(), location.strip()
        if not (course.title and course.description and course.location):
            raise HTTPException(status_code=422, detail=t("v.missing"))
        course.start_date = start.isoformat()
        course.end_date = end.isoformat() if end else None
        course.response_deadline = deadline.isoformat() if deadline else None

    def set_targets(db: Session, course: Course, audience, employee_ids, department_ids):
        employees, departments = validate_audience(db, audience, employee_ids, department_ids)
        course.audience = audience
        db.execute(delete(CourseRecipient).where(CourseRecipient.course_id == course.id))
        db.execute(delete(CourseDepartment).where(CourseDepartment.course_id == course.id))
        db.add_all([CourseRecipient(course_id=course.id, employee_id=e) for e in employees])
        db.add_all([CourseDepartment(course_id=course.id, department_id=d) for d in departments])

    # ---------------- HR ----------------

    @router.post("/api/v1/admin/courses", status_code=201, response_model=AdminCourse, dependencies=[Depends(require_csrf)])
    async def create_course(
        request: Request,
        title: Annotated[str, Form(min_length=1, max_length=150)],
        description: Annotated[str, Form(min_length=1, max_length=5000)],
        start_date: Annotated[str, Form(min_length=1, max_length=10)],
        location: Annotated[str, Form(min_length=1, max_length=150)],
        end_date: Annotated[str, Form(max_length=10)] = "",
        response_deadline: Annotated[str, Form(max_length=10)] = "",
        duration: Annotated[str, Form(max_length=100)] = "",
        audience: Annotated[Literal["all", "selected"], Form()] = "all",
        employee_ids: Annotated[list[int], Form()] = [],
        department_ids: Annotated[list[int], Form()] = [],
        image: Annotated[UploadFile | None, File()] = None,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        now = int(time.time())
        course = Course(created_at=now, updated_at=now, created_by=admin.id)
        apply_fields(course, title, description, start_date, end_date, response_deadline, duration, location)
        validate_audience(db, audience, employee_ids, department_ids)
        _store_image(course, await _read_image(image))
        db.add(course)
        db.flush()
        set_targets(db, course, audience, employee_ids, department_ids)
        db.flush()
        notified = publish_course_notifications(db, course)
        audit.record(db, "course.created", actor=admin, entity_type="course", entity_id=course.id, request=request,
                     details={"title": course.title, "audience": audience, "notified": notified})
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            if course.image_path:
                (COURSE_IMAGES_DIR / course.image_path).unlink(missing_ok=True)
            raise HTTPException(status_code=409, detail=t("server_error")) from error
        return _admin_course(db, course)

    @router.put("/api/v1/admin/courses/{course_id}", response_model=AdminCourse, dependencies=[Depends(require_csrf)])
    async def update_course(
        course_id: int,
        request: Request,
        title: Annotated[str, Form(min_length=1, max_length=150)],
        description: Annotated[str, Form(min_length=1, max_length=5000)],
        start_date: Annotated[str, Form(min_length=1, max_length=10)],
        location: Annotated[str, Form(min_length=1, max_length=150)],
        end_date: Annotated[str, Form(max_length=10)] = "",
        response_deadline: Annotated[str, Form(max_length=10)] = "",
        duration: Annotated[str, Form(max_length=100)] = "",
        audience: Annotated[Literal["all", "selected"], Form()] = "all",
        employee_ids: Annotated[list[int], Form()] = [],
        department_ids: Annotated[list[int], Form()] = [],
        remove_image: Annotated[bool, Form()] = False,
        image: Annotated[UploadFile | None, File()] = None,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        course = get_course(db, course_id)
        if course.deleted_at is not None:
            raise HTTPException(status_code=404, detail=t("course_not_found"))
        before = (course.start_date, course.end_date, course.location)
        apply_fields(course, title, description, start_date, end_date, response_deadline, duration, location)
        validate_audience(db, audience, employee_ids, department_ids)
        new_image = await _read_image(image)
        if new_image:
            _store_image(course, new_image)
        elif remove_image:
            course.image_path = course.image_type = course.image_data = None
        set_targets(db, course, audience, employee_ids, department_ids)
        course.updated_at = int(time.time())
        db.flush()
        # Newly assigned employees get the "new course" notification; when the
        # schedule or place changed, everyone assigned hears about it.
        notified = publish_course_notifications(db, course)
        if before != (course.start_date, course.end_date, course.location) and get_policies(db).notify_on_publish:
            notified += notify_many(
                db, course_eligible_ids(db, course), "course.updated", t("n.course_updated.title", title=course.title),
                t("n.course_published.body", start=course.start_date), f"/courses?id={course.id}",
                dedupe_prefix=f"course:{course.id}:updated:{course.updated_at}",
            )
        audit.record(db, "course.updated", actor=admin, entity_type="course", entity_id=course.id, request=request,
                     details={"title": course.title, "notified": notified})
        db.commit()
        return _admin_course(db, course, with_documents=True)

    @router.get("/api/v1/admin/courses", dependencies=[Depends(require_admin)])
    def list_admin_courses(
        db: Session = Depends(get_db),
        status: Literal["active", "archived", "removed"] = "active",
        q: Annotated[str | None, Query(max_length=100)] = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        conditions = {
            "active": [Course.archived_at.is_(None), Course.deleted_at.is_(None)],
            "archived": [Course.archived_at.is_not(None), Course.deleted_at.is_(None)],
            "removed": [Course.deleted_at.is_not(None)],
        }[status]
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            conditions.append(or_(Course.title.ilike(pattern, escape="\\"), Course.location.ilike(pattern, escape="\\")))
        total = db.scalar(select(func.count()).select_from(Course).where(*conditions)) or 0
        courses = db.scalars(select(Course).where(*conditions).order_by(Course.start_date.desc(), Course.id.desc())
                             .offset((page - 1) * page_size).limit(page_size)).all()
        return {"items": [_admin_course(db, c) for c in courses], "total": total, "page": page, "page_size": page_size}

    @router.get("/api/v1/admin/courses/{course_id}", response_model=AdminCourse, dependencies=[Depends(require_admin)])
    def read_admin_course(course_id: int, db: Session = Depends(get_db)):
        return _admin_course(db, get_course(db, course_id), with_documents=True)

    @router.get("/api/v1/admin/courses/{course_id}/responses", dependencies=[Depends(require_admin)])
    def course_responses(
        course_id: int,
        db: Session = Depends(get_db),
        filter: Literal["all", "accepted", "declined", "no_response"] = "all",
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    ):
        course = get_course(db, course_id)
        eligible = course_eligible_ids(db, course)
        decisions = {d.employee_id: d for d in db.scalars(select(CourseDecision).where(CourseDecision.course_id == course.id))}
        rows = db.execute(
            select(User.id, User.name, User.identity, Department.name)
            .outerjoin(Department, Department.id == User.department_id)
            .where(User.id.in_(eligible)).order_by(User.name)
        ).all() if eligible else []
        items = []
        for uid, name, identity, department in rows:
            decision = decisions.get(uid)
            state = {"enrolled": "accepted", "excused": "declined"}.get(decision.decision if decision else "", "no_response")
            if filter != "all" and state != filter:
                continue
            items.append({"employee_id": uid, "name": name, "employee_number": identity, "department": department,
                          "response": state, "reason": decision.reason if decision else None,
                          "responded_at": _dt(decision.created_at) if decision else None})
        start = (page - 1) * page_size
        return {"items": items[start:start + page_size], "total": len(items), "page": page, "page_size": page_size,
                "stats": course_stats(db, course)}

    @router.post("/api/v1/admin/courses/{course_id}/archive", response_model=AdminCourse, dependencies=[Depends(require_csrf)])
    def archive_course(course_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        course = get_course(db, course_id)
        course.archived_at = course.archived_at or int(time.time())
        audit.record(db, "course.archived", actor=admin, entity_type="course", entity_id=course.id, request=request)
        db.commit()
        return _admin_course(db, course)

    @router.post("/api/v1/admin/courses/{course_id}/restore", response_model=AdminCourse, dependencies=[Depends(require_csrf)])
    def restore_course(course_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        course = get_course(db, course_id)
        course.archived_at = course.deleted_at = None
        audit.record(db, "course.restored", actor=admin, entity_type="course", entity_id=course.id, request=request)
        db.commit()
        return _admin_course(db, course)

    @router.delete("/api/v1/admin/courses/{course_id}", status_code=204, dependencies=[Depends(require_csrf)])
    def remove_course(course_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        """Soft delete: hidden from employees and HR lists; responses are kept."""
        course = get_course(db, course_id)
        if course.deleted_at is None:
            course.deleted_at = int(time.time())
            audit.record(db, "course.removed", actor=admin, entity_type="course", entity_id=course.id,
                         request=request, details={"title": course.title})
            db.commit()

    @router.post("/api/v1/admin/courses/{course_id}/documents", response_model=DocumentView, status_code=201,
                 dependencies=[Depends(require_csrf)])
    async def upload_course_document(
        course_id: int,
        request: Request,
        file: Annotated[UploadFile, File()],
        description: Annotated[str, Form(max_length=500)] = "",
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        course = get_course(db, course_id)
        name, extension, data = await store_upload(db, file)
        document = save_document(db, name=name, extension=extension, data=data, uploader=admin,
                                 description=description, internal=False, course_id=course.id)
        audit.record(db, "document.uploaded", actor=admin, entity_type="document", entity_id=document.id,
                     request=request, details={"course_id": course.id, "name": name})
        db.commit()
        return next(v for v in document_views(db, course_id=course.id, include_internal=True) if v.id == document.id)

    # ---------------- Employees ----------------

    @router.get("/api/v1/courses")
    def employee_courses(
        employee: User = Depends(require_user),
        db: Session = Depends(get_db),
        when: Literal["upcoming", "past", "all"] = "upcoming",
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        today = business_calendar.today()
        conditions = [Course.archived_at.is_(None), Course.deleted_at.is_(None), _visible_to(employee)]
        last_day = func.coalesce(Course.end_date, Course.start_date)
        if when == "upcoming":
            conditions.append(last_day >= today.isoformat())
        elif when == "past":
            conditions.append(last_day < today.isoformat())
        total = db.scalar(select(func.count()).select_from(Course).where(*conditions)) or 0
        order = Course.start_date.asc() if when == "upcoming" else Course.start_date.desc()
        courses = db.scalars(select(Course).where(*conditions).order_by(order, Course.id)
                             .offset((page - 1) * page_size).limit(page_size)).all()
        decisions = {d.course_id: d for d in db.scalars(select(CourseDecision).where(
            CourseDecision.employee_id == employee.id, CourseDecision.course_id.in_([c.id for c in courses])))}
        return {"items": [_employee_course(db, c, decisions.get(c.id), today, with_documents=True) for c in courses],
                "total": total, "page": page, "page_size": page_size}

    @router.get("/api/v1/courses/{course_id}/image")
    def get_course_image(course_id: int, db: Session = Depends(get_db), viewer: User = Depends(require_course_viewer)):
        course = db.get(Course, course_id)
        if (not course or not course.image_path
                or (viewer.role != "admin" and not employee_can_see_course(db, course_id, viewer))):
            raise HTTPException(status_code=404, detail=t("course_not_found"))
        if course.image_data is not None:
            return Response(course.image_data, media_type=course.image_type or "application/octet-stream",
                            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
        image_path = (COURSE_IMAGES_DIR / course.image_path).resolve()
        if image_path.parent != COURSE_IMAGES_DIR or not image_path.is_file():
            raise HTTPException(status_code=404, detail=t("course_not_found"))
        return FileResponse(image_path, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    @router.put("/api/v1/courses/{course_id}/decision", response_model=EmployeeCourse, dependencies=[Depends(require_csrf)])
    def save_course_decision(course_id: int, payload: CourseDecisionCreate, employee: User = Depends(require_user),
                             db: Session = Depends(get_db)):
        if not employee_can_see_course(db, course_id, employee):
            raise HTTPException(status_code=404, detail=t("course_not_assigned"))
        # A conditional no-op UPDATE serializes concurrent writers (SQLite too).
        db.execute(update(Course).where(Course.id == course_id).values(updated_at=Course.updated_at))
        course = db.get(Course, course_id)
        today = business_calendar.today()
        if course_closed(course, today):
            db.rollback()
            raise HTTPException(status_code=409, detail=t("course_closed"))
        decision = db.scalar(select(CourseDecision).where(CourseDecision.course_id == course_id,
                                                          CourseDecision.employee_id == employee.id))
        now = int(time.time())
        if decision is None:
            decision = CourseDecision(course_id=course_id, employee_id=employee.id, created_at=now)
            db.add(decision)
        decision.decision = payload.decision
        decision.reason = payload.reason.strip() if payload.decision == "excused" else None
        decision.created_at = now
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(status_code=409, detail=t("server_error")) from error
        return _employee_course(db, course, decision, today, with_documents=True)

    return router
