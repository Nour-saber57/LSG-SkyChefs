"""Employee accounts, departments and the employee's own profile.

HR administrators create accounts. A new account (and every HR password
reset) gets a one-time password and must choose a new password at first
sign-in. Contact details changed by an employee wait for HR validation.
"""

import time
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

try:
    from . import audit
    from .database import Department, LoginSession, User
    from .i18n import t
    from .notifications import notify
    from .policies import get_policies
    from .security import (
        generate_temporary_password,
        normalize_employee_number,
        normalize_phone,
        normalize_work_email,
        password_problems,
        passwords,
        revoke_sessions,
    )
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from database import Department, LoginSession, User
    from i18n import t
    from notifications import notify
    from policies import get_policies
    from security import (
        generate_temporary_password,
        normalize_employee_number,
        normalize_phone,
        normalize_work_email,
        password_problems,
        passwords,
        revoke_sessions,
    )

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
OptionalText = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=150)]


def _dt(value: int | None) -> datetime | None:
    return datetime.fromtimestamp(value, tz=timezone.utc) if value else None


def _email(value: str | None) -> str | None:
    return normalize_work_email(value) if value and value.strip() else None


def _phone(value: str | None) -> str | None:
    return normalize_phone(value) if value and value.strip() else None


# ----------------------------------------------------------------------
# Schemas
# ----------------------------------------------------------------------


class DepartmentView(BaseModel):
    id: int
    name: str
    active: bool
    employee_count: int = 0


class DepartmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    active: bool = True


class DepartmentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    active: bool | None = None


class EmployeeView(BaseModel):
    id: int
    employee_number: str
    name: str
    role: Literal["user", "admin"]
    active: bool
    email: str | None
    phone: str | None
    pending_email: str | None
    pending_phone: str | None
    department: DepartmentView | None
    job_title: str | None
    must_change_password: bool
    created_at: datetime | None
    last_login_at: datetime | None
    active_sessions: int = 0


class EmployeeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    name: Name
    email: Annotated[str | None, StringConstraints(max_length=254)] = None
    phone: Annotated[str | None, StringConstraints(max_length=30)] = None
    department_id: int | None = Field(default=None, gt=0)
    job_title: OptionalText = None
    role: Literal["user", "admin"] = "user"
    password_mode: Literal["generate", "manual"] = "generate"
    password: SecretStr | None = None

    check_number = field_validator("employee_number")(lambda cls, v: normalize_employee_number(v))
    check_email = field_validator("email")(lambda cls, v: _email(v))
    check_phone = field_validator("phone")(lambda cls, v: _phone(v))


class EmployeePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_number: Annotated[str | None, StringConstraints(max_length=50)] = None
    name: Name | None = None
    email: Annotated[str | None, StringConstraints(max_length=254)] = None
    phone: Annotated[str | None, StringConstraints(max_length=30)] = None
    department_id: int | None = Field(default=None, ge=0)  # 0 = no department
    job_title: OptionalText = None
    role: Literal["user", "admin"] | None = None

    check_number = field_validator("employee_number")(
        lambda cls, v: normalize_employee_number(v) if v is not None else None
    )
    check_email = field_validator("email")(lambda cls, v: v if v is None else (_email(v) or ""))
    check_phone = field_validator("phone")(lambda cls, v: v if v is None else (_phone(v) or ""))


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["generate", "manual"] = "generate"
    password: SecretStr | None = None


class EmployeeCreated(BaseModel):
    employee: EmployeeView
    temporary_password: str | None = None


class ProfileView(BaseModel):
    employee_number: str
    name: str
    role: str
    email: str | None
    phone: str | None
    pending_email: str | None
    pending_phone: str | None
    department: str | None
    job_title: str | None
    must_change_password: bool


class ContactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Annotated[str | None, StringConstraints(max_length=254)] = None
    phone: Annotated[str | None, StringConstraints(max_length=30)] = None

    check_email = field_validator("email")(lambda cls, v: _email(v))
    check_phone = field_validator("phone")(lambda cls, v: _phone(v))


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: SecretStr = Field(min_length=1, max_length=1024)
    new_password: SecretStr = Field(min_length=1, max_length=1024)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------


def _department_view(department: Department | None, count: int = 0) -> DepartmentView | None:
    if department is None:
        return None
    return DepartmentView(id=department.id, name=department.name, active=department.active, employee_count=count)


def employee_view(db: Session, user: User) -> EmployeeView:
    department = db.get(Department, user.department_id) if user.department_id else None
    sessions = db.scalar(
        select(func.count()).select_from(LoginSession).where(
            LoginSession.user_id == user.id, LoginSession.expires_at > int(time.time())
        )
    )
    return EmployeeView(
        id=user.id,
        employee_number=user.identity,
        name=user.name,
        role=user.role,
        active=user.active,
        email=user.email,
        phone=user.phone,
        pending_email=user.pending_email,
        pending_phone=user.pending_phone,
        department=_department_view(department),
        job_title=user.job_title,
        must_change_password=bool(user.must_change_password),
        created_at=_dt(user.created_at),
        last_login_at=_dt(user.last_login_at),
        active_sessions=sessions or 0,
    )


def _check_department(db: Session, department_id: int | None) -> None:
    if department_id:
        department = db.get(Department, department_id)
        if department is None:
            raise HTTPException(status_code=422, detail=t("department_not_found"))
        if not department.active:
            raise HTTPException(status_code=422, detail=t("department_inactive"))


def _check_unique(db: Session, *, identity: str | None = None, email: str | None = None, exclude: int | None = None):
    conditions = []
    if identity:
        conditions += [User.identity == identity, User.email == identity]
    if email:
        conditions += [User.email == email, User.identity == email]
    if not conditions:
        return
    query = select(User.id).where(or_(*conditions))
    if exclude:
        query = query.where(User.id != exclude)
    if db.scalar(query):
        raise HTTPException(status_code=409, detail=t("account_exists"))


def _new_password(db: Session, mode: str, manual: SecretStr | None, user: User | None) -> tuple[str, bool]:
    """Return (password, generated?)."""
    if mode == "generate":
        return generate_temporary_password(), True
    value = manual.get_secret_value() if manual else ""
    # An HR-chosen initial password only needs a minimum length: it is
    # single-use because the employee must replace it at first sign-in.
    if len(value) < 8:
        raise HTTPException(status_code=422, detail=t("password_too_short", min=8))
    return value, False


def _set_password(user: User, password: str, *, must_change: bool) -> None:
    now = int(time.time())
    user.password_hash = passwords.hash(password)
    user.must_change_password = must_change
    user.password_changed_at = now
    user.updated_at = now


# ----------------------------------------------------------------------
# HR administration
# ----------------------------------------------------------------------


def create_accounts_router(get_db, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Employees"])

    def get_employee(db: Session, employee_id: int) -> User:
        user = db.get(User, employee_id)
        if user is None:
            raise HTTPException(status_code=404, detail=t("employee_not_found"))
        return user

    # ---------------- Departments ----------------

    @router.get("/api/v1/admin/departments", response_model=list[DepartmentView], dependencies=[Depends(require_admin)])
    def list_departments(db: Session = Depends(get_db), include_inactive: bool = True):
        counts = dict(
            db.execute(
                select(User.department_id, func.count())
                .where(User.active.is_(True), User.department_id.is_not(None))
                .group_by(User.department_id)
            ).all()
        )
        query = select(Department).order_by(Department.name)
        if not include_inactive:
            query = query.where(Department.active.is_(True))
        return [_department_view(d, counts.get(d.id, 0)) for d in db.scalars(query)]

    @router.post("/api/v1/admin/departments", response_model=DepartmentView, status_code=201, dependencies=[Depends(require_csrf)])
    def create_department(payload: DepartmentIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        if db.scalar(select(Department.id).where(func.lower(Department.name) == payload.name.lower())):
            raise HTTPException(status_code=409, detail=t("department_exists"))
        department = Department(name=payload.name, active=payload.active, created_at=int(time.time()))
        db.add(department)
        db.flush()
        audit.record(db, "department.created", actor=admin, entity_type="department", entity_id=department.id,
                     request=request, details={"name": department.name})
        db.commit()
        return _department_view(department)

    @router.patch("/api/v1/admin/departments/{department_id}", response_model=DepartmentView, dependencies=[Depends(require_csrf)])
    def update_department(department_id: int, payload: DepartmentPatch, request: Request,
                          admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        department = db.get(Department, department_id)
        if department is None:
            raise HTTPException(status_code=404, detail=t("department_not_found"))
        if payload.name is not None and payload.name != department.name:
            if db.scalar(select(Department.id).where(func.lower(Department.name) == payload.name.lower(), Department.id != department_id)):
                raise HTTPException(status_code=409, detail=t("department_exists"))
            department.name = payload.name
        if payload.active is not None:
            department.active = payload.active
        audit.record(db, "department.updated", actor=admin, entity_type="department", entity_id=department.id,
                     request=request, details=payload.model_dump(exclude_none=True))
        db.commit()
        return _department_view(department)

    # ---------------- Employees ----------------

    @router.get("/api/v1/admin/employees", dependencies=[Depends(require_admin)])
    def list_employees(
        db: Session = Depends(get_db),
        q: Annotated[str | None, Query(max_length=100)] = None,
        department_id: Annotated[int | None, Query(ge=0)] = None,
        role: Literal["user", "admin"] | None = None,
        status: Literal["active", "inactive", "pending_contact", "must_change_password"] | None = None,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=200)] = 25,
    ):
        conditions = []
        if q and q.strip():
            pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            conditions.append(or_(
                User.name.ilike(pattern, escape="\\"),
                User.identity.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\"),
                User.job_title.ilike(pattern, escape="\\"),
            ))
        if department_id == 0:
            conditions.append(User.department_id.is_(None))
        elif department_id:
            conditions.append(User.department_id == department_id)
        if role:
            conditions.append(User.role == role)
        if status == "active":
            conditions.append(User.active.is_(True))
        elif status == "inactive":
            conditions.append(User.active.is_(False))
        elif status == "pending_contact":
            conditions.append(or_(User.pending_email.is_not(None), User.pending_phone.is_not(None)))
        elif status == "must_change_password":
            conditions.append(User.must_change_password.is_(True))
        total = db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
        users = db.scalars(
            select(User).where(*conditions).order_by(User.name, User.id)
            .offset((page - 1) * page_size).limit(page_size)
        ).all()
        return {"items": [employee_view(db, u) for u in users], "total": total, "page": page, "page_size": page_size}

    @router.get("/api/v1/admin/employees/{employee_id}", response_model=EmployeeView, dependencies=[Depends(require_admin)])
    def read_employee(employee_id: int, db: Session = Depends(get_db)):
        return employee_view(db, get_employee(db, employee_id))

    @router.post("/api/v1/admin/employees", response_model=EmployeeCreated, status_code=201, dependencies=[Depends(require_csrf)])
    def create_employee(payload: EmployeeCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        _check_unique(db, identity=payload.employee_number, email=payload.email)
        _check_department(db, payload.department_id)
        password, generated = _new_password(db, payload.password_mode, payload.password, None)
        now = int(time.time())
        user = User(
            identity=payload.employee_number,
            name=payload.name,
            role=payload.role,
            active=True,
            email=payload.email,
            phone=payload.phone,
            department_id=payload.department_id,
            job_title=payload.job_title or None,
            created_at=now,
            password_hash="",
        )
        _set_password(user, password, must_change=True)
        db.add(user)
        try:
            db.flush()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(status_code=409, detail=t("account_exists")) from error
        audit.record(db, "account.created", actor=admin, entity_type="user", entity_id=user.id, request=request,
                     details={"identity": user.identity, "role": user.role, "password": "generated" if generated else "set by HR"})
        db.commit()
        return EmployeeCreated(employee=employee_view(db, user), temporary_password=password if generated else None)

    @router.patch("/api/v1/admin/employees/{employee_id}", response_model=EmployeeView, dependencies=[Depends(require_csrf)])
    def update_employee(employee_id: int, payload: EmployeePatch, request: Request,
                        admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        user = get_employee(db, employee_id)
        changes = payload.model_dump(exclude_unset=True)
        if "role" in changes and changes["role"] != user.role and user.id == admin.id:
            raise HTTPException(status_code=422, detail=t("cannot_change_own_role"))
        if changes.get("employee_number") and changes["employee_number"] != user.identity:
            _check_unique(db, identity=changes["employee_number"], exclude=user.id)
            user.identity = changes["employee_number"]
        if "email" in changes:
            email = changes["email"] or None
            if email and email != user.email:
                _check_unique(db, email=email, exclude=user.id)
            user.email = email
            if email and user.pending_email == email:
                user.pending_email = None
        if "phone" in changes:
            user.phone = changes["phone"] or None
            if user.phone and user.pending_phone == user.phone:
                user.pending_phone = None
        if "department_id" in changes:
            _check_department(db, changes["department_id"] or None)
            user.department_id = changes["department_id"] or None
        for field in ("name", "job_title", "role"):
            if field in changes and changes[field] is not None:
                setattr(user, field, changes[field] or None if field == "job_title" else changes[field])
        if "role" in changes:
            # A role change takes effect immediately: end current sessions.
            revoke_sessions(db, user.id)
        user.updated_at = int(time.time())
        audit.record(db, "account.updated", actor=admin, entity_type="user", entity_id=user.id, request=request,
                     details={"fields": sorted(changes)})
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(status_code=409, detail=t("account_exists")) from error
        return employee_view(db, user)

    @router.post("/api/v1/admin/employees/{employee_id}/deactivate", response_model=EmployeeView, dependencies=[Depends(require_csrf)])
    def deactivate(employee_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        user = get_employee(db, employee_id)
        if user.id == admin.id:
            raise HTTPException(status_code=422, detail=t("cannot_deactivate_self"))
        user.active = False
        user.updated_at = int(time.time())
        revoked = revoke_sessions(db, user.id)
        audit.record(db, "account.deactivated", actor=admin, entity_type="user", entity_id=user.id,
                     request=request, details={"sessions_revoked": revoked})
        db.commit()
        return employee_view(db, user)

    @router.post("/api/v1/admin/employees/{employee_id}/activate", response_model=EmployeeView, dependencies=[Depends(require_csrf)])
    def activate(employee_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        user = get_employee(db, employee_id)
        user.active = True
        user.updated_at = int(time.time())
        audit.record(db, "account.activated", actor=admin, entity_type="user", entity_id=user.id, request=request)
        db.commit()
        return employee_view(db, user)

    @router.post("/api/v1/admin/employees/{employee_id}/reset-password", response_model=EmployeeCreated, dependencies=[Depends(require_csrf)])
    def reset_password(employee_id: int, payload: PasswordReset, request: Request,
                       admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        user = get_employee(db, employee_id)
        password, generated = _new_password(db, payload.mode, payload.password, user)
        _set_password(user, password, must_change=True)
        revoked = revoke_sessions(db, user.id)
        audit.record(db, "account.password_reset", actor=admin, entity_type="user", entity_id=user.id,
                     request=request, details={"sessions_revoked": revoked, "password": "generated" if generated else "set by HR"})
        db.commit()
        return EmployeeCreated(employee=employee_view(db, user), temporary_password=password if generated else None)

    @router.post("/api/v1/admin/employees/{employee_id}/revoke-sessions", response_model=EmployeeView, dependencies=[Depends(require_csrf)])
    def revoke(employee_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        user = get_employee(db, employee_id)
        revoked = revoke_sessions(db, user.id)
        audit.record(db, "account.sessions_revoked", actor=admin, entity_type="user", entity_id=user.id,
                     request=request, details={"sessions_revoked": revoked})
        db.commit()
        return employee_view(db, user)

    @router.post("/api/v1/admin/employees/{employee_id}/contact/{decision}", response_model=EmployeeView, dependencies=[Depends(require_csrf)])
    def review_contact(employee_id: int, decision: Literal["approve", "reject"], request: Request,
                       admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        user = get_employee(db, employee_id)
        if not (user.pending_email or user.pending_phone):
            raise HTTPException(status_code=409, detail=t("no_pending_contact"))
        proposed = {"email": user.pending_email, "phone": user.pending_phone}
        if decision == "approve":
            if user.pending_email:
                _check_unique(db, email=user.pending_email, exclude=user.id)
                user.email = user.pending_email
            if user.pending_phone:
                user.phone = user.pending_phone
        user.pending_email = user.pending_phone = None
        user.updated_at = int(time.time())
        notify(db, user.id, f"contact.{decision}d",
               t("n.contact_approved" if decision == "approve" else "n.contact_rejected"), link="/profile")
        audit.record(db, f"account.contact_{decision}d", actor=admin, entity_type="user", entity_id=user.id,
                     request=request, details=proposed)
        db.commit()
        return employee_view(db, user)

    return router


# ----------------------------------------------------------------------
# The signed-in user's own profile
# ----------------------------------------------------------------------


def create_profile_router(get_db, get_session_any, require_csrf_any) -> APIRouter:
    """Uses dependencies that still work while a password change is required."""
    router = APIRouter(tags=["Profile"])

    def profile(db: Session, user: User) -> ProfileView:
        department = db.get(Department, user.department_id) if user.department_id else None
        return ProfileView(
            employee_number=user.identity, name=user.name, role=user.role, email=user.email,
            phone=user.phone, pending_email=user.pending_email, pending_phone=user.pending_phone,
            department=department.name if department else None, job_title=user.job_title,
            must_change_password=bool(user.must_change_password),
        )

    @router.get("/api/v1/profile", response_model=ProfileView)
    def read_profile(auth=Depends(get_session_any), db: Session = Depends(get_db)):
        return profile(db, db.get(User, auth[1].id))

    @router.put("/api/v1/profile/contact", response_model=ProfileView, dependencies=[Depends(require_csrf_any)])
    def propose_contact(payload: ContactIn, request: Request, auth=Depends(get_session_any), db: Session = Depends(get_db)):
        user = db.get(User, auth[1].id)
        if payload.email and payload.email != user.email:
            _check_unique(db, email=payload.email, exclude=user.id)
            user.pending_email = payload.email
        if payload.phone and payload.phone != user.phone:
            user.pending_phone = payload.phone
        if user.pending_email or user.pending_phone:
            for admin_id in db.scalars(select(User.id).where(User.role == "admin", User.active.is_(True))):
                if admin_id != user.id:
                    notify(db, admin_id, "contact.pending", t("n.contact_pending.title", name=user.name),
                           link=f"/admin/employees?id={user.id}",
                           dedupe_key=f"contact:{user.id}:{user.pending_email}:{user.pending_phone}:{admin_id}")
        audit.record(db, "profile.contact_proposed", actor=user, entity_type="user", entity_id=user.id, request=request)
        db.commit()
        return profile(db, user)

    @router.post("/api/v1/profile/password", status_code=204, dependencies=[Depends(require_csrf_any)])
    def change_password(payload: PasswordChange, request: Request, auth=Depends(get_session_any), db: Session = Depends(get_db)):
        login_session, user = auth
        user = db.get(User, user.id)
        if not passwords.verify(payload.current_password.get_secret_value(), user.password_hash):
            raise HTTPException(status_code=422, detail=t("password_wrong"))
        new = payload.new_password.get_secret_value()
        problems = password_problems(new, user, get_policies(db).password_min_length)
        if passwords.verify(new, user.password_hash):
            problems.append(t("password_same_as_old"))
        if problems:
            raise HTTPException(status_code=422, detail=" ".join(problems))
        _set_password(user, new, must_change=False)
        # Sign out every other device; keep the session that made the change.
        revoke_sessions(db, user.id, keep_token_hash=login_session.token_hash)
        audit.record(db, "account.password_changed", actor=user, entity_type="user", entity_id=user.id, request=request)
        db.commit()

    return router
