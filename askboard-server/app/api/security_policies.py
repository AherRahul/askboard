"""Row and column security policies (plan 07 section 6.6).

Reading needs `security_policies.read`, changing `security_policies.manage` (validate and "Test as a member"
too); `/security-policies/mine` is for any member. A switched-off "Row & Column Security" part answers
403 `feature_disabled` here (the rules themselves keep holding: a switch never loosens data access).
The fixed paths come before `/{policy_id}` so "health" is never read as an id.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.core.envelope import ERROR_RESPONSES, Envelope, ok, validation_error
from app.governance.policies import service
from app.governance.policies.schemas import (
    MinePolicyOut,
    PolicyDeleted,
    PolicyDuplicateIn,
    PolicyIn,
    PolicyOptionsOut,
    PolicyOut,
    PolicyPreviewIn,
    PolicyPreviewOut,
    PolicyReportEnvelope,
    PolicyTemplateOut,
    PolicyValidateIn,
    PolicyValidateOut,
    SecurityHealthOut,
)

router = APIRouter(tags=["access rules"], responses=ERROR_RESPONSES)

READ = "security_policies.read"
MANAGE = "security_policies.manage"


@router.get("/security-policies", name="security_policies_list", response_model=Envelope[list[PolicyOut]])
def security_policies_list(
    dataset_id: int | None = None,
    policy_type: str | None = None,
    status: str | None = None,
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    if policy_type is not None and policy_type not in service.TYPES:
        raise validation_error({"policy_type": "Use rls or cls."})
    if status is not None and status not in service.STATUSES:
        raise validation_error({"status": "Use draft or active."})
    return ok(service.list_policies(db, dataset_id=dataset_id, policy_type=policy_type, status=status))


@router.get("/security-policies/health", name="security_policies_health", response_model=Envelope[SecurityHealthOut])
def security_policies_health(_: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.health(db))


@router.get(
    "/security-policies/templates", name="security_policies_templates", response_model=Envelope[list[PolicyTemplateOut]]
)
def security_policies_templates(
    dataset_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.templates(db, dataset_id))


@router.get("/security-policies/report", name="security_policies_report", response_model=PolicyReportEnvelope)
def security_policies_report(
    dataset_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    _: Auth = Depends(require(READ)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    rows, meta = service.report(db, dataset_id, page, page_size)
    return ok(rows, meta=meta)


@router.get("/security-policies/mine", name="security_policies_mine", response_model=Envelope[list[MinePolicyOut]])
def security_policies_mine(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.mine(db, auth.org_id, auth.user.id))


@router.get("/security-policies/options", name="security_policies_options", response_model=Envelope[PolicyOptionsOut])
def security_policies_options(_: Auth = Depends(require(READ)), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(service.options(db))


@router.post(
    "/security-policies/validate", name="security_policies_validate", response_model=Envelope[PolicyValidateOut]
)
def security_policies_validate(
    body: PolicyValidateIn, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.validate(db, body.model_dump()))


@router.post("/security-policies/preview", name="security_policies_preview", response_model=Envelope[PolicyPreviewOut])
def security_policies_preview(
    body: PolicyPreviewIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    payload = body.model_dump()
    payload["policy"] = body.policy.model_dump(exclude_unset=True) if body.policy is not None else {}
    return ok(service.preview(db, auth.org_id, payload))


@router.post("/security-policies", name="security_policies_create", response_model=Envelope[PolicyOut], status_code=201)
def security_policies_create(
    body: PolicyIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    policy = service.create(db, auth.org_id, auth.user.id, body.model_dump())
    return ok(service.detail(db, policy), meta={"warnings": service.warnings_for(db, policy)}, status_code=201)


@router.get("/security-policies/{policy_id}", name="security_policies_get", response_model=Envelope[PolicyOut])
def security_policies_get(
    policy_id: int, _: Auth = Depends(require(READ)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(service.detail(db, service.get_row(db, policy_id)))


@router.patch("/security-policies/{policy_id}", name="security_policies_update", response_model=Envelope[PolicyOut])
def security_policies_update(
    policy_id: int, body: PolicyIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    policy = service.update(db, service.get_row(db, policy_id), auth.user.id, body.model_dump(exclude_unset=True))
    return ok(service.detail(db, policy), meta={"warnings": service.warnings_for(db, policy)})


@router.post(
    "/security-policies/{policy_id}/duplicate", name="security_policies_duplicate", response_model=Envelope[PolicyOut],
    status_code=201,
)  # fmt: skip
def security_policies_duplicate(
    policy_id: int, body: PolicyDuplicateIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    policy = service.duplicate(db, service.get_row(db, policy_id), auth.user.id, body.name)
    return ok(service.detail(db, policy), status_code=201)


@router.delete(
    "/security-policies/{policy_id}", name="security_policies_delete", response_model=Envelope[PolicyDeleted]
)
def security_policies_delete(
    policy_id: int, _: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    service.remove(db, service.get_row(db, policy_id))
    return ok({"id": policy_id, "deleted": True})
