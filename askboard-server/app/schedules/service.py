"""Schedules (plan 10 section 4.5), shared by alerts, reports and workflows.

A schedule is a 5-field cron (minute, hour, day of month, month, day of week; 0 or 7 = Sunday; `L` = the last
day of the month) plus an IANA time zone. People may also type a phrase ("every monday at 8:30"); `resolve`
turns either into the cron, a description ("Every day at 09:00 (Asia/Calcutta)") and a
`spec` the picker opens from (`{"timezone", "frequency": "daily", "time": "09:00"}`).

Next runs are worked out on the wall clock of the schedule's zone and then placed in time, so 09:00 stays 09:00
across daylight-saving changes: a time the clocks skip runs at the next minute that exists, and a repeated hour
runs once (the first time round). Schedules may run at most every 5 minutes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import CroniterBadDateError, croniter
from sqlalchemy.orm import Session

from app.core import clock

MIN_INTERVAL_MINUTES = 5
# How many runs ahead the "too frequent" check looks: enough to catch two runs close together once a day.
FREQUENCY_SAMPLE = 64

INVALID = "SCHEDULE_INVALID"
TOO_FREQUENT = "SCHEDULE_TOO_FREQUENT"
INVALID_MESSAGE = (
    "This isn't a schedule we can read. Try a cron expression such as 0 9 * * 1 or a phrase such as "
    "every monday at 9:00."
)
TOO_FREQUENT_MESSAGE = f"Schedules can run at most every {MIN_INTERVAL_MINUTES} minutes."
UNKNOWN_ZONE_MESSAGE = "We don't know the time zone {zone}. Choose one from the list, such as America/New_York."

DAY_NAMES = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
_DAY_WORDS = {
    "sun": 0,
    "sunday": 0,
    "sundays": 0,
    "mon": 1,
    "monday": 1,
    "mondays": 1,
    "tue": 2,
    "tues": 2,
    "tuesday": 2,
    "tuesdays": 2,
    "wed": 3,
    "wednesday": 3,
    "wednesdays": 3,
    "thu": 4,
    "thur": 4,
    "thurs": 4,
    "thursday": 4,
    "thursdays": 4,
    "fri": 5,
    "friday": 5,
    "fridays": 5,
    "sat": 6,
    "saturday": 6,
    "saturdays": 6,
}


class ScheduleError(ValueError):
    """A schedule we can't use. `code` is SCHEDULE_INVALID or SCHEDULE_TOO_FREQUENT; `message` is for people."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Schedule:
    cron: str
    timezone: str
    description: str
    spec: dict[str, Any]


# --- Time zones -------------------------------------------------------------------------------------------------


def zone(name: str | None) -> ZoneInfo:
    """The IANA zone, or ScheduleError. Names are matched as written ("Asia/Calcutta" and "Asia/Kolkata" both)."""
    if not name:
        raise ScheduleError(INVALID, UNKNOWN_ZONE_MESSAGE.format(zone="(none)"))
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ScheduleError(INVALID, UNKNOWN_ZONE_MESSAGE.format(zone=name)) from error


def workspace_timezone(db: Session, organization_id: int) -> str:
    """The workspace's zone from General & regional (phase 00), else UTC: the default of a new workflow."""
    from app.models import WorkspacePreferences

    prefs = db.get(WorkspacePreferences, organization_id)
    name = prefs.timezone if prefs is not None and prefs.timezone else "UTC"
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return "UTC"
    return name


# --- Cron ---------------------------------------------------------------------------------------------------------


def _fields(cron: str) -> list[str]:
    parts = cron.split()
    if len(parts) != 5 or not croniter.is_valid(" ".join(parts)):
        raise ScheduleError(INVALID, INVALID_MESSAGE)
    return parts


def normalize_cron(cron: str) -> str:
    """One space between the five fields; ScheduleError when it isn't a 5-field cron."""
    return " ".join(_fields(cron.strip()))


def _whole(text: str, low: int, high: int) -> int | None:
    if not text.isdigit():
        return None
    value = int(text)
    return value if low <= value <= high else None


def _days_of(field: str) -> list[int] | None:
    """A day-of-week field as sorted days 0-6 (Sunday 0), or None for "*" or anything we can't list."""
    if field == "*":
        return None
    days: set[int] = set()
    for part in field.split(","):
        if "-" in part:
            low_text, high_text = part.split("-", 1)
            low, high = _whole(low_text, 0, 7), _whole(high_text, 0, 7)
            if low is None or high is None or low > high:
                return None
            days.update(d % 7 for d in range(low, high + 1))
        else:
            day = _whole(part, 0, 7)
            if day is None:
                return None
            days.add(day % 7)
    return sorted(days)


def spec_of(cron: str, timezone: str) -> dict[str, Any]:
    """The picker's view of a cron. Anything the picker can't show is `custom`."""
    minute, hour, dom, month, dow = _fields(cron)
    base: dict[str, Any] = {"timezone": timezone}
    every = re.fullmatch(r"\*/(\d+)", minute)
    if every and (hour, dom, month, dow) == ("*", "*", "*", "*"):
        return base | {"frequency": "minutes", "interval": int(every.group(1))}
    m = _whole(minute, 0, 59)
    if m is not None and (hour, dom, month, dow) == ("*", "*", "*", "*"):
        return base | {"frequency": "hourly", "minute": m}
    h = _whole(hour, 0, 23)
    if m is None or h is None or month != "*":
        return base | {"frequency": "custom", "cron": cron}
    time = f"{h:02d}:{m:02d}"
    if dom == "*" and dow == "*":
        return base | {"frequency": "daily", "time": time}
    if dom == "*":
        days = _days_of(dow)
        if days == [1, 2, 3, 4, 5]:
            return base | {"frequency": "weekdays", "time": time}
        if days:
            return base | {"frequency": "weekly", "time": time, "days": days}
    if dow == "*":
        if dom == "L":
            return base | {"frequency": "monthly", "time": time, "day": "last"}
        day = _whole(dom, 1, 31)
        if day is not None:
            return base | {"frequency": "monthly", "time": time, "day": day}
    return base | {"frequency": "custom", "cron": cron}


def _and_list(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def describe(cron: str, timezone: str) -> str:
    """The sentence under the picker: "Every day at 09:00 (Asia/Calcutta)", "Weekdays at 09:00 (...)"."""
    spec = spec_of(cron, timezone)
    frequency = spec["frequency"]
    if frequency == "minutes":
        n = spec["interval"]
        return "Every minute" if n == 1 else f"Every {n} minutes"
    if frequency == "hourly":
        return f"Every hour at :{spec['minute']:02d}"
    zone_part = f"({timezone})"
    if frequency == "daily":
        return f"Every day at {spec['time']} {zone_part}"
    if frequency == "weekdays":
        return f"Weekdays at {spec['time']} {zone_part}"
    if frequency == "weekly":
        days = [DAY_NAMES[d] for d in spec["days"]]
        return f"Every {_and_list(days)} at {spec['time']} {zone_part}"
    if frequency == "monthly":
        if spec["day"] == "last":
            return f"On the last day of every month at {spec['time']} {zone_part}"
        return f"On day {spec['day']} of every month at {spec['time']} {zone_part}"
    return f"Custom schedule: {cron} {zone_part}"


# --- Phrases ------------------------------------------------------------------------------------------------------

_TIME = r"(?:at\s+)?(?P<time>noon|midnight|\d{1,2}(?::\d{2})?\s*(?:am|pm)?)"


def _clock(text: str | None) -> tuple[int, int] | None:
    """ "9", "9am", "8:30", "6:00 pm", "noon", "midnight" as (hour, minute); None when absent; error when bad."""
    if text is None:
        return None
    text = text.strip()
    if text == "noon":
        return 12, 0
    if text == "midnight":
        return 0, 0
    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)
    if not match:
        raise ScheduleError(INVALID, INVALID_MESSAGE)
    hour, minute, half = int(match.group(1)), int(match.group(2) or 0), match.group(3)
    if half:
        if not 1 <= hour <= 12:
            raise ScheduleError(INVALID, INVALID_MESSAGE)
        hour = hour % 12 + (12 if half == "pm" else 0)
    if hour > 23 or minute > 59:
        raise ScheduleError(INVALID, INVALID_MESSAGE)
    return hour, minute


def _at(match: re.Match[str]) -> tuple[int, int]:
    """The phrase's time, 09:00 when it gives none (the picker's default)."""
    return _clock(match.group("time")) or (9, 0)


def _ordinal(text: str) -> int:
    day = int(re.sub(r"(st|nd|rd|th)$", "", text))
    if not 1 <= day <= 31:
        raise ScheduleError(INVALID, INVALID_MESSAGE)
    return day


def phrase_to_cron(text: str) -> str | None:
    """A phrase as a cron, or None when the text isn't a phrase we know (it may still be a cron)."""
    t = re.sub(r"\s+", " ", text.strip().lower()).rstrip(".")
    t = t.replace("every single", "every")
    if m := re.fullmatch(r"every (?P<n>\d+) ?(?:minutes|minute|mins|min)", t):
        n = int(m.group("n"))
        return "* * * * *" if n == 1 else f"*/{n} * * * *"
    if t in ("every minute", "each minute"):
        return "* * * * *"
    if m := re.fullmatch(r"(?:every hour|hourly)(?: at (?::|minute )?(?P<min>\d{1,2}))?", t):
        minute = int(m.group("min") or 0)
        if minute > 59:
            raise ScheduleError(INVALID, INVALID_MESSAGE)
        return f"{minute} * * * *"
    if m := re.fullmatch(rf"(?:every day|daily|each day)(?: {_TIME})?", t):
        h, mi = _at(m)
        return f"{mi} {h} * * *"
    if m := re.fullmatch(rf"(?:every weekday|weekdays|on weekdays|every workday)(?: {_TIME})?", t):
        h, mi = _at(m)
        return f"{mi} {h} * * 1-5"
    if m := re.fullmatch(rf"(?:every weekend|weekends|on weekends)(?: {_TIME})?", t):
        h, mi = _at(m)
        return f"{mi} {h} * * 0,6"
    days_pattern = r"(?P<days>[a-z]+(?:(?:,\s*|\s+and\s+|\s*,\s*and\s+)[a-z]+)*)"
    if m := re.fullmatch(rf"(?:every|on) {days_pattern}(?: {_TIME})?", t):
        words = re.split(r",\s*and\s+|,\s*|\s+and\s+", m.group("days"))
        if all(w in _DAY_WORDS for w in words):
            h, mi = _at(m)
            days = sorted({_DAY_WORDS[w] for w in words})
            return f"{mi} {h} * * {','.join(str(d) for d in days)}"
        return None
    last = r"(?:on )?the last day of (?:every|each) month|monthly on the last day|every month on the last day"
    if m := re.fullmatch(rf"(?:{last})(?: {_TIME})?", t):
        h, mi = _at(m)
        return f"{mi} {h} L * *"
    nth = r"(?P<day>\d{1,2}(?:st|nd|rd|th)?)"
    month_forms = (
        rf"(?:on )?the {nth} of (?:every|each) month",
        rf"(?:on )?day {nth} of (?:every|each) month",
        rf"monthly on (?:the |day )?{nth}",
        rf"every month on (?:the |day )?{nth}",
    )
    for form in month_forms:
        if m := re.fullmatch(rf"{form}(?: {_TIME})?", t):
            h, mi = _at(m)
            return f"{mi} {h} {_ordinal(m.group('day'))} * *"
    if m := re.fullmatch(rf"(?:every month|monthly)(?: {_TIME})?", t):
        h, mi = _at(m)
        return f"{mi} {h} 1 * *"
    return None


# --- Runs ---------------------------------------------------------------------------------------------------------


def _place(naive: datetime, tz: ZoneInfo) -> datetime:
    """A wall-clock time in the zone as an aware time. A time the clocks skip moves to the next minute that exists;
    a repeated time is its first occurrence (fold 0)."""
    candidate = naive
    for _ in range(24 * 60):  # a gap is at most a few hours
        aware = candidate.replace(tzinfo=tz, fold=0)
        if aware.astimezone(UTC).astimezone(tz).replace(tzinfo=None) == candidate:
            return aware
        candidate += timedelta(minutes=1)
    return naive.replace(tzinfo=tz)


def _runs(cron: str, tz: ZoneInfo, after: datetime, count: int) -> list[datetime]:
    """The next `count` runs strictly after `after` (aware), in the zone."""
    wall = after.astimezone(tz).replace(tzinfo=None, second=0, microsecond=0)
    it = croniter(cron, wall)
    runs: list[datetime] = []
    guard = 0
    while len(runs) < count and guard < count * 4 + 64:
        guard += 1
        try:
            placed = _place(it.get_next(datetime), tz)
        except CroniterBadDateError:  # a date that never comes, such as 30 February
            break
        if placed > after and (not runs or placed > runs[-1]):
            runs.append(placed)
    return runs


def _check_frequency(cron: str, tz: ZoneInfo) -> None:
    runs = _runs(cron, tz, clock.now(), FREQUENCY_SAMPLE)
    gaps = (later - earlier for earlier, later in pairwise(runs))
    if any(gap < timedelta(minutes=MIN_INTERVAL_MINUTES) for gap in gaps):
        raise ScheduleError(TOO_FREQUENT, TOO_FREQUENT_MESSAGE)


def resolve(schedule: str, timezone: str) -> Schedule:
    """A cron or a phrase, checked: the cron, the description and the spec. Raises ScheduleError."""
    tz = zone(timezone)
    text = (schedule or "").strip()
    if not text:
        raise ScheduleError(INVALID, INVALID_MESSAGE)
    cron = phrase_to_cron(text)
    cron = normalize_cron(cron if cron is not None else text)
    _check_frequency(cron, tz)
    if not _runs(cron, tz, clock.now(), 1):  # a cron that never fires (30 February)
        raise ScheduleError(INVALID, INVALID_MESSAGE)
    return Schedule(cron=cron, timezone=timezone, description=describe(cron, timezone), spec=spec_of(cron, timezone))


def issue(cron: str | None, timezone: str | None) -> tuple[str, str] | None:
    """The issue a stored schedule has, as (code, message), or None. For the alert and workflow checks."""
    try:
        resolve(cron or "", timezone or "")
    except ScheduleError as error:
        return error.code, error.message
    return None


def next_runs(cron: str, timezone: str, count: int = 3, after: datetime | None = None) -> list[datetime]:
    """The next runs, aware in the schedule's zone (for the preview box)."""
    tz = zone(timezone)
    return _runs(normalize_cron(cron), tz, after or clock.now(), count)


def next_run_at(cron: str, timezone: str, after: datetime | None = None) -> datetime:
    """The next run strictly after `after` (default now), as aware UTC: what `next_run_at` columns store."""
    runs = next_runs(cron, timezone, 1, after)
    if not runs:  # a cron that never fires again (Feb 30): treat as unreadable
        raise ScheduleError(INVALID, INVALID_MESSAGE)
    return runs[0].astimezone(UTC)
