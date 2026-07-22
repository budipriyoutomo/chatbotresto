---
description: Sinkronkan docs/ (dan AGENTS.md/CLAUDE.md/FlowMessage.md bila relevan) dengan perubahan kode yang sudah diimplementasi tapi belum terdokumentasi. TIDAK commit.
---

Update dokumen konteks produk/teknis project ini berdasarkan perubahan yang BELUM tercermin di dalamnya. **JANGAN commit/push** — user yang review & commit sendiri.

**HEMAT TOKEN:** cek `--stat` dulu sebelum baca diff penuh; baca hanya file yang relevan dengan delta yang doc-worthy; jangan buka dokumen yang di luar scope.

## 1. Tentukan base per dokumen target

Dokumen bisa drift dengan kecepatan berbeda — satu doc terakhir disentuh beberapa sesi lalu, doc lain baru kemarin — jadi sinkronkan tiap doc dari commit TERAKHIR ia diubah, bukan dari satu base bersama (mis. `main`). Ini menangkap seluruh delta yang terakumulasi sejak dokumen itu terakhir disentuh, termasuk dari sesi-sesi sebelumnya:

```bash
for doc in docs/04-Clean-Architecture.md docs/05-Database-Design.md docs/06-ERD.md \
           docs/07-API-Specification.md docs/08-Sequence-Diagram.md docs/09-Deployment.md \
           docs/12-Prompt-Engineering.md docs/15-RBAC.md FlowMessage.md; do
  base=$(git log -1 --format=%H -- "$doc")
  [ -z "$base" ] && base=$(git rev-list --max-parents=0 HEAD)
  echo "== $doc (base: $base) =="
  git diff "$base" --stat -- backend frontend AGENTS.md ":(exclude)$doc"
done
```

Kalau `$ARGUMENTS` berisi scope tertentu (mis. "api", "db", "prompt"), fokus hanya ke dokumen yang relevan dari daftar di atas dan skip sisanya.

## 2. Identifikasi delta yang doc-worthy

Dari tiap `--stat`, baca diff penuh HANYA untuk file yang relevan dengan domain dokumen tersebut (lihat pemetaan §3). Delta doc-worthy = mengubah kontrak/perilaku yang terdokumentasi:

- Endpoint, schema Pydantic, atau error code baru/berubah/dihapus.
- Kolom/tabel/index DB baru atau berubah; migrasi Alembic baru.
- Struktur folder, use case, atau port baru di Clean Architecture.
- Template prompt atau guardrail AI berubah.
- Alur pipeline pesan (webhook → context builder → AI → balasan) berubah.
- Aturan RBAC/permission per peran berubah.
- Konfigurasi deploy/env var berubah.
- Entri di section **"Pertanyaan Terbuka"** salah satu dokumen yang baru KETUTUP oleh perubahan ini.

Abaikan: refactor internal tanpa perubahan kontrak, rename variabel lokal, bugfix yang tidak mengubah behavior terdokumentasi, perubahan test-only (kecuali menyingkap business rule yang belum pernah tertulis).

## 3. Pemetaan perubahan → dokumen

- Router/endpoint/schema Pydantic berubah → `docs/07-API-Specification.md` (endpoint, amplop response, error codes, matriks RBAC §2).
- Model ORM/migrasi Alembic berubah → `docs/06-ERD.md` (definisi tabel/kolom/index) dan `docs/05-Database-Design.md` (konvensi/strategi bila relevan).
- Use case/ports/struktur folder berubah → `docs/04-Clean-Architecture.md`.
- Template prompt/guardrail berubah → `docs/12-Prompt-Engineering.md` (naikkan versi template, catat perubahan).
- Alur pipeline pesan berubah → `docs/08-Sequence-Diagram.md` dan `FlowMessage.md` di root.
- Aturan permission berubah → `docs/15-RBAC.md` (matriks §2).
- Konfigurasi deploy/env var berubah → `docs/09-Deployment.md` §3 dan contoh env di `AGENTS.md` §5.
- Scope/prioritas fitur berubah → **TANYA dulu ke user** sebelum mengubah `docs/02-PRD.md`, `docs/16-Roadmap.md`, `docs/17-Backlog.md` — dokumen produk bukan milik developer.

## 4. Update — edit bedah, JANGAN tulis ulang

- Pertahankan gaya dan struktur yang sudah ada di tiap dokumen (heading, format tabel, bahasa Indonesia); edit hanya bagian yang berubah, jangan tulis ulang bagian yang tidak tersentuh.
- Kalau delta menutup salah satu entri "Pertanyaan Terbuka" di dokumen terkait, update atau hapus entri itu — catat di ringkasan, jangan hapus diam-diam.
- Migrasi Alembic baru → pastikan referensi skema di `docs/06-ERD.md` konsisten dengan file migrasi terbaru di `backend/app/infrastructure/db/migrations/`.
- Cek konsistensi silang: pastikan `AGENTS.md` dan `CLAUDE.md` tidak jadi bertentangan dengan dokumen yang baru diubah — keduanya harus selalu sinkron, `AGENTS.md` yang menang bila beda (lihat pembuka `AGENTS.md`).

## 5. Laporkan (jangan commit)

- Delta apa yang ditemukan per dokumen (atau "sudah sinkron, tidak ada yang perlu diupdate") — sebutkan juga dokumen yang di-skip karena tidak ada perubahan sejak base-nya.
- Section mana yang diedit, ringkas.
- Entri "Pertanyaan Terbuka" yang ditutup/dihapus.
- Hal yang butuh keputusan user: delta ambigu (masuk dokumen mana), atau menyentuh PRD/Roadmap/Backlog yang perlu approval eksplisit.
- Tegaskan: **tidak ada commit/push** dilakukan.

Scope dari user (opsional): $ARGUMENTS