# AI Chatbot Restaurant Platform

Platform AI chatbot WhatsApp **multi-tenant** untuk grup restoran: pelanggan bertanya lewat WhatsApp (menu, harga, promo, jam buka), AI menjawab otomatis **hanya dari data resmi outlet** — dalam bahasa pelanggan (auto-detect). Hierarki: Tenant → Brand → Outlet.

## Stack

FastAPI (Python 3.12, Clean Architecture) · PostgreSQL (+pgvector) · WUZAPI (WhatsApp gateway) · OpenRouter (LLM) · Redis (opsional) · Next.js (dashboard, Sprint 6) · Docker Compose.

## Mulai

```bash
cp backend/.env.example backend/.env   # isi kredensial
make up                                # jalankan stack
make migrate && make seed              # skema + data demo
make check                             # lint + typecheck + test + coverage
```

## Dokumentasi

- **`AGENTS.md`** — instruksi wajib untuk AI coding assistant (baca dulu sebelum coding).
- **`CLAUDE.md`** — ringkasan instruksi untuk Claude Code.
- **`FlowMessage.md`** — alur pesan end-to-end 1 halaman.
- **`docs/`** — 01-Product-Vision s.d. 17-Backlog; `docs/02-PRD.md` adalah sumber kebenaran produk.

## Konvensi repo

- Slash command: `/pre-push` (quality gate sebelum push), `/update-docs` (sinkronkan docs setelah ubah kontrak/skema/prompt).
- Skill AI assistant: `.agents/skills/` (source of truth) → terpasang di `.claude/skills/` (lihat `skills-lock.json`).
- TDD wajib, coverage minimum per layer di `AGENTS.md` §3.
