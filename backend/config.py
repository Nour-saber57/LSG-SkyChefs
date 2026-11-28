"""Application configuration shared by the API, the CLI tools and migrations.

All settings are read from environment variables (or the repository-level
``.env`` file). See ``.env.example`` for the full list.
"""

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

    database_url: str = "sqlite:///./skychef.db"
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

    # Optional processing deadlines in hours per request category, e.g.
    # REQUEST_SLA_HOURS='{"salary": 72, "holiday": 48}'. No deadline is applied
    # to a category that is not listed (company policy not yet confirmed).
    request_sla_hours: dict[str, int] = {}


def resolve_database_url(database_url: str) -> str:
    """Resolve ``sqlite:///./file.db`` relative to the backend directory.

    Keeps the database in the same place regardless of the working directory
    the server is started from (the original behaviour of the project).
    """
    if database_url.startswith("sqlite:///./"):
        database_file = BACKEND_DIR / database_url.removeprefix("sqlite:///./")
        return f"sqlite:///{database_file.as_posix()}"
    return database_url
