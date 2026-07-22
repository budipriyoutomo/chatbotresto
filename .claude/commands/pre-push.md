---
description: Pre-push gate — jalankan quality gate & cek backward-compatibility sesuai scope perubahan, lalu laporkan. TIDAK commit/push.
---

Jalankan pemeriksaan pra-push untuk project ini. **JANGAN commit/push** — user yang melakukannya setelah review.

**HEMAT TOKEN:** lihat diff dulu, jalankan HANYA cek yang relevan dengan area yang berubah, jangan eksplor file yang tak tersentuh.

## 1. Lihat scope perubahan

- `git status` dan `git diff --stat` (staged + unstaged) → tentukan apakah `backend/`, `frontend/`, `docs/`, atau file config (`Makefile`, `docker-compose.yml`, `.claude/`, `.agents/`) yang berubah. Langkah di bawah menyesuaikan scope ini — skip yang tidak relevan.

## 2. Backend berubah (`backend/**`) → quality gate + backward-compat

- **Lint & format:** `cd backend && ruff check . && ruff format --check .` — bila ada pelanggaran yang bisa di-autofix, tawarkan `ruff check --fix . && ruff format .`, lalu jalankan ulang.
- **Type check:** `cd backend && mypy app` — mode strict di `app/domain` dan `app/application` tidak boleh ada error (11-Coding-Standards.md §2).
- **Test:** `cd backend && pytest --cov=app --cov-report=term-missing` (setara `make check` tanpa lint/typecheck bila ingin sekaligus). Semua test harus PASSED.
- **Coverage per layer** (AGENTS.md §3): domain 90%, application 85%, api 80%, gateways/repositories 75%. Laporkan layer yang di bawah minimum — jangan block otomatis, cukup tandai ❌ dan minta konfirmasi user bila penurunan drastis (11 §5).
- **Backward-compat & anti-pattern check** — grep/scan HANYA pada file yang berubah, bukan seluruh repo:
  - Router memanggil repository/ORM langsung, atau `application/use_cases/**` mengimpor `fastapi`/`sqlalchemy` → pelanggaran Clean Architecture (04-Clean-Architecture.md §7).
  - Query/repository baru yang menyentuh data tenant tanpa filter `tenant_id`, atau tanpa test isolasi multi-tenant yang menyertainya (11-Coding-Standards.md §5, AGENTS.md §3).
  - Endpoint yang berubah bentuk response tanpa update `docs/07-API-Specification.md` di diff yang sama.
  - Scope violation (akses resource tenant/brand/outlet lain) harus tetap 404, bukan 403 — cek endpoint yang berubah tidak membalik aturan ini.
  - Model AI hardcode (harus dari `OPENROUTER_DEFAULT_MODEL`), API key, atau secret lain ter-tulis literal di kode yang berubah.
  - File `.env` (bukan `.env.example`) ikut ter-staged.
  - AI/WhatsApp call langsung (bukan lewat port `AiGateway`/`WhatsappGateway`) di kode yang berubah.
- **Migrasi DB:** bila `backend/app/infrastructure/db/models/**` berubah, pastikan ada migrasi Alembic **baru** di diff (bukan edit migrasi lama yang sudah pernah di-apply).

## 3. Frontend berubah (`frontend/**`, relevan mulai Sprint 6)

- `cd frontend && npx tsc --noEmit` lalu `npx eslint <file yang berubah>`. Untuk perubahan besar/berisiko, `npm run build`.
- Fetch API tidak boleh langsung di component — harus lewat `src/lib/api.ts` (AGENTS.md §Frontend).
- Dependency baru di `package.json` → pastikan `package-lock.json` ikut berubah.

## 4. Prompt AI berubah (`docs/12-Prompt-Engineering.md` atau kode context/prompt builder)

- Versi template prompt wajib naik, dan golden test set (12-Prompt-Engineering.md §5) harus lulus — termasuk skenario prompt injection.

## 5. Hanya docs/config yang berubah (tidak menyentuh `backend/` atau `frontend/`)

- Skip semua pengecekan kode di atas.
- Cek cepat: `AGENTS.md` dan `CLAUDE.md` masih sinkron satu sama lain (AGENTS.md menang bila beda) — bila menemukan ketidaksesuaian, **laporkan saja**, jangan edit otomatis (itu tugas `/update-docs`).

## 6. Laporkan (jangan commit)

- Ringkasan tiap cek yang dijalankan dalam format ✅/❌, plus sebutkan cek mana yang di-skip karena di luar scope perubahan.
- Bila ada perubahan kontrak API / skema DB / prompt yang belum tercermin di `docs/`, ingatkan user untuk jalankan `/update-docs` sebelum push (di luar scope command ini).
- Hal yang perlu diputuskan/diperhatikan user sebelum push.
- Tegaskan secara eksplisit: **tidak ada commit/push yang dilakukan.**

Argumen tambahan dari user (opsional, mis. nama branch atau scope test tertentu): $ARGUMENTS
