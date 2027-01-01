# Shortcuts for the development stack. On Windows without make, run the commands after each colon line.

up:
	docker compose up -d --build

down:
	docker compose down

migrate:
	docker compose exec api alembic upgrade head

seed:
	docker compose exec api python -m app.cli seed

test:
	docker compose exec api pytest

lint:
	docker compose exec api ruff check app tests alembic
	docker compose exec api mypy

logs:
	docker compose logs -f api

.PHONY: up down migrate seed test lint logs
