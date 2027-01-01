"""The permission catalogue and roles (plan 07 sections 6.2 and 6.5)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, ok
from app.governance import catalogue, roles
from app.governance.schemas import (
    CatalogueModuleOut,
    CatalogueOut,
    CataloguePermissionOut,
    CatalogueSubmoduleOut,
    RoleDetailOut,
    RoleIn,
    RoleOut,
    RolePermissionItem,
    RolePermissionsIn,
    RolePermissionsOut,
    ScopesIn,
    ScopesOut,
)
from app.schemas import Empty

router = APIRouter(tags=["roles"], responses=ERROR_RESPONSES)


# --- Catalogue (6.2) -----------------------------------------------------------------------------------------------


@router.get("/permissions", name="permissions_catalogue", response_model=Envelope[CatalogueOut])
def permissions_catalogue(auth: Auth = Depends(workspace_auth)) -> JSONResponse:
    """Any member: the role editor, User Settings and AI tools read it. Modules in their place order, each
    with its parts and rights; `workspace_off` marks what this workspace switched off."""
    off = auth.access.off
    modules = []
    for module in catalogue.ordered_modules():
        parts = []
        for part in catalogue.submodules_of(module.key):
            part_off = part.place_key in off
            parts.append(
                CatalogueSubmoduleOut(
                    id=part.id,
                    key=part.key,
                    place=part.place_key,
                    name=part.name,
                    essential=part.essential,
                    workspace_off=part_off,
                    permissions=[
                        CataloguePermissionOut(
                            id=p.id,
                            action=p.action,
                            key=p.key,
                            code=p.code,
                            name=p.name,
                            description=p.description,
                            editor_label=catalogue.editor_label(p),
                            editor_description=catalogue.editor_description(p),
                            workspace_off=part_off,
                            plan_off=p.code in auth.access.plan_off,
                        )
                        for p in catalogue.permissions_of(part.place_key)
                    ],
                )
            )
        modules.append(
            CatalogueModuleOut(
                id=module.id,
                key=module.key,
                name=module.name,
                icon=None,  # null here; the features reply carries the icon
                editor_title=module.editor_title,
                essential=module.essential,
                workspace_off=bool(parts) and all(p.workspace_off for p in parts),
                submodules=parts,
            )
        )
    return ok(CatalogueOut(modules=modules))


# --- Roles (6.5) ---------------------------------------------------------------------------------------------------


@router.get("/roles", name="roles_list", response_model=PagedEnvelope[RoleOut])
def roles_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=100),
    q: str = "",
    is_active: bool | None = None,
    auth: Auth = Depends(workspace_auth),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Any member may list roles (the invite dialog and access rule targets need them); the counts need roles read
    or members read."""
    items = roles.list_roles(db, auth, q=q, is_active=is_active)
    start = (page - 1) * page_size
    return ok(items[start : start + page_size], meta={"page": page, "page_size": page_size, "total": len(items)})


@router.post("/roles", name="roles_create", response_model=Envelope[RoleDetailOut], status_code=201)
def roles_create(
    body: RoleIn, auth: Auth = Depends(require("roles.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    role = roles.create_role(
        db, auth, name=body.name, description=body.description, ids=body.permission_ids, active=body.is_active
    )
    db.commit()
    return ok(roles.role_detail(db, auth, role), status_code=201)


@router.get("/roles/{role_id}", name="roles_get", response_model=Envelope[RoleDetailOut])
def roles_get(role_id: int, auth: Auth = Depends(require("roles.read")), db: Session = Depends(get_db)) -> JSONResponse:
    return ok(roles.role_detail(db, auth, roles.get_role(db, role_id)))


@router.patch("/roles/{role_id}", name="roles_update", response_model=Envelope[RoleDetailOut])
def roles_update(
    role_id: int, body: RoleIn, auth: Auth = Depends(require("roles.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    role = roles.get_role(db, role_id)
    roles.update_role(
        db, auth, role, name=body.name, description=body.description, active=body.is_active,
        fields=body.model_fields_set,
    )  # fmt: skip
    if "permission_ids" in body.model_fields_set:
        roles.replace_permissions(db, auth, role, body.permission_ids)
    db.commit()
    return ok(roles.role_detail(db, auth, role))


@router.get("/roles/{role_id}/permissions", name="roles_permissions", response_model=Envelope[RolePermissionsOut])
def roles_permissions(
    role_id: int, auth: Auth = Depends(require("roles.read")), db: Session = Depends(get_db)
) -> JSONResponse:
    """Built-in roles store no rights (admin's are implicit, member's are none): both answer empty."""
    role = roles.get_role(db, role_id)
    ids = roles.permission_ids_of(db, [role.id]).get(role.id, [])
    items = [
        RolePermissionItem(id=p.id, key=p.key, action=p.action, name=p.name)
        for i in ids
        if (p := catalogue.by_id(i)) is not None
    ]
    return ok(RolePermissionsOut(permission_ids=ids, permissions=items))


@router.put("/roles/{role_id}/permissions", name="roles_set_permissions", response_model=Envelope[RolePermissionsOut])
def roles_set_permissions(
    role_id: int, body: RolePermissionsIn, auth: Auth = Depends(require("roles.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    role = roles.get_role(db, role_id)
    roles.replace_permissions(db, auth, role, body.permission_ids)
    db.commit()
    return roles_permissions(role_id, auth, db)


@router.delete("/roles/{role_id}", name="roles_delete", response_model=Envelope[Empty])
def roles_delete(
    role_id: int, auth: Auth = Depends(require("roles.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    roles.delete_role(db, auth, roles.get_role(db, role_id))
    db.commit()
    return ok({})


@router.get("/roles/{role_id}/scopes", name="roles_scopes", response_model=Envelope[ScopesOut])
def roles_scopes(
    role_id: int, auth: Auth = Depends(require("roles.read")), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(roles.scopes_reply(db, roles.get_role(db, role_id)))


@router.put("/roles/{role_id}/scopes", name="roles_set_scopes", response_model=Envelope[ScopesOut])
def roles_set_scopes(
    role_id: int, body: ScopesIn, auth: Auth = Depends(require("roles.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    role = roles.get_role(db, role_id)
    items = [(i.resource_type, i.resource_id) for i in body.items or []]
    roles.replace_scopes(db, auth, role, body.mode, items)
    db.commit()
    return ok(roles.scopes_reply(db, role))
