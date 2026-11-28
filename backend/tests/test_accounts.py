from fastapi.testclient import TestClient

from backend.database import LoginSession


def create(admin, **fields):
    payload = {"employee_number": "E1001", "name": "Synthetic Employee", **fields}
    response = admin.post("/api/v1/admin/employees", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_hr_creates_employee_with_one_time_password(portal):
    admin = portal.login("hr.admin@example.com")
    created = create(admin, email="Synthetic.Employee@Example.com", phone="+20 100 000 0001",
                     department_id=portal.department_id("المالية"), job_title="Accountant")
    employee = created["employee"]
    assert employee["employee_number"] == "e1001"
    assert employee["email"] == "synthetic.employee@example.com"
    assert employee["phone"] == "+201000000001"
    assert employee["department"]["name"] == "المالية"
    assert employee["must_change_password"] is True
    temporary = created["temporary_password"]
    assert len(temporary) == 14 and not temporary.replace("-", "").isdigit()
    # The password is shown once and never stored in plain text.
    with portal.factory() as db:
        from backend.database import User
        stored = db.get(User, employee["id"]).password_hash
    assert temporary not in stored and stored.startswith("$argon2")


def test_first_sign_in_forces_password_change(portal):
    admin = portal.login("hr.admin@example.com")
    temporary = create(admin)["temporary_password"]
    client = TestClient(portal.app)
    login = client.post("/api/v1/auth/login", json={"identity": "E1001", "password": temporary})
    assert login.json()["redirect_to"] == "/change-password"
    client.headers["X-CSRF-Token"] = login.json()["csrf_token"]

    blocked = client.get("/api/v1/requests")
    assert blocked.status_code == 403 and blocked.headers["X-Password-Change-Required"] == "1"
    page = client.get("/dashboard", headers={"Accept": "text/html"}, follow_redirects=False)
    assert page.headers["location"] == "/change-password"
    assert client.get("/api/v1/me").json()["must_change_password"] is True

    def change(new, current=temporary):
        return client.post("/api/v1/profile/password", json={"current_password": current, "new_password": new})

    assert change("New-Pass-123", current="wrong").status_code == 422
    assert change("29801011234567").status_code == 422  # digits only (e.g. a national ID)
    assert change("short1").status_code == 422
    assert change("e1001").status_code == 422
    assert change("onlyletterspassword").status_code == 422
    assert change("Strong-Pass-2026").status_code == 204

    assert client.get("/api/v1/requests").status_code == 200
    assert client.get("/api/v1/me").json()["must_change_password"] is False
    portal.login("e1001", "Strong-Pass-2026")


def test_password_change_signs_out_other_devices(portal):
    first = portal.login("emp.one@example.com")
    second = portal.login("emp.one@example.com")
    response = first.post("/api/v1/profile/password",
                          json={"current_password": "Synthetic-Pass-1234", "new_password": "Another-Pass-77"})
    assert response.status_code == 204
    assert first.get("/api/v1/me").status_code == 200
    assert second.get("/api/v1/me").status_code == 401


def test_hr_set_initial_password_is_single_use(portal):
    admin = portal.login("hr.admin@example.com")
    created = create(admin, password_mode="manual", password="Initial-1234")
    assert created["temporary_password"] is None
    login = TestClient(portal.app).post("/api/v1/auth/login", json={"identity": "e1001", "password": "Initial-1234"})
    assert login.json()["redirect_to"] == "/change-password"


def test_sign_in_with_validated_email(portal):
    admin = portal.login("hr.admin@example.com")
    temporary = create(admin, email="e1001@example.com")["temporary_password"]
    response = TestClient(portal.app).post("/api/v1/auth/login",
                                           json={"identity": "E1001@Example.com", "password": temporary})
    assert response.status_code == 200


def test_duplicates_are_rejected(portal):
    admin = portal.login("hr.admin@example.com")
    create(admin, email="dup@example.com")
    assert admin.post("/api/v1/admin/employees", json={"employee_number": "E1001", "name": "X"}).status_code == 409
    assert admin.post("/api/v1/admin/employees",
                      json={"employee_number": "E2000", "name": "X", "email": "dup@example.com"}).status_code == 409
    assert admin.post("/api/v1/admin/employees", json={"employee_number": "bad id!", "name": "X"}).status_code == 422


def test_update_deactivate_and_reactivate(portal):
    admin = portal.login("hr.admin@example.com")
    employee = portal.login("E1002")
    updated = admin.patch(f"/api/v1/admin/employees/{portal.emp2_id}",
                          json={"name": "Employee Two Renamed", "department_id": portal.department_id("المالية"),
                                "job_title": "Analyst"}).json()
    assert updated["name"] == "Employee Two Renamed" and updated["department"]["name"] == "المالية"

    assert admin.post(f"/api/v1/admin/employees/{portal.emp2_id}/deactivate").json()["active"] is False
    assert employee.get("/api/v1/me").status_code == 401  # sessions revoked
    blocked = TestClient(portal.app).post("/api/v1/auth/login", json={"identity": "E1002", "password": "Synthetic-Pass-1234"})
    assert blocked.status_code == 401
    admin.post(f"/api/v1/admin/employees/{portal.emp2_id}/activate")
    portal.login("E1002")
    # HR cannot lock themselves out.
    assert admin.post(f"/api/v1/admin/employees/{portal.admin_id}/deactivate").status_code == 422
    assert admin.patch(f"/api/v1/admin/employees/{portal.admin_id}", json={"role": "user"}).status_code == 422


def test_reset_password_and_revoke_sessions(portal):
    admin = portal.login("hr.admin@example.com")
    employee = portal.login("E1002")
    reset = admin.post(f"/api/v1/admin/employees/{portal.emp2_id}/reset-password", json={"mode": "generate"}).json()
    assert reset["employee"]["must_change_password"] is True and reset["temporary_password"]
    assert employee.get("/api/v1/me").status_code == 401
    other = portal.login("emp.one@example.com")
    admin.post(f"/api/v1/admin/employees/{portal.emp1_id}/revoke-sessions")
    assert other.get("/api/v1/me").status_code == 401
    with portal.factory() as db:
        assert db.query(LoginSession).filter(LoginSession.user_id == portal.emp1_id).count() == 0


def test_employee_directory_filters(portal):
    admin = portal.login("hr.admin@example.com")
    everyone = admin.get("/api/v1/admin/employees").json()
    assert everyone["total"] == 4
    assert admin.get("/api/v1/admin/employees?role=admin").json()["total"] == 2
    operations = admin.get(f"/api/v1/admin/employees?department_id={portal.department_id('العمليات')}").json()
    assert [e["name"] for e in operations["items"]] == ["Employee One"]
    assert admin.get("/api/v1/admin/employees?q=two").json()["total"] == 1
    assert admin.get("/api/v1/admin/employees?department_id=0").json()["total"] == 2  # HR accounts without a department


def test_contact_details_need_hr_validation(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    proposed = employee.put("/api/v1/profile/contact", json={"email": "one@example.com", "phone": "01000000002"}).json()
    assert proposed["email"] is None and proposed["pending_email"] == "one@example.com"
    assert employee.put("/api/v1/profile/contact", json={"phone": "abc"}).status_code == 422
    pending = admin.get("/api/v1/admin/employees?status=pending_contact").json()
    assert [e["id"] for e in pending["items"]] == [portal.emp1_id]
    assert any(n["kind"] == "contact.pending" for n in admin.get("/api/v1/notifications").json()["items"])
    approved = admin.post(f"/api/v1/admin/employees/{portal.emp1_id}/contact/approve").json()
    assert approved["email"] == "one@example.com" and approved["phone"] == "01000000002"
    assert approved["pending_email"] is None
    assert admin.post(f"/api/v1/admin/employees/{portal.emp1_id}/contact/approve").status_code == 409
    profile = employee.get("/api/v1/profile").json()
    assert profile["email"] == "one@example.com" and profile["department"] == "العمليات"


def test_departments(portal):
    admin = portal.login("hr.admin@example.com")
    departments = admin.get("/api/v1/admin/departments").json()
    assert len(departments) == 8  # provisional development list
    operations = next(d for d in departments if d["name"] == "العمليات")
    assert operations["employee_count"] == 1
    created = admin.post("/api/v1/admin/departments", json={"name": "الأمن"})
    assert created.status_code == 201
    assert admin.post("/api/v1/admin/departments", json={"name": "الأمن"}).status_code == 409
    renamed = admin.patch(f"/api/v1/admin/departments/{created.json()['id']}", json={"name": "الأمن والسلامة", "active": False})
    assert renamed.json() == {"id": created.json()["id"], "name": "الأمن والسلامة", "active": False, "employee_count": 0}
    # Inactive departments cannot receive new employees.
    response = admin.post("/api/v1/admin/employees",
                          json={"employee_number": "E3000", "name": "X", "department_id": created.json()["id"]})
    assert response.status_code == 422


def test_employees_cannot_manage_accounts(portal):
    employee = portal.login("emp.one@example.com")
    assert employee.get("/api/v1/admin/employees").status_code == 403
    assert employee.post("/api/v1/admin/employees", json={"employee_number": "x", "name": "x"}).status_code == 403
    assert employee.post("/api/v1/admin/departments", json={"name": "x"}).status_code == 403
