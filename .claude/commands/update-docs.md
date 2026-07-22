---
description: Periksa & perbarui dokumen di docs/ agar sinkron dengan perubahan kode terbaru
---

Periksa apakah dokumen di `docs/` masih sinkron dengan perubahan kode terbaru, lalu perbarui yang perlu.

1. **Identifikasi perubahan:** lihat diff terhadap `main` (`git diff main --stat` lalu detail file yang relevan). Bila $ARGUMENTS berisi scope tertentu (mis. "api", "db", "prompt"), fokus ke situ.
2. **Petakan perubahan → dokumen:**
   - Router/endpoint/schema Pydantic berubah → `docs/07-API-Specification.md` (endpoint, amplop response, error codes, matriks RBAC §2).
   - Model ORM/migrasi Alembic berubah → `docs/06-ERD.md` (definisi tabel/kolom/index) dan `docs/05-Database-Design.md` (konvensi/strategi bila relevan).
   - Use case/ports/struktur folder berubah → `docs/04-Clean-Architecture.md`.
   - Template prompt/guardrail berubah → `docs/12-Prompt-Engineering.md` (naikkan versi template, catat perubahan).
   - Alur pipeline pesan berubah → `docs/08-Sequence-Diagram.md` dan `FlowMessage.md` di root.
   - Aturan permission berubah → `docs/15-RBAC.md` (matriks §2).
   - Konfigurasi deploy/env var berubah → `docs/09-Deployment.md` §3 dan contoh env di `AGENTS.md` §5.
   - Scope/prioritas fitur berubah → TANYA dulu ke user sebelum mengubah `docs/02-PRD.md`, `docs/16-Roadmap.md`, `docs/17-Backlog.md` — dokumen produk bukan milik developer.
3. **Perbarui dokumen** yang teridentifikasi. Pertahankan gaya dan struktur yang sudah ada; jangan tulis ulang bagian yang tidak berubah.
4. **Cek konsistensi silang:** pastikan `AGENTS.md` dan `CLAUDE.md` tidak jadi bertentangan dengan dokumen yang baru diubah (keduanya harus selalu sinkron — AGENTS.md menang).
5. **Ringkasan:** laporkan dokumen apa saja yang diubah dan mengapa, serta dokumen yang sengaja TIDAK diubah padahal tersentuh (beserta alasannya).

Scope dari user (opsional): $ARGUMENTS
