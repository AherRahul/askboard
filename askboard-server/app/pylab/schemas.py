"""Request and reply shapes of the Python Lab routes in app/api/python_lab.py (plan 11 sections 6.1 to 6.5, 6.12,
6.14 and 6.15), for the OpenAPI document the web app's types come from.

Request fields are loose on purpose (`Any`): the services check them and answer with the plan's own messages instead
of pydantic's. Class names start with `PyLab` so they never clash with another module's (tests/test_openapi.py).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.pylab import constants as c

# A request's code may be longer than a run allows (validate reports it); this only bounds the request itself.
MAX_REQUEST_CODE = 50 * c.MAX_CODE_BYTES


# --- Requests ----------------------------------------------------------------------------------------------------


class PyLabCodeIn(BaseModel):
    """Validate and Format: `{code, environment_id?}`."""

    model_config = ConfigDict(extra="ignore")

    code: str = Field(default="", max_length=MAX_REQUEST_CODE)
    environment_id: int | None = None


class PyLabEnvironmentIn(BaseModel):
    """Create and edit an environment (6.3). On PATCH only the fields sent change."""

    model_config = ConfigDict(extra="ignore")

    name: Any = None
    description: Any = None
    python_version: Any = None
    packages: Any = None
    resource_limits: Any = None
    network_policy: Any = None
    allowed_hosts: Any = None


class PyLabScriptIn(BaseModel):
    """Save Script (6.15): `{name, description, code, environment_id, inputs}`; PATCH takes name, description and
    environment_id only."""

    model_config = ConfigDict(extra="ignore")

    name: Any = None
    description: Any = None
    code: Any = Field(default=None)
    environment_id: Any = None
    inputs: Any = None


class PyLabScriptVersionIn(BaseModel):
    """Save again (6.15): `{code, inputs, environment_id}` becomes the next version."""

    model_config = ConfigDict(extra="ignore")

    code: Any = None
    inputs: Any = None
    environment_id: Any = None


class PyLabSaveDatasetIn(BaseModel):
    """Save Dataset (3.17, 6.12)."""

    model_config = ConfigDict(extra="ignore")

    name: Any = None
    description: Any = None


# --- Replies -----------------------------------------------------------------------------------------------------


class PyLabLimitsOut(BaseModel):
    max_code_bytes: int
    max_timeout_seconds: int
    max_concurrent_jobs: int
    max_input_rows: int
    max_inputs: int
    max_output_mb: int
    max_artifacts_per_job: int
    max_log_bytes: int
    artifact_retention_days: int
    cpu: float
    memory_mb: int
    network_policy: str
    can_manage_environments: bool


class PyLabResourceLimits(BaseModel):
    cpu: float
    memory_mb: int
    timeout_seconds: int
    max_output_mb: int


class PyLabEnvironmentOut(BaseModel):
    """6.2's item; GET one, create, edit and set-default add `image_tag`, `build_log` and `created_by`."""

    name: str
    description: str | None
    python_version: str
    packages: list[str]
    resource_limits: PyLabResourceLimits
    network_policy: str
    allowed_hosts: list[str]
    id: int
    status: str
    is_default: bool
    is_system: bool
    built_at: str | None
    script_count: int
    created_at: str
    updated_at: str
    image_tag: str | None = None
    build_log: str | None = None
    created_by: int | None = None


class PyLabIssue(BaseModel):
    line: int
    col: int
    message: str


class PyLabValidateOut(BaseModel):
    valid: bool
    errors: list[PyLabIssue]
    warnings: list[PyLabIssue]
    imports: list[str]
    missing_packages: list[str]
    outputs_detected: list[str]


class PyLabFormatOut(BaseModel):
    code: str


class PyLabScriptItem(BaseModel):
    """A row of Saved Python Scripts (6.14): no code."""

    id: int
    name: str
    description: str | None
    environment_id: int | None
    version: int
    inputs: list[dict[str, Any]]
    created_by: int | None
    created_by_name: str
    updated_by: int | None
    updated_by_name: str
    created_at: str
    updated_at: str


class PyLabScriptOut(PyLabScriptItem):
    """One script with its code; `?version=n` gives version n's code, inputs and environment."""

    code: str
    latest_version: int


class PyLabScriptVersionOut(BaseModel):
    version: int
    environment_id: int | None
    created_by: int | None
    created_by_name: str
    created_at: str
    is_current: bool


class PyLabRecordDeleted(BaseModel):
    id: int
    deleted: bool
