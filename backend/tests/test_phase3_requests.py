"""Phase 3: HR permissions and the new request services (salary certificate,
embassy letter, insurance letter, job title letter, medical certificate).
Synthetic data only."""

import csv
import io
from datetime import timedelta

from sqlalchemy import select

from backend import business_calendar
from backend.audit import AuditLog
from backend.automation import scans
from backend.automation.jobs import NotificationDelivery
from backend.database import User
from backend.hr_requests.models import HRRequest, RequestEvent
from backend.notifications import Notification

PDF = b"%PDF-1.4 synthetic test certificate\n%%EOF"


def set_permissions(portal, user_id, permissions):
    with portal.factory() as db:
        db.get(User, user_id).permissions = permissions
        db.commit()


def notifications_of(portal, user_id):
    with portal.factory() as db:
        return list(db.scalars(select(Notification).where(Notification.user_id == user_id).order_by(Notification.id)))


def submit_medical(client, files=(("cert.pdf", PDF),), **form):
    return client.post("/api/v1/hr/services/medical-certificate/requests",
                       files=[("files", (name, data, "application/pdf")) for name, data in files], data=form)


# ----------------------------------------------------------------------
# Salary certificate: acknowledgement, duplicate prevention, ready, collected
# ----------------------------------------------------------------------


def test_salary_certificate_full_cycle(portal):
    emp = portal.login("emp.one@example.com")
    hr = portal.login("hr.admin@example.com")
    response = emp.post("/api/v1/hr/services/salary-certificate/requests", json={"purpose": "بنك"})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["reference"].startswith("SCT-")
    assert "تم استلام طلب مفردات المرتب بنجاح" in body["confirmation"]
    request_id = body["id"]

    # 48 working hours target from a working-day 10:00 submission.
    with portal.factory() as db:
        entry = db.get(HRRequest, request_id)
        expected = business_calendar.add_target(entry.created_at, 48, "working_hours", business_calendar_policies(db))
        assert entry.due_at == expected

    # Only one open salary certificate request at a time.
    again = emp.post("/api/v1/hr/services/salary-certificate/requests", json={})
    assert again.status_code == 409
    assert body["reference"] in again.json()["detail"]

    # Never ready automatically: HR moves it explicitly.
    def move(to, message=None):
        return hr.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": to, "message": message})

    assert move("ready_for_collection").status_code == 409  # must be reviewed first
    assert move("under_review").status_code == 200
    assert move("ready_for_collection").status_code == 200
    ready = [n for n in notifications_of(portal, portal.emp1_id) if n.kind == "request.status_changed"][-1]
    assert "يرجى التوجه إلى قسم الموارد البشرية للاستلام" in ready.body
    assert move("collected").status_code == 200
    with portal.factory() as db:
        entry = db.get(HRRequest, request_id)
        assert entry.status == "collected" and entry.completed_at is not None
    # Closed: a new one may be requested.
    assert emp.post("/api/v1/hr/services/salary-certificate/requests", json={}).status_code == 201


def business_calendar_policies(db):
    from backend.policies import get_policies

    return get_policies(db)


def test_ready_template_is_configurable(portal):
    hr = portal.login("hr.admin@example.com")
    response = hr.put("/api/v1/admin/settings", json={
        "message_templates": {"ready.salary_certificate": "جاهز {reference} — نص تجريبي"}})
    assert response.status_code == 200, response.text
    bad = hr.put("/api/v1/admin/settings", json={
        "message_templates": {"ready.salary_certificate": "نص {name}"}})
    assert bad.status_code == 422
    emp = portal.login("emp.one@example.com")
    request_id = emp.post("/api/v1/hr/services/salary-certificate/requests", json={}).json()["id"]
    hr.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "under_review"})
    hr.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "ready_for_collection"})
    ready = [n for n in notifications_of(portal, portal.emp1_id) if n.kind == "request.status_changed"][-1]
    assert ready.body.startswith("جاهز SCT-") and "نص تجريبي" in ready.body


# ----------------------------------------------------------------------
# Embassy letter: appointment validation, clarification loop, approval
# ----------------------------------------------------------------------


def test_embassy_letter_validation_and_clarification(portal):
    emp = portal.login("emp.one@example.com")
    hr = portal.login("hr.admin@example.com")
    today = business_calendar.today()
    url = "/api/v1/hr/services/embassy-letter/requests"
    past = emp.post(url, json={"embassy": "سفارة تجريبية", "appointment_date": (today - timedelta(days=1)).isoformat(),
                               "appointment_time": "10:30"})
    assert past.status_code == 422
    bad_time = emp.post(url, json={"embassy": "سفارة تجريبية", "appointment_date": today.isoformat(),
                                   "appointment_time": "25:00"})
    assert bad_time.status_code == 422
    created = emp.post(url, json={"embassy": "سفارة تجريبية", "appointment_date": (today + timedelta(days=10)).isoformat(),
                                  "appointment_time": "09:15", "purpose": "سياحة"})
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]
    upload = emp.post(f"/api/v1/requests/{request_id}/documents", files={"file": ("passport.pdf", PDF, "application/pdf")})
    assert upload.status_code == 201

    detail = hr.get(f"/api/v1/admin/requests/{request_id}").json()
    assert detail["details"]["appointment_time"] == "09:15"

    # The employee can only reply when HR asked for clarification.
    assert emp.post(f"/api/v1/requests/{request_id}/reply", json={"body": "مرحبا"}).status_code == 409
    hr.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "under_review"})
    no_msg = hr.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "awaiting_clarification"})
    assert no_msg.status_code == 422
    asked = hr.post(f"/api/v1/admin/requests/{request_id}/transition",
                    json={"to_status": "awaiting_clarification", "message": "يرجى إرفاق صورة جواز السفر كاملة"})
    assert asked.status_code == 200
    assert emp.get(f"/api/v1/requests/{request_id}").json()["can_reply"] is True
    reply = emp.post(f"/api/v1/requests/{request_id}/reply", json={"body": "تم إرفاق الصورة"})
    assert reply.status_code == 200, reply.text
    assert emp.get(f"/api/v1/requests/{request_id}").json()["status"] == "under_review"
    assert any(n.kind == "request.clarified" for n in notifications_of(portal, portal.admin_id))

    for status in ("approved", "ready_for_collection", "collected"):
        assert hr.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": status}).status_code == 200


# ----------------------------------------------------------------------
# Insurance letter and job title letter
# ----------------------------------------------------------------------


def test_insurance_letter_takes_employee_number_from_account(portal):
    emp = portal.login("E1002")
    hr = portal.login("hr.admin@example.com")
    spoofed = emp.post("/api/v1/hr/services/insurance-letter/requests",
                       json={"employee_number": "E9999", "message": "x"})
    assert spoofed.status_code == 422  # unknown field refused
    created = emp.post("/api/v1/hr/services/insurance-letter/requests", json={"message": "للتقديم على قرض"})
    assert created.status_code == 201
    detail = hr.get(f"/api/v1/admin/requests/{created.json()['id']}").json()
    assert detail["details"]["employee_number"] == "E1002"


def test_job_title_letter_is_one_click_and_does_not_change_title(portal):
    with portal.factory() as db:
        db.get(User, portal.emp2_id).job_title = "طاهٍ"
        db.commit()
    emp = portal.login("E1002")
    url = "/api/v1/hr/services/job-title-letter/requests"
    assert emp.post(url, json={"job_title": "مدير"}).status_code == 422
    first = emp.post(url)
    assert first.status_code == 201, first.text
    assert emp.post(url).status_code == 409  # duplicate prevention
    with portal.factory() as db:
        assert db.get(User, portal.emp2_id).job_title == "طاهٍ"


# ----------------------------------------------------------------------
# Medical certificate: sensitive handling
# ----------------------------------------------------------------------


def test_medical_certificate_requires_a_valid_file(portal):
    emp = portal.login("emp.one@example.com")
    assert emp.post("/api/v1/hr/services/medical-certificate/requests", data={"notes": "x"}).status_code == 422
    fake = submit_medical(emp, files=(("cert.pdf", b"not a pdf"),))
    assert fake.status_code == 415
    with portal.factory() as db:
        assert db.scalar(select(HRRequest.id).where(HRRequest.category == "medical_certificate")) is None
    bad_range = submit_medical(emp, absence_start="2026-12-10", absence_end="2026-12-08")
    assert bad_range.status_code == 422


def test_medical_certificate_is_restricted(portal):
    emp = portal.login("emp.one@example.com")
    hr_standard = portal.login("hr.admin@example.com")  # standard set: no medical
    portal_medical = portal.add_user("hr.medical@example.com", "Mona Medical", role="admin")
    set_permissions(portal, portal_medical, ["medical"])
    hr_medical = portal.login("hr.medical@example.com")

    created = submit_medical(emp, notes="ملاحظة خاصة", absence_start="2026-12-06", absence_end="2026-12-07")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["reference"].startswith("MED-")
    assert "تم استلام الشهادة المرضية بنجاح، وسيتم مراجعتها خلال 24 ساعة" in body["confirmation"]
    request_id = body["id"]

    # Standard HR: not listed, not counted, not reachable (404), file not downloadable.
    listed = hr_standard.get("/api/v1/admin/requests").json()
    assert all(item["category"] != "medical_certificate" for item in listed["items"])
    assert hr_standard.get(f"/api/v1/admin/requests/{request_id}").status_code == 404
    assert hr_standard.post(f"/api/v1/admin/requests/{request_id}/transition",
                            json={"to_status": "under_review"}).status_code == 404
    docs = hr_medical.get(f"/api/v1/admin/requests/{request_id}").json()["documents"]
    assert len(docs) == 1
    assert hr_standard.get(docs[0]["download_url"]).status_code == 404
    assert all(d["request_id"] != request_id for d in hr_standard.get("/api/v1/admin/documents").json()["items"])
    assert hr_standard.get("/api/v1/admin/dashboard").json()["requests"]["by_category"].get("medical_certificate") is None

    # Medical HR sees and downloads it; only they were notified.
    assert hr_medical.get(docs[0]["download_url"]).status_code == 200
    assert not [n for n in notifications_of(portal, portal.admin_id) if "MED-" in n.title]
    medical_notes = notifications_of(portal, portal_medical)
    assert medical_notes and all(n.kind.startswith("private.") and n.body == "" for n in medical_notes)

    # Employee notification: generic kind, acknowledgement text only (no notes).
    employee_notes = [n for n in notifications_of(portal, portal.emp1_id) if "MED-" in n.title]
    assert employee_notes[0].kind == "private.request.created"
    assert "ملاحظة خاصة" not in employee_notes[0].body

    # Audit: own entity type, hidden from HR without the permission, no file names or notes.
    with portal.factory() as db:
        entries = list(db.scalars(select(AuditLog).where(AuditLog.entity_type.in_(["medical_certificate", "medical_document"]))))
        assert entries
        for entry in entries:
            assert "cert.pdf" not in str(entry.details) and "ملاحظة" not in str(entry.details)
    standard_log = hr_standard.get("/api/v1/admin/audit-logs")
    assert standard_log.status_code == 200
    assert all(item["entity_type"] not in ("medical_certificate", "medical_document")
               for item in standard_log.json()["items"])

    # Review: accept is final, never automatic.
    for status in ("under_review", "accepted"):
        assert hr_medical.post(f"/api/v1/admin/requests/{request_id}/transition",
                               json={"to_status": status}).status_code == 200

    # Standard HR cannot be assigned a medical request.
    second = submit_medical(emp).json()["id"]
    refused = hr_medical.post(f"/api/v1/admin/requests/{second}/assign", json={"assignee_id": portal.admin_id})
    assert refused.status_code == 422


def test_medical_certificate_accepted_on_non_working_day(portal):
    day = business_calendar.today()
    while day.weekday() != 4:  # Friday: weekend
        day += timedelta(days=1)
    business_calendar.freeze(business_calendar.day_start(day) + 10 * 3600)
    emp = portal.login("emp.one@example.com")
    assert emp.post("/api/v1/hr/services/salary-certificate/requests", json={}).status_code == 409
    assert submit_medical(emp).status_code == 201


def test_private_notifications_are_generic_in_email(portal, monkeypatch):
    portal_medical = portal.add_user("hr.medical@example.com", "Mona Medical", role="admin",
                                     email="medical.hr@example.com")
    set_permissions(portal, portal_medical, ["medical"])
    monkeypatch.setenv("EMAIL_DELIVERY", "log")
    sent = []
    from backend.automation import delivery

    class Recorder:
        def send(self, destination, title, body):
            sent.append((destination, title, body))
            return "simulated"

    monkeypatch.setattr(delivery, "channel_modes", lambda: {"email": "log", "sms": "off"})
    monkeypatch.setattr(delivery, "adapter_for", lambda channel: Recorder() if channel == "email" else None)
    with portal.factory() as db:
        scans.dispatch_deliveries(db, {})  # first run sets the cursor
    emp = portal.login("emp.one@example.com")
    reference = submit_medical(emp, notes="سري").json()["reference"]
    with portal.factory() as db:
        scans.dispatch_deliveries(db, {})
        assert db.scalar(select(NotificationDelivery.id)) is not None
    assert sent
    for _, title, body in sent:
        assert reference not in title and "سري" not in body
        assert "يرجى تسجيل الدخول" in body


# ----------------------------------------------------------------------
# Overdue automation: recorded once, permission-scoped, optional employee note
# ----------------------------------------------------------------------


def test_overdue_scan_records_event_and_respects_permissions(portal):
    portal_medical = portal.add_user("hr.medical@example.com", "Mona Medical", role="admin")
    set_permissions(portal, portal_medical, ["medical"])
    hr = portal.login("hr.admin@example.com")
    hr_medical = portal.login("hr.medical@example.com")
    hr.put("/api/v1/admin/settings", json={"notify_employee_when_overdue": True})
    emp = portal.login("emp.one@example.com")
    salary_id = emp.post("/api/v1/hr/services/salary-certificate/requests", json={}).json()["id"]
    medical_id = submit_medical(emp).json()["id"]
    assert hr_medical.get(f"/api/v1/admin/requests/{medical_id}").status_code == 200

    business_calendar.freeze(business_calendar.now() + 10 * 86400)
    with portal.factory() as db:
        scans.overdue_requests(db, {})
        scans.overdue_requests(db, {})  # idempotent
        events = list(db.scalars(select(RequestEvent).where(RequestEvent.kind == "overdue")))
        assert sorted(e.request_id for e in events) == sorted([salary_id, medical_id])
    standard = [n for n in notifications_of(portal, portal.admin_id) if n.kind.endswith("request.overdue")]
    medical = [n for n in notifications_of(portal, portal_medical) if n.kind.endswith("request.overdue")]
    assert [n.kind for n in standard] == ["request.overdue"]  # salary only
    assert [n.kind for n in medical] == ["private.request.overdue"]
    assert "Employee One" not in medical[0].body
    delayed = [n for n in notifications_of(portal, portal.emp1_id) if n.kind == "request.delayed"]
    assert len(delayed) == 2


# ----------------------------------------------------------------------
# Permissions administration
# ----------------------------------------------------------------------


def test_permission_management_rules(portal):
    hr = portal.login("hr.admin@example.com")
    # Standard set has no access_admin.
    assert hr.get("/api/v1/admin/permissions").status_code == 403
    assert "medical" not in hr.get("/api/v1/me").json()["permissions"]
    set_permissions(portal, portal.admin_id, ["access_admin", "requests"])
    hr = portal.login("hr.admin@example.com")
    catalog = hr.get("/api/v1/admin/permissions").json()
    assert {"key": "medical", "sensitive": True, "standard": False} in catalog["catalog"]
    # Never on oneself.
    assert hr.put(f"/api/v1/admin/permissions/{portal.admin_id}", json={"permissions": ["medical"]}).status_code == 403
    assert hr.put(f"/api/v1/admin/permissions/{portal.admin2_id}", json={"permissions": ["nope"]}).status_code == 422
    granted = hr.put(f"/api/v1/admin/permissions/{portal.admin2_id}", json={"permissions": ["requests", "medical"]})
    assert granted.status_code == 200 and granted.json()["permissions"] == ["medical", "requests"]
    second = portal.login("hr.second@example.com")
    assert second.get("/api/v1/admin/employees").status_code == 403
    assert second.get("/api/v1/admin/audit-logs").status_code == 403
    assert second.get("/api/v1/admin/requests").status_code == 200
    # Back to the standard set.
    reset = hr.put(f"/api/v1/admin/permissions/{portal.admin2_id}", json={"permissions": None})
    assert reset.json()["standard"] is True
    with portal.factory() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.action == "permissions.updated")) is not None
    # CSRF required.
    hr.headers.pop("X-CSRF-Token")
    assert hr.put(f"/api/v1/admin/permissions/{portal.admin2_id}", json={"permissions": None}).status_code == 403


def test_employee_cannot_reach_admin_or_others_requests(portal):
    emp1 = portal.login("emp.one@example.com")
    emp2 = portal.login("E1002")
    request_id = submit_medical(emp1).json()["id"]
    assert emp2.get(f"/api/v1/requests/{request_id}").status_code == 404
    assert emp2.get("/api/v1/admin/requests").status_code == 403
    docs = emp1.get(f"/api/v1/requests/{request_id}").json()["documents"]
    assert emp1.get(docs[0]["download_url"]).status_code == 200
    assert emp2.get(docs[0]["download_url"]).status_code == 404


def test_within_target_counts_hr_decision_not_collection(portal):
    """A document marked ready before its deadline is on time even if the
    employee collects it after the deadline (synthetic data)."""
    employee = portal.login("emp.one@example.com")
    hr = portal.login("hr.admin@example.com")
    request_id = employee.post("/api/v1/hr/services/salary-certificate/requests", json={"purpose": "bank"}).json()["id"]
    for to in ("under_review", "ready_for_collection", "collected"):
        assert hr.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": to}).status_code == 200
    with portal.factory() as db:
        entry = db.get(HRRequest, request_id)
        # Ready one hour before the deadline, collected two days after it.
        entry.decided_at = entry.due_at - 3600
        entry.completed_at = entry.due_at + 2 * 86400
        db.commit()
    stats = hr.get("/api/v1/admin/dashboard").json()["requests"]
    assert stats["closed_with_target"] == 1 and stats["within_target_percent"] == 100
    row = next(c for c in hr.get("/api/v1/admin/reports/requests").json()["categories"] if c["category"] == "salary_certificate")
    assert row["late"] == 0 and row["within_target_percent"] == 100
    rows = list(csv.reader(io.StringIO(hr.get("/api/v1/admin/reports/requests.csv").content.decode("utf-8-sig"))))
    assert rows[0][-1] == "ضمن الموعد المستهدف" and rows[1][-1] == "نعم"


def test_dashboard_case_counts_follow_permissions(portal):
    hr = portal.login("hr.admin@example.com")
    cases = hr.get("/api/v1/admin/dashboard").json()["cases"]
    # Standard HR: contracts yes; complaints and disciplinary are sensitive.
    assert set(cases) == {"contracts"}
