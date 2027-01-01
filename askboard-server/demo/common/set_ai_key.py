"""Give the demo workspaces Ask AI's Claude key.

The founder chose this on 2026-12-26 ("Use the server's key"). Without a key, the Ask AI page shows only "Ask AI
isn't set up yet" and hides the conversations the build wrote. This script makes no AI call. A question someone
types later is a real, paid Claude call.

For each workspace named on the command line, it saves the key the way Settings > Integrations > AI services
saves it (app/ai/status.py `_save`):
- Reads the key from CLAUDE_API_KEY in the api container's environment (askboard-server/.env). It never prints
  the key.
- Seals the key with the workspace data key (`provider_keys.store`), set by the owner admin.
- Turns the assistant on with the Anthropic provider if it isn't already.
- Writes the Audit trail entry and the AI log line that the settings save writes.
- Dates all of it on the working day before that workspace's first Ask AI conversation, at 11:20 IST, so the
  history reads in order. The audit entry is inserted with that date: audit_log only refuses UPDATEs, and the
  database would otherwise stamp the insert with today's date.

A workspace that already has this exact key is left alone, so the script can be run again.

Usage (api container):
    docker compose exec -T -e PYTHONPATH=/code -w /code api python demo/common/set_ai_key.py 41 42 43
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import insert, text

sys.path.insert(0, str(Path(__file__).resolve().parent))

from redate_audit import address, user_agent

from app.ai import activity, ai_models, provider_keys, status
from app.core import audit, clock
from app.db import new_session
from app.models import AuditEntry
from app.services import workspace as ws

IST = ZoneInfo("Asia/Kolkata")
PROVIDER = "anthropic"


def when_for(db, org: int) -> datetime:
    """11:20 IST on the working day before the workspace's first Ask AI conversation."""
    first = db.execute(
        text("select min(created_at) from ai_conversations where organization_id = :o"), {"o": org}
    ).scalar()
    if first is None:
        raise SystemExit(f"org {org}: no Ask AI conversations yet; run this after the build writes them")
    day = first.astimezone(IST).date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return datetime.combine(day, time(11, 20), IST)


def give_key(org: int, key: str) -> str:
    db = new_session()
    db.info["organization_id"] = org
    try:
        owner = db.execute(
            text("select user_id from memberships where organization_id = :o and is_owner"), {"o": org}
        ).scalar()
        if owner is None:
            return f"org {org}: no owner admin found; skipped"
        if provider_keys.read(db, org, PROVIDER) == key:
            return f"org {org}: already has this key; nothing changed"
        when = when_for(db, org)
        clock.freeze(when)
        before: dict[str, object] = {}
        after: dict[str, object] = {}
        for setting, wanted in (("insight_ai_enabled", "true"), ("insight_ai_provider", PROVIDER)):
            old = ws.get_value(db, org, setting)
            new = ws.parse_value(ws.SETTINGS[setting], wanted)
            if old != new:
                before[setting], after[setting] = old, new
                ws.put_setting(db, org, owner, setting, wanted)
        had = provider_keys.read(db, org, PROVIDER)
        before[f"provider_keys.{PROVIDER}"] = audit.MASK if had else None
        after[f"provider_keys.{PROVIDER}"] = audit.MASK
        provider_keys.store(db, org, PROVIDER, key, owner)
        entry = audit._row(org, "update", "ai_settings", org, before, after, audit.actor_for(db, owner))
        entry.update(created_at=when, user_agent=user_agent(owner, when), ip=address(org, owner, when))
        db.execute(insert(AuditEntry).values(**entry))
        activity.record(
            db,
            organization_id=org,
            kind="settings",
            result="ok",
            summary="Changed the AI settings",
            user_id=owner,
            actor_user_id=owner,
            arguments={"changed": sorted(after)},
        )
        db.flush()
        # The AI log row takes the database's time; give it the save's time (ai_activity has no update trigger).
        db.execute(
            text(
                "update ai_activity set created_at = :at where id = (select max(id) from ai_activity "
                "where organization_id = :o and kind = 'settings' and user_id = :u)"
            ),
            {"at": when, "o": org, "u": owner},
        )
        db.commit()
        resolved = status.resolve(db, org)  # raises NotConfigured if the page would still say "not set up"
        fake = " (scripted!)" if resolved.fake else ""
        model = resolved.model or ai_models.DEFAULT_CLAUDE_MODEL
        return f"org {org}: key set by user {owner} on {when:%Y-%m-%d %H:%M} IST; Ask AI ready ({model}){fake}"
    finally:
        clock.reset()
        db.close()


def main() -> None:
    orgs = [int(a) for a in sys.argv[1:]]
    if not orgs:
        raise SystemExit("usage: set_ai_key.py ORG_ID [ORG_ID ...]")
    key = os.environ.get("CLAUDE_API_KEY", "").strip()
    if not key:
        raise SystemExit("CLAUDE_API_KEY isn't set in this container's environment")
    for org in orgs:
        print(give_key(org, key))


if __name__ == "__main__":
    main()
