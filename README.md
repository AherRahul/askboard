<p align="center">
  <img src="askboard-react/public/brand/askboard-icon.svg" width="72" height="72" alt="Askboard">
</p>

<h1 align="center">Askboard</h1>

<p align="center">
  Connect your data, ask it questions in plain words, and share live boards with your team.
</p>

<p align="center">
  <a href="https://youtu.be/uc54_xUPLPg">Watch the 3-minute tour</a> ·
  <a href="https://youtu.be/4Yv9j8JMqvQ">The full tour</a> ·
  <a href="https://youtu.be/aqYa_iZ7-OA">How we built it</a> ·
  <a href="#run-it-on-your-machine">Run it</a>
</p>

[![Askboard in three minutes](askboard-react/public/site/videos/product-tour.jpg)](https://youtu.be/uc54_xUPLPg)

Askboard is a data visualisation and business intelligence platform. A team connects its databases, apps and
files, explores them with SQL, Python or a plain-language question to AI, turns the answers into charts and
boards, and shares them with the right people, each of whom sees only the rows they are allowed to see.

Askboard isn't hosted yet: you run it on your own machine (steps below). If you'd like help setting it up for
your team, write to **support@algoinsight.io**.

## What it does

**Ask and see**

- **Ask AI** - ask a question about your data in plain words and get the answer with its chart and the query
  behind it. Every AI request is kept in a log. It can also read PDFs you add as documents.
- **Charts** - 35 chart types, from bars, lines and pivots to maps, cohorts, chord diagrams and 3D.
- **Boards** - arrange charts on a grid with filters, then share a board by public link, embed it, export it as a
  PDF or CSVs, or put it on a TV screen.
- **Team chat** - channels and mentions next to the data; a chart shared in chat shows each reader their own rows.

**Data**

- **Sources** - 11 databases and warehouses (PostgreSQL, MySQL, MariaDB, Microsoft SQL Server, Oracle, MongoDB,
  Snowflake, Google BigQuery, Amazon Redshift, Amazon Athena and ClickHouse), app connectors that sync on a
  schedule (Google Sheets, Google Forms, Excel in OneDrive or SharePoint, TallyPrime and Tally forms) and file
  uploads (CSV, Excel, JSON, Parquet and SQLite).
- **Datasets** and the **Data glossary** - a table or a query with typed, profiled columns and agreed meanings.
- **SQL editor** - queries in each database's own dialect, with the **Query library** for saved queries and
  **Run history** for everything that ran.
- **Python editor** - pandas, NumPy, SciPy, scikit-learn, statsmodels, Polars, Matplotlib, seaborn and Plotly,
  each script running in its own sandbox container.

**Automate**

- **Alerts and digests** - watch a number on a schedule and send it to email, Slack, WhatsApp or team chat.
- **Automations** - multi-step workflows that run on a schedule.

**Team and security**

- **Team and roles**, and **access rules** that limit rows and columns by person or role.
- Two-step sign-in, an audit trail, encryption keys with rotation, and one signed-in device per account.
- **Currencies** - store money in any currency and read a board in another, with exchange rates.

**AI connectors**

- A built-in MCP server lets Claude, Claude Code, ChatGPT, Gemini and Gemini CLI work with your Askboard data,
  through a personal key or a browser sign-in, never with more rights than the person who connected it.

## How AI helps

- **Ask AI** runs on Claude with your organisation's own Anthropic key. The key is encrypted, never sent back to
  the browser, and its requests are billed to your own Anthropic account.
- **AI connectors** let the AI tools your team already uses query Askboard directly, instead of someone copying
  data into a chat.
- In local development a scripted stand-in model answers without any key, so Ask AI can be tried without one.

## Videos

Every feature has a short walkthrough on YouTube.

| Video | Length |
| --- | --- |
| [Askboard in three minutes](https://youtu.be/uc54_xUPLPg) | 3:04 |
| [Sources: where the data comes from](https://youtu.be/qIbcprzg1Lw) | 3:02 |
| [SQL editor, Query library and Run history](https://youtu.be/g0Ntj_vpIeU) | 2:36 |
| [Datasets and the Data glossary](https://youtu.be/rfRuPmxU3UE) | 3:05 |
| [Charts: from a dataset to a saved chart](https://youtu.be/9-NtN7oUBpk) | 2:29 |
| [Boards: from a saved chart to a published board](https://youtu.be/VrR0I2HpOEc) | 2:59 |
| [Sharing: a public link, a PDF, CSVs and a TV](https://youtu.be/dBrpTuPRZgw) | 3:56 |
| [Ask AI: plain-language questions, checked answers and the AI log](https://youtu.be/RaM7mJezwx4) | 3:40 |
| [AI connectors: Claude Code working with your data](https://youtu.be/tRJ-4Ke04g4) | 3:45 |
| [Alerts and automations](https://youtu.be/F0dhc5tUCos) | 3:23 |
| [Python editor: from a SQL query to an answer in five lines](https://youtu.be/aZy_pGc20iQ) | 2:52 |
| [Team, roles and access rules](https://youtu.be/arD0GLCzI3o) | 2:46 |
| [Team chat: a mention, a shared chart, each reader's own rows](https://youtu.be/RQ-ieL-95YM) | 2:22 |
| [Currencies: read a board in dollars](https://youtu.be/6LCBodyUgvI) | 2:21 |
| [Askboard, start to finish](https://youtu.be/4Yv9j8JMqvQ) | 40:55 |
| [How we built Askboard](https://youtu.be/aqYa_iZ7-OA) | 10:06 |

## How it is built

```mermaid
flowchart LR
  B[Browser] --> W["Web app<br/>React + Vite"]
  W -- "/api" --> A["API<br/>FastAPI"]
  A --> PG[("PostgreSQL<br/>workspaces, charts, boards")]
  A --> R[("Redis<br/>queues, rate limits")]
  R --> Q["Celery workers<br/>SQL, imports, alerts, exports"]
  A --> S[("Parquet files<br/>read with DuckDB")]
  Q -. read-only .-> D[("Your databases<br/>and apps")]
  A -. read-only .-> D
  A --> C["Claude<br/>Ask AI"]
  M["AI clients<br/>Claude, ChatGPT, Gemini"] -- MCP --> A
  A --> P["Python sandbox<br/>Docker containers"]
```

- **Web app** ([askboard-react/](askboard-react/)) - React 18, TypeScript, Vite, Tailwind CSS v4, React Router,
  TanStack Query, ECharts for charts (Plotly for the Python editor's output), the Monaco editor, and an API
  client typed from the server's OpenAPI document. The public website and docs are part of the same app.
- **API** ([askboard-server/](askboard-server/)) - Python 3.12, FastAPI, SQLAlchemy 2 and Alembic on PostgreSQL,
  sqlglot to read and check SQL in each dialect, DuckDB and Parquet for uploaded files and synced apps, Celery
  workers on Redis for long jobs, the Anthropic SDK for Ask AI, an MCP server for AI clients, and Playwright with
  Chromium for PDF exports.
- **Isolation** - every workspace's data is scoped in the database layer, and a test walks every route to check
  that one workspace can never read another's.
- **Tests** - pytest for the API; Vitest and Playwright (desktop and a phone screen) for the web app.

## Run it on your machine

You need Docker Desktop and Node.js.

1. Start PostgreSQL for Askboard's own data, and create its databases:

   ```
   docker run -d --name dataviz-postgres -e POSTGRES_USER=dataviz -e POSTGRES_PASSWORD=dataviz -e POSTGRES_DB=dataviz -p 5434:5432 postgres:18.6-alpine
   docker exec dataviz-postgres createdb -U dataviz dataviz_app
   docker exec dataviz-postgres createdb -U dataviz dataviz_test
   ```

2. Start the API. In `askboard-server`, copy `.env.example` to `.env`, then add the keys printed by the first
   command below and run the rest:

   ```
   docker compose run --rm api python -m app.cli generate-keys
   docker compose up -d --build
   docker compose exec api alembic upgrade head
   docker compose exec api python -m app.cli seed
   ```

3. Start the web app. In `askboard-react`:

   ```
   npm install
   npm run dev
   ```

4. Open http://localhost:5173 for the website, or http://app.localhost:5173 to sign in. The seed makes two sample
   workspaces, `bluebird-traders` and `kestrel-labs`, each with `admin@<workspace>.example` and
   `member@<workspace>.example` and the password `Sample-Pass-2026`. Emails (sign-in codes, reset links) land in
   Mailpit at http://localhost:8025.

More detail, including the everyday commands and the tests, is in [askboard-server/README.md](askboard-server/README.md)
and [askboard-react/README.md](askboard-react/README.md).

### Sample companies

[askboard-server/demo/](askboard-server/demo/) builds made-up companies with two years of data, so every feature
has something real-looking to show: Bluebird Traders (a wholesale distributor), Thread & Teak (a shopping app),
Paylark Finance (a lender) and Quillstack (an invoicing SaaS). All of their people, numbers and customers are
invented.

## Contact

Questions, or help setting Askboard up for your team: **support@algoinsight.io**.

---

<p align="center">Askboard by <a href="https://algoinsight.io">AlgoInsight</a>. All rights reserved.</p>
