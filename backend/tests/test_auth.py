import time

from sqlalchemy import select, update

from backend.audit import AuditLog
from backend.database import LoginSession


def test_employee_login_redirects_to_employee_dashboard(portal):
    response = portal.client().post(
        "/api/v1/auth/login", json={"identity": "EMP.ONE@example.com ", "password": "Synthetic-Pass-1234"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["redirect_to"] == "/dashboard"
    assert body["user"]["role"] == "user"
    assert "password_hash" not in body["user"]


def test_admin_login_redirects_to_admin_dashboard(portal):
    response = portal.client().post(
        "/api/v1/auth/login", json={"identity": "hr.admin@example.com", "password": "Synthetic-Pass-1234"}
    )
    assert response.json()["redirect_to"] == "/admin/dashboard"


def test_employee_id_login(portal):
    client = portal.login("e1002")
    assert client.get("/api/v1/me").json()["name"] == "Employee Two"


def test_client_cannot_choose_role(portal):
    response = portal.client().post(
        "/api/v1/auth/login",
        json={"identity": "emp.one@example.com", "password": "Synthetic-Pass-1234", "role": "admin"},
    )
    assert response.status_code == 422


def test_invalid_credentials_are_rejected_and_audited(portal):
    client = portal.client()
    wrong = client.post("/api/v1/auth/login", json={"identity": "emp.one@example.com", "password": "nope"})
    unknown = client.post("/api/v1/auth/login", json={"identity": "ghost@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # does not reveal which accounts exist
    with portal.factory() as db:
        failures = db.scalars(select(AuditLog).where(AuditLog.action == "auth.login_failed")).all()
    assert len(failures) == 2
    assert all("nope" not in str(f.details) for f in failures)


def test_inactive_account_cannot_sign_in(portal):
    portal.add_user("left@example.com", "Former Employee", active=False)
    response = portal.client().post(
        "/api/v1/auth/login", json={"identity": "left@example.com", "password": "Synthetic-Pass-1234"}
    )
    assert response.status_code == 401


def test_login_rate_limit(portal):
    client = portal.client()
    statuses = [
        client.post("/api/v1/auth/login", json={"identity": "emp.one@example.com", "password": "x"}).status_code
        for _ in range(11)
    ]
    assert statuses[-1] == 429


def test_unauthenticated_access_is_rejected(portal):
    client = portal.client()
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/requests").status_code == 401
    assert client.get("/dashboard").status_code == 401


def test_role_separation(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    assert employee.get("/api/v1/admin/requests").status_code == 403
    assert employee.get("/admin/dashboard").status_code == 403
    assert employee.get("/api/v1/admin/audit-logs").status_code == 403
    assert admin.get("/dashboard").status_code == 403
    assert admin.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).status_code == 403


def test_expired_session_is_rejected(portal):
    client = portal.login("emp.one@example.com")
    with portal.factory() as db:
        db.execute(update(LoginSession).values(expires_at=int(time.time()) - 1))
        db.commit()
    assert client.get("/api/v1/me").status_code == 401


def test_csrf_required_for_changes(portal):
    client = portal.login("emp.one@example.com")
    del client.headers["X-CSRF-Token"]
    assert client.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).status_code == 403
    client.headers["X-CSRF-Token"] = "forged"
    assert client.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).status_code == 403


def test_csrf_token_is_stable_across_tabs(portal):
    """Regression: fetching a token used to invalidate the previous one."""
    client = portal.login("emp.one@example.com")
    first = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    second = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    assert first == second == client.headers["X-CSRF-Token"]
    client.headers["X-CSRF-Token"] = first
    assert client.post("/api/v1/hr/services/salary/messages", json={"message": "hello"}).status_code == 201


def test_csrf_token_is_bound_to_session(portal):
    one = portal.login("emp.one@example.com")
    two = portal.login("e1002")
    one.headers["X-CSRF-Token"] = two.headers["X-CSRF-Token"]
    assert one.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).status_code == 403


def test_logout_revokes_session(portal):
    client = portal.login("emp.one@example.com")
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/me").status_code == 401


def test_login_page_redirects_signed_in_users(portal):
    employee = portal.login("emp.one@example.com")
    response = employee.get("/", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/dashboard"
    admin = portal.login("hr.admin@example.com")
    assert admin.get("/", follow_redirects=False).headers["location"] == "/admin/dashboard"
    assert portal.client().get("/").status_code == 200


def test_admin_creates_account(portal):
    admin = portal.login("hr.admin@example.com")
    response = admin.post(
        "/api/v1/auth/register",
        json={"email": "New.Hire@Example.com", "name": "New Hire", "password": "Long-enough-pass-1"},
    )
    assert response.status_code == 201
    assert response.json()["identity"] == "new.hire@example.com"
    assert response.json()["role"] == "user"
    duplicate = admin.post(
        "/api/v1/auth/register",
        json={"email": "new.hire@example.com", "name": "Again", "password": "Long-enough-pass-1"},
    )
    assert duplicate.status_code == 409
    portal.login("new.hire@example.com", "Long-enough-pass-1")
    employee = portal.login("emp.one@example.com")
    forbidden = employee.post(
        "/api/v1/auth/register",
        json={"email": "x@example.com", "name": "X", "password": "Long-enough-pass-1"},
    )
    assert forbidden.status_code == 403


def test_security_headers(portal):
    response = portal.client().get("/")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_health_and_readiness(portal):
    client = portal.client()
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ok", "database": "ok"}


def test_foreign_origin_is_blocked(portal):
    client = portal.login("emp.one@example.com")
    response = client.post(
        "/api/v1/hr/services/salary/messages",
        json={"message": "x"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_browser_pages_redirect_instead_of_json_errors(portal):
    html = {"Accept": "text/html"}
    response = portal.client().get("/requests", headers=html, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/?expired=1"
    employee = portal.login("emp.one@example.com")
    response = employee.get("/admin/requests", headers=html, follow_redirects=False)
    assert response.headers["location"] == "/dashboard"
    # APIs keep returning machine-readable errors.
    assert employee.get("/api/v1/admin/requests", headers=html).status_code == 403


def test_old_admin_inbox_links_redirect(portal):
    admin = portal.login("hr.admin@example.com")
    response = admin.get("/admin/holiday-requests", follow_redirects=False)
    assert response.status_code == 308
    assert response.headers["location"] == "/admin/requests?category=holiday"
