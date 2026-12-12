"""Phase 3: course evaluations and activity change notices. Synthetic data only."""

import csv
import io
from datetime import timedelta

from sqlalchemy import select

from backend import business_calendar
from backend.automation import scans
from backend.notifications import Notification


def day(offset):
    return (business_calendar.today() + timedelta(days=offset)).isoformat()


def make_course(admin, start=0, end=0):
    response = admin.post("/api/v1/admin/courses", data={
        "title": "Hygiene basics", "description": "Synthetic course", "start_date": day(start),
        "end_date": day(end), "location": "Room 1"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def kinds_for(portal, user_id):
    with portal.factory() as db:
        return [n.kind for n in db.scalars(select(Notification).where(Notification.user_id == user_id))]


def setup_survey(portal, visibility="identified", start=0):
    hr = portal.login("hr.admin@example.com")
    course_id = make_course(hr, start=start, end=start)
    emp1 = portal.login("emp.one@example.com")
    emp2 = portal.login("E1002")
    assert emp1.put(f"/api/v1/courses/{course_id}/decision", json={"decision": "enrolled"}).status_code == 200
    assert emp2.put(f"/api/v1/courses/{course_id}/decision",
                    json={"decision": "excused", "reason": "مناوبة"}).status_code == 200
    draft = hr.get(f"/api/v1/admin/courses/{course_id}/survey").json()
    assert draft["exists"] is False and len(draft["questions"]) == 6
    saved = hr.put(f"/api/v1/admin/courses/{course_id}/survey", json={
        "questions": draft["questions"], "opens_on": day(0), "closes_on": day(5), "results_visibility": visibility})
    assert saved.status_code == 200, saved.text
    return hr, emp1, emp2, course_id


ANSWERS = {"content": 5, "trainer": 4, "relevance": 4, "organisation": 3, "overall": 5, "comments": "=HYPERLINK(\"x\")"}


def test_survey_lifecycle_identified(portal):
    hr, emp1, emp2, course_id = setup_survey(portal)
    # Not published yet: invisible to employees.
    assert emp1.get(f"/api/v1/courses/{course_id}/survey").status_code == 404
    published = hr.post(f"/api/v1/admin/courses/{course_id}/survey/publish")
    assert published.status_code == 200 and published.json()["notified"] == 1
    assert "survey.open" in kinds_for(portal, portal.emp1_id)
    assert "survey.open" not in kinds_for(portal, portal.emp2_id)  # declined: not eligible

    # Only employees who accepted may answer.
    assert emp2.get(f"/api/v1/courses/{course_id}/survey").status_code == 404
    assert [s["course_id"] for s in emp1.get("/api/v1/surveys/pending").json()] == [course_id]
    view = emp1.get(f"/api/v1/courses/{course_id}/survey").json()
    assert view["state"] == "open" and view["results_visibility"] == "identified"

    assert emp1.post(f"/api/v1/courses/{course_id}/survey/responses",
                     json={"answers": {**ANSWERS, "content": 6}}).status_code == 422
    assert emp1.post(f"/api/v1/courses/{course_id}/survey/responses",
                     json={"answers": {"content": 5}}).status_code == 422  # required missing
    assert emp1.post(f"/api/v1/courses/{course_id}/survey/responses",
                     json={"answers": {**ANSWERS, "unknown": 1}}).status_code == 422
    ok = emp1.post(f"/api/v1/courses/{course_id}/survey/responses", json={"answers": ANSWERS})
    assert ok.status_code == 201, ok.text
    assert ok.json()["state"] == "submitted"
    # No duplicate responses.
    assert emp1.post(f"/api/v1/courses/{course_id}/survey/responses", json={"answers": ANSWERS}).status_code == 409
    assert emp1.get("/api/v1/surveys/pending").json() == []

    # Questions and visibility are locked once answered; dates may still move.
    draft = hr.get(f"/api/v1/admin/courses/{course_id}/survey").json()
    assert draft["locked"] is True
    changed = [{**q, "text": q["text"] + "؟"} for q in draft["questions"]]
    assert hr.put(f"/api/v1/admin/courses/{course_id}/survey", json={
        "questions": changed, "opens_on": day(0), "closes_on": day(5)}).status_code == 409
    assert hr.put(f"/api/v1/admin/courses/{course_id}/survey", json={
        "questions": draft["questions"], "opens_on": day(0), "closes_on": day(9)}).status_code == 200

    results = hr.get(f"/api/v1/admin/reports/surveys/{course_id}").json()
    assert results["eligible"] == 1 and results["responses"] == 1 and results["response_rate"] == 100
    overall = next(q for q in results["questions"] if q["id"] == "overall")
    assert overall["average"] == 5 and overall["distribution"]["5"] == 1
    assert results["respondents"][0]["name"] == "Employee One"
    assert results["overall_average"] == 4.2

    listing = hr.get("/api/v1/admin/reports/surveys").json()
    assert listing[0]["responses"] == 1

    exported = hr.get(f"/api/v1/admin/reports/surveys/{course_id}.csv")
    assert exported.status_code == 200 and "attachment" in exported.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(exported.text.lstrip("﻿"))))
    assert rows[1][1] == "Employee One"
    assert rows[1][-1].startswith("'=")  # formula neutralised


def test_aggregate_results_hide_names(portal):
    hr, emp1, _, course_id = setup_survey(portal, visibility="aggregate")
    hr.post(f"/api/v1/admin/courses/{course_id}/survey/publish")
    view = emp1.get(f"/api/v1/courses/{course_id}/survey").json()
    assert view["results_visibility"] == "aggregate"
    emp1.post(f"/api/v1/courses/{course_id}/survey/responses", json={"answers": ANSWERS})
    results = hr.get(f"/api/v1/admin/reports/surveys/{course_id}").json()
    assert "respondents" not in results
    comments = next(q for q in results["questions"] if q["id"] == "comments")
    assert comments["answers"] == [{"text": ANSWERS["comments"]}]
    exported = hr.get(f"/api/v1/admin/reports/surveys/{course_id}.csv").text
    assert "Employee One" not in exported and "E1002" not in exported


def test_survey_not_open_before_course_starts_and_permissions(portal):
    hr, emp1, _, course_id = setup_survey(portal, start=3)
    hr.post(f"/api/v1/admin/courses/{course_id}/survey/publish")
    assert emp1.get(f"/api/v1/courses/{course_id}/survey").json()["state"] == "scheduled"
    assert emp1.post(f"/api/v1/courses/{course_id}/survey/responses", json={"answers": ANSWERS}).status_code == 409
    # HR without the training permission cannot see evaluations.
    from backend.database import User

    with portal.factory() as db:
        db.get(User, portal.admin2_id).permissions = ["requests"]
        db.commit()
    other = portal.login("hr.second@example.com")
    assert other.get(f"/api/v1/admin/reports/surveys/{course_id}").status_code == 403
    assert other.get(f"/api/v1/admin/courses/{course_id}/survey").status_code == 403
    assert emp1.get(f"/api/v1/admin/reports/surveys/{course_id}").status_code == 403


def test_survey_reminder_scan_is_idempotent(portal):
    hr, emp1, _, course_id = setup_survey(portal)
    hr.post(f"/api/v1/admin/courses/{course_id}/survey/publish")
    # Default policy: remind 2 days before the last day (day 5 -> day 3).
    business_calendar.freeze(business_calendar.now() + 3 * 86400)
    with portal.factory() as db:
        scans.survey_reminders(db, {})
        scans.survey_reminders(db, {})
    assert kinds_for(portal, portal.emp1_id).count("survey.reminder") == 1


def test_activity_edit_and_cancel_notify_invited_employees(portal):
    hr = portal.login("hr.admin@example.com")
    created = hr.post("/api/v1/admin/activities", json={
        "title": "Family day", "kind": "activity", "description": "Synthetic", "start_date": day(5),
        "end_date": day(5), "location": "Club"}).json()
    payload = {"title": "Family day", "kind": "activity", "description": "Synthetic edit", "start_date": day(5),
               "end_date": day(5), "location": "Club"}
    hr.put(f"/api/v1/admin/activities/{created['id']}", json=payload)  # description only: no notice
    assert "activity.updated" not in kinds_for(portal, portal.emp1_id)
    hr.put(f"/api/v1/admin/activities/{created['id']}", json={**payload, "start_date": day(6), "end_date": day(6)})
    assert kinds_for(portal, portal.emp1_id).count("activity.updated") == 1
    assert hr.delete(f"/api/v1/admin/activities/{created['id']}").status_code == 204
    assert "activity.cancelled" in kinds_for(portal, portal.emp2_id)
