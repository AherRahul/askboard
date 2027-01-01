# Bluebird Traders: the demo company

Bluebird Traders is a made-up Indian FMCG wholesale distributor. It has six sales regions, eight warehouses, 31 sales
reps, 162 products, 2,600 retail customers in 40 cities and 76,370 orders from 1 January 2025 to 25 December 2026. These scripts make its data, put
the data in real databases and files, and fill the **Bluebird Traders** workspace (`bluebird-traders.localhost`) the
way a real team would. The result has sources, datasets, every chart type, boards, people in roles, access
rules, alerts, Team chat and automations.

Use this for local development and demos only. Every login below is a sample.

## What the data says

The numbers are generated, but they have stories that the charts can show:

- Diwali peaks in October and November, summer beverages, a monsoon dip, and about 18% growth a year.
- The ordering app launched on 15 March 2025 and grows to about a third of orders.
- The North-East region (Guwahati warehouse) opened on 1 July 2025.
- Floods slow eastern deliveries in July and August 2026, and festive-season delays pull December's on-time rate down.
- Supplier Konkan Agro ran late in August 2026.
- A Crispo snack recall in May 2026 drives returns and support tickets, and Crispo's ratings fall to about 2.2 stars.
- Customers rate a ticket lower the longer it takes to solve: about 4.1 when solved within a day, 2.7 after five days.
- Marketing brings about a quarter of orders. WhatsApp returns about ₹11 for each rupee spent, search about ₹5, Meta
  about ₹3, and trade spend about ₹1.3.
- EBITDA is a thin profit, 1% to 7% of revenue. It is lowest in October and November, when festive discounts cut the
  gross margin.

## Where it lives

| Store | Database or file | Holds |
| --- | --- | --- |
| PostgreSQL (`dataviz-postgres`, port 5434) | `bluebird_sales` | regions, cities, sales reps, customers, products, orders, order items, payments, returns, targets, and the `order_lines` view |
| MySQL (`demo-mysql`, port 3307) | `bluebird_ops` | warehouses, suppliers, purchase orders, stock, shipments |
| MongoDB (`demo-mongo`, port 27018) | `bluebird_engage` | support tickets, app events, product reviews |
| Uploaded files | SQLite, CSV, Excel, JSON | HR records, daily marketing spend, budget against actual (three sheets), the product catalogue |

All three databases have a read-only login, `bluebird_reader` / `Sample-Read-2026`. The workspace connects with it
at `host.docker.internal`.

## Build it

Run these from `askboard-server`, with the stack up (`docker start dataviz-postgres`, then `docker compose up -d`).
The api container sees this folder at `/code/demo/bluebird`.

```bash
docker compose exec -T api python demo/bluebird/generate.py              # writes /tmp/bluebird in the container
docker compose exec -T api python demo/bluebird/load.py /tmp/bluebird all  # Postgres and MySQL
bash demo/bluebird/load_mongo.sh                                         # MongoDB
docker compose exec -T api python demo/bluebird/make_admin.py            # the demo admin, Ananya Krishnan
docker compose exec -T api python -E demo/bluebird/build.py all          # the workspace, through the API
docker compose exec -T api python demo/bluebird/team_passwords.py        # the sample password for the team
```

Askboard copies the MongoDB collections into tables before you can query them, so the `connections` step waits
for that first copy (a minute or two) before it carries on. The generator uses a fixed seed, so it makes the same
company every time. Each build step finds its rows again by
name before it makes anything, so you can run a step again. `build.py` lists its steps at the top of the file.
`/tmp/bluebird` goes away when the api container is recreated: run `generate.py` again before `load.py`.

When the generator changes one of the uploaded files, run `generate.py` and give the connection the new file
(`POST /connections/<id>/upload`, or choose the new file when you edit the connection). Its datasets and charts stay,
and the charts read the new file at once.

## Who is who

Every account uses the password `Sample-Pass-2026` and an `@bluebird.example` email address.

| Person | Role | Sees |
| --- | --- | --- |
| ananya.krishnan | Admin (Head of Analytics) | everything; built the workspace |
| dev.raghavan | Leadership | everything, pay included |
| sanjay.mehta | Sales Leadership | all regions; no pay |
| rohit.malhotra, kavya.iyer, arindam.bose, neha.kulkarni, vikram.choudhary, pranjal.baruah | Regional Sales Manager | sales, customer and receivables rows of the region they head only (North, South, East, West, Central, North-East) |
| meera.pillai, arjun.desai | Finance | budgets, receivables, margins, pay |
| farah.siddiqui, gaurav.sethi | Operations | warehouses, carriers, stock; no pay |
| lakshmi.narayanan | Customer Support | orders and tickets; no cost, margin or pay |
| ishaan.kapoor | Marketing | spend and campaigns; no cost, margin or pay |
| ritika.bansal | Data Analyst | builds charts and datasets; no pay |
| tanvi.joshi | People and HR | HR records and pay |

To see a row rule at work, sign in as a regional manager. Rohit sees only North on every sales chart.
