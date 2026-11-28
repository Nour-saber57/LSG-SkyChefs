"""Settings used by serverless deployments (Vercel): database file storage,
upload cap, scheduled automation endpoint, first-account bootstrap."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.config import resolve_database_url
from backend.database import User
from backend.login.main import create_app
from backend.tests.conftest import PASSWORD, Portal, make_settings

PDF = b"%PDF-1.4\n% synthetic\n%%EOF\n"


@pytest.fixture
def serverless(tmp_path, monkeypatch):
    from backend import documents

    monkeypatch.setattr(documents, "DOCUMENTS_DIR", (tmp_path / "docs").resolve())
    app = create_app(make_settings(tmp_path, file_storage="database", upload_cap_mb=1, cron_secret="cron-test-secret",
                                   bootstrap_admin_identity="first.hr@example.com", bootstrap_admin_password=PASSWORD))
    with TestClient(app):
        portal = Portal(app)
        portal.add_user("E1001", "Employee One")
        yield portal, tmp_path
    documents.configure(make_settings(tmp_path))  # back to filesystem storage for other tests


def test_postgres_urls_use_psycopg():
    assert resolve_database_url("postgres://u:p@host/db?sslmode=require") == "postgresql+psycopg://u:p@host/db?sslmode=require"
    assert resolve_database_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert resolve_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"


def test_first_admin_is_bootstrapped_once(serverless):
    portal, _ = serverless
    client = TestClient(portal.app)
    login = client.post("/api/v1/auth/login", json={"identity": "first.hr@example.com", "password": PASSWORD})
    assert login.status_code == 200 and login.json()["redirect_to"] == "/change-password"
    with portal.factory() as db:
        assert db.query(User).filter(User.role == "admin").count() == 1


def test_documents_and_images_are_stored_in_the_database(serverless):
    portal, tmp_path = serverless
    employee = portal.login("e1001")
    request_id = employee.post("/api/v1/hr/services/hr-letter/requests", json={"message": "x"}).json()["id"]
    document = employee.post(f"/api/v1/requests/{request_id}/documents", files={"file": ("a.pdf", PDF)}).json()
    assert employee.get(document["download_url"]).content == PDF
    assert not (tmp_path / "docs").exists()  # nothing written to disk

    # The cap applies even when the HR setting allows more (Vercel ~4.5 MB limit).
    big = employee.post(f"/api/v1/requests/{request_id}/documents", files={"file": ("b.pdf", PDF + b"0" * 1_100_000)})
    assert big.status_code == 413

    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "navy").save(buffer, format="PNG")
    admin = TestClient(portal.app)
    admin_login = admin.post("/api/v1/auth/login", json={"identity": "first.hr@example.com", "password": PASSWORD})
    admin.headers["X-CSRF-Token"] = admin_login.json()["csrf_token"]
    admin.post("/api/v1/profile/password", json={"current_password": PASSWORD, "new_password": "New-Admin-Pass-1"})
    course = admin.post("/api/v1/admin/courses", data={"title": "x", "description": "x", "start_date": "2030-01-01", "location": "x"},
                        files={"image": ("c.png", buffer.getvalue(), "image/png")}).json()
    image = employee.get(course["image_url"])
    assert image.status_code == 200 and image.headers["content-type"] == "image/png" and image.content == buffer.getvalue()


def test_scheduled_tick_requires_the_cron_secret(serverless):
    portal, _ = serverless
    client = TestClient(portal.app)
    assert client.get("/api/v1/internal/automation/tick").status_code == 404
    assert client.get("/api/v1/internal/automation/tick", headers={"Authorization": "Bearer wrong"}).status_code == 404
    result = client.get("/api/v1/internal/automation/tick", headers={"Authorization": "Bearer cron-test-secret"})
    assert result.status_code == 200 and result.json()["failed"] == 0


def test_tick_endpoint_disabled_without_secret(portal):
    assert portal.client().get("/api/v1/internal/automation/tick", headers={"Authorization": "Bearer "}).status_code == 404


def test_same_origin_requests_pass_the_origin_check(portal):
    client = portal.login("emp.one@example.com")
    same = client.post("/api/v1/hr/services/salary/messages", json={"message": "x"}, headers={"Origin": "https://testserver"})
    assert same.status_code == 201
    foreign = client.post("/api/v1/hr/services/salary/messages", json={"message": "x"}, headers={"Origin": "https://evil.example"})
    assert foreign.status_code == 403


def test_vercel_refuses_sqlite(tmp_path, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(RuntimeError, match="PostgreSQL"):
        create_app(make_settings(tmp_path, database_url=f"sqlite:///{tmp_path}/x.db"))
