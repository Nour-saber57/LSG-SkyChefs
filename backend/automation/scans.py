"""Scheduled automation: overdue requests, course and activity reminders,
and email/SMS copies of notifications.

Every scan is safe to run repeatedly: notifications carry dedupe keys, so a
retried or duplicated scan never notifies anyone twice. Sensitive HR
decisions are never automated; scans only remind people.
"""

from datetime import date, datetime, timezone

from sqlalchemy import select

from . import delivery
from .jobs import NotificationDelivery, job

try:
    from .. import business_calendar
    from ..courses.activities import Activity, activity_eligible_ids
    from ..courses.dashboard import Course, CourseDecision, course_closed, course_eligible_ids
    from ..database import User
    from ..hr_requests import workflow
    from ..hr_requests.models import HRRequest, RequestEvent
    from ..i18n import t
    from ..permissions import holders
    from ..notifications import Notification, notify, notify_many
    from ..policies import AppSetting, get_policies
except ImportError:  # started from inside backend/ (legacy layout)
    import business_calendar
    from courses.activities import Activity, activity_eligible_ids
    from courses.dashboard import Course, CourseDecision, course_closed, course_eligible_ids
    from database import User
    from hr_requests import workflow
    from hr_requests.models import HRRequest, RequestEvent
    from i18n import t
    from permissions import holders
    from notifications import Notification, notify, notify_many
    from policies import AppSetting, get_policies

# kind -> interval in seconds
PERIODIC = {
    "scan.overdue_requests": 300,
    "scan.course_reminders": 3600,
    "scan.activity_reminders": 3600,
    "dispatch.deliveries": 60,
}


@job("scan.overdue_requests")
def overdue_requests(db, payload) -> str:
    """Requests past their target: record it on the timeline once, remind the
    responsible HR staff (once per repeat period) and, if the policy says so,
    tell the employee once. Nothing is decided automatically."""
    now = business_calendar.now()
    policies = get_policies(db)
    repeat = policies.overdue_reminder_repeat_hours * 3600
    handlers: dict[str, list[int]] = {}
    rows = db.execute(
        select(HRRequest, User.name)
        .join(User, User.id == HRRequest.employee_id)
        .where(HRRequest.due_at.is_not(None), HRRequest.due_at < now, HRRequest.status.in_(workflow.AWAITING_HR))
    ).all()
    sent = 0
    for entry, employee_name in rows:
        meta = workflow.CATEGORIES.get(entry.category)
        permission = meta.permission if meta else "requests"
        sensitive = bool(meta and meta.sensitive)
        if permission not in handlers:
            handlers[permission] = holders(db, permission)
        assignee = db.get(User, entry.assigned_to_id) if entry.assigned_to_id else None
        recipients = ([assignee.id] if assignee and assignee.id in handlers[permission]
                      else handlers[permission])
        # Mark it once on the timeline (internal: HR's own deadline tracking).
        if not db.scalar(select(RequestEvent.id).where(RequestEvent.request_id == entry.id,
                                                       RequestEvent.kind == "overdue",
                                                       RequestEvent.created_at >= entry.due_at)):
            db.add(RequestEvent(request_id=entry.id, actor_id=None, kind="overdue", internal=True,
                                created_at=now))
            if policies.notify_employee_when_overdue:
                notify(db, entry.employee_id, "request.delayed", t("n.delayed.title", reference=entry.reference),
                       t("n.delayed.body"), f"/requests?id={entry.id}",
                       dedupe_key=f"delayed:{entry.id}:{entry.due_at}")
        # One reminder per repeat period (default: once a day while overdue).
        period = (now - entry.due_at) // repeat
        due = business_calendar.local(entry.due_at).strftime("%Y-%m-%d %H:%M")
        kind = "private.request.overdue" if sensitive else "request.overdue"
        body = (t("n.overdue.body_private", due=due) if sensitive else
                t("n.overdue.body", category=t(f"category.{entry.category}"), name=employee_name, due=due))
        for uid in recipients:
            if notify(db, uid, kind, t("n.overdue.title", reference=entry.reference), body,
                      f"/admin/requests?id={entry.id}", dedupe_key=f"overdue:{entry.id}:{period}:{uid}"):
                sent += 1
    db.commit()
    return f"{len(rows)} overdue requests, {sent} reminders"


def _days_until(day: str | date, today: date) -> int | None:
    try:
        value = day if isinstance(day, date) else datetime.strptime(day, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return (value - today).days


@job("scan.course_reminders")
def course_reminders(db, payload) -> str:
    today = business_calendar.today()
    offsets = set(get_policies(db).course_reminder_days)
    sent = 0
    courses = db.scalars(select(Course).where(Course.archived_at.is_(None), Course.deleted_at.is_(None),
                                              Course.start_date >= today.isoformat()))
    for course in courses:
        days = _days_until(course.start_date, today)
        if days not in offsets:
            continue
        eligible = course_eligible_ids(db, course)
        decisions = dict(db.execute(select(CourseDecision.employee_id, CourseDecision.decision)
                                    .where(CourseDecision.course_id == course.id)).all())
        accepted = [uid for uid in eligible if decisions.get(uid) == "enrolled"]
        silent = [uid for uid in eligible if uid not in decisions]
        base = f"course:{course.id}:{course.start_date}:{days}"
        sent += notify_many(db, accepted, "course.reminder",
                            t("n.course_reminder.title", title=course.title, days=days),
                            t("n.course_reminder.body", start=course.start_date, location=course.location),
                            f"/courses?id={course.id}", dedupe_prefix=f"{base}:reminder")
        if not course_closed(course, today):
            sent += notify_many(db, silent, "course.no_response",
                                t("n.course_no_response.title", title=course.title),
                                t("n.course_no_response.body", start=course.start_date),
                                f"/courses?id={course.id}", dedupe_prefix=f"{base}:no-response")
    db.commit()
    return f"{sent} course reminders"


@job("scan.activity_reminders")
def activity_reminders(db, payload) -> str:
    today = business_calendar.today()
    offsets = set(get_policies(db).activity_reminder_days)
    sent = 0
    for activity in db.scalars(select(Activity).where(Activity.archived_at.is_(None), Activity.start_date >= today)):
        days = _days_until(activity.start_date, today)
        if days not in offsets:
            continue
        sent += notify_many(db, activity_eligible_ids(db, activity), "activity.reminder",
                            t("n.activity_reminder.title", title=activity.title, days=days),
                            t("n.activity_published.body", start=activity.start_date.isoformat(), location=activity.location),
                            f"/activities?id={activity.id}",
                            dedupe_prefix=f"activity:{activity.id}:{activity.start_date.isoformat()}:{days}")
    db.commit()
    return f"{sent} activity reminders"


CURSOR_KEY = "state.delivery_cursor"
MAX_DELIVERY_ATTEMPTS = 5


@job("dispatch.deliveries")
def dispatch_deliveries(db, payload) -> str:
    modes = delivery.channel_modes()
    enabled = [channel for channel, mode in modes.items() if mode != "off"]
    cursor_row = db.get(AppSetting, CURSOR_KEY)
    cursor = int(cursor_row.value) if cursor_row else 0
    now = business_calendar.now()
    queued = 0
    if not cursor_row:
        # First run: start from now; do not mail out the whole history.
        cursor = db.scalar(select(Notification.id).order_by(Notification.id.desc()).limit(1)) or 0
    else:
        new = db.execute(select(Notification, User).join(User, User.id == Notification.user_id)
                         .where(Notification.id > cursor).order_by(Notification.id).limit(2000)).all()
        for notification, user in new:
            cursor = notification.id
            contacts = {"email": user.email, "sms": user.phone}
            for channel in enabled:
                if contacts.get(channel) and user.active:
                    db.add(NotificationDelivery(notification_id=notification.id, channel=channel,
                                                destination=contacts[channel], status="pending",
                                                attempts=0, created_at=now))
                    queued += 1
    if cursor_row:
        cursor_row.value, cursor_row.updated_at = cursor, now
    else:
        db.add(AppSetting(key=CURSOR_KEY, value=cursor, updated_at=now))
    db.flush()

    results = {"sent": 0, "simulated": 0, "failed": 0, "skipped": 0}
    pending = db.execute(select(NotificationDelivery, Notification)
                         .join(Notification, Notification.id == NotificationDelivery.notification_id)
                         .where(NotificationDelivery.status == "pending").limit(200)).all()
    for item, notification in pending:
        adapter = delivery.adapter_for(item.channel)
        if adapter is None:
            continue  # channel switched off; keep pending
        title, body = notification.title, notification.body or ""
        if notification.kind.startswith("private."):
            # Confidential records (medical, complaints, disciplinary): email/SMS
            # carry a generic text only; the details stay behind the login.
            title, body = t("n.private.title"), t("n.private.body")
        link = delivery.public_link(notification.link)
        if link:
            body = f"{body}\n\n{link}".strip()
        item.attempts += 1
        try:
            item.status = adapter.send(item.destination, title, body)
            item.sent_at = business_calendar.now()
            item.last_error = None
            results[item.status] += 1
        except delivery.DeliveryError as error:
            item.last_error = str(error)[:500]
            if item.attempts >= MAX_DELIVERY_ATTEMPTS:
                item.status = "failed"
                results["failed"] += 1
    db.commit()
    return f"queued {queued}; " + ", ".join(f"{k} {v}" for k, v in results.items())


def utc(ts: int | None):
    return datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
