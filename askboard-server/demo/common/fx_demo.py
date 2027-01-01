"""Exchange rates and money-column currencies for the three demo companies (sample data, local only).

The currency conversion feature (migration 0023) converts amounts only when a dataset's money columns say which
currency they hold and the workspace has rates. This script gives Thread & Teak (41), Paylark Finance (42) and
Quillstack (43) both, the way their second admin would set them up on 26 December 2026, the day the feature shipped:

- **Rates:** one CSV import per workspace of month-start rates from January 2025 to December 2026, quoted against
  the US dollar ("1 USD = 86.30 INR from 1 Jan 2025"). Thread & Teak and Paylark keep rupees as their workspace
  currency and USD as the rate base, so their rates read the way their finance teams quote them. The numbers are
  sample values that follow the 2025 market roughly; they are not official rates.
- **Money columns:** every amount column of every dataset is tagged with the currency it holds (INR for the two
  Indian companies, USD for Quillstack). Quillstack's "Invoices and collections" also has `total_local`, the
  invoice in the customer's own currency (INR, SGD, IDR, MYR, VND, PHP or THB), which is tagged with its row's
  `currency` column, so one chart can add up seven currencies.
- **Audit trail:** the import (and, for the two rupee workspaces, the change of rate base) and each dataset whose
  columns were tagged get one entry by the second admin, on his usual device, a few minutes apart.

Usage, in the api container:
    MSYS_NO_PATHCONV=1 docker compose exec -T -e PYTHONPATH=/code -w /code api python demo/common/fx_demo.py
    ... --apply        (without it, the script prints what it would do and rolls back)

Running it again changes nothing: rates are only written to a workspace that has none, and a column already
tagged the same way is left alone.
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.audit import _search_text, plain
from app.data import currencies
from app.db import new_session

TZ = ZoneInfo("Asia/Kolkata")
MONTHS = [date(2025 + i // 12, i % 12 + 1, 1) for i in range(24)]  # Jan 2025 .. Dec 2026

# 1 USD = this many units, on the first of each month (24 values, Jan 2025 first).
RATES: dict[str, list[float]] = {
    "INR": [86.30, 87.00, 86.60, 85.60, 85.20, 85.90, 86.00, 87.50, 88.30, 88.40, 88.60, 89.90,
            90.20, 90.60, 90.10, 89.60, 89.90, 90.40, 90.80, 91.20, 91.00, 90.60, 90.90, 91.30],
    "EUR": [0.962, 0.959, 0.925, 0.890, 0.887, 0.866, 0.857, 0.859, 0.852, 0.859, 0.866, 0.855,
            0.852, 0.848, 0.851, 0.846, 0.843, 0.847, 0.850, 0.853, 0.849, 0.845, 0.842, 0.846],
    "GBP": [0.806, 0.795, 0.774, 0.762, 0.751, 0.736, 0.739, 0.743, 0.740, 0.749, 0.760, 0.748,
            0.744, 0.741, 0.745, 0.739, 0.736, 0.740, 0.743, 0.746, 0.742, 0.738, 0.735, 0.739],
    "AED": [3.6725] * 24,
    "SGD": [1.364, 1.349, 1.335, 1.322, 1.301, 1.281, 1.278, 1.284, 1.283, 1.294, 1.303, 1.291,
            1.287, 1.282, 1.285, 1.279, 1.274, 1.278, 1.282, 1.286, 1.281, 1.276, 1.272, 1.277],
    "IDR": [16290, 16330, 16480, 16780, 16420, 16290, 16290, 16300, 16520, 16590, 16680, 16710,
            16740, 16810, 16760, 16690, 16720, 16790, 16850, 16880, 16830, 16770, 16740, 16790],
    "MYR": [4.48, 4.44, 4.43, 4.42, 4.27, 4.24, 4.22, 4.22, 4.21, 4.22, 4.17, 4.11,
            4.09, 4.08, 4.10, 4.07, 4.05, 4.07, 4.09, 4.11, 4.08, 4.06, 4.04, 4.06],
    "VND": [25350, 25430, 25530, 25850, 25950, 26080, 26150, 26270, 26360, 26320, 26300, 26290,
            26310, 26350, 26380, 26330, 26360, 26410, 26440, 26470, 26430, 26400, 26380, 26420],
    "PHP": [58.3, 58.0, 57.4, 56.9, 55.8, 56.4, 56.6, 57.1, 57.0, 58.2, 58.9, 58.8,
            58.6, 58.4, 58.7, 58.3, 58.1, 58.5, 58.8, 59.0, 58.7, 58.4, 58.2, 58.5],
    "THB": [34.3, 33.9, 33.8, 33.7, 33.1, 32.6, 32.5, 32.4, 32.0, 32.5, 32.4, 31.6,
            31.5, 31.4, 31.7, 31.4, 31.2, 31.5, 31.7, 31.9, 31.6, 31.4, 31.2, 31.4],
}  # fmt: skip

# Per workspace: who sets it up and when (IST, 26 Dec 2026), the codes imported, and the money columns by dataset
# name. A column is a code's amount column; ("col", "code_column") takes each row's currency from code_column.
COMPANIES: dict[int, dict[str, Any]] = {
    41: {
        "name": "Thread & Teak",
        "admin": "prakash.iyengar@threadteak.example",
        "at": "2026-12-26 16:05",
        "rebase_from": "INR",
        "codes": ["INR", "EUR", "GBP", "AED", "SGD"],
        "currency": "INR",
        "columns": {
            "Order lines": ["mrp", "unit_price", "line_amount", "line_cost", "gross_margin"],
            "Orders": ["mrp_total", "items_total", "coupon_discount", "shipping_fee", "net_amount"],
            "Payments": ["amount", "collected_amount", "gateway_fee", "cod_handling_fee", "collection_cost",
                         "refund_amount", "net_received"],
            "Shipments": ["shipping_cost", "rto_cost"],
            "Returns": ["refund_amount", "item_value"],
            "Customers": ["lifetime_spend"],
            "Stock by warehouse": ["stock_value"],
            "Coupon redemptions": ["discount_amount", "order_value"],
            "Products": ["mrp", "unit_cost"],
            "Sales by city": ["revenue"],
            "Delivery lanes": ["shipping_cost"],
            "Category monthly scorecard": ["gmv", "gross_margin", "gmv_last_year"],
            "Marketing spend": ["spend_inr", "attributed_revenue_inr"],
            "Influencer campaigns": ["fee_inr", "revenue_inr"],
            "Sale calendar": ["planned_gmv_inr", "actual_gmv_inr"],
            "Daily sales by category": ["gmv"],
        },
    },
    42: {
        "name": "Paylark Finance",
        "admin": "omkar.deshpande@paylark.example",
        "at": "2026-12-26 16:40",
        "rebase_from": "INR",
        "codes": ["INR", "EUR", "GBP", "AED", "SGD"],
        "currency": "INR",
        "columns": {
            "Loan book": ["amount", "processing_fee", "emi_amount", "principal_outstanding", "written_off_amount",
                          "outstanding_30_plus", "outstanding_90_plus"],
            "Loan applications": ["requested_amount"],
            "EMI collections": ["emi_amount", "amount_paid", "collected"],
            "Collections actions": ["promised_amount", "amount_recovered"],
            "Loan book by DPD bucket": ["principal_outstanding", "outstanding_30_plus"],
            "Vintage curves": ["amount_disbursed", "amount_30_plus"],
            "Roll rates": ["principal_outstanding"],
            "Borrower loans": ["monthly_income", "amount", "emi_amount", "principal_outstanding"],
            "Disbursals by city": ["disbursed", "outstanding", "avg_ticket"],
            "UPI payments": ["amount", "success_amount"],
            "Merchants": ["tpv_90d"],
            "Merchant settlements": ["gross_amount", "mdr_fee", "gst_on_fee", "net_settled"],
            "Disputes and chargebacks": ["amount", "chargeback_amount"],
            "App onboarding journeys": ["offer_amount"],
            "BNPL partner shops": ["monthly_gmv_target"],
            "Disbursal targets": ["target_amount", "actual_amount", "variance"],
            "Collections targets": ["emi_due_amount", "collected_amount", "target_collection"],
            "Opex budget vs actual": ["budget_amount", "actual_amount", "variance"],
            "Profit and loss": ["interest_income", "fee_income", "payments_revenue", "total_income", "cost_of_funds",
                                "credit_cost", "operating_expenses", "profit_before_tax"],
            "Fraud rules": ["amount_saved"],
        },
    },
    43: {
        "name": "Quillstack",
        "admin": "neeraj.pawar@quillstack.example",
        "at": "2026-12-26 17:20",
        "rebase_from": None,
        "codes": ["INR", "SGD", "IDR", "MYR", "VND", "PHP", "THB", "EUR", "GBP"],
        "currency": "USD",
        "columns": {
            "MRR by account and month": ["mrr_usd", "arr_usd"],
            "Monthly SaaS summary": ["total_mrr", "total_arr", "new_mrr", "expansion_mrr", "reactivation_mrr",
                                     "contraction_mrr", "churned_mrr", "net_new_mrr_usd"],
            "MRR movements": ["mrr_before", "mrr_after", "mrr_change"],
            "Revenue retention": ["mrr_a_year_ago", "mrr_now", "mrr_now_capped"],
            "Subscriptions": ["mrr_usd"],
            "Accounts": ["current_mrr_usd"],
            "Invoices and collections": ["amount_usd", "tax_usd", "total_usd", "outstanding_usd",
                                         ("total_local", "currency")],
            "Payment attempts": ["amount_usd"],
            "Customer health": ["mrr_usd"],
            "Sales pipeline": ["amount_arr_usd", "weighted_arr_usd"],
            "Leads": ["opportunity_arr_usd"],
            "Quota attainment": ["quota_arr_usd", "won_arr_usd"],
            "FY27 budget vs actual": ["budget_usd", "actual_usd", "variance_usd"],
            "Campaign performance": ["spend_usd", "won_arr_usd"],
        },
    },
}  # fmt: skip

NUMBER_TYPES = ("int", "float", "decimal", "number", "double", "numeric", "uint")


def ist(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


def admin_of(db: Session, organization_id: int, email: str) -> dict[str, Any]:
    """The admin's user id and name, and the device and address of his latest Audit trail entry."""
    row = db.execute(
        text(
            "SELECT u.id, a.actor_name, a.ip::text, a.user_agent FROM users u "
            "JOIN memberships m ON m.user_id = u.id AND m.organization_id = :org "
            "LEFT JOIN LATERAL (SELECT actor_name, ip, user_agent FROM audit_log WHERE organization_id = :org "
            "AND actor_user_id = u.id AND user_agent IS NOT NULL ORDER BY created_at DESC LIMIT 1) a ON true "
            "WHERE lower(u.email) = :email"
        ),
        {"org": organization_id, "email": email},
    ).one_or_none()
    if row is None:
        raise SystemExit(f"{email} is not a member of workspace {organization_id}")
    return {"user_id": row[0], "email": email, "name": row[1], "ip": row[2], "user_agent": row[3]}


def audit(db: Session, org: int, who: dict[str, Any], when: datetime, action: str, entity_type: str,
          entity_id: Any, before: Any, after: Any) -> None:  # fmt: skip
    entry: dict[str, Any] = {
        "organization_id": org,
        "actor_user_id": who["user_id"],
        "actor_email": who["email"],
        "actor_name": who["name"],
        "actor_type": "user",
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "before": plain(before) if before is not None else None,
        "after": plain(after) if after is not None else None,
        "ip": who["ip"],
        "user_agent": who["user_agent"],
        "request_id": None,
        "created_at": when,
    }
    entry["search_text"] = _search_text(entry)
    db.execute(
        text(
            "INSERT INTO audit_log (organization_id, actor_user_id, actor_email, actor_name, actor_type, action, "
            "entity_type, entity_id, before, after, ip, user_agent, request_id, search_text, created_at) VALUES "
            "(:organization_id, :actor_user_id, :actor_email, :actor_name, :actor_type, :action, :entity_type, "
            ":entity_id, CAST(:before AS jsonb), CAST(:after AS jsonb), CAST(:ip AS inet), :user_agent, :request_id, "
            ":search_text, :created_at)"
        ),
        {**entry, "before": json.dumps(entry["before"]) if before is not None else None,
         "after": json.dumps(entry["after"]) if after is not None else None},
    )  # fmt: skip


def seed_rates(db: Session, org: int, spec: dict[str, Any], who: dict[str, Any], when: datetime) -> datetime:
    """The month-start rates, the USD base and their Audit trail entries. Returns the time of the last entry."""
    have = db.execute(text("SELECT count(*) FROM exchange_rates WHERE organization_id = :o"), {"o": org}).scalar()
    if have:
        print(f"  rates: {have} already there, left alone")
        return when
    written = 0
    for code in spec["codes"]:
        assert currencies.known(code), code
        for day, rate in zip(MONTHS, RATES[code], strict=True):
            db.execute(
                text(
                    "INSERT INTO exchange_rates (organization_id, currency, rate, effective_on, source, created_by, "
                    "updated_by, created_at, updated_at) VALUES (:o, :c, :r, :d, 'import', :u, :u, :t, :t)"
                ),
                {"o": org, "c": code, "r": rate, "d": day, "u": who["user_id"], "t": when},
            )
            written += 1
    db.execute(
        text(
            "UPDATE workspace_preferences SET fx_base = 'USD', fx_rate_mode = 'row_date', fx_feed_enabled = false "
            "WHERE organization_id = :o"
        ),
        {"o": org},
    )
    audit(db, org, who, when, "import", "exchange_rates", org, None,
          {"added": written, "updated": 0, "unchanged": 0})  # fmt: skip
    print(f"  rates: {written} imported ({', '.join(spec['codes'])}) against USD at {when:%H:%M}")
    if spec["rebase_from"]:
        # The first import quotes against the workspace currency; the admin then moves the base to USD.
        when += timedelta(minutes=2, seconds=14)
        settings = {"rate_mode": "row_date", "feed_enabled": False}
        audit(db, org, who, when, "update", "exchange_rate_settings", org,
              {"base": spec["rebase_from"], **settings}, {"base": "USD", **settings})  # fmt: skip
        print(f"  base: {spec['rebase_from']} -> USD at {when:%H:%M}")
    return when


def tag_columns(db: Session, org: int, spec: dict[str, Any], who: dict[str, Any], when: datetime) -> None:
    """Tag the money columns, one dataset at a time, each a minute or so after the one before."""
    for number, (dataset_name, wanted) in enumerate(spec["columns"].items()):
        found = db.execute(
            text("SELECT id, version FROM datasets WHERE organization_id = :o AND name = :n"),
            {"o": org, "n": dataset_name},
        ).one_or_none()
        if found is None:
            raise SystemExit(f"workspace {org} has no dataset {dataset_name!r}")
        dataset_id, version = found
        columns = {
            r[0]: r
            for r in db.execute(
                text(
                    "SELECT column_name, data_type, is_calculated, currency_code, currency_column "
                    "FROM dataset_columns WHERE dataset_id = :d"
                ),
                {"d": dataset_id},
            )
        }
        changed: dict[str, str] = {}
        for item in wanted:
            name, code_column = item if isinstance(item, tuple) else (item, None)
            row = columns.get(name)
            if row is None or row[2] or not row[1].lower().startswith(NUMBER_TYPES):
                raise SystemExit(f"{dataset_name}.{name} is not a number column from the source")
            if code_column is not None and code_column not in columns:
                raise SystemExit(f"{dataset_name} has no {code_column} column")
            code, per_row = (None, code_column) if code_column else (spec["currency"], None)
            if (row[3], row[4]) == (code, per_row):
                continue
            db.execute(
                text(
                    "UPDATE dataset_columns SET currency_code = :c, currency_column = :p, updated_at = :t "
                    "WHERE dataset_id = :d AND column_name = :n"
                ),
                {"c": code, "p": per_row, "t": when, "d": dataset_id, "n": name},
            )
            changed[name] = code or f"each row's {per_row}"
        if not changed:
            continue
        at = when + timedelta(minutes=4 + number, seconds=(number * 37) % 60)
        db.execute(
            text("UPDATE datasets SET version = version + 1, updated_by = :u, updated_at = :t WHERE id = :d"),
            {"u": who["user_id"], "t": at, "d": dataset_id},
        )
        audit(db, org, who, at, "update", "dataset", dataset_id,
              {"id": dataset_id, "name": dataset_name, "version": version},
              {"id": dataset_id, "name": dataset_name, "version": version + 1, "currencies": changed})  # fmt: skip
        print(f"  {dataset_name}: {', '.join(f'{k} {v}' for k, v in changed.items())} at {at:%H:%M:%S}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write the changes (default: print and roll back)")
    args = parser.parse_args()
    with new_session() as db:
        for org, spec in COMPANIES.items():
            print(f"{spec['name']} ({org})")
            who = admin_of(db, org, spec["admin"])
            when = seed_rates(db, org, spec, who, ist(spec["at"]))
            tag_columns(db, org, spec, who, when)
        if args.apply:
            db.commit()
            print("written")
        else:
            db.rollback()
            print("dry run: nothing written (add --apply)")


if __name__ == "__main__":
    main()
