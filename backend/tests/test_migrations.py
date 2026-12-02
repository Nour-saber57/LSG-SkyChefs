"""Upgrading an existing database must preserve every record."""

import os
import sqlite3

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from backend.login.main import create_app, passwords
from backend.migrate import revisions, run_migrations
from backend.tests.conftest import PASSWORD, Portal, make_settings

# Schema as created by the previous start-up code (create_all + ALTERs),
# before Alembic existed. Rows are synthetic.
LEGACY_SCHEMA = """
CREATE TABLE users (id INTEGER PRIMARY KEY, identity VARCHAR(254) NOT NULL UNIQUE,
  name VARCHAR(150) NOT NULL, password_hash VARCHAR(512) NOT NULL, role VARCHAR(20) NOT NULL,
  active BOOLEAN NOT NULL);
CREATE TABLE login_sessions (token_hash VARCHAR(64) PRIMARY KEY, user_id INTEGER NOT NULL
  REFERENCES users(id), csrf_hash VARCHAR(64) NOT NULL, expires_at INTEGER NOT NULL);
CREATE TABLE login_limits (key VARCHAR(64) PRIMARY KEY, hits INTEGER NOT NULL, expires_at INTEGER NOT NULL);
CREATE TABLE hr_messages (id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES users(id),
  service VARCHAR(40) NOT NULL, message TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE TABLE holiday_requests (id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES users(id),
  start_date DATE NOT NULL, end_date DATE NOT NULL, reason TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE TABLE insurance_requests (id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL REFERENCES users(id),
  created_at INTEGER NOT NULL);
CREATE TABLE insurance_change_requests (id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL
  REFERENCES users(id), created_at INTEGER NOT NULL);
CREATE TABLE courses (id INTEGER PRIMARY KEY, title VARCHAR(150) NOT NULL, description TEXT NOT NULL,
  start_date VARCHAR(10) NOT NULL, duration VARCHAR(100) NOT NULL, location VARCHAR(150) NOT NULL,
  image_path VARCHAR(100), created_at INTEGER NOT NULL);
"""


def build_legacy_database(path):
    connection = sqlite3.connect(path)
    connection.executescript(LEGACY_SCHEMA)
    hashed = passwords.hash(PASSWORD)
    connection.executemany(
        "INSERT INTO users VALUES (?, ?, ?, ?, ?, 1)",
        [(1, "admin@example.com", "Legacy Admin", hashed, "admin"), (2, "emp@example.com", "Legacy Employee", hashed, "user")],
    )
    connection.executemany(
        "INSERT INTO hr_messages VALUES (?, 2, ?, ?, ?)",
        [(1, "salary", "Old salary question", 1700000000), (2, "hr_letter", "Old letter request", 1700000100)],
    )
    connection.execute("INSERT INTO holiday_requests VALUES (1, 2, '2024-05-01', '2024-05-03', 'Old trip', 1700000200)")
    connection.execute("INSERT INTO insurance_requests VALUES (1, 2, 1700000300)")
    connection.execute("INSERT INTO insurance_change_requests VALUES (1, 2, 1700000400)")
    connection.execute("INSERT INTO courses VALUES (1, 'Food safety', 'HACCP', '2024-01-01', '1 day', 'Cairo', NULL, 1690000000)")
    connection.commit()
    connection.close()


sqlite_only = pytest.mark.skipif(bool(os.environ.get("TEST_POSTGRES_URL")), reason="builds a legacy SQLite file")


@sqlite_only
def test_upgrade_preserves_legacy_records(tmp_path):
    database = tmp_path / "test.db"
    build_legacy_database(database)

    app = create_app(make_settings(tmp_path, backup_before_migrate=True))
    with TestClient(app):
        pass

    backups = list(tmp_path.glob("test.db.backup-*"))
    assert len(backups) == 1, "a backup copy is made before migrating"

    connection = sqlite3.connect(database)
    # Original rows untouched.
    assert connection.execute("SELECT count(*) FROM hr_messages").fetchone()[0] == 2
    assert connection.execute("SELECT message FROM insurance_requests").fetchone()[0] == ""
    columns = {row[1] for row in connection.execute("PRAGMA table_info(courses)")}
    assert {"end_date", "archived_at"} <= columns
    # Copied into the lifecycle table, oldest first.
    rows = connection.execute(
        "SELECT reference, category, status, legacy_source, legacy_id, message FROM hr_requests ORDER BY id"
    ).fetchall()
    connection.close()
    assert [(r[1], r[3]) for r in rows] == [
        ("salary", "hr_messages"),
        ("hr_letter", "hr_messages"),
        ("holiday", "holiday_requests"),
        ("insurance", "insurance_requests"),
        ("insurance_change", "insurance_change_requests"),
    ]
    assert rows[0][0] == "SAL-2023-000001"
    assert all(r[2] == "pending" for r in rows)

    # The migrated requests work end to end.
    with TestClient(app):
        portal = Portal(app)
        employee = portal.login("emp@example.com")
        listing = employee.get("/api/v1/requests").json()
        assert listing["total"] == 5
        holiday = next(r for r in listing["items"] if r["category"] == "holiday")
        detail = employee.get(f"/api/v1/requests/{holiday['id']}").json()
        assert detail["details"]["start_date"] == "2024-05-01"
        assert detail["message"] == "Old trip"
        admin = portal.login("admin@example.com")
        assert admin.get("/api/v1/admin/requests").json()["total"] == 5


@sqlite_only
def test_migrations_are_idempotent_and_versioned(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    run_migrations(engine, backup=False)
    assert run_migrations(engine, backup=False) is None
    current, head = revisions(engine)
    assert current == head
    tables = set(inspect(engine).get_table_names())
    assert {"users", "hr_requests", "request_events", "notifications", "audit_logs", "alembic_version"} <= tables
    engine.dispose()


def test_data_survives_restart(tmp_path):
    settings = make_settings(tmp_path)
    app = create_app(settings)
    with TestClient(app):
        portal = Portal(app)
        portal.add_user("persist@example.com", "Persistent Employee")
        created = portal.login("persist@example.com").post(
            "/api/v1/hr/services/salary/messages", json={"message": "Still here?"}
        ).json()

    restarted = create_app(settings)
    with TestClient(restarted):
        employee = Portal(restarted).login("persist@example.com")
        detail = employee.get(f"/api/v1/requests/{created['id']}").json()
        assert detail["reference"] == created["reference"]
        assert detail["message"] == "Still here?"


def test_schema_document_is_current():
    """docs/DATABASE_SCHEMA.md must match the migrations (regenerate with
    `python -m backend.schema_report --write`)."""
    from backend.config import REPOSITORY_DIR
    from backend.schema_report import render

    assert (REPOSITORY_DIR / "docs" / "DATABASE_SCHEMA.md").read_text(encoding="utf-8") == render()


def test_phase3_migration_downgrades_and_upgrades_again(tmp_path):
    """0005 can be rolled back to 0004 and re-applied; earlier data survives.
    Runs on SQLite, and on PostgreSQL when TEST_POSTGRES_URL is set."""
    from alembic import command
    from sqlalchemy import text

    from backend import migrate
    from backend.config import resolve_database_url
    from backend.tests import conftest

    url = conftest._postgres_database() if conftest.POSTGRES else f"sqlite:///{tmp_path / 'roundtrip.db'}"
    engine = create_engine(resolve_database_url(url))
    try:
        migrate.run_migrations(engine, backup=False)
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO users (identity, name, role, password_hash, active, permissions) "
                                    "VALUES ('rt.user', 'Synthetic', 'admin', 'x', :active, NULL)"), {"active": True})

        def run(action, target):
            config = migrate._alembic_config()
            with engine.begin() as connection:
                config.attributes["connection"] = connection
                action(config, target)

        run(command.downgrade, "0004")
        tables = set(inspect(engine).get_table_names())
        assert not tables & {"complaints", "disciplinary_notices", "contract_renewals", "course_surveys",
                             "survey_responses", "case_events"}
        assert "permissions" not in {c["name"] for c in inspect(engine).get_columns("users")}
        assert migrate.revisions(engine)[0] == "0004"

        run(command.upgrade, "head")
        assert {"complaints", "case_events"} <= set(inspect(engine).get_table_names())
        with engine.connect() as connection:
            assert connection.execute(text("SELECT name FROM users WHERE identity = 'rt.user'")).scalar() == "Synthetic"
        assert migrate.revisions(engine)[0] == migrate.revisions(engine)[1]
    finally:
        engine.dispose()
