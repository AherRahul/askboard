"""Schedule preview (plan 10 section 4.5), shared by the alert and report dialog and the workflow schedule dialog.

- `POST /schedules/preview`: `schedule` as a 5-field cron or a phrase ("every monday at 8:30"), a
  `timezone` and `count` (1 to 10). Replies with the cron, the description, the picker's `spec` and the next
  runs as ISO times with the zone's offset ("2026-12-22T09:00:00+05:30"). 400 `invalid_schedule` with the
  sentence the picker shows when the schedule can't be read or runs more often than every 5 minutes.

Any signed-in member may preview: it reads nothing of the workspace but its address.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.deps import Auth, workspace_auth
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, ok
from app.schedules import service

router = APIRouter(prefix="/schedules", tags=["schedules"], responses=ERROR_RESPONSES)


class SchedulePreviewIn(BaseModel):
    schedule: str = Field(max_length=200)
    timezone: str = Field(max_length=64)
    count: int = Field(default=3, ge=1, le=10)


class SchedulePreviewOut(BaseModel):
    cron: str
    timezone: str
    description: str
    # {"timezone", "frequency": minutes | hourly | daily | weekdays | weekly | monthly | custom, ...}
    spec: dict[str, Any]
    next_runs: list[str]


@router.post("/preview", name="schedules_preview", response_model=Envelope[SchedulePreviewOut])
def schedules_preview(body: SchedulePreviewIn, auth: Auth = Depends(workspace_auth)) -> JSONResponse:
    """Read a cron or phrase in a time zone and say when it runs next."""
    try:
        found = service.resolve(body.schedule, body.timezone)
        runs = service.next_runs(found.cron, found.timezone, body.count)
    except service.ScheduleError as error:
        raise ApiError(400, "invalid_schedule", error.message, {"code": error.code}) from error
    return ok(
        SchedulePreviewOut(
            cron=found.cron,
            timezone=found.timezone,
            description=found.description,
            spec=found.spec,
            next_runs=[run.isoformat() for run in runs],
        )
    )
