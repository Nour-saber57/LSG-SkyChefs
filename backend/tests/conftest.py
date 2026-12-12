"""Shared fixtures: every test gets a fresh, migrated SQLite database file
with synthetic accounts. No real employee data is used."""

import os
import uuid
import warnings
from datetime import datetime, timedelta

import pytest

warnings.filterwarnings("ignore", category=DeprecationWarning, module="fastapi.testclient")

from fastapi.testclient import TestClient  # noqa: E402

from backend import business_calendar  # noqa: E402
from backend.config import Settings  # noqa: E402
from backend.database import Department, User  # noqa: E402
from backend.login.main import create_app  # noqa: E402
from backend.security import passwords  # noqa: E402

PASSWORD = "Synthetic-Pass-1234"


def cairo(year, month, day, hour=10, minute=0) -> int:
    return int(datetime(year, month, day, hour, minute, tzinfo=business_calendar.tz()).timestamp())


def next_working_moment() -> int:
    """10:00 Cairo time on the next Sunday–Thursday (today if it is one)."""
    day = datetime.now(business_calendar.tz()).date()
    while day.weekday() not in (6, 0, 1, 2, 3):
        day += timedelta(days=1)
    return cairo(day.year, day.month, day.day)


@pytest.fixture(autouse=True)
def isolated_uploads(tmp_path, monkeypatch):
    """Uploaded test files never land in the real uploads folder."""
    from backend import documents

    monkeypatch.setattr(documents, "DOCUMENTS_DIR", (tmp_path / "uploads").resolve())


@pytest.fixture(autouse=True)
def working_day_clock():
    """Business rules see a working day unless a test sets another time."""
    business_calendar.freeze(next_working_moment())
    yield
    business_calendar.freeze(None)


# Set TEST_POSTGRES_URL (e.g. postgresql://user:pass@127.0.0.1/postgres) to
# run the whole suite against PostgreSQL: each test gets its own database.
POSTGRES = os.environ.get("TEST_POSTGRES_URL")
_created_databases: list[str] = []


def _postgres_database() -> str:
    from sqlalchemy import create_engine, text

    from backend.config import resolve_database_url

    name = f"skychef_test_{uuid.uuid4().hex[:12]}"
    admin = create_engine(resolve_database_url(POSTGRES), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    _created_databases.append(name)
    return POSTGRES.rsplit("/", 1)[0] + f"/{name}"


@pytest.fixture(autouse=True, scope="session")
def drop_postgres_databases():
    yield
    if POSTGRES and _created_databases:
        from sqlalchemy import create_engine, text

        from backend.config import resolve_database_url

        admin = create_engine(resolve_database_url(POSTGRES), isolation_level="AUTOCOMMIT")
        with admin.connect() as connection:
            for name in _created_databases:
                connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def make_settings(tmp_path, **overrides):
    values = dict(
        environment="test",
        database_url=_postgres_database() if POSTGRES else f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        cookie_secure=False,
        allowed_hosts=["testserver"],
        secret_key="test-secret-key-not-for-production",
        backup_before_migrate=False,
        run_automation_in_process=False,
    )
    values.update(overrides)
    return Settings(**values)


class Portal:
    """A started application plus helpers to sign in synthetic users."""

    def __init__(self, app):
        self.app = app
        self.factory = app.state.session_factory
        self._password_hash = passwords.hash(PASSWORD)

    def add_user(self, identity, name, role="user", active=True, department=None, email=None):
        with self.factory() as db:
            department_id = None
            if department:
                department_id = db.query(Department.id).filter(Department.name == department).scalar()
            user = User(identity=identity.strip().casefold(), name=name, role=role, active=active,
                        password_hash=self._password_hash, department_id=department_id, email=email)
            db.add(user)
            db.commit()
            return user.id

    def department_id(self, name):
        with self.factory() as db:
            return db.query(Department.id).filter(Department.name == name).scalar()

    def client(self):
        return TestClient(self.app)

    def login(self, identity, password=PASSWORD):
        client = TestClient(self.app)
        response = client.post("/api/v1/auth/login", json={"identity": identity, "password": password})
        assert response.status_code == 200, response.text
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return client


@pytest.fixture
def portal(tmp_path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app):  # runs start-up (migrations)
        p = Portal(app)
        p.admin_id = p.add_user("hr.admin@example.com", "Hana Admin", role="admin")
        p.admin2_id = p.add_user("hr.second@example.com", "Omar Admin", role="admin")
        p.emp1_id = p.add_user("emp.one@example.com", "Employee One", department="العمليات")
        p.emp2_id = p.add_user("E1002", "Employee Two", department="التموين")
        yield p
