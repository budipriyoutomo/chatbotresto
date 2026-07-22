.PHONY: dev up down lint format typecheck test coverage check migrate seed

dev: up  ## alias

up:  ## jalankan seluruh stack lokal
	docker compose up -d

down:
	docker compose down

lint:
	cd backend && ruff check . && ruff format --check .

format:
	cd backend && ruff check --fix . && ruff format .

typecheck:
	cd backend && mypy app

test:
	cd backend && pytest

coverage:
	cd backend && pytest --cov=app --cov-report=term-missing

check: lint typecheck coverage  ## quality gate lengkap — jalankan sebelum push (= /pre-push)
	@echo "✅ Semua quality gate lulus"

migrate:
	cd backend && alembic upgrade head

seed:
	cd backend && python -m app.infrastructure.db.seed
