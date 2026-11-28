"""Shared fixtures: every test gets a fresh, migrated SQLite database file
with synthetic accounts. No real employee data is used."""

import warnings

import pytest

warnings.filterwarnings("ignore", category=DeprecationWarning, module="fastapi.testclient")

from fastapi.testclient import TestClient  # noqa: E402

from backend.config import Settings  # noqa: E402
from backend.database import User  # noqa: E402
from backend.login.main import create_app, passwords  # noqa: E402

PASSWORD = "Synthetic-Pass-1234"


def make_settings(tmp_path, **overrides):
    values = dict(
        environment="test",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        cookie_secure=False,
        allowed_hosts=["testserver"],
        secret_key="test-secret-key-not-for-production",
        backup_before_migrate=False,
    )
    values.update(overrides)
    return Settings(**values)


class Portal:
    """A started application plus helpers to sign in synthetic users."""

    def __init__(self, app):
        self.app = app
        self.factory = app.state.session_factory
        self._password_hash = passwords.hash(PASSWORD)

    def add_user(self, identity, name, role="user", active=True):
        with self.factory() as db:
            user = User(
                identity=identity.strip().casefold(),  # as account creation does
                name=name,
                role=role,
                password_hash=self._password_hash,
                active=active,
            )
            db.add(user)
            db.commit()
            return user.id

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
        p.emp1_id = p.add_user("emp.one@example.com", "Employee One")
        p.emp2_id = p.add_user("E1002", "Employee Two")
        yield p
