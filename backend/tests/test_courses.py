from datetime import date, timedelta

from backend.courses.dashboard import Course


def add_course(portal, start, end):
    with portal.factory() as db:
        course = Course(
            title="Food safety refresher",
            description="Synthetic course",
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            duration="1 day",
            location="Training room",
            created_at=1,
        )
        db.add(course)
        db.commit()
        return course.id


def test_enroll_and_excuse(portal):
    upcoming = add_course(portal, date.today() + timedelta(days=10), date.today() + timedelta(days=11))
    employee = portal.login("emp.one@example.com")
    enrolled = employee.put(f"/api/v1/courses/{upcoming}/decision", json={"decision": "enrolled"})
    assert enrolled.status_code == 200 and enrolled.json()["decision"] == "enrolled"
    assert employee.put(f"/api/v1/courses/{upcoming}/decision", json={"decision": "excused"}).status_code == 422
    excused = employee.put(
        f"/api/v1/courses/{upcoming}/decision", json={"decision": "excused", "reason": "On shift"}
    )
    assert excused.json()["decision"] == "excused"
    admin = portal.login("hr.admin@example.com")
    course = admin.get("/api/v1/admin/courses").json()[0]
    assert course["excused_count"] == 1 and course["response_count"] == 1


def test_responses_close_after_course_ends(portal):
    finished = add_course(portal, date.today() - timedelta(days=5), date.today() - timedelta(days=2))
    employee = portal.login("emp.one@example.com")
    listed = employee.get("/api/v1/courses").json()
    assert listed[0]["responses_closed"] is True
    response = employee.put(f"/api/v1/courses/{finished}/decision", json={"decision": "enrolled"})
    assert response.status_code == 409
    assert "ended" in response.json()["detail"]


def test_running_course_still_accepts_responses(portal):
    running = add_course(portal, date.today() - timedelta(days=1), date.today() + timedelta(days=1))
    employee = portal.login("emp.one@example.com")
    assert employee.put(f"/api/v1/courses/{running}/decision", json={"decision": "enrolled"}).status_code == 200
