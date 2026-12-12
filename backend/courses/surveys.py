"""Course evaluations (استبيان تقييم الدورة).

* HR (``training`` permission) sets the questions, the open and close dates
  and how results are shown, then publishes. Questions use a five-point scale
  (1 = very dissatisfied … 5 = very satisfied) or free text. A default set is
  offered (provisional wording until HR confirms it).
* Who may answer: employees who accepted the course (and are still in its
  audience) once it has started. Accepting a course is not proof of
  attendance; the results say so.
* One response per employee (database unique constraint); answers cannot be
  edited after submission.
* ``results_visibility``:
    - ``identified``: HR sees each employee's answers with their name.
    - ``aggregate``: HR screens and exports show totals and comments only,
      without names. Responses are still stored against the account (needed
      to prevent duplicates), so this is **not** anonymity and the employee is
      told so. The setting cannot change once someone has answered.
"""

import time
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import JSON, ForeignKey, Integer, String, UniqueConstraint, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .dashboard import Course, CourseDecision, course_eligible_ids

try:
    from .. import audit, business_calendar
    from ..database import Base, Department, User
    from ..exports import csv_response
    from ..i18n import t
    from ..notifications import notify_many
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    import business_calendar
    from database import Base, Department, User
    from exports import csv_response
    from i18n import t
    from notifications import notify_many

SCALE = (1, 2, 3, 4, 5)
MAX_QUESTIONS = 20
VISIBILITY = ("identified", "aggregate")

# Provisional default questions (HR can reword or replace them).
DEFAULT_QUESTIONS = [
    {"id": "content", "kind": "scale", "required": True, "text": "مدى استفادتك من محتوى الدورة"},
    {"id": "trainer", "kind": "scale", "required": True, "text": "أداء المدرب ووضوح الشرح"},
    {"id": "relevance", "kind": "scale", "required": True, "text": "ارتباط الدورة بعملك اليومي"},
    {"id": "organisation", "kind": "scale", "required": True, "text": "التنظيم والمكان والتوقيت"},
    {"id": "overall", "kind": "scale", "required": True, "text": "تقييمك العام للدورة"},
    {"id": "comments", "kind": "text", "required": False, "text": "ملاحظات أو اقتراحات"},
]


class CourseSurvey(Base):
    __tablename__ = "course_surveys"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), unique=True)
    questions: Mapped[list] = mapped_column(JSON)
    opens_at: Mapped[int] = mapped_column(Integer)
    closes_at: Mapped[int] = mapped_column(Integer)
    results_visibility: Mapped[str] = mapped_column(String(20), default="identified")
    published_at: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[int] = mapped_column(Integer)


class SurveyResponse(Base):
    __tablename__ = "survey_responses"
    __table_args__ = (UniqueConstraint("survey_id", "employee_id", name="uq_survey_response_employee"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("course_surveys.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    answers: Mapped[dict] = mapped_column(JSON)
    submitted_at: Mapped[int] = mapped_column(Integer)


# ----------------------------------------------------------------------
# Rules
# ----------------------------------------------------------------------


def survey_eligible_ids(db: Session, course: Course) -> list[int]:
    """Employees who accepted the course and are still in its audience."""
    audience = set(course_eligible_ids(db, course))
    accepted = db.scalars(select(CourseDecision.employee_id).where(
        CourseDecision.course_id == course.id, CourseDecision.decision == "enrolled"))
    return sorted(uid for uid in accepted if uid in audience)


def course_started(course: Course, today: date) -> bool:
    return course.start_date <= today.isoformat()


def survey_state(survey: CourseSurvey, now: int) -> str:
    if survey.published_at is None:
        return "draft"
    if now < survey.opens_at:
        return "scheduled"
    if now >= survey.closes_at:
        return "closed"
    return "open"


def _day(ts: int) -> str:
    return business_calendar.local(ts).date().isoformat()


def _close_day(ts: int) -> str:
    # Stored as the start of the day after the last day.
    return (business_calendar.local(ts).date() - timedelta(days=1)).isoformat()


def default_window(course: Course) -> tuple[date, date]:
    start = date.fromisoformat(course.end_date or course.start_date)
    return start, start + timedelta(days=7)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,30}$")]
    kind: Literal["scale", "text"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)]
    required: bool = True


class SurveyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: list[Question] = Field(min_length=1, max_length=MAX_QUESTIONS)
    opens_on: date
    closes_on: date
    results_visibility: Literal["identified", "aggregate"] = "identified"

    @field_validator("questions")
    @classmethod
    def _unique(cls, value):
        if len({q.id for q in value}) != len(value):
            raise ValueError(t("survey_question_ids"))
        if not any(q.kind == "scale" for q in value):
            raise ValueError(t("survey_needs_scale"))
        return value


class AnswersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, int | Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]]


def validate_answers(questions: list[dict], answers: dict) -> dict:
    known = {q["id"]: q for q in questions}
    if set(answers) - set(known):
        raise HTTPException(status_code=422, detail=t("survey_answers_invalid"))
    cleaned = {}
    for qid, question in known.items():
        value = answers.get(qid)
        if question["kind"] == "scale":
            if value is None:
                if question.get("required", True):
                    raise HTTPException(status_code=422, detail=t("survey_answer_required"))
                continue
            if isinstance(value, bool) or not isinstance(value, int) or value not in SCALE:
                raise HTTPException(status_code=422, detail=t("survey_answers_invalid"))
            cleaned[qid] = value
        else:
            text = value.strip() if isinstance(value, str) else ""
            if isinstance(value, int):
                raise HTTPException(status_code=422, detail=t("survey_answers_invalid"))
            if not text and question.get("required", True):
                raise HTTPException(status_code=422, detail=t("survey_answer_required"))
            if text:
                cleaned[qid] = text
    return cleaned


def survey_results(db: Session, survey: CourseSurvey, course: Course) -> dict:
    eligible = survey_eligible_ids(db, course)
    rows = db.execute(select(SurveyResponse, User.name, User.identity)
                      .join(User, User.id == SurveyResponse.employee_id)
                      .where(SurveyResponse.survey_id == survey.id).order_by(SurveyResponse.id)).all()
    identified = survey.results_visibility == "identified"
    questions = []
    for q in survey.questions:
        if q["kind"] == "scale":
            values = [r.answers[q["id"]] for r, _, _ in rows if isinstance(r.answers.get(q["id"]), int)]
            questions.append({
                **q, "count": len(values),
                "average": round(sum(values) / len(values), 2) if values else None,
                "distribution": {str(v): values.count(v) for v in SCALE},
            })
        else:
            answers = [{"text": r.answers[q["id"]], **({"name": name} if identified else {})}
                       for r, name, _ in rows if r.answers.get(q["id"])]
            questions.append({**q, "count": len(answers), "answers": answers})
    scale_averages = [q["average"] for q in questions if q["kind"] == "scale" and q["average"] is not None]
    result = {
        "course": {"id": course.id, "title": course.title, "start_date": course.start_date, "end_date": course.end_date},
        "state": survey_state(survey, business_calendar.now()),
        "results_visibility": survey.results_visibility,
        "eligible": len(eligible),
        "responses": len(rows),
        "response_rate": round(len(rows) * 100 / len(eligible)) if eligible else None,
        "overall_average": round(sum(scale_averages) / len(scale_averages), 2) if scale_averages else None,
        "questions": questions,
    }
    if identified:
        result["respondents"] = [{"name": name, "employee_number": identity.upper(),
                                  "submitted_at": r.submitted_at, "answers": r.answers} for r, name, identity in rows]
    return result


def survey_view(db: Session, survey: CourseSurvey | None, course: Course) -> dict:
    if survey is None:
        opens, closes = default_window(course)
        return {"exists": False, "questions": DEFAULT_QUESTIONS, "opens_on": opens.isoformat(),
                "closes_on": closes.isoformat(), "results_visibility": "identified", "state": "none",
                "published": False, "responses": 0, "locked": False, "eligible": len(survey_eligible_ids(db, course))}
    responses = db.scalar(select(func.count()).select_from(SurveyResponse)
                          .where(SurveyResponse.survey_id == survey.id)) or 0
    return {"exists": True, "id": survey.id, "questions": survey.questions, "opens_on": _day(survey.opens_at),
            "closes_on": _close_day(survey.closes_at), "results_visibility": survey.results_visibility,
            "state": survey_state(survey, business_calendar.now()), "published": survey.published_at is not None,
            "responses": responses, "locked": responses > 0, "eligible": len(survey_eligible_ids(db, course))}


def notify_survey_open(db: Session, survey: CourseSurvey, course: Course) -> int:
    """Tell eligible employees who have not answered (once per survey)."""
    if survey_state(survey, business_calendar.now()) != "open" or not course_started(course, business_calendar.today()):
        return 0
    answered = set(db.scalars(select(SurveyResponse.employee_id).where(SurveyResponse.survey_id == survey.id)))
    recipients = [uid for uid in survey_eligible_ids(db, course) if uid not in answered]
    return notify_many(db, recipients, "survey.open", t("n.survey_open.title", title=course.title),
                       t("n.survey_open.body", close=_close_day(survey.closes_at)), f"/courses?survey={course.id}",
                       dedupe_prefix=f"survey:{survey.id}:open")


# ----------------------------------------------------------------------
# API
# ----------------------------------------------------------------------


def create_surveys_router(get_db, require_user, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Course evaluations"])

    def course_or_404(db: Session, course_id: int) -> Course:
        course = db.get(Course, course_id)
        if course is None or course.deleted_at is not None:
            raise HTTPException(status_code=404, detail=t("course_not_found"))
        return course

    def survey_of(db: Session, course_id: int) -> CourseSurvey | None:
        return db.scalar(select(CourseSurvey).where(CourseSurvey.course_id == course_id))

    # ---------------- HR ----------------

    @router.get("/api/v1/admin/courses/{course_id}/survey")
    def admin_survey(course_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        course = course_or_404(db, course_id)
        return survey_view(db, survey_of(db, course_id), course)

    @router.put("/api/v1/admin/courses/{course_id}/survey", dependencies=[Depends(require_csrf)])
    def save_survey(course_id: int, payload: SurveyIn, request: Request,
                    admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        course = course_or_404(db, course_id)
        if payload.closes_on < payload.opens_on:
            raise HTTPException(status_code=422, detail=t("date_range_invalid"))
        survey = survey_of(db, course_id)
        now = int(time.time())
        questions = [q.model_dump() for q in payload.questions]
        if survey is None:
            survey = CourseSurvey(course_id=course_id, created_by=admin.id, created_at=now)
            db.add(survey)
        else:
            responses = db.scalar(select(func.count()).select_from(SurveyResponse)
                                  .where(SurveyResponse.survey_id == survey.id)) or 0
            if responses and (questions != survey.questions or payload.results_visibility != survey.results_visibility):
                # Answers were given to these questions under this visibility rule.
                raise HTTPException(status_code=409, detail=t("survey_locked"))
        survey.questions = questions
        survey.opens_at = business_calendar.day_start(payload.opens_on)
        survey.closes_at = business_calendar.day_start(payload.closes_on + timedelta(days=1))
        survey.results_visibility = payload.results_visibility
        survey.updated_at = now
        db.flush()
        audit.record(db, "survey.saved", actor=admin, entity_type="course_survey", entity_id=survey.id, request=request,
                     details={"course_id": course_id, "questions": len(questions),
                              "results_visibility": survey.results_visibility})
        notify_survey_open(db, survey, course)
        db.commit()
        return survey_view(db, survey, course)

    @router.post("/api/v1/admin/courses/{course_id}/survey/publish", dependencies=[Depends(require_csrf)])
    def publish_survey(course_id: int, request: Request, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
        course = course_or_404(db, course_id)
        survey = survey_of(db, course_id)
        if survey is None:
            raise HTTPException(status_code=404, detail=t("survey_not_found"))
        if survey.published_at is None:
            survey.published_at = int(time.time())
            audit.record(db, "survey.published", actor=admin, entity_type="course_survey", entity_id=survey.id,
                         request=request, details={"course_id": course_id})
        sent = notify_survey_open(db, survey, course)
        db.commit()
        return {**survey_view(db, survey, course), "notified": sent}

    @router.get("/api/v1/admin/reports/surveys")
    def survey_list(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        rows = db.execute(select(CourseSurvey, Course).join(Course, Course.id == CourseSurvey.course_id)
                          .where(Course.deleted_at.is_(None)).order_by(Course.start_date.desc())).all()
        counts = dict(db.execute(select(SurveyResponse.survey_id, func.count()).group_by(SurveyResponse.survey_id)).all())
        now = business_calendar.now()
        items = []
        for survey, course in rows:
            eligible = len(survey_eligible_ids(db, course))
            responses = counts.get(survey.id, 0)
            items.append({"course_id": course.id, "title": course.title, "start_date": course.start_date,
                          "state": survey_state(survey, now), "opens_on": _day(survey.opens_at),
                          "closes_on": _close_day(survey.closes_at), "eligible": eligible, "responses": responses,
                          "response_rate": round(responses * 100 / eligible) if eligible else None,
                          "results_visibility": survey.results_visibility})
        return items

    @router.get("/api/v1/admin/reports/surveys/{course_id}.csv")
    def survey_csv(course_id: int, request: Request, admin: User = Depends(require_admin),
                   db: Session = Depends(get_db)):
        course = course_or_404(db, course_id)
        survey = survey_of(db, course_id)
        if survey is None:
            raise HTTPException(status_code=404, detail=t("survey_not_found"))
        audit.record(db, "survey.exported", actor=admin, entity_type="course_survey", entity_id=survey.id,
                     request=request, details={"course_id": course_id})
        db.commit()
        questions = survey.questions
        if survey.results_visibility == "identified":
            rows = db.execute(select(SurveyResponse, User.name, User.identity, Department.name)
                              .join(User, User.id == SurveyResponse.employee_id)
                              .outerjoin(Department, Department.id == User.department_id)
                              .where(SurveyResponse.survey_id == survey.id).order_by(SurveyResponse.id)).all()
            header = [t("csv.employee_number"), t("csv.name"), t("csv.department"), t("csv.submitted_at")] + \
                     [q["text"] for q in questions]
            data = ([identity.upper(), name, department or "",
                     business_calendar.local(r.submitted_at).strftime("%Y-%m-%d %H:%M")] +
                    [r.answers.get(q["id"], "") for q in questions] for r, name, identity, department in rows)
            return csv_response(f"course-{course_id}-evaluation.csv", header, data)
        # Aggregate: one line per question, comments without names.
        results = survey_results(db, survey, course)
        header = [t("csv.question"), t("csv.responses"), t("csv.average")] + [str(v) for v in SCALE] + [t("csv.comment")]
        data = []
        for q in results["questions"]:
            if q["kind"] == "scale":
                data.append([q["text"], q["count"], q["average"] if q["average"] is not None else ""] +
                            [q["distribution"][str(v)] for v in SCALE] + [""])
            else:
                data.extend([q["text"], "", ""] + [""] * len(SCALE) + [a["text"]] for a in q["answers"])
        return csv_response(f"course-{course_id}-evaluation-summary.csv", header, data)

    @router.get("/api/v1/admin/reports/surveys/{course_id}")
    def survey_report(course_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        course = course_or_404(db, course_id)
        survey = survey_of(db, course_id)
        if survey is None:
            raise HTTPException(status_code=404, detail=t("survey_not_found"))
        return survey_results(db, survey, course)

    # ---------------- Employees ----------------

    def employee_survey(db: Session, course_id: int, employee: User) -> tuple[Course, CourseSurvey]:
        course = course_or_404(db, course_id)
        survey = survey_of(db, course_id)
        if (survey is None or survey.published_at is None or course.archived_at is not None
                or employee.id not in survey_eligible_ids(db, course)):
            raise HTTPException(status_code=404, detail=t("survey_not_found"))
        return course, survey

    def employee_view(db: Session, course: Course, survey: CourseSurvey, employee: User) -> dict:
        mine = db.scalar(select(SurveyResponse).where(SurveyResponse.survey_id == survey.id,
                                                      SurveyResponse.employee_id == employee.id))
        state = survey_state(survey, business_calendar.now())
        if state == "open" and not course_started(course, business_calendar.today()):
            state = "scheduled"
        return {"course_id": course.id, "title": course.title, "state": "submitted" if mine else state,
                "opens_on": _day(survey.opens_at), "closes_on": _close_day(survey.closes_at),
                "results_visibility": survey.results_visibility, "questions": survey.questions,
                "answers": mine.answers if mine else None, "submitted_at": mine.submitted_at if mine else None}

    @router.get("/api/v1/surveys/pending")
    def pending_surveys(employee: User = Depends(require_user), db: Session = Depends(get_db)):
        now, today = business_calendar.now(), business_calendar.today()
        answered = set(db.scalars(select(SurveyResponse.survey_id).where(SurveyResponse.employee_id == employee.id)))
        rows = db.execute(select(CourseSurvey, Course).join(Course, Course.id == CourseSurvey.course_id).where(
            CourseSurvey.published_at.is_not(None), CourseSurvey.opens_at <= now, CourseSurvey.closes_at > now,
            Course.deleted_at.is_(None), Course.archived_at.is_(None))).all()
        return [{"course_id": c.id, "title": c.title, "closes_on": _close_day(s.closes_at)}
                for s, c in rows if s.id not in answered and course_started(c, today)
                and employee.id in survey_eligible_ids(db, c)]

    @router.get("/api/v1/courses/{course_id}/survey")
    def get_employee_survey(course_id: int, employee: User = Depends(require_user), db: Session = Depends(get_db)):
        course, survey = employee_survey(db, course_id, employee)
        return employee_view(db, course, survey, employee)

    @router.post("/api/v1/courses/{course_id}/survey/responses", status_code=201, dependencies=[Depends(require_csrf)])
    def submit_survey(course_id: int, payload: AnswersIn, request: Request,
                      employee: User = Depends(require_user), db: Session = Depends(get_db)):
        course, survey = employee_survey(db, course_id, employee)
        view = employee_view(db, course, survey, employee)
        if view["state"] == "submitted":
            raise HTTPException(status_code=409, detail=t("survey_already_answered"))
        if view["state"] != "open":
            raise HTTPException(status_code=409, detail=t("survey_not_open"))
        answers = validate_answers(survey.questions, payload.answers)
        db.add(SurveyResponse(survey_id=survey.id, employee_id=employee.id, answers=answers,
                              submitted_at=int(time.time())))
        # The answers themselves are not copied into the audit log.
        audit.record(db, "survey.answered", actor=employee, entity_type="course_survey", entity_id=survey.id,
                     request=request, details={"course_id": course_id})
        try:
            db.commit()
        except IntegrityError as error:  # two submissions at once
            db.rollback()
            raise HTTPException(status_code=409, detail=t("survey_already_answered")) from error
        return employee_view(db, course, survey, employee)

    return router
