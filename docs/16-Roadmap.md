# Roadmap — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 02-PRD.md §5 & §11, 17-Backlog.md

## 1. Prinsip Roadmap

- 7 sprint, masing-masing **2 minggu** (±3,5 bulan total sampai MVP+ dashboard).
- Urutan mengikuti prioritas PRD: **pipeline WhatsApp + AI dasar dulu** (Sprint 1–4 = MVP), baru dashboard/RBAC penuh (Sprint 5–6), lalu pengerasan & fitur lanjutan awal (Sprint 7).
- Setiap sprint diakhiri demo yang bisa dijalankan end-to-end — tidak ada sprint yang murni "fondasi tak terlihat".
- Referensi story per sprint ada di 17-Backlog.md (kode E#-S#).

## 2. Ringkasan

| Sprint | Tema | Hasil yang bisa didemokan |
|---|---|---|
| 1 | Fondasi & kerangka | Repo + CI hijau, skema DB inti termigrasi, auth login jalan |
| 2 | Koneksi WhatsApp | Nomor WA outlet ter-pairing, pesan masuk tercatat, echo reply |
| 3 | Balasan AI dasar | Pertanyaan menu/jam/promo dijawab AI dari data outlet, multi-bahasa |
| 4 | Pengerasan MVP | Guardrail teruji, fallback, idempotensi, observability — **MVP selesai** |
| 5 | Admin API lengkap + RBAC | CRUD penuh 4 peran ber-scope, audit log dasar |
| 6 | Dashboard web | UI operator untuk katalog, instance WA, dan percakapan |
| 7 | Pilot & fondasi Fase 2 | Pilot outlet nyata, analytics dasar, spike RAG |

## 3. Detail per Sprint

### Sprint 1 — Fondasi & Kerangka
**Tujuan:** kerangka proyek sesuai arsitektur, siap dibangun di atasnya.

- Setup repo, struktur Clean Architecture (04), CI (ruff+mypy+pytest), Docker Compose dev (09).
- Migrasi Alembic: seluruh tabel inti (06-ERD.md) + seed data demo.
- Auth: login/refresh/me + JWT + rate limit login (07 §3); user SA & TA.
- Backlog: E1 penuh, E2-S1..S3.
- **Exit criteria:** `docker compose up` → login → CRUD tenant/brand/outlet via API oleh SA.

### Sprint 2 — Koneksi WhatsApp
**Tujuan:** pesan WhatsApp nyata masuk dan tercatat benar.

- Integrasi WUZAPI: registrasi instance, pairing QR, status (07 §5, 08 §3).
- Webhook inbound: verifikasi secret, idempotensi `wa_message_id`, Tenant Resolver, simpan conversation/message (08 §1 tanpa AI).
- Balasan uji "echo" untuk validasi jalur outbound.
- Verifikasi kontrak payload WUZAPI nyata (pertanyaan terbuka 07 §9) — **risiko utama sprint ini**.
- Backlog: E6 penuh.
- **Exit criteria:** kirim WA ke nomor outlet demo → pesan tercatat di DB → balasan echo diterima.

### Sprint 3 — Balasan AI Dasar
**Tujuan:** jawaban AI grounded dari data outlet.

- CRUD Menu/FAQ/Promotion via API (pola 07 §4) — cukup scope SA/TA.
- Context Builder + resolusi override brand→outlet (14 §5).
- Integrasi OpenRouter + system prompt v1 + deteksi bahasa (12).
- Histori percakapan (10 pesan) masuk prompt.
- Backlog: E3-S1..S3, E5-S1..S4.
- **Exit criteria:** pertanyaan harga/jam buka/promo dijawab benar dari data; pertanyaan di luar data dijawab "tidak tahu"; balasan mengikuti bahasa penanya.

### Sprint 4 — Pengerasan MVP
**Tujuan:** pipeline layak dipakai orang selain developer. **Akhir sprint = MVP (02-PRD.md §5.1) selesai.**

- Golden test set skenario prompt (12 §5), termasuk uji prompt injection.
- Fallback kegagalan AI/WUZAPI + retry (08 §2); background task untuk balasan (07 §7).
- Rate limit webhook & throttle per pelanggan (07 §8).
- Observability: log terstruktur ber-context, metrik latensi/kegagalan, healthcheck, alert dasar (03 §9, 09 §6).
- Test isolasi multi-tenant menyeluruh (11 §5).
- Backlog: E5-S5..S6, E7-S1.
- **Exit criteria:** demo outlet demo berjalan stabil 1 minggu tanpa intervensi; semua metrik MVP PRD terukur.

### Sprint 5 — Admin API Lengkap + RBAC Penuh
**Tujuan:** 4 peran hidup dengan scope benar.

- Peran BM/OM + tabel assignment + matriks permission penuh (15 §2).
- CRUD users oleh TA; aturan 404-scope di semua endpoint.
- Conversations API read-only (07 §6).
- Audit log aksi tulis (15 §4).
- Backlog: E2-S4..S5, E4 sebagian.
- **Exit criteria:** test otomatis matriks permission per peran hijau; skenario "OM outlet A tidak bisa melihat outlet B" terbukti.

### Sprint 6 — Dashboard Web
**Tujuan:** operator non-teknis bisa bekerja tanpa Postman.

- UI: login, kelola katalog (menu/FAQ/promo) sesuai peran, pairing & status WA, daftar + isi percakapan.
- Stack frontend diputuskan di awal sprint (kandidat: Next.js — keputusan dicatat di 17-Backlog E7).
- Backlog: E7-S2..S5.
- **Exit criteria:** TA melakukan onboarding brand+outlet+menu lengkap tanpa menyentuh API manual.

### Sprint 7 — Pilot & Fondasi Fase 2
**Tujuan:** validasi dengan outlet nyata; buka jalan Fase 2.

- Pilot 1–2 outlet nyata (internal/partner) + feedback loop harian.
- Analytics dasar: volume pesan, rasio "tidak tahu", latensi per outlet (03 §10).
- Spike RAG: prototipe pgvector + chunking di staging (13 §8 langkah 1–3) — timebox, bukan komitmen produksi.
- Keputusan produk tertunda dinaikkan: retensi data, perilaku tenant suspended, kebijakan eskalasi (daftar §12 PRD).
- **Exit criteria:** laporan pilot (apa yang dijawab baik/buruk) + backlog Fase 2 terprioritisasi.

## 4. Sesudah Sprint 7 (Fase 2+, belum dijadwalkan)

RAG produksi (13), handoff ke manusia (F13), analytics lanjutan, RLS Postgres (14 §3), HMAC webhook, SSO/2FA operator, dan — bila keputusan bisnis sudah ada — billing & self-service onboarding. Prioritisasi menunggu hasil pilot Sprint 7.

## 5. Risiko Jadwal

| Risiko | Dampak | Mitigasi |
|---|---|---|
| Kontrak WUZAPI meleset dari asumsi | Sprint 2 molor | Verifikasi payload nyata di minggu pertama Sprint 2 |
| Kualitas jawaban multi-bahasa kurang | Sprint 3–4 iterasi prompt panjang | Golden test sejak Sprint 3; pilih model via benchmark kecil |
| Dashboard scope creep | Sprint 6 membengkak | Batasi ke 4 layar inti; sisanya Fase 2 |
| Satu developer / kapasitas kecil | Semua sprint | Sprint sudah diurut agar tiap sprint tetap menghasilkan demo mandiri |
