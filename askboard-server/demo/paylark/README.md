# Paylark Finance: the demo company

Paylark Finance is a made-up Indian digital lender with a UPI payments app for shops. It lends three products -
personal loans, Buy Now Pay Later (BNPL) at partner shops, and MSME loans to small businesses - across five business
zones (North, South, East, West, Central), and runs **Paylark Pay**, a merchant QR payments app. Its data runs from
1 January 2025 to 25 December 2026. These scripts make that data, put it in real databases and files, and fill the
**Paylark Finance** workspace (`paylark-finance`, http://paylark-finance.localhost:5173) the way its team would have
used Askboard since 1 April 2025: sources, datasets, charts, boards, roles and access rules, alerts and digests,
automations, the Query library, the Data glossary, the Python editor, Team chat, Ask AI, and 20 months of history.

The workspace is on the Enterprise plan with no end date. Money is in rupees (INR, en-IN), times are India time
(Asia/Kolkata), and the financial year starts in April.

Use this for local development and demos only. Every login below is sample data for local development only.

## The company

Kabir Malhotra, the Chief Data Officer, brings Askboard in on 1 April 2025 and connects the lending database that
morning. Omkar Deshpande, the senior data engineer, connects the payments database two days later and runs the data
platform with Kabir from then on. The risk team (Varun Bhatia, Zoya Sheikh, Rhea Dsouza) builds the first datasets
and the Credit risk board in April and May; Credit Underwriting (Prakash Hegde, Ishita Chawla) joins in May for the
Underwriting funnel; Paylark Pay's operations team (Nikhil Fernandes, Tejas Patil) joins in June, and Ayesha Khan
(Fraud and Disputes) in July. The three collections managers join in August 2025 and the North and South zone heads
in September, each limited to their own zones. Leadership (the CFO, the CRO, then the CEO) joins in November and
December 2025, Finance (Deepa Venkatesh) in January 2026 with the finance plan workbook, and Compliance (Lalitha
Srinivasan) in February 2026.

In 2026: Scorecard v4 goes live on 1 April; the UPI switch goes down on 14 June; Rhea leaves for a master's course on
26 June; Tejas starts three months' leave on 31 July and Tejas's sign-in is switched off; floods hit the East zone in
July and August; a fraud ring is found in September (the #fraud-ring-war-room channel, the Fraud rules file and the
New merchants with heavy disputes automation all come from it); the loan book passes 100 crore in October. In
December Kabir invites the East and West zone heads, who haven't accepted yet.

## What the data says

The numbers are generated with one fixed seed, and they carry stories the charts and Ask AI can show:

- Every March the financial-year-end push lifts personal and MSME loan disbursals.
- BNPL spikes around Diwali (October 2025, November 2026).
- **Scorecard v4**, a stricter underwriting model, goes live on 1 April 2026: approval rates fall, but the loans it
  approves go 30+ days past due (30+ DPD) far less often.
- Floods in the **East zone** in July and August 2026 push 30+ DPD up there; collections bring it back by October.
- Paylark Pay launches on 15 February 2025 and grows. On **14 June 2026** the sponsor bank's UPI switch is down for
  three hours and the day's success rate falls (see `docs/upi-outage-review-2026-06-14.md`).
- A **fraud ring** (shared phones, three partner shops in Thane, Surat and Mumbai, and 22 new QR merchants) runs from
  August 2026 until rule FR-031 stops it on 18 September 2026.
- MSME loans are the winner: fastest growth and lowest delinquency. Personal-loan rates slowly come down.

## Where it lives

| Store | Database or file | Holds |
| --- | --- | --- |
| PostgreSQL (`dataviz-postgres`, port 5434) | `paylark_lending` | zones, cities, borrowers, loan applications, loans, EMI schedule, collection actions, DPD snapshots, vintage curves, roll rates |
| MySQL (`demo-mysql`, port 3307) | `paylark_payments` | merchants, UPI transactions, settlements, disputes |
| MongoDB (`demo-mongo`, port 27018) | `paylark_app` | `onboarding_events` (the app's sign-up and KYC journey) |
| Uploaded files | `paylark_plan_fy.xlsx`, `bnpl_partner_merchants.csv`, `fraud_rules.json` | the finance plan (disbursal targets, collections targets, opex budget, profit and loss), BNPL partner shops, fraud rules |
| Company documents | `docs/*.md` | credit policy FY 2026-27, collections code of conduct, the UPI outage review |

All three databases have a read-only login, `paylark_reader` / `Sample-Read-2026` (sample data for local development
only). The workspace connects with it at `host.docker.internal`. `generate.py` writes everything to `/tmp/paylark` in
the api container.

The scripts in this folder, and what each one holds:

| File | Holds |
| --- | --- |
| `generate.py` | the company's data and its stories |
| `load.py`, `load_mongo.sh` | loading the databases and the read-only logins |
| `team.py` | roles and their rights, people, join dates, invites, leavers, who covers which zone |
| `catalog.py` | the datasets, their SQL and metrics, and who made each |
| `boards.py` | the charts and boards, their tiles, tabs and filters |
| `queries.py`, `sqlbook.py` | saved queries, verified answers, and everything typed into the SQL editor |
| `workbench.py` | the Data glossary and the Python editor scripts |
| `talk.py`, `scenes.py`, `chatter.py` | Team chat: channels, the story conversations, everyday chat |
| `asks.py` | the Ask AI questions, who asked them and when |
| `timeline.py` | when each source, board, saved query, alert and automation was made |
| `build.py` | builds the workspace through the API, signed in as the people |
| `second_admin.py`, `team_passwords.py` | Omkar as second admin; the team's sample password |
| `history.py` | Team chat, SQL editor, Python editor and the owner's own history, written by the app's functions |
| `askai.py` | the Ask AI history, through the app's real Ask AI path |
| `usage.py` | board views, alert and digest deliveries, automation runs, the leavers, a last tidy of Run history |
| `backdate.py` | moves what was made on the build day back to when Paylark made it |

## Sources

| Source | Kind | Added | Holds |
| --- | --- | --- | --- |
| Paylark Lending | PostgreSQL `paylark_lending` | 1 April 2025, Kabir | loans, applications, EMIs, collections, DPD |
| Paylark Payments | MySQL `paylark_payments` | 3 April 2025, Omkar | Paylark Pay: merchants, UPI payments, settlements, disputes |
| Paylark App | MongoDB `paylark_app` (copied every hour) | 23 June 2025, Omkar | app onboarding events |
| BNPL partner shops | CSV file | 15 September 2025, Omkar | partner shops, their zone, sales target and commission |
| Finance plan FY | Excel file, four sheets | 27 January 2026, Omkar | disbursal and collections targets, opex budget, profit and loss |
| Fraud rules | JSON file | 20 September 2026, Omkar | fraud rules with hits, precision and money saved |

20 datasets sit on these sources, each made by the person who owns it: Loan book, Vintage curves and Disbursals by
city (Varun); Loan applications (Rhea); EMI collections, Collections actions, Loan book by DPD bucket and Roll rates
(Zoya); Borrower loans, UPI payments, Merchants, Merchant settlements, Disputes and chargebacks, App onboarding
journeys, BNPL partner shops and Fraud rules (Omkar); Disbursal targets, Collections targets, Opex budget vs actual and
Profit and loss (Deepa).

## Boards

| Board | Owner | What it is for |
| --- | --- | --- |
| Lending portfolio overview | Varun Bhatia | The loan book at a glance: what we lend, where, at what rate, how much is late. For leadership, zone heads and the Monday business review. A "Cities and partners" tab. |
| Credit risk | Zoya Sheikh | Delinquency by zone and product, vintage curves and roll rates. Reviewed every Monday by the Chief Risk Officer. |
| Collections | Kabir Malhotra | EMI collections, promises to pay and the daily call list ("Call list" tab). Each collections manager sees their own zones. |
| Underwriting funnel | Ishita Chawla | From app install to disbursal: applications, approvals, decline reasons and what Scorecard v4 changed. |
| Paylark Pay payments | Nikhil Fernandes | UPI payments: value, success rate, failures by bank, merchants and payouts. On the TV in the payments room. |
| Fraud & disputes | Ayesha Khan | Disputes, chargebacks, the September 2026 fraud ring and how the fraud rules are doing. |
| Finance & treasury | Deepa Venkatesh | Profit and loss, opex against budget, disbursal targets, and a what-if slider for the cost of funds. |
| Compliance | Kabir Malhotra | Personal data, access rules, disputes turnaround and decline reasons, for the compliance review. |
| Collections against target by zone | Zoya Sheikh | A draft Ask AI proposed on 9 December 2026 and Zoya approved. |

69 charts sit on these boards. The Paylark Pay payments board is on a TV screen; one board has a public link and one
an embed.

## Everything else in the workspace

- **Alerts and digests (9):** UPI success rate below 96% (every 15 minutes, never fired), 30+ DPD above 0.9% of the
  book (8:00 Monday to Saturday), Open disputes above 15 (10:00 weekdays), Collection efficiency below 96% (8:30
  Monday to Saturday), Loan book passes 100 crore (9:00 daily), Monday credit risk pack (8:30 Monday), Collections
  huddle pack (8:45 Monday to Saturday), Month-end finance pack (9:00 on the 3rd), Weekly failed payments by bank
  (9:30 Monday).
- **Automations (3):** Nightly UPI bank scorecard (6:30 daily), Collections overdue summary, every morning (7:30
  Monday to Saturday), New merchants with heavy disputes (9:00 Monday). A few runs fail (a renamed column, two
  timeouts, a mail error) and are fixed and run again by hand.
- **Query library:** 17 saved queries (13 by the team, 4 by Kabir) and 4 verified answers.
- **Data glossary:** 11 tables described, with columns and the business terms each team uses.
- **Python editor:** 4 scripts (Scorecard v4 vintage check, East collections through the floods, UPI failures by hour
  and bank, Kabir's CDO Monday pack) and their runs. Open editor tabs live in the browser, so none are made.
- **Team chat:** 9 channels (#general, #data-requests, #risk-and-credit, #collections, #paylark-pay-ops,
  #fraud-and-disputes, #finance-close, and the private #leadership and #fraud-ring-war-room), 21 direct messages,
  5 group messages and 8 board comment threads.
- **Ask AI:** 35 conversations, 40 questions from 16 people, 3 shared, one board proposal approved. Paylark's Ask AI
  uses the server's Claude key, stored in Settings by Kabir on 13 May 2025.

## Roles

Everyone signed in can open the boards, charts and datasets their role reaches, ask Ask AI and use Team chat.

| Role | For | Rights in plain words | Row and column rules |
| --- | --- | --- | --- |
| Admin (built in) | Kabir, Omkar | everything, including Team & roles, access rules, Encryption keys and Settings | none |
| Leadership | CEO, CFO, CRO | every board, read only; PDF and data exports; reads alerts; makes channels | personal data hidden |
| Risk Analytics | risk analysts | builds datasets, charts and boards; raw exports; SQL and Python editor on every source; reads automations; makes alerts | personal data hidden on boards; may query sources past access rules in the SQL and Python editors |
| Credit Underwriting | credit policy | builds charts and boards; SQL editor; makes alerts | sees borrower phone, masked PAN and income |
| Collections Manager | zone collections | boards read only; PDF and data exports; makes alerts and channels | only the rows of their zones; sees borrower phone, masked PAN and income; reaches only the Collections, Credit risk and Lending portfolio overview boards |
| Zonal Business Head | zone heads | boards read only; PDF and image exports; reads alerts | only the rows of their zone; personal data hidden; reaches only the Lending portfolio overview, Credit risk and Underwriting funnel boards |
| Payments Operations | Paylark Pay team | builds charts and boards; SQL editor; makes alerts; reads automations | personal data hidden |
| Fraud & Disputes | fraud lead | builds charts and boards; raw exports; SQL editor; makes alerts; reads automations | personal data hidden |
| Compliance | compliance | reads the Audit trail, access rules, roles, members, Run history and Encryption keys; boards read only | personal data hidden |
| Finance Controller | finance | builds finance datasets, charts and boards; SQL editor; makes alerts | personal data hidden |
| Data Engineering | data engineers | connects sources; builds everything; SQL and Python editor, Python setup; runs automations; reads access rules | personal data hidden on boards; may query sources past access rules in the SQL and Python editors |

The access rules (13, all on the datasets):

- **"<dataset>: own zone only"** on Loan book, Loan applications, EMI collections, Collections actions, Loan book by
  DPD bucket, Vintage curves, Roll rates, Borrower loans, Disbursals by city, BNPL partner shops, Disbursal targets
  and Collections targets. For Zonal Business Head and Collections Manager: a row shows only when its zone's head or
  collections manager email is the signed-in person's email.
- **"Borrower loans: personal data"** hides `pan_masked`, `borrower_phone` and `monthly_income` from every role
  except Credit Underwriting and Collections Manager (and the admins). Set with Lalitha Srinivasan (Compliance).

## People

Every account uses an `@paylark.example` email and the password `Sample-Pass-2026`. Phones are +91 90000 0xxxx.
Times are India time. "Last seen" is as built; Kabir and Omkar show their live sign-ins.

| Person | Email | Job title | Team | Role | Sign-in | Joined | Last seen | Sees differently |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Kabir Malhotra | kabir.malhotra@paylark.example | Chief Data Officer | Data and analytics | Admin (owner) | on | 2025-04-01 10:02 | live | everything; owns the workspace |
| Omkar Deshpande | omkar.deshpande@paylark.example | Senior Data Engineer | Data and analytics | Admin and Data Engineering | on | 2025-04-01 11:40 | live | everything; the second admin |
| Varun Bhatia | varun.bhatia@paylark.example | Head of Risk Analytics | Risk | Risk Analytics | on | 2025-04-03 12:15 | 2026-12-24 19:39 | all zones; no personal data on boards |
| Zoya Sheikh | zoya.sheikh@paylark.example | Senior Risk Analyst | Risk | Risk Analytics | on | 2025-04-21 10:20 | 2026-12-24 17:56 | as Varun |
| Rhea Dsouza | rhea.dsouza@paylark.example | Risk Analyst | Risk | Risk Analytics | removed 2026-06-26 17:30 | 2025-05-05 10:24 | 2026-06-26 16:51 | can't open the workspace |
| Prakash Hegde | prakash.hegde@paylark.example | Head of Credit Underwriting | Credit | Credit Underwriting | on | 2025-05-12 11:05 | 2026-12-24 18:21 | borrower phone, masked PAN and income |
| Ishita Chawla | ishita.chawla@paylark.example | Credit Policy Manager | Credit | Credit Underwriting | on | 2025-05-12 11:08 | 2026-12-24 17:28 | as Prakash |
| Nikhil Fernandes | nikhil.fernandes@paylark.example | Head of Payments Operations | Paylark Pay | Payments Operations | on | 2025-06-02 10:30 | 2026-12-24 18:58 | no personal data |
| Tejas Patil | tejas.patil@paylark.example | Payments Operations Analyst | Paylark Pay | Payments Operations | switched off 2026-07-31 18:10 | 2025-06-02 10:33 | 2026-07-31 17:35 | can't sign in (on leave) |
| Ayesha Khan | ayesha.khan@paylark.example | Fraud and Disputes Lead | Risk | Fraud & Disputes | on | 2025-07-01 09:50 | 2026-12-24 18:41 | no personal data |
| Debjani Ghosh | debjani.ghosh@paylark.example | Collections Manager, East | Collections | Collections Manager | on | 2025-08-04 10:10 | 2026-12-24 12:35 | East only; three boards; borrower phones |
| Manoj Pandey | manoj.pandey@paylark.example | Collections Manager, North and Central | Collections | Collections Manager | on | 2025-08-04 10:12 | 2026-12-24 11:42 | North and Central only; three boards; borrower phones |
| Sreeja Nair | sreeja.nair@paylark.example | Collections Manager, South and West | Collections | Collections Manager | on | 2025-08-05 10:14 | 2026-12-24 17:46 | South and West only; three boards; borrower phones |
| Amrita Saxena | amrita.saxena@paylark.example | Zonal Business Head, North | Business | Zonal Business Head | on | 2025-09-01 15:20 | 2026-12-24 14:17 | North only; three boards; no personal data |
| Karthik Subramanian | karthik.subramanian@paylark.example | Zonal Business Head, South | Business | Zonal Business Head | on | 2025-09-01 15:22 | 2026-12-24 17:46 | South only; three boards; no personal data |
| Mohit Khanna | mohit.khanna@paylark.example | Chief Financial Officer | Leadership | Leadership | on | 2025-11-17 09:40 | 2026-12-24 12:40 | every board, read only |
| Nandita Sen | nandita.sen@paylark.example | Chief Risk Officer | Leadership | Leadership | on | 2025-11-17 09:42 | 2026-12-23 20:05 | every board, read only |
| Raghav Menon | raghav.menon@paylark.example | Chief Executive Officer | Leadership | Leadership | on | 2025-12-01 18:05 | 2026-12-24 17:43 | every board, read only |
| Deepa Venkatesh | deepa.venkatesh@paylark.example | Financial Controller | Finance | Finance Controller | on | 2026-01-19 11:00 | 2026-12-24 18:17 | finance datasets and boards; no personal data |
| Lalitha Srinivasan | lalitha.srinivasan@paylark.example | Compliance Manager | Compliance | Compliance | on | 2026-02-09 10:45 | 2026-12-24 14:54 | Audit trail, access rules, Run history; no personal data |

Pending invites, both from Kabir, both Zonal Business Head: **Abhijit Das** (East, invited 2026-12-15 11:20) and
**Sunil Rathore** (West, invited 2026-12-16 16:05). Alok Tiwari, the Central zone head, isn't on Askboard.

To see the row rules at work, sign in as Debjani Ghosh (East only) or Amrita Saxena (North only): every lending chart
shows their zones alone, and only three boards are listed. To see the column rule, open the Borrower loans dataset as
Prakash Hegde (phone, PAN and income shown) and as Varun Bhatia (hidden).

## Logins

- Everyone: `<first.last>@paylark.example` / `Sample-Pass-2026` (sample data for local development only).
- **Kabir Malhotra** is the owner. The founder signs in as Kabir in the browser, and Askboard keeps one signed-in
  device per person, so no script here ever signs in as Kabir. Work Kabir does in the story is done as Omkar
  through the API, or server-side as Kabir with the app's own functions (no sign-in).
- **Omkar Deshpande** is the second admin (`second_admin.py`), the account to check admin pages with.
- Databases: `paylark_reader` / `Sample-Read-2026` (sample data for local development only).

## History: what was written, and how far back

The history follows the app's own clean-ups, so nothing shows that the app would already have deleted:

| What | How many | From |
| --- | --- | --- |
| Team chat messages | 2,240 (1,741 in channels, 271 in DMs, 48 in group messages, 180 on boards), 161 with mentions | 1 April 2025 |
| SQL editor runs | about 2,100 (185 with errors), plus 379 board, 97 chart, 33 Ask AI and 2 verified-answer runs | April 2025 |
| Python editor runs | 36 (one failed) | 28 September 2026 |
| Board views | 15,627 day rows, 10,568 opens | each board's creation, or 20 November 2025 |
| Alert and digest deliveries | 8,976 (329 sent, 3 failed, the rest checked and not fired) | 28 September 2026 |
| Automation runs | 176 (171 succeeded, 5 failed), 528 steps | 28 September 2026 |
| Ask AI | 35 conversations, 40 questions, 135 tool calls and one approval in the AI log | May 2025 |
| Kabir's own | 4 saved queries, 5 boards and 4 charts starred, 2 saved views, 4 board comments, 5 unread chat bells | |

Apart from what the live schedules and sign-ins add, and a few internal rows (sign-in sessions, keys, the plan),
nothing is dated after 25 December 2026. The Run history page opens on the last 24 hours: pick a longer range to see
the history.

## Build it from scratch

Run these from `askboard-server`, with the stack up (`docker start dataviz-postgres`, then `docker compose up -d`). The
api container sees this folder at `/code/demo/paylark`. On Git Bash, put `MSYS_NO_PATHCONV=1` in front of every
command that has a `/code` or `/tmp` path.

1. The workspace and its owner, on Enterprise with no end date:

   ```bash
   docker compose exec -T api python demo/common/new_workspace.py "Paylark Finance" Kabir Malhotra kabir.malhotra@paylark.example
   docker compose exec -T api python -m app.cli plans assign paylark-finance --plan enterprise --period none
   ```

2. The data:

   ```bash
   docker compose exec -T api python demo/paylark/generate.py                 # writes /tmp/paylark in the container
   docker compose exec -T api python demo/paylark/load.py /tmp/paylark all    # Postgres and MySQL
   bash demo/paylark/load_mongo.sh                                            # MongoDB
   ```

3. The people, the second admin and the sample passwords, then everything else through the API:

   ```bash
   docker compose exec -T api python -E demo/paylark/build.py people --first-run
   docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/second_admin.py
   docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/team_passwords.py
   docker compose exec -T api python -E demo/paylark/build.py all phones
   ```

   `--first-run` is the only time a script signs in as Kabir: Omkar doesn't exist yet. Use it only on a brand-new
   workspace that nobody has open in a browser; every later run works as Omkar. Askboard copies the MongoDB collection into a table before it can be queried, so `sources` waits for the first
   copy. Every step finds its rows by name first, so a step can run again.

4. The history, server-side with the app's clock at each moment (nothing signs in, nothing is sent):

   ```bash
   docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/history.py chat sql kabir bells python
   docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/askai.py
   docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/usage.py views deliveries automations lastruns leavers settle
   docker compose exec -T -e PYTHONPATH=/code api python demo/paylark/backdate.py
   ```

   `askai.py` calls no model: a local stand-in follows each question's plan in `asks.py` and writes the answer from
   that query's own rows. It stores no key, so the Ask AI page shows the history only once a key is added in
   Settings (Paylark uses the server's Claude key). `backdate.py --dry` shows what it would move and changes nothing.
   Run `settle` once, after the rest: rows the live schedules add later are real activity.

Currencies: every amount column is tagged INR, and the workspace has month-start rates for USD, EUR, GBP, AED and
SGD, so boards can be shown in those too (`../common/fx_demo.py`; see `../README.md`, Currencies).

`/tmp/paylark` goes away when the api container is recreated: run `generate.py` again before `load.py`. When finance
sends a new plan workbook, run `generate.py`, then `build.py workbook`: the source keeps the old file as a version and
its datasets read the new one at once.
