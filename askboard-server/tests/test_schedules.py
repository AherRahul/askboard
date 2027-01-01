"""Schedules (plan 10 section 4.5, 7.3 item 1): crons and phrases, plain-English descriptions, next runs
across daylight-saving changes, the 5-minute floor, and `POST /schedules/preview`."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.core import clock
from app.schedules import service
from app.schedules.service import ScheduleError
from tests.conftest import Org, browser, data, error, signed_in

# 21 Dec 2026, 12:00 UTC = 17:30 in India: the preview lists 22, 23 and 24 December.
NOON = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _frozen() -> None:
    clock.freeze(NOON)


# --- Descriptions and specs ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cron", "zone", "description", "spec"),
    [
        # The default of a new alert in an Indian browser.
        (
            "0 9 * * *",
            "Asia/Calcutta",
            "Every day at 09:00 (Asia/Calcutta)",
            {"timezone": "Asia/Calcutta", "frequency": "daily", "time": "09:00"},
        ),
        # "Weekdays (Mon-Fri)" in America/New York.
        (
            "0 9 * * 1-5",
            "America/New_York",
            "Weekdays at 09:00 (America/New_York)",
            {"timezone": "America/New_York", "frequency": "weekdays", "time": "09:00"},
        ),
        ("*/15 * * * *", "UTC", "Every 15 minutes", {"timezone": "UTC", "frequency": "minutes", "interval": 15}),
        ("0 * * * *", "UTC", "Every hour at :00", {"timezone": "UTC", "frequency": "hourly", "minute": 0}),
        ("30 * * * *", "UTC", "Every hour at :30", {"timezone": "UTC", "frequency": "hourly", "minute": 30}),
        (
            "30 8 * * 1",
            "UTC",
            "Every Monday at 08:30 (UTC)",
            {"timezone": "UTC", "frequency": "weekly", "time": "08:30", "days": [1]},
        ),
        (
            "0 9 * * 1,3,5",
            "UTC",
            "Every Monday, Wednesday and Friday at 09:00 (UTC)",
            {"timezone": "UTC", "frequency": "weekly", "time": "09:00", "days": [1, 3, 5]},
        ),
        (
            "0 9 * * 7",
            "UTC",
            "Every Sunday at 09:00 (UTC)",
            {"timezone": "UTC", "frequency": "weekly", "time": "09:00", "days": [0]},
        ),
        (
            "0 9 1 * *",
            "UTC",
            "On day 1 of every month at 09:00 (UTC)",
            {"timezone": "UTC", "frequency": "monthly", "time": "09:00", "day": 1},
        ),
        (
            "0 18 L * *",
            "UTC",
            "On the last day of every month at 18:00 (UTC)",
            {"timezone": "UTC", "frequency": "monthly", "time": "18:00", "day": "last"},
        ),
        (
            "0 */2 * * *",
            "UTC",
            "Custom schedule: 0 */2 * * * (UTC)",
            {"timezone": "UTC", "frequency": "custom", "cron": "0 */2 * * *"},
        ),
    ],
)
def test_descriptions_and_specs(cron: str, zone: str, description: str, spec: dict[str, object]) -> None:
    found = service.resolve(cron, zone)
    assert found.cron == cron
    assert found.description == description
    assert found.spec == spec


# --- Phrases ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("phrase", "cron"),
    [
        ("every monday at 8:30", "30 8 * * 1"),  # the example phrase
        ("Every Monday at 8:30", "30 8 * * 1"),
        ("every day at 9am", "0 9 * * *"),
        ("daily at 6:15 pm", "15 18 * * *"),
        ("every weekday at 6:00", "0 6 * * 1-5"),
        ("every 15 minutes", "*/15 * * * *"),
        ("every hour", "0 * * * *"),
        ("every hour at :30", "30 * * * *"),
        ("on the 1st of every month at 9:00", "0 9 1 * *"),
        ("on day 15 of every month at noon", "0 12 15 * *"),
        ("on the last day of every month at 17:00", "0 17 L * *"),
        ("every monday and friday at 7am", "0 7 * * 1,5"),
        ("every mon, wed and fri at 10:00", "0 10 * * 1,3,5"),
        ("every weekend at midnight", "0 0 * * 0,6"),
        ("every sunday", "0 9 * * 0"),
    ],
)
def test_phrases(phrase: str, cron: str) -> None:
    assert service.resolve(phrase, "UTC").cron == cron


@pytest.mark.parametrize(
    "text", ["", "hello", "0 9 * *", "61 * * * *", "0 9 * * * *", "every blursday at 9", "every day at 25:00"]
)
def test_unreadable_schedules(text: str) -> None:
    with pytest.raises(ScheduleError) as found:
        service.resolve(text, "UTC")
    assert found.value.code == "SCHEDULE_INVALID"
    assert found.value.message.startswith("This isn't a schedule we can read.")


def test_a_cron_that_never_fires_is_unreadable() -> None:
    with pytest.raises(ScheduleError) as found:
        service.resolve("0 9 30 2 *", "UTC")
    assert found.value.code == "SCHEDULE_INVALID"


def test_unknown_time_zone() -> None:
    with pytest.raises(ScheduleError) as found:
        service.resolve("0 9 * * *", "Mars/Olympus")
    assert found.value.code == "SCHEDULE_INVALID"
    assert "Mars/Olympus" in found.value.message


# --- The 5-minute floor ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("cron", ["* * * * *", "*/1 * * * *", "*/4 * * * *", "0,2 9 * * *", "every minute"])
def test_too_frequent(cron: str) -> None:
    with pytest.raises(ScheduleError) as found:
        service.resolve(cron, "UTC")
    assert found.value.code == "SCHEDULE_TOO_FREQUENT"
    assert found.value.message == "Schedules can run at most every 5 minutes."


def test_every_five_minutes_is_allowed() -> None:
    assert service.resolve("*/5 * * * *", "UTC").description == "Every 5 minutes"


def test_issue_for_the_checks() -> None:
    assert service.issue("0 9 * * *", "UTC") is None
    assert service.issue("* * * * *", "UTC") == ("SCHEDULE_TOO_FREQUENT", service.TOO_FREQUENT_MESSAGE)
    assert service.issue(None, "UTC") == ("SCHEDULE_INVALID", service.INVALID_MESSAGE)


# --- Next runs ------------------------------------------------------------------------------------------------------


def test_next_runs_in_the_zone() -> None:
    runs = service.next_runs("0 9 * * *", "Asia/Calcutta", 3)
    assert [r.isoformat() for r in runs] == [
        "2026-12-22T09:00:00+05:30",
        "2026-12-23T09:00:00+05:30",
        "2026-12-24T09:00:00+05:30",
    ]


def test_next_run_at_is_utc_and_strictly_after() -> None:
    at = service.next_run_at("0 12 * * *", "UTC")  # now is exactly 12:00
    assert at == datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    assert service.next_run_at("0 12 * * *", "UTC", after=at) == datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def test_nine_stays_nine_across_daylight_saving() -> None:
    # New York springs forward on 8 March 2026: 09:00 is 14:00 UTC before and 13:00 UTC after.
    clock.freeze(datetime(2026, 3, 6, 15, 0, tzinfo=UTC))
    runs = service.next_runs("0 9 * * *", "America/New_York", 3)
    assert [r.strftime("%d %H:%M") for r in runs] == ["07 09:00", "08 09:00", "09 09:00"]
    assert [r.astimezone(UTC).hour for r in runs] == [14, 13, 13]


def test_a_skipped_time_runs_at_the_next_minute_that_exists() -> None:
    # 02:30 doesn't exist in New York on 8 March 2026; that day it runs at 03:00.
    clock.freeze(datetime(2026, 3, 7, 12, 0, tzinfo=UTC))
    runs = service.next_runs("30 2 * * *", "America/New_York", 3)
    assert [r.strftime("%d %H:%M %z") for r in runs] == ["08 03:00 -0400", "09 02:30 -0400", "10 02:30 -0400"]


def test_a_repeated_hour_runs_once() -> None:
    # 01:30 happens twice in New York on 1 November 2026; it runs the first time only.
    clock.freeze(datetime(2026, 10, 31, 12, 0, tzinfo=UTC))
    runs = service.next_runs("30 1 * * *", "America/New_York", 2)
    assert [r.strftime("%d %H:%M %z") for r in runs] == ["01 01:30 -0400", "02 01:30 -0500"]


def test_last_day_of_the_month() -> None:
    clock.freeze(datetime(2027, 1, 15, tzinfo=UTC))
    runs = service.next_runs("0 9 L * *", "UTC", 3)
    assert [r.date().isoformat() for r in runs] == ["2027-01-31", "2027-02-28", "2027-03-31"]


# --- POST /schedules/preview -------------------------------------------------------------------------------------


def test_preview(org_a: Org) -> None:
    api = signed_in(org_a)
    body = {"schedule": "0 9 * * *", "timezone": "Asia/Calcutta", "count": 3}
    reply = data(api.post("/schedules/preview", json=body))
    assert reply == {
        "cron": "0 9 * * *",
        "timezone": "Asia/Calcutta",
        "description": "Every day at 09:00 (Asia/Calcutta)",
        "spec": {"timezone": "Asia/Calcutta", "frequency": "daily", "time": "09:00"},
        "next_runs": ["2026-12-22T09:00:00+05:30", "2026-12-23T09:00:00+05:30", "2026-12-24T09:00:00+05:30"],
    }


def test_preview_takes_a_phrase_and_a_member_may_ask(org_a: Org) -> None:
    api = signed_in(org_a, "member")
    reply = data(api.post("/schedules/preview", json={"schedule": "every monday at 8:30", "timezone": "UTC"}))
    assert reply["cron"] == "30 8 * * 1"
    assert reply["description"] == "Every Monday at 08:30 (UTC)"
    assert len(reply["next_runs"]) == 3


def test_preview_errors(org_a: Org) -> None:
    api = signed_in(org_a)
    bad = api.post("/schedules/preview", json={"schedule": "whenever", "timezone": "UTC"})
    assert bad.status_code == 400
    assert error(bad)["code"] == "invalid_schedule"
    assert error(bad)["message"].startswith("This isn't a schedule we can read.")
    fast = api.post("/schedules/preview", json={"schedule": "*/2 * * * *", "timezone": "UTC"})
    assert fast.status_code == 400
    assert error(fast)["message"] == "Schedules can run at most every 5 minutes."
    assert error(fast)["details"] == {"code": "SCHEDULE_TOO_FREQUENT"}
    many = api.post("/schedules/preview", json={"schedule": "0 9 * * *", "timezone": "UTC", "count": 11})
    assert many.status_code == 400


def test_preview_needs_a_signed_in_member(org_a: Org) -> None:
    response = browser(org_a).post("/schedules/preview", json={"schedule": "0 9 * * *", "timezone": "UTC"})
    assert response.status_code == 401
