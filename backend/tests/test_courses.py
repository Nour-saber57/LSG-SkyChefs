from datetime import timedelta

import pytest

from backend import business_calendar

PDF = b"%PDF-1.4\n% synthetic\n%%EOF\n"


@pytest.fixture(autouse=True)
def documents_dir(tmp_path, monkeypatch):
    from backend import documents

    monkeypatch.setattr(documents, "DOCUMENTS_DIR", (tmp_path / "docs").resolve())


def day(offset):
    return (business_calendar.today() + timedelta(days=offset)).isoformat()


def create(admin, start=5, end=6, **fields):
    data = {"title": "Food safety refresher", "description": "Synthetic course", "start_date": day(start),
            "end_date": day(end) if end is not None else "", "location": "Training room", **fields}
    response = admin.post("/api/v1/admin/courses", data=data)
    assert response.status_code == 201, response.text
    return response.json()


def kinds(client):
    return [n["kind"] for n in client.get("/api/v1/notifications").json()["items"]]


def test_all_employees_course_accept_and_decline(portal):
    admin = portal.login("hr.admin@example.com")
    course = create(admin, end=None)  # end date is optional
    assert course["end_date"] is None and course["stats"] == {"assigned": 2, "accepted": 0, "declined": 0, "no_response": 2}
    one, two = portal.login("emp.one@example.com"), portal.login("e1002")
    assert "course.published" in kinds(one) and "course.published" in kinds(two)

    assert one.put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "enrolled"}).status_code == 200
    no_reason = two.put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "excused"})
    assert no_reason.status_code == 422 and "سبب" in no_reason.json()["detail"][0]["msg"]
    two.put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "excused", "reason": "On shift"})

    detail = admin.get(f"/api/v1/admin/courses/{course['id']}").json()
    assert detail["stats"] == {"assigned": 2, "accepted": 1, "declined": 1, "no_response": 0}
    declined = admin.get(f"/api/v1/admin/courses/{course['id']}/responses?filter=declined").json()
    assert declined["items"][0]["name"] == "Employee Two" and declined["items"][0]["reason"] == "On shift"
    assert declined["items"][0]["department"] == "التموين"


def test_department_and_employee_audiences(portal):
    admin = portal.login("hr.admin@example.com")
    extra = portal.add_user("E1003", "Employee Three", department="المالية")
    course = create(admin, audience="selected", department_ids=[portal.department_id("العمليات")], employee_ids=[extra])
    assert course["stats"]["assigned"] == 2
    assert {d["name"] for d in course["targets"]["departments"]} == {"العمليات"}
    one, two, three = portal.login("emp.one@example.com"), portal.login("e1002"), portal.login("e1003")
    assert [c["id"] for c in one.get("/api/v1/courses").json()["items"]] == [course["id"]]
    assert [c["id"] for c in three.get("/api/v1/courses").json()["items"]] == [course["id"]]
    assert two.get("/api/v1/courses").json()["items"] == []
    assert "course.published" not in kinds(two)
    # Not assigned: cannot respond or see the image.
    assert two.put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "enrolled"}).status_code == 404
    pending = admin.get(f"/api/v1/admin/courses/{course['id']}/responses?filter=no_response").json()
    assert {r["name"] for r in pending["items"]} == {"Employee One", "Employee Three"}
    # Selected audience needs at least one target.
    response = admin.post("/api/v1/admin/courses", data={"title": "x", "description": "x", "start_date": day(3),
                                                         "location": "x", "audience": "selected"})
    assert response.status_code == 422


def test_editing_notifies_new_recipients_once(portal):
    admin = portal.login("hr.admin@example.com")
    course = create(admin, audience="selected", employee_ids=[portal.emp1_id])
    data = {"title": "Food safety (updated)", "description": "x", "start_date": day(5), "end_date": day(6),
            "location": "Training room", "audience": "selected", "employee_ids": [portal.emp1_id, portal.emp2_id]}
    updated = admin.put(f"/api/v1/admin/courses/{course['id']}", data=data).json()
    assert updated["title"] == "Food safety (updated)" and updated["stats"]["assigned"] == 2
    admin.put(f"/api/v1/admin/courses/{course['id']}", data=data)
    one, two = portal.login("emp.one@example.com"), portal.login("e1002")
    assert kinds(one).count("course.published") == 1 and kinds(two).count("course.published") == 1
    # Moving the date tells everyone assigned.
    admin.put(f"/api/v1/admin/courses/{course['id']}", data={**data, "start_date": day(8), "end_date": day(9)})
    assert "course.updated" in kinds(one) and "course.updated" in kinds(two)


def test_responses_close_at_deadline_or_end(portal):
    admin = portal.login("hr.admin@example.com")
    employee = portal.login("emp.one@example.com")
    finished = create(admin, start=-5, end=-2)
    deadline_passed = create(admin, start=5, end=6, response_deadline=day(-1))
    running = create(admin, start=-1, end=1)
    for course in (finished, deadline_passed):
        response = employee.put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "enrolled"})
        assert response.status_code == 409 and "انتهت" in response.json()["detail"]
    assert employee.put(f"/api/v1/courses/{running['id']}/decision", json={"decision": "enrolled"}).status_code == 200
    past = employee.get("/api/v1/courses?when=past").json()["items"]
    assert [c["id"] for c in past] == [finished["id"]] and past[0]["responses_closed"] is True
    # The deadline may not be after the start date.
    response = admin.post("/api/v1/admin/courses", data={"title": "x", "description": "x", "start_date": day(3),
                                                         "location": "x", "response_deadline": day(4)})
    assert response.status_code == 422


def test_archive_remove_and_restore(portal):
    admin = portal.login("hr.admin@example.com")
    employee = portal.login("emp.one@example.com")
    course = create(admin)
    employee.put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "enrolled"})
    admin.post(f"/api/v1/admin/courses/{course['id']}/archive")
    assert employee.get("/api/v1/courses").json()["total"] == 0
    assert admin.get("/api/v1/admin/courses?status=archived").json()["total"] == 1
    admin.post(f"/api/v1/admin/courses/{course['id']}/restore")
    assert admin.delete(f"/api/v1/admin/courses/{course['id']}").status_code == 204
    assert employee.get("/api/v1/courses").json()["total"] == 0
    assert admin.get("/api/v1/admin/courses").json()["total"] == 0
    removed = admin.get("/api/v1/admin/courses?status=removed").json()["items"][0]
    # Soft delete: the employee's response is still on record.
    assert removed["stats"]["accepted"] == 1
    assert employee.put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "enrolled"}).status_code == 404


def test_course_documents_for_assigned_employees_only(portal):
    admin = portal.login("hr.admin@example.com")
    course = create(admin, audience="selected", employee_ids=[portal.emp1_id])
    document = admin.post(f"/api/v1/admin/courses/{course['id']}/documents",
                          files={"file": ("agenda.pdf", PDF, "application/pdf")}, data={"description": "Agenda"}).json()
    one, two = portal.login("emp.one@example.com"), portal.login("e1002")
    listed = one.get("/api/v1/courses").json()["items"][0]["documents"]
    assert [d["name"] for d in listed] == ["agenda.pdf"]
    assert one.get(document["download_url"]).status_code == 200
    assert two.get(document["download_url"]).status_code == 404


def test_employees_cannot_manage_courses(portal):
    employee = portal.login("emp.one@example.com")
    assert employee.post("/api/v1/admin/courses", data={"title": "x"}).status_code in (403, 422)
    assert employee.get("/api/v1/admin/courses").status_code == 403
