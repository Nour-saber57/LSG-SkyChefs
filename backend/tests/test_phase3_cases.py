"""Phase 3: contract renewals, disciplinary notices and complaints.
Synthetic data only."""

from datetime import timedelta

from sqlalchemy import select

from backend import business_calendar
from backend.audit import AuditLog
from backend.automation import scans
from backend.database import User
from backend.notifications import Notification

PDF = b"%PDF-1.4 synthetic case file\n%%EOF"


def grant(portal, user_id, permissions):
    with portal.factory() as db:
        db.get(User, user_id).permissions = permissions
        db.commit()


def notes_of(portal, user_id):
    with portal.factory() as db:
        return list(db.scalars(select(Notification).where(Notification.user_id == user_id).order_by(Notification.id)))


def day(offset):
    return (business_calendar.today() + timedelta(days=offset)).isoformat()


# ----------------------------------------------------------------------
# Contract renewals
# ----------------------------------------------------------------------


def test_contract_renewal_cycle(portal):
    hr = portal.login("hr.admin@example.com")  # standard set includes contracts
    emp = portal.login("emp.one@example.com")
    people = hr.get("/api/v1/admin/people?q=Employee").json()
    assert {p["id"] for p in people} == {portal.emp1_id, portal.emp2_id}

    created = hr.post("/api/v1/admin/contracts", json={"employee_ids": [portal.emp1_id, portal.emp2_id],
                                                        "contract_end_date": day(45), "message": "موعد المراجعة الأحد"})
    assert created.status_code == 201, created.text
    cases = created.json()["created"]
    assert len(cases) == 2 and all(c["status"] == "pending" for c in cases)
    case_id = next(c["id"] for c in cases if c["employee"]["id"] == portal.emp1_id)
    # One open case per employee.
    again = hr.post("/api/v1/admin/contracts", json={"employee_ids": [portal.emp1_id]}).json()
    assert again["created"] == [] and again["skipped"][0]["id"] == portal.emp1_id

    # Not visible to the employee until HR sends the notice.
    assert emp.get("/api/v1/contracts").json() == []
    assert emp.get(f"/api/v1/contracts/{case_id}").status_code == 404
    sent = hr.post(f"/api/v1/admin/contracts/{case_id}/notify")
    assert sent.status_code == 200 and sent.json()["status"] == "notified"
    notice = [n for n in notes_of(portal, portal.emp1_id) if n.kind == "contract.notice"][0]
    assert "تجديد عقد العمل" in notice.body and "موعد المراجعة الأحد" in notice.body

    hr.post(f"/api/v1/admin/contracts/{case_id}/notes", json={"body": "ملاحظة داخلية"})
    mine = emp.get(f"/api/v1/contracts/{case_id}").json()
    assert mine["can_acknowledge"] is True
    assert all(item["kind"] != "note" for item in mine["timeline"])

    ack = emp.post(f"/api/v1/contracts/{case_id}/acknowledge")
    assert ack.status_code == 200 and ack.json()["status"] == "acknowledged"
    assert emp.post(f"/api/v1/contracts/{case_id}/acknowledge").status_code == 409
    assert any(n.kind == "contract.acknowledged" for n in notes_of(portal, portal.admin_id))

    # Outcome recorded by HR only; the employee sees "closed".
    assert hr.post(f"/api/v1/admin/contracts/{case_id}/status", json={"to_status": "processing"}).status_code == 200
    assert hr.post(f"/api/v1/admin/contracts/{case_id}/status", json={"to_status": "renewed"}).status_code == 200
    assert hr.post(f"/api/v1/admin/contracts/{case_id}/status", json={"to_status": "cancelled"}).status_code == 409
    assert emp.get(f"/api/v1/contracts/{case_id}").json()["status"] == "closed"

    listing = hr.get("/api/v1/admin/contracts?expiring=60").json()
    assert listing["total"] == 1 and listing["expiring"]["60"] == 1  # the other open case
    exported = hr.get("/api/v1/admin/contracts.csv")
    assert exported.status_code == 200 and "Employee Two" in exported.text


def test_contract_expiry_reminders_off_by_default(portal):
    hr = portal.login("hr.admin@example.com")
    hr.post("/api/v1/admin/contracts", json={"employee_ids": [portal.emp1_id], "contract_end_date": day(30)})
    with portal.factory() as db:
        assert scans.contract_expiry(db, {}) == "off"
    assert hr.put("/api/v1/admin/settings", json={"contract_expiry_reminder_days": [30]}).status_code == 200
    with portal.factory() as db:
        scans.contract_expiry(db, {})
        scans.contract_expiry(db, {})
    reminders = [n for n in notes_of(portal, portal.admin_id) if n.kind == "contract.expiry"]
    assert len(reminders) == 1


def test_contracts_require_permission(portal):
    grant(portal, portal.admin2_id, ["requests"])
    other = portal.login("hr.second@example.com")
    assert other.get("/api/v1/admin/contracts").status_code == 403
    emp = portal.login("emp.one@example.com")
    assert emp.get("/api/v1/admin/contracts").status_code == 403


# ----------------------------------------------------------------------
# Disciplinary notices
# ----------------------------------------------------------------------


def test_disciplinary_notice_flow_and_privacy(portal):
    standard = portal.login("hr.admin@example.com")
    officer_id = portal.add_user("hr.relations@example.com", "Rana Relations", role="admin")
    grant(portal, officer_id, ["disciplinary"])
    officer = portal.login("hr.relations@example.com")
    emp = portal.login("emp.one@example.com")
    other = portal.login("E1002")

    # Restrictive default: the standard HR set has no access.
    assert standard.get("/api/v1/admin/disciplinary").status_code == 403
    assert standard.post("/api/v1/admin/disciplinary", json={"employee_id": portal.emp1_id}).status_code == 403

    created = officer.post("/api/v1/admin/disciplinary", json={
        "employee_id": portal.emp1_id, "internal_reference": "MEMO-SYN-1", "internal_notes": "تفاصيل داخلية"})
    assert created.status_code == 201, created.text
    case = created.json()
    assert case["status"] == "draft" and case["reference"].startswith("DSC-")
    upload = officer.post(f"/api/v1/admin/disciplinary/{case['id']}/documents",
                          files={"file": ("memo.pdf", PDF, "application/pdf")})
    assert upload.status_code == 201
    doc_url = upload.json()["documents"][0]["download_url"]

    assert emp.get("/api/v1/notices").json() == []  # draft is invisible
    sent = officer.post(f"/api/v1/admin/disciplinary/{case['id']}/actions", json={"action": "notify"})
    assert sent.json()["status"] == "notified"

    notice = [n for n in notes_of(portal, portal.emp1_id) if "disciplinary" in n.kind][0]
    assert notice.kind == "private.disciplinary.notice"
    assert notice.body == "يرجى التوجه إلى قسم الموارد البشرية لاستلام المستند الخاص بك."
    assert "MEMO" not in notice.title + notice.body

    mine = emp.get("/api/v1/notices").json()
    assert len(mine) == 1 and "internal_reference" not in mine[0] and "internal_notes" not in mine[0]
    assert other.get("/api/v1/notices").json() == []
    # The document is internal: neither the employee nor standard HR can download it.
    assert emp.get(doc_url).status_code == 404
    assert standard.get(doc_url).status_code == 404
    assert officer.get(doc_url).status_code == 200

    assert emp.post(f"/api/v1/notices/{mine[0]['id']}/acknowledge").status_code == 200
    assert other.post(f"/api/v1/notices/{mine[0]['id']}/acknowledge").status_code == 404
    collected = officer.post(f"/api/v1/admin/disciplinary/{case['id']}/actions", json={"action": "collected"})
    assert collected.json()["status"] == "collected" and collected.json()["collected_recorded_by"] == "Rana Relations"

    # Audit: hidden from standard HR, no content inside.
    with portal.factory() as db:
        entries = list(db.scalars(select(AuditLog).where(AuditLog.entity_type.in_(
            ["disciplinary_notice", "disciplinary_document"]))))
        assert entries
        assert all("MEMO" not in str(e.details) and "memo.pdf" not in str(e.details) for e in entries)
    grant(portal, portal.admin_id, None)
    assert all(i["entity_type"] not in ("disciplinary_notice", "disciplinary_document")
               for i in standard.get("/api/v1/admin/audit-logs").json()["items"])


def test_disciplinary_acknowledgement_can_be_disabled(portal):
    officer_id = portal.add_user("hr.relations@example.com", "Rana Relations", role="admin")
    grant(portal, officer_id, ["disciplinary", "system"])
    officer = portal.login("hr.relations@example.com")
    emp = portal.login("emp.one@example.com")
    assert officer.put("/api/v1/admin/settings", json={"disciplinary_acknowledgement_enabled": False}).status_code == 200
    case = officer.post("/api/v1/admin/disciplinary", json={"employee_id": portal.emp1_id, "send_now": True}).json()
    mine = emp.get("/api/v1/notices").json()[0]
    assert mine["can_acknowledge"] is False
    assert emp.post(f"/api/v1/notices/{case['id']}/acknowledge").status_code == 409


# ----------------------------------------------------------------------
# Complaints
# ----------------------------------------------------------------------


def complaints_team(portal):
    a = portal.add_user("hr.c1@example.com", "Cara One", role="admin")
    b = portal.add_user("hr.c2@example.com", "Cyrus Two", role="admin")
    grant(portal, a, ["complaints"])
    grant(portal, b, ["complaints"])
    return a, b, portal.login("hr.c1@example.com"), portal.login("hr.c2@example.com")


def test_complaint_lifecycle(portal):
    a_id, b_id, hr_a, hr_b = complaints_team(portal)
    standard = portal.login("hr.admin@example.com")
    emp = portal.login("emp.one@example.com")
    other = portal.login("E1002")

    handlers = emp.get("/api/v1/complaints/handlers").json()
    assert {h["id"] for h in handlers} == {a_id, b_id}
    submitted = emp.post("/api/v1/complaints", data={"subject": "مشكلة في جدول المناوبات",
                                                     "body": "تفاصيل تجريبية للشكوى لأغراض الاختبار."},
                         files=[("files", ("evidence.pdf", PDF, "application/pdf"))])
    assert submitted.status_code == 201, submitted.text
    case = submitted.json()
    assert case["reference"].startswith("CMP-") and case["status"] == "submitted"
    assert len(case["documents"]) == 1

    # Restricted: standard HR and other employees see nothing.
    assert standard.get("/api/v1/admin/complaints").status_code == 403
    assert other.get(f"/api/v1/complaints/{case['id']}").status_code == 404
    assert other.get(case["documents"][0]["download_url"]).status_code == 404
    assert standard.get(case["documents"][0]["download_url"]).status_code == 404
    assert hr_a.get(case["documents"][0]["download_url"]).status_code == 200

    # HR notifications are private and content-free.
    new = [n for n in notes_of(portal, a_id) if n.title.startswith("شكوى جديدة")]
    assert new and new[0].kind.startswith("private.") and new[0].body == ""

    cid = case["id"]
    assert hr_a.post(f"/api/v1/admin/complaints/{cid}/transition", json={"to_status": "under_review"}).status_code == 200
    detail = hr_a.get(f"/api/v1/admin/complaints/{cid}").json()
    assert detail["assigned_to"]["id"] == a_id
    hr_a.post(f"/api/v1/admin/complaints/{cid}/messages", json={"body": "ملاحظة للفريق فقط", "internal": True})
    assert hr_a.post(f"/api/v1/admin/complaints/{cid}/transition",
                     json={"to_status": "awaiting_clarification"}).status_code == 422
    hr_a.post(f"/api/v1/admin/complaints/{cid}/transition",
              json={"to_status": "awaiting_clarification", "message": "متى حدث ذلك؟"})
    view = emp.get(f"/api/v1/complaints/{cid}").json()
    assert view["can_reply"] is True
    assert all("ملاحظة للفريق" not in (e["body"] or "") for e in view["timeline"])
    assert emp.post(f"/api/v1/complaints/{cid}/reply", json={"body": "الأسبوع الماضي"}).json()["status"] == "under_review"
    hr_a.post(f"/api/v1/admin/complaints/{cid}/transition", json={"to_status": "under_investigation"})
    assert hr_a.post(f"/api/v1/admin/complaints/{cid}/transition", json={"to_status": "resolved"}).status_code == 422
    resolved = hr_a.post(f"/api/v1/admin/complaints/{cid}/transition",
                         json={"to_status": "resolved", "message": "تم تعديل الجدول"})
    assert resolved.json()["resolution"] == "تم تعديل الجدول"
    assert emp.post(f"/api/v1/complaints/{cid}/documents",
                    files={"file": ("late.pdf", PDF, "application/pdf")}).status_code == 409
    assert hr_a.post(f"/api/v1/admin/complaints/{cid}/transition", json={"to_status": "closed"}).status_code == 200

    with portal.factory() as db:
        for entry in db.scalars(select(AuditLog).where(AuditLog.entity_type.in_(["complaint", "complaint_document"]))):
            assert "مشكلة" not in str(entry.details) and "evidence" not in str(entry.details)


def test_complaint_about_hr_staff_excludes_them(portal):
    a_id, b_id, hr_a, hr_b = complaints_team(portal)
    emp = portal.login("emp.one@example.com")
    case = emp.post("/api/v1/complaints", data={"subject": "شكوى بخصوص موظف", "body": "نص تجريبي طويل بما يكفي.",
                                                "concerns": [str(b_id)]}).json()
    cid = case["id"]
    # The person concerned cannot see, list, handle or be notified about it.
    assert hr_b.get(f"/api/v1/admin/complaints/{cid}").status_code == 404
    assert hr_b.get("/api/v1/admin/complaints").json()["total"] == 0
    assert not [n for n in notes_of(portal, b_id) if "شكوى" in n.title]
    assert hr_a.post(f"/api/v1/admin/complaints/{cid}/assign", json={"assignee_id": b_id}).status_code == 422
    assert hr_b.post(f"/api/v1/admin/complaints/{cid}/transition", json={"to_status": "under_review"}).status_code == 404
    # HR can add exclusions (never themselves); excluded assignees are removed.
    c_id = portal.add_user("hr.c3@example.com", "Cleo Three", role="admin")
    grant(portal, c_id, ["complaints"])
    hr_a.post(f"/api/v1/admin/complaints/{cid}/assign", json={"assignee_id": c_id})
    assert hr_a.post(f"/api/v1/admin/complaints/{cid}/exclusions", json={"user_ids": [a_id]}).status_code == 422
    updated = hr_a.post(f"/api/v1/admin/complaints/{cid}/exclusions", json={"user_ids": [c_id]}).json()
    assert updated["assigned_to"] is None and {e["id"] for e in updated["excluded"]} == {b_id, c_id}
    hr_c = portal.login("hr.c3@example.com")
    assert hr_c.get(f"/api/v1/admin/complaints/{cid}").status_code == 404


def test_complaint_validation(portal):
    complaints_team(portal)
    emp = portal.login("emp.one@example.com")
    assert emp.post("/api/v1/complaints", data={"subject": "x", "body": "short"}).status_code == 422
    assert emp.post("/api/v1/complaints", data={"subject": "موضوع صالح", "body": "نص تجريبي طويل بما يكفي.",
                                                "concerns": [str(portal.emp2_id)]}).status_code == 422
    fake = emp.post("/api/v1/complaints", data={"subject": "موضوع صالح", "body": "نص تجريبي طويل بما يكفي."},
                    files=[("files", ("x.pdf", b"not a pdf", "application/pdf"))])
    assert fake.status_code == 415
    assert emp.get("/api/v1/complaints").json() == []
