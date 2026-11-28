"""SkyChef HR platform: application factory, authentication and page routes.

Start the server from the repository root::

    uvicorn backend.login.main:app --reload

(``cd backend && uvicorn login.main:app`` keeps working as before.)
"""

from contextlib import asynccontextmanager
import hashlib
import hmac
import logging
import re
import secrets
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, SecretStr
from pwdlib import PasswordHash
from sqlalchemy import create_engine, delete, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

try:
    from .. import audit
    from ..audit import create_audit_router
    from ..config import REPOSITORY_DIR, Settings, resolve_database_url
    from ..courses.activites import create_activities_router
    from ..courses.dashboard import create_courses_router
    from ..database import Base, LoginLimit, LoginSession, User  # noqa: F401  (re-exported)
    from ..hr_requests.router import create_requests_router
    from ..hr_requests.service import RequestService
    from ..hr_services.HrLetter import create_hr_letter_router
    from ..hr_services.holidays import create_holidays_router
    from ..hr_services.salary import create_salary_router
    from ..insurance.changing import create_insurance_change_router
    from ..insurance.insuranceRequest import create_insurance_router
    from ..migrate import run_migrations
    from ..notifications import create_notifications_router
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from audit import create_audit_router
    from config import REPOSITORY_DIR, Settings, resolve_database_url
    from courses.activites import create_activities_router
    from courses.dashboard import create_courses_router
    from database import Base, LoginLimit, LoginSession, User  # noqa: F401
    from hr_requests.router import create_requests_router
    from hr_requests.service import RequestService
    from hr_services.HrLetter import create_hr_letter_router
    from hr_services.holidays import create_holidays_router
    from hr_services.salary import create_salary_router
    from insurance.changing import create_insurance_change_router
    from insurance.insuranceRequest import create_insurance_router
    from migrate import run_migrations
    from notifications import create_notifications_router

log = logging.getLogger("skychef")

FRONTEND_DIR = REPOSITORY_DIR / "frontend"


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

    identity: str = Field(
        min_length=1,
        max_length=254,
        validation_alias=AliasChoices("identity", "email"),
    )
    password: SecretStr = Field(min_length=1, max_length=1024)


class PublicUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identity: str
    name: str
    role: str


class LoginResult(BaseModel):
    user: PublicUser
    redirect_to: str
    csrf_token: str


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity: str = Field(
        min_length=1,
        max_length=254,
        validation_alias=AliasChoices("identity", "email"),
    )
    name: str = Field(min_length=1, max_length=150)
    password: SecretStr = Field(min_length=12, max_length=1024)


# --------------------------------------------------
# Security utilities
# --------------------------------------------------

passwords = PasswordHash.recommended()

# Used when an account does not exist, so password verification still runs
# and response timing does not reveal which accounts exist.
DUMMY_HASH = passwords.hash(secrets.token_urlsafe(32))

COOKIE_NAME = "skychef_session"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def normalize_work_email(value: str) -> str:
    email = value.strip().casefold()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email):
        raise ValueError("Provide a valid work email.")
    return email


def home_for(user: User) -> str:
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

    request_service = RequestService(settings.request_sla_hours)

    database_url = resolve_database_url(settings.database_url)
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)
    session_factory = sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app):
        if settings.auto_migrate:
            initialize_database(engine, settings)
        yield
        engine.dispose()

    app = FastAPI(
        title="SkyChef HR Platform API",
        version="0.2.0",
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
    # Request protections
    # --------------------------------------------------

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method not in {"GET", "HEAD", "OPTIONS"}
            and origin
            and origin not in settings.frontend_origins
        ):
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)

        response = await call_next(request)

        path = request.url.path
        # Static assets may be cached but must be revalidated; everything else
        # (API responses and pages with personal data) is never stored.
        response.headers["Cache-Control"] = "no-cache" if path.startswith("/assets/") else "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if path != "/docs":  # Swagger UI loads its own scripts (development only).
            response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        if settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        # Browser page routes get a redirect instead of a raw JSON error:
        # expired sessions go to sign-in, wrong-role pages go back home.
        is_page = (
            request.method == "GET"
            and not request.url.path.startswith(("/api/", "/assets/"))
            and "text/html" in request.headers.get("accept", "")
        )
        if is_page and exc.status_code == 401:
            return RedirectResponse("/?expired=1", status_code=303)
        if is_page and exc.status_code == 403:
            with session_factory() as db:
                auth = find_session(request, db)
            return RedirectResponse(home_for(auth[1]) if auth else "/", status_code=303)
        return await http_exception_handler(request, exc)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Do not echo submitted values (e.g. passwords) in errors.
        errors = [
            {
                "loc": list(error["loc"]),
                "msg": error["msg"].removeprefix("Value error, "),
                "type": error["type"],
            }
            for error in exc.errors()
        ]
        return JSONResponse({"detail": errors}, status_code=422)

    # --------------------------------------------------
    # Dependencies
    # --------------------------------------------------

    def get_db():
        with session_factory() as db:
            yield db

    def csrf_for(login_session: LoginSession) -> str:
        # Stable for the whole session (so several tabs and parallel requests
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

    def get_current_session(request: Request, db: Session = Depends(get_db)):
        auth = find_session(request, db)
        if auth is None:
            raise HTTPException(status_code=401, detail="Sign in required")
        return auth

    def get_current_user(auth=Depends(get_current_session)):
        return auth[1]

    def require_admin(user: User = Depends(get_current_user)):
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin access required")
        return user

    def require_user(user: User = Depends(get_current_user)):
        if user.role != "user":
            raise HTTPException(status_code=403, detail="Employee access required")
        return user

    def require_course_viewer(user: User = Depends(get_current_user)):
        return user

    def require_csrf(request: Request, auth=Depends(get_current_session)):
        token = request.headers.get("X-CSRF-Token", "")
        if not token or not hmac.compare_digest(token, csrf_for(auth[0])):
            raise HTTPException(status_code=403, detail="Invalid CSRF token")
        return auth

    common = dict(get_db=get_db, require_user=require_user, require_csrf=require_csrf)

    app.include_router(create_salary_router(**common, service=request_service))
    app.include_router(create_hr_letter_router(**common, service=request_service))
    app.include_router(create_holidays_router(**common, service=request_service))
    app.include_router(create_insurance_router(**common, service=request_service))
    app.include_router(create_insurance_change_router(**common, service=request_service))
    app.include_router(
        create_requests_router(
            **common,
            require_admin=require_admin,
            service=request_service,
            business_timezone=settings.business_timezone,
        )
    )
    app.include_router(create_activities_router(**common, require_admin=require_admin))
    app.include_router(
        create_courses_router(
            **common,
            require_admin=require_admin,
            require_course_viewer=require_course_viewer,
            business_timezone=settings.business_timezone,
        )
    )
    app.include_router(
        create_notifications_router(
            get_db=get_db, get_current_user=get_current_user, require_csrf=require_csrf
        )
    )
    app.include_router(create_audit_router(get_db=get_db, require_admin=require_admin))

    # --------------------------------------------------
    # Login throttling
    # --------------------------------------------------

    def check_rate_limit(db: Session, key: str, maximum: int, period: int):
        now = int(time.time())
        bucket = digest(f"{key}:{now // period}")
        result = db.execute(
            update(LoginLimit).where(LoginLimit.key == bucket).values(hits=LoginLimit.hits + 1)
        )
        if not result.rowcount:
            db.add(LoginLimit(key=bucket, hits=1, expires_at=(now // period + 1) * period))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                db.execute(
                    update(LoginLimit)
                    .where(LoginLimit.key == bucket)
                    .values(hits=LoginLimit.hits + 1)
                )
        db.commit()

        item = db.get(LoginLimit, bucket)
        if item.hits > maximum:
            raise HTTPException(
                status_code=429,
                detail="Too many sign-in attempts. Try again later.",
                headers={"Retry-After": str(max(1, item.expires_at - now))},
            )

    # --------------------------------------------------
    # Shared login logic
    # --------------------------------------------------

    def perform_login(
        payload: Credentials,
        request: Request,
        response: Response,
        db: Session,
        expected_role: str | None,
    ):
        identity = payload.identity.strip().casefold()
        ip = request.client.host if request.client else "unknown"

        check_rate_limit(db, key=f"ip:{ip}", maximum=30, period=60)
        check_rate_limit(db, key=f"identity:{identity}", maximum=10, period=900)

        user = db.scalar(select(User).where(User.identity == identity))
        stored_hash = user.password_hash if user else DUMMY_HASH
        valid_password = passwords.verify(payload.password.get_secret_value(), stored_hash)

        if (
            not valid_password
            or not user
            or not user.active
            or user.role not in {"admin", "user"}
            or (expected_role and user.role != expected_role)
        ):
            audit.record(
                db,
                "auth.login_failed",
                actor=user if user else None,
                request=request,
                details={"identity": identity[:254]},
            )
            db.commit()
            raise HTTPException(status_code=401, detail="Invalid credentials or account access")

        now = int(time.time())

        # Replace any current session.
        old_token = request.cookies.get(COOKIE_NAME)
        if old_token:
            db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(old_token)))

        # Remove expired records.
        db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
        db.execute(delete(LoginLimit).where(LoginLimit.expires_at <= now))

        token = secrets.token_urlsafe(32)
        lifetime = settings.session_hours * 3600
        login_session = LoginSession(
            token_hash=digest(token),
            user_id=user.id,
            csrf_hash="",
            expires_at=now + lifetime,
        )
        csrf_token = csrf_for(login_session)
        login_session.csrf_hash = digest(csrf_token)
        db.add(login_session)
        audit.record(db, "auth.login", actor=user, request=request)
        db.commit()

        response.set_cookie(
            key=COOKIE_NAME,
            value=token,
            max_age=lifetime,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
            path="/",
        )
        return LoginResult(
            user=PublicUser.model_validate(user),
            redirect_to=home_for(user),
            csrf_token=csrf_token,
        )

    # --------------------------------------------------
    # Account and login endpoints
    # --------------------------------------------------

    @app.post(
        "/api/v1/auth/register",
        response_model=PublicUser,
        status_code=201,
        dependencies=[Depends(require_csrf)],
    )
    def register_account(
        payload: AccountCreate,
        request: Request,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        try:
            identity = normalize_work_email(payload.identity)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="Name is required")

        if db.scalar(select(User).where(User.identity == identity)):
            raise HTTPException(status_code=409, detail="Account already exists")

        user = User(
            identity=identity,
            name=name,
            role="user",
            password_hash=passwords.hash(payload.password.get_secret_value()),
            active=True,
        )
        db.add(user)
        try:
            db.flush()
            audit.record(
                db,
                "account.created",
                actor=admin,
                entity_type="user",
                entity_id=user.id,
                request=request,
                details={"identity": identity, "role": "user"},
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="Account already exists")
        db.refresh(user)
        return user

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
    def me(user: User = Depends(get_current_user)):
        return user

    @app.get("/api/v1/auth/csrf")
    def get_csrf(auth=Depends(get_current_session)):
        # No longer rotates the token: rotating on every call made parallel
        # requests and multiple tabs invalidate each other.
        return {"csrf_token": csrf_for(auth[0])}

    @app.post("/api/v1/auth/logout", status_code=204)
    def logout(response: Response, request: Request, auth=Depends(require_csrf), db: Session = Depends(get_db)):
        db.execute(delete(LoginSession).where(LoginSession.token_hash == auth[0].token_hash))
        audit.record(db, "auth.logout", actor=auth[1], request=request)
        db.commit()
        response.delete_cookie(
            key=COOKIE_NAME,
            path="/",
            secure=settings.cookie_secure,
            httponly=True,
            samesite="lax",
        )

    # --------------------------------------------------
    # Pages
    # --------------------------------------------------

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def sign_in_page(request: Request, db: Session = Depends(get_db)):
        auth = find_session(request, db)
        if auth is not None:
            return RedirectResponse(home_for(auth[1]), status_code=303)
        return FileResponse(frontend_dir / "index.html")

    def workspace_page():
        return FileResponse(frontend_dir / "workspace.html")

    employee_pages = [
        "/dashboard",
        "/hr-services",
        "/hr-services/salary",
        "/hr-services/hr-letter",
        "/hr-services/holidays",
        "/hr-services/insurance",
        "/requests",
        "/courses",
        "/activities",
        "/notifications",
    ]
    admin_pages = [
        "/admin/dashboard",
        "/admin/requests",
        "/admin/courses",
        "/admin/activities",
        "/admin/audit-logs",
        "/admin/notifications",
    ]

    def add_page(path: str, dependency):
        def page(user: User = Depends(dependency)):
            return workspace_page()

        app.add_api_route(path, page, methods=["GET"], response_class=HTMLResponse, include_in_schema=False)

    for path in employee_pages:
        add_page(path, require_user)
    for path in admin_pages:
        add_page(path, require_admin)

    # The separate per-service inboxes were merged into Request Management;
    # keep old bookmarks working.
    for old_path, category in (
        ("/admin/hr-inbox", ""),
        ("/admin/holiday-requests", "holiday"),
        ("/admin/insurance-requests", "insurance"),
    ):
        def legacy_page(user: User = Depends(require_admin), category=category):
            target = "/admin/requests" + (f"?category={category}" if category else "")
            return RedirectResponse(target, status_code=308)

        app.add_api_route(old_path, legacy_page, methods=["GET"], include_in_schema=False)

    @app.get("/api/v1/admin/dashboard")
    def admin_dashboard(user: User = Depends(require_admin)):
        return {"message": "Admin authentication verified", "name": user.name}

    @app.get("/api/v1/user/dashboard")
    def user_dashboard(user: User = Depends(require_user)):
        return {"message": "Employee authentication verified", "name": user.name}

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
        except Exception:  # noqa: BLE001 - report any database failure as not ready
            log.exception("Readiness check failed")
            return JSONResponse({"status": "unavailable", "database": "error"}, status_code=503)
        return {"status": "ok", "database": "ok"}

    return app


app = create_app()
