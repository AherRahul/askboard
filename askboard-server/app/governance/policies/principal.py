"""Who a query runs as, for row and column rules (plan 07 sections 4.8.1 and 4.8.6, step 1).

Most data calls run as the signed-in member: the data paths pass their user id to `source.apply_security`.
Public links, embeds, TV screens and a public link's PDF have no member: they "see what their chosen role
sees". Their routes still hand the dashboard creator's id to the shared tile code (phase 06), so they wrap the
call in `seeing_as_role(link.role_id)`, and the compile step then uses the link's role instead of that id:
policies that target the role or everyone apply, and user variables have no value, so rules using them let
nothing through.

A ContextVar keeps that choice to the one request (FastAPI runs a sync route and everything it calls in one
context), so nothing can leak into another visitor's request.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar

from sqlalchemy.orm import Session

from app.models import ShareLink

_link_role: ContextVar[int | None] = ContextVar("dataviz_security_link_role", default=None)


@contextmanager
def seeing_as_role(role_id: int) -> Iterator[None]:
    """Run the data calls inside as a public link's, embed's or TV's role."""
    token = _link_role.set(role_id)
    try:
        yield
    finally:
        _link_role.reset(token)


def link_role() -> int | None:
    """The role a public page sees as, or None for a member's own request."""
    return _link_role.get()


def for_share_link(db: Session, share_link_id: int | None) -> AbstractContextManager[None]:
    """A public link's PDF runs as the link's role; a member's own PDF runs as them (no change)."""
    if share_link_id is None:
        return nullcontext()
    link = db.get(ShareLink, share_link_id)
    if link is None:
        return nullcontext()  # the print page refuses a job whose link is gone before it reads any data
    return seeing_as_role(link.role_id)
