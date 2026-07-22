---
name: resto-bot-dev
description: Konvensi wajib project AI Chatbot Restaurant. Gunakan SELALU saat menulis, mereview, atau merefactor kode di repo ini — backend FastAPI (Clean Architecture, multi-tenant, TDD) maupun frontend Next.js. Trigger untuk semua task coding: implement endpoint, buat use case, ubah skema DB, ubah prompt AI, tulis test, review PR.
---

# resto-bot-dev — Konvensi Project AI Chatbot Restaurant

Skill ini merangkum aturan yang TIDAK BOLEH dilanggar saat mengerjakan kode di repo ini. Detail lengkap ada di `AGENTS.md` (root repo) dan `docs/` — baca bagian relevan sebelum implementasi.

## Alur kerja setiap task

1. Baca `AGENTS.md` §2 untuk urutan dokumen referensi; minimal buka dokumen yang menyentuh area task-mu (API → docs/07, DB → docs/06, prompt → docs/12).
2. TDD wajib: tulis test failing dulu (Red), implementasi minimum (Green), lalu refactor. Tidak ada implementasi tanpa test.
3. Sebelum selesai: jalankan `/pre-push`. Setelah mengubah kontrak/skema/prompt: jalankan `/update-docs`.

## Aturan inti (hafalkan)

**Multi-tenant — tidak bisa ditawar:**
- Setiap query data tenant wajib filter `tenant_id` di signature repository.
- `tenant_id` selalu dari JWT/RequestContext, tidak pernah dari input klien.
- Scope violation → HTTP 404 (bukan 403). Keberadaan resource tenant lain tidak boleh bocor.
- Test isolasi tenant wajib untuk setiap repository/query baru.

**Clean Architecture:**
- Dependensi mengarah ke dalam: API → Application → Domain. Infrastructure mengimplementasikan ports.
- Router tidak boleh memanggil repository/ORM langsung; use case tidak boleh mengimpor fastapi/sqlalchemy/SDK.
- AI call hanya lewat port `AiGateway`; WhatsApp hanya lewat `WhatsappGateway`.

**AI & guardrail:**
- Nama model dari env (`OPENROUTER_DEFAULT_MODEL`), tidak pernah hardcode.
- AI hanya menjawab dari DATA OUTLET yang disuntikkan; guardrail anti-halusinasi tidak dilonggarkan.
- Perubahan template prompt = naikkan versi + lulus golden test (docs/12 §5).
- Kegagalan AI tidak boleh membuat pelanggan tanpa balasan — selalu ada fallback.
- Webhook balas 200 cepat; proses AI async. Idempotensi via `wa_message_id`.

**API:**
- Amplop response: `{"data": ..., "meta": ...}` sukses, `{"error": {"code", "message", "details"}}` gagal.
- Error code dari daftar konstanta AGENTS.md §4, bukan string bebas.

**Kualitas:**
- Python 3.12+, type hints wajib, mypy strict di domain/application, ruff bersih.
- Coverage minimum per layer: domain 90%, application 85%, api 80%, gateways/repos 75%.
- Tidak ada secret di kode/log; `.env` tidak di-commit.
- Skema DB hanya berubah lewat migrasi Alembic baru.

## Frontend (Sprint 6+)

- Next.js App Router + TypeScript; component PascalCase, hook `useXxx`, service `xxxService.ts`.
- Semua fetch lewat API client di `src/lib/api.ts` — tidak ada fetch langsung di component.
- UI hanya menampilkan scope user (RBAC dari token); jangan sembunyikan-di-UI-saja — server tetap sumber penegakan.
