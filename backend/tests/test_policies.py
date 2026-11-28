from backend import business_calendar
from backend.tests.conftest import cairo


def submit(client):
    return client.post("/api/v1/hr/services/salary/messages", json={"message": "Question"})


def test_requests_blocked_on_weekend_with_arabic_explanation(portal):
    employee = portal.login("emp.one@example.com")
    business_calendar.freeze(cairo(2026, 12, 4, 12))  # Friday
    response = submit(employee)
    assert response.status_code == 409
    assert "الأحد" in response.json()["detail"] and "2026-12-06" in response.json()["detail"]
    holiday = employee.post("/api/v1/hr/services/holidays/requests",
                            json={"start_date": "2026-12-20", "end_date": "2026-12-21", "reason": "x"})
    assert holiday.status_code == 409
    today = employee.get("/api/v1/calendar/today").json()
    assert today == {"date": "2026-12-04", "is_working_day": False, "requests_open": False,
                     "next_working_day": "2026-12-06", "next_working_day_name": "الأحد",
                     "working_days": [0, 1, 2, 3, 6]}
    # Everything else keeps working on the weekend.
    assert employee.get("/api/v1/requests").status_code == 200
    assert employee.get("/api/v1/notifications").status_code == 200
    assert employee.get("/api/v1/courses").status_code == 200

    business_calendar.freeze(cairo(2026, 12, 6, 8))  # Sunday
    assert submit(employee).status_code == 201


def test_weekend_rule_is_configurable(portal):
    admin = portal.login("hr.admin@example.com")
    employee = portal.login("emp.one@example.com")
    business_calendar.freeze(cairo(2026, 12, 5, 12))  # Saturday
    assert submit(employee).status_code == 409
    admin.put("/api/v1/admin/settings", json={"block_requests_on_non_working_days": False})
    assert submit(employee).status_code == 201
    admin.put("/api/v1/admin/settings", json={"block_requests_on_non_working_days": True, "working_days": [5, 6, 0, 1, 2, 3]})
    assert submit(employee).status_code == 201  # Saturday is now a working day


def test_public_holidays_and_deadlines(portal):
    admin = portal.login("hr.admin@example.com")
    employee = portal.login("emp.one@example.com")
    admin.put("/api/v1/admin/settings", json={"public_holidays": ["2026-12-07"],
                                               "request_sla_working_days": {"salary": 1}})
    business_calendar.freeze(cairo(2026, 12, 7, 9))  # Monday, but a public holiday
    assert submit(employee).status_code == 409
    business_calendar.freeze(cairo(2026, 12, 3, 9))  # Thursday
    created = submit(employee).json()
    detail = admin.get(f"/api/v1/admin/requests/{created['id']}").json()
    # 1 working day after Thursday: skip Fri, Sat -> Sunday 09:00 Cairo (07:00 UTC).
    assert detail["due_at"].startswith("2026-12-06T07:00")
    # A category with no target gets no deadline.
    letter = employee.post("/api/v1/hr/services/hr-letter/requests", json={"message": "x"}).json()
    assert admin.get(f"/api/v1/admin/requests/{letter['id']}").json()["due_at"] is None


def test_add_working_days():
    from backend.policies import Policies

    policies = Policies()
    assert business_calendar.add_working_days(cairo(2026, 12, 3, 15), 2, policies) == cairo(2026, 12, 7, 15)
    # Submitted on Friday: the clock starts on Sunday morning.
    assert business_calendar.add_working_days(cairo(2026, 12, 4, 15), 1, policies) == cairo(2026, 12, 7, 0)


def test_settings_validation_and_audit(portal):
    admin = portal.login("hr.admin@example.com")
    settings = admin.get("/api/v1/admin/settings").json()
    assert settings["request_sla_working_days"]["value"]["holiday"] == 2
    assert settings["request_sla_working_days"]["provisional"] is True
    assert settings["working_days"]["value"] == [0, 1, 2, 3, 6]
    assert admin.put("/api/v1/admin/settings", json={"unknown": 1}).status_code == 422
    assert admin.put("/api/v1/admin/settings", json={"working_days": [9]}).status_code == 422
    assert admin.put("/api/v1/admin/settings", json={"document_allowed_types": ["exe"]}).status_code == 422
    assert admin.put("/api/v1/admin/settings", json={"request_sla_working_days": {"payroll": 1}}).status_code == 422
    updated = admin.put("/api/v1/admin/settings", json={"course_reminder_days": [1, 7, 7], "document_max_mb": 5}).json()
    assert updated["course_reminder_days"]["value"] == [7, 1]
    assert updated["document_max_mb"]["value"] == 5
    logs = admin.get("/api/v1/admin/audit-logs?action=settings.updated").json()
    assert logs["total"] == 1
    employee = portal.login("emp.one@example.com")
    assert employee.get("/api/v1/admin/settings").status_code == 403
    assert employee.put("/api/v1/admin/settings", json={"document_max_mb": 50}).status_code == 403


def test_validation_messages_are_arabic(portal):
    employee = portal.login("emp.one@example.com")
    response = employee.post("/api/v1/hr/services/salary/messages", json={})
    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == "هذا الحقل مطلوب."
    bad_dates = employee.post("/api/v1/hr/services/holidays/requests",
                              json={"start_date": "2026-12-10", "end_date": "2026-12-01", "reason": "x"})
    assert "تاريخ النهاية" in bad_dates.json()["detail"][0]["msg"]


def test_active_and_history_views(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    business_calendar.freeze(cairo(2026, 10, 1, 10))  # Thursday
    old = submit(employee).json()
    admin.post(f"/api/v1/admin/requests/{old['id']}/transition", json={"to_status": "responded", "message": "ok"})
    admin.post(f"/api/v1/admin/requests/{old['id']}/transition", json={"to_status": "resolved"})
    business_calendar.freeze(cairo(2026, 12, 3, 10))  # two months later
    recent = submit(employee).json()
    active = employee.get("/api/v1/requests?view=active").json()
    history = employee.get("/api/v1/requests?view=history").json()
    assert [r["id"] for r in active["items"]] == [recent["id"]]
    assert [r["id"] for r in history["items"]] == [old["id"]]
    assert employee.get("/api/v1/requests").json()["total"] == 2  # nothing is deleted
