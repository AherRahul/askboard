"""`python -m app.cli plans <command>`: the operator's plan tools (plan 12 section 4.9).

    show SLUG
    assign SLUG --plan team [--period monthly|yearly|none] [--members 5] [--extra 2] [--starts now|period_end]
    set-limit SLUG KEY N|none        clear-limit SLUG KEY
    set-feature SLUG KEY on|off      clear-feature SLUG KEY
    extend-trial SLUG --days 7
    renew SLUG
    cancel SLUG [--now]
    support SLUG [--email x] [--url y]
    move-address SLUG NEW-SLUG

Each change is one transaction through `app.plans.operator`, so it writes the same events and audit entries as the
staff endpoints. A refusal prints its sentence and exits with status 1.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import platform_session
from app.models import Organization
from app.plans import operator, registry

EVENTS_PRINTED = 10


def _when(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M UTC") if value else "-"


def _limit_text(value: int | None) -> str:
    return "no limit" if value is None else str(value)


def show(db: Session, organization: Organization) -> None:
    found = operator.detail(db, organization)
    sub = found.subscription
    print(f"{organization.name} ({organization.slug}) - {get_settings().workspace_url(organization.slug)}")
    cancelled = " (cancel scheduled)" if sub.cancel_scheduled else ""
    print(f"  plan      {sub.plan_key}, {found.computed.status}{cancelled}")
    print(f"  trial     {_when(sub.trial_started_at)} to {_when(sub.trial_ends_at)}")
    period = f"{_when(sub.current_period_start)} to {_when(sub.current_period_end)}"
    print(f"  period    {period} ({sub.billing_period or '-'})")
    if found.computed.grace_ends_at:
        print(f"  grace     until {_when(found.computed.grace_ends_at)}")
    if found.computed.locked_at:
        print(f"  locked    since {_when(found.computed.locked_at)}")
    if sub.pending_plan_key:
        print(f"  pending   {sub.pending_plan_key} from {_when(sub.pending_effective_at)}")
    if sub.members_included is not None:
        print(f"  members   {sub.members_included} included + {sub.extra_members or 0} extra")
    if sub.support_email or sub.support_url:
        print(f"  support   {sub.support_email or '-'} {sub.support_url or ''}".rstrip())
    print("  limits")
    for spec in registry.LIMITS:
        used = spec.counter(db, organization.id) if spec.kind == "count" and spec.counter else None
        maximum = _limit_text(found.limits[spec.key])
        shown = f"{used} / {maximum}" if used is not None else maximum
        mark = " (override)" if spec.key in found.limit_overrides else ""
        print(f"    {spec.key:<28} {shown}{mark}")
    off = [key for key, on in found.features.items() if not on]
    print(f"  features  {'all on' if not off else 'off: ' + ', '.join(off)}")
    for key, enabled in found.feature_overrides.items():
        print(f"    override {key} {'on' if enabled else 'off'}")
    print("  latest events")
    for event in found.events[:EVENTS_PRINTED]:
        moved = f" {event.from_status or '-'} -> {event.to_status}" if event.to_status else ""
        print(f"    {_when(event.created_at)}  {event.kind}{moved}")


def _members(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        raise SystemExit(operator.BAD_MEMBERS) from None


def _maximum(value: str) -> int | None:
    if value.strip().lower() == "none":
        return None
    try:
        return int(value)
    except ValueError:
        raise SystemExit(operator.BAD_MAX) from None


def _switch(value: str) -> bool:
    if value.lower() not in ("on", "off"):
        raise SystemExit("Say on or off.")
    return value.lower() == "on"


def parser() -> argparse.ArgumentParser:
    found = argparse.ArgumentParser(prog="python -m app.cli plans", description="Plans, limits and the trial (4.9).")
    commands = found.add_subparsers(dest="command", required=True)
    commands.add_parser("show").add_argument("slug")
    assign = commands.add_parser("assign")
    assign.add_argument("slug")
    assign.add_argument("--plan", required=True, choices=list(registry.PLAN_DEFAULTS))
    assign.add_argument("--period", default="monthly", choices=[*registry.BILLING_PERIODS, "none"])
    assign.add_argument("--members")
    assign.add_argument("--extra", default="0")
    assign.add_argument("--starts", default="now", choices=list(operator.STARTS))
    set_limit = commands.add_parser("set-limit")
    for name in ("slug", "key", "max"):
        set_limit.add_argument(name)
    clear_limit = commands.add_parser("clear-limit")
    for name in ("slug", "key"):
        clear_limit.add_argument(name)
    set_feature = commands.add_parser("set-feature")
    for name in ("slug", "key", "state"):
        set_feature.add_argument(name)
    clear_feature = commands.add_parser("clear-feature")
    for name in ("slug", "key"):
        clear_feature.add_argument(name)
    extend = commands.add_parser("extend-trial")
    extend.add_argument("slug")
    extend.add_argument("--days", type=int, required=True)
    commands.add_parser("renew").add_argument("slug")
    cancel = commands.add_parser("cancel")
    cancel.add_argument("slug")
    cancel.add_argument("--now", action="store_true", help="end the period (or the trial) now; grace starts at once")
    support = commands.add_parser("support")
    support.add_argument("slug")
    support.add_argument("--email")
    support.add_argument("--url")
    move = commands.add_parser("move-address")
    move.add_argument("slug")
    move.add_argument("new_slug")
    return found


def change(db: Session, organization: Organization, args: argparse.Namespace) -> str:
    """Make the change the command asks for and say what it did."""
    slug, command = organization.slug, args.command
    if command == "assign":
        period = None if args.period == "none" else args.period
        sub = operator.assign(
            db,
            organization,
            args.plan,
            billing_period=period,
            members_included=_members(args.members),
            extra_members=_members(args.extra) or 0,
            starts=args.starts,
        )
        if args.starts == "period_end":
            return f"{slug}: {args.plan} from {_when(sub.pending_effective_at)}"
        return f"{slug}: now on {args.plan}, until {_when(sub.current_period_end)}"
    if command == "set-limit":
        maximum = _maximum(args.max)
        operator.set_limit(db, organization, args.key, maximum)
        return f"{slug}: {args.key} = {_limit_text(maximum)}"
    if command == "clear-limit":
        operator.clear_limit(db, organization, args.key)
        return f"{slug}: {args.key} back to the plan's"
    if command == "set-feature":
        enabled = _switch(args.state)
        operator.set_feature(db, organization, args.key, enabled)
        return f"{slug}: {args.key} {'on' if enabled else 'off'}"
    if command == "clear-feature":
        operator.clear_feature(db, organization, args.key)
        return f"{slug}: {args.key} back to the plan's"
    if command == "extend-trial":
        return f"{slug}: trial ends {_when(operator.extend_trial(db, organization, args.days).trial_ends_at)}"
    if command == "renew":
        return f"{slug}: period ends {_when(operator.renew(db, organization).current_period_end)}"
    if command == "cancel":
        at = "now" if args.now else "period_end"
        operator.cancel(db, organization, at=at)
        return f"{slug}: cancelled ({at})"
    if command == "support":
        operator.set_support(db, organization, args.email, args.url)
        return f"{slug}: support contact saved"
    if command == "move-address":
        moved = operator.move_address(db, organization, args.new_slug)
        return f"{slug}: moved to {get_settings().workspace_url(moved.slug)}"
    raise SystemExit(f"unknown command {command}")


def main(argv: Sequence[str]) -> None:
    args = parser().parse_args(list(argv))
    with platform_session() as db:
        try:
            organization = operator.organization_by_slug(db, args.slug)
            if args.command == "show":
                show(db, organization)
                return
            said = change(db, organization, args)
            db.commit()
        except operator.PlanError as error:
            db.rollback()
            raise SystemExit(error.message) from None
    print(said)
