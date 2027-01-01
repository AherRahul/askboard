"""A workspace's exchange rates: the rows, the base they are quoted against, the rate mode, CSV in and out.

A row says "1 <base> = <rate> <currency> from <effective_on>", so converting F to D on a day is rate_D / rate_F (the
base itself is 1). The base is the workspace's `fx_base`, set to the workspace currency when the first rate is added;
changing it re-bases every stored row in one transaction (`rebase`).

`RateBook` is what conversion reads: every series in date order, with "the rate on a day" (the newest row on or
before it; before the first row, the first row) and "a month's average" (each day of the month weighted the same,
so a rate that changed on the 20th counts for the days it was in force).
"""

from __future__ import annotations

import csv
import io
from bisect import bisect_right
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.envelope import ApiError
from app.core.validation import FieldErrors
from app.data import currencies
from app.models import ExchangeRate, User, WorkspacePreferences

MODES = ("row_date", "latest")
SOURCES = ("manual", "import", "feed")
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 20_000
MAX_RATE = Decimal("1e13")  # Numeric(24, 10) holds 14 digits before the point

UNKNOWN_CODE = "Choose a currency from the list."
IS_BASE = "Rates are quoted against {base}, so {base} itself needs no rate."
BAD_RATE = "Enter a rate above 0."
BAD_DAY = "Enter a date as YYYY-MM-DD."
RATE_EXISTS = "There's already a {code} rate for {day}. Edit that one instead."
NOT_FOUND = "This rate no longer exists."
BASE_HAS_NO_RATES = "Add at least one {code} rate before making it the base."
BAD_MODE = "Choose one of the listed values."
CSV_TOO_BIG = "The file is larger than 2 MB."
CSV_NO_HEADER = 'The first line must name the columns: "currency,rate,effective_on".'
CSV_TOO_MANY = "The file has more than 20,000 rates. Split it into smaller files."


# --- Reading ---------------------------------------------------------------------------------------------------------


def preferences(db: Session, organization_id: int) -> WorkspacePreferences:
    row = db.get(WorkspacePreferences, organization_id)
    if row is None:  # created at sign-up; this only covers workspaces made by hand
        row = WorkspacePreferences(organization_id=organization_id)
        db.add(row)
        db.flush()
    return row


@dataclass
class RateBook:
    """Every rate of one workspace, ready for lookups. Before the first rate the base is the workspace currency,
    the code the first rate will be quoted against, so that currency never reads as "no rate"."""

    base: str | None
    mode: str
    series: dict[str, list[tuple[date, float]]] = field(default_factory=dict)  # code -> [(day, rate)] ascending

    def codes(self) -> set[str]:
        """Codes this book can convert: the base and every code with a rate."""
        return ({self.base} if self.base else set()) | set(self.series)

    def has(self, code: str) -> bool:
        return code in self.codes()

    def rate_on(self, code: str, day: date | None = None) -> float | None:
        """1 base = this many `code` on `day` (None: the newest rate); None when the code has no rate."""
        if code == self.base:
            return 1.0
        rows = self.series.get(code)
        if not rows:
            return None
        if day is None:
            return rows[-1][1]
        at = bisect_right([d for d, _ in rows], day) - 1
        return rows[max(at, 0)][1]

    def month_average(self, code: str, year: int, month: int) -> float | None:
        """The month's rate with each day weighted the same."""
        if code == self.base:
            return 1.0
        if not self.series.get(code):
            return None
        days = monthrange(year, month)[1]
        total = 0.0
        for day in range(1, days + 1):
            total += self.rate_on(code, date(year, month, day)) or 0.0
        return total / days

    def first_day(self, codes: set[str]) -> date | None:
        """The earliest rate among these codes (the base has none)."""
        firsts = [self.series[c][0][0] for c in codes if self.series.get(c)]
        return min(firsts) if firsts else None

    def last_day(self, codes: set[str]) -> date | None:
        lasts = [self.series[c][-1][0] for c in codes if self.series.get(c)]
        return max(lasts) if lasts else None


def book(db: Session, organization_id: int) -> RateBook:
    """The workspace's rates. Cached on the session: one chart run reads them once however many layers ask."""
    cache: dict[int, RateBook] = db.info.setdefault("fx_books", {})
    if organization_id in cache:
        return cache[organization_id]
    prefs = db.get(WorkspacePreferences, organization_id)
    base = (prefs.fx_base or prefs.currency) if prefs else None
    found = RateBook(base=base, mode=prefs.fx_rate_mode if prefs else "row_date")
    rows = db.execute(
        select(ExchangeRate.currency, ExchangeRate.effective_on, ExchangeRate.rate).order_by(
            ExchangeRate.currency, ExchangeRate.effective_on
        )
    )
    for code, day, rate in rows:
        found.series.setdefault(code, []).append((day, float(rate)))
    cache[organization_id] = found
    return found


def switch_choices(db: Session, organization_id: int) -> list[dict[str, Any]]:
    """The currencies a viewer can show a board in: the workspace currency, the base and every code with a rate.
    Empty when the workspace has no rates (nothing could be converted, so no switcher shows)."""
    found = book(db, organization_id)
    if not found.series:
        return []
    prefs = db.get(WorkspacePreferences, organization_id)
    codes = [prefs.currency if prefs else "USD"]
    for code in [found.base, *sorted(found.series)]:
        if code and code not in codes:
            codes.append(code)
    return [{"code": c, "name": currencies.name_of(c), "symbol": currencies.symbol_of(c)} for c in codes]


def forget_book(db: Session, organization_id: int) -> None:
    db.info.get("fx_books", {}).pop(organization_id, None)


def convert(
    db: Session, organization_id: int, amount: float, source: str, target: str, on: date | None
) -> dict[str, Any]:
    """One amount from `source` to `target` at the rate in force on `on` (None: the newest rates)."""
    rates = book(db, organization_id)
    missing = [] if source == target else sorted(code for code in {source, target} if not rates.has(code))
    rate = None
    if not missing:
        rate = (rates.rate_on(target, on) or 0.0) / (rates.rate_on(source, on) or 1.0)
    return {
        "amount": amount,
        "from": source,
        "to": target,
        "on": on.isoformat() if on else None,
        "rate": 1.0 if source == target else rate,
        "converted": amount if source == target else (amount * rate if rate is not None else None),
        "missing": missing,
    }


def names_of(db: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = db.execute(select(User.id, User.first_name, User.last_name).where(User.id.in_(ids)))
    return {uid: f"{first} {last}".strip() for uid, first, last in rows}


def item_out(row: ExchangeRate, names: dict[int, str]) -> dict[str, Any]:
    who = row.updated_by or row.created_by
    return {
        "id": row.id,
        "currency": row.currency,
        "rate": float(row.rate),
        "effective_on": row.effective_on.isoformat(),
        "source": row.source,
        "updated_at": row.updated_at,
        "updated_by_name": names.get(who) if who else None,
    }


def overview(db: Session, organization_id: int, *, can_manage: bool, feed: dict[str, Any]) -> dict[str, Any]:
    """GET /fx: the base, the mode, the feed card and one line per currency that has rates."""
    prefs = preferences(db, organization_id)
    rates = book(db, organization_id)
    lines = []
    for code in sorted(rates.series):
        rows = rates.series[code]
        lines.append(
            {
                "code": code,
                "name": currencies.name_of(code),
                "symbol": currencies.symbol_of(code),
                "minor_units": currencies.minor_units(code),
                "latest_rate": rows[-1][1],
                "latest_on": rows[-1][0].isoformat(),
                "rate_count": len(rows),
            }
        )
    return {
        "base": prefs.fx_base,
        "workspace_currency": prefs.currency,
        "rate_mode": prefs.fx_rate_mode,
        "can_manage": can_manage,
        "feed": feed,
        "currencies": lines,
    }


def list_rates(db: Session, currency: str | None, offset: int, limit: int) -> dict[str, Any]:
    query = select(ExchangeRate)
    counted = select(func.count()).select_from(ExchangeRate)
    if currency:
        query = query.where(ExchangeRate.currency == currency.upper())
        counted = counted.where(ExchangeRate.currency == currency.upper())
    rows = list(
        db.scalars(query.order_by(ExchangeRate.effective_on.desc(), ExchangeRate.currency).offset(offset).limit(limit))
    )
    names = names_of(db, {r.updated_by or r.created_by for r in rows if r.updated_by or r.created_by})
    return {"items": [item_out(r, names) for r in rows], "total": int(db.scalar(counted) or 0)}


def get_row(db: Session, rate_id: int) -> ExchangeRate:
    row = db.get(ExchangeRate, rate_id)
    if row is None:
        raise ApiError(404, "not_found", NOT_FOUND)
    return row


# --- Checking input ---------------------------------------------------------------------------------------------------


def parse_day(raw: Any) -> date | None:
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw or "").strip()[:10])
    except ValueError:
        return None


def parse_rate(raw: Any) -> Decimal | None:
    try:
        value = Decimal(str(raw).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return None
    if not value.is_finite() or value <= 0 or value >= MAX_RATE:
        return None
    return value


def _base_for_new_rate(prefs: WorkspacePreferences) -> str:
    """The base a new rate is quoted against: the stored one, or the workspace currency for the first rate."""
    return prefs.fx_base or prefs.currency or "USD"


def _check(errors: FieldErrors, base: str, code: Any, rate: Any, day: Any) -> tuple[str, Decimal, date] | None:
    cleaned = str(code or "").strip().upper()
    if not currencies.known(cleaned):
        errors.add("currency", UNKNOWN_CODE)
    elif cleaned == base:
        errors.add("currency", IS_BASE.format(base=base))
    value = parse_rate(rate)
    if value is None:
        errors.add("rate", BAD_RATE)
    when = parse_day(day)
    if when is None:
        errors.add("effective_on", BAD_DAY)
    if errors.fields:
        return None
    assert value is not None and when is not None
    return cleaned, value, when


def _day_words(day: date) -> str:
    return f"{day.day} {day.strftime('%b %Y')}"


def _taken(db: Session, code: str, day: date, other_than: int | None = None) -> bool:
    query = select(ExchangeRate.id).where(ExchangeRate.currency == code, ExchangeRate.effective_on == day)
    if other_than is not None:
        query = query.where(ExchangeRate.id != other_than)
    return db.scalar(query) is not None


# --- Changing rates ---------------------------------------------------------------------------------------------------


def add(db: Session, organization_id: int, user_id: int, body: dict[str, Any]) -> ExchangeRate:
    prefs = preferences(db, organization_id)
    base = _base_for_new_rate(prefs)
    errors = FieldErrors()
    checked = _check(errors, base, body.get("currency"), body.get("rate"), body.get("effective_on"))
    errors.raise_if_any()
    assert checked is not None
    code, value, day = checked
    if _taken(db, code, day):
        raise ApiError(409, "rate_exists", RATE_EXISTS.format(code=code, day=_day_words(day)))
    if prefs.fx_base is None:
        prefs.fx_base = base
    row = ExchangeRate(
        organization_id=organization_id, currency=code, rate=value, effective_on=day, source="manual",
        created_by=user_id, updated_by=user_id,
    )  # fmt: skip
    db.add(row)
    db.flush()
    audit.write(
        db, organization_id=organization_id, action="create", entity_type="exchange_rate", entity_id=row.id,
        after={"currency": code, "rate": str(value), "effective_on": day.isoformat(), "base": prefs.fx_base},
    )  # fmt: skip
    db.commit()
    forget_book(db, organization_id)
    return row


def update(db: Session, organization_id: int, row: ExchangeRate, user_id: int, body: dict[str, Any]) -> ExchangeRate:
    errors = FieldErrors()
    before = {"rate": str(row.rate), "effective_on": row.effective_on.isoformat()}
    value, when = row.rate, row.effective_on
    if "rate" in body:
        value = parse_rate(body.get("rate"))
        if value is None:
            errors.add("rate", BAD_RATE)
    if "effective_on" in body:
        when = parse_day(body.get("effective_on"))
        if when is None:
            errors.add("effective_on", BAD_DAY)
    errors.raise_if_any()
    assert value is not None and when is not None
    # Checked before the row changes, so the unique key never sees two rates for one day.
    if _taken(db, row.currency, when, other_than=row.id):
        raise ApiError(409, "rate_exists", RATE_EXISTS.format(code=row.currency, day=_day_words(when)))
    row.rate, row.effective_on = value, when
    row.updated_by = user_id
    row.source = "manual"
    audit.write(
        db, organization_id=organization_id, action="update", entity_type="exchange_rate", entity_id=row.id,
        before=before, after={"rate": str(row.rate), "effective_on": row.effective_on.isoformat()},
    )  # fmt: skip
    db.commit()
    forget_book(db, organization_id)
    return row


def remove(db: Session, organization_id: int, row: ExchangeRate) -> None:
    audit.write(
        db, organization_id=organization_id, action="delete", entity_type="exchange_rate", entity_id=row.id,
        before={"currency": row.currency, "rate": str(row.rate), "effective_on": row.effective_on.isoformat()},
    )  # fmt: skip
    db.delete(row)
    db.commit()
    forget_book(db, organization_id)


# --- CSV -------------------------------------------------------------------------------------------------------------


def _header(names: list[str]) -> dict[str, int] | None:
    """Where the currency, rate and day columns are; `date` stands for `effective_on`."""
    found: dict[str, int] = {}
    for index, raw in enumerate(names):
        key = raw.strip().lower().lstrip("\ufeff")
        key = "effective_on" if key in ("date", "day", "effective_date") else key
        if key in ("currency", "rate", "effective_on") and key not in found:
            found[key] = index
    return found if len(found) == 3 else None


def import_csv(db: Session, organization_id: int, user_id: int, data: bytes, *, dry_run: bool) -> dict[str, Any]:
    """Add or update rates from a CSV. Any problem writes nothing: the reply lists every line at fault."""
    if len(data) > MAX_CSV_BYTES:
        raise ApiError(400, "file_too_large", CSV_TOO_BIG)
    text = data.decode("utf-8-sig", errors="replace")
    lines = list(csv.reader(io.StringIO(text)))
    lines = [line for line in lines if any(cell.strip() for cell in line)]
    if not lines or (where := _header(lines[0])) is None:
        raise ApiError(400, "bad_csv", CSV_NO_HEADER)
    if len(lines) - 1 > MAX_CSV_ROWS:
        raise ApiError(400, "bad_csv", CSV_TOO_MANY)
    prefs = preferences(db, organization_id)
    base = _base_for_new_rate(prefs)
    errors: list[dict[str, Any]] = []
    wanted: dict[tuple[str, date], Decimal] = {}
    for number, line in enumerate(lines[1:], start=2):

        def cell(key: str, line: list[str] = line) -> str:
            index = where[key]
            return line[index] if index < len(line) else ""

        problems = FieldErrors()
        checked = _check(problems, base, cell("currency"), cell("rate"), cell("effective_on"))
        if checked is None:
            errors.append({"line": number, "message": " ".join(problems.fields.values())})
            continue
        code, value, day = checked
        if (code, day) in wanted and wanted[(code, day)] != value:
            errors.append({"line": number, "message": f"{code} has two different rates for {day.isoformat()}."})
            continue
        wanted[(code, day)] = value
    existing = {
        (r.currency, r.effective_on): r
        for r in db.scalars(select(ExchangeRate).where(ExchangeRate.currency.in_({c for c, _ in wanted} or {""})))
    }
    added = updated = unchanged = 0
    for key, value in wanted.items():
        row = existing.get(key)
        if row is None:
            added += 1
        elif row.rate == value:
            unchanged += 1
        else:
            updated += 1
    reply = {"written": False, "added": added, "updated": updated, "unchanged": unchanged, "errors": errors}
    if errors or dry_run:
        return reply
    for (code, day), value in wanted.items():
        row = existing.get((code, day))
        if row is None:
            db.add(ExchangeRate(
                organization_id=organization_id, currency=code, rate=value, effective_on=day, source="import",
                created_by=user_id, updated_by=user_id,
            ))  # fmt: skip
        elif row.rate != value:
            row.rate, row.source, row.updated_by = value, "import", user_id
    if prefs.fx_base is None and wanted:
        prefs.fx_base = base
    audit.write(
        db, organization_id=organization_id, action="import", entity_type="exchange_rates", entity_id=organization_id,
        after={"added": added, "updated": updated, "unchanged": unchanged},
    )  # fmt: skip
    db.commit()
    forget_book(db, organization_id)
    reply["written"] = True
    return reply


def export_csv(db: Session) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["currency", "rate", "effective_on", "source"])
    rows = db.scalars(select(ExchangeRate).order_by(ExchangeRate.currency, ExchangeRate.effective_on))
    for row in rows:
        writer.writerow([row.currency, format(row.rate.normalize(), "f"), row.effective_on.isoformat(), row.source])
    return out.getvalue()


# --- Settings and re-basing -------------------------------------------------------------------------------------------


def _rounded(quote: float) -> Decimal:
    """A re-based rate to 10 significant digits, so a re-base there and back gives the typed rate again (151.3, not
    151.2999999967)."""
    return Decimal(f"{quote:.10g}").quantize(Decimal("1e-10"))


def rebase(db: Session, organization_id: int, prefs: WorkspacePreferences, new_base: str, user_id: int) -> None:
    """Quote every rate against `new_base` instead. Each currency gets a row on every day any rate changed (from its
    own first day on), so cross rates stay exact; the new base's own rows go, and the old base gets rows. Every row
    is changed by the person who re-based; a row that existed keeps who first added it."""
    old = prefs.fx_base
    rates = book(db, organization_id)
    if old is None or old == new_base:
        prefs.fx_base = new_base
        return
    days = sorted({d for rows in rates.series.values() for d, _ in rows})
    existing = {(r.currency, r.effective_on): r for r in db.scalars(select(ExchangeRate))}
    sources = {key: r.source for key, r in existing.items()}
    new_first = rates.series[new_base][0][0]
    fresh: list[ExchangeRate] = []
    for code in [*sorted(set(rates.series) - {new_base}), old]:
        start = new_first if code == old else max(rates.series[code][0][0], new_first)
        for day in days:
            if day < start:
                continue
            quote = (rates.rate_on(code, day) or 0.0) / (rates.rate_on(new_base, day) or 1.0)
            source = sources.get((code, day)) or sources.get((new_base, day)) or "manual"
            before = existing.get((code, day))
            fresh.append(ExchangeRate(
                organization_id=organization_id, currency=code, rate=_rounded(quote), effective_on=day,
                source=source, created_by=before.created_by if before is not None else user_id, updated_by=user_id,
            ))  # fmt: skip
    db.execute(delete(ExchangeRate))
    db.flush()
    db.add_all([r for r in fresh if r.rate > 0])
    prefs.fx_base = new_base


def update_settings(
    db: Session, organization_id: int, user_id: int, body: dict[str, Any], *, feed_available: bool
) -> None:
    prefs = preferences(db, organization_id)
    errors = FieldErrors()
    before = {"base": prefs.fx_base, "rate_mode": prefs.fx_rate_mode, "feed_enabled": prefs.fx_feed_enabled}
    if "rate_mode" in body and body["rate_mode"] not in MODES:
        errors.add("rate_mode", BAD_MODE)
    new_base = body.get("base")
    if "base" in body:
        new_base = str(new_base or "").strip().upper()
        rates = book(db, organization_id)
        if not currencies.known(new_base):
            errors.add("base", UNKNOWN_CODE)
        elif prefs.fx_base is not None and new_base != prefs.fx_base and not rates.series.get(new_base):
            errors.add("base", BASE_HAS_NO_RATES.format(code=new_base))
    if "feed_enabled" in body and body["feed_enabled"] and not feed_available:
        errors.add("feed_enabled", "This server has no rate feed set up.")
    errors.raise_if_any()
    if "rate_mode" in body:
        prefs.fx_rate_mode = str(body["rate_mode"])
    if "feed_enabled" in body:
        prefs.fx_feed_enabled = bool(body["feed_enabled"])
    if "base" in body and new_base:
        rebase(db, organization_id, prefs, new_base, user_id)
    prefs.updated_by = user_id
    prefs.updated_at = clock.now()
    after = {"base": prefs.fx_base, "rate_mode": prefs.fx_rate_mode, "feed_enabled": prefs.fx_feed_enabled}
    if after != before:
        audit.write(
            db, organization_id=organization_id, action="update", entity_type="exchange_rate_settings",
            entity_id=organization_id, before=before, after=after,
        )  # fmt: skip
    db.commit()
    forget_book(db, organization_id)
