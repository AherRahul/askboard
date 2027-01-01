"""What Paylark's people asked Ask AI, May 2025 to December 2026 (sample data for local development only).

askai.py replays each question as its person, through the app's real Ask AI path (find the data, read the dataset,
query it, draw the chart, propose a board); only the model is a local stand-in, which follows the plan below and
writes the answer from the query's own rows. Questions with the same `chat` are one conversation, in order.

Each answer function gets the result rows (a list of dicts, as query_dataset returned them) and a memo shared by
the conversation (earlier answers' rows, for follow-ups), and returns 2-5 plain sentences an analyst would write.
"""

from __future__ import annotations

from typing import Any

Rows = list[dict[str, Any]]


# --- Formatting ------------------------------------------------------------------------------------------------------


def num(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def inr(value: Any) -> str:
    """Rupees the Indian way: crore from 1 crore up, lakh below, plain rupees under a lakh."""
    amount = num(value)
    if abs(amount) >= 1e7:
        return f"₹{amount / 1e7:,.2f} crore"
    if abs(amount) >= 1e5:
        return f"₹{amount / 1e5:,.1f} lakh"
    return f"₹{amount:,.0f}"


def pct(value: Any, places: int = 1) -> str:
    return f"{num(value) * 100:.{places}f}%"


def count(value: Any) -> str:
    """Whole numbers with Indian grouping: 12,34,567."""
    digits = str(round(num(value)))
    sign = "-" if digits.startswith("-") else ""
    digits = digits.lstrip("-")
    if len(digits) <= 3:
        return sign + digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return sign + ",".join([*groups, tail])


def cap(text: str) -> str:
    """The first letter up, the rest as written ("BNPL", "April" stay as they are)."""
    return text[:1].upper() + text[1:]


def loss_or_profit(value: float) -> str:
    """A profit before tax in words: "a profit of ₹1.20 crore" or "a loss of ₹3.14 crore"."""
    return f"a {'loss' if value < 0 else 'profit'} of {inr(abs(value))}"


def week_of(row: dict[str, Any], key: str) -> str:
    """A week's start as words: "2026-06-01" -> "1 June"."""
    from datetime import date

    raw = str(row.get(key) or "")[:10]
    try:
        return date.fromisoformat(raw).strftime("%d %B").lstrip("0")
    except ValueError:
        return raw


def label(row: dict[str, Any], key: str) -> str:
    return str(row.get(key) or "Not set")


def ranked(rows: Rows, key: str, high_first: bool = True) -> Rows:
    return sorted(rows, key=lambda r: num(r.get(key)), reverse=high_first)


def total(rows: Rows, key: str) -> float:
    return sum(num(r.get(key)) for r in rows)


def weighted(rows: Rows, rate: str, weight: str) -> float:
    """A rate across rows, weighted (an overall success rate from per-bank rates and counts)."""
    base = total(rows, weight)
    return sum(num(r.get(rate)) * num(r.get(weight)) for r in rows) / base if base else 0.0


def when(row: dict[str, Any], key: str) -> str:
    """A month or week value as words: "2026-07-01" -> "July 2026"."""
    from datetime import date

    raw = str(row.get(key) or "")[:10]
    try:
        day = date.fromisoformat(raw)
    except ValueError:
        return raw
    return day.strftime("%B %Y") if day.day == 1 else day.strftime("%d %B").lstrip("0")


def time_key(rows: Rows, metrics: list[str]) -> str:
    """The time column of a result grouped by a time grain."""
    return next((k for k in (rows[0] if rows else {}) if k not in metrics), "")


# --- The answers ------------------------------------------------------------------------------------------------------


def by_product_disbursed(period: str) -> Any:
    def say(rows: Rows, memo: dict[str, Any]) -> str:
        top = ranked(rows, "disbursed")
        whole, loans = total(rows, "disbursed"), total(rows, "loans_disbursed")
        tickets = {label(r, "product"): num(r["disbursed"]) / max(num(r["loans_disbursed"]), 1) for r in rows}
        small, large = min(tickets, key=tickets.get), max(tickets, key=tickets.get)
        return (
            f"We disbursed {inr(whole)} across {count(loans)} loans {period}. {label(top[0], 'product')} led with "
            f"{inr(top[0]['disbursed'])}, {pct(num(top[0]['disbursed']) / whole)} of the total, and "
            f"{label(top[-1], 'product')} was the smallest at {inr(top[-1]['disbursed'])}. The average ticket ran "
            f"from {inr(tickets[small])} for {small} to {inr(tickets[large])} for {large}."
        )

    return say


def zone_split(metric: str, what: str, period: str) -> Any:
    def say(rows: Rows, memo: dict[str, Any]) -> str:
        top = ranked(rows, metric)
        whole = total(rows, metric)
        return (
            f"{cap(what)} {period} came to {inr(whole)}. {label(top[0], 'zone_name')} was the largest at "
            f"{inr(top[0][metric])} ({pct(num(top[0][metric]) / whole)}), then {label(top[1], 'zone_name')} at "
            f"{inr(top[1][metric])}. {label(top[-1], 'zone_name')} was the smallest at {inr(top[-1][metric])}."
        )

    return say


def bank_success(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "success_rate")
    overall = weighted(rows, "success_rate", "payments")
    gap = (num(order[0]["success_rate"]) - num(order[-1]["success_rate"])) * 100
    return (
        f"Across {count(total(rows, 'payments'))} payments in May 2025 the success rate was {pct(overall, 2)}. "
        f"{label(order[0], 'payer_bank')} was the most reliable at {pct(order[0]['success_rate'], 2)} and "
        f"{label(order[-1], 'payer_bank')} the weakest at {pct(order[-1]['success_rate'], 2)}, a gap of "
        f"{gap:.1f} points. Worth raising with {label(order[-1], 'payer_bank')} at the monthly bank review."
    )


def dispute_types(period: str) -> Any:
    def say(rows: Rows, memo: dict[str, Any]) -> str:
        order = ranked(rows, "disputes")
        n = total(rows, "disputes")
        return (
            f"{count(n)} disputes were raised {period}, for {inr(total(rows, 'disputed'))} in all. "
            f"{label(order[0], 'dispute_type')} was the most common with {count(order[0]['disputes'])} "
            f"({pct(num(order[0]['disputes']) / n)}), followed by {label(order[1], 'dispute_type')} with "
            f"{count(order[1]['disputes'])}."
        )

    return say


def band_approvals(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "approval_rate")
    return (
        f"Of {count(total(rows, 'applications'))} applications from April to June 2025, approval rates rise "
        f"steadily with the bureau band. {label(order[0], 'bureau_band')} is approved {pct(order[0]['approval_rate'])} "
        f"of the time against {pct(order[-1]['approval_rate'])} for {label(order[-1], 'bureau_band')}. The overall "
        f"rate was {pct(weighted(rows, 'approval_rate', 'applications'))}."
    )


def top_cities(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "disbursed")
    names = ", ".join(f"{label(r, 'city')} ({inr(r['disbursed'])})" for r in order[:3])
    return (
        f"The ten biggest cities took {inr(total(rows, 'disbursed'))} of July 2025's disbursals, across "
        f"{count(total(rows, 'loans_disbursed'))} loans. The top three were {names}. "
        f"{label(order[-1], 'city')} closes the top ten at {inr(order[-1]['disbursed'])}."
    )


def zone_efficiency(period: str) -> Any:
    def say(rows: Rows, memo: dict[str, Any]) -> str:
        if len(rows) == 1:
            row = rows[0]
            return (
                f"For EMIs due {period}, {label(row, 'zone_name')} collected {pct(row['collection_efficiency'])} of "
                f"{inr(row['emi_due'])} due. You see your own zones only, so this is the whole of your book."
            )
        order = ranked(rows, "collection_efficiency")
        return (
            f"Collection efficiency for EMIs due {period} was "
            f"{pct(weighted(rows, 'collection_efficiency', 'emi_due'))} "
            f"across {inr(total(rows, 'emi_due'))} due. {label(order[0], 'zone_name')} did best at "
            f"{pct(order[0]['collection_efficiency'])}; {label(order[-1], 'zone_name')} trailed at "
            f"{pct(order[-1]['collection_efficiency'])}."
        )

    return say


def decision_hours(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "avg_tat", high_first=False)
    return (
        f"In August 2025 a decision took {weighted(rows, 'avg_tat', 'applications'):.1f} hours on average across "
        f"{count(total(rows, 'applications'))} applications. {label(order[0], 'product')} was quickest at "
        f"{num(order[0]['avg_tat']):.1f} hours and {label(order[-1], 'product')} slowest at "
        f"{num(order[-1]['avg_tat']):.1f} hours, mostly from manual reviews."
    )


def category_value(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "tpv")
    whole = total(rows, "tpv")
    top = order[0]
    return (
        f"Paylark Pay processed {inr(whole)} across {count(total(rows, 'payments'))} successful and failed payments "
        f"in September 2025. {label(top, 'category')} was the biggest category at {inr(top['tpv'])} "
        f"({pct(num(top['tpv']) / whole)}), then {label(order[1], 'category')} at {inr(order[1]['tpv'])}. "
        f"The chart shows the top ten."
    )


def monthly_pl(first: str, second: str, period: str) -> Any:
    def say(rows: Rows, memo: dict[str, Any]) -> str:
        key = time_key(rows, [first, second])
        best = ranked(rows, second)[0]
        return (
            f"{period}: {first.replace('_', ' ')} of {inr(total(rows, first))} and {second.replace('_', ' ')} of "
            f"{inr(total(rows, second))} over {len(rows)} months. The highest month for {second.replace('_', ' ')} "
            f"was {when(best, key)} at {inr(best[second])}."
        )

    return say


def pl_income_pbt(rows: Rows, memo: dict[str, Any]) -> str:
    key = time_key(rows, ["income", "pbt"])
    best = ranked(rows, "pbt")[0]
    pbt = total(rows, "pbt")
    margin = pbt / max(total(rows, "income"), 1)
    if pbt >= 0:
        close = f"{when(best, key)} was the strongest month, with {loss_or_profit(num(best['pbt']))} before tax."
    else:
        close = (
            f"{when(best, key)} came closest to break-even, with {loss_or_profit(num(best['pbt']))}, as income grows "
            f"with the book while credit costs and opex are still ahead of it."
        )
    return (
        f"From April to October 2025 total income was {inr(total(rows, 'income'))}, with {loss_or_profit(pbt)} "
        f"before tax, {pct(abs(margin))} of income. {close}"
    )


def funding_vs_income(rows: Rows, memo: dict[str, Any]) -> str:
    key = time_key(rows, ["funding_cost", "income"])
    share = total(rows, "funding_cost") / max(total(rows, "income"), 1)
    first, last = rows[0], rows[-1]
    return (
        f"This financial year to October, cost of funds was {inr(total(rows, 'funding_cost'))} against total income "
        f"of {inr(total(rows, 'income'))}, so funding took {pct(share)} of income. Monthly cost of funds moved from "
        f"{inr(first['funding_cost'])} in {when(first, key)} to {inr(last['funding_cost'])} in {when(last, key)}."
    )


def pbt_months(rows: Rows, memo: dict[str, Any]) -> str:
    key = time_key(rows, ["pbt"])
    order = ranked(rows, "pbt")
    best, worst = order[0], order[-1]
    if num(best["pbt"]) < 0:  # a loss every month: say it as the smallest and largest loss
        months = (
            f"{when(best, key)} had the smallest loss at {inr(abs(num(best['pbt'])))} and {when(worst, key)} the "
            f"largest at {inr(abs(num(worst['pbt'])))}"
        )
    else:
        months = (
            f"{when(best, key)} was the best month, with {loss_or_profit(num(best['pbt']))}, and {when(worst, key)} "
            f"the weakest, with {loss_or_profit(num(worst['pbt']))}"
        )
    return (
        f"From April to November 2026 we made {loss_or_profit(total(rows, 'pbt'))} before tax. {months}, when the "
        f"East flood provisions came through."
    )


def par30_split(dim: str, period: str, follow: bool = False) -> Any:
    def say(rows: Rows, memo: dict[str, Any]) -> str:
        order = ranked(rows, "par30_share")
        if follow:  # the follow-up: the overall figure was in the answer before
            return (
                f"By zone, {label(order[0], dim)} was highest at {pct(order[0]['par30_share'], 2)} 30+ DPD at the end "
                f"of {period}, against {pct(weighted(rows, 'par30_share', 'outstanding'), 2)} overall. "
                f"{label(order[-1], dim)} was lowest at {pct(order[-1]['par30_share'], 2)}, and "
                f"{label(order[1], dim)} came second at {pct(order[1]['par30_share'], 2)}."
            )
        return (
            f"At the end of {period}, {pct(weighted(rows, 'par30_share', 'outstanding'), 2)} of the "
            f"{inr(total(rows, 'outstanding'))} book was 30+ DPD. {label(order[0], dim)} was highest at "
            f"{pct(order[0]['par30_share'], 2)} and {label(order[-1], dim)} lowest at "
            f"{pct(order[-1]['par30_share'], 2)}."
        )

    return say


def merchant_tiers(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "merchants")
    whole, live = total(rows, "merchants"), total(rows, "active_merchants")
    return (
        f"{count(whole)} merchants had joined Paylark Pay by mid-December 2025, and {count(live)} of them "
        f"({pct(live / max(whole, 1))}) are active. {label(order[0], 'merchant_tier')} is the largest tier with "
        f"{count(order[0]['merchants'])} merchants."
    )


def against_target(dim: str, period: str) -> Any:
    def say(rows: Rows, memo: dict[str, Any]) -> str:
        order = ranked(rows, "attainment")
        overall = total(rows, "actual") / max(total(rows, "target"), 1)
        if len(rows) == 1:
            row = rows[0]
            return (
                f"{cap(period)}, {label(row, dim)} disbursed {inr(row['actual'])} against a target of "
                f"{inr(row['target'])}, {pct(row['attainment'])} of plan."
            )
        return (
            f"{cap(period)} we disbursed {inr(total(rows, 'actual'))} against a target of "
            f"{inr(total(rows, 'target'))}, {pct(overall)} of plan. {label(order[0], dim)} did best at "
            f"{pct(order[0]['attainment'])} and {label(order[-1], dim)} is furthest behind at "
            f"{pct(order[-1]['attainment'])}."
        )

    return say


def opex_departments(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "variance_total")
    net = total(rows, "variance_total")
    return (
        f"From April to December 2025 we spent {inr(total(rows, 'actual_total'))} against a budget of "
        f"{inr(total(rows, 'budget_total'))}, {'over' if net > 0 else 'under'} by {inr(abs(net))}. "
        f"{label(order[0], 'department')} ran furthest over at {inr(order[0]['variance_total'])}, while "
        f"{label(order[-1], 'department')} came in {inr(abs(num(order[-1]['variance_total'])))} "
        f"{'under' if num(order[-1]['variance_total']) < 0 else 'over'}."
    )


def opex_heads(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "variance_total")
    over = [r for r in order if num(r["variance_total"]) > 0]
    first, net = order[0], total(rows, "variance_total")
    lead = (
        "Every one of the ten cost heads furthest from budget ran over in November 2026."
        if len(over) == len(rows)
        else f"In November 2026, {len(over)} of these {len(rows)} cost heads ran over budget."
    )
    return (
        f"{lead} {label(first, 'cost_head')} was furthest over, by {inr(first['variance_total'])} on "
        f"{inr(first['actual_total'])} spent, then {label(order[1], 'cost_head')} by "
        f"{inr(order[1]['variance_total'])}. "
        f"Together they came in {inr(abs(net))} {'over' if net > 0 else 'under'} budget."
    )


def within_30(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "within_30")
    if num(order[-1]["within_30"]) >= 0.999:  # every type closed in time
        most = ranked(rows, "disputes")[0]
        return (
            f"All {count(total(rows, 'disputes'))} disputes raised from October to December 2025 were resolved within "
            f"30 days, on every type. {label(most, 'dispute_type')} was the biggest group with "
            f"{count(most['disputes'])}, and it closed in time too."
        )
    return (
        f"Of {count(total(rows, 'disputes'))} disputes raised from October to December 2025, "
        f"{pct(weighted(rows, 'within_30', 'disputes'))} were resolved within 30 days. "
        f"{label(order[0], 'dispute_type')} closed fastest ({pct(order[0]['within_30'])} within 30 days) and "
        f"{label(order[-1], 'dispute_type')} slowest ({pct(order[-1]['within_30'])})."
    )


def vintage_quarters(rows: Rows, memo: dict[str, Any]) -> str:
    order = sorted(rows, key=lambda r: str(r.get("vintage_quarter")))
    first, last = order[0], order[-1]
    return (
        f"At six months on book, ever 30+ DPD on personal loans went from {pct(first['ever_30'], 2)} for the "
        f"{label(first, 'vintage_quarter')} vintages to {pct(last['ever_30'], 2)} for "
        f"{label(last, 'vintage_quarter')}. These vintages are all Scorecard v3, so this is the baseline v4 has to "
        f"beat from April."
    )


def scorecards(rows: Rows, memo: dict[str, Any]) -> str:
    by = {label(r, "scorecard"): r for r in rows}
    old, new = by.get("Scorecard v3"), by.get("Scorecard v4")
    if not old or not new:
        return f"Here is ever 30+ DPD by scorecard: {', '.join(f'{k} {pct(v["ever_30"], 2)}' for k, v in by.items())}."
    drop = (num(old["ever_30"]) - num(new["ever_30"])) / max(num(old["ever_30"]), 1e-9)
    return (
        f"At six months on book, personal loans approved on Scorecard v4 reached {pct(new['ever_30'], 2)} ever 30+ "
        f"DPD against {pct(old['ever_30'], 2)} on v3, {pct(drop, 0)} lower. That is on "
        f"{inr(new['vintage_disbursed'])} of v4 disbursals so far, against {inr(old['vintage_disbursed'])} on v3, so "
        f"the v4 read will firm up as more vintages reach six months."
    )


def models_approval(rows: Rows, memo: dict[str, Any]) -> str:
    by = {label(r, "underwriting_model"): r for r in rows}
    old, new = by.get("Scorecard v3"), by.get("Scorecard v4")
    if not old or not new:
        return "Only one scorecard decided applications in this window."
    points = (num(new["approval_rate"]) - num(old["approval_rate"])) * 100
    return (
        f"Since v4 went live on 1 April it has approved {pct(new['approval_rate'])} of "
        f"{count(new['applications'])} applications, against {pct(old['approval_rate'])} on v3 in March. That is "
        f"{abs(points):.1f} points {'lower' if points < 0 else 'higher'}, in line with the stricter cut-offs we "
        f"signed off."
    )


def ptp_teams(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "ptp_kept_rate")
    return (
        f"In April 2026 borrowers kept {pct(weighted(rows, 'ptp_kept_rate', 'promises'))} of "
        f"{count(total(rows, 'promises'))} promises to pay. {label(order[0], 'agent_team')} had the best kept rate "
        f"at {pct(order[0]['ptp_kept_rate'])}, and {label(order[-1], 'agent_team')} the lowest at "
        f"{pct(order[-1]['ptp_kept_rate'])}."
    )


def outage_hours(rows: Rows, memo: dict[str, Any]) -> str:
    failed, payments = total(rows, "failed_payments"), total(rows, "payments")
    window = [r for r in rows if 10 <= num(r.get("hour_of_day")) <= 13]
    peak = ranked(rows, "failed_payments")[0]
    return (
        f"On 14 June 2026, {count(failed)} of {count(payments)} payments failed ({pct(failed / max(payments, 1))}). "
        f"{count(total(window, 'failed_payments'))} of those failures fell between 10:00 and 14:00, the sponsor "
        f"bank's switch outage, with the worst hour at {int(num(peak['hour_of_day'])):02d}:00 "
        f"({count(peak['failed_payments'])} failures). Outside that window the day looked normal."
    )


def outage_banks(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "failed_payments")
    return (
        f"{label(order[0], 'payer_bank')} had the most failures that day ({count(order[0]['failed_payments'])}, "
        f"success rate {pct(order[0]['success_rate'])}), followed by {label(order[1], 'payer_bank')} with "
        f"{count(order[1]['failed_payments'])}. Every bank dipped, which points at our side of the switch rather "
        f"than any one issuer."
    )


def east_weeks(rows: Rows, memo: dict[str, Any]) -> str:
    key = time_key(rows, ["collection_efficiency", "emi_due"])
    first, last = rows[0], rows[-1]
    low = ranked(rows, "collection_efficiency", high_first=False)[0]
    return (
        f"Before the floods, the East collected {pct(first['collection_efficiency'])} of EMIs due in the week of "
        f"{week_of(first, key)}. The low point was {pct(low['collection_efficiency'])} in the week of "
        f"{week_of(low, key)}, as the floods shut branches and NACH debits bounced, and by the week of "
        f"{week_of(last, key)} it was back at {pct(last['collection_efficiency'])}. The chart has every week since "
        f"June."
    )


def dispute_cities(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "disputes")
    names = ", ".join(f"{label(r, 'city')} ({count(r['disputes'])})" for r in order[:3])
    memo["cities"] = rows
    return (
        f"In the four weeks to 13 September, the top ten cities raised {count(total(rows, 'disputes'))} disputes "
        f"worth {inr(total(rows, 'disputed'))}. The most came from {names}. That concentration is unusual for us; "
        f"most months the top city has well under a fifth of disputes."
    )


def ring_share(rows: Rows, memo: dict[str, Any]) -> str:
    flagged = [r for r in rows if str(r.get("is_fraud_ring")).lower() in ("true", "1", "yes")]
    n = total(rows, "disputes")
    if not flagged:
        return f"None of the {count(n)} disputes in that window are flagged as the fraud ring yet."
    ring = flagged[0]
    return (
        f"{count(ring['disputes'])} of the {count(n)} disputes in that window ({pct(num(ring['disputes']) / n)}) "
        f"are flagged as the fraud ring, worth {inr(ring['disputed'])}. The rest look like our usual mix."
    )


def fraud_rules(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "saved")
    return (
        f"The top ten fraud rules have saved {inr(total(rows, 'saved'))} across {count(total(rows, 'rule_hits'))} "
        f"hits. {label(order[0], 'rule_name')} leads at {inr(order[0]['saved'])}, then "
        f"{label(order[1], 'rule_name')} at {inr(order[1]['saved'])}."
    )


def october(year: str) -> Any:
    def say(rows: Rows, memo: dict[str, Any]) -> str:
        whole = total(rows, "disbursed")
        before = memo.get("october")
        memo["october"] = rows
        if before is None:
            top = ranked(rows, "disbursed")[0]
            bnpl = next((r for r in rows if r.get("product") == "BNPL"), None)
            extra = f" BNPL added {inr(bnpl['disbursed'])} in the festive month." if bnpl else ""
            return (
                f"In October {year} we disbursed {inr(whole)} across {count(total(rows, 'loans_disbursed'))} loans. "
                f"{label(top, 'product')} was the largest at {inr(top['disbursed'])} "
                f"({pct(num(top['disbursed']) / whole)}).{extra}"
            )
        then, now = whole, total(before, "disbursed")
        change = now / max(then, 1) - 1
        bnpl_now = next((num(r["disbursed"]) for r in before if r.get("product") == "BNPL"), 0)
        bnpl_then = next((num(r["disbursed"]) for r in rows if r.get("product") == "BNPL"), 0)
        why = " as Scorecard v4's tighter cut-offs approve fewer applications" if change < 0 else ""
        return (
            f"October {year} disbursals were {inr(then)}, so October 2026 at {inr(now)} is "
            f"{pct(abs(change))} {'lower' if change < 0 else 'higher'} year on year{why}. BNPL moved from "
            f"{inr(bnpl_then)} to {inr(bnpl_now)} over the same festive month."
        )

    return say


def partner_status(rows: Rows, memo: dict[str, Any]) -> str:
    order = ranked(rows, "partners")
    live = next((r for r in rows if str(r.get("status")).lower() == "active"), order[0])
    return (
        f"We have {count(total(rows, 'partners'))} BNPL partner shops with monthly sales targets of "
        f"{inr(total(rows, 'gmv_target'))} in all. {count(live['partners'])} are {label(live, 'status').lower()}, "
        f"carrying {inr(live['gmv_target'])} of that target."
    )


def merchants_by_month(rows: Rows, memo: dict[str, Any]) -> str:
    key = time_key(rows, ["merchants"])
    best = ranked(rows, "merchants")[0]
    return (
        f"{count(total(rows, 'merchants'))} merchants joined Paylark Pay in 2026 so far, about "
        f"{count(total(rows, 'merchants') / max(len(rows), 1))} a month. The busiest month was {when(best, key)} "
        f"with {count(best['merchants'])} new merchants."
    )


BOARD_ANSWER = (
    "I've prepared the board **Collections against target by zone**: collection efficiency by zone and each "
    "zone's target efficiency from the Collections targets dataset, with a Financial year filter. Nothing is added "
    "yet: it waits for your approval, and it starts as a draft once you approve."
)

# Each ask: when (India time), who, conversation key, the question, and the plan: dataset, metrics, dimensions,
# filters, time, sort, limit, chart (type, x, [y]) and the answer. "share" shares the conversation afterwards;
# "board" builds a board instead of querying (with "approve" minutes later).
FY26 = {"start": "2026-04-01", "end": "2026-11-30"}
ASKS: list[dict[str, Any]] = [
    dict(at="2025-05-14 11:20", who="Varun Bhatia", chat="v1", ds="Loan book",
         q="How much did we disburse by product from January to April 2025?",
         metrics=["disbursed", "loans_disbursed"], dims=["product"],
         time={"column": "disbursed_on", "range": {"start": "2025-01-01", "end": "2025-04-30"}},
         sort=("disbursed", "desc"), chart=("bar", "product", ["disbursed"]),
         say=by_product_disbursed("between January and April 2025")),
    dict(at="2025-05-14 11:27", who="Varun Bhatia", chat="v1", ds="Loan book",
         q="And by zone, for personal loans only?",
         metrics=["disbursed"], dims=["zone_name"], filters=[("product", "=", "Personal loan")],
         time={"column": "disbursed_on", "range": {"start": "2025-01-01", "end": "2025-04-30"}},
         sort=("disbursed", "desc"), say=zone_split("disbursed", "personal loan disbursals", "from January to April")),
    dict(at="2025-06-11 15:05", who="Nikhil Fernandes", chat="n1", ds="UPI payments",
         q="What was our UPI success rate by payer bank in May 2025?",
         metrics=["success_rate", "payments"], dims=["payer_bank"],
         time={"column": "txn_date", "range": {"start": "2025-05-01", "end": "2025-05-31"}},
         sort=("success_rate", "asc"), say=bank_success),
    dict(at="2025-07-09 10:40", who="Ayesha Khan", chat="a1", ds="Disputes and chargebacks",
         q="How many disputes were raised in June 2025, and of what type?",
         metrics=["disputes", "disputed"], dims=["dispute_type"],
         time={"column": "raised_on", "range": {"start": "2025-06-01", "end": "2025-06-30"}},
         sort=("disputes", "desc"), say=dispute_types("in June 2025")),
    dict(at="2025-07-22 12:15", who="Rhea Dsouza", chat="r1", ds="Loan applications",
         q="Approval rate by bureau band for applications from April to June 2025, as a chart",
         metrics=["approval_rate", "applications"], dims=["bureau_band"],
         time={"column": "applied_on", "range": {"start": "2025-04-01", "end": "2025-06-30"}},
         sort=("bureau_band", "asc"), chart=("bar", "bureau_band", ["approval_rate"]), say=band_approvals),
    dict(at="2025-08-19 16:30", who="Kabir Malhotra", chat="k1", ds="Loan book",
         q="Top 10 cities by amount disbursed in July 2025",
         metrics=["disbursed", "loans_disbursed"], dims=["city"],
         time={"column": "disbursed_on", "range": {"start": "2025-07-01", "end": "2025-07-31"}},
         sort=("disbursed", "desc"), limit=10, chart=("bar", "city", ["disbursed"]), say=top_cities),
    # Debjani's role opens boards, not the datasets behind them, so Ask AI can't read EMI collections for her
    # ("refused": the board to point her to). Omkar answers the same question that afternoon.
    dict(at="2025-08-26 11:00", who="Debjani Ghosh", chat="d1", ds="EMI collections", refused="Collections",
         q="Collection efficiency by zone for EMIs due in July 2025",
         metrics=["collection_efficiency", "emi_due"], dims=["zone_name"],
         time={"column": "due_date", "range": {"start": "2025-07-01", "end": "2025-07-31"}},
         say=zone_efficiency("in July 2025")),
    dict(at="2025-08-26 15:40", who="Omkar Deshpande", chat="o1", ds="EMI collections",
         q="What was collection efficiency by zone for EMIs due in July 2025?",
         metrics=["collection_efficiency", "emi_due"], dims=["zone_name"],
         time={"column": "due_date", "range": {"start": "2025-07-01", "end": "2025-07-31"}},
         say=zone_efficiency("in July 2025")),
    dict(at="2025-09-15 17:10", who="Prakash Hegde", chat="p1", ds="Loan applications",
         q="Average hours to a decision by product in August 2025",
         metrics=["avg_tat", "applications"], dims=["product"],
         time={"column": "applied_on", "range": {"start": "2025-08-01", "end": "2025-08-31"}}, say=decision_hours),
    dict(at="2025-10-07 10:20", who="Kabir Malhotra", chat="k2", ds="UPI payments",
         q="Chart of payments value by merchant category for September 2025",
         metrics=["tpv", "payments"], dims=["category"],
         time={"column": "txn_date", "range": {"start": "2025-09-01", "end": "2025-09-30"}},
         sort=("tpv", "desc"), limit=10, chart=("bar", "category", ["tpv"]), say=category_value),
    dict(at="2025-10-28 14:45", who="Zoya Sheikh", chat="z1", ds="Loan book",
         q="BNPL disbursals by zone so far this festive season, 1 to 27 October 2025",
         metrics=["disbursed", "loans_disbursed"], dims=["zone_name"], filters=[("product", "=", "BNPL")],
         time={"column": "disbursed_on", "range": {"start": "2025-10-01", "end": "2025-10-27"}},
         sort=("disbursed", "desc"), say=zone_split("disbursed", "BNPL disbursals", "from 1 to 27 October")),
    dict(at="2025-11-24 12:30", who="Mohit Khanna", chat="m1", ds="Profit and loss",
         q="Total income and profit before tax by month for FY 2025-26 so far, as a chart",
         metrics=["income", "pbt"], time={"column": "month", "grain": "month",
                                         "range": {"start": "2025-04-01", "end": "2025-10-31"}},
         chart=("line", None, ["income", "pbt"]), say=pl_income_pbt),
    dict(at="2025-12-03 11:15", who="Nandita Sen", chat="nd1", ds="Loan book by DPD bucket",
         q="30+ DPD share by product at the end of November 2025",
         metrics=["par30_share", "outstanding"], dims=["product"],
         time={"column": "snapshot_month", "range": {"start": "2025-11-01", "end": "2025-11-30"}},
         say=par30_split("product", "November 2025")),
    dict(at="2025-12-03 11:22", who="Nandita Sen", chat="nd1", ds="Loan book by DPD bucket",
         q="Same for each zone, please",
         metrics=["par30_share", "outstanding"], dims=["zone_name"],
         time={"column": "snapshot_month", "range": {"start": "2025-11-01", "end": "2025-11-30"}},
         say=par30_split("zone_name", "November 2025", follow=True)),
    dict(at="2025-12-15 16:00", who="Raghav Menon", chat="rg1", ds="Merchants",
         q="How many merchants do we have on Paylark Pay, by tier?",
         metrics=["merchants", "active_merchants"], dims=["merchant_tier"],
         time={"column": "onboarded_on", "range": {"start": "2024-01-01", "end": "2025-12-15"}}, say=merchant_tiers),
    dict(at="2026-01-12 10:35", who="Kabir Malhotra", chat="k3", ds="Disbursal targets",
         q="Disbursed against target by zone, April to December 2025, as a chart",
         metrics=["actual", "target", "attainment"], dims=["zone_name"],
         time={"column": "month", "range": {"start": "2025-04-01", "end": "2025-12-31"}},
         chart=("bar", "zone_name", ["actual", "target"]), say=against_target("zone_name", "from April to December")),
    dict(at="2026-01-28 15:20", who="Deepa Venkatesh", chat="dp1", ds="Opex budget vs actual",
         q="Opex budget against actual by department, April to December 2025",
         metrics=["budget_total", "actual_total", "variance_total"], dims=["department"],
         time={"column": "month", "range": {"start": "2025-04-01", "end": "2025-12-31"}},
         sort=("variance_total", "desc"), say=opex_departments),
    dict(at="2026-02-18 11:40", who="Lalitha Srinivasan", chat="l1", ds="Disputes and chargebacks",
         q="What share of disputes raised from October to December 2025 were resolved within 30 days, by type?",
         metrics=["within_30", "disputes"], dims=["dispute_type"],
         time={"column": "raised_on", "range": {"start": "2025-10-01", "end": "2025-12-31"}}, say=within_30),
    dict(at="2026-03-04 17:05", who="Varun Bhatia", chat="v2", ds="Vintage curves",
         q="Ever 30+ DPD at six months on book for personal loans, by vintage quarter, as a chart",
         metrics=["ever_30", "vintage_disbursed"], dims=["vintage_quarter"],
         filters=[("product", "=", "Personal loan"), ("months_on_book", "=", 6)],
         time={"column": "vintage_month", "range": {"start": "2025-01-01", "end": "2025-09-30"}},
         sort=("vintage_quarter", "asc"), chart=("bar", "vintage_quarter", ["ever_30"]), say=vintage_quarters),
    dict(at="2026-03-26 19:20", who="Kabir Malhotra", chat="k4", ds="Disbursal targets",
         q="How are we doing on disbursal targets by product this financial year, April to February?",
         metrics=["actual", "target", "attainment"], dims=["product"],
         time={"column": "month", "range": {"start": "2025-04-01", "end": "2026-02-28"}},
         say=against_target("product", "from April to February")),
    dict(at="2026-04-14 10:10", who="Ishita Chawla", chat="i1", ds="Loan applications",
         q="Approval rate on Scorecard v4 since 1 April compared with v3 in March",
         metrics=["approval_rate", "applications"], dims=["underwriting_model"],
         time={"column": "applied_on", "range": {"start": "2026-03-01", "end": "2026-04-13"}}, say=models_approval),
    dict(at="2026-05-06 12:00", who="Zoya Sheikh", chat="z2", ds="Collections actions",
         q="Promises to pay kept, by agent team, in April 2026",
         metrics=["ptp_kept_rate", "promises"], dims=["agent_team"],
         time={"column": "action_date", "range": {"start": "2026-04-01", "end": "2026-04-30"}},
         sort=("ptp_kept_rate", "desc"), say=ptp_teams),
    dict(at="2026-06-15 09:50", who="Nikhil Fernandes", chat="n2", ds="UPI payments",
         q="Chart of failed payments by hour on 14 June 2026",
         metrics=["failed_payments", "payments"], dims=["hour_of_day"],
         time={"column": "txn_date", "range": {"start": "2026-06-14", "end": "2026-06-14"}},
         sort=("hour_of_day", "asc"), limit=24, chart=("bar", "hour_of_day", ["failed_payments"]), say=outage_hours),
    dict(at="2026-06-15 09:58", who="Nikhil Fernandes", chat="n2", ds="UPI payments",
         q="Which banks were hit hardest that day?",
         metrics=["failed_payments", "success_rate"], dims=["payer_bank"],
         time={"column": "txn_date", "range": {"start": "2026-06-14", "end": "2026-06-14"}},
         sort=("failed_payments", "desc"), say=outage_banks),
    dict(at="2026-07-20 11:25", who="Kabir Malhotra", chat="k5", ds="EMI collections",
         q="Weekly collection efficiency in the East since the floods began, as a chart",
         metrics=["collection_efficiency", "emi_due"], filters=[("zone_name", "=", "East")],
         time={"column": "due_date", "grain": "week", "range": {"start": "2026-06-01", "end": "2026-07-19"}},
         chart=("line", None, ["collection_efficiency"]), say=east_weeks),
    dict(at="2026-08-12 18:00", who="Nandita Sen", chat="nd2", ds="Loan book by DPD bucket", share=True,
         q="30+ DPD share by zone at the end of July 2026, with a chart",
         metrics=["par30_share", "outstanding"], dims=["zone_name"],
         time={"column": "snapshot_month", "range": {"start": "2026-07-01", "end": "2026-07-31"}},
         chart=("bar", "zone_name", ["par30_share"]), say=par30_split("zone_name", "July 2026")),
    dict(at="2026-09-14 10:15", who="Ayesha Khan", chat="a2", ds="Disputes and chargebacks",
         q="Disputes raised by city in the last four weeks, as a chart",
         metrics=["disputes", "disputed"], dims=["city"],
         time={"column": "raised_on", "range": {"start": "2026-08-17", "end": "2026-09-13"}},
         sort=("disputes", "desc"), limit=10, chart=("bar", "city", ["disputes"]), say=dispute_cities),
    dict(at="2026-09-14 10:22", who="Ayesha Khan", chat="a2", ds="Disputes and chargebacks",
         q="How many of those came from the fraud ring?",
         metrics=["disputes", "disputed"], dims=["is_fraud_ring"],
         time={"column": "raised_on", "range": {"start": "2026-08-17", "end": "2026-09-13"}}, say=ring_share),
    dict(at="2026-09-25 15:30", who="Kabir Malhotra", chat="k6", ds="Fraud rules", share=True,
         q="Fraud rules by money saved and hits, as a chart",
         metrics=["saved", "rule_hits"], dims=["rule_name"], sort=("saved", "desc"), limit=10,
         chart=("bar", "rule_name", ["saved"]), say=fraud_rules),
    dict(at="2026-11-10 14:20", who="Raghav Menon", chat="rg2", ds="Loan book",
         q="Disbursed by product in October 2026",
         metrics=["disbursed", "loans_disbursed"], dims=["product"],
         time={"column": "disbursed_on", "range": {"start": "2026-10-01", "end": "2026-10-31"}},
         sort=("disbursed", "desc"), say=october("2026")),
    dict(at="2026-11-10 14:26", who="Raghav Menon", chat="rg2", ds="Loan book",
         q="And in October 2025?",
         metrics=["disbursed", "loans_disbursed"], dims=["product"],
         time={"column": "disbursed_on", "range": {"start": "2025-10-01", "end": "2025-10-31"}},
         sort=("disbursed", "desc"), say=october("2025")),
    dict(at="2026-11-24 12:40", who="Mohit Khanna", chat="m2", ds="Profit and loss",
         q="Cost of funds and total income by month this financial year, as a chart",
         metrics=["funding_cost", "income"], time={"column": "month", "grain": "month",
                                                  "range": {"start": "2026-04-01", "end": "2026-10-31"}},
         chart=("line", None, ["funding_cost", "income"]), say=funding_vs_income),
    dict(at="2026-12-02 10:05", who="Kabir Malhotra", chat="k7", ds="BNPL partner shops",
         q="BNPL partner shops by status, with their monthly sales targets",
         metrics=["partners", "gmv_target"], dims=["status"], say=partner_status),
    dict(at="2026-12-09 16:15", who="Zoya Sheikh", chat="z3", ds="Collections targets", approve=7,
         q="Can you build a board with collection efficiency against target by zone for this financial year?",
         board={"name": "Collections against target by zone",
                "tiles": [("Collection efficiency by zone", "actual_eff"),
                          ("Target efficiency by zone", "target_eff")]},
         say=lambda rows, memo: BOARD_ANSWER),
    dict(at="2026-12-16 11:30", who="Varun Bhatia", chat="v3", ds="Vintage curves", share=True,
         q="Ever 30+ DPD at six months on book for personal loans: Scorecard v4 against v3",
         metrics=["ever_30", "vintage_disbursed"], dims=["scorecard"],
         filters=[("product", "=", "Personal loan"), ("months_on_book", "=", 6)], say=scorecards),
    dict(at="2026-12-18 17:45", who="Kabir Malhotra", chat="k8", ds="Profit and loss",
         q="Profit before tax by month this financial year, April to November, as a chart",
         metrics=["pbt"], time={"column": "month", "grain": "month", "range": FY26},
         chart=("bar", None, ["pbt"]), say=pbt_months),
    dict(at="2026-12-21 10:20", who="Amrita Saxena", chat="am1", ds="Disbursal targets",
         refused="Lending portfolio overview",
         q="Disbursed against target for my zone this financial year, by product",
         metrics=["actual", "target", "attainment"], dims=["product"],
         time={"column": "month", "range": FY26}, say=against_target("product", "this financial year to November")),
    dict(at="2026-12-21 16:30", who="Mohit Khanna", chat="m3", ds="Disbursal targets",
         q="North zone: disbursed against target this financial year, by product",
         metrics=["actual", "target", "attainment"], dims=["product"], filters=[("zone_name", "=", "North")],
         time={"column": "month", "range": FY26},
         say=against_target("product", "in the North zone this financial year to November,")),
    dict(at="2026-12-23 15:10", who="Kabir Malhotra", chat="k9", ds="Merchants",
         q="Merchants onboarded by month in 2026, as a chart",
         metrics=["merchants"], time={"column": "onboarded_on", "grain": "month",
                                      "range": {"start": "2026-01-01", "end": "2026-12-23"}},
         chart=("line", None, ["merchants"]), say=merchants_by_month),
    dict(at="2026-12-24 12:05", who="Deepa Venkatesh", chat="dp2", ds="Opex budget vs actual",
         q="Opex over or under budget by cost head for November 2026",
         metrics=["variance_total", "actual_total"], dims=["cost_head"],
         time={"column": "month", "range": {"start": "2026-11-01", "end": "2026-11-30"}},
         sort=("variance_total", "desc"), limit=10, say=opex_heads),
]  # fmt: skip
