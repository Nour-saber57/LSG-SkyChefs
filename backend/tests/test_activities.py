from datetime import timedelta

from backend import business_calendar


def day(offset):
    return (business_calendar.today() + timedelta(days=offset)).isoformat()


def publish(admin, title="Family day", start=3, end=3, **fields):
    payload = {"title": title, "kind": "activity", "description": "Synthetic activity",
               "start_date": day(start), "end_date": day(end), "location": "Club", **fields}
    response = admin.post("/api/v1/admin/activities", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def titles(client, query=""):
    return [a["title"] for a in client.get("/api/v1/activities" + query).json()["items"]]


def test_audience_by_employee_and_department(portal):
    admin = portal.login("hr.admin@example.com")
    publish(admin, "For everyone")
    publish(admin, "Operations only", department_ids=[portal.department_id("العمليات")])
    selected = publish(admin, "Employee two only", employee_ids=[portal.emp2_id])
    assert selected["audience"] == "selected" and selected["employee_ids"] == [portal.emp2_id]
    one, two = portal.login("emp.one@example.com"), portal.login("e1002")
    assert set(titles(one)) == {"For everyone", "Operations only"}
    assert set(titles(two)) == {"For everyone", "Employee two only"}
    # Notifications only reach eligible employees.
    one_notes = [n["title"] for n in one.get("/api/v1/notifications").json()["items"]]
    assert any("Operations only" in t for t in one_notes) and not any("Employee two only" in t for t in one_notes)
    # Unknown recipients are rejected.
    response = admin.post("/api/v1/admin/activities", json={
        "title": "x", "kind": "activity", "description": "x", "start_date": day(1), "end_date": day(1),
        "location": "x", "employee_ids": [999]})
    assert response.status_code == 422


def test_department_move_changes_visibility(portal):
    admin = portal.login("hr.admin@example.com")
    publish(admin, "Operations only", department_ids=[portal.department_id("العمليات")])
    two = portal.login("e1002")
    assert titles(two) == []
    admin.patch(f"/api/v1/admin/employees/{portal.emp2_id}", json={"department_id": portal.department_id("العمليات")})
    assert titles(portal.login("e1002")) == ["Operations only"]


def test_edit_search_upcoming_past_and_paging(portal):
    admin = portal.login("hr.admin@example.com")
    item = publish(admin, "Football", start=2, end=2)
    publish(admin, "Old trip", start=-10, end=-9)
    publish(admin, "Program", start=5, end=20, kind="program")
    edited = admin.put(f"/api/v1/admin/activities/{item['id']}", json={
        "title": "Football tournament", "kind": "activity", "description": "Updated", "start_date": day(2),
        "end_date": day(3), "location": "Stadium"}).json()
    assert edited["title"] == "Football tournament" and edited["location"] == "Stadium"
    employee = portal.login("emp.one@example.com")
    assert titles(employee) == ["Football tournament", "Program"]
    assert titles(employee, "?when=past") == ["Old trip"]
    assert titles(employee, "?when=all&q=football") == ["Football tournament"]
    page = admin.get("/api/v1/admin/activities?page_size=2&page=2").json()
    assert page["total"] == 3 and len(page["items"]) == 1
    assert admin.get("/api/v1/admin/activities?kind=program").json()["total"] == 1


def test_archive_and_restore(portal):
    admin = portal.login("hr.admin@example.com")
    item = publish(admin)
    assert admin.delete(f"/api/v1/admin/activities/{item['id']}").status_code == 204
    assert titles(portal.login("emp.one@example.com")) == []
    assert admin.get("/api/v1/admin/activities?archived=true").json()["total"] == 1
    admin.post(f"/api/v1/admin/activities/{item['id']}/restore")
    assert titles(portal.login("emp.one@example.com")) == ["Family day"]


def test_employees_are_read_only(portal):
    employee = portal.login("emp.one@example.com")
    assert employee.post("/api/v1/admin/activities", json={}).status_code in (403, 422)
    assert employee.get("/api/v1/admin/activities").status_code == 403
