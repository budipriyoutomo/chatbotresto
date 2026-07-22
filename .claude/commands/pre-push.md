---
description: Jalankan seluruh quality gate lokal sebelum push (lint, type check, test, coverage, checklist AGENTS.md)
---

Jalankan quality gate lengkap project ini sebelum push. Kerjakan berurutan dan berhenti pada langkah pertama yang gagal:

1. **Format & lint:** jalankan `ruff format --check .` lalu `ruff check .` di `backend/`. Bila ada pelanggaran yang bisa di-autofix, tawarkan `ruff check --fix` + `ruff format`, lalu jalankan ulang.
2. **Type check:** jalankan `mypy app` di `backend/`. Mode strict untuk `app/domain` dan `app/application` tidak boleh ada error.
3. **Test:** jalankan `pytest --cov=app --cov-report=term-missing` di `backend/`. Semua test harus PASSED.
4. **Coverage gate:** bandingkan hasil coverage dengan minimum per layer di AGENTS.md §3 (domain 90%, application 85%, api 80%, gateways 75%, repositories 75%). Laporkan layer yang di bawah minimum.
5. **Checklist AGENTS.md §11:** periksa diff yang akan di-push terhadap checklist PR:
   - Tidak ada hardcode model AI, API key, atau secret.
   - Tidak ada file `.env` yang ikut ter-commit.
   - Semua AI/WA call lewat gateway port (`AiGateway`/`WhatsappGateway`), bukan inline.
   - Query baru yang menyentuh data tenant punya filter `tenant_id` + test isolasi multi-tenant.
   - Perubahan kontrak API → `docs/07-API-Specification.md` ikut diperbarui di diff yang sama.
   - Perubahan skema DB → ada migrasi Alembic baru (bukan edit migrasi lama).
   - Perubahan template prompt → versi prompt naik + golden test lulus.
6. **Ringkasan:** laporkan hasil tiap langkah dalam format ✅/❌. Bila semua hijau, nyatakan siap push. Bila ada yang merah, jelaskan apa yang harus diperbaiki dan JANGAN menyarankan push.

Argumen tambahan dari user (opsional, mis. nama branch atau scope test): $ARGUMENTS
