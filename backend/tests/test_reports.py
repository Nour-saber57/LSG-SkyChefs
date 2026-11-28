import csv
import io
from datetime import timedelta

from backend import business_calendar


def test_admin_dashboard_uses_real_figures(portal):
    admin = portal.login("hr.admin@example.com")
    empty = admin.get("/api/v1/admin/dashboard").json()
    assert empty["employees"] == {"total": 2, "active": 2, "inactive": 0}
    assert empty["requests"]["total"] == 0 and empty["requests"]["average_processing_hours"] is None
    assert empty["courses"]["upcoming"] == 0

    employee = portal.login("emp.one@example.com")
    request_id = employee.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).json()["id"]
    employee.post("/api/v1/hr/services/hr-letter/requests", json={"message": "x"})
    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "under_review"})
    start = (business_calendar.today() + timedelta(days=4)).isoformat()
    admin.post("/api/v1/admin/courses", data={"title": "Course", "description": "x", "start_date": start, "location": "x"})
    admin.post(f"/api/v1/admin/employees/{portal.emp2_id}/deactivate")

    data = admin.get("/api/v1/admin/dashboard").json()
    assert data["employees"] == {"total": 2, "active": 1, "inactive": 1}
    assert data["requests"]["new_today"] == 2 and data["requests"]["pending"] == 1 and data["requests"]["under_review"] == 1
    assert data["requests"]["by_category"] == {"salary": 1, "hr_letter": 1}
    assert data["courses"]["upcoming"] == 1 and data["courses"]["no_response"] == 1
    actions = [a["action"] for a in data["recent_actions"]]
    assert "account.deactivated" in actions and not any(a.startswith("auth.") for a in actions)


def test_employee_dashboard(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = employee.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).json()["id"]
    admin.post(f"/api/v1/admin/requests/{request_id}/messages", json={"body": "Private", "internal": True})
    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "responded", "message": "Answer"})
    start = (business_calendar.today() + timedelta(days=2)).isoformat()
    admin.post("/api/v1/admin/courses", data={"title": "Course", "description": "x", "start_date": start, "location": "x"})
    admin.post("/api/v1/admin/activities", json={"title": "Not for you", "kind": "activity", "description": "x",
                                                  "start_date": start, "end_date": start, "location": "x",
                                                  "employee_ids": [portal.emp2_id]})
    data = employee.get("/api/v1/dashboard").json()
    assert data["name"] == "Employee One" and data["department"] == "العمليات"
    assert data["requests"] == {"total": 1, "open": 1, "completed": 0}
    assert [r["body"] for r in data["recent_responses"]] == ["Answer"]  # internal note excluded
    assert [c["title"] for c in data["upcoming_courses"]] == ["Course"]
    assert data["upcoming_activities"] == []
    assert data["unread_notifications"] >= 2
    assert admin.get("/api/v1/dashboard").status_code == 403


def test_reports_and_csv_export(portal):
    admin = portal.login("hr.admin@example.com")
    employee = portal.login("emp.one@example.com")
    # A message beginning with "=" must not become a spreadsheet formula.
    portal.add_user("=HYPERLINK(1)", "=cmd|' /C calc'!A0")
    request_id = employee.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).json()["id"]
    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "responded", "message": "ok"})
    report = admin.get("/api/v1/admin/reports/requests").json()
    salary = next(c for c in report["categories"] if c["category"] == "salary")
    assert salary["total"] == 1 and salary["by_status"] == {"responded": 1} and salary["label"] == "استفسار راتب"
    assert report["decisions_by_admin"] == [{"name": "Hana Admin", "count": 1}]

    exported = admin.get("/api/v1/admin/reports/requests.csv")
    assert exported.headers["content-type"].startswith("text/csv")
    text = exported.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][0] == "الرقم المرجعي" and rows[1][2] == "تم الرد" and rows[1][10] == "Hana Admin"
    assert employee.get("/api/v1/admin/reports/requests.csv").status_code == 403

    from backend.reports import _csv_safe
    assert _csv_safe("=SUM(A1)") == "'=SUM(A1)" and _csv_safe("Normal") == "Normal"
