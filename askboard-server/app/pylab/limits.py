"""The effective limits of a run (plan 11 section 4.12): the lower of the workspace guardrail and the environment
for time and memory, the guardrail for rows, the environment for CPU and output size, and the platform for the rest.
GET /python-lab/limits returns `Limits.out()`; a submitted job keeps `Limits.for_job()` in its `limits` column so the
runner never reads settings again."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.models.python_lab import DEFAULT_RESOURCE_LIMITS, PythonLabEnvironment
from app.pylab import constants as c
from app.services import workspace as workspace_settings


@dataclass(frozen=True)
class Limits:
    timeout_seconds: int
    memory_mb: int
    cpu: float
    max_output_mb: int
    max_input_rows: int
    network_policy: str
    can_manage_environments: bool

    def out(self) -> dict[str, Any]:
        """The 6.1 reply, keys in the plan's order."""
        return {
            "max_code_bytes": c.MAX_CODE_BYTES,
            "max_timeout_seconds": self.timeout_seconds,
            "max_concurrent_jobs": c.MAX_CONCURRENT_JOBS,
            "max_input_rows": self.max_input_rows,
            "max_inputs": c.MAX_INPUTS,
            "max_output_mb": self.max_output_mb,
            "max_artifacts_per_job": c.MAX_ARTIFACTS_PER_JOB,
            "max_log_bytes": c.MAX_LOG_BYTES,
            "artifact_retention_days": c.ARTIFACT_RETENTION_DAYS,
            "cpu": self.cpu,
            "memory_mb": self.memory_mb,
            "network_policy": self.network_policy,
            "can_manage_environments": self.can_manage_environments,
        }

    def for_job(self) -> dict[str, Any]:
        """What the runner needs, stored on the job at submit time."""
        return {
            "timeout_seconds": self.timeout_seconds,
            "memory_mb": self.memory_mb,
            "cpu": self.cpu,
            "max_output_mb": self.max_output_mb,
            "max_input_rows": self.max_input_rows,
            "max_artifacts": c.MAX_ARTIFACTS_PER_JOB,
            "max_log_bytes": c.MAX_LOG_BYTES,
        }


def _number(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def effective(
    db: Session, organization_id: int, environment: PythonLabEnvironment, *, can_manage_environments: bool = False
) -> Limits:
    env = {**DEFAULT_RESOURCE_LIMITS, **(environment.resource_limits or {})}
    guard_timeout = int(workspace_settings.get_value(db, organization_id, "python_timeout_seconds"))
    guard_memory = int(workspace_settings.get_value(db, organization_id, "python_memory_mb"))
    guard_rows = int(workspace_settings.get_value(db, organization_id, "python_max_result_rows"))
    return Limits(
        timeout_seconds=max(1, min(guard_timeout, int(_number(env["timeout_seconds"], 600)))),
        memory_mb=max(64, min(guard_memory, int(_number(env["memory_mb"], 512)))),
        cpu=_number(env["cpu"], 1.0),
        max_output_mb=int(_number(env["max_output_mb"], 200)),
        max_input_rows=max(1, min(guard_rows, c.MAX_INPUT_ROWS)),
        network_policy="none",  # 4.7: our runs never have a network, whatever the environment says
        can_manage_environments=can_manage_environments,
    )
