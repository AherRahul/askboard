# Thread & Teak: the demo shopping app company

Thread & Teak is a made-up Indian fashion and home shopping app. It sells on Android, iOS and the web, ships from five
fulfilment centres, and has 3,495 products from 607 brands in 33 categories. Between 1 January 2025 and 25 December
2026 it has 28,000 customers in 45 cities and 87,946 orders. These scripts make its data, put the data in real
databases and files, and fill the **Thread & Teak** workspace (`thread-teak.localhost`, slug `thread-teak`) the way
the team would have used Askboard since 3 February 2025. The workspace has sources, datasets, boards, people in
roles, access rules, alerts and digests, Team chat, Ask AI, the SQL and Python editors, automations and shared links.
It also holds almost two years of history for all of these.

Use this for local development and demos only. Every login below is sample data for local development only.

The workspace is on the Enterprise plan with no end date, in Indian rupees, en-IN, Asia/Kolkata. Its financial year
starts in April.

## The company

- **What it sells:** women's and men's fashion, kids wear, footwear, home & living and beauty.
- **Its own labels sit beside other brands.** One of them is Rivet & Row denim.
- **Teak Club** is its loyalty programme.
- **Five fulfilment centres ship the orders:** Bhiwandi (BHW), Gurugram (GGN), Bengaluru (BLR), Kolkata (CCU) and
  Hyderabad (HYD).
- **Askboard has been the analytics team's tool since February 2025:**
  - February: data and leadership, then finance
  - March: supply chain
  - April: growth
  - May: customer care
  - June: the category heads
  - August: product
  - Early 2026: an agency analyst, the returns lead and a third category head joined

## What the data says

The numbers are generated, but they carry stories the charts can show:

- **Sales seasons.** End of Season Sales run in January and July. The Big Festive Sale comes before Diwali (16 October
  to 6 November in 2026), and October 2026 is the biggest month ever.
- **The app redesign.** App version 5.0 came out on 12 March 2026 and lifts conversion on Android and iOS.
- **Payments.** Cash on delivery slowly gives way to UPI.
- **Returns to origin.** Parcels sent cash on delivery come back undelivered (RTO) far more often. RTO eases a little
  after address-check calls start on 1 April 2026.
- **The Hyderabad centre** opened on 2 June 2025 and took Telangana and Andhra Pradesh from Bengaluru.
- **Floods** slow the Kolkata fulfilment centre in July and August 2026.
- **A sizing fault.** Rivet & Row's slim fit denim batch was cut a size small. Orders from 4 May to 20 June 2026 drive
  returns and poor size reviews.
- **Winners and losers.** Home & living grows fastest; kids wear slowly declines.
- **The 2026 festive sale** beat its plan, and the war room board shows it day by day.

## Where it lives

| Store | Database or file | Holds |
| --- | --- | --- |
| PostgreSQL (`dataviz-postgres`, port 5434) | `threadteak_shop` | warehouses, categories, brands, products, customers, coupons, orders, order items, payments, shipments, returns, coupon redemptions, weekly inventory snapshots |
| MongoDB (`demo-mongo`, port 27018) | `threadteak_app` | app sessions with their funnel steps, product reviews, push campaigns |
| Uploaded files | SQLite, Excel, CSV, JSON | support desk tickets and agents (`threadteak_support.sqlite`), marketing spend (`marketing_spend.xlsx`: paid media by day, influencers and offline by month, one sheet each), `influencer_campaigns.csv`, `sale_calendar.json` |
| Source documents | `docs/*.md` | the returns and refunds policy, the cash on delivery and RTO guidelines, the Big Festive Sale 2026 playbook |

Both databases have a read-only login, `threadteak_reader` / `Sample-Read-2026` (sample data for local development
only). The workspace connects with it at `host.docker.internal`.

## Sources

| Source | Type | Connected by, when |
| --- | --- | --- |
| Shop database | PostgreSQL | Meera Iyer, 3 Feb 2025 |
| App analytics | MongoDB, copied every hour | Prakash Iyengar, 5 Feb 2025 |
| Support desk tickets | SQLite upload | Prakash Iyengar, 6 Feb 2025 |
| Sale calendar | JSON upload | Prakash Iyengar, 4 Mar 2025 |
| Marketing spend tracker | Excel upload, three sheets | Prakash Iyengar, 15 Apr 2025 |
| Influencer campaigns | CSV upload | Prakash Iyengar, 13 Jan 2026 |

**Documents.** The "Company playbooks" collection (Meera, 10 Jun 2025) holds the three playbooks. The festive sale
playbook was added on 21 Sep 2026.

**Datasets.** There are 20, by the analysts who built them:
- Shop database: Order lines, Orders, Payments, Shipments, Returns, Customers, Customer cohorts, Stock by warehouse,
  Coupon redemptions, Products, Sales by city, Delivery lanes, Category monthly scorecard
- App analytics: App sessions, Product reviews
- The uploads: Support tickets, Marketing spend, Influencer campaigns, Sale calendar
- Daily sales by category: an automation writes it every morning

Every column has a readable label. The Data glossary describes 7 tables.

## Boards

| Board | Built by, when | For |
| --- | --- | --- |
| Executive overview | Zoya Mirza, 25 Feb 2025 | the month at a glance: GMV, orders, app conversion, delivery, the two-year trend, where customers order from |
| Finance | Neeraj Goyal, 14 Mar 2025 | money in and what it costs to collect, this financial year's GMV build, growth by category group, two what-if sliders for the 2027 plan |
| Supply chain & delivery | Zoya Mirza, 21 Mar 2025 | on-time delivery by centre and lane, RTO by payment type, stock and shipping cost. Warehouse managers see their own centre only |
| Growth & marketing | Varun Saxena, 29 Apr 2025 | spend and return by channel, the paid funnel, creators, new customers |
| Returns & customer experience | Rekha Venkatesh, 20 May 2025 | what customers contact us about, reply times, CSAT, why items come back |
| App & funnel | Aniket Deshpande, 19 Aug 2025 | conversion, the shopping funnel, daily visits, visit length, repeat customers |
| Category performance | Shreya Banerjee, 8 Oct 2025 | three tabs: mix, growth, ranking, brands and products, returns and reviews. Category heads see their own categories only |
| Diwali 2026 sale war room | Zoya Mirza, 14 Oct 2026 | the Big Festive Sale 2026 as it happened, then each sale against plan. Two tabs, a Story Deck, a public link, a lobby embed and the office TV |
| Stock cover by warehouse | Ask AI, approved for Manoj Yadav, 15 Sep 2026 | stock cover and stockouts by warehouse from the Monday counts |

The workspace has 61 charts in all.

## Everything else in the workspace

- **Team chat.** Ten channels:
  - general, leadership, data-requests, supply-chain, growth-marketing, customer-experience, category-team,
    product-app, diwali-2026-war-room
  - big-festive-sale-2025, archived after that sale
  - plus 7 DMs, 3 group DMs, 8 threads and board comments
  - About 1,670 messages from people and 53 alert posts, from 3 Feb 2025 to 25 Dec 2026. There are 551
    notifications, 9 of them unread.
- **Ask AI.**
  - 37 questions in 31 conversations, asked by the team from 12 Mar 2025 to 24 Dec 2026.
  - 4 conversations are shared, and one built a board that went through approval.
  - Ask AI history is per person: each person sees only their own conversations.
  - The workspace uses the server's AI key, set by Meera on 11 Mar 2025.
- **Alerts and digests.** Nine:
  - five alerts: on-time delivery, open tickets, COD share, app conversion, CSAT
  - three digests: Monday executive, supply chain morning, weekly returns and care
  - the war room's two-hourly digest, paused after the sale
  - Their delivery log has about 550 runs: sent, not fired, and one failure.
- **SQL editor.**
  - 17 saved queries (3 of them Meera's) and 5 verified answers.
  - About 2,490 runs in Run history since 4 Feb 2025, slips included. Siddharth's one try on the Shop database is
    refused.
- **Python editor.**
  - 4 saved scripts: COD pincodes most likely to come back (RTO), App 5.0 conversion lift, Rivet & Row size feedback,
    and Meera's festive sale pace.
  - 61 runs, with Zoya's weekly RTO run.
- **Automations.** Three:
  - "Daily sales by category, every morning" at 05:45: runs #315 to #407 shown.
  - "COD orders to call before dispatch": its first run fails on a wrong column and Prakash fixes it the same
    afternoon; 45 runs, the last one the founder's own test of a draft on 26 Dec 2026.
  - "Low stock cover to warehouse managers, Mondays".
  - 151 runs kept (Askboard keeps 90 days), plus 366 dataset imports.
  - The App analytics source has about 2,150 hourly sync runs.
- **Board use.** About 12,200 daily view rows from 23 Nov 2025 (Askboard keeps 400 days), and the war room's public
  link and lobby embed opens. Favorites and 14 saved views are spread across the team.
- **Sharing.** The war room has a public link for the media agency and an embed for the office lobby page. The Bhiwandi
  FC floor screen shows Supply chain & delivery.

## Roles

Askboard's own Admin role is held by Meera Iyer and Prakash Iyengar. The ten team roles:

| Role | Job | Rights in plain words |
| --- | --- | --- |
| Leadership | founders and department heads | every board, PDF exports, alerts and digests, sees who is on the team; no building |
| Finance | finance and FP&A | builds charts, boards and datasets, runs SQL, exports raw data and PDFs, alerts |
| Growth & Marketing | growth, performance marketing, CRM | builds charts and boards, runs SQL, alerts |
| Category Manager | category heads | reads boards, makes charts, exports data, reads saved queries |
| Supply Chain | supply chain team | builds charts and boards, runs SQL, alerts, sees automations |
| Warehouse Manager | fulfilment centre managers | reads boards and exports chart data |
| Customer Experience | customer care | builds charts and boards, runs SQL, exports raw data, alerts |
| Product & App | product managers | builds charts and boards, runs SQL, runs Python scripts, alerts |
| Data Analyst | the analytics team | builds everything, SQL and Python, PDFs, glossary verified answers, sees automations and access rules |
| Data Engineer | data engineering | all the analyst rights plus sources, Python environments, every Python run and automations |

**Access rules**

| Rule | Kind | Covers | Made |
| --- | --- | --- | --- |
| Category heads see their own categories | row rule, on the category head's email | Order lines, Returns, Stock by warehouse, Category monthly scorecard, Product reviews | 30 May 2025 |
| Warehouse managers see their own warehouse | row rule, on the warehouse manager's email | Order lines, Orders, Shipments, Returns, Stock by warehouse, Delivery lanes | 7 Mar 2025 |
| Customer contacts: hidden outside care, finance and supply chain | column rule: customer email and phone | Orders, Customers; for Leadership, Growth & Marketing, Category Manager, Warehouse Manager, Product & App | 7 Mar 2025 |
| Product cost and margin: hidden from teams that don't price | column rule: line cost, gross margin, unit cost | Order lines, Products, Category monthly scorecard; for Growth & Marketing, Customer Experience, Product & App, Warehouse Manager | 11 Apr 2025 |

Anyone covered by a rule on a source's datasets can't query that source directly in the SQL editor. So growth, care
and product run their SQL on the uploads and the App analytics copy.

## People

Emails are `first.last@threadteak.example`. Askboard has no job title field, so titles live here and in `team.py`.

| Person | Job title | Team | Roles | Joined | Sign-in | Sees differently |
| --- | --- | --- | --- | --- | --- | --- |
| Meera Iyer | Head of Data & Analytics | Data | Admin (owner) | 3 Feb 2025 10:05 | on | everything; the founder's own account |
| Prakash Iyengar | Data Engineer | Data | Data Engineer, Admin | 4 Feb 2025 11:15 | on | everything; the second admin |
| Zoya Mirza | Senior Data Analyst | Data | Data Analyst | 10 Feb 2025 10:40 | on | everything but admin pages |
| Harish Kamath | Co-founder & CEO | Leadership | Leadership | 17 Feb 2025 09:30 | on | every board; no customer contacts |
| Lavanya Subramaniam | Chief Financial Officer | Finance | Leadership, Finance | 17 Feb 2025 09:45 | on | every board, plus the Finance rights (SQL, datasets, raw exports) |
| Neeraj Goyal | Finance Manager, FP&A | Finance | Finance | 24 Feb 2025 10:20 | on | customer contacts, cost and margin |
| Manoj Yadav | Head of Supply Chain | Supply Chain | Supply Chain | 3 Mar 2025 10:45 | on | the whole network, with customer contacts |
| Sunil Patil | Warehouse Manager, Bhiwandi FC | Supply Chain | Warehouse Manager | 10 Mar 2025 09:40 | on | Bhiwandi rows only; no contacts, no cost |
| Varun Saxena | Data Analyst, Growth | Data | Data Analyst | 7 Apr 2025 09:50 | on | everything but admin pages |
| Tanya Fernandes | VP, Growth & Marketing | Growth & Marketing | Leadership, Growth & Marketing | 14 Apr 2025 10:00 | on | no contacts, no cost or margin |
| Siddharth Rao | Performance Marketing Manager | Growth & Marketing | Growth & Marketing | 15 Apr 2025 10:30 | on | no contacts, no cost or margin |
| Rekha Venkatesh | Head of Customer Experience | Customer Experience | Customer Experience | 5 May 2025 10:00 | on | customer contacts; no cost or margin |
| Ira Bhattacharya | Category Head, Women's Fashion & Kids | Category | Category Manager | 2 Jun 2025 11:00 | on | Women's fashion and Kids rows only |
| Kunal Ahuja | Category Head, Men's Fashion & Footwear | Category | Category Manager | 2 Jun 2025 11:20 | on | Men's fashion and Footwear rows only |
| Partha Dutta | Warehouse Manager, Kolkata FC | Supply Chain | Warehouse Manager | 16 Jun 2025 10:05 | on | Kolkata rows only; no contacts, no cost |
| Aniket Deshpande | Product Manager, Shopping App | Product | Product & App | 4 Aug 2025 11:30 | on | no contacts, no cost or margin |
| Shreya Banerjee | Category Analyst | Data | Data Analyst | 15 Sep 2025 12:30 | **removed 26 Jun 2026 17:30** | left the company; Shreya's charts and board stay |
| Gautam Rawat | Marketing Analyst (agency contract) | Growth & Marketing | Growth & Marketing | 12 Jan 2026 12:00 | **switched off 31 Jul 2026 18:10** | the agency contract ended |
| Imran Shaikh | Team Lead, Returns & Refunds | Customer Experience | Customer Experience | 9 Feb 2026 10:15 | on | customer contacts; no cost or margin |
| Divya Nair | Category Head, Home & Living and Beauty | Category | Category Manager | 2 Mar 2026 10:10 | on | Home & living and Beauty rows only |

**Pending invitations** (sent, not accepted):
- nandini.rao@threadteak.example, Category Manager, sent 18 Dec 2026 15:20, to join in January as Category Head,
  Beauty.
- farhan.ali@threadteak.example, Warehouse Manager, sent 22 Dec 2026 11:05, for the Warehouse Manager, Hyderabad FC
  post.

All times are India time.

## Logins

Open http://thread-teak.localhost:5173. Every account uses the password `Sample-Pass-2026` (sample data for local
development only).

- **Meera Iyer** (`meera.iyer@threadteak.example`) is the owner admin and the founder's own browser account. Scripts
  never sign in as Meera: Meera's saved queries, script, favorites and views are written server-side.
- **Prakash Iyengar** (`prakash.iyengar@threadteak.example`) is the second admin. Use Prakash to see the admin pages.
- To see what a role or rule hides, sign in as:
  - **Sunil Patil** or **Partha Dutta** for a warehouse's own rows
  - **Ira Bhattacharya**, **Kunal Ahuja** or **Divya Nair** for a category head's own categories
  - **Siddharth Rao** for hidden contacts and cost
- **Gautam Rawat** can't sign in until an admin switches the account back on.

## History: what was written, and how far back

`history.py` writes the past through Askboard's own services. It sets the app's clock to each moment, so every row
carries the date it would really have. `backdate.py` then moves what `build.py` made today to the dates in these
files.

| What | From | Note |
| --- | --- | --- |
| Team chat, board comments, read receipts | 3 Feb 2025 | |
| SQL editor Run history | 4 Feb 2025 | |
| Ask AI conversations | 12 Mar 2025 | |
| Alert and digest runs | each alert's start | |
| Board views | 23 Nov 2025 | Askboard keeps 400 days |
| Automation runs, Python runs, dataset imports, source syncs | 28 Sep 2026 | Askboard keeps 90 days. Python run files are kept 30 days, so older runs show their log but no file |

**Not dated back:**
- The Audit trail. Its entries are re-dated separately, never by these scripts.
- Sign-in sessions and every expiry, token and next-run column.
- Exports, which expire within a day.
- Today's scheduled runs.

## Build it from scratch

Run these from `askboard-server`, with the stack up. The api container sees this folder at `/code/demo/thread_teak`. In
Git Bash, put `MSYS_NO_PATHCONV=1` in front of each command.

```bash
docker compose exec -T api python demo/thread_teak/generate.py            # writes /tmp/thread_teak in the container
docker compose exec -T api python demo/thread_teak/load.py                # PostgreSQL threadteak_shop + reader login
bash demo/thread_teak/load_mongo.sh                                       # MongoDB threadteak_app + reader login
docker compose exec -T api python -E demo/thread_teak/build.py people --as-owner   # once, on an empty workspace
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/team_passwords.py
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/second_admin.py
docker compose exec -T api python -E demo/thread_teak/build.py sources documents datasets labels charts boards rules
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/history.py chat
docker compose exec -T api python -E demo/thread_teak/build.py alerts sql python automations sharing
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/history.py ai
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/history.py meera
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/history.py recent
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/history.py sql
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/history.py runs
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/history.py usage
docker compose exec -T api python -E demo/thread_teak/build.py offboard
docker compose exec -T -e PYTHONPATH=/code api python demo/thread_teak/backdate.py   # always last
```

**Before the first build**, the workspace `thread-teak` must exist with Meera Iyer as its owner.

**Re-running steps:**
- Each `build.py` step finds its rows again by name, and each history stage keys its writes, so a step can run again.
- `backdate.py` sets every date outright, so it can run again too.
- The generator uses fixed seeds and makes the same company every time.
- `/tmp/thread_teak` goes away when the api container is recreated: run `generate.py` again before `load.py`.

## Good to know

- **The SQL and Python editors' open tabs live in the browser** (localStorage), so a fresh browser opens them empty.
  The saved queries, scripts and Run history are all there.
- **Product limits seen while building:**
  - Sources have no description field, and members have no job title field.
  - A chat alert's format must be "none".
  - Fixed since: the alert Delivery log's "To" column now names the chat channel, and pivot and table totals no
    longer add up ratio and percent metrics.
- **Currencies:** amounts are tagged INR, with month-start rates for USD, EUR, GBP, AED and SGD (see
  `../README.md`, Currencies).
- **The COD automation's SQL has a fixed date** (`2026-12-22`). The founder holds a draft of that automation, so it
  was left as it is.
