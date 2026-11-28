import re
import time

from sqlalchemy import select, update

from backend.audit import AuditLog
from backend.hr_requests.models import HRRequest
from backend.notifications import Notification


def submit_salary(client, message="Why is my payslip lower this month?"):
    response = client.post("/api/v1/hr/services/salary/messages", json={"message": message})
    assert response.status_code == 201, response.text
    return response.json()


def submit_holiday(client, start="2026-12-20", end="2026-12-24", reason="Family visit"):
    return client.post(
        "/api/v1/hr/services/holidays/requests",
        json={"start_date": start, "end_date": end, "reason": reason},
    )


def test_submission_creates_tracked_request(portal):
    employee = portal.login("emp.one@example.com")
    result = submit_salary(employee)
    assert re.fullmatch(r"SAL-\d{4}-\d{6}", result["reference"])
    assert result["status"] == "pending"
    assert result["reference"] in result["confirmation"]

    detail = employee.get(f"/api/v1/requests/{result['id']}").json()
    assert detail["status"] == "pending"
    assert detail["can_cancel"] is True
    assert [e["kind"] for e in detail["timeline"]] == ["created"]

    admin = portal.login("hr.admin@example.com")
    inbox = admin.get("/api/v1/admin/requests").json()
    assert inbox["total"] == 1
    assert inbox["items"][0]["employee"]["name"] == "Employee One"


def test_all_services_create_requests(portal):
    employee = portal.login("emp.one@example.com")
    assert employee.post("/api/v1/hr/services/hr-letter/requests", json={"message": "Salary certificate"}).status_code == 201
    assert submit_holiday(employee).status_code == 201
    assert employee.post(
        "/api/v1/hr/services/insurance/requests", json={"employee_code": "123", "message": "Add my child"}
    ).status_code == 201
    assert employee.post(
        "/api/v1/hr/services/insurance/changes", json={"message": "Change my plan"}
    ).status_code == 201
    categories = {r["category"] for r in employee.get("/api/v1/requests").json()["items"]}
    assert categories == {"hr_letter", "holiday", "insurance", "insurance_change"}


def test_insurance_request_is_tied_to_signed_in_account(portal):
    employee = portal.login("emp.one@example.com")
    created = employee.post(
        "/api/v1/hr/services/insurance/requests", json={"employee_code": "99999", "message": "Question"}
    ).json()
    admin = portal.login("hr.admin@example.com")
    detail = admin.get(f"/api/v1/admin/requests/{created['id']}").json()
    assert detail["employee"]["identity"] == "emp.one@example.com"
    assert detail["details"]["account_identity"] == "emp.one@example.com"
    assert detail["details"]["employee_code_provided"] == "99999"


def test_request_ownership_is_enforced(portal):
    one = portal.login("emp.one@example.com")
    two = portal.login("e1002")
    created = submit_salary(one)
    assert two.get(f"/api/v1/requests/{created['id']}").status_code == 404
    assert two.post(f"/api/v1/requests/{created['id']}/cancel").status_code == 404
    assert two.get("/api/v1/requests").json()["total"] == 0


def test_salary_inquiry_full_lifecycle(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = submit_salary(employee)["id"]

    detail = admin.get(f"/api/v1/admin/requests/{request_id}").json()
    assert detail["allowed_transitions"] == ["responded", "under_review"]

    assert admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "under_review"}).status_code == 200
    # A response must carry a message.
    assert admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "responded"}).status_code == 422
    responded = admin.post(
        f"/api/v1/admin/requests/{request_id}/transition",
        json={"to_status": "responded", "message": "The difference is the annual insurance deduction."},
    )
    assert responded.status_code == 200
    admin.post(
        f"/api/v1/admin/requests/{request_id}/messages",
        json={"body": "Checked with payroll team (internal).", "internal": True},
    )
    resolved = admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "resolved"}).json()
    assert resolved["status"] == "resolved"
    assert resolved["completed_at"] is not None
    assert resolved["allowed_transitions"] == []

    seen = employee.get(f"/api/v1/requests/{request_id}").json()
    assert seen["status"] == "resolved"
    bodies = [e["body"] for e in seen["timeline"]]
    assert "The difference is the annual insurance deduction." in bodies
    # Private HR notes and staff names never reach the employee.
    assert "Checked with payroll team (internal)." not in str(seen)
    assert "Hana Admin" not in str(seen)
    assert {e["actor_name"] for e in seen["timeline"]} <= {"You", "HR"}


def test_holiday_approval_and_rejection(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    first = submit_holiday(employee).json()
    second = submit_holiday(employee, "2027-01-10", "2027-01-11").json()

    # Approval requires a review step first.
    assert admin.post(f"/api/v1/admin/requests/{first['id']}/transition", json={"to_status": "approved"}).status_code == 409
    admin.post(f"/api/v1/admin/requests/{first['id']}/transition", json={"to_status": "under_review"})
    approved = admin.post(
        f"/api/v1/admin/requests/{first['id']}/transition", json={"to_status": "approved", "message": "Enjoy."}
    )
    assert approved.json()["status"] == "approved"
    assert approved.json()["allowed_transitions"] == ["completed"]

    admin.post(f"/api/v1/admin/requests/{second['id']}/transition", json={"to_status": "under_review"})
    assert admin.post(f"/api/v1/admin/requests/{second['id']}/transition", json={"to_status": "rejected"}).status_code == 422
    rejected = admin.post(
        f"/api/v1/admin/requests/{second['id']}/transition",
        json={"to_status": "rejected", "message": "Peak operations period."},
    ).json()
    assert rejected["status"] == "rejected"
    # Closed requests cannot be reopened or replied to.
    assert admin.post(f"/api/v1/admin/requests/{second['id']}/transition", json={"to_status": "approved"}).status_code == 409
    assert admin.post(f"/api/v1/admin/requests/{second['id']}/messages", json={"body": "hi"}).status_code == 409


def test_unknown_status_is_rejected(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = submit_salary(employee)["id"]
    assert admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "deleted"}).status_code == 409


def test_holiday_validation(portal):
    employee = portal.login("emp.one@example.com")
    assert submit_holiday(employee, "2026-12-10", "2026-12-01").status_code == 422
    assert submit_holiday(employee, "2026-12-01", "2028-12-01").status_code == 422
    assert submit_holiday(employee, "2026-12-20", "2026-12-24").status_code == 201
    overlap = submit_holiday(employee, "2026-12-24", "2026-12-26")
    assert overlap.status_code == 409
    assert "HOL-" in overlap.json()["detail"]
    # Another employee may take the same dates.
    assert submit_holiday(portal.login("e1002"), "2026-12-24", "2026-12-26").status_code == 201


def test_employee_can_cancel_only_pending_requests(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    first = submit_salary(employee)["id"]
    second = submit_salary(employee, "Another question")["id"]
    cancelled = employee.post(f"/api/v1/requests/{first}/cancel")
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["can_cancel"] is False
    admin.post(f"/api/v1/admin/requests/{second}/transition", json={"to_status": "under_review"})
    assert employee.post(f"/api/v1/requests/{second}/cancel").status_code == 409
    # HR cannot cancel on the employee's behalf.
    third = submit_salary(employee, "Third")["id"]
    assert admin.post(f"/api/v1/admin/requests/{third}/transition", json={"to_status": "cancelled"}).status_code == 409


def test_assignment(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = submit_salary(employee)["id"]
    assert admin.post(f"/api/v1/admin/requests/{request_id}/assign", json={"assignee_id": portal.emp2_id}).status_code == 422
    assigned = admin.post(f"/api/v1/admin/requests/{request_id}/assign", json={"assignee_id": portal.admin2_id}).json()
    assert assigned["assigned_to"]["name"] == "Omar Admin"
    second_admin = portal.login("hr.second@example.com")
    mine = second_admin.get("/api/v1/admin/requests?assigned=me").json()
    assert [r["id"] for r in mine["items"]] == [request_id]
    assert admin.get("/api/v1/admin/requests?assigned=unassigned").json()["total"] == 0
    # The assignee is notified; assignment is internal and hidden from the employee.
    titles = [n["title"] for n in second_admin.get("/api/v1/notifications").json()["items"]]
    assert any("assigned" in t for t in titles)
    assert "assigned" not in [e["kind"] for e in employee.get(f"/api/v1/requests/{request_id}").json()["timeline"]]


def test_priority_deadline_and_overdue(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = submit_salary(employee)["id"]
    updated = admin.patch(
        f"/api/v1/admin/requests/{request_id}",
        json={"priority": "urgent", "due_at": "2020-01-01T09:00:00+02:00"},
    ).json()
    assert updated["priority"] == "urgent"
    assert updated["overdue"] is True
    assert admin.get("/api/v1/admin/requests?overdue=true").json()["total"] == 1
    assert admin.get("/api/v1/admin/requests/stats").json()["overdue"] == 1
    # Once answered, the request is no longer overdue.
    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "responded", "message": "Done"})
    assert admin.get("/api/v1/admin/requests?overdue=true").json()["total"] == 0
    assert admin.patch(f"/api/v1/admin/requests/{request_id}", json={"priority": "extreme"}).status_code == 422


def test_sla_sets_deadline(portal, tmp_path):
    from fastapi.testclient import TestClient

    from backend.login.main import create_app
    from backend.tests.conftest import Portal, make_settings

    app = create_app(make_settings(tmp_path / "sla", request_sla_hours={"salary": 48}))
    (tmp_path / "sla").mkdir()
    with TestClient(app):
        p = Portal(app)
        p.add_user("sla@example.com", "SLA Employee")
        created = submit_salary(p.login("sla@example.com"))
        with p.factory() as db:
            entry = db.get(HRRequest, created["id"])
            assert entry.due_at - entry.created_at == 48 * 3600


def test_admin_filters_and_search(portal):
    one = portal.login("emp.one@example.com")
    two = portal.login("e1002")
    admin = portal.login("hr.admin@example.com")
    submit_salary(one, "Overtime 100% question")
    submit_holiday(two)
    assert admin.get("/api/v1/admin/requests?category=holiday").json()["total"] == 1
    assert admin.get("/api/v1/admin/requests?q=employee%20two").json()["total"] == 1
    # Wildcards are treated literally, and user text never becomes SQL.
    assert admin.get("/api/v1/admin/requests?q=100%25").json()["total"] == 1
    assert admin.get("/api/v1/admin/requests?q=%27%20OR%201%3D1%20--").json()["total"] == 0
    assert admin.get("/api/v1/admin/requests?status=open").json()["total"] == 2
    page = admin.get("/api/v1/admin/requests?page_size=1&page=2").json()
    assert page["total"] == 2 and len(page["items"]) == 1
    assert one.get("/api/v1/requests?category=holiday").json()["total"] == 0


def test_employee_summary_and_filters(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    first = submit_salary(employee)["id"]
    submit_salary(employee, "Second")
    admin.post(f"/api/v1/admin/requests/{first}/transition", json={"to_status": "responded", "message": "ok"})
    admin.post(f"/api/v1/admin/requests/{first}/transition", json={"to_status": "resolved"})
    assert employee.get("/api/v1/requests/summary").json() == {
        "total": 2, "open": 1, "completed": 1, "by_status": {"pending": 1, "resolved": 1}
    }
    assert employee.get("/api/v1/requests?status=resolved").json()["total"] == 1
    assert employee.get("/api/v1/requests?submitted_from=2000-01-01&submitted_to=2000-01-02").json()["total"] == 0


def test_notifications_flow(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = submit_salary(employee)["id"]

    acknowledgment = employee.get("/api/v1/notifications").json()
    assert acknowledgment["unread"] == 1
    assert "received" in acknowledgment["items"][0]["title"]
    assert admin.get("/api/v1/notifications/unread-count").json()["unread"] == 1
    assert portal.login("hr.second@example.com").get("/api/v1/notifications/unread-count").json()["unread"] == 1

    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "responded", "message": "Answer"})
    admin.post(f"/api/v1/admin/requests/{request_id}/messages", json={"body": "Private", "internal": True})
    items = employee.get("/api/v1/notifications").json()["items"]
    assert len(items) == 2  # internal note does not notify the employee
    assert items[0]["title"].startswith("HR responded to your request SAL-")
    assert items[0]["body"] == "Answer"

    # Ownership: another user cannot mark this notification read.
    other = portal.login("e1002")
    assert other.post(f"/api/v1/notifications/{items[0]['id']}/read").status_code == 404
    assert employee.post(f"/api/v1/notifications/{items[0]['id']}/read").status_code == 204
    assert employee.get("/api/v1/notifications/unread-count").json()["unread"] == 1
    employee.post("/api/v1/notifications/read-all")
    assert employee.get("/api/v1/notifications?unread_only=true").json()["total"] == 0


def test_notification_dedupe(portal):
    from backend.notifications import notify

    with portal.factory() as db:
        assert notify(db, portal.emp1_id, "test", "Reminder", dedupe_key="reminder:1") is not None
        db.commit()
        assert notify(db, portal.emp1_id, "test", "Reminder", dedupe_key="reminder:1") is None
        db.commit()
        assert len(db.scalars(select(Notification).where(Notification.dedupe_key == "reminder:1")).all()) == 1


def test_concurrent_change_is_detected(portal):
    from backend.database import User
    from backend.hr_requests.service import RequestService

    employee = portal.login("emp.one@example.com")
    request_id = submit_salary(employee)["id"]
    service = RequestService()
    with portal.factory() as stale_db, portal.factory() as other_db:
        stale = stale_db.get(HRRequest, request_id)
        admin = stale_db.get(User, portal.admin_id)
        other_db.execute(update(HRRequest).where(HRRequest.id == request_id).values(status="under_review"))
        other_db.commit()
        try:
            service.transition(stale_db, stale, admin, "under_review")
        except Exception as error:  # noqa: BLE001
            assert getattr(error, "status_code", None) == 409
        else:
            raise AssertionError("stale update was accepted")


def test_actions_are_audited(portal):
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = submit_salary(employee)["id"]
    admin.post(f"/api/v1/admin/requests/{request_id}/assign", json={"assignee_id": portal.admin_id})
    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "responded", "message": "Secret salary detail"})
    with portal.factory() as db:
        actions = [a.action for a in db.scalars(select(AuditLog).order_by(AuditLog.id))]
    assert {"request.created", "request.assigned", "request.responded"} <= set(actions)
    logs = admin.get("/api/v1/admin/audit-logs?action=request.responded").json()
    assert logs["total"] == 1
    assert logs["items"][0]["actor_name"] == "Hana Admin"
    # Message bodies are not copied into the audit log.
    assert "Secret salary detail" not in str(admin.get("/api/v1/admin/audit-logs").json())


def test_stats_use_real_data(portal):
    admin = portal.login("hr.admin@example.com")
    empty = admin.get("/api/v1/admin/requests/stats").json()
    assert empty["total"] == 0 and empty["average_processing_hours"] is None
    employee = portal.login("emp.one@example.com")
    request_id = submit_salary(employee)["id"]
    submit_holiday(employee)
    with portal.factory() as db:
        db.execute(update(HRRequest).where(HRRequest.id == request_id).values(created_at=int(time.time()) - 7200))
        db.commit()
    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "responded", "message": "x"})
    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "resolved"})
    stats = admin.get("/api/v1/admin/requests/stats").json()
    assert stats["total"] == 2 and stats["open"] == 1 and stats["completed"] == 1
    assert stats["by_category"] == {"salary": 1, "holiday": 1}
    assert stats["average_processing_hours"] == 2.0
    assert sum(day["count"] for day in stats["trend"]) == 2
