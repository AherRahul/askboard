"""Reply and request shapes of the security policies API (plan 07 section 6.6).

Request bodies use loose optional fields, as elsewhere: the service checks them and answers with the plan's
own messages ("Give the policy a name.") instead of pydantic's.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.schemas import Model, UtcDatetime

# --- Policies ------------------------------------------------------------------------------------------------------


class PolicyTargetIn(BaseModel):
    type: str
    id: int


class PolicyIn(BaseModel):
    """POST /security-policies, PATCH (every field optional there) and the dialog's fields in a preview."""

    name: str | None = None
    description: str | None = None
    policy_type: str | None = None
    dataset_id: int | None = None
    status: str | None = None
    applies_to_everyone: bool | None = None
    targets: list[PolicyTargetIn] | None = None
    condition: str | None = None
    hidden_columns: list[str] | None = None


class PolicyTargetOut(Model):
    type: str
    id: int
    name: str


class PolicyDatasetRef(Model):
    id: int
    name: str


class PolicyOut(Model):
    id: int
    name: str
    description: str | None
    policy_type: str
    status: str
    dataset: PolicyDatasetRef
    applies_to_everyone: bool
    targets: list[PolicyTargetOut]
    condition: str | None
    hidden_columns: list[str] | None
    columns_used: list[str]
    variables_used: list[str]
    is_valid: bool
    invalid_reason: str | None
    covers_members: int
    version: int
    created_by: int | None
    updated_by: int | None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class PolicyDeleted(Model):
    id: int
    deleted: bool


class PolicyDuplicateIn(BaseModel):
    name: str | None = None


# --- Validate, templates -------------------------------------------------------------------------------------------


class PolicyValidateIn(BaseModel):
    dataset_id: int | None = None
    condition: str | None = None


class PolicyValidateError(Model):
    code: str
    message: str
    suggestion: str | None = None
    position: dict[str, int] | None = None


class PolicyValidateOut(Model):
    valid: bool
    error: PolicyValidateError | None
    columns_used: list[str]
    variables_used: list[str]


class PolicyTemplateOut(Model):
    label: str
    condition: str


# --- Health (4.9) ----------------------------------------------------------------------------------------------------


class BrokenRuleOut(Model):
    id: int
    name: str
    dataset_id: int
    dataset_name: str
    reason: str


class SensitiveDatasetOut(Model):
    id: int
    name: str
    columns: list[str]


class SiblingOut(Model):
    dataset_id: int
    dataset_name: str
    sibling_of_id: int
    sibling_of_name: str


class SecurityHealthOut(Model):
    datasets_total: int
    datasets_protected: int
    coverage_percent: int
    rules_total: int
    rules_active: int
    rules_valid: int
    rules_row: int
    rules_column: int
    rules_draft: int
    rules_broken: list[BrokenRuleOut]
    unprotected_sensitive_datasets: list[SensitiveDatasetOut]
    unprotected_siblings: list[SiblingOut]


# --- Who's covered, mine, options ----------------------------------------------------------------------------------


class PolicyReportUser(Model):
    id: int
    name: str
    email: str


class PolicyRefOut(Model):
    id: int
    name: str


class PolicyReportRowOut(Model):
    user: PolicyReportUser
    roles: list[str]
    row_policies: list[PolicyRefOut]
    column_policies: list[PolicyRefOut]
    hidden_columns: list[str]
    sees_nothing: bool


class PolicyReportMeta(Model):
    total: int
    page: int
    page_size: int
    members: int


class PolicyReportEnvelope(BaseModel):
    success: bool = True
    data: list[PolicyReportRowOut]
    meta: PolicyReportMeta


class MinePolicyOut(Model):
    id: int
    dataset_id: int
    policy_type: str


class PolicyOptionDataset(Model):
    id: int
    name: str


class PolicyOptionRole(Model):
    id: int
    name: str
    is_system: bool
    members: int


class PolicyOptionMember(Model):
    id: int
    name: str
    email: str
    roles: list[str]


class PolicyOptionsOut(Model):
    datasets: list[PolicyOptionDataset]
    roles: list[PolicyOptionRole]
    members: list[PolicyOptionMember]


# --- Test as a member ------------------------------------------------------------------------------------------------


class PolicyPreviewIn(BaseModel):
    user_id: int | None = None
    policy: PolicyIn | None = None
    policy_id: int | None = None
    limit: int | None = None


class PolicyPreviewColumn(Model):
    name: str
    data_type: str | None


class PolicyPreviewOut(Model):
    columns: list[PolicyPreviewColumn]
    rows: list[list[Any]]
    row_count: int
    visible_rows: int
    total_rows: int
    applied_policies: list[PolicyRefOut]
    hidden_columns: list[str]
    sees_nothing: bool
    user: PolicyReportUser
