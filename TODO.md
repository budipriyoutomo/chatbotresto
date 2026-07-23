# TODO — AI Chatbot Restaurant Platform

Todolist kerja. Turunan dari `docs/16-Roadmap.md` (jadwal) + `docs/17-Backlog.md` (urutan Fase).
Sumber kebenaran tetap dua dokumen itu — file ini cuma papan kerja harian.

Legenda: `[ ]` belum · `[~]` jalan · `[x]` selesai · `(M)` MVP · `(2)` dashboard/RBAC · `(3)` lanjutan.

---

## Sprint 1 — Fondasi & Kerangka `[~]` (kode selesai; sisa: verifikasi ber-Docker + docs)
Exit: `docker compose up` → login → CRUD tenant/brand/outlet via API oleh SA.

### E1 — Auth & Fondasi
- [~] **E1-S1** (M) Kerangka Clean Architecture + CI + compose dev
  - [x] Scaffold `backend/` struktur 4 lapisan (04 §4)
  - [x] `pyproject.toml` — uv, py3.12, ruff (E,F,I,B,UP,S), mypy strict, pytest-cov
  - [x] Test pertama + `/healthz` (RED→GREEN), quality gate lokal hijau
  - [x] `Dockerfile` backend (entrypoint: alembic upgrade → uvicorn) + `.env.example`
  - [x] CI workflow `.github/workflows/ci.yml` (ruff+mypy+pytest+pip-audit+build)
  - [x] `/update-docs`: 07 (healthz + pemetaan error + aturan scope list), AGENTS/09 (env auth + `INTERNAL_ERROR`), 04 (struktur folder aktual), 06 (embedding ditunda), 15 (status peran MVP), CLAUDE.md
  - [ ] Verifikasi CI hijau di GitHub (push pertama)
- [~] **E1-S2** (M) Skema DB inti termigrasi + seed demo
  - [x] ORM model **semua** tabel `docs/06-ERD.md` (13 tabel; embedding pgvector ditunda)
  - [x] Setup Alembic (`infrastructure/db/migrations/`) + migrasi awal `0001_initial`
  - [x] Seed 1 tenant / 2 brand / 3 outlet / 1 user per peran (`app.infrastructure.db.seed`)
  - [x] Test integrasi repository (testcontainers) + **test isolasi multi-tenant** (Docker-gated)
  - [ ] Verifikasi `alembic upgrade head` bersih + `make migrate`/`make seed` (butuh Postgres/CI)
- [x] **E1-S3** (M, F7) Login/refresh/me + JWT
  - [x] `AuthenticateUser` + `RefreshAccessToken` + `GetCurrentUser` use case (TDD)
  - [x] argon2 hash, JWT HS256, rate limit login 5/15mnt (in-memory MVP), 401 generik (07 §3)
  - [x] User SA & TA bisa login (e2e hijau)
- [x] **E1-S4** (M, F7) Semua endpoint terproteksi auth kecuali login & webhook
  - [x] Dependency `get_current_context` dari JWT; endpoint tanpa token → 401 (e2e)

### E2 — Tenant/Brand/Outlet (bagian Sprint 1)
- [x] **E2-S1** (M) CRUD tenant oleh SA — slug unik global, soft delete (pola 07 §4)
- [x] **E2-S2** (M, F10) CRUD brand dalam tenant — slug unik per tenant (409), scope tenant
- [x] **E2-S3** (M, F10) CRUD outlet + jam buka & timezone — validasi opening_hours, default Asia/Jakarta

**Status quality gate lokal:** ruff ✅ · mypy strict ✅ · pytest 109 passed / 5 skipped (integrasi Docker-gated) ✅ · coverage 85%.
**Belum terverifikasi (butuh Docker/Postgres, jalan di CI):** `alembic upgrade head`, test integrasi repo+seed, `docker compose up` smoke.

---

## Sprint 2 — Koneksi WhatsApp `[ ]`
Exit: kirim WA ke nomor outlet demo → tercatat di DB → balasan echo diterima.
⚠️ Risiko utama: verifikasi kontrak payload WUZAPI nyata (minggu pertama).

### E6 — WhatsApp Integration
- [ ] **E6-S1** (M, F1) Daftar & pairing nomor WA outlet via QR — token terenkripsi, 1 outlet=1 instance (08 §3)
- [ ] **E6-S2** (M, F1) Webhook WUZAPI aman & idempoten — secret per instance (401 salah), duplikat `wa_message_id` diabaikan, 200 cepat + async
- [ ] **E6-S3** (M, F2) Resolve pesan → outlet/tenant benar — lookup phone_number, nomor asing di-log & abaikan
- [ ] **E6-S4** (M, F1) Kirim balasan via WUZAPI + retry/backoff
- [ ] **E6-S5** (M) Status koneksi instance + alert disconnected > 5 mnt (09 §6)
- [ ] **E6-S6** (M) Throttle balasan per pelanggan (07 §8)
- [ ] Balasan echo (validasi jalur outbound)

---

## Sprint 3 — Balasan AI Dasar `[ ]`
Exit: harga/jam/promo dijawab benar dari data; di luar data → "tidak tahu"; balasan ikut bahasa penanya.

### E3 — Katalog (scope SA/TA di MVP)
- [ ] **E3-S1** (M) CRUD menu level brand + override outlet — `outlet_id NULL`=default, override by name (14 §5)
- [ ] **E3-S2** (M) CRUD FAQ — sort order, filter is_active
- [ ] **E3-S3** (M) CRUD promo berjangka — validasi starts<ends, `?active=true` pakai tz outlet

### E5 — AI Pipeline (dasar)
- [ ] **E5-S1** (M, F3) Build konteks outlet (profil+menu+FAQ+promo) — override ter-resolve, promo per tz, item habis berlabel
- [ ] **E5-S2** (M, F4) Panggil OpenRouter via `AiGateway` + prompt v1 + histori 10 pesan (temp 0.3, timeout 30s)
- [ ] **E5-S3** (M, F5) Balas dalam bahasa pesan pelanggan — uji id/en + 1 bahasa lain, `detected_language` tercatat
- [ ] **E5-S4** (M, F4) Di luar data → "tidak tahu" + kontak outlet — golden test 12 §3

### E4 — Percakapan (bagian dasar)
- [ ] **E4-S1** (M, F6) Catat conversation & message — find-or-create `(outlet_id, customer_phone)`, arah in/out
- [ ] **E4-S3** (M, F6) Metadata AI per balasan — `ai_model`, `ai_latency_ms`

---

## Sprint 4 — Pengerasan MVP `[ ]` → **akhir sprint = MVP selesai**
Exit: demo stabil 1 minggu tanpa intervensi; semua metrik MVP terukur.

- [ ] **E5-S5** (M) Fallback saat AI/WUZAPI gagal — retry 2x, pesan fallback ber-bahasa, metrik `ai_failure` (08 §2)
- [ ] **E5-S6** (M, F4) Kebal prompt injection dasar — golden test injection (12 §1.5)
- [ ] Golden test set skenario prompt lengkap (12 §5)
- [ ] Background task balasan (07 §7) + retry (08 §2)
- [ ] Rate limit webhook & throttle per pelanggan (07 §8)
- [ ] Pindahkan login throttle dari in-memory ke Redis — utang teknis Sprint 1 (`infrastructure/security/login_throttle.py`), syarat backend benar-benar stateless (AGENTS §10 #14)
- [ ] **E7-S1** (M) Observability — log terstruktur ber-context, metrik latensi/kegagalan, `/healthz` cek DB, alert dasar
- [ ] Test isolasi multi-tenant menyeluruh (11 §5)

---

## Sprint 5 — Admin API Lengkap + RBAC Penuh `[ ]`
Exit: test matriks permission per peran hijau; "OM outlet A tak lihat outlet B" terbukti.

- [ ] **E2-S4** (2, F9) CRUD user tenant + assignment BM/OM — TA tak bisa buat SA, assignment dalam tenant (15 §1)
- [ ] **E2-S5** (2, F9) Tegakkan matriks permission 4 peran — scope violation → 404 (15 §2)
- [ ] **E3-S4** (2, F8) OM kelola katalog lokal outlet sendiri saja (15 §2)
- [ ] **E4-S2** (2, F6) Conversations API read-only — sort last_message_at (07 §6)
- [ ] Audit log aksi tulis (15 §4)

---

## Sprint 6 — Dashboard Web `[ ]` (frontend mulai di sini)
Exit: TA onboarding brand+outlet+menu lengkap tanpa sentuh API manual.

- [ ] Scaffold `frontend/` — Next.js App Router + TS, `src/lib/api.ts` (semua fetch lewat sini)
- [ ] **E7-S2** (2, F9) Login + navigasi sesuai peran — tampilkan hanya scope user
- [ ] **E7-S3** (2, F8) Kelola katalog lewat UI — 4 layar inti, validasi = API
- [ ] **E7-S4** (2, F1) Pairing & pantau nomor WA lewat UI — QR + status real-time
- [ ] **E7-S5** (2, F6) Baca percakapan lewat UI — read-only + pencarian sederhana

---

## Sprint 7 — Pilot & Fondasi Fase 2 `[ ]`
Exit: laporan pilot + backlog Fase 2 terprioritisasi.

- [ ] Pilot 1–2 outlet nyata + feedback loop harian
- [ ] **E7-S6** (3, F12) Analytics dasar — volume, rasio "tidak tahu", latensi per outlet (03 §10)
- [ ] Spike RAG — prototipe pgvector + chunking di staging, timebox (13 §8 langkah 1–3)
- [ ] Naikkan keputusan tertunda — retensi data, tenant suspended, kebijakan eskalasi (PRD §12)

---

## Icebox (belum dijadwalkan — 17-Backlog)
- Eskalasi/handoff ke manusia + balas manual dari dashboard (F13)
- Billing, kuota, self-service signup (nunggu model bisnis, PRD §12)
- Multi-channel: IG/Telegram/web widget
- Pemesanan transaksional + integrasi POS
- RLS Postgres, HMAC webhook, SSO/2FA
- Custom role per tenant (15 §5)
- **E5-S7** (3, F11) RAG retrieval dari knowledge documents (13 §5)
