# Quillstack: the demo SaaS company

Quillstack is a made-up B2B software company in Pune. It sells invoicing, GST billing and payment reminders to small
and mid-sized businesses in India and South-East Asia, on four plans: Starter, Growth, Scale and Enterprise. It has
about 3,150 paying accounts at the end of 2026 and four sales territories: India North, India South, India West and
SEA. ARR grows from $5.8M in January 2025 to $9.7M in December 2026.

These scripts make its data, put the data in real databases and files, and fill the **Quillstack** workspace
(`http://quillstack.localhost:5173`, Enterprise plan) the way a real team would use it for two years: 20 people,
9 custom roles, 7 sources, 20 datasets, 57 charts, 9 boards, Team chat back to January 2025, Ask AI history, alerts,
digests, automations, the Python editor and two years of Run history.

Use this for local development and demos only. Every login and password below is a sample.

## What the data says

The numbers are generated, but they have stories that the charts can show:

- **Auto-reminders 2.0** goes live on 10 February 2026. By December 1,690 accounts use it. Accounts on it send far
  more reminders and churn much less: of Growth accounts ever on it 8% have cancelled, against 40% of those never on
  it. The Python editor's churn model finds it the strongest sign an account stays.
- **South-East Asia** opens on 1 June 2025 (Singapore, Malaysia, Indonesia, the Philippines, Vietnam, Thailand) and
  grows fast.
- **Starter** churns a lot and slowly shrinks. **Scale** is the winner, through seat growth and upgrades from Growth.
- **The billing outage** of 19 and 20 August 2026: the payment gateway times out, card and UPI charges fail (65% of a
  day's attempts at the worst, against a normal 5-10%), support tickets triple to 1,649 that month and CSAT drops
  from about 3.8 to 3.0. The charges are re-run by hand two days later.
- **Price rise** on 1 April 2026: revenue per account steps up from $217 to $233, with a churn bump in April and May
  (3.65% in April).
- **Financial-year-end rush:** deals pile into every March before the Indian financial year closes.
- **Diwali dip:** the pipeline goes quiet in the Diwali weeks (October 2025, November 2026).

## Where it lives

| Store | Database or file | Holds |
| --- | --- | --- |
| PostgreSQL (`dataviz-postgres`, port 5434) | `quillstack_billing` | plans, customer success managers, accounts, subscriptions, monthly MRR, MRR movements, invoices, payments, account health |
| MySQL (`demo-mysql`, port 3307) | `quillstack_crm` | territories, sales reps, leads, opportunities, activities, quotas |
| MongoDB (`demo-mongo`, port 27018) | `quillstack_product` | monthly and daily product usage, feature events |
| Uploaded files | CSV, JSON, Excel, SQLite | helpdesk tickets, NPS survey answers, the FY27 plan (three sheets: budget, headcount, sales quota), marketing attribution |

All three databases have a read-only login, `quillstack_reader` / `Sample-Read-2026`. The workspace connects with it
at `host.docker.internal`. Three short company documents (`docs/`) are uploaded to a document collection that Ask AI
can read: the customer health playbook, the dunning and collections policy and the revenue metric definitions.

## The workspace

**Sources** (in the order they were connected): Quillstack Billing (Postgres, 13 January 2025), Quillstack CRM
(MySQL, 15 January 2025), Product usage (MongoDB, copied into Askboard daily, 22 January 2025), NPS survey responses
(JSON, 2 April 2025), Helpdesk tickets (CSV, 21 April 2025), Marketing attribution (SQLite, 4 September 2025) and
FY27 plan (Excel, 6 April 2026).

**Datasets** (20, each made by the analyst who owns the area): Accounts, MRR by account and month, Monthly SaaS
summary, MRR movements, Revenue retention, Subscriptions, Invoices and collections, Payment attempts and Customer
health (billing); Sales pipeline, Sales activities, Leads and Quota attainment (CRM); Product usage by account, Daily
product activity and Feature events (product usage); NPS responses, Support tickets, Campaign performance and FY27
budget vs actual (the files). Every column has a readable label, and the metrics carry formats such as `$,.0f` and
`.1%`.

**Boards:**

| Board | Owner | Made | For |
| --- | --- | --- | --- |
| SaaS metrics | Sana | Jan 2025 | ARR, MRR, ARPA, churn and retention for the whole company. What-if parameters, saved views, the investors' public link (password `Quillstack-Investors-2026`) and the company wiki embed |
| Finance and billing | Pooja | Feb 2025 | billings, collections, overdue invoices, failed payments |
| Sales pipeline and forecast | Aisha | Mar 2025 | open pipeline, weighted forecast, win rate, quota attainment, why deals are lost |
| Customer health | Neeraj | Apr 2025 | health scores, risk bands, accounts to call this week, NPS |
| Support desk | Neeraj | Apr 2025 | ticket volume, first reply, SLA breaches, CSAT; shown on the support room TV |
| Board meeting deck | Sana | Jun 2025 | the quarterly board pack, with a Story Deck cover for presenting |
| Product usage and adoption | Vivek | Jul 2025 | Auto-reminders 2.0 adoption, feature use, logins per seat |
| Marketing funnel | Ishita | Sep 2025 | leads, MQL to SQL to won, campaign spend and return |
| Feature events overview | Sana | Oct 2026 | the board Ask AI proposed and Sana approved |

Eight charts are certified (ARR, paying accounts, ARPA, logo churn, revenue retention, open pipeline, billings,
outstanding), each with a note on how it is checked.

**Alerts and digests:** failed payments above 12% on a day (Abhay, daily 07:00), open tickets above 60 (Jaya, three
times a day, posts in #support), logo churn above 2.5% in a month (Sana), India West open pipeline below $400k
(Rohan), more than 15 of my accounts at risk (Tanuja); and four digests: Monday SaaS metrics (Sana, PDF), weekly
pipeline review (Aisha, PDF), daily collections list (Pooja, PDF) and support numbers for the morning huddle (Jaya,
to #support).

**Automations:** failed payments to collections every morning (Neeraj), accounts at risk for CSMs every morning
(Neeraj, with a Python step that ranks the accounts to call) and a weekly pipeline snapshot (Aisha), each ending in
an email with a CSV.

**Also:** 16 saved queries in the Query library and 5 verified answers; the Data glossary for all 21 tables of the
seven sources; 5 Python editor scripts (churn model, Auto-reminders 2.0 before and after, collections forecast, and
Sana's two); 20 access rules; 32 Ask AI conversations by 15 people (Sana asked 8), four of them shared.

## Team chat

Ten channels: #general, #revops-data, #leadership (private), #finance-billing, #sales, #customer-success, #support,
#product-growth, #incident-billing-0819 (the outage war room, 19 August 2026) and #churn-taskforce (from October
2026). Plus 15 one-to-one DMs, 3 group DMs and comment threads on all eight team boards. About 1,980 messages from 13
January 2025 to 26 December 2026, with chart cards, @mentions, replies and the alert and digest posts in #support.
Every figure people quote comes from the sample data, so the chat agrees with the boards.

## Who is who

Every account uses the password `Sample-Pass-2026` and an `@quillstack.example` email address. Dates are India time.
Last seen is as of 26 December 2026.

| Person | Job title | Team | Role | Joined | Last seen | Sees |
| --- | --- | --- | --- | --- | --- | --- |
| sana.qureshi | Head of Revenue Operations and Analytics | RevOps & data | admin (owner) | 2025-01-13 | daily | everything; started the workspace |
| neeraj.pawar | Analytics Engineer | RevOps & data | RevOps & Data Engineering + admin | 2025-01-14 | daily | everything; the second admin |
| aisha.shaikh | Revenue Data Analyst | RevOps & data | RevOps & Data Engineering | 2025-01-20 | daily | all data; builds datasets, charts, boards |
| nandita.bhave | Chief Financial Officer | Leadership | Leadership | 2025-01-27 | daily | every board, read only; no customer contacts |
| aditya.rangan | Co-founder and CEO | Leadership | Leadership | 2025-02-03 | 24 Dec | every board, read only; no customer contacts |
| pooja.agrawal | Finance Controller | Finance | Finance | 2025-02-10 | daily | finance data; builds boards, SQL editor |
| harshvardhan.kale | VP Sales | Leadership | Leadership | 2025-03-03 | 24 Dec | every board, read only; no customer contacts |
| rohan.deshmukh | Sales Manager, India West | Sales | Sales Manager | 2025-03-05 | daily | sales rows of India West only |
| shalini.venkatesh | Sales Manager, India South | Sales | Sales Manager | 2025-03-05 | 25 Dec | sales rows of India South only |
| kunal.saxena | Account Executive, India West | Sales | Account Executive | 2025-03-10 | daily | own deals, activities and quota only; no discounts |
| varun.thakkar | Sales Development Rep, India West | Sales | (removed) | 2025-03-10 | 2026-06-12 | left on 12 June 2026, removed by Neeraj on 15 June 2026 10:05 |
| tanuja.rao | Senior Customer Success Manager | Customer success | Customer Success Manager | 2025-04-07 | daily | own book of accounts only |
| jaya.menon | Support Lead | Support | Support | 2025-04-21 | daily | support boards; no customer contacts |
| karthik.subramanian | Support Specialist | Support | Support | 2025-04-21 | 2026-06-30 | sign-in switched off on 30 June 2026 17:20 (six-month sabbatical) |
| farhan.merchant | Sales Manager, South-East Asia | Sales | Sales Manager | 2025-06-02 | daily | sales rows of SEA only |
| mohit.chhabra | Customer Success Manager, North | Customer success | Customer Success Manager | 2025-06-02 | daily | own book of accounts only |
| vivek.natarajan | Product Manager, Reminders | Product | Product | 2025-07-14 | daily | product data; SQL and Python editors; no customer contacts |
| ishita.sen | Head of Growth Marketing | Marketing | Marketing | 2025-09-01 | daily | marketing data; builds charts and boards; no customer contacts |
| abhay.gokhale | Billing and Collections Analyst | Finance | Finance | 2026-01-12 | daily | finance data; SQL editor |
| priyanka.hegde | Account Executive, India South | Sales | Account Executive | 2026-02-09 | daily | own deals, activities and quota only; no discounts |

Two invites are pending: `meghna.pillai@quillstack.example` (Account Executive, sent 22 December 2026) and
`arnav.chopra@quillstack.example` (RevOps & Data Engineering, sent 23 December 2026).

**Sign in as Neeraj, not Sana.** The founder records as Sana, and Askboard keeps one signed-in device per person, so
the scripts never sign in as Sana: admin work is done as Neeraj (`second_admin.py` adds the admin role to Neeraj's
membership), and Sana's own history is written server-side by `history.py`. To see a row rule at work, sign in as
Rohan: every sales chart shows India West only. Tanuja sees only Tanuja's own book on Customer health.

## Roles

| Role | For | Rights in plain words |
| --- | --- | --- |
| Leadership | founders and function heads | view every board and chart, PDF and data exports, Ask AI, read alerts |
| Sales Manager | one sales territory | view, exports, saved queries, manage alerts, make chat channels; row rule: own territory |
| Account Executive | their own deals | view, chart images, read alerts; row rules: own deals, activities and quota; column rule: no discounts |
| Customer Success Manager | a book of accounts | view, exports, manage alerts; row rule: own book on eight datasets |
| Support | the support desk | view, exports, manage alerts, make chat channels |
| Product | product managers | build charts, boards and datasets, SQL editor, Python editor, manage alerts |
| Finance | revenue, billing, collections | build charts, boards and datasets, raw exports, SQL editor, read automations, manage alerts |
| Marketing | campaigns and the funnel | build charts and boards, read saved queries, manage alerts |
| RevOps & Data Engineering | the data team | everything to do with data: sources, datasets, charts, boards, SQL and Python editors, automations, the glossary; reads access rules, members, roles and the Audit trail but can't change them |

Column rule "no customer contact details" hides `contact_email` and `contact_phone` on Accounts, Customer health,
Sales pipeline and Leads from Leadership, Support, Product and Marketing.

## Build it

Run these from `askboard-server`, with the stack up. The api container sees this folder at `/code/demo/quillstack`.
In Git Bash, put `MSYS_NO_PATHCONV=1` in front of each `docker compose exec`.

```bash
docker compose exec -T api python demo/quillstack/generate.py                 # writes /tmp/quillstack in the container
docker compose exec -T api python demo/quillstack/load.py /tmp/quillstack all # Postgres and MySQL
bash demo/quillstack/load_mongo.sh                                            # MongoDB
docker compose exec -T api python -E demo/quillstack/build.py people          # roles, people, invites, preferences
docker compose exec -T -e PYTHONPATH=/code api python demo/quillstack/team_passwords.py
docker compose exec -T -e PYTHONPATH=/code api python demo/quillstack/second_admin.py
docker compose exec -T api python -E demo/quillstack/build.py sources documents datasets labels charts boards \
    rules prove alerts refresh automations sqlwork python glossary
docker compose exec -T api python -E demo/quillstack/facts.py                 # the numbers the chat quotes
docker compose exec -T -e PYTHONPATH=/code api sh -c "cd /code/demo/quillstack && python history.py"
docker compose exec -T -e PYTHONPATH=/code api sh -c "cd /code/demo/quillstack && python backdate.py"
```

- `build.py` signs in as the person who would really do each step, through the API. Each step finds its rows again
  by name first, so a step can run again.
- `history.py` writes the two years of use (chat, Run history, Python runs, Ask AI, automation runs, deliveries,
  leavers, sharing, board views, source upkeep, durations) through Askboard's own functions with the clock set to each
  moment. Its `ai` step uses the scripted model that costs nothing (`DV_AI_FAKE_MODEL=true`), then puts the
  workspace's model back. Run `history.py durations` again after browsing the boards: Askboard writes board loads to
  Run history with no duration.
- `backdate.py` moves everything made on the build day to its date in the story (only Quillstack's rows; never the
  Audit trail, expiry, token or next-run columns). `--dry` shows the changes and rolls back.
- The app keeps 90 days of deliveries, automation runs, Python jobs and source syncs, and 400 days of board views,
  so those start on 28 September 2026 and 20 November 2025. Run history and the Audit trail are kept 1,095 days
  (set in Settings).
- `/tmp/quillstack` goes away when the api container is recreated: run `generate.py` and `facts.py` again first.

## Good to know

- The SQL editor's and Python editor's open tabs live in the browser, so they start empty.
- Ask AI shows its history only when the workspace has an AI key. Quillstack uses the server's key.
- Currencies: every amount column is tagged USD. "Invoices and collections" `total_local` is tagged with each row's
  `currency` (INR, SGD, IDR, MYR, VND, PHP, THB), and the workspace has month-start rates for those and EUR and GBP
  (`../common/fx_demo.py`; see `../README.md`, Currencies).
- Money is in US dollars with Indian number grouping (en-IN), so ARR reads `$96,71,977`.
