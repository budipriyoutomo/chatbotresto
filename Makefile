# AI Chatbot Restaurant — Makefile
# Referensi: README.md "Mulai", docs/09-Deployment.md, AGENTS.md §9, .claude/commands/pre-push.md

.PHONY: dev backend frontend up up-infra down migrate seed install \
        lint format typecheck test coverage check help

# ── Dev harian: infra via Docker, backend + frontend lokal (hot reload) ──
dev: up-infra
	@echo "🚀 Backend (hot reload) + frontend..."
	@trap 'kill 0' INT TERM EXIT; \
	$(MAKE) backend & \
	$(MAKE) frontend & \
	wait

# Backend saja — FastAPI/uvicorn lokal, hot reload.
# Butuh postgres/redis/wuzapi jalan lebih dulu: `make up-infra`.
backend:
	@echo "🔧 Backend → http://localhost:8000"
	cd backend && uvicorn app.main:app --reload

# Frontend saja — Next.js dashboard (tersedia mulai Sprint 6, lihat docs/16-Roadmap.md).
# Belum ada isinya sebelum Sprint 6 — target ini akan gagal sampai frontend/ discaffold.
frontend:
	@echo "🎨 Frontend → http://localhost:3000"
	cd frontend && npm run dev

# ── Stack penuh via Docker Compose (nginx + app + postgres + redis + wuzapi) ──
# Sesuai README "Mulai" & docs/09-Deployment.md — dipakai untuk validasi end-to-end
# mendekati kondisi deploy, bukan untuk iterasi cepat (rebuild image tiap perubahan).
up:
	docker compose up -d

# Infra saja (tanpa container app) — dipakai `make dev` supaya backend jalan LOKAL
# (hot reload), bukan di dalam container.
up-infra:
	docker compose up -d postgres redis wuzapi

down:
	docker compose down

# ── Database ──
migrate:
	cd backend && alembic upgrade head

# Seed data demo ke database (docs/05-Database-Design.md §7).
seed:
	cd backend && python -m app.infrastructure.db.seed

# ── Install dependencies ──
install:
	cd frontend && npm install
	cd backend && uv sync  # 11-Coding-Standards.md §1: dependensi backend dikelola via uv

# ── Quality gate (lihat .claude/commands/pre-push.md) ──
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

check: lint typecheck coverage  ## quality gate backend — jalankan sebelum push (= /pre-push)
	@echo "✅ Quality gate backend lulus"

# Quality gate frontend (11-Coding-Standards.md §5.1): lint + typecheck + test.
check-frontend:
	cd frontend && npm run check

check-all: check check-frontend
	@echo "✅ Semua quality gate (backend + frontend) lulus"

help:
	@echo "make dev        → backend (hot reload) + frontend lokal, infra via Docker"
	@echo "make backend    → backend saja, lokal, hot reload"
	@echo "make frontend   → frontend saja (Sprint 6+)"
	@echo "make up         → stack penuh via Docker Compose (nginx+app+db+redis+wuzapi)"
	@echo "make up-infra   → infra saja via Docker (postgres+redis+wuzapi), tanpa app"
	@echo "make down       → matikan stack Docker Compose"
	@echo "make migrate    → alembic upgrade head"
	@echo "make seed       → seed data demo ke database"
	@echo "make install    → install dependencies frontend + backend"
	@echo "make check      → quality gate backend (lint+type+test+coverage)"
	@echo "make check-frontend → quality gate frontend (lint+typecheck+test)"
	@echo "make check-all  → keduanya"