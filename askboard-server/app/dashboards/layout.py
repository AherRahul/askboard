"""The dashboard grid and document rules that need no database (plan 05 sections 4.1, 4.2, 4.10, 4.15, 4.18).

- 12 columns; positions are whole cells: `x` 0 to 11, `w` 1 to 12, `x + w <= 12`, `y >= 0`, `h` 1 to 40.
- Tiles on one tab may not overlap. A tile with `tab` null is on the first tab.
- Every tile and tab has a stable key: 8 random lowercase letters and digits (seeded examples use words).
- A new tile goes to the first free spot that fits, scanning rows top to bottom and left to right.
"""

from __future__ import annotations

import secrets
import string
from collections.abc import Iterable, Sequence
from typing import Any

COLUMNS = 12
MAX_H = 40
KEY_ALPHABET = string.ascii_lowercase + string.digits
KEY_LENGTH = 8

KINDS = ("chart", "header", "text", "section", "kpi", "divider", "spacer")
BLOCK_SIZES: dict[str, tuple[int, int]] = {
    "chart": (6, 6),
    "header": (12, 2),
    "text": (6, 3),
    "section": (12, 2),
    "kpi": (3, 3),
    "divider": (12, 1),
    "spacer": (12, 1),
}
# Smallest sizes: charts and cards need room to draw; a divider or spacer can be one cell.
MIN_SIZES: dict[str, tuple[int, int]] = {"divider": (1, 1), "spacer": (1, 1)}
DEFAULT_MIN = (2, 2)

LIMITS = {"tiles": 100, "filters": 20, "tabs": 20, "saved_views": 50, "slides": 50, "document_bytes": 1_000_000}
NAME_MAX = 120
TAB_NAME_MAX = 40
DESCRIPTION_MAX = 2000
TEXT_MAX = 10_000


def new_key(taken: Iterable[str] = ()) -> str:
    """8 random characters, not in `taken`."""
    used = set(taken)
    while True:
        key = "".join(secrets.choice(KEY_ALPHABET) for _ in range(KEY_LENGTH))
        if key not in used:
            return key


def min_size(kind: str) -> tuple[int, int]:
    return MIN_SIZES.get(kind, DEFAULT_MIN)


def bounds_problem(item: dict[str, Any]) -> str | None:
    """Why a tile's position is outside the grid, or None."""
    x, y, w, h = (int(item.get(k, -1)) for k in ("x", "y", "w", "h"))
    min_w, min_h = min_size(str(item.get("kind") or "chart"))
    if x < 0 or x >= COLUMNS:
        return "Column must be 1 to 12."
    if y < 0:
        return "Row must be 1 or more."
    if w < min_w or w > COLUMNS:
        return f"Width must be {min_w} to 12."
    if x + w > COLUMNS:
        return "The tile runs past the right edge."
    if h < min_h or h > MAX_H:
        return f"Height must be {min_h} to {MAX_H}."
    return None


def _overlaps(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return (
        a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]
    )


def overlapping(items: Sequence[dict[str, Any]]) -> list[list[str]]:
    """Pairs of tile keys that overlap on the same tab."""
    pairs: list[list[str]] = []
    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            if (a.get("tab") or None) == (b.get("tab") or None) and _overlaps(a, b):
                pairs.append([str(a["item_key"]), str(b["item_key"])])
    return pairs


def free_spot(items: Sequence[dict[str, Any]], w: int, h: int, tab: str | None = None) -> tuple[int, int]:
    """The first (x, y) on `tab` where a w x h tile fits, rows top to bottom, left to right."""
    on_tab = [i for i in items if (i.get("tab") or None) == (tab or None)]
    bottom = max((int(i["y"]) + int(i["h"]) for i in on_tab), default=0)
    for y in range(bottom + 1):
        for x in range(COLUMNS - w + 1):
            probe = {"x": x, "y": y, "w": w, "h": h}
            if not any(_overlaps(probe, i) for i in on_tab):
                return x, y
    return 0, bottom


def reading_order(items: Iterable[dict[str, Any]], tab_order: Sequence[str | None]) -> list[dict[str, Any]]:
    """Tiles by tab, then row, then column: the order phones and screen readers use."""
    position = {key: index for index, key in enumerate(tab_order)}
    return sorted(items, key=lambda i: (position.get(i.get("tab") or None, 0), int(i["y"]), int(i["x"])))


# --- Change summary for version history (4.10) ----------------------------------------------------------------------


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def change_summary(before: dict[str, Any] | None, after: dict[str, Any]) -> str:
    """A short line such as "Added 2 tiles, changed 1 filter" from two documents."""
    if before is None:
        return "Created board"
    parts: list[str] = []
    if (before.get("name") or "") != (after.get("name") or ""):
        parts.append("Renamed")
    old_items = {i["item_key"]: i for i in before.get("layout_items") or []}
    new_items = {i["item_key"]: i for i in after.get("layout_items") or []}
    added = len(new_items.keys() - old_items.keys())
    removed = len(old_items.keys() - new_items.keys())
    moved = sum(
        1
        for key in new_items.keys() & old_items.keys()
        if any(new_items[key].get(k) != old_items[key].get(k) for k in ("x", "y", "w", "h", "tab"))
    )
    changed = sum(
        1
        for key in new_items.keys() & old_items.keys()
        if any(new_items[key].get(k) != old_items[key].get(k) for k in ("config", "title_override", "chart_id"))
    )
    if added:
        parts.append(f"Added {_plural(added, 'tile')}")
    if removed:
        parts.append(f"Removed {_plural(removed, 'tile')}")
    if moved:
        parts.append(f"Moved {_plural(moved, 'tile')}")
    if changed:
        parts.append(f"Changed {_plural(changed, 'tile')}")
    old_filters = {f["key"]: f for f in before.get("filters") or []}
    new_filters = {f["key"]: f for f in after.get("filters") or []}
    filters_added = len(new_filters.keys() - old_filters.keys())
    filters_removed = len(old_filters.keys() - new_filters.keys())
    filters_changed = sum(1 for key in new_filters.keys() & old_filters.keys() if new_filters[key] != old_filters[key])
    if filters_added:
        parts.append(f"added {_plural(filters_added, 'filter')}")
    if filters_removed:
        parts.append(f"removed {_plural(filters_removed, 'filter')}")
    if filters_changed:
        parts.append(f"changed {_plural(filters_changed, 'filter')}")
    old_tabs = [t["key"] for t in before.get("tabs") or []]
    new_tabs = [t["key"] for t in after.get("tabs") or []]
    if len(new_tabs) > len(old_tabs):
        parts.append(f"added {_plural(len(new_tabs) - len(old_tabs), 'tab')}")
    elif len(new_tabs) < len(old_tabs):
        parts.append(f"removed {_plural(len(old_tabs) - len(new_tabs), 'tab')}")
    elif before.get("tabs") != after.get("tabs"):
        parts.append("changed tabs")
    if (before.get("description") or "") != (after.get("description") or ""):
        parts.append("changed the description")
    if _settings_view(before.get("settings")) != _settings_view(after.get("settings")):
        parts.append("changed settings")
    if not parts:
        return "Saved with no changes"
    text = ", ".join(parts)
    return text[0].upper() + text[1:]


def _settings_view(settings: Any) -> dict[str, Any]:
    """Settings without the lifecycle notes the client sends on every save."""
    if not isinstance(settings, dict):
        return {}
    return {k: v for k, v in settings.items() if k != "lifecycle"}
