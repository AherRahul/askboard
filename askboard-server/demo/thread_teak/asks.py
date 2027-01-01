"""The questions Thread & Teak's people asked Ask AI, February 2025 to December 2026.

history.py asks each one as the person, at the time given (India time), through Askboard's real tools: it looks for
the data, reads the dataset, runs the query below and (where asked) draws the chart. The answer's words come from
`prose`, written from the rows that query returned, so every figure in an answer is the answer's own.

Each entry: who asks, when, the question, the dataset, the query_dataset input (without the dataset), an optional
chart (render_chart input without the result), and `prose(rows)`. `follow` keeps the question in the conversation
before it; `share` shares the conversation at that time; `board` makes the answer a board proposal instead of a
query (the asker approves it at `approve`).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

Rows = list[dict[str, Any]]


# --- Small helpers for the answers' words ---------------------------------------------------------------------------


def num(value: Any) -> float:
    return float(value or 0)


def inr(value: Any) -> str:
    """₹ with Indian grouping words: 1.73 crore, 13.2 lakh, ₹48,250."""
    v = num(value)
    if v >= 1e7:
        return f"₹{v / 1e7:.2f} crore"
    if v >= 1e5:
        return f"₹{v / 1e5:.1f} lakh"
    return f"₹{v:,.0f}"


def pct(value: Any, places: int = 1) -> str:
    return f"{num(value) * 100:.{places}f}%"


def month(value: Any) -> str:
    return date.fromisoformat(str(value)[:10]).strftime("%B %Y")


def day(value: Any) -> str:
    return date.fromisoformat(str(value)[:10]).strftime("%d %B").lstrip("0")


# Why a month stood out, for answers that name the best month.
REASON = {
    "January": ", with the winter end of season sale",
    "July": ", with the summer end of season sale",
    "October": ", with the festive sale",
    "November": ", with Diwali week and the Wedding Edit",
}


def top(rows: Rows, key: str) -> dict[str, Any]:
    return max(rows, key=lambda r: num(r.get(key)))


def low(rows: Rows, key: str) -> dict[str, Any]:
    return min(rows, key=lambda r: num(r.get(key)))


def total(rows: Rows, key: str) -> float:
    return sum(num(r.get(key)) for r in rows)


def change(new: Any, old: Any) -> str:
    if not num(old):
        return "new"
    d = num(new) / num(old) - 1
    return f"{'up' if d >= 0 else 'down'} {abs(d) * 100:.1f}%"


def nothing(rows: Rows) -> str | None:
    return "The query came back empty for that period, so there is nothing to compare yet." if not rows else None


# --- The answers ------------------------------------------------------------------------------------------------------


def gmv_jan_feb(rows: Rows) -> str:
    if nothing(rows):
        return str(nothing(rows))
    first, last = rows[0], rows[-1]
    return (
        f"{month(first['order_date'])} closed at {inr(first['gmv'])} from {num(first['orders']):,.0f} orders, and "
        f"{month(last['order_date'])} at {inr(last['gmv'])} from {num(last['orders']):,.0f} orders, "
        f"{change(last['gmv'], first['gmv'])}. January carried the winter end of season sale, so a softer "
        f"February is expected; the Valentine's week held it up. Average order value was "
        f"{inr(num(first['gmv']) / num(first['orders']))} in January and {inr(num(last['gmv']) / num(last['orders']))} "
        "in February."
    )


def groups_feb(rows: Rows) -> str:
    lead, tail = top(rows, "gmv"), low(rows, "gmv")
    share = num(lead["gmv"]) / total(rows, "gmv")
    return (
        f"{lead['category_group']} drove February with {inr(lead['gmv'])}, {pct(share)} of the month's GMV. "
        f"{tail['category_group']} was the smallest group at {inr(tail['gmv'])}. The chart ranks all six groups."
    )


def payment_mix(rows: Rows) -> str:
    all_orders = total(rows, "order_count")
    cod = next((r for r in rows if r["payment_method"] == "Cash on delivery"), None)
    upi = next((r for r in rows if r["payment_method"] == "UPI"), None)
    text = f"February had {all_orders:,.0f} orders. "
    if cod:
        share = pct(num(cod["order_count"]) / all_orders)
        text += f"Cash on delivery was {num(cod['order_count']):,.0f} of them, {share}. "
    if upi:
        text += f"UPI was the biggest prepaid method at {pct(num(upi['order_count']) / all_orders)}. "
    return text + "Every point of COD that moves to UPI saves the collection fee and most of the RTO risk."


def ontime_by_wh(rows: Rows) -> str:
    best, worst = top(rows, "on_time_rate"), low(rows, "on_time_rate")
    spread = (num(best["on_time_rate"]) - num(worst["on_time_rate"])) * 100
    return (
        f"Across {total(rows, 'shipment_count'):,.0f} shipments dispatched in March, {best['warehouse_name']} was the "
        f"most reliable at {pct(best['on_time_rate'])} on time and {worst['warehouse_name']} the least at "
        f"{pct(worst['on_time_rate'])}, a spread of {spread:.1f} "
        "points. The chart shows each fulfilment centre."
    )


def roas_april(rows: Rows) -> str:
    best, worst = top(rows, "roas"), low(rows, "roas")
    return (
        f"{best['channel']} returned {num(best['roas']):.2f} rupees of attributed revenue per rupee spent in April, "
        f"the best of the paid channels, on {inr(best['spend'])} of spend. {worst['channel']} was lowest at "
        f"{num(worst['roas']):.2f}. Total paid spend for the month was {inr(total(rows, 'spend'))}; ROAS is each "
        "channel's own attribution, so compare channels rather than adding them up."
    )


def tickets_may(rows: Rows) -> str:
    lead = top(rows, "tickets")
    happy, sad = top(rows, "avg_csat"), low(rows, "avg_csat")
    return (
        f"May had {total(rows, 'tickets'):,.0f} tickets. {lead['category']} was the biggest reason with "
        f"{num(lead['tickets']):,.0f}. CSAT was best for {happy['category']} ({num(happy['avg_csat']):.2f}) and "
        f"lowest for {sad['category']} ({num(sad['avg_csat']):.2f})."
    )


def tickets_channel(rows: Rows) -> str:
    lead = top(rows, "tickets")
    slow = top(rows, "avg_first_response")
    return (
        f"By channel, {lead['channel']} carried the most tickets ({num(lead['tickets']):,.0f}). {slow['channel']} was "
        f"the slowest to a first reply at {num(slow['avg_first_response']):.0f} minutes on average, which is where "
        "an extra agent in the busy hours would help most."
    )


def sales_vs_plan(rows: Rows) -> str:
    beat = [r for r in rows if num(r["actual"]) >= num(r["planned"])]
    best = max(rows, key=lambda r: num(r["actual"]) / num(r["planned"]))
    worst = min(rows, key=lambda r: num(r["actual"]) / num(r["planned"]))
    return (
        f"{len(beat)} of the {len(rows)} sales so far this year beat their plan. {best['sale_name']} did best at "
        f"{inr(best['actual'])} against {inr(best['planned'])}. {worst['sale_name']} fell furthest short, "
        f"{inr(worst['actual'])} against {inr(worst['planned'])}. Together the sales brought in "
        f"{inr(total(rows, 'actual'))} against a plan of {inr(total(rows, 'planned'))}."
    )


def conversion_platform(rows: Rows) -> str:
    best, worst = top(rows, "conversion"), low(rows, "conversion")
    return (
        f"Over the last 30 days {best['platform']} converted best at {pct(best['conversion'], 2)} of "
        f"{num(best['sessions']):,.0f} visits, and {worst['platform']} lowest at {pct(worst['conversion'], 2)}. "
        f"In all there were {total(rows, 'sessions'):,.0f} visits; the chart shows the three side by side."
    )


def zones_aug(rows: Rows) -> str:
    slow = top(rows, "avg_delivery_days")
    fast = low(rows, "avg_delivery_days")
    return (
        f"In August, {fast['zone']} deliveries took {num(fast['avg_delivery_days']):.1f} days on average and "
        f"{slow['zone']} {num(slow['avg_delivery_days']):.1f} days. On-time was {pct(fast['on_time_rate'])} for "
        f"{fast['zone']} and {pct(slow['on_time_rate'])} for {slow['zone']}, so the longer promise dates for remote "
        "pincodes are holding."
    )


def bfs25_days(rows: Rows) -> str:
    best, quiet = top(rows, "gmv"), low(rows, "gmv")
    return (
        f"The Big Festive Sale 2025 did {inr(total(rows, 'gmv'))} from {total(rows, 'orders'):,.0f} orders over "
        f"{len(rows)} days. The best day was {day(best['order_date'])} at {inr(best['gmv'])} and the quietest "
        f"{day(quiet['order_date'])} at {inr(quiet['gmv'])}. The chart shows every day of the sale."
    )


def bfs25_groups(rows: Rows) -> str:
    lead = top(rows, "gmv")
    return (
        f"{lead['category_group']} led the sale with {inr(lead['gmv'])}, {pct(num(lead['gmv']) / total(rows, 'gmv'))} "
        f"of sale GMV. Next came {sorted(rows, key=lambda r: -num(r['gmv']))[1]['category_group']} at "
        f"{inr(sorted(rows, key=lambda r: -num(r['gmv']))[1]['gmv'])}."
    )


def new_customers(rows: Rows) -> str:
    best = top(rows, "customer_count")
    return (
        f"We won {total(rows, 'customer_count'):,.0f} first-time customers from February to October. "
        f"{month(best['first_order'])} was the best month with {num(best['customer_count']):,.0f}"
        f"{REASON.get(month(best['first_order']).split()[0], '')}. The chart shows each month."
    )


def refunds_fy(rows: Rows) -> str:
    big = top(rows, "refunds")
    return (
        f"From April to November refunds came to {inr(total(rows, 'refunds'))} and COD handling fees to "
        f"{inr(total(rows, 'cod_fees'))}. The biggest refund month was {month(big['order_month'])} at "
        f"{inr(big['refunds'])}, after the festive sale. COD fees fall a little each month as more people pay by UPI."
    )


def groups_2025(rows: Rows) -> str:
    ranked = sorted(rows, key=lambda r: -num(r["gmv"]))
    return (
        f"2025 GMV was {inr(total(rows, 'gmv'))}. {ranked[0]['category_group']} was the biggest group at "
        f"{inr(ranked[0]['gmv'])}, then {ranked[1]['category_group']} at {inr(ranked[1]['gmv'])}. "
        f"{ranked[-1]['category_group']} was the smallest at {inr(ranked[-1]['gmv'])}."
    )


def aov_platform(rows: Rows) -> str:
    best, worst = top(rows, "avg_order_value"), low(rows, "avg_order_value")
    return (
        f"In 2025 the average order on {best['platform']} was {inr(best['avg_order_value'])}, the highest, and on "
        f"{worst['platform']} {inr(worst['avg_order_value'])}. {top(rows, 'order_count')['platform']} brought the "
        "most orders, so it sets the overall average."
    )


def ira_returns(rows: Rows) -> str:
    worst, best = top(rows, "return_rate"), low(rows, "return_rate")
    return (
        f"Over November to January, {worst['category_name']} had the highest return rate in your categories at "
        f"{pct(worst['return_rate'])} of items, on {inr(worst['gmv'])} of GMV. {best['category_name']} was lowest "
        f"at {pct(best['return_rate'])}. Size is the usual reason for the top ones."
    )


def app_generation(rows: Rows) -> str:
    parts = []
    for platform in sorted({r["platform"] for r in rows}):
        by = {r["app_generation"]: num(r["conversion"]) for r in rows if r["platform"] == platform}
        if len(by) == 2:
            parts.append(
                f"{platform} went from {pct(by.get('App 4'), 2)} on app 4 to {pct(by.get('App 5'), 2)} on app 5"
            )
    return (
        ("Since 1 December, " + "; ".join(parts) + ". " if parts else "")
        + "The lift shows on both apps, not only in sale weeks. A proper significance test is worth running before "
        "the product review."
    )


def denim_feedback(rows: Rows) -> str:
    small = [r for r in rows if r["size_feedback"] == "Runs small"]
    peak = top(small, "reviews") if small else None
    text = f"There were {total(rows, 'reviews'):,.0f} Rivet & Row reviews from January to early June. "
    if peak:
        text += (
            f"Runs small peaked in {month(peak['review_date'])} with {num(peak['reviews']):,.0f} reviews, "
            "which matches the May lot. "
        )
    return text + "The chart splits each month by size feedback."


def denim_rating(rows: Rows) -> str:
    worst = low(rows, "avg_rating")
    return (
        f"The average rating dipped to {num(worst['avg_rating']):.2f} in {month(worst['review_date'])}, against "
        f"{num(top(rows, 'avg_rating')['avg_rating']):.2f} in the best month, so the size fault cost about "
        f"{num(top(rows, 'avg_rating')['avg_rating']) - num(worst['avg_rating']):.1f} stars."
    )


def kolkata_tickets(rows: Rows) -> str:
    lead = top(rows, "tickets")
    return (
        f"Kolkata FC has {total(rows, 'tickets'):,.0f} tickets so far in July. {lead['category']} is the biggest "
        f"reason with {num(lead['tickets']):,.0f}, which is the flooding: parcels are stuck, not lost."
    )


def stock_board(_rows: Rows) -> str:
    return (
        "I've prepared a board, Stock cover by warehouse, with days of cover and stockouts for each fulfilment "
        "centre from the Monday counts. Nothing is added until you approve it on the card."
    )


def bfs26_so_far(rows: Rows) -> str:
    so_far = total(rows, "gmv")
    return (
        f"Three days in, the Big Festive Sale 2026 has {inr(so_far)} from {total(rows, 'orders'):,.0f} orders, "
        f"{pct(so_far / 16_300_000)} of the 1.63 crore plan with 19 days to go. Day one alone was "
        f"{inr(rows[0]['gmv'])}. At this pace the plan is well within reach."
    )


def roas_sept(rows: Rows) -> str:
    best, worst = top(rows, "roas"), low(rows, "roas")
    return (
        f"In September {best['channel']} led on {num(best['roas']):.2f} and {worst['channel']} trailed on "
        f"{num(worst['roas']):.2f}, out of {inr(total(rows, 'spend'))} paid spend. The tracker is monthly, so last "
        "week alone isn't in it yet; the chart compares the channels for the month."
    )


def couriers(rows: Rows) -> str:
    worst, best = low(rows, "on_time_rate"), top(rows, "on_time_rate")
    return (
        f"Last week {worst['courier']} was the weakest courier at {pct(worst['on_time_rate'])} on time over "
        f"{num(worst['shipment_count']):,.0f} parcels, and {best['courier']} the best at {pct(best['on_time_rate'])}. "
        "Moving the busiest pincodes off the weakest courier is the quickest win while the sale lasts."
    )


def rto_payment(rows: Rows) -> str:
    cod = next(
        (r for r in rows if "cash" in str(r["payment_type"]).lower() or "cod" in str(r["payment_type"]).lower()), None
    )
    other = next((r for r in rows if r is not cod), None)
    if cod and other:
        return (
            f"In October {pct(cod['rto_rate'])} of cash-on-delivery parcels came back, against "
            f"{pct(other['rto_rate'])} of {str(other['payment_type']).lower()} ones. COD was "
            f"{num(cod['shipment_count']):,.0f} of the {total(rows, 'shipment_count'):,.0f} shipments, so calling "
            "risky COD orders before dispatch is where the returns can be cut."
        )
    parts = ", ".join(f"{r['payment_type']} {pct(r['rto_rate'])}" for r in rows)
    return f"October RTO by payment type: {parts}."


def top_products(rows: Rows) -> str:
    first = rows[0]
    return (
        f"{first['product_name']} was the best seller of the sale at {inr(first['gmv'])}. The top ten together made "
        f"{inr(total(rows, 'gmv'))}. {rows[-1]['product_name']} closes the list at {inr(rows[-1]['gmv'])}."
    )


def cod_months(rows: Rows) -> str:
    first, last = rows[0], rows[-1]
    under = next((r for r in rows if num(r["cod_share"]) < 0.25), None)
    text = f"COD fell from {pct(first['cod_share'])} of orders in January to {pct(last['cod_share'])} in October. "
    if under:
        text += f"{month(under['order_date'])} was the first month under a quarter. "
    if len(rows) > 1 and num(last["cod_share"]) <= num(rows[-2]["cod_share"]):
        return text + "The festive sale didn't push it back up, which is the address checks and UPI offers working."
    return text + "The festive sale nudged it up a little, as first-time buyers prefer to pay on delivery."


def cost_per_thousand(rows: Rows) -> str:
    worst = top(rows, "cost_per_1000")
    cheap = low(rows, "cost_per_1000")
    return (
        f"Over July to September, collecting {worst['payment_method']} cost {inr(worst['cost_per_1000'])} per ₹1,000, "
        f"the most of any method, while {cheap['payment_method']} cost {inr(cheap['cost_per_1000'])}. "
        "That is the fee saving behind the COD to UPI slider on the Finance board."
    )


def returns_group(rows: Rows) -> str:
    worst, best = top(rows, "return_rate"), low(rows, "return_rate")
    return (
        f"This year {worst['category_group']} has the highest return rate at {pct(worst['return_rate'])} of items, "
        f"and {best['category_group']} the lowest at {pct(best['return_rate'])}. Fashion returns are mostly size, "
        "so size charts and fit notes matter more than price there."
    )


def gmv_vs_last_year(rows: Rows) -> str:
    this, last = total(rows, "gmv_total"), total(rows, "gmv_last_year")
    peak, peak_before = top(rows, "gmv_total"), top(rows, "gmv_last_year")
    return (
        f"January to November GMV is {inr(this)} against {inr(last)} in the same months of 2025, "
        f"{change(this, last)}. The biggest month this year was {month(peak['month']).split()[0]} at "
        f"{inr(peak['gmv_total'])}, and last year {month(peak_before['month']).split()[0]} at "
        f"{inr(peak_before['gmv_last_year'])}; the chart puts the two years side by side."
    )


def app_versions(rows: Rows) -> str:
    lead = top(rows, "sessions")
    best = top(rows, "conversion")
    return (
        f"So far in December, {lead['app_version']} has the most visits ({num(lead['sessions']):,.0f}), "
        f"{num(lead['sessions']) / total(rows, 'sessions'):.0%} of all {total(rows, 'sessions'):,.0f}. "
        f"{best['app_version']} converts best at {pct(best['conversion'], 2)}, across {len(rows)} versions in use."
    )


def new_share(rows: Rows) -> str:
    best, worst = top(rows, "new_share"), low(rows, "new_share")
    return (
        f"First-time customers placed between {pct(worst['new_share'])} and {pct(best['new_share'])} of orders each "
        f"month this year. The high point was {month(best['order_date'])}"
        f"{REASON.get(month(best['order_date']).split()[0], '')}; the low was {month(worst['order_date'])}, "
        "when repeat buyers carried the month."
    )


def december_wh(rows: Rows) -> str:
    worst, best = low(rows, "on_time_rate"), top(rows, "on_time_rate")
    return (
        f"December so far: {worst['warehouse_name']} is the weak spot at {pct(worst['on_time_rate'])} on time, while "
        f"{best['warehouse_name']} leads at {pct(best['on_time_rate'])}. The next weakest centre is at "
        f"{pct(sorted(rows, key=lambda r: num(r['on_time_rate']))[1]['on_time_rate'])}, so this is the fog in the "
        "north, not the network."
    )


def december_weeks(rows: Rows) -> str:
    gurugram = [r for r in rows if r["warehouse_name"].startswith("Gurugram")]
    if gurugram:
        low_week = low(gurugram, "on_time_rate")
        return (
            f"Week by week, Gurugram's lowest was the week of {day(low_week['dispatch_date'])} at "
            f"{pct(low_week['on_time_rate'])}. No other centre dropped below "
            f"{pct(low([r for r in rows if r not in gurugram], 'on_time_rate')['on_time_rate'])} in any week, "
            "which points at the fog rather than volume."
        )
    return "The chart shows each warehouse week by week; the lines stay close together this month."


def yearend(rows: Rows) -> str:
    return (
        f"The Year-End Sale has {inr(total(rows, 'gmv'))} from {total(rows, 'orders'):,.0f} orders over its first "
        f"{len(rows)} days, against a plan of {inr(1_100_000)} for nine days. Day one was {inr(rows[0]['gmv'])}."
    )


def stockouts_bhw(rows: Rows) -> str:
    worst = top(rows, "stockouts")
    return (
        f"On the latest count your warehouse has {total(rows, 'stockouts'):,.0f} SKUs out of stock. "
        f"{worst['category_group']} has the most ({num(worst['stockouts']):,.0f}), and average cover there is "
        f"{num(worst['avg_cover']):.0f} days. You see Bhiwandi only, because of the warehouse access rule."
    )


def _range(start: str, end: str) -> dict[str, str]:
    return {"start": start, "end": end}


def _q(**kw: Any) -> dict[str, Any]:
    return kw


ASKS: list[dict[str, Any]] = [
    dict(who="Meera Iyer", at="2025-03-12 10:40", q="What were GMV and orders by month in January and February?",
         dataset="Order lines", query=_q(metrics=["gmv", "orders"], time={"column": "order_date", "grain": "month",
         "range": _range("2025-01-01", "2025-02-28")}), chart=None, prose=gmv_jan_feb),
    dict(who="Meera Iyer", at="2025-03-12 10:47", follow=True,
         q="Which category groups drove February? Show a chart", dataset="Order lines",
         query=_q(metrics=["gmv"], dimensions=["category_group"], time={"column": "order_date",
                  "range": _range("2025-02-01", "2025-02-28")}, sort=[{"column": "gmv", "direction": "desc"}]),
         chart={"chart_type": "bar", "x": "category_group", "y": ["gmv"], "title": "GMV by category group, February "
                                                                                   "2025"},
         prose=groups_feb),
    dict(who="Lavanya Subramaniam", at="2025-03-28 16:20",
         q="How many February orders were paid by each method, and what share was cash on delivery?",
         dataset="Orders", query=_q(metrics=["order_count"], dimensions=["payment_method"],
                                    time={"column": "order_date", "range": _range("2025-02-01", "2025-02-28")},
                                    sort=[{"column": "order_count", "direction": "desc"}]),
         chart=None, prose=payment_mix),
    dict(who="Manoj Yadav", at="2025-04-02 09:15", q="On-time delivery rate by warehouse in March, as a chart",
         dataset="Shipments", query=_q(metrics=["on_time_rate", "shipment_count"], dimensions=["warehouse_name"],
                                       time={"column": "dispatch_date", "range": _range("2025-03-01", "2025-03-31")}),
         chart={"chart_type": "bar", "x": "warehouse_name", "y": ["on_time_rate"], "title": "On-time rate by "
                                                                                            "warehouse, March 2025"},
         prose=ontime_by_wh),
    dict(who="Siddharth Rao", at="2025-05-06 12:10", q="Which paid channel had the best return on ad spend in April?",
         dataset="Marketing spend", query=_q(metrics=["roas", "spend"], dimensions=["channel"],
                                             filters=[{"column": "spend_type", "operator": "=", "value": "Paid media"}],
                                             time={"column": "month", "range": _range("2025-04-01", "2025-04-30")},
                                             sort=[{"column": "roas", "direction": "desc"}]),
         chart=None, prose=roas_april),
    dict(who="Rekha Venkatesh", at="2025-06-03 11:30", q="Tickets by category in May, with the average CSAT",
         dataset="Support tickets", query=_q(metrics=["tickets", "avg_csat"], dimensions=["category"],
                                             time={"column": "created_on", "range": _range("2025-05-01", "2025-05-31")},
                                             sort=[{"column": "tickets", "direction": "desc"}]),
         chart=None, prose=tickets_may),
    dict(who="Rekha Venkatesh", at="2025-06-03 11:37", follow=True, q="And by channel? Show a chart",
         dataset="Support tickets", query=_q(metrics=["tickets", "avg_first_response"], dimensions=["channel"],
                                             time={"column": "created_on", "range": _range("2025-05-01", "2025-05-31")},
                                             sort=[{"column": "tickets", "direction": "desc"}]),
         chart={"chart_type": "bar", "x": "channel", "y": ["tickets"], "title": "Tickets by channel, May 2025"},
         prose=tickets_channel),
    dict(who="Meera Iyer", at="2025-07-22 17:50", q="How did this year's sales do against their plans so far?",
         dataset="Sale calendar", query=_q(metrics=["planned", "actual"], dimensions=["sale_name"],
                                           time={"column": "start_date", "range": _range("2025-01-01", "2025-07-21")}),
         chart=None, prose=sales_vs_plan),
    dict(who="Aniket Deshpande", at="2025-08-26 15:00", q="App conversion by platform in the last 30 days, as a chart",
         dataset="App sessions", query=_q(metrics=["conversion", "sessions"], dimensions=["platform"],
                                          time={"column": "session_date", "range": _range("2025-07-27", "2025-08-25")}),
         chart={"chart_type": "bar", "x": "platform", "y": ["conversion"], "title": "Conversion by platform, last 30 "
                                                                                    "days"},
         prose=conversion_platform),
    dict(who="Zoya Mirza", at="2025-09-02 11:00", q="Average days to deliver by zone in August",
         dataset="Shipments", query=_q(metrics=["avg_delivery_days", "on_time_rate"], dimensions=["zone"],
                                       time={"column": "dispatch_date", "range": _range("2025-08-01", "2025-08-31")}),
         chart=None, prose=zones_aug),
    dict(who="Meera Iyer", at="2025-10-21 09:20", q="GMV by day during the Big Festive Sale 2025, as a chart",
         dataset="Order lines", query=_q(metrics=["gmv", "orders"], time={"column": "order_date", "grain": "day",
                                         "range": _range("2025-09-26", "2025-10-19")}),
         chart={"chart_type": "line", "x": "order_date", "y": ["gmv"], "title": "Big Festive Sale 2025, GMV by day"},
         prose=bfs25_days, share="2025-10-21 09:45"),
    dict(who="Meera Iyer", at="2025-10-21 09:31", follow=True, q="Which category groups sold most in that sale?",
         dataset="Order lines", query=_q(metrics=["gmv"], dimensions=["category_group"],
                                         filters=[{"column": "sale_event", "operator": "=", "value": "Big Festive "
                                                                                                     "Sale 2025"}],
                                         sort=[{"column": "gmv", "direction": "desc"}]),
         chart=None, prose=bfs25_groups),
    dict(who="Tanya Fernandes", at="2025-11-04 10:30", q="New customers by month this year, as a chart",
         dataset="Customers", query=_q(metrics=["customer_count"], time={"column": "first_order", "grain": "month",
                                       "range": _range("2025-02-01", "2025-10-31")}),
         chart={"chart_type": "bar", "x": "first_order", "y": ["customer_count"], "title": "First-time customers by "
                                                                                           "month, 2025"},
         prose=new_customers),
    dict(who="Neeraj Goyal", at="2025-12-03 15:10", q="Refunds and COD fees by month this financial year",
         dataset="Payments", query=_q(metrics=["refunds", "cod_fees"], time={"column": "order_month", "grain": "month",
                                      "range": _range("2025-04-01", "2025-11-30")}),
         chart=None, prose=refunds_fy),
    dict(who="Harish Kamath", at="2026-01-05 09:05", q="What was GMV by category group in 2025?",
         dataset="Order lines", query=_q(metrics=["gmv"], dimensions=["category_group"],
                                         time={"column": "order_date", "range": _range("2025-01-01", "2025-12-31")},
                                         sort=[{"column": "gmv", "direction": "desc"}]),
         chart=None, prose=groups_2025),
    dict(who="Meera Iyer", at="2026-01-08 17:30", q="Average order value by platform in 2025",
         dataset="Orders", query=_q(metrics=["avg_order_value", "order_count"], dimensions=["platform"],
                                    time={"column": "order_date", "range": _range("2025-01-01", "2025-12-31")}),
         chart=None, prose=aov_platform),
    dict(who="Ira Bhattacharya", at="2026-02-10 12:00",
         q="Return rate by category for Women's fashion over November to January, as a chart", dataset="Order lines",
         query=_q(metrics=["return_rate", "gmv"], dimensions=["category_name"],
                  filters=[{"column": "category_group", "operator": "=", "value": "Women's fashion"}],
                  time={"column": "order_date", "range": _range("2025-11-01", "2026-01-31")},
                  sort=[{"column": "return_rate", "direction": "desc"}]),
         chart={"chart_type": "bar", "x": "category_name", "y": ["return_rate"], "title": "Women's fashion return "
                                                                                          "rate by category"},
         prose=ira_returns),
    dict(who="Varun Saxena", at="2026-03-25 14:00",
         q="Conversion by platform for app 4 against app 5 since 1 December, as a chart", dataset="App sessions",
         query=_q(metrics=["conversion"], dimensions=["platform", "app_generation"],
                  filters=[{"column": "platform", "operator": "in", "value": ["Android", "iOS"]}],
                  time={"column": "session_date", "range": _range("2025-12-01", "2026-03-24")}),
         chart={"chart_type": "bar", "x": "platform", "y": ["conversion"], "series": "app_generation",
                "title": "Conversion, app 4 against app 5"},
         prose=app_generation, share="2026-03-25 14:20"),
    dict(who="Kunal Ahuja", at="2026-06-04 10:20",
         q="Rivet & Row reviews by size feedback, month by month this year, as a chart", dataset="Product reviews",
         query=_q(metrics=["reviews"], dimensions=["size_feedback"],
                  filters=[{"column": "brand_name", "operator": "=", "value": "Rivet & Row"}],
                  time={"column": "review_date", "grain": "month", "range": _range("2026-01-01", "2026-06-03")}),
         chart={"chart_type": "bar", "x": "review_date", "y": ["reviews"], "series": "size_feedback",
                "title": "Rivet & Row reviews by size feedback"},
         prose=denim_feedback),
    dict(who="Kunal Ahuja", at="2026-06-04 10:26", follow=True, q="And the average rating by month?",
         dataset="Product reviews", query=_q(metrics=["avg_rating"],
                                             filters=[{"column": "brand_name", "operator": "=", "value": "Rivet & "
                                                                                                         "Row"}],
                                             time={"column": "review_date", "grain": "month",
                                                   "range": _range("2026-01-01", "2026-06-03")}),
         chart=None, prose=denim_rating),
    dict(who="Rekha Venkatesh", at="2026-07-14 16:00", q="Tickets for Kolkata FC orders by category this month",
         dataset="Support tickets", query=_q(metrics=["tickets"], dimensions=["category"],
                                             filters=[{"column": "warehouse_code", "operator": "=", "value": "CCU"}],
                                             time={"column": "created_on", "range": _range("2026-07-01", "2026-07-13")},
                                             sort=[{"column": "tickets", "direction": "desc"}]),
         chart=None, prose=kolkata_tickets),
    dict(who="Sunil Patil", at="2026-09-07 09:30", q="Stockouts by category group at my warehouse on the latest count",
         dataset="Stock by warehouse", query=_q(metrics=["stockouts", "avg_cover"], dimensions=["category_group"],
                                                time={"column": "snapshot_date",
                                                      "range": _range("2026-08-31", "2026-09-06")},
                                                sort=[{"column": "stockouts", "direction": "desc"}]),
         chart=None, prose=stockouts_bhw),
    dict(who="Manoj Yadav", at="2026-09-15 10:00",
         q="Build a dashboard of stock cover and stockouts by warehouse from the Monday counts",
         dataset="Stock by warehouse", board={"name": "Stock cover by warehouse", "tiles": [
             {"chart_type": "bar", "config": {"x": "warehouse_name", "y": ["avg_cover"]}, "title": "Days of cover by "
                                                                                                   "warehouse"},
             {"chart_type": "bar", "config": {"x": "warehouse_name", "y": ["stockouts"]}, "title": "Stockouts by "
                                                                                                   "warehouse"},
         ]}, approve="2026-09-15 10:25", prose=stock_board),
    dict(who="Meera Iyer", at="2026-10-18 21:40", q="Big Festive Sale 2026 GMV and orders by day so far, as a chart",
         dataset="Order lines", query=_q(metrics=["gmv", "orders"],
                                         filters=[{"column": "sale_event", "operator": "=", "value": "Big Festive "
                                                                                                     "Sale 2026"}],
                                         time={"column": "order_date", "grain": "day",
                                               "range": _range("2026-10-16", "2026-10-18")}),
         chart={"chart_type": "bar", "x": "order_date", "y": ["gmv"], "title": "Big Festive Sale 2026 so far"},
         prose=bfs26_so_far),
    dict(who="Siddharth Rao", at="2026-10-20 10:00", q="Return on ad spend by paid channel last month, as a chart",
         dataset="Marketing spend", query=_q(metrics=["roas", "spend"], dimensions=["channel"],
                                             filters=[{"column": "spend_type", "operator": "=", "value": "Paid media"}],
                                             time={"column": "month", "range": _range("2026-09-01", "2026-09-30")},
                                             sort=[{"column": "roas", "direction": "desc"}]),
         chart={"chart_type": "bar", "x": "channel", "y": ["roas"], "title": "ROAS by paid channel, September 2026"},
         prose=roas_sept),
    dict(who="Manoj Yadav", at="2026-10-26 09:00", q="On-time rate by courier for last week's dispatches, as a chart",
         dataset="Shipments", query=_q(metrics=["on_time_rate", "shipment_count"], dimensions=["courier"],
                                       time={"column": "dispatch_date", "range": _range("2026-10-19", "2026-10-25")},
                                       sort=[{"column": "on_time_rate", "direction": "asc"}]),
         chart={"chart_type": "bar", "x": "courier", "y": ["on_time_rate"], "title": "On-time rate by courier, week "
                                                                                     "of 19 October"},
         prose=couriers),
    dict(who="Imran Shaikh", at="2026-10-28 10:40", q="RTO rate by payment type for October shipments",
         dataset="Shipments", query=_q(metrics=["rto_rate", "shipment_count"], dimensions=["payment_type"],
                                       time={"column": "dispatch_date", "range": _range("2026-10-01", "2026-10-27")}),
         chart=None, prose=rto_payment),
    dict(who="Zoya Mirza", at="2026-11-09 12:00", q="Top 10 products by GMV in the Big Festive Sale 2026",
         dataset="Order lines", query=_q(metrics=["gmv"], dimensions=["product_name"],
                                         filters=[{"column": "sale_event", "operator": "=", "value": "Big Festive "
                                                                                                     "Sale 2026"}],
                                         sort=[{"column": "gmv", "direction": "desc"}], limit=10),
         chart=None, prose=top_products, share="2026-11-09 12:15"),
    dict(who="Lavanya Subramaniam", at="2026-11-10 15:30", q="Cash on delivery share of orders by month this year, as "
                                                             "a chart",
         dataset="Orders", query=_q(metrics=["cod_share"], time={"column": "order_date", "grain": "month",
                                    "range": _range("2026-01-01", "2026-10-31")}),
         chart={"chart_type": "line", "x": "order_date", "y": ["cod_share"], "title": "COD share by month, 2026"},
         prose=cod_months),
    dict(who="Lavanya Subramaniam", at="2026-11-10 15:38", follow=True,
         q="What does collecting each payment method cost per 1,000 rupees, July to September?", dataset="Payments",
         query=_q(metrics=["cost_per_1000"], dimensions=["payment_method"],
                  time={"column": "order_date", "range": _range("2026-07-01", "2026-09-30")},
                  sort=[{"column": "cost_per_1000", "direction": "desc"}]),
         chart=None, prose=cost_per_thousand),
    dict(who="Meera Iyer", at="2026-11-24 11:30", q="Return rate by category group this year, as a chart",
         dataset="Order lines", query=_q(metrics=["return_rate"], dimensions=["category_group"],
                                         time={"column": "order_date", "range": _range("2026-01-01", "2026-11-23")},
                                         sort=[{"column": "return_rate", "direction": "desc"}]),
         chart={"chart_type": "bar", "x": "category_group", "y": ["return_rate"], "title": "Return rate by category "
                                                                                           "group, 2026"},
         prose=returns_group),
    dict(who="Harish Kamath", at="2026-12-01 09:10", q="GMV by month this year against the same month last year, as a "
                                                       "chart",
         dataset="Category monthly scorecard", query=_q(metrics=["gmv_total", {"column": "gmv_last_year",
                                                                               "aggregate": "sum",
                                                                               "name": "gmv_last_year"}],
                                                       time={"column": "month", "grain": "month",
                                                             "range": _range("2026-01-01", "2026-11-30")}),
         chart={"chart_type": "line", "x": "month", "y": ["gmv_total", "gmv_last_year"], "title": "GMV, 2026 against "
                                                                                                  "2025"},
         prose=gmv_vs_last_year),
    dict(who="Aniket Deshpande", at="2026-12-09 16:30", q="Visits and conversion by app version in December so far",
         dataset="App sessions", query=_q(metrics=["sessions", "conversion"], dimensions=["app_version"],
                                          time={"column": "session_date", "range": _range("2026-12-01", "2026-12-08")},
                                          sort=[{"column": "sessions", "direction": "desc"}], limit=8),
         chart=None, prose=app_versions),
    dict(who="Meera Iyer", at="2026-12-21 10:05", q="What share of orders came from first-time customers each month "
                                                    "this year? Chart it",
         dataset="Orders", query=_q(metrics=["new_share"], time={"column": "order_date", "grain": "month",
                                    "range": _range("2026-01-01", "2026-11-30")}),
         chart={"chart_type": "line", "x": "order_date", "y": ["new_share"], "title": "First-order share by month, "
                                                                                      "2026"},
         prose=new_share),
    dict(who="Meera Iyer", at="2026-12-23 15:20", q="On-time delivery by warehouse in December so far",
         dataset="Shipments", query=_q(metrics=["on_time_rate"], dimensions=["warehouse_name"],
                                       time={"column": "dispatch_date", "range": _range("2026-12-01", "2026-12-21")},
                                       sort=[{"column": "on_time_rate", "direction": "asc"}]),
         chart=None, prose=december_wh, share="2026-12-23 15:40"),
    dict(who="Meera Iyer", at="2026-12-23 15:28", follow=True, q="Show that week by week as a chart",
         dataset="Shipments", query=_q(metrics=["on_time_rate"], dimensions=["warehouse_name"],
                                       time={"column": "dispatch_date", "grain": "week",
                                             "range": _range("2026-11-30", "2026-12-20")}),
         chart={"chart_type": "line", "x": "dispatch_date", "y": ["on_time_rate"], "series": "warehouse_name",
                "title": "On-time rate by warehouse, week by week"},
         prose=december_weeks),
    dict(who="Tanya Fernandes", at="2026-12-24 11:15", q="How is the Year-End Sale doing on its first two days?",
         dataset="Order lines", query=_q(metrics=["gmv", "orders"],
                                         filters=[{"column": "sale_event", "operator": "=", "value": "Year-End Sale "
                                                                                                     "2026"}],
                                         time={"column": "order_date", "grain": "day",
                                               "range": _range("2026-12-23", "2026-12-24")}),
         chart=None, prose=yearend),
]  # fmt: skip

Prose = Callable[[Rows], str]
