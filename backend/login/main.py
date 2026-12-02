"""SkyChef HR platform: application factory, authentication and page routes.

Start the server from the repository root::

    uvicorn backend.login.main:app --reload

(``cd backend && uvicorn login.main:app`` keeps working as before.)
"""

from contextlib import asynccontextmanager
import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

try:
    from .. import audit, business_calendar
    from ..accounts import create_accounts_router, create_profile_router
    from ..audit import create_audit_router
    from ..automation import delivery
    from ..automation.router import create_automation_router
    from .. import documents as document_store
    from ..automation.worker import start_background, tick
    from ..config import REPOSITORY_DIR, Settings, make_engine, resolve_database_url
    from ..courses.activities import create_activities_router
    from ..cases import create_people_router
    from ..complaints import create_complaints_router
    from ..contracts import create_contracts_router
    from ..disciplinary import create_disciplinary_router
    from ..courses.dashboard import create_courses_router
    from ..courses.surveys import create_surveys_router
    from ..database import Base, LoginLimit, LoginSession, User  # noqa: F401  (re-exported)
    from ..documents import create_documents_router
    from ..hr_requests.router import create_requests_router
    from ..hr_requests.service import RequestService
    from ..hr_services.HrLetter import create_hr_letter_router
    from ..hr_services.holidays import create_holidays_router
    from ..hr_services.letters import create_letters_router
    from ..hr_services.medical import create_medical_router
    from ..hr_services.salary import create_salary_router
    from ..i18n import t, validation_message
    from ..insurance.changing import create_insurance_change_router
    from ..insurance.insuranceRequest import create_insurance_router
    from ..migrate import run_migrations
    from ..notifications import create_notifications_router
    from ..permissions import check_route, create_permissions_router, effective_permissions
    from ..policies import create_settings_router
    from ..reports import create_reports_router
    from ..security import COOKIE_NAME, DUMMY_HASH, digest, normalize_work_email, passwords  # noqa: F401
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    import business_calendar
    from accounts import create_accounts_router, create_profile_router
    from audit import create_audit_router
    from automation import delivery
    from automation.router import create_automation_router
    import documents as document_store
    from automation.worker import start_background, tick
    from config import REPOSITORY_DIR, Settings, make_engine, resolve_database_url
    from courses.activities import create_activities_router
    from cases import create_people_router
    from complaints import create_complaints_router
    from contracts import create_contracts_router
    from disciplinary import create_disciplinary_router
    from courses.dashboard import create_courses_router
    from courses.surveys import create_surveys_router
    from database import Base, LoginLimit, LoginSession, User  # noqa: F401
    from documents import create_documents_router
    from hr_requests.router import create_requests_router
    from hr_requests.service import RequestService
    from hr_services.HrLetter import create_hr_letter_router
    from hr_services.holidays import create_holidays_router
    from hr_services.letters import create_letters_router
    from hr_services.medical import create_medical_router
    from hr_services.salary import create_salary_router
    from i18n import t, validation_message
    from insurance.changing import create_insurance_change_router
    from insurance.insuranceRequest import create_insurance_router
    from migrate import run_migrations
    from notifications import create_notifications_router
    from permissions import check_route, create_permissions_router, effective_permissions
    from policies import create_settings_router
    from reports import create_reports_router
    from security import COOKIE_NAME, DUMMY_HASH, digest, normalize_work_email, passwords  # noqa: F401

log = logging.getLogger("skychef")

FRONTEND_DIR = REPOSITORY_DIR / "frontend"
PASSWORD_CHANGE_HEADER = "X-Password-Change-Required"


def initialize_database(engine, settings: Settings | None = None):
    """Bring the database schema up to date (non-destructive)."""
    settings = settings or Settings()
    return run_migrations(engine, backup=settings.backup_before_migrate)


# --------------------------------------------------
# Request / response schemas
# --------------------------------------------------


class Credentials(BaseModel):
    # Reject fields such as a client-supplied role.
    model_config = ConfigDict(extra="forbid")

    identity: str = Field(min_length=1, max_length=254, validation_alias=AliasChoices("identity", "email"))
    password: SecretStr = Field(min_length=1, max_length=1024)


class PublicUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identity: str
    name: str
    role: str
    must_change_password: bool = False
    permissions: list[str] = []


def public_user(user: User) -> PublicUser:
    return PublicUser(id=user.id, identity=user.identity, name=user.name, role=user.role,
                      must_change_password=bool(user.must_change_password),
                      permissions=sorted(effective_permissions(user)))


class LoginResult(BaseModel):
    user: PublicUser
    redirect_to: str
    csrf_token: str


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity: str = Field(min_length=1, max_length=254, validation_alias=AliasChoices("identity", "email"))
    name: str = Field(min_length=1, max_length=150)
    password: SecretStr = Field(min_length=12, max_length=1024)


def home_for(user: User) -> str:
    if user.must_change_password:
        return "/change-password"
    return "/admin/dashboard" if user.role == "admin" else "/dashboard"


CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)

EMPLOYEE_PAGES = [
    "/dashboard", "/hr-services", "/hr-services/salary", "/hr-services/hr-letter", "/hr-services/holidays",
    "/hr-services/insurance", "/hr-services/salary-certificate", "/hr-services/embassy-letter",
    "/hr-services/medical-certificate", "/requests", "/complaints", "/notices", "/contracts", "/courses", "/activities", "/notifications",
]
ADMIN_PAGES = [
    "/admin/dashboard", "/admin/requests", "/admin/employees", "/admin/departments", "/admin/courses",
    "/admin/activities", "/admin/documents", "/admin/notifications", "/admin/automation", "/admin/reports",
    "/admin/audit-logs", "/admin/settings", "/admin/contracts", "/admin/disciplinary", "/admin/complaints",
    "/admin/permissions", "/admin/evaluations",
]
SHARED_PAGES = ["/profile", "/change-password"]


# --------------------------------------------------
# Application factory
# --------------------------------------------------


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    frontend_dir = FRONTEND_DIR
    production = settings.environment == "production"

    if settings.secret_key is not None:
        secret_key = settings.secret_key.get_secret_value().encode()
    elif production:
        raise RuntimeError("SECRET_KEY must be set in production.")
    else:
        # Development fallback: CSRF tokens are re-issued after a restart.
        secret_key = secrets.token_bytes(32)
    if production and not settings.cookie_secure:
        raise RuntimeError("COOKIE_SECURE must be true in production (serve over HTTPS).")

    business_calendar.configure(settings.business_timezone)
    delivery.configure(settings)
    document_store.configure(settings)
    request_service = RequestService()

    database_url = resolve_database_url(settings.database_url)
    if os.environ.get("VERCEL") and database_url.startswith("sqlite"):
        raise RuntimeError("Vercel has no persistent disk: set DATABASE_URL to a PostgreSQL database.")
    engine = make_engine(settings.database_url)
    session_factory = sessionmaker(engine, expire_on_commit=False)

    startup_state = {"done": False}
    ready_lock = threading.Lock()

    def ensure_ready():
        """Migrations and first-account bootstrap, once per process.

        Runs at start-up and, as a fallback, on the first request (some
        serverless runtimes do not send ASGI start-up events).
        """
        if startup_state["done"]:
            return
        with ready_lock:
            if startup_state["done"]:
                return
            if settings.auto_migrate:
                initialize_database(engine, settings)
            bootstrap_admin()
            startup_state["done"] = True

    def bootstrap_admin():
        identity = settings.bootstrap_admin_identity.strip().casefold()
        if not identity or settings.bootstrap_admin_password is None:
            return
        with session_factory() as db:
            if db.scalar(select(User.id).where(User.role == "admin").limit(1)):
                return
            now = int(time.time())
            db.add(User(identity=identity, name=settings.bootstrap_admin_name, role="admin", active=True,
                        email=identity if "@" in identity else None, must_change_password=True,
                        password_hash=passwords.hash(settings.bootstrap_admin_password.get_secret_value()),
                        created_at=now, password_changed_at=now))
            db.commit()
            log.warning("Created the first HR administrator account (%s); it must change its password.", identity)

    @asynccontextmanager
    async def lifespan(app):
        ensure_ready()
        stop = None
        if settings.run_automation_in_process:
            stop = start_background(session_factory, settings.automation_interval_seconds)
        yield
        if stop:
            stop.set()
        engine.dispose()

    app = FastAPI(
        title="SkyChef HR Platform API",
        version="0.3.0",
        lifespan=lifespan,
        docs_url=None if production else "/docs",
        redoc_url=None,
        openapi_url=None if production else "/openapi.json",
    )
    app.state.session_factory = session_factory
    app.state.settings = settings
    app.state.engine = engine
    app.mount("/assets", StaticFiles(directory=frontend_dir), name="assets")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

    # --------------------------------------------------
    # Request protections and error handling
    # --------------------------------------------------

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if not startup_state["done"]:
            await run_in_threadpool(ensure_ready)
        origin = request.headers.get("origin")
        if (
            request.method not in {"GET", "HEAD", "OPTIONS"}
            and origin
            and origin not in settings.frontend_origins
            # Same-origin requests are always fine (covers preview URLs).
            and urlsplit(origin).netloc != request.headers.get("host", "")
        ):
            return JSONResponse({"detail": t("origin_not_allowed")}, status_code=403)
        response = await call_next(request)
        path = request.url.path
        if path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-cache"  # cacheable, but always revalidated
        else:
            response.headers.setdefault("Cache-Control", "no-store")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if path != "/docs" and "Content-Security-Policy" not in response.headers:
            response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        if settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        # Browser page routes get a redirect instead of a raw JSON error.
        is_page = (
            request.method == "GET"
            and not request.url.path.startswith(("/api/", "/assets/"))
            and "text/html" in request.headers.get("accept", "")
        )
        if is_page and exc.status_code == 401:
            return RedirectResponse("/?expired=1", status_code=303)
        if is_page and exc.status_code == 403:
            if (exc.headers or {}).get(PASSWORD_CHANGE_HEADER):
                return RedirectResponse("/change-password", status_code=303)
            with session_factory() as db:
                auth = find_session(request, db)
            return RedirectResponse(home_for(auth[1]) if auth else "/", status_code=303)
        return await http_exception_handler(request, exc)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Arabic messages; submitted values (e.g. passwords) are never echoed.
        errors = [{"loc": list(e["loc"]), "msg": validation_message(e), "type": e["type"]} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.exception_handler(Exception)
    async def unexpected_error(request, exc):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": t("server_error")}, status_code=500)

    # --------------------------------------------------
    # Dependencies
    # --------------------------------------------------

    def get_db():
        with session_factory() as db:
            yield db

    def csrf_for(login_session: LoginSession) -> str:
        # Stable for the whole session (several tabs and parallel requests
        # share one valid token) and unforgeable without the server key.
        return hmac.new(secret_key, login_session.token_hash.encode(), hashlib.sha256).hexdigest()

    def find_session(request: Request, db: Session):
        token = request.cookies.get(COOKIE_NAME)
        login_session = db.get(LoginSession, digest(token)) if token else None
        user = db.get(User, login_session.user_id) if login_session else None
        if (
            not login_session
            or login_session.expires_at <= int(time.time())
            or not user
            or not user.active
            or user.role not in {"admin", "user"}
        ):
            return None
        return login_session, user

    def get_session_any(request: Request, db: Session = Depends(get_db)):
        """Signed in, even if a password change is still required."""
        auth = find_session(request, db)
        if auth is None:
            raise HTTPException(status_code=401, detail=t("sign_in_required"))
        return auth

    def get_current_session(auth=Depends(get_session_any)):
        if auth[1].must_change_password:
            raise HTTPException(status_code=403, detail=t("password_change_required"),
                                headers={PASSWORD_CHANGE_HEADER: "1"})
        return auth

    def get_current_user(auth=Depends(get_current_session)):
        return auth[1]

    def require_admin(request: Request, user: User = Depends(get_current_user)):
        if user.role != "admin":
            raise HTTPException(status_code=403, detail=t("admin_required"))
        # Which HR permission this admin path needs (backend/permissions.py).
        check_route(user, request.method, request.url.path)
        return user

    def require_user(user: User = Depends(get_current_user)):
        if user.role != "user":
            raise HTTPException(status_code=403, detail=t("employee_required"))
        return user

    def require_course_viewer(user: User = Depends(get_current_user)):
        return user

    def require_csrf(request: Request, auth=Depends(get_session_any)):
        token = request.headers.get("X-CSRF-Token", "")
        if not token or not hmac.compare_digest(token, csrf_for(auth[0])):
            raise HTTPException(status_code=403, detail=t("csrf_invalid"), headers={"X-CSRF-Invalid": "1"})
        return auth

    common = dict(get_db=get_db, require_user=require_user, require_csrf=require_csrf)
    app.include_router(create_salary_router(**common, service=request_service))
    app.include_router(create_hr_letter_router(**common, service=request_service))
    app.include_router(create_holidays_router(**common, service=request_service))
    app.include_router(create_insurance_router(**common, service=request_service))
    app.include_router(create_insurance_change_router(**common, service=request_service))
    app.include_router(create_letters_router(**common, service=request_service))
    app.include_router(create_medical_router(**common, service=request_service))
    app.include_router(create_requests_router(**common, require_admin=require_admin, service=request_service,
                                              business_timezone=settings.business_timezone))
    app.include_router(create_activities_router(**common, require_admin=require_admin))
    app.include_router(create_courses_router(**common, require_admin=require_admin,
                                             require_course_viewer=require_course_viewer,
                                             business_timezone=settings.business_timezone))
    app.include_router(create_surveys_router(**common, require_admin=require_admin))
    app.include_router(create_people_router(get_db=get_db, require_admin=require_admin))
    app.include_router(create_contracts_router(**common, require_admin=require_admin))
    app.include_router(create_disciplinary_router(**common, require_admin=require_admin))
    app.include_router(create_complaints_router(**common, require_admin=require_admin))
    app.include_router(create_documents_router(**common, get_current_user=get_current_user, require_admin=require_admin))
    app.include_router(create_notifications_router(get_db=get_db, get_current_user=get_current_user, require_csrf=require_csrf))
    app.include_router(create_audit_router(get_db=get_db, require_admin=require_admin))
    app.include_router(create_accounts_router(get_db=get_db, require_admin=require_admin, require_csrf=require_csrf))
    app.include_router(create_profile_router(get_db=get_db, get_session_any=get_session_any, require_csrf_any=require_csrf))
    app.include_router(create_settings_router(get_db=get_db, require_admin=require_admin, require_csrf=require_csrf))
    app.include_router(create_permissions_router(get_db=get_db, require_admin=require_admin, require_csrf=require_csrf))
    app.include_router(create_automation_router(get_db=get_db, require_admin=require_admin, require_csrf=require_csrf,
                                                session_factory=session_factory))
    app.include_router(create_reports_router(get_db=get_db, require_user=require_user, require_admin=require_admin))

    # --------------------------------------------------
    # Login throttling
    # --------------------------------------------------

    def check_rate_limit(db: Session, key: str, maximum: int, period: int):
        now = int(time.time())
        bucket = digest(f"{key}:{now // period}")
        result = db.execute(update(LoginLimit).where(LoginLimit.key == bucket).values(hits=LoginLimit.hits + 1))
        if not result.rowcount:
            db.add(LoginLimit(key=bucket, hits=1, expires_at=(now // period + 1) * period))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                db.execute(update(LoginLimit).where(LoginLimit.key == bucket).values(hits=LoginLimit.hits + 1))
        db.commit()
        item = db.get(LoginLimit, bucket)
        if item.hits > maximum:
            raise HTTPException(status_code=429, detail=t("login_rate_limited"),
                                headers={"Retry-After": str(max(1, item.expires_at - now))})

    # --------------------------------------------------
    # Login
    # --------------------------------------------------

    def perform_login(payload: Credentials, request: Request, response: Response, db: Session, expected_role: str | None):
        identity = payload.identity.strip().casefold()
        ip = audit.client_ip(request) or "unknown"
        check_rate_limit(db, key=f"ip:{ip}", maximum=30, period=60)
        check_rate_limit(db, key=f"identity:{identity}", maximum=10, period=900)

        # Employee ID (identity) first; the HR-validated email also works.
        user = db.scalar(select(User).where(User.identity == identity)) or db.scalar(
            select(User).where(User.email == identity))
        stored_hash = user.password_hash if user else DUMMY_HASH
        valid_password = passwords.verify(payload.password.get_secret_value(), stored_hash)
        if (
            not valid_password
            or not user
            or not user.active
            or user.role not in {"admin", "user"}
            or (expected_role and user.role != expected_role)
        ):
            audit.record(db, "auth.login_failed", actor=user if user else None, request=request,
                         details={"identity": identity[:254]})
            db.commit()
            raise HTTPException(status_code=401, detail=t("login_failed"))

        now = int(time.time())
        old_token = request.cookies.get(COOKIE_NAME)
        if old_token:
            db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(old_token)))
        db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
        db.execute(delete(LoginLimit).where(LoginLimit.expires_at <= now))

        token = secrets.token_urlsafe(32)
        lifetime = settings.session_hours * 3600
        login_session = LoginSession(token_hash=digest(token), user_id=user.id, csrf_hash="", expires_at=now + lifetime)
        csrf_token = csrf_for(login_session)
        login_session.csrf_hash = digest(csrf_token)
        db.add(login_session)
        user.last_login_at = now
        audit.record(db, "auth.login", actor=user, request=request)
        db.commit()

        response.set_cookie(key=COOKIE_NAME, value=token, max_age=lifetime, httponly=True,
                            secure=settings.cookie_secure, samesite="lax", path="/")
        return LoginResult(user=public_user(user), redirect_to=home_for(user), csrf_token=csrf_token)

    @app.post("/api/v1/auth/register", response_model=PublicUser, status_code=201, dependencies=[Depends(require_csrf)])
    def register_account(payload: AccountCreate, request: Request, admin: User = Depends(require_admin),
                         db: Session = Depends(get_db)):
        """Original email-based account creation (kept for compatibility).

        New accounts should be created from Employee Management, which uses
        the employee ID and one-time passwords.
        """
        try:
            identity = normalize_work_email(payload.identity)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail=t("v.missing"))
        if db.scalar(select(User).where(or_(User.identity == identity, User.email == identity))):
            raise HTTPException(status_code=409, detail=t("account_exists"))
        now = int(time.time())
        user = User(identity=identity, name=name, role="user", email=identity, active=True, created_at=now,
                    password_hash=passwords.hash(payload.password.get_secret_value()), password_changed_at=now)
        db.add(user)
        try:
            db.flush()
            audit.record(db, "account.created", actor=admin, entity_type="user", entity_id=user.id, request=request,
                         details={"identity": identity, "role": "user"})
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail=t("account_exists"))
        db.refresh(user)
        return public_user(user)

    @app.post("/api/v1/auth/user/login", response_model=LoginResult)
    def user_login(payload: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
        return perform_login(payload, request, response, db, expected_role="user")

    @app.post("/api/v1/auth/admin/login", response_model=LoginResult)
    def admin_login(payload: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
        return perform_login(payload, request, response, db, expected_role="admin")

    @app.post("/api/v1/auth/login", response_model=LoginResult)
    def shared_login(payload: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
        return perform_login(payload, request, response, db, expected_role=None)

    @app.get("/api/v1/me", response_model=PublicUser)
    def me(auth=Depends(get_session_any)):
        return public_user(auth[1])

    @app.get("/api/v1/auth/csrf")
    def get_csrf(auth=Depends(get_session_any)):
        return {"csrf_token": csrf_for(auth[0])}

    @app.post("/api/v1/auth/logout", status_code=204)
    def logout(response: Response, request: Request, auth=Depends(require_csrf), db: Session = Depends(get_db)):
        db.execute(delete(LoginSession).where(LoginSession.token_hash == auth[0].token_hash))
        audit.record(db, "auth.logout", actor=auth[1], request=request)
        db.commit()
        response.delete_cookie(key=COOKIE_NAME, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax")

    @app.get("/api/v1/internal/automation/tick", include_in_schema=False)
    def scheduled_tick(request: Request):
        """Run one automation pass; called by a scheduler such as Vercel Cron."""
        expected = settings.cron_secret.get_secret_value() if settings.cron_secret else ""
        supplied = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not expected or not hmac.compare_digest(supplied, expected):
            raise HTTPException(status_code=404, detail=t("not_found"))
        return tick(session_factory)

    @app.get("/api/v1/calendar/today")
    def calendar_today(auth=Depends(get_session_any), db: Session = Depends(get_db)):
        """Lets the forms explain the non-working-day rule before submitting."""
        try:
            from ..policies import get_policies
        except ImportError:  # legacy layout
            from policies import get_policies
        policies = get_policies(db)
        today = business_calendar.today()
        working = business_calendar.is_working_day(today, policies)
        next_day = business_calendar.next_working_day(today, policies)
        return {
            "date": today.isoformat(),
            "is_working_day": working,
            "requests_open": working or not policies.block_requests_on_non_working_days,
            "next_working_day": next_day.isoformat(),
            "next_working_day_name": t(f"weekday.{next_day.weekday()}"),
            "working_days": policies.working_days,
        }

    # --------------------------------------------------
    # Pages (one Arabic application shell; the browser picks the screen)
    # --------------------------------------------------

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def sign_in_page(request: Request, db: Session = Depends(get_db)):
        auth = find_session(request, db)
        if auth is not None:
            return RedirectResponse(home_for(auth[1]), status_code=303)
        return FileResponse(frontend_dir / "index.html")

    def add_page(path: str, dependency):
        def page(user=Depends(dependency)):
            return FileResponse(frontend_dir / "app.html")

        app.add_api_route(path, page, methods=["GET"], response_class=HTMLResponse, include_in_schema=False)

    for path in EMPLOYEE_PAGES:
        add_page(path, require_user)
    for path in ADMIN_PAGES:
        add_page(path, require_admin)
    for path in SHARED_PAGES:
        add_page(path, get_session_any)

    # Old HR inbox bookmarks lead to the unified Request Management page.
    for old_path, category in (("/admin/hr-inbox", ""), ("/admin/holiday-requests", "holiday"),
                               ("/admin/insurance-requests", "insurance")):
        def legacy_page(user: User = Depends(require_admin), category=category):
            return RedirectResponse("/admin/requests" + (f"?category={category}" if category else ""), status_code=308)

        app.add_api_route(old_path, legacy_page, methods=["GET"], include_in_schema=False)

    # --------------------------------------------------
    # Health checks
    # --------------------------------------------------

    @app.get("/health")
    def health():
        """Liveness: the process is running."""
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        """Readiness: the database answers queries."""
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001
            log.exception("Readiness check failed")
            return JSONResponse({"status": "unavailable", "database": "error"}, status_code=503)
        return {"status": "ok", "database": "ok"}

    return app


app = create_app()
