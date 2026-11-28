from datetime import timedelta

from sqlalchemy import select

from backend import business_calendar
from backend.automation import delivery, scans
from backend.automation.jobs import HANDLERS, AutomationJob, AutomationRun, NotificationDelivery, enqueue, job, run_due_jobs
from backend.automation.worker import schedule_periodic, tick
from backend.notifications import Notification
from backend.tests.conftest import cairo


def notes(portal, user_id, kind):
    with portal.factory() as db:
        return db.scalars(select(Notification).where(Notification.user_id == user_id, Notification.kind == kind)).all()


def test_overdue_reminders_go_to_assignee_once_per_period(portal):
    business_calendar.freeze(cairo(2026, 12, 3, 9))  # Thursday
    employee = portal.login("emp.one@example.com")
    admin = portal.login("hr.admin@example.com")
    request_id = employee.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).json()["id"]
    admin.post(f"/api/v1/admin/requests/{request_id}/assign", json={"assignee_id": portal.admin2_id})
    tick(portal.factory)
    assert notes(portal, portal.admin2_id, "request.overdue") == []

    # Salary target: 3 working days -> Tuesday 09:00. Wednesday it is overdue.
    business_calendar.freeze(cairo(2026, 12, 9, 10))
    tick(portal.factory)
    tick(portal.factory)  # running again does not repeat the reminder
    reminders = notes(portal, portal.admin2_id, "request.overdue")
    assert len(reminders) == 1 and "تجاوز" in reminders[0].title
    assert notes(portal, portal.admin_id, "request.overdue") == []  # only the assignee
    business_calendar.freeze(cairo(2026, 12, 10, 11))  # a day later: one more reminder
    tick(portal.factory)
    assert len(notes(portal, portal.admin2_id, "request.overdue")) == 2
    # Once HR answers, reminders stop.
    admin.post(f"/api/v1/admin/requests/{request_id}/transition", json={"to_status": "responded", "message": "Done"})
    business_calendar.freeze(cairo(2026, 12, 13, 11))
    tick(portal.factory)
    assert len(notes(portal, portal.admin2_id, "request.overdue")) == 2


def test_unassigned_overdue_requests_alert_all_hr(portal):
    employee = portal.login("emp.one@example.com")
    request_id = employee.post("/api/v1/hr/services/salary/messages", json={"message": "x"}).json()["id"]
    portal.login("hr.admin@example.com").patch(f"/api/v1/admin/requests/{request_id}",
                                               json={"due_at": "2020-01-01T09:00:00"})
    tick(portal.factory)
    assert len(notes(portal, portal.admin_id, "request.overdue")) == 1
    assert len(notes(portal, portal.admin2_id, "request.overdue")) == 1


def test_course_reminders_three_and_one_day_before(portal):
    admin = portal.login("hr.admin@example.com")
    portal.add_user("E1003", "Employee Three")
    start = business_calendar.today() + timedelta(days=3)
    course = admin.post("/api/v1/admin/courses", data={"title": "First aid", "description": "x",
                                                       "start_date": start.isoformat(), "location": "Room 1"}).json()
    portal.login("emp.one@example.com").put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "enrolled"})
    portal.login("e1002").put(f"/api/v1/courses/{course['id']}/decision", json={"decision": "excused", "reason": "Leave"})
    e3 = portal.login("e1003").get("/api/v1/me").json()["id"]

    tick(portal.factory)
    tick(portal.factory)
    assert len(notes(portal, portal.emp1_id, "course.reminder")) == 1  # accepted: reminder
    assert len(notes(portal, e3, "course.no_response")) == 1  # silent: asked to respond
    assert notes(portal, portal.emp2_id, "course.reminder") == notes(portal, portal.emp2_id, "course.no_response") == []

    business_calendar.freeze(business_calendar.now() + 86400)  # 2 days before: not a reminder day
    tick(portal.factory)
    assert len(notes(portal, portal.emp1_id, "course.reminder")) == 1
    business_calendar.freeze(business_calendar.now() + 86400)  # 1 day before
    tick(portal.factory)
    assert len(notes(portal, portal.emp1_id, "course.reminder")) == 2
    assert len(notes(portal, e3, "course.no_response")) == 2


def test_activity_reminder(portal):
    admin = portal.login("hr.admin@example.com")
    tomorrow = (business_calendar.today() + timedelta(days=1)).isoformat()
    admin.post("/api/v1/admin/activities", json={"title": "Blood drive", "kind": "activity", "description": "x",
                                                  "start_date": tomorrow, "end_date": tomorrow, "location": "Clinic",
                                                  "department_ids": [portal.department_id("العمليات")]})
    tick(portal.factory)
    tick(portal.factory)
    assert len(notes(portal, portal.emp1_id, "activity.reminder")) == 1
    assert notes(portal, portal.emp2_id, "activity.reminder") == []


def test_periodic_jobs_are_scheduled_once_per_interval(portal):
    assert schedule_periodic(portal.factory) == len(scans.PERIODIC)
    assert schedule_periodic(portal.factory) == 0  # same interval, second worker
    with portal.factory() as db:
        assert db.query(AutomationJob).count() == len(scans.PERIODIC)


def test_failed_jobs_retry_with_backoff_then_stop(portal):
    calls = []

    @job("test.flaky")
    def flaky(db, payload):
        calls.append(1)
        raise RuntimeError("provider unavailable")

    try:
        with portal.factory() as db:
            entry = enqueue(db, "test.flaky", key="flaky-1", max_attempts=2)
            assert enqueue(db, "test.flaky", key="flaky-1") is None  # duplicate prevented
            db.commit()
            job_id = entry.id
        assert run_due_jobs(portal.factory)["retrying"] == 1
        assert run_due_jobs(portal.factory)["retrying"] == 0  # not due yet (backoff)
        business_calendar.freeze(business_calendar.now() + 120)
        assert run_due_jobs(portal.factory)["failed"] == 1
        with portal.factory() as db:
            entry = db.get(AutomationJob, job_id)
            assert entry.status == "failed" and entry.attempts == 2 and "provider unavailable" in entry.last_error
            assert db.query(AutomationRun).filter(AutomationRun.job_id == job_id).count() == 2
        assert len(calls) == 2

        admin = portal.login("hr.admin@example.com")
        assert admin.get("/api/v1/admin/automation/jobs?status=failed").json()["total"] == 1
        assert admin.post(f"/api/v1/admin/automation/jobs/{job_id}/retry").json()["status"] == "queued"
        assert portal.login("emp.one@example.com").post(f"/api/v1/admin/automation/jobs/{job_id}/retry").status_code == 403
    finally:
        HANDLERS.pop("test.flaky", None)


def test_claimed_job_is_not_run_twice(portal):
    from backend.automation.jobs import _claim

    with portal.factory() as db:
        entry = enqueue(db, "scan.overdue_requests", key="claim-test")
        db.commit()
        job_id = entry.id
    now = business_calendar.now()
    with portal.factory() as db:
        assert _claim(db, job_id, now) is True
    with portal.factory() as db:
        assert _claim(db, job_id, now) is False  # another worker already holds it
    with portal.factory() as db:
        assert _claim(db, job_id, now + 301) is True  # lock expired: worker died


def test_email_and_sms_are_simulated_not_delivered_in_log_mode(portal, tmp_path):
    settings = portal.app.state.settings
    original = (settings.email_delivery, settings.sms_delivery)
    settings.email_delivery, settings.sms_delivery = "log", "log"
    try:
        admin = portal.login("hr.admin@example.com")
        admin.patch(f"/api/v1/admin/employees/{portal.emp1_id}", json={"email": "one@example.com", "phone": "01000000001"})
        tick(portal.factory)  # first run only sets the starting point
        employee = portal.login("emp.one@example.com")
        employee.post("/api/v1/hr/services/salary/messages", json={"message": "x"})
        business_calendar.freeze(business_calendar.now() + 61)
        tick(portal.factory)
        with portal.factory() as db:
            deliveries = db.scalars(select(NotificationDelivery)).all()
        assert {(d.channel, d.status) for d in deliveries} == {("email", "simulated"), ("sms", "simulated")}
        assert all(d.status != "sent" for d in deliveries)
        listing = admin.get("/api/v1/admin/automation/deliveries").json()
        assert listing["items"][0]["destination"] in ("on***@example.com", "010****01")
        overview = admin.get("/api/v1/admin/automation/overview").json()
        assert overview["channels"] == {"email": "log", "sms": "log"}
    finally:
        settings.email_delivery, settings.sms_delivery = original


def test_no_copies_when_channels_are_off(portal):
    assert delivery.channel_modes() == {"email": "off", "sms": "off"}
    tick(portal.factory)
    portal.login("emp.one@example.com").post("/api/v1/hr/services/salary/messages", json={"message": "x"})
    business_calendar.freeze(business_calendar.now() + 61)
    tick(portal.factory)
    with portal.factory() as db:
        assert db.query(NotificationDelivery).count() == 0


def test_run_now_is_hr_only(portal):
    admin = portal.login("hr.admin@example.com")
    result = admin.post("/api/v1/admin/automation/run").json()
    assert result["scheduled"] == len(scans.PERIODIC) and result["failed"] == 0
    assert portal.login("emp.one@example.com").post("/api/v1/admin/automation/run").status_code == 403
