"""Application configuration shared by the API, the CLI tools and migrations.

All settings are read from environment variables (or the repository-level
``.env`` file). See ``.env.example`` for the full list.
"""

import os
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent
REPOSITORY_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPOSITORY_DIR / ".env",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"

    database_url: str = Field(default_factory=lambda: default_database_url())
    cookie_secure: bool = True

    # Signs CSRF tokens. Required in production; a random per-process key is
    # used in development so tokens simply re-issue after a restart.
    secret_key: SecretStr | None = None

    frontend_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    allowed_hosts: list[str] = [
        "localhost",
        "127.0.0.1",
    ]

    session_hours: int = Field(default=8, ge=1, le=24)

    # Apply pending database migrations when the API starts. Convenient for
    # development; production deployments should run ``alembic upgrade head``
    # as a separate release step and set this to false.
    auto_migrate: bool = True

    # Copy a SQLite database file before applying migrations to it.
    backup_before_migrate: bool = True

    # Business timezone used for date rules (e.g. "has this course ended?").
    # Timestamps are always stored in UTC.
    business_timezone: str = "Africa/Cairo"

    # Business rules HR can change (working days, deadlines, reminders,
    # upload limits...) are stored in the database and edited on the
    # Settings page; see backend/policies.py.

    # Automation worker. In production run "python -m backend.automation.worker"
    # as its own process and set RUN_AUTOMATION_IN_PROCESS=false.
    run_automation_in_process: bool = True
    automation_interval_seconds: int = Field(default=60, ge=10, le=3600)

    # External notification copies: "off", or "log" (development: recorded as
    # simulated, NOT delivered). Email also supports "smtp".
    email_delivery: Literal["off", "log", "smtp"] = "off"
    sms_delivery: Literal["off", "log"] = "off"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_starttls: bool = True
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_from: str = ""
    # Used to put links in emails, e.g. https://hr.example.com
    public_base_url: str = ""

    # Where uploaded documents and course images are kept: "filesystem"
    # (persistent volume) or "database" (hosts without a persistent disk,
    # such as Vercel).
    file_storage: Literal["filesystem", "database"] = "filesystem"
    # Hard ceiling on upload size in MB regardless of the HR setting
    # (0 = none). Vercel rejects request bodies above ~4.5 MB.
    upload_cap_mb: float = Field(default=0, ge=0)

    # Scheduled automation through an HTTP call (e.g. Vercel Cron), which
    # must send "Authorization: Bearer <CRON_SECRET>".
    cron_secret: SecretStr | None = None

    # Creates the first HR administrator on an empty database (deployments
    # without shell access). The account must change its password at first
    # sign-in; nothing happens once any HR account exists.
    bootstrap_admin_identity: str = ""
    bootstrap_admin_name: str = "مسؤول الموارد البشرية"
    bootstrap_admin_password: SecretStr | None = None


def resolve_database_url(database_url: str) -> str:
    """Normalise the configured database URL.

    * ``sqlite:///./file.db`` is resolved relative to the backend directory
      (the original behaviour of the project);
    * ``postgres://`` / ``postgresql://`` URLs (as issued by Neon, Heroku,
      Vercel Postgres...) use the psycopg 3 driver.
    """
    if database_url.startswith("sqlite:///./"):
        database_file = BACKEND_DIR / database_url.removeprefix("sqlite:///./")
        return f"sqlite:///{database_file.as_posix()}"
    for prefix in ("postgres://", "postgresql://"):
        if database_url.startswith(prefix):
            return "postgresql+psycopg://" + database_url.removeprefix(prefix)
    return database_url


def default_database_url() -> str:
    """DATABASE_URL, or the variable names used by hosted PostgreSQL add-ons."""
    for name in ("DATABASE_URL", "POSTGRES_URL"):
        if os.environ.get(name):
            return os.environ[name]
    return "sqlite:///./skychef.db"


def make_engine(database_url: str):
    """Create the SQLAlchemy engine with settings suited to the database."""
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    url = resolve_database_url(database_url)
    options: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False, "timeout": 30}
    elif url.startswith("postgresql"):
        # Hosted poolers (Neon, PgBouncer) run in transaction mode, which does
        # not support server-side prepared statements.
        options["connect_args"] = {"prepare_threshold": None}
        if os.environ.get("VERCEL"):
            # Serverless instances are short-lived: let the provider's pooler
            # pool connections instead of keeping them open per instance.
            options["poolclass"] = NullPool
    return create_engine(url, **options)
