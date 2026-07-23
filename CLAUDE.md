# CLAUDE.md — Panduan Pengembangan dengan AI Assistant

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026

Dokumen ini adalah instruksi kerja untuk AI coding assistant (Claude/Claude Code) dan pengembang yang berkontribusi ke repo platform AI Chatbot Restaurant. Letakkan salinannya sebagai `CLAUDE.md` di root repository, berdampingan dengan `AGENTS.md` (versi lengkap — bila keduanya berbeda, AGENTS.md yang menang). Dokumen referensi 01–09 dan 11–17 berada di folder `docs/` repo; slot 10 adalah file ini (`CLAUDE.md`) di root, yang dirujuk dokumen lain sebagai `10-CLAUDE.md`.

## 1. Sumber Kebenaran

- **02-PRD.md adalah sumber kebenaran produk.** Bila ada konflik antara kode, asumsi, atau dokumen lain dengan PRD, ikuti PRD — atau angkat pertanyaannya, jangan putuskan diam-diam.
- Urutan rujukan dokumen: PRD (apa & mengapa) → 03-System-Architecture (komponen) → 04-Clean-Architecture (struktur kode) → 06-ERD + 05-Database-Design (data) → 07-API-Specification (kontrak API) → 12-Prompt-Engineering (perilaku AI).
- Jangan mengarang kebutuhan yang tidak ada di PRD/backlog. Fitur di luar cakupan MVP (02-PRD.md §5) tidak dikerjakan tanpa keputusan eksplisit.

## 2. Aturan Arsitektur (wajib)

- Ikuti **Clean Architecture** 4 lapisan sesuai 04-Clean-Architecture.md: `domain/` tidak boleh mengimpor dari lapisan lain; `application/` hanya bergantung pada `domain/`; detail infrastruktur (SQLAlchemy, WUZAPI client, OpenRouter client) hanya di `infrastructure/`; FastAPI router hanya di `api/`.
- Dependensi selalu mengarah ke dalam. Repository didefinisikan sebagai interface (Protocol/ABC) di domain/application, diimplementasikan di infrastructure.
- Terapkan **SOLID** dan pola **DDD** ringan (entity, value object, repository) — tanpa over-engineering: jangan tambah abstraksi yang belum dibutuhkan use case nyata.

## 3. Aturan Multi-Tenant (tidak bisa ditawar)

- **Setiap query data tenant wajib difilter `tenant_id`** (plus `brand_id`/`outlet_id` sesuai scope) di lapisan repository — bukan hanya di endpoint. Lihat 14-Multi-Tenant-Design.md.
- Resource di luar scope user → kembalikan **404**, bukan 403 (07-API-Specification.md §1).
- Konteks yang dikirim ke AI hanya boleh berisi data outlet yang sedang dilayani — tidak pernah data outlet/tenant lain.
- Jangan pernah menaruh `tenant_id` sebagai parameter yang bisa dikendalikan klien; selalu ambil dari token/context request.

## 4. Standar Kode

Detail di 11-Coding-Standards.md. Ringkasan yang paling sering dilanggar:

- Python 3.12+, **type hints wajib** di semua fungsi publik; mypy strict harus lulus.
- Format & lint: **ruff** (format + check). Tidak ada kode yang di-merge dengan lint error.
- **Test wajib** untuk setiap use case di application layer (pytest, async). Bug fix disertai test regresi.
- Tidak ada secret/kredensial di kode atau log — environment variable saja.
- Pesan error API mengikuti amplop di 07-API-Specification.md; jangan bocorkan detail internal.

## 5. Alur Kerja

- Branch dari `main`, PR kecil dan fokus (satu concern per PR).
- Jalankan slash command `/pre-push` (`.claude/commands/pre-push.md`) sebelum push; jalankan `/update-docs` setiap selesai mengubah kontrak API, skema DB, atau prompt.
- Sebelum menandai selesai: jalankan `ruff check`, `mypy`, dan `pytest` — semuanya hijau.
- Skema DB hanya berubah lewat migrasi Alembic (05-Database-Design.md §7); jangan mengedit migrasi yang sudah ter-apply.
- Perubahan kontrak API harus diperbarui juga di 07-API-Specification.md pada PR yang sama.

## 6. Perilaku AI Chatbot (runtime)

- System prompt dan guardrail mengikuti 12-Prompt-Engineering.md. Jangan melonggarkan guardrail anti-halusinasi demi "jawaban lebih ramah".
- Balasan AI harus dalam bahasa pesan pelanggan (auto-detect, lihat 02-PRD.md F5).
- Kegagalan OpenRouter/WUZAPI tidak boleh membuat pelanggan tanpa balasan — selalu ada fallback (03-System-Architecture.md §4.4).

## 7. Yang Harus Ditanyakan, Bukan Diputuskan Sendiri

- Perubahan skema data hierarki (tenants/brands/outlets) atau aturan override brand→outlet.
- Perubahan kebijakan keamanan (auth, RBAC, penyimpanan kredensial).
- Penambahan dependensi eksternal baru.
- Apa pun yang menyentuh pertanyaan terbuka di 02-PRD.md §12 (pricing, retensi data, kebijakan eskalasi).
