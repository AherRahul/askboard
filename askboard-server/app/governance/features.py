"""Workspace features (plan 07 sections 3.19, 4.14 and 6.9).

One switch per part (submodule); a module's switch sets all of its parts that can be switched. No row means on.
A part that is off takes its rights out of everyone's effective set (app/governance/access.py), so its API
answers 403 `feature_disabled`; data and roles stay as they are, and switching back on restores everything.

Members & Access, Roles & Permissions, Audit Logs and Organization Profile are essential: they can't be switched
off (400 `feature_essential`).

What the workspace's plan leaves out (phase 12) shows as the "Not in your plan" pill: `plan_off` on a part whose
rights the plan takes away (`PLAN_FEATURE_RIGHTS`), on a module when all its parts are, and `plan_features`, the
plan's own switches (Slack, SMTP, public links, ...), for the cards that are not parts of the catalogue.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.envelope import ApiError, validation_error
from app.governance import catalogue
from app.governance.schemas import FeatureModuleOut, FeaturePartOut, FeaturesOut, WorkspacePlanFeatureOut
from app.models import WorkspaceFeatureSwitch
from app.plans import registry as plan_registry

UNKNOWN_PLACE = "Pick features from the list."
ESSENTIAL = "{name} can't be switched off."


def _rows(db: Session) -> dict[str, WorkspaceFeatureSwitch]:
    return {row.place: row for row in db.scalars(select(WorkspaceFeatureSwitch))}


def _part_on(rows: dict[str, WorkspaceFeatureSwitch], sub: catalogue.Submodule) -> bool:
    if sub.essential:
        return True
    row = rows.get(sub.place_key)
    return row is None or row.is_on


def _part_plan_off(sub: catalogue.Submodule, by_plan: frozenset[str]) -> bool:
    """A part is out of the plan when it has rights and the plan takes all of them away."""
    codes = [p.code for p in catalogue.permissions_of(sub.place_key)]
    return bool(codes) and all(code in by_plan for code in codes)


def features_out(db: Session, organization_id: int) -> FeaturesOut:
    from app.plans import service as plans  # imported late: the plan service reads models that import this one

    rows = _rows(db)
    by_plan = plans.plan_off_codes(db, organization_id)
    in_plan = plans.plan_features(db, organization_id)
    modules: list[FeatureModuleOut] = []
    for module in catalogue.ordered_modules():
        subs = catalogue.submodules_of(module.key)
        parts = [
            FeaturePartOut(
                place=sub.place_key,
                key=sub.key,
                name=sub.name,
                description=sub.description,
                essential=sub.essential or module.essential,
                switch=not (sub.essential or module.essential),
                plan_off=_part_plan_off(sub, by_plan),
                on=_part_on(rows, sub) or module.essential,
            )
            for sub in subs
        ]
        whole = module.essential or (bool(parts) and all(p.essential for p in parts))
        modules.append(
            FeatureModuleOut(
                place=module.key,
                key=module.key,
                name=module.name,
                description=module.description,
                icon=module.icon,
                essential=whole or any(p.essential for p in parts),
                whole_module_essential=whole,
                switch=not whole,
                plan_off=bool(parts) and all(p.plan_off for p in parts),
                on=whole or any(p.on for p in parts),
                submodules=parts,
            )
        )
    updated_at = db.scalar(select(func.max(WorkspaceFeatureSwitch.updated_at)))
    plan_list = [
        WorkspacePlanFeatureOut(key=spec.key, label=spec.label, group=spec.group, enabled=in_plan[spec.key])
        for spec in plan_registry.PLAN_FEATURES
    ]
    return FeaturesOut(
        enforced=True, configured=bool(rows), updated_at=updated_at, modules=modules, plan_features=plan_list
    )


def _targets(place: str) -> list[catalogue.Submodule] | None:
    """The parts a switch sets: one part, or every part of a module. None for an unknown place."""
    sub = catalogue.submodules_by_place().get(place)
    if sub is not None:
        return [sub]
    module = catalogue.modules_by_key().get(place)
    if module is None:
        return None
    return catalogue.submodules_of(module.key)


def save(db: Session, organization_id: int, user_id: int, switches: dict[str, bool]) -> None:
    """Apply the switches; one audit entry with each changed part's old and new state."""
    wanted: dict[str, bool] = {}
    for place, is_on in switches.items():
        parts = _targets(place)
        if parts is None:
            raise validation_error({"switches": UNKNOWN_PLACE})
        module = catalogue.modules_by_key().get(parts[0].module) if parts else None
        essential = [p for p in parts if p.essential or (module is not None and module.essential)]
        if not is_on and len(essential) == len(parts):
            name = module.name if module is not None and len(parts) > 1 else parts[0].name
            raise ApiError(400, "feature_essential", ESSENTIAL.format(name=name), {"place": place})
        for part in parts:
            if part not in essential:
                wanted[part.place_key] = is_on
    rows = _rows(db)
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for place, is_on in wanted.items():
        row = rows.get(place)
        was_on = row is None or row.is_on
        if row is None:
            if is_on:
                continue  # no row already means on
            db.add(
                WorkspaceFeatureSwitch(organization_id=organization_id, place=place, is_on=False, updated_by=user_id)
            )
        elif row.is_on != is_on:
            row.is_on = is_on
            row.updated_by = user_id
        if was_on != is_on:
            before[place], after[place] = was_on, is_on
    if after:
        audit.write(db, organization_id=organization_id, action="update", entity_type="workspace_features",
                    before=before, after=after)  # fmt: skip
    db.flush()
