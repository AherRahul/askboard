"""Members of the current workspace (plan 07 section 6.3): the list, one member, Create user, edits, removal,
effective access, the export and an admin-sent password reset link. The two-step reset lives with the rest of
two-step sign-in."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import Auth, client_ip, get_db, require
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, ok
from app.governance import invitations, members
from app.governance.schemas import (
    CreatedUserOut,
    CreateUserIn,
    MemberAccessOut,
    MemberDetailOut,
    MemberItemOut,
    MemberPatchIn,
)
from app.schemas import Empty

router = APIRouter(tags=["members"], responses=ERROR_RESPONSES)


@router.get("/members", name="members_list", response_model=PagedEnvelope[MemberItemOut])
def members_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort: str = "-joined_at",
    q: str = "",
    status: str | None = None,
    auth: Auth = Depends(require("members.read")),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Active and Sign-in off members (removed ones leave the list). `is_active` is the membership's flag."""
    found = members.search(db, q=q, status=status, sort=sort)
    start = (page - 1) * page_size
    data = [members.item(r) for r in found[start : start + page_size]]
    return ok(data, meta={"page": page, "page_size": page_size, "total": len(found)})


@router.post("/members", name="members_create", response_model=Envelope[CreatedUserOut], status_code=201)
def members_create(
    body: CreateUserIn, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    """Create user (3.3): a new account with a temporary password shown once, or an existing account added
    with its own password untouched."""
    row, new_account, password = members.create_user(
        db, auth, full_name=body.full_name, email=body.email, role_id=body.role_id
    )
    db.commit()
    organization = auth.organization
    assert organization is not None
    url = members.notify_added(organization, row.user, new_account)
    reply = CreatedUserOut(
        member=members.item(row), new_account=new_account, temporary_password=password, sign_in_url=url
    )
    return ok(reply, status_code=201)


@router.get("/members/export", name="members_export", response_class=Response)
def members_export(
    q: str = "",
    status: str | None = None,
    sort: str = "-joined_at",
    include_invites: bool = False,
    auth: Auth = Depends(require("members.read")),
    db: Session = Depends(get_db),
) -> Response:
    """CSV of the current filter and search (3.1.4); `status=pending` exports only the open invites."""
    found = [] if status == "pending" else members.search(db, q=q, status=status, sort=sort)
    invites = []
    if include_invites or status == "pending":
        text = q.strip().lower()
        open_ones = invitations.replies(db, invitations.search(db, "pending"))
        invites = [
            {"email": i.email, "role": i.role.name if i.role else None, "status": i.status, "created_at": i.created_at}
            for i in open_ones
            if not text or text in i.email.lower() or (i.role is not None and text in i.role.name.lower())
        ]
    body = members.export_csv(db, auth, found, invites)
    db.commit()
    organization = auth.organization
    assert organization is not None
    name = f"members-{organization.slug}-{date.today().isoformat()}.csv"
    return Response(
        body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/members/{user_id}", name="members_get", response_model=Envelope[MemberDetailOut])
def members_get(
    user_id: int, auth: Auth = Depends(require("members.read")), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(members.detail(db, members.get_row(db, user_id)))


@router.patch("/members/{user_id}", name="members_update", response_model=Envelope[MemberDetailOut])
def members_update(
    user_id: int, body: MemberPatchIn, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    row = members.get_row(db, user_id)
    members.update_member(
        db, auth, row,
        first_name=body.first_name, last_name=body.last_name, full_name=body.full_name,
        role_ids=body.role_ids, is_active=body.is_active, fields=set(body.model_fields_set),
    )  # fmt: skip
    db.commit()
    return ok(members.detail(db, members.get_row(db, user_id)))


@router.delete("/members/{user_id}", name="members_remove", response_model=Envelope[Empty])
def members_remove(
    user_id: int, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    members.remove_member(db, auth, members.get_row(db, user_id))
    db.commit()
    return ok({})


@router.get("/members/{user_id}/access", name="members_access", response_model=Envelope[MemberAccessOut])
def members_access(
    user_id: int, auth: Auth = Depends(require("members.read")), db: Session = Depends(get_db)
) -> JSONResponse:
    """Check their access (3.1.3): rights with the roles giving them, reach per kind, and the row and
    column rules covering them."""
    return ok(members.access_of(db, auth, members.get_row(db, user_id)))


@router.post("/members/{user_id}/password-reset", name="members_password_reset", response_model=Envelope[Empty])
def members_password_reset(
    user_id: int, request: Request, auth: Auth = Depends(require("members.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    members.send_password_reset(db, auth, members.get_row(db, user_id), client_ip(request))
    return ok({})
