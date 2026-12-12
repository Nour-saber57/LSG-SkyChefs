"""Working days and deadlines in the business timezone (Africa/Cairo).

All stored timestamps are UTC epoch seconds; this module only interprets
them in local business time. ``now()`` is the single clock used by
business rules so tests can freeze time.
"""

import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

_timezone = ZoneInfo("Africa/Cairo")
_frozen: float | None = None


def configure(timezone_name: str) -> None:
    global _timezone
    _timezone = ZoneInfo(timezone_name)


def tz() -> ZoneInfo:
    return _timezone


def now() -> int:
    return int(_frozen if _frozen is not None else time.time())


def freeze(timestamp: float | None) -> None:
    """Testing helper: pin the business clock (None to release it)."""
    global _frozen
    _frozen = timestamp


def local(timestamp: int | None = None) -> datetime:
    return datetime.fromtimestamp(now() if timestamp is None else timestamp, _timezone)


def today() -> date:
    return local().date()


def is_working_day(day: date, policies) -> bool:
    return day.weekday() in policies.working_days and day not in set(policies.public_holidays)


def next_working_day(day: date, policies) -> date:
    candidate = day + timedelta(days=1)
    for _ in range(366):
        if is_working_day(candidate, policies):
            return candidate
        candidate += timedelta(days=1)
    return candidate


def add_working_days(start: int, days: int, policies) -> int:
    """Deadline ``days`` working days after ``start``, same local time of day.

    Submitted on a non-working day, the clock starts at the beginning of the
    next working day.
    """
    moment = local(start)
    if not is_working_day(moment.date(), policies):
        moment = datetime.combine(next_working_day(moment.date(), policies), datetime.min.time(), _timezone)
    day = moment.date()
    for _ in range(days):
        day = next_working_day(day, policies)
    return int(datetime.combine(day, moment.timetz().replace(tzinfo=None), _timezone).timestamp())


def day_start(day: date) -> int:
    return int(datetime.combine(day, datetime.min.time(), _timezone).timestamp())


def add_working_hours(start: int, hours: int, policies) -> int:
    """Deadline after ``hours`` hours counted only on working days.

    The clock pauses on weekends and public holidays: 48 hours from Thursday
    10:00 (Friday and Saturday off) ends on Monday 10:00.
    """
    remaining = hours * 3600
    moment = local(start)
    for _ in range(3660):
        day = moment.date()
        if not is_working_day(day, policies):
            moment = datetime.combine(next_working_day(day, policies), datetime.min.time(), _timezone)
            continue
        day_end = datetime.combine(day + timedelta(days=1), datetime.min.time(), _timezone)
        available = int(day_end.timestamp() - moment.timestamp())
        if remaining <= available:
            return int(moment.timestamp()) + remaining
        remaining -= available
        moment = day_end
    return int(moment.timestamp())


def add_target(start: int, amount: int, unit: str, policies) -> int:
    """Deadline for a processing target expressed as ``amount`` ``unit``."""
    if unit == "elapsed_hours":
        return start + amount * 3600
    if unit == "working_hours":
        return add_working_hours(start, amount, policies)
    return add_working_days(start, amount, policies)
