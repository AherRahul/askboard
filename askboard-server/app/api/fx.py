"""Currencies and exchange rates: the workspace's rates, its base and rate mode, CSV import and export, the optional
daily feed and a one-amount converter.

Every member can read the rates (a board's currency switcher lists them, and the converter helps anyone check a
number); changing them needs Manage workspace (`organization.manage`), like the workspace currency itself.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, ok
from app.data import currencies
from app.fx import feed, rates

router = APIRouter(prefix="/fx", tags=["currencies"], responses=ERROR_RESPONSES)

MANAGE = "organization.manage"


class FeedOut(BaseModel):
    available: bool
    enabled: bool
    source: str
    last_run_at: Any = None
    last_error: str | None = None


class CurrencyLine(BaseModel):
    code: str
    name: str
    symbol: str
    minor_units: int
    latest_rate: float
    latest_on: str
    rate_count: int


class OverviewOut(BaseModel):
    base: str | None = Field(description='Rates read "1 <base> = <rate> <currency>". Null until the first rate.')
    workspace_currency: str
    rate_mode: str = Field(description="row_date: each row's month average; latest: the newest rate.")
    can_manage: bool
    feed: FeedOut
    currencies: list[CurrencyLine]


class RateOut(BaseModel):
    id: int
    currency: str
    rate: float
    effective_on: str
    source: str
    updated_at: Any
    updated_by_name: str | None


class RatePageOut(BaseModel):
    items: list[RateOut]
    total: int


class RateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    currency: Any = None
    rate: Any = None
    effective_on: Any = None


class RatePatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    rate: Any = None
    effective_on: Any = None


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    base: str | None = None
    rate_mode: str | None = None
    feed_enabled: bool | None = None


class ImportLineError(BaseModel):
    line: int
    message: str


class RatesImportOut(BaseModel):
    written: bool
    added: int
    updated: int
    unchanged: int
    errors: list[ImportLineError]


class FeedRunOut(BaseModel):
    added: int
    updated: int
    as_of: str | None


class ConvertOut(BaseModel):
    amount: float
    from_: str = Field(alias="from")
    to: str
    on: str | None
    rate: float | None
    converted: float | None
    missing: list[str]


class RateDeleted(BaseModel):
    id: int
    deleted: bool


def _overview(db: Session, auth: Auth) -> dict[str, Any]:
    prefs = rates.preferences(db, auth.org_id)
    return rates.overview(db, auth.org_id, can_manage=auth.can(MANAGE), feed=feed.info(prefs))


@router.get("", name="fx_overview", response_model=Envelope[OverviewOut])
def fx_overview(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """The base, the rate mode, the feed and one line per currency that has rates."""
    return ok(_overview(db, auth))


@router.get("/rates", name="fx_rates_list", response_model=Envelope[RatePageOut])
def fx_rates_list(
    currency: str | None = Query(None, max_length=3),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    _: Auth = Depends(workspace_auth),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Newest first; `currency` narrows to one code."""
    return ok(rates.list_rates(db, currency, offset, limit))


@router.post("/rates", name="fx_rates_create", response_model=Envelope[RateOut], status_code=201)
def fx_rates_create(body: RateIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    row = rates.add(db, auth.org_id, auth.user.id, body.model_dump())
    return ok(rates.item_out(row, rates.names_of(db, {auth.user.id})), status_code=201)


@router.get("/rates/export", name="fx_rates_export")
def fx_rates_export(auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> Response:
    """Every rate as CSV: currency, rate, effective_on, source."""
    return Response(
        rates.export_csv(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="exchange-rates.csv"', "Cache-Control": "no-store"},
    )


@router.post("/rates/import", name="fx_rates_import", response_model=Envelope[RatesImportOut])
def fx_rates_import(
    file: UploadFile = File(...),
    dry_run: bool = Form(False),
    auth: Auth = Depends(require(MANAGE)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Add or update rates from a CSV (`currency,rate,effective_on`). Any line at fault writes nothing."""
    data = file.file.read(rates.MAX_CSV_BYTES + 1)
    return ok(rates.import_csv(db, auth.org_id, auth.user.id, data, dry_run=dry_run))


@router.put("/rates/{rate_id}", name="fx_rates_update", response_model=Envelope[RateOut])
def fx_rates_update(
    rate_id: int, body: RatePatch, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = rates.update(db, auth.org_id, rates.get_row(db, rate_id), auth.user.id, body.model_dump(exclude_unset=True))
    return ok(rates.item_out(row, rates.names_of(db, {auth.user.id})))


@router.delete("/rates/{rate_id}", name="fx_rates_delete", response_model=Envelope[RateDeleted])
def fx_rates_delete(rate_id: int, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    rates.remove(db, auth.org_id, rates.get_row(db, rate_id))
    return ok({"id": rate_id, "deleted": True})


@router.put("/settings", name="fx_settings_update", response_model=Envelope[OverviewOut])
def fx_settings_update(
    body: SettingsIn, auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Any of base (re-bases every stored rate), rate_mode and feed_enabled; replies like GET /fx."""
    rates.update_settings(
        db, auth.org_id, auth.user.id, body.model_dump(exclude_unset=True), feed_available=feed.available()
    )
    return ok(_overview(db, auth))


@router.post("/feed/run", name="fx_feed_run", response_model=Envelope[FeedRunOut])
def fx_feed_run(auth: Auth = Depends(require(MANAGE)), db: Session = Depends(get_db)) -> JSONResponse:
    """Fetch the feed now and store its rates (409 when this server has no feed)."""
    return ok(feed.run_now(db, auth.org_id))


@router.get("/convert", name="fx_convert", response_model=Envelope[ConvertOut])
def fx_convert(
    amount: float = Query(...),
    source: str = Query(..., alias="from", max_length=3),
    target: str = Query(..., alias="to", max_length=3),
    on: date | None = Query(None),
    auth: Auth = Depends(workspace_auth),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """One amount at the rate in force on a day (left out: the newest rates)."""
    codes = (source.upper(), target.upper())
    if not all(currencies.known(code) for code in codes):
        raise ApiError(422, "unknown_currency", rates.UNKNOWN_CODE)
    return ok(rates.convert(db, auth.org_id, amount, codes[0], codes[1], on))
