# Askboard - API

The API of Askboard: Python, FastAPI, SQLAlchemy and Alembic on PostgreSQL, with Redis for rate limits, caching and the Celery job queues. It serves every feature of the app, the MCP server for AI clients and the Python editor's sandbox. The [main README](../README.md) describes each feature.

Everything runs in Docker, so the only things you need are Docker Desktop and the shared Postgres container.

## First time

1. Start PostgreSQL for the app's own data (skip if `dataviz-postgres` is already running):

   ```
   docker run -d --name dataviz-postgres -e POSTGRES_USER=dataviz -e POSTGRES_PASSWORD=dataviz -e POSTGRES_DB=dataviz -p 5434:5432 postgres:18.6-alpine
   ```

2. Create the app database and the test database:

   ```
   docker exec dataviz-postgres createdb -U dataviz dataviz_app
   docker exec dataviz-postgres createdb -U dataviz dataviz_test
   ```

3. Make the secrets. Copy `.env.example` to `.env` if you have no `.env` yet, then run the command below and paste its two lines (`DV_SECRET_KEY`, `DV_KEYS`) into `.env`:

   ```
   docker compose run --rm api python -m app.cli generate-keys
   ```

4. Start the stack, create the tables and add the sample workspaces:

   ```
   docker compose up -d --build
   docker compose exec api alembic upgrade head
   docker compose exec api python -m app.cli seed
   ```

The seed prints two made-up workspaces (Bluebird Traders and Kestrel Labs), an admin and a member in each, and the shared sample password.

## What runs where

| Service | Address |
|---|---|
| API | http://localhost:8000/api/v2 (health check at `/api/v2/health`) |
| API docs (Swagger) | http://localhost:8000/api/v2/docs, schema at `/api/v2/openapi.json` |
| Mailpit (every email the API sends, unless `.env` names a real SMTP server - see `.env.example`) | http://localhost:8025 |
| Redis | localhost:6380 |
| PostgreSQL | localhost:5434, databases `dataviz_app` and `dataviz_test` |

The browser reaches the API through the web app's dev server on port 5173: the root address is `app.localhost:5173` and each workspace has its own, such as `bluebird-traders.localhost:5173`. The API tells workspaces apart by that address.

## Everyday commands

```
docker compose up -d                                   start (the API reloads on code changes)
docker compose logs -f api                             follow the API log
docker compose exec api pytest                         run the tests (uses dataviz_test, rebuilt each run)
docker compose exec api ruff check app tests alembic   lint
docker compose exec api ruff format app tests alembic  format
docker compose exec api mypy                           type-check
docker compose exec api alembic revision --autogenerate -m "what changed"
docker compose exec api python -m app.cli rotate-keys  re-encrypt stored secrets with the newest key
docker compose down                                    stop
```

The `Makefile` has the same shortcuts (`make up`, `make test`...) for machines that have `make`.

## How it is put together

- `app/api/` - the routes. All of them live under `/api/v2` and reply `{"success": true, "data": ...}` or `{"success": false, "error": {"code", "message", "details", "request_id"}}`. Every reply carries an `X-Request-ID` header.
- `app/services/` - sign-up, codes, sessions, accounts, workspace numbers and settings.
- `app/models/` - SQLAlchemy models. A model that mixes in `OrgScoped` belongs to one workspace, and every query on it is limited to the signed-in workspace automatically. A query with no workspace set fails rather than returning everything (see `app/db.py`).
- `app/core/` - the building blocks: envelopes, errors, request ids, hosts, passwords (argon2id), tokens, encryption (AES-256-GCM with a key ring), rate limits, mail, logging.
- `alembic/versions/` - the database migrations.
- `tests/` - pytest. `tests/test_isolation.py` walks every route and checks that one workspace's session gets nothing from another's. A new route fails that test until it is listed there.

Sessions use three cookies: `dv_access` (15 minutes), `dv_refresh` (sent only to `/api/v2/auth`, replaced on every refresh) and `dv_device` (for the sign-in lockout). Changing requests need the `X-CSRF-Token` header that sign-in and refresh return. One device at a time: a new sign-in signs the person out elsewhere.
