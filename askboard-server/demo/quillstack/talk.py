"""Everything the Quillstack team wrote in Team chat and board comments, 13 January 2025 to 25 December 2026.

history.py writes these through Askboard's own chat functions with the clock set to each message's time, so every
message, mention notification and daily chat counter is dated as if it was written then.

Two kinds of message:
- Story beats, written by hand: the workspace starting, people joining, the March rushes, the SEA launch, Auto-
  reminders 2.0, the April 2026 price change, the 19 August 2026 billing outage war room, the Q4 churn task force
  and the December board meeting.
- The everyday rhythm, made from the month-by-month facts (facts.py): Monday forecast calls, deal wins, month-end
  closes, churn and expansion notes, support huddles, product numbers, holidays.
Every figure people quote comes from facts.json, so chat agrees with the boards. A fixed seed keeps it repeatable.

Times are Asia/Kolkata wall clock. Authors are first names (every first name in the team is different). "@Neeraj"
becomes a mention, "@all" the whole channel. A card is (board, chart on it, board filters).
"BOT" lines are Askboard's own posts in #support: the open-tickets alert and the huddle digest (the text says which).
"""

from __future__ import annotations

import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

FACTS = Path("/tmp/quillstack/facts.json")
SEED = 202643
END = date(2026, 12, 25)

Card = tuple[str, str, dict[str, Any]]
Line = tuple[str, str, str, str, Card | None]  # (when "YYYY-MM-DD HH:MM", conversation, author, text, card)

SAAS, PIPE, HEALTH, PRODUCT = (
    "SaaS metrics",
    "Sales pipeline and forecast",
    "Customer health",
    "Product usage and adoption",
)
SUPPORT, MARKETING, FINANCE, DECK = "Support desk", "Marketing funnel", "Finance and billing", "Board meeting deck"
ALERT_BOT, DIGEST_BOT = "Open tickets above 60", "Support numbers for the morning huddle"

# Channels: name -> (made by, made at, topic, private, members by first name; None = everyone).
CHANNELS: dict[str, tuple[str, str, str, bool, list[str] | None]] = {
    "general": ("Sana", "2025-01-13 09:45", "Company-wide news and questions about Askboard.", False, None),
    "revops-data": ("Neeraj", "2025-01-14 11:00", "Sources, datasets, boards and access rules. Ask here before "
                    "building a new dataset.", False, ["Sana", "Neeraj", "Aisha", "Pooja", "Abhay", "Vivek"]),
    "leadership": ("Sana", "2025-02-03 11:30", "Founders and function heads. Board prep, pricing, hiring.", True,
                   ["Sana", "Aditya", "Nandita", "Harshvardhan"]),
    "finance-billing": ("Pooja", "2025-02-10 15:00", "Billing runs, collections, failed payments and month-end "
                        "close.", False, ["Pooja", "Abhay", "Nandita", "Sana", "Neeraj", "Jaya"]),
    "sales": ("Rohan", "2025-03-05 11:00", "Pipeline, forecast and deal desk for all four territories.", False,
              ["Rohan", "Shalini", "Farhan", "Kunal", "Priyanka", "Varun", "Harshvardhan", "Aisha", "Sana"]),
    "customer-success": ("Sana", "2025-04-07 10:30", "Renewals, health scores and accounts at risk.", False,
                         ["Tanuja", "Mohit", "Jaya", "Neeraj", "Vivek", "Sana"]),
    "support": ("Jaya", "2025-04-21 09:50", "The support desk: queues, CSAT and anything customers are shouting "
                "about.", False, ["Jaya", "Karthik", "Tanuja", "Mohit", "Neeraj", "Vivek", "Abhay"]),
    "product-growth": ("Vivek", "2025-07-14 12:30", "Feature adoption, Auto-reminders 2.0 and the growth "
                       "experiments.", False, ["Vivek", "Ishita", "Aditya", "Neeraj", "Aisha", "Tanuja", "Sana"]),
    "incident-billing-0819": ("Neeraj", "2026-08-19 07:20", "War room: card and UPI charges failing since the "
                              "06:00 run on 19 August.", False,
                              ["Neeraj", "Sana", "Pooja", "Abhay", "Jaya", "Vivek", "Nandita", "Tanuja", "Mohit"]),
    "churn-taskforce": ("Sana", "2026-10-05 09:55", "Q4 project: every Growth and Scale account on Auto-reminders "
                        "2.0, and churn under 1.5% a month by March.", False,
                        ["Sana", "Tanuja", "Mohit", "Vivek", "Neeraj", "Aisha", "Jaya", "Abhay"]),
}  # fmt: skip

# Direct messages and groups: key -> the people (the first one opens it).
DMS: dict[str, list[str]] = {
    "dm-sana-neeraj": ["Sana", "Neeraj"],
    "dm-sana-aditya": ["Aditya", "Sana"],
    "dm-sana-aisha": ["Sana", "Aisha"],
    "dm-sana-nandita": ["Nandita", "Sana"],
    "dm-sana-tanuja": ["Tanuja", "Sana"],
    "dm-sana-vivek": ["Vivek", "Sana"],
    "dm-rohan-kunal": ["Rohan", "Kunal"],
    "dm-rohan-varun": ["Rohan", "Varun"],
    "dm-pooja-abhay": ["Pooja", "Abhay"],
    "dm-pooja-nandita": ["Nandita", "Pooja"],
    "dm-tanuja-mohit": ["Mohit", "Tanuja"],
    "dm-jaya-karthik": ["Jaya", "Karthik"],
    "dm-aisha-ishita": ["Ishita", "Aisha"],
    "dm-shalini-priyanka": ["Shalini", "Priyanka"],
    "dm-vivek-tanuja": ["Vivek", "Tanuja"],
    "group-board-pack": ["Nandita", "Sana", "Pooja"],
    "group-sales-managers": ["Harshvardhan", "Rohan", "Shalini", "Farhan"],
    "group-adoption-study": ["Vivek", "Aisha", "Neeraj"],
}

# Office closed: no chat except the odd greeting the day before.
HOLIDAYS = {
    date(2025, 1, 26), date(2025, 3, 14), date(2025, 4, 18), date(2025, 8, 15), date(2025, 8, 27), date(2025, 10, 2),
    date(2025, 10, 20), date(2025, 10, 21), date(2025, 12, 25), date(2026, 1, 26), date(2026, 3, 4),
    date(2026, 4, 3), date(2026, 8, 15), date(2026, 9, 14), date(2026, 10, 2), date(2026, 11, 9), date(2026, 11, 10),
    date(2026, 12, 25),
}  # fmt: skip

# When each person joined and (for two of them) stopped: nobody writes before joining or after leaving.
JOINED = {
    "Sana": "2025-01-13", "Neeraj": "2025-01-14", "Aisha": "2025-01-20", "Nandita": "2025-01-27",
    "Aditya": "2025-02-03", "Pooja": "2025-02-10", "Harshvardhan": "2025-03-03", "Rohan": "2025-03-05",
    "Shalini": "2025-03-05", "Kunal": "2025-03-10", "Varun": "2025-03-10", "Tanuja": "2025-04-07",
    "Jaya": "2025-04-21", "Karthik": "2025-04-21", "Mohit": "2025-06-02", "Farhan": "2025-06-02",
    "Vivek": "2025-07-14", "Ishita": "2025-09-01", "Abhay": "2026-01-12", "Priyanka": "2026-02-09",
}  # fmt: skip
LEFT = {"Varun": "2026-06-12", "Karthik": "2026-06-30"}

# Board -> the day it was made (cards only after it).
BOARD_MADE = {
    SAAS: "2025-01-24", FINANCE: "2025-02-12", PIPE: "2025-03-06", HEALTH: "2025-04-09", SUPPORT: "2025-04-23",
    DECK: "2025-06-10", PRODUCT: "2025-07-21", MARKETING: "2025-09-08",
}  # fmt: skip

# Territory -> who announces its wins (India North's manager isn't on Askboard; the VP covers it).
TERRITORY_LEAD = {"India West": "Rohan", "India South": "Shalini", "SEA": "Farhan", "India North": "Harshvardhan"}
USERS_BY_FULL = {
    "Kunal Saxena": "Kunal", "Priyanka Hegde": "Priyanka", "Tanuja Rao": "Tanuja", "Mohit Chhabra": "Mohit",
}  # fmt: skip


def card(board: str, chart: str, **filters: Any) -> Card:
    return (board, chart, filters)


def money(value: float) -> str:
    """$1.23M, $456k or $789, the way people write it."""
    if value >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if value >= 10_000:
        return f"${value / 1000:.0f}k"
    if value >= 1000:
        return f"${value / 1000:.1f}k"
    return f"${value:,.0f}"


def mname(month: str) -> str:
    return datetime.strptime(month + "-01", "%Y-%m-%d").strftime("%B")


def workday(day: date) -> bool:
    return day.weekday() < 5 and day not in HOLIDAYS


def next_workday(day: date) -> date:
    while not workday(day):
        day += timedelta(days=1)
    return day


def first_workday(month: str, offset: int = 0) -> date:
    day = next_workday(date.fromisoformat(month + "-01"))
    for _ in range(offset):
        day = next_workday(day + timedelta(days=1))
    return day


def months_between(start: str, end: str) -> list[str]:
    out, year, month = [], int(start[:4]), int(start[5:7])
    while f"{year:04d}-{month:02d}" <= end:
        out.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def active(who: str, day: date) -> bool:
    """Whether the person can write that day: joined, and not yet left."""
    if who == "BOT":
        return True
    if day < date.fromisoformat(JOINED[who]):
        return False
    return not (who in LEFT and day > date.fromisoformat(LEFT[who]))


class Script:
    """Collects lines; `at` turns a day and an hour into a stamp a little after that hour."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.lines: list[Line] = []

    def add(self, when: str, conversation: str, who: str, text: str, chart: Card | None = None) -> None:
        self.lines.append((when, conversation, who, text, chart))

    def at(self, day: date, hour: int, spread: int = 50) -> str:
        minute = self.rng.randint(0, spread)
        return (datetime(day.year, day.month, day.day, hour) + timedelta(minutes=minute)).strftime("%Y-%m-%d %H:%M")

    def thread(
        self, conversation: str, day: date, hour: int, turns: list[tuple], gap: tuple[int, int] = (2, 14)
    ) -> None:
        """A short exchange: each turn a few minutes after the last. A turn is (who, text) or (who, text, card)."""
        moment = datetime.strptime(self.at(day, hour), "%Y-%m-%d %H:%M")
        for turn in turns:
            who, text = turn[0], turn[1]
            chart = turn[2] if len(turn) > 2 else None
            if active(who, moment.date()):
                self.add(moment.strftime("%Y-%m-%d %H:%M"), conversation, who, text, chart)
            moment += timedelta(minutes=self.rng.randint(*gap))


# From here to the end the file is the chat itself, one message per call, laid out to read like a transcript.
# The formatter would split every call over five lines, so it is left as written (ruff check still applies).
# fmt: off

# --- Story beats ----------------------------------------------------------------------------------------------------


def story(s: Script) -> None:
    a = s.add
    # January 2025: Sana starts the workspace and connects billing.
    a("2025-01-13 10:05", "general", "Sana", "Hello! We're trying Askboard for our numbers this quarter. I've "
      "connected the billing database today. I'll add people as each team's boards are ready.")
    a("2025-01-14 11:05", "revops-data", "Neeraj", "Channel for the data side: sources, datasets, boards, access "
      "rules. The CRM is next.")
    a("2025-01-14 11:20", "revops-data", "Sana", "Thanks @Neeraj. Let's agree on names before we build: datasets in "
      "plain words, columns in snake_case, and every column gets a label.")
    a("2025-01-15 16:40", "revops-data", "Neeraj", "CRM MySQL is connected: opportunities, leads, activities and "
      "quotas. Read-only login, same as billing.")
    a("2025-01-20 10:40", "general", "Sana", "Welcome @Aisha! Aisha joins RevOps as our revenue data analyst.")
    a("2025-01-20 10:52", "general", "Aisha", "Thank you! Happy to finally have one place for the numbers.")
    a("2025-01-22 15:30", "revops-data", "Neeraj", "Product usage (the Mongo one) now copies into Askboard once a "
      "day. The first copy took about ten minutes.")
    a("2025-01-24 17:10", "revops-data", "Sana", "First board is up: SaaS metrics. @Neeraj @Aisha have a look before "
      "I show it to Nandita.", card(SAAS, "ARR, month by month"))
    a("2025-01-24 17:25", "revops-data", "Aisha", "ARR for December 2024 matches finance's close. 👍")
    a("2025-01-27 11:30", "general", "Sana", "Welcome @Nandita, our CFO. The SaaS metrics board is the one to start "
      "with.")
    a("2025-01-27 11:41", "general", "Nandita", "Thanks Sana. If this replaces the Monday spreadsheet I'll be "
      "very happy.")
    a("2025-02-03 11:15", "general", "Sana", "Welcome @Aditya! Our CEO is on Askboard now, so please keep the "
      "numbers tidy :)")
    a("2025-02-03 11:28", "general", "Aditya", "Hello all. Very nice to see ARR without asking anyone for it.")
    a("2025-02-03 11:35", "leadership", "Sana", "Private channel for the founders and function heads: board prep, "
      "pricing, hiring.")
    a("2025-02-03 11:48", "leadership", "Aditya", "Good. First ask: churn by plan every month, not every quarter.")
    a("2025-02-04 10:20", "leadership", "Sana", "Done, it's on SaaS metrics: logo churn month by month, and you can "
      "filter by plan.", card(SAAS, "Logo churn rate, month by month"))
    a("2025-02-10 15:05", "finance-billing", "Pooja", "Finance channel: billing runs, collections, failed payments and "
      "month-end close.")
    a("2025-02-10 15:20", "general", "Sana", "Welcome @Pooja, our finance controller.")
    a("2025-02-12 17:30", "finance-billing", "Pooja", "Finance and billing board is live: billed against collected "
      "and what is outstanding.", card(FINANCE, "Billed and collected"))
    a("2025-02-12 17:42", "finance-billing", "Nandita", "Lovely. Can the collections list come to me every morning?")
    a("2025-02-12 17:50", "finance-billing", "Pooja", "I'll set up a digest. One less spreadsheet.")
    # March 2025: sales arrive, financial-year-end rush.
    a("2025-03-03 10:05", "general", "Sana", "Welcome @Harshvardhan, VP Sales! The sales team joins this week.")
    a("2025-03-03 10:16", "general", "Harshvardhan", "Hello everyone. Please go easy on my team when they arrive :)")
    a("2025-03-03 10:30", "leadership", "Sana", "@Harshvardhan added you here too.")
    a("2025-03-05 11:05", "sales", "Rohan", "Made this channel for all four territories: pipeline, forecast and deal "
      "desk. Keep deal gossip to DMs please :)")
    a("2025-03-05 11:20", "sales", "Shalini", "Thanks Rohan. Is India North joining? Amandeep isn't on Askboard.")
    a("2025-03-05 11:26", "sales", "Harshvardhan", "Amandeep prefers the PDF on Mondays. I'll cover North here.")
    a("2025-03-06 16:30", "sales", "Aisha", "The pipeline board is live. Each of you sees your own territory, "
      "@Harshvardhan sees all of them.", card(PIPE, "Open pipeline by stage"))
    a("2025-03-10 11:30", "general", "Kunal", "Hi all! Kunal here, account executive in Pune.")
    a("2025-03-10 11:34", "general", "Varun", "Hi everyone, Varun, SDR for India West.")
    a("2025-03-10 11:45", "sales", "Rohan", "@Kunal @Varun welcome! The board shows your own deals and quota only. "
      "Discounts are hidden for AEs, ask me if you need one approved.")
    a("2025-03-10 11:52", "sales", "Kunal", "The late-stage table says 'This uses a column you can't see', is that "
      "expected?")
    a("2025-03-10 11:58", "sales", "Aisha", "Yes, that's the discount rule at work. Everything else works for you.")
    a("2025-03-24 09:40", "sales", "Harshvardhan", "Last week of FY25. Every deal that can sign before the 31st, "
      "please push it. The board refreshes every morning.")
    a("2025-04-07 10:35", "customer-success", "Sana", "CS channel: health scores, renewals and accounts at risk. "
      "@Tanuja the board comes this week.")
    a("2025-04-07 10:48", "customer-success", "Tanuja", "Yay. Very keen to see health scores somewhere other than "
      "a spreadsheet.")
    a("2025-04-09 15:30", "customer-success", "Neeraj", "Customer health is up. You see only your own accounts. The "
      "score is 45% usage, 20% payments, 20% support and 15% feature adoption.", card(HEALTH, "Risk bands"))
    a("2025-04-09 15:50", "customer-success", "Tanuja", "The playbook says call every At risk account within a week. "
      "Can we get a table for that?")
    a("2025-04-09 16:05", "customer-success", "Neeraj", "Added Accounts to call this week: At risk and Watch "
      "accounts, biggest MRR first.")
    a("2025-04-21 09:55", "general", "Jaya", "The support desk says hello! Karthik and I will put a support board "
      "on the TV by the Pune desk.")
    a("2025-04-21 10:05", "general", "Karthik", "Hi all 👋")
    a("2025-04-23 15:00", "support", "Neeraj", "The Support desk board is ready: open tickets, CSAT, tickets per day "
      "and agents. @Jaya want it on the TV?")
    a("2025-04-23 15:06", "support", "Jaya", "Yes please!")
    a("2025-04-24 10:40", "support", "Neeraj", "TV screen set up for Support desk. Open the TV link on the desk "
      "screen, it refreshes by itself.")
    # May-June 2025: SEA.
    a("2025-05-06 18:10", "leadership", "Aditya", "SEA: I want Singapore live in June. Farhan starts on the 2nd.")
    a("2025-05-06 18:22", "leadership", "Nandita", "Pricing in USD for SEA from day one, please. No local price "
      "lists.")
    a("2025-05-06 18:30", "leadership", "Sana", "I'll add SEA as a territory in the CRM and on every board filter.")
    a("2025-06-02 09:30", "general", "Sana", "Two new people today: welcome @Farhan, who opens South-East Asia for "
      "us, and @Mohit, CSM for the North.")
    a("2025-06-02 09:44", "general", "Farhan", "Thanks! Singapore first, then Malaysia. Wish me luck.")
    a("2025-06-02 09:47", "general", "Mohit", "Hello all, glad to be here.")
    a("2025-06-02 10:10", "sales", "Farhan", "SEA is a territory on the pipeline board now. @Aisha thank you.")
    a("2025-06-10 17:00", "leadership", "Sana", "Board meeting deck is on its own board now, in Story Deck mode. "
      "We'll update it every quarter instead of making slides.", card(DECK, "ARR"))
    a("2025-06-10 17:12", "leadership", "Aditya", "Love it. No more slide copy-paste.")
    a("2025-06-30 18:30", "sales", "Farhan", "First SEA month closed. Small, but it's a start.",
      card(PIPE, "Won ARR by month", terr=["SEA"]))
    a("2025-07-14 12:35", "product-growth", "Vivek", "Product and growth channel: feature adoption, Auto-reminders "
      "2.0 and experiments.")
    a("2025-07-14 12:40", "general", "Sana", "Welcome @Vivek, product manager for reminders!")
    a("2025-07-14 12:55", "product-growth", "Aditya", "@Vivek Auto-reminders 2.0 is the most important thing we ship "
      "next year. Let's measure it properly from day one.")
    a("2025-07-21 16:00", "product-growth", "Vivek", "Product usage and adoption board is live: seats, features and "
      "payment sync errors.", card(PRODUCT, "Most used features"))
    a("2025-09-01 10:50", "general", "Sana", "Welcome @Ishita, our head of growth marketing!")
    a("2025-09-01 11:02", "general", "Ishita", "Hi all, Ishita from growth marketing. Finally!")
    a("2025-09-08 17:00", "product-growth", "Ishita", "The Marketing funnel board is up: leads to MQL to SQL to won, "
      "by channel.", card(MARKETING, "Lead funnel, 2026"))
    # Late 2025: v2 beta.
    a("2025-11-17 15:00", "product-growth", "Vivek", "Auto-reminders 2.0 beta is with 40 friendly accounts. Smart "
      "timing and WhatsApp in one flow.")
    a("2025-11-17 15:12", "product-growth", "Aditya", "Launch date?")
    a("2025-11-17 15:20", "product-growth", "Vivek", "10 February, after the year-end rush on the customers' side.")
    # 2026: Abhay, v2 launch, price change.
    a("2026-01-12 10:20", "general", "Pooja", "Welcome @Abhay, who joins finance for billing and collections!")
    a("2026-01-12 10:31", "general", "Abhay", "Thank you! Looking forward to it.")
    a("2026-01-14 11:35", "revops-data", "Abhay", "I set up an alert for failed payments above 8% a day on the "
      "failed payment chart. It fired straight away with 49 days, oops.")
    a("2026-01-14 11:42", "revops-data", "Neeraj", "8% is a normal day, normal is 5 to 10%. And that chart covers a "
      "fixed stretch of days, so it'll fire every morning.")
    a("2026-01-14 15:10", "revops-data", "Abhay", "Made my own chart, Failed payment rate, last 30 days. The alert "
      "now checks it against 12%.")
    a("2026-01-14 15:18", "revops-data", "Pooja", "👍 thanks Abhay")
    a("2026-01-19 11:15", "revops-data", "Neeraj", "New automation: Failed payments to collections, every morning. "
      "It emails Abhay the failed payments from the last day.")
    a("2026-02-09 11:15", "general", "Shalini", "Welcome @Priyanka, who joins South as an account executive!")
    a("2026-02-09 11:22", "general", "Priyanka", "Hello from Bengaluru 👋")
    a("2026-02-10 10:00", "general", "Aditya", "@all Auto-reminders 2.0 is live for every customer today. Thank you "
      "@Vivek and the product team!")
    a("2026-02-10 10:14", "general", "Vivek", "🚀 Thank you all. Support, expect some questions this week.")
    a("2026-02-10 10:20", "support", "Jaya", "v2 is live. If a customer asks about reminder templates, the help "
      "article is in the shared drive.")
    a("2026-02-18 18:00", "leadership", "Nandita", "Pricing: I'd like to raise list prices on 1 April. Starter has "
      "not moved in three years.")
    a("2026-02-18 18:15", "leadership", "Aditya", "How much churn would we take?")
    a("2026-02-19 10:30", "leadership", "Sana", "Added a What-if tab to SaaS metrics: move the price and the extra "
      "churn and see December ARR.", card(SAAS, "What-if: ARR in December 2026"))
    a("2026-02-19 11:05", "leadership", "Nandita", "8% with 3% extra churn is still well ahead. I'm in.")
    a("2026-02-19 11:20", "leadership", "Harshvardhan", "Sales can live with it if we give existing Scale customers "
      "a month's notice.")
    a("2026-02-20 09:30", "leadership", "Aditya", "Decided: new prices from 1 April, notice to customers on 1 March.")
    a("2026-03-02 10:00", "support", "Jaya", "From today the huddle numbers come every morning, not only on Mondays.")
    a("2026-03-23 09:35", "sales", "Harshvardhan", "Last full week of FY26. Customers want to sign before the price "
      "change and before the year closes. Let's make it count.")
    a("2026-04-01 09:30", "general", "Nandita", "New prices are live from today. Thank you sales and support for "
      "a calm March.")
    a("2026-04-06 11:00", "revops-data", "Pooja", "Uploaded the FY27 plan workbook as a source. @Neeraj can you make "
      "the budget against actual dataset?")
    a("2026-04-06 11:40", "revops-data", "Neeraj", "Done: FY27 budget vs actual. Actuals fill in when a month closes.")
    a("2026-05-04 09:45", "leadership", "Sana", "April churn was 3.65%, mostly Starter saying price. ARPA is up from "
      "$217 to $233. Expected, and in line with the what-if.")
    a("2026-05-04 09:58", "leadership", "Aditya", "Watch May closely please.")
    a("2026-06-02 09:40", "leadership", "Sana", "May churn 3.41%, still high but falling. Starter again.")
    a("2026-06-12 17:30", "dm-rohan-varun", "Varun", "Thank you for everything Rohan. Today's my last day, my leads "
      "are handed to Snehal.")
    a("2026-06-12 17:40", "dm-rohan-varun", "Rohan", "All the best Varun! Stay in touch.")
    a("2026-06-12 17:45", "general", "Varun", "Last day today. Thank you all for a great time!")
    a("2026-06-12 17:52", "general", "Kunal", "We'll miss you Varun!")
    a("2026-06-15 10:20", "sales", "Rohan", "Varun has left us. His open leads are with Snehal from today.")
    a("2026-06-26 16:30", "general", "Jaya", "@Karthik starts a six-month sabbatical on 1 July. Enjoy the "
      "mountains Karthik!")
    a("2026-06-26 16:45", "general", "Karthik", "Thank you all! See you in January. Don't break the queue :)")
    a("2026-06-29 17:00", "support", "Karthik", "My handover note is in the shared drive. @Jaya I've moved my open "
      "tickets to you.")
    a("2026-06-29 17:10", "support", "Jaya", "Thanks Karthik 🙏")
    a("2026-07-02 09:30", "leadership", "Sana", "June churn back to 2.03%. The price change has settled.")
    outage(s)
    a("2026-09-02 09:40", "leadership", "Sana", "August churn only 1.44%, but CSAT fell to 2.99 and NPS to -5.6 after "
      "the outage. Expect cancellations to follow.")
    a("2026-09-10 11:00", "incident-billing-0819", "Neeraj", "Post-mortem done and shared. Gateway timeouts now "
      "fall back to the second gateway. Closing this room.")
    a("2026-09-10 11:08", "incident-billing-0819", "Sana", "Thank you everyone. Good work in a bad week.")
    a("2026-10-05 09:30", "leadership", "Sana", "September logo churn was 2.09%, the highest since May. The outage "
      "tail. I'm opening a churn task force with CS and product.")
    a("2026-10-05 09:40", "leadership", "Aditya", "Go. Target?")
    a("2026-10-05 09:44", "leadership", "Sana", "Under 1.5% a month by March, and every Growth and Scale account on "
      "Auto-reminders 2.0.")
    a("2026-10-05 09:50", "leadership", "Harshvardhan", "Sales can help with the Scale accounts, we know the owners.")
    taskforce(s)
    late_2026(s)


def outage(s: Script) -> None:
    """19-26 August 2026: the billing outage war room."""
    room = "incident-billing-0819"
    days = {
        "2026-08-19": [
            ("07:20", "Neeraj", "Opening a war room. The 06:00 charge run: card and UPI charges are failing, NACH is "
             "fine."),
            ("07:24", "Abhay", "Confirmed. The failed payments email has more rows than I've ever seen."),
            ("07:31", "Neeraj", "Payment gateway is timing out on card and UPI. Their status page says degraded."),
            ("07:40", "Pooja", "Do we stop the retries? I don't want customers charged twice when it comes back."),
            ("07:46", "Neeraj", "Stopping today's retries. We'll rerun failed charges by hand once it's stable."),
            ("08:05", "Jaya", "Tickets are coming in fast. Mostly 'my card was declined' and 'did you charge me "
             "twice'."),
            ("08:12", "Sana", "@Jaya let's post a banner in the app. @Vivek can product put one up?"),
            ("08:20", "Vivek", "Banner is up: 'Card and UPI payments are delayed. Nothing to do on your side.'"),
            ("08:41", "Jaya", "Queue at 140 open and climbing. Pulling everyone onto billing tickets."),
            ("09:15", "Nandita", "What's the money at risk today?"),
            ("09:28", "Abhay", "About 65% of this morning's attempts failed. Those invoices haven't collected yet."),
            ("09:35", "Nandita", "Ok. Nobody gets dunned for this. Pause the reminder emails for failed charges "
             "please."),
            ("09:41", "Vivek", "Paused the payment-failed reminders until we say so."),
            ("11:30", "Neeraj", "Gateway says the fix is rolling out. Card is coming back, UPI still flaky."),
            ("13:10", "Jaya", "Hundreds of tickets since morning. CSAT on today's closed ones is around 2."),
            ("13:22", "Tanuja", "Calling our biggest Scale accounts so they don't hear it from their bank first."),
            ("13:30", "Mohit", "Doing the same for North. Two of them already noticed."),
            ("16:45", "Neeraj", "Card charges are going through again. UPI still times out about half the time."),
            ("17:30", "Sana", "Plan for tomorrow: no retries at 06:00, we rerun everything by hand once both are "
             "stable."),
        ],
        "2026-08-20": [
            ("07:35", "Abhay", "Day 2: 48% failed at 06:00. Better, not good."),
            ("07:50", "Neeraj", "UPI timeouts again from 05:40. The gateway has a second incident open."),
            ("10:15", "Jaya", "More tickets overnight and this morning. CSAT is going to be ugly for August."),
            ("12:40", "Pooja", "Finance view: we'll waive late fees for every account that failed on the 19th or "
             "20th."),
            ("12:44", "Nandita", "Agreed. Put it in the customer email."),
            ("18:20", "Neeraj", "Gateway reports fixed. Test charges going through on card and UPI."),
        ],
        "2026-08-21": [
            ("09:10", "Abhay", "Reran every failed charge from the 19th and 20th by hand. Most went through."),
            ("09:20", "Vivek", "Turned the payment-failed reminders back on."),
            ("11:00", "Jaya", "Queue back under 100. Still on billing tickets till Monday."),
            ("16:30", "Sana", "Thank you all. Post-mortem next week; @Neeraj will write it up."),
        ],
    }
    for day, turns in days.items():
        for when, who, text in turns:
            s.add(f"{day} {when}", room, who, text)
    s.add("2026-08-21 16:40", room, "Abhay", "The two days are hard to miss.",
          card(FINANCE, "Failed payment rate, day by day"))
    s.add("2026-08-24 10:30", room, "Jaya", "Tickets for the week, for the post-mortem.",
          card(SUPPORT, "Tickets per day, July to September 2026"))
    s.add("2026-08-26 15:00", room, "Neeraj", "Post-mortem draft is in the shared drive. Root cause: the gateway's "
          "card and UPI routes, no fallback on our side. Actions: second gateway as fallback, alert at 12% failed.")
    s.add("2026-08-26 15:20", room, "Pooja", "Add one more action: the failed payments automation should flag "
          "outage days so we don't chase customers for them.")


def taskforce(s: Script) -> None:
    """October-December 2026: the churn task force."""
    room = "churn-taskforce"
    beats = [
        ("2026-10-05 10:00", "Sana", "Welcome to the churn room. Goal: logo churn under 1.5% a month by March, and "
         "every Growth and Scale account on Auto-reminders 2.0. September was 2.09%.",
         card(SAAS, "Logo churn rate, month by month")),
        ("2026-10-05 10:06", "Tanuja", "In. Where do we start?"),
        ("2026-10-05 10:12", "Sana", "Three lists: Watch and At risk accounts not on v2, accounts with failed payments "
         "in the last 30 days, and anyone who raised a billing ticket in August."),
        ("2026-10-05 10:30", "Neeraj", "The first one is already your morning email from Accounts at risk for CSMs. "
         "I'll add the v2 flag to it."),
        ("2026-10-05 10:41", "Abhay", "The second one I can take from the failed payments email."),
        ("2026-10-05 10:55", "Jaya", "Third one is mine: I'll pull the August billing tickets by account."),
        ("2026-10-05 11:20", "Aisha", "I'll look at what actually predicts cancelling. Python editor, logistic "
         "regression, nothing fancy."),
        ("2026-10-06 09:30", "Vivek", "Moving to v2 is one click for the customer, but they have to confirm their "
         "reminder templates again. CS can do it on a ten-minute call."),
        ("2026-10-06 09:40", "Mohit", "Ten minutes I can do. North has a long Watch list."),
        ("2026-10-07 18:00", "Tanuja", "Day 2: 11 calls, 7 moved to v2."),
        ("2026-10-08 18:10", "Mohit", "9 calls, 5 moved. Two want a training session first."),
        ("2026-10-09 12:00", "Jaya", "The list of accounts with August billing tickets is in the shared drive."),
        ("2026-10-14 10:00", "Aisha", "From the Python editor: being on Auto-reminders 2.0 is by far the strongest "
         "sign an account stays, and Starter the strongest sign it leaves. AUC 0.86 on accounts the model hadn't "
         "seen."),
        ("2026-10-14 10:08", "Aisha", "Of Growth accounts ever on v2, 8% have cancelled. Of those never on it, 40%. "
         "Scale: 3% against 28%. Some of that is who chooses v2, but it's a big gap."),
        ("2026-10-14 10:20", "Sana", "So: fix payments early and move people to v2. That's the plan."),
        ("2026-10-16 17:30", "Abhay", "I'm retrying failed cards by hand for Watch accounts before the day-3 retry."),
        ("2026-10-23 17:00", "Mohit", "Week 3 done. Most of my Growth accounts on Watch have had a call now."),
        ("2026-11-02 10:15", "Sana", "October logo churn: 1.45%, under 1.5% 🎉 Great work everyone.",
         card(SAAS, "Logo churn rate, month by month")),
        ("2026-11-02 10:20", "Tanuja", "!!!"),
        ("2026-11-17 11:00", "Mohit", "Two more Starter closures this week, both said business closed or paused. "
         "Nothing we can save there."),
        ("2026-11-17 11:10", "Sana", "Agreed. Growth and Scale first, Starter we let go."),
        ("2026-11-24 16:00", "Abhay", "From this week I add 'payment kept failing' notes to the accounts I'm chasing, "
         "so you know before you call."),
        ("2026-12-02 09:30", "Sana", "November churn 1.81%. Up from October, so December is about Growth."),
        ("2026-12-02 09:45", "Tanuja", "Then Growth it is. I have 26 on Watch."),
        ("2026-12-09 10:00", "Abhay", "Shivam Fabricators has a new card on file, payments are going through again. "
         "@Mohit"),
        ("2026-12-09 10:05", "Mohit", "Thank you! I'll call them tomorrow about v2."),
        ("2026-12-16 12:00", "Vivek", "December so far: 1,690 accounts on v2.",
         card(PRODUCT, "Accounts using Auto-reminders 2.0")),
        ("2026-12-22 17:00", "Sana", "Quarter wrap: churn under 2% every month since October, and v2 still climbing. "
         "The room stays open in January for the Growth push. Thank you all."),
    ]
    for when, who, text, *rest in beats:
        s.add(when, room, who, text, rest[0] if rest else None)


def late_2026(s: Script) -> None:
    a = s.add
    a("2026-10-05 10:45", "customer-success", "Sana", "I've opened #churn-taskforce for Q4. @Tanuja and @Mohit are "
      "in it, everyone else is welcome.")
    a("2026-10-20 14:00", "product-growth", "Vivek", "Before and after test in the Python editor, 1,648 accounts that "
      "switched to v2, three months each side: logins per seat went slightly down (the reminders go out by "
      "themselves now) and payment links sent went up: +5% on Growth, +7% on Scale, +13% on Enterprise.")
    a("2026-10-20 14:12", "product-growth", "Aditya", "Fewer logins and more money collected. That's the pitch.")
    a("2026-10-21 17:45", "sales", "Rohan", "Indus Systems LLP signed! $25.7k ARR. @Kunal take a bow.")
    a("2026-10-21 17:50", "sales", "Priyanka", "Congrats Kunal!!")
    a("2026-10-21 17:52", "general", "Harshvardhan", "Big win for West: @Kunal closed Indus Systems LLP, $25.7k ARR. "
      "Well done!")
    a("2026-10-21 17:58", "general", "Kunal", "Thank you! Snehal and Tejas ran half the demos.")
    a("2026-11-05 10:00", "general", "Sana", "Diwali: the office is closed on Monday 9 and Tuesday 10 November. "
      "Refreshes and alerts keep running, and support has a rota in #support.")
    a("2026-11-06 17:30", "general", "Ishita", "Happy Diwali in advance everyone! 🪔")
    a("2026-11-12 10:30", "sales", "Harshvardhan", "Back from Diwali. New leads dip in Diwali month, same as every "
      "year. @Ishita anything lined up for the second half of the month?")
    a("2026-11-12 10:44", "sales", "Ishita", "Yes: the GST e-invoicing webinar series starts on the 19th, plus "
      "year-end LinkedIn ads for Scale.")
    a("2026-11-20 14:00", "leadership", "Sana", "The December board deck is drafted on the Board meeting deck board. "
      "Have a look before Friday's review.", card(DECK, "ARR"))
    a("2026-11-20 15:30", "leadership", "Nandita", "The outage slide should say what we did about it, not only what "
      "happened.")
    a("2026-12-02 10:25", "leadership", "Sana", "Updated the outage slide: post-mortem actions done, NPS back to 24 "
      "in November.")
    a("2026-12-04 07:25", "finance-billing", "Abhay", "The failed payments alert fired: this morning's run is above "
      "12%. Mostly insufficient funds and paused UPI mandates.", card(FINANCE, "Failed payment rate, last 30 days"))
    a("2026-12-04 09:10", "finance-billing", "Nandita", "Thanks Abhay. If it's above 15% two days running, call me.")
    a("2026-12-07 10:20", "sales", "Rohan", "@Aisha the India West pipeline alert stayed quiet this morning, so "
      "we're above $400k?")
    a("2026-12-07 10:28", "sales", "Aisha", "Yes, $456k open across 93 deals in West.",
      card(PIPE, "Open pipeline", terr=["India West"]))
    a("2026-12-08 10:00", "finance-billing", "Sana", "@Abhay the overdue list on the finance board is the one to chase "
      "before the board meeting.", card(FINANCE, "Outstanding"))
    a("2026-12-08 10:12", "finance-billing", "Abhay", "On it.")
    a("2026-12-10 15:00", "sales", "Farhan", "Pearl Kitchens Pte Ltd closed: $21.6k ARR, SEA's biggest win this "
      "quarter. Nikhil did it.")
    a("2026-12-10 17:00", "leadership", "Harshvardhan", "For the sales slide: I'd add SEA's quarter.")
    a("2026-12-11 10:00", "leadership", "Sana", "SEA has its own slide now, with the territory filter on.")
    a("2026-12-14 09:45", "sales", "Kunal", "Bright and Co Nagpur is in negotiation, $28.2k, and they want to sign by "
      "the 31st. @Rohan can we get legal on the MSA this week?")
    a("2026-12-14 09:58", "sales", "Rohan", "Yes, I'll ping legal today.")
    a("2026-12-15 11:00", "sales", "Priyanka", "My quota bar shows $17.8k of $85k. Two deals slipped into January. "
      "Anything I can still do before the 31st?")
    a("2026-12-15 11:12", "sales", "Shalini", "@Priyanka let's go through your late-stage deals tomorrow morning.")
    a("2026-12-16 11:30", "finance-billing", "Neeraj", "The collections forecast in the Python editor says about $995k "
      "collected in December, then $1.02M in January and $1.04M in February.")
    a("2026-12-17 19:30", "leadership", "Aditya", "Ran through the Story Deck tonight. Clear and short. Thanks Sana.")
    a("2026-12-18 18:10", "general", "Aditya", "Board meeting done. They liked the SEA story and how the April price "
      "change worked out. Thank you all, and especially @Sana and @Nandita for the deck.")
    a("2026-12-18 18:20", "leadership", "Nandita", "The board asked for the SEA plan for FY28 by February. "
      "@Harshvardhan let's start in January.")
    a("2026-12-18 18:25", "leadership", "Harshvardhan", "Yes. Farhan already has a draft.")
    a("2026-12-21 09:10", "sales", "Harshvardhan", "Last full week of the quarter. Every commit deal counts.")
    a("2026-12-21 09:20", "sales", "Farhan", "SEA against quota, for the record 😄",
      card(PIPE, "Won ARR against quota, Oct-Dec 2026", terr=["SEA"]))
    a("2026-12-22 15:30", "general", "Sana", "Two people join us in January: Meghna (account executive, West) and "
      "Arnav (data team). Their invites are out.")
    a("2026-12-23 17:30", "sales", "Kunal", "Bright and Co signed the MSA 🎉 Order form next.")
    a("2026-12-23 17:40", "sales", "Rohan", "Fantastic. Let's get it over the line before the 31st.")
    a("2026-12-24 17:00", "general", "Harshvardhan", "Merry Christmas everyone, and happy holidays!")
    a("2026-12-24 17:05", "general", "Priyanka", "Merry Christmas! 🎄")
    # Things people ask Sana directly, left for her to read.
    a("2026-12-24 15:40", "dm-sana-nandita", "Nandita", "Sana, can you send me the board pack PDF for the auditors "
      "when you're back on the 28th?")
    a("2026-12-24 16:10", "churn-taskforce", "Tanuja", "@Sana first Growth call list for January is ready, can you "
      "look before Monday?")
    a("2026-12-24 16:30", "dm-sana-vivek", "Vivek", "Quick one for after the break: can we add the v2 share to the "
      "SaaS metrics board?")


# --- The everyday rhythm ---------------------------------------------------------------------------------------------


def monthly(s: Script, facts: dict[str, Any]) -> None:
    """Month-end and month-start messages, from the facts: leadership numbers, finance close, sales wins,
    churn and expansion notes, support and product numbers."""
    m = facts["months"]
    rng = s.rng
    won: dict[str, dict[str, float]] = {}
    for row in facts["won"]:
        won.setdefault(str(row["month"])[:7], {})[row["territory"]] = float(row["won_arr"])
    groups: dict[str, dict[str, list[dict[str, Any]]]] = {"big_wins": {}, "churned": {}, "expanded": {}, "topics": {}}
    for key, source in (("big_wins", "big_wins"), ("churned", "churned"), ("expanded", "expanded"),
                        ("topics", "ticket_topics")):  # fmt: skip
        for row in facts[source]:
            groups[key].setdefault(str(row["month"])[:7], []).append(row)
    leads = {str(row["month"])[:7]: row for row in facts["leads"]}
    months = months_between("2025-01", "2026-11")
    for i, month in enumerate(months):
        nxt = months_between(month, "2026-12")[1]
        cur, prev = m[month], (m.get(months[i - 1]) if i else None)
        # Leadership: Sana's month numbers.
        report_day = first_workday(nxt, 0)
        if active("Aditya", report_day):
            churn = cur.get("churn_pct")
            line = (f"{mname(month)} closed: ARR {money(cur['arr'])}, {cur['book_accounts']:,} paying accounts, "
                    f"ARPA ${cur['arpa']:.0f}.")
            if churn is not None:
                line += f" Logo churn {churn:.2f}%."
            high = churn is not None and churn >= 2.5
            reply = ([("Aditya", "Churn is high again. What's driving it?"),
                      ("Sana", "Starter, mostly. Price and 'business closed' are the top reasons.",
                       card(HEALTH, "Why customers cancel"))]
                     if high else
                     [("Aditya", rng.choice(["Good month.", "Steady. Thanks Sana.", "👍", "Nice.", "Ok, noted."]))])
            s.thread("leadership", report_day, 9, [("Sana", line, card(SAAS, "ARR")), *reply])
        # Finance: Pooja closes the month; failed payments from Abhay once he's there.
        close_day = first_workday(nxt, 2)
        if active("Pooja", close_day):
            billed, collected = float(cur.get("billed") or 0), float(cur.get("collected") or 0)
            turns: list[tuple] = [("Pooja", rng.choice([
                f"{mname(month)} close done. Billed {money(billed)} before tax, collected {money(collected)}.",
                f"Closed {mname(month)}: {money(billed)} billed, {money(collected)} collected with tax.",
                f"Month-end for {mname(month)} is done. Billed {money(billed)}, collected {money(collected)}.",
            ]))]
            if rng.random() < 0.6:
                turns.append(("Nandita", rng.choice(["Thanks Pooja.", "👍", "Thank you.", "Great, thanks."])))
            s.thread("finance-billing", close_day, 11, turns)
            who = "Abhay" if active("Abhay", close_day) else "Pooja"
            better = prev is not None and cur["fail_pct"] < prev["fail_pct"]
            s.add(s.at(close_day, 15), "finance-billing", who,
                  f"{mname(month)}: {cur['fail_pct']:.1f}% of payment attempts failed" + (", better than the month "
                  "before." if better else "."))
        # Sales: the month's wins by territory, and the biggest deals.
        sales_day = first_workday(nxt, 0)
        if month in won and active("Aisha", sales_day) and active("Harshvardhan", sales_day):
            by_t = won[month]
            best = max(by_t, key=lambda t: by_t[t])
            s.thread("sales", sales_day, 9, [
                ("Aisha", f"{mname(month)} won ARR: {money(sum(by_t.values()))}. {best} led with "
                 f"{money(by_t[best])}.", card(PIPE, "Won ARR by month")),
                ("Harshvardhan", rng.choice(["Thanks all.", "Good work everyone.", "Let's keep going.",
                                             "Solid. Next month, more of that."])),
            ])  # fmt: skip
        for deal in groups["big_wins"].get(month, [])[:2]:
            lead = TERRITORY_LEAD.get(deal["territory"], "Harshvardhan")
            day = next_workday(date.fromisoformat(month + "-01") + timedelta(days=rng.randint(4, 24)))
            if not active(lead, day) or day > END:
                continue
            owner = deal["owner_name"]
            mate = USERS_BY_FULL.get(owner)
            owner_ref = f"@{mate}" if mate and active(mate, day) else owner
            arr = money(float(deal["arr"]))
            cheers = [(p, rng.choice(["Congrats!", "🎉", "Nice one!", "Well done!", "Superb."]))
                      for p in rng.sample(["Kunal", "Priyanka", "Shalini", "Rohan", "Farhan"], 2) if p != lead]
            s.thread("sales", day, rng.choice([11, 15, 17]), [
                (lead, rng.choice([
                    f"{deal['company_name']} signed: {deal['plan']}, {arr} ARR. Well done {owner_ref}!",
                    f"Closed {deal['company_name']} on {deal['plan']} 🎉 {arr} ARR. {owner_ref} take a bow.",
                    f"New logo: {deal['company_name']}, {arr} ARR on {deal['plan']}. Great work {owner_ref}.",
                ])),
                *cheers,
            ])
        # Customer success: the biggest cancellations and expansions.
        cs_day = next_workday(date.fromisoformat(month + "-01") + timedelta(days=rng.randint(8, 18)))
        for row in groups["churned"].get(month, [])[:2]:
            csm = USERS_BY_FULL.get(row.get("csm_name", ""))
            who = csm if csm and active(csm, cs_day) else ("Tanuja" if active("Tanuja", cs_day) else None)
            if who is None:
                continue
            reason = str(row.get("reason") or "no reason given")
            s.add(s.at(cs_day, rng.choice([11, 14, 16])), "customer-success", who, rng.choice([
                f"Lost {row['account_name']} ({row['plan']}, {money(float(row['mrr']))} MRR). Reason: "
                f"{reason.lower()}.",
                f"{row['account_name']} cancelled, {row['plan']} at {money(float(row['mrr']))} a month. They said "
                f"'{reason.lower()}'.",
            ]))
            cs_day = next_workday(cs_day + timedelta(days=rng.randint(1, 5)))
        for row in groups["expanded"].get(month, [])[:1]:
            day = next_workday(date.fromisoformat(month + "-01") + timedelta(days=rng.randint(10, 22)))
            who = USERS_BY_FULL.get(row.get("csm_name", "")) or "Tanuja"
            if not active(who, day):
                continue
            s.add(s.at(day, 12), "customer-success", who, rng.choice([
                f"Good news: {row['account_name']} added {money(float(row['mrr_change']))} MRR in seats.",
                f"{row['account_name']} ({row['plan']}) expanded by {money(float(row['mrr_change']))} a month.",
            ]))
        # Support: the month's tickets and CSAT, and what customers wrote about most.
        sup_day = first_workday(nxt, 1)
        if active("Jaya", sup_day) and cur.get("tickets"):
            top = sorted(groups["topics"].get(month, []), key=lambda r: -float(r["tickets"]))[:2]
            about = " and ".join(str(t["category"]).lower() for t in top) if top else "billing"
            s.add(s.at(sup_day, 10), "support", "Jaya",
                  f"{mname(month)} in support: {int(cur['tickets']):,} tickets, CSAT {cur['csat']:.2f}, first reply "
                  f"{cur['first_reply_min']:.0f} minutes on average. Most about {about}.")
        # Product: adoption once v2 is live, NPS before that.
        prod_day = first_workday(nxt, 3)
        if active("Vivek", prod_day):
            if cur.get("v2_accounts"):
                s.add(s.at(prod_day, 12), "product-growth", "Vivek",
                      f"{mname(month)}: {int(cur['v2_accounts']):,} accounts used Auto-reminders 2.0. NPS "
                      f"{cur['nps']:.0f}.")
            else:
                s.add(s.at(prod_day, 12), "product-growth", "Vivek",
                      f"{mname(month)}: {int(cur['invoices']):,} invoices created and {int(cur['einvoices']):,} GST "
                      f"e-invoices. NPS {cur['nps']:.0f}.")
        if month in leads and active("Ishita", prod_day):
            row = leads[month]
            s.add(s.at(prod_day, 15), "product-growth", "Ishita",
                  f"{mname(month)} leads: {int(row['leads']):,}, of which {int(row['mqls']):,} became MQLs.")


def weekly(s: Script) -> None:
    """Monday forecast calls in #sales, and Friday notes in the managers' group."""
    rng = s.rng
    day = date(2025, 3, 10)
    while day <= END:
        if workday(day) and rng.random() < 0.8:
            s.add(s.at(day, 9, 25), "sales", "Harshvardhan", rng.choice([
                "Forecast call at 10. Please update stages in the CRM before then.",
                "Monday call in 30 minutes. Commit numbers per AE please.",
                "Morning all. Pipeline review at 10, the board is refreshed.",
                "Forecast call at 10:00. Bring the deals that moved last week.",
                "Call at 10. Anything slipping, flag it before.",
            ]))
            if rng.random() < 0.35:
                who = rng.choice([p for p in ("Rohan", "Shalini", "Farhan") if active(p, day)])
                s.add(s.at(day, 10, 40), "sales", who, rng.choice([
                    "Updated. Two deals moved to negotiation.", "Done.", "Will be 5 minutes late, on a customer call.",
                    "Updated, one deal pushed to next month.", "👍",
                ]))
        friday = day + timedelta(days=4)
        if workday(friday) and rng.random() < 0.3 and active("Rohan", friday):
            s.add(s.at(friday, 17), "group-sales-managers", rng.choice(["Rohan", "Shalini"]), rng.choice([
                "Good week. Two demos booked for Monday.", "Quiet week in the territory, pipeline building.",
                "Lost one to a competitor on price. Notes in the CRM.", "Week done. Commit unchanged.",
            ]))
        day += timedelta(days=7)


def support_desk(s: Script) -> None:
    """#support: Askboard's alert and huddle posts, and the team's replies. The huddle digest ran on Mondays until
    March 2026, then every morning except Sunday."""
    rng = s.rng
    s.add("2025-04-22 10:02", "support", "BOT", ALERT_BOT)
    s.add("2025-04-22 10:14", "support", "BOT", DIGEST_BOT)
    s.add("2025-04-22 10:20", "support", "Jaya", "The two posts above come from Askboard: an alert when open tickets "
          "pass 60, and the ticket numbers before the 10:00 huddle.")
    s.add("2025-04-22 10:26", "support", "Karthik", "Nice. Can the alert say which category is spiking?")
    s.add("2025-04-22 10:31", "support", "Jaya", "Not in the message, but the link opens the chart.")
    day = date(2025, 4, 28)
    while day <= END:
        daily = day >= date(2026, 3, 2)
        if day.weekday() < 6 and day not in HOLIDAYS and (daily or day.weekday() == 0):
            s.add(day.strftime("%Y-%m-%d") + " 09:45", "support", "BOT", DIGEST_BOT)
            if rng.random() < 0.22:
                who = rng.choice([p for p in ("Jaya", "Karthik") if active(p, day)] or ["Jaya"])
                s.add(s.at(day, 10, 25), "support", who, rng.choice([
                    "Huddle in 15. Billing questions first today.", "Quiet weekend, queue looks fine.",
                    "GST questions again, month-end is close.", "Keep the e-invoice ones moving today.",
                    "Payment link tickets are up, Vivek's team knows.", "All good, see you at 10.",
                ]))
        busy = day.weekday() == 0 or day.day >= 28 or day.month in (3, 8)
        if workday(day) and rng.random() < (0.11 if busy else 0.025):
            hour = rng.choice([9, 13, 17])
            s.add(day.strftime("%Y-%m-%d") + f" {hour:02d}:00", "support", "BOT", ALERT_BOT)
            who = rng.choice([p for p in ("Jaya", "Karthik") if active(p, day)] or ["Jaya"])
            s.add(s.at(day, hour, 20), "support", who, rng.choice([
                "Queue over 60 again. Everyone on it till it's back under 40 please.",
                "Month-end GST questions. Taking the e-invoice ones first.",
                "Mostly payment link questions. Working through them.",
                "Over 60, mostly billing. On it.",
                "Busy Monday. Pulling one more person onto the queue.",
            ]))
        day += timedelta(days=1)


REVOPS_QA = [
    ("Pooja", "Quick check: Outstanding on the finance board counts open and overdue invoices, not written off, "
     "right?", "Neeraj", "Right, written off is left out on purpose. The Data glossary explains it."),
    ("Tanuja", "Is the health score for this month final, or does it move during the month?", "Neeraj",
     "It's worked out on the 1st and stays put for the month."),
    ("Vivek", "Can I get usage by account with the v2 flag?", "Neeraj",
     "The product usage dataset has it, auto_reminders_v2."),
    ("Aisha", "The CRM source was slow this afternoon, anyone else?", "Neeraj",
     "The MySQL server was patched at 5. All fine now."),
    ("Pooja", "Can someone add the tax amount to Invoices and collections?", "Neeraj",
     "Added tax_usd and total_usd, both labelled."),
    ("Abhay", "Why does Billed and collected show collected higher than billed some months?", "Pooja",
     "Collected includes tax and money for older invoices. Billed is before tax."),
    ("Sana", "Reminder: new datasets go through this channel first, so we don't end up with three versions of ARR.",
     "Aisha", "👍"),
    ("Aisha", "I saved Win rate by territory and quarter in the Query library. Check there before writing your own.",
     "Sana", "Thanks @Aisha."),
    ("Vivek", "Feature events: is 'Reports' the in-app reports page or the GST returns export?", "Neeraj",
     "The in-app page. GST returns are under 'GST e-invoice'. It's in the Data glossary now."),
    ("Neeraj", "Heads up: the product usage copy runs late tonight, Mongo maintenance.", "Sana", "Thanks."),
    ("Pooja", "Can the FY plan dataset show department totals?", "Neeraj",
     "It has department and cost head, so any chart can add them up."),
    ("Aisha", "The quota table changed for the new quarter, I've refreshed Quota attainment.", "Neeraj", "👍"),
    ("Abhay", "Is there a saved query for overdue invoices by territory?", "Pooja",
     "Yes, in the Query library. Search for overdue."),
    ("Sana", "I've verified the ARR saved query, so it shows as a verified answer.", "Neeraj", "Nice."),
    ("Neeraj", "Morning refreshes moved to 06:30 so boards are fresh before stand-ups.", "Aisha", "👍"),
    ("Vivek", "Payment sync errors spike at month end. Expected?", "Neeraj",
     "Yes, reconciliation load. The control chart flags it every time."),
    ("Sana", "@Neeraj can you check who still has the old Finance role? I want to tidy Team & roles.", "Neeraj",
     "Only Pooja and Abhay. All good."),
    ("Aisha", "@Sana do you want the pipeline numbers in your Monday digest too?", "Sana", "Yes please."),
]  # fmt: skip

PAIRS = [
    ("dm-sana-neeraj", "Sana", "Neeraj", ["Can you look at the refresh times this week?", "Got a minute after lunch?",
     "Thanks for the fix yesterday.", "Can we pair on the glossary on Friday?", "Is the CRM sync ok today?"],
     ["Sure.", "Yes, 2:30?", "😊", "Friday works.", "Yes, ran at 06:30."]),
    ("dm-sana-aisha", "Sana", "Aisha", ["Can you check the pipeline numbers before the Monday call?",
     "Nice work on the quota chart.", "Can you take the board deck's sales slide this quarter?"],
     ["Yes, by 9.", "Thank you!", "Happy to."]),
    ("dm-sana-aditya", "Aditya", "Sana", ["Can you send me this month's churn by plan?", "Good board meeting, thanks.",
     "Do we have the SEA numbers for the investor call?"], ["Sent, it's on SaaS metrics too.", "🙏",
     "Yes, SaaS metrics with the SEA filter."]),
    ("dm-sana-tanuja", "Tanuja", "Sana", ["Can I get edit rights on Customer health?", "Thanks for the call list!",
     "Can we review the at-risk accounts on Thursday?"], ["Done, you're an editor now.", "Any time.", "Yes, 3pm."]),
    ("dm-sana-nandita", "Nandita", "Sana", ["Can the CFO digest come at 8 instead of 9?",
     "The board pack numbers tie out, thank you.", "Can you add ARPA to the deck?"],
     ["Moved to 8.", "🙏", "Added to the second slide."]),
    ("dm-sana-vivek", "Vivek", "Sana", ["Can we show v2 adoption by plan?", "Thanks for the board review."],
     ["Yes, filter the product board by plan.", "Any time."]),
    ("dm-pooja-nandita", "Nandita", "Pooja", ["Can I have the close numbers by noon?", "Thanks for today.",
     "Are we on track for the audit?"], ["Yes, before noon.", "🙏", "Yes, all reconciled."]),
    ("dm-pooja-abhay", "Pooja", "Abhay", ["Can you chase the overdue Scale invoices today?", "Thanks for the retries."],
     ["On it.", "👍"]),
    ("dm-tanuja-mohit", "Mohit", "Tanuja", ["How do you handle the Starter cancellations?", "Can you cover my calls "
     "tomorrow?", "Thanks for the script!"], ["Short call, offer v2, let go if it's price.", "Sure, send me the list.",
     "Any time."]),
    ("dm-shalini-priyanka", "Shalini", "Priyanka", ["Let's go through your pipeline on Thursday.", "Nice demo today.",
     "How's the Zenith deal going?"], ["Sure.", "Thank you!", "Negotiation, they want 10% off."]),
    ("dm-vivek-tanuja", "Vivek", "Tanuja", ["Any customers who'd talk to us about v2 templates?",
     "Thanks for the intros."], ["Two Scale accounts, I'll intro you.", "Any time!"]),
    ("dm-rohan-kunal", "Rohan", "Kunal", ["Where are we on your late-stage deals?", "Good call today.",
     "Can you take the Nagpur demo on Thursday?"], ["Two in negotiation, one waiting on legal.", "Thanks!", "Yes."]),
    ("dm-jaya-karthik", "Jaya", "Karthik", ["Can you take the early shift tomorrow?", "Thanks for covering."],
     ["Sure.", "👍"]),
    ("dm-aisha-ishita", "Ishita", "Aisha", ["Can you check the attribution numbers for September?",
     "Thanks for the funnel fix."], ["Yes, looks right now.", "Any time."]),
    ("group-adoption-study", "Vivek", "Aisha", ["Can we rerun the before and after test with November data?",
     "Neeraj, is the usage copy complete for last month?"], ["Yes, I'll run it in the Python editor.",
     "Yes, all 30 days are in."]),
]  # fmt: skip


def hours_for(text: str, usual: list[int]) -> list[int]:
    """The hours a line can be said at: words like "after lunch" or "this afternoon" pin it to that part of the day.
    The list keeps the usual length, so the random draws (and everything after them) stay the same."""
    if "after lunch" in text:
        return [11] * len(usual)
    if "by noon" in text:
        return [10] * len(usual)
    if "this afternoon" in text or text.startswith("Thanks for today"):
        return [17] * len(usual)
    return usual


def everyday(s: Script) -> None:
    """Questions and answers that come up any week: #revops-data, DMs and #general."""
    rng = s.rng
    day, k = date(2025, 1, 27), 0
    while day <= END:
        if workday(day) and rng.random() < 0.55:
            ask, question, answer_by, answer = REVOPS_QA[k % len(REVOPS_QA)]
            k += 1
            if active(ask, day) and active(answer_by, day):
                hour = rng.choice(hours_for(question, [10, 11, 14, 16]))
                s.thread("revops-data", day, hour, [(ask, question), (answer_by, answer)])
        day += timedelta(days=rng.randint(2, 6))
    for key, first, second, asks, answers in PAIRS:
        start = max(date.fromisoformat(JOINED[p]) for p in DMS[key]) + timedelta(days=5)
        day = start
        while day <= END:
            if workday(day) and all(active(p, day) for p in DMS[key]):
                i = rng.randrange(len(asks))
                hour = rng.choice(hours_for(asks[i], [10, 12, 15, 17]))
                s.thread(key, day, hour, [(first, asks[i]), (second, answers[i])])
            day += timedelta(days=rng.randint(10, 26))
    greetings = {
        date(2025, 1, 24): ("Sana", "Republic Day on Sunday, enjoy the weekend everyone 🇮🇳"),
        date(2025, 3, 13): ("Aditya", "Happy Holi everyone! Office closed tomorrow."),
        date(2025, 8, 14): ("Aditya", "Happy Independence Day in advance 🇮🇳"),
        date(2025, 8, 26): ("Jaya", "Ganpati Bappa Morya! Office closed tomorrow."),
        date(2025, 10, 17): ("Ishita", "Happy Diwali everyone! 🪔 Office closed Monday and Tuesday."),
        date(2025, 12, 24): ("Harshvardhan", "Merry Christmas everyone!"),
        date(2025, 12, 31): ("Aditya", "Happy new year in advance! What a year: SEA, the team, and v2 around the "
                             "corner."),
        date(2026, 1, 23): ("Sana", "Republic Day on Monday, enjoy the long weekend 🇮🇳"),
        date(2026, 3, 3): ("Aditya", "Happy Holi everyone! 🎨"),
        date(2026, 8, 14): ("Aditya", "Happy Independence Day 🇮🇳"),
        date(2026, 9, 11): ("Jaya", "Ganpati Bappa Morya! Office closed on Monday."),
        date(2026, 10, 1): ("Sana", "Reminder: office closed tomorrow for Gandhi Jayanti. Refreshes and alerts still "
                            "run."),
    }  # fmt: skip
    for day, (who, text) in greetings.items():
        replies = [(p, rng.choice(["🎉", "Same to you!", "🙏", "Happy holidays!"]))
                   for p in rng.sample(list(JOINED), 4) if p != who and active(p, day)]
        s.thread("general", day, 17, [(who, text), *replies[:3]])
    for month in months_between("2025-02", "2026-12"):
        day = first_workday(month, 9)
        if day <= END and rng.random() < 0.7:
            s.add(s.at(day, 16), "general", "Aditya", rng.choice([
                "All-hands at 4 today. Numbers, wins and one customer story.",
                "Town hall in 30 minutes, see you in the big room.",
                "All-hands today at 16:00. Questions welcome in advance.",
            ]))


def comments(s: Script) -> None:
    """Board comment threads: the people who use each board, over time."""
    t = s.add
    t("2025-01-28 09:40", "board:" + SAAS, "Nandita", "@Sana is ARR here before or after GST? Finance books it before "
      "tax.")
    t("2025-01-28 09:55", "board:" + SAAS, "Sana", "Before tax, same as your books. MRR is list price after "
      "discounts, without GST.")
    t("2025-02-13 10:10", "board:" + FINANCE, "Nandita", "@Pooja can we see the gap between billed and collected?")
    t("2025-02-13 10:21", "board:" + FINANCE, "Pooja", "For now it's the Outstanding tile at the top.")
    t("2025-03-07 09:20", "board:" + PIPE, "Shalini", "The South filter works. @Rohan do you see only West?")
    t("2025-03-07 09:31", "board:" + PIPE, "Rohan", "Only West, yes.")
    t("2025-04-10 16:10", "board:" + HEALTH, "Tanuja", "@Neeraj love the call list. Can it show the weakest part of "
      "the score?")
    t("2025-04-10 16:25", "board:" + HEALTH, "Neeraj", "That comes in the morning email from the automation.")
    t("2025-04-24 15:20", "board:" + SUPPORT, "Jaya", "Perfect for the TV. @Karthik have a look at the agents table.")
    t("2025-04-24 15:31", "board:" + SUPPORT, "Karthik", "Looks great on the big screen.")
    t("2025-06-11 10:00", "board:" + DECK, "Nandita", "@Sana nice. Can the cover show the meeting date?")
    t("2025-06-11 10:12", "board:" + DECK, "Sana", "Done, it's in the cover subtitle. I'll change it each quarter.")
    t("2025-07-22 15:15", "board:" + PRODUCT, "Aditya", "@Vivek keep the v2 numbers near the top once it launches.")
    t("2025-07-22 15:22", "board:" + PRODUCT, "Vivek", "Will do.")
    t("2025-09-09 12:30", "board:" + MARKETING, "Harshvardhan", "@Ishita lead to won in one funnel is exactly what I "
      "wanted.")
    t("2025-10-28 15:40", "board:" + MARKETING, "Ishita", "Diwali week shows clearly in Leads by source.")
    t("2026-02-20 10:40", "board:" + SAAS, "Aditya", "The What-if tab is great. @Nandita try 8% with 3% extra churn.")
    t("2026-02-20 10:55", "board:" + SAAS, "Nandita", "Did. Still ahead.")
    t("2026-04-08 11:00", "board:" + FINANCE, "Nandita", "The FY27 tab is very useful. @Pooja thank you.")
    t("2026-05-05 09:50", "board:" + HEALTH, "Mohit", "Price is the top cancel reason this month, as expected.")
    t("2026-08-21 16:50", "board:" + FINANCE, "Abhay", "For the record: the two outage days on the daily chart are "
      "19 and 20 August. Everything was rerun on the 21st.")
    t("2026-08-24 10:40", "board:" + SUPPORT, "Jaya", "The outage week on Tickets per day. We'll keep this chart "
      "fixed to July to September so new joiners can see it.")
    t("2026-10-05 09:50", "board:" + PIPE, "Shalini", "The quota bullet for South looks scary. @Priyanka let's talk "
      "this week.")
    t("2026-11-02 10:10", "board:" + SAAS, "Harshvardhan", "SEA is growing faster than I thought. @Farhan nice.")
    t("2026-11-20 15:35", "board:" + DECK, "Nandita", "@Sana on the outage slide, add what we did about it.")
    t("2026-12-02 10:30", "board:" + DECK, "Sana", "Updated. @Nandita have a look.")
    t("2026-12-04 07:35", "board:" + FINANCE, "Abhay", "The last 30 days chart shows this morning's spike: cards and "
      "UPI, mostly insufficient funds. @Pooja")
    t("2026-12-09 11:40", "board:" + HEALTH, "Mohit", "Shivam Fabricators is on the call list, payments are the "
      "problem. Abhay is on it.")
    t("2026-12-10 17:05", "board:" + DECK, "Harshvardhan", "The sales slide reads well. Can we show SEA's quarter?")
    t("2026-12-11 10:05", "board:" + DECK, "Sana", "SEA has its own slide now, with the territory filter on. "
      "@Harshvardhan")
    t("2026-12-14 10:10", "board:" + PIPE, "Kunal", "@Rohan Bright and Co is at Negotiation now, close date 31 "
      "December.")
    t("2026-12-17 19:35", "board:" + DECK, "Aditya", "Ready for tomorrow. Thank you @Sana.")
    t("2026-12-23 11:20", "board:" + SAAS, "Nandita", "@Sana can we add the FY27 target line to ARR in January?")


def board_meetings(s: Script) -> None:
    """Every quarter the deck is updated before the board meeting."""
    for day, quarter in [
        (date(2025, 6, 17), "Q1"), (date(2025, 9, 16), "Q2"), (date(2025, 12, 16), "Q3"), (date(2026, 3, 17), "Q4"),
        (date(2026, 6, 16), "Q1"), (date(2026, 9, 15), "Q2"),
    ]:  # fmt: skip
        s.thread("group-board-pack", day - timedelta(days=6), 11, [
            ("Nandita", f"Board pack for the {quarter} review: same numbers as the deck please."),
            ("Sana", "Deck is updated. Everything comes from the same datasets, so it'll match."),
            ("Pooja", "I'll tie ARR out to the billing close."),
        ])
        s.thread("leadership", day, 18, [
            ("Aditya", "Board meeting done. Thank you all for the prep."),
            ("Nandita", "They asked good questions about churn. We'll bring more on it next time."),
        ])


def conversations() -> dict[str, list[Line]]:
    """Every line, grouped by conversation and in time order."""
    facts = json.loads(FACTS.read_text())
    s = Script(random.Random(SEED))
    story(s)
    monthly(s, facts)
    weekly(s)
    support_desk(s)
    everyday(s)
    comments(s)
    board_meetings(s)
    out: dict[str, list[Line]] = {}
    seen: set[tuple[str, str]] = set()
    for line in sorted(s.lines, key=lambda x: x[0]):
        when, conversation, who, text, chart = line
        day = date.fromisoformat(when[:10])
        if day > END or not active(who, day):
            continue
        if conversation in CHANNELS and when < CHANNELS[conversation][1]:  # before the channel was made
            continue
        if chart and day < date.fromisoformat(BOARD_MADE[chart[0]]):
            chart = None
        while (conversation, when) in seen:  # one message a minute per conversation keeps the order clear
            when = (datetime.strptime(when, "%Y-%m-%d %H:%M") + timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M")
        seen.add((conversation, when))
        out.setdefault(conversation, []).append((when, conversation, who, text, chart))
    for lines in out.values():
        lines.sort(key=lambda x: x[0])
    return out


if __name__ == "__main__":
    convs = conversations()
    total = sum(len(v) for v in convs.values())
    bots = sum(1 for v in convs.values() for line in v if line[2] == "BOT")
    for key, lines in sorted(convs.items(), key=lambda kv: -len(kv[1])):
        print(f"{key:28} {len(lines):5}  {lines[0][0]} .. {lines[-1][0]}")
    print("total", total, "of which Askboard posts", bots)
