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

**Status quality gate lokal (31 Jul 2026):** backend ruff ✅ · mypy strict ✅ · pytest 607 passed, 32 skipped ✅ · coverage 86% tanpa test integrasi.
Frontend: eslint ✅ · tsc ✅ · vitest 36 passed ✅ · `next build` ✅. Jalankan keduanya: `make check-all`.
**Sudah terverifikasi (27 Jul 2026):** 20 test integrasi repo+seed hijau vs Postgres nyata via testcontainers
(`TESTCONTAINERS_RYUK_DISABLED=true pytest tests/integration` — tanpa flag ini ryuk sering gagal port-mapping di Windows).
Skema di test dibuat lewat `Base.metadata.create_all`, **bukan** migrasi.
**Belum terverifikasi:** `alembic upgrade head` bersih, `make migrate`/`make seed`, `docker compose up` smoke, CI hijau di GitHub.

---

## Sprint 2 — Koneksi WhatsApp `[~]` (kode selesai; sisa: verifikasi kontrak WUZAPI nyata + smoke ber-Docker)
Exit: kirim WA ke nomor outlet demo → tercatat di DB → balasan echo diterima.
⚠️ Risiko utama **masih terbuka**: kontrak WUZAPI nyata belum diverifikasi — seluruh asumsi
terkumpul di `wuzapi_gateway.py` + `tests/unit/infrastructure/test_wuzapi_gateway.py`.
Exit sprint baru bisa diklaim setelah smoke test dengan WUZAPI & nomor WA sungguhan.

### E6 — WhatsApp Integration
- [x] **E6-S1** (M, F1) Daftar & pairing nomor WA outlet via QR — token terenkripsi, 1 outlet=1 instance (08 §3)
  - [x] Entity `WhatsappInstance` + VO `phone_number` (normalisasi MSISDN) & `WhatsappStatus`
  - [x] Port `WhatsappGateway` + `WhatsappInstanceRepository` + `SecretGenerator`; use case register/pair/status/list/delete (TDD)
  - [x] `WuzapiGateway` (httpx) — kegagalan → `WhatsappGatewayUnavailable` (503), kontrak dipatok test MockTransport
  - [x] Enkripsi `wuzapi_token` at-rest (Fernet, `ENCRYPTION_KEY`) di lapisan repository; `webhook_secret` digenerate server
  - [x] Endpoint `/whatsapp-instances` (+ `/pair`, `/status`) — token & secret tidak pernah keluar di response
  - [x] Test isolasi tenant repository (Docker-gated) + e2e RBAC/scope 404
  - [ ] ⚠️ Verifikasi kontrak WUZAPI nyata → sesuaikan `wuzapi_gateway.py` + testnya (07 §9)
- [x] **E6-S2** (M, F1) Webhook WUZAPI aman & idempoten — secret per instance (401 salah), duplikat `wa_message_id` diabaikan, 200 cepat + async
  - [x] Entity `Conversation` + `Message` + VO `MessageDirection` + error `WebhookInvalidSecret` (401)
  - [x] Port `ConversationRepository`/`MessageRepository` + `get_by_wuzapi_instance_id`; repo SqlAlchemy
  - [x] Use case `HandleIncomingMessage` (TDD) — verifikasi secret konstan-waktu, dedup, find-or-create, catat inbound
  - [x] Endpoint publik `/webhooks/wuzapi` + BackgroundTask seam (`_process_reply` no-op sampai E6-S4/Sprint 3)
  - [x] Test isolasi tenant conversation + idempotensi UNIQUE (Docker-gated) + e2e (401/duplicate/ignored)
- [x] **E6-S3** (M, F2) Resolve pesan → outlet/tenant benar — resolve via `instance_id`; tenant/outlet dari instance, bukan payload; nomor `from` tak terparse di-log & abaikan
- [x] **E6-S4** (M, F1) Kirim balasan via WUZAPI + retry/backoff
  - [x] Port `WhatsappGateway.send_text` + implementasi `WuzapiGateway` (kontrak dipatok MockTransport)
  - [x] Use case `SendWhatsappReply` — retry 2x exponential backoff (0.5s, 1s); kegagalan final tetap tercatat outbound (`wa_message_id` NULL) + log
  - [x] `WhatsappReplyDispatcher` — BackgroundTask dengan session DB sendiri; error di-log, tidak pernah bocor ke response webhook
- [x] **E6-S5** (M) Status koneksi instance + alert disconnected > 5 mnt (09 §6)
  - [x] Repo `list_disconnected_before` + use case `DetectStaleWhatsappInstances` (threshold 300s; pairing/never-connected ikut terdeteksi)
  - [ ] ⚠️ Pemicu periodik + transport alert nyata (log sink/kanal ops) → menyatu dengan **E7-S1** Sprint 4; sekarang "alert" = log warning
- [x] **E6-S6** (M) Throttle balasan per pelanggan (07 §8) — `InMemoryReplyThrottle`, default 5/60s per nomor, `REPLY_THROTTLE_*`
  - [ ] Pindah ke Redis bersama throttle login — utang teknis Sprint 4 (AGENTS §10 #14)
- [x] Balasan echo (validasi jalur outbound) — `_compose()` di `send_reply.py` adalah titik ganti pipeline AI Sprint 3

---

## Sprint 3 — Balasan AI Dasar `[~]` (semua story kode selesai; sisa: verifikasi dengan model nyata)
⚠️ Belum pernah diuji dengan OpenRouter sungguhan — seluruh kontrak dipatok test MockTransport
(`tests/unit/infrastructure/test_openrouter_client.py`), dan golden set hanya menguji sisi kita.
**Exit sprint baru bisa diklaim setelah smoke test dengan `OPENROUTER_API_KEY` nyata:**
harga/jam/promo dijawab benar dari data, di luar data → "tidak tahu", balasan ikut bahasa penanya.
Exit: harga/jam/promo dijawab benar dari data; di luar data → "tidak tahu"; balasan ikut bahasa penanya.

### E3 — Katalog (scope SA/TA di MVP)
- [x] **E3-S1** (M) CRUD menu level brand + override outlet — `outlet_id NULL`=default, override by name (14 §5)
  - [x] Entity `MenuItem` + VO `Money` (non-negatif, maks 2 desimal, currency 3 huruf)
  - [x] Domain service `resolve_overrides()` (`domain/services/catalog_resolution.py`) — baris outlet menang atas default brand bernama sama; **dipakai Context Builder E5-S1**
  - [x] Port `MenuRepository` + `MenuFilters`; repo SqlAlchemy (search `q` meng-escape wildcard LIKE)
  - [x] Use case CRUD (TDD) — tenant dari brand, outlet beda brand → 400, di luar scope → 404
  - [x] Endpoint `/menus` — `price` string 2 desimal, filter brand/outlet/category/is_available/q
  - [x] Test isolasi tenant repository (Docker-gated) + e2e RBAC/scope 404
- [x] **E3-S2** (M) CRUD FAQ — sort order, filter is_active
- [x] **E3-S3** (M) CRUD promo berjangka — validasi starts<ends + wajib tz-aware, `?active=` dievaluasi dari Clock (batas TIMESTAMPTZ = instan absolut, lihat 07 §4)
  - [x] Predikat SQL `?active=` dan `Promotion.is_running_at()` dijaga sinkron oleh test integrasi

### E5 — AI Pipeline (dasar)
- [x] **E5-S1** (M, F3) Build konteks outlet (profil+menu+FAQ+promo) — override ter-resolve, promo per tz, item habis berlabel
  - [x] `list_for_outlet()` di repo menu/FAQ/promo — default brand + baris outlet ini saja (1 query, tanpa paging)
  - [x] Use case `BuildOutletContext` + `OutletContext.render()` → blok `=== DATA OUTLET ===` sesuai 12 §2.2
  - [x] Override brand→outlet di-resolve **sebelum** serialisasi; FAQ nonaktif & promo tak berjalan dibuang setelah resolve
  - [x] Item `is_available=false` tetap masuk konteks berlabel "sedang habis"; periode promo dirender di tz outlet
  - [x] Test: isolasi outlet/tenant (data cabang lain tak pernah masuk render) + integrasi `list_for_outlet` (Docker-gated)
- [x] **E5-S2** (M, F4) Panggil OpenRouter via `AiGateway` + prompt v1 + histori 10 pesan (temp 0.3, timeout 30s)
  - [x] Port `AiGateway` (`ports/ai.py`) + adapter `openrouter_client.py` — model dari env, kontrak dipatok test MockTransport, semua kegagalan → `AiGenerationFailed` (503)
  - [x] `build_prompt.py` — template v1 12 §2.1 + `PROMPT_VERSION`; pesan pelanggan dibungkus sebagai data, pagar `"""` dinetralkan
  - [x] `MessageRepository.list_recent()` — histori 10 pesan, pesan yang sedang dijawab dikecualikan
  - [x] Use case `GenerateAiReply` + `ReplyComposer` — `send_reply.py` tidak lagi echo, composer di-inject
  - [x] Kegagalan AI / OpenRouter belum dikonfigurasi → pesan fallback dwibahasa, pelanggan tak pernah didiamkan (AGENTS §10 #10)
  - [x] e2e: webhook → jawaban AI terkirim + prompt terbukti hanya berisi data outlet yang dilayani
- [x] **E5-S3** (M, F5) Balas dalam bahasa pesan pelanggan — uji id/en + 1 bahasa lain, `detected_language` tercatat
  - [x] `domain/services/language_detection.py` — script (ja/ko/zh/th/ar/ru) + kata penanda id/en, **tanpa dependensi baru**, default `id`
  - [x] Dicatat di jalur inbound (`handle_incoming_message`) → `conversations.detected_language` tetap terisi walau balasan tak terkirim (throttle/AI mati) — dibutuhkan fallback 08 §2
  - [x] Prompt **v2** aturan 9: bahasa terdeteksi dinyatakan eksplisit + boleh diikuti perpindahan bahasa
  - [x] Uji id/en/ja (unit + e2e webhook + round-trip repo)
  - [ ] ⚠️ Pertimbangkan library statistik (lingua/langdetect) bila heuristik kurang akurat — **butuh persetujuan dependensi baru** (AGENTS §7)
- [x] **E5-S4** (M, F4) Di luar data → "tidak tahu" + kontak outlet — golden test 12 §3
  - [x] Prompt v2 aturan 2 pakai `{outlet_contact}`: telepon → alamat → "informasi kontak di DATA OUTLET" (tidak lagi "hubungi outlet di -")
  - [x] Golden set `tests/unit/application/test_golden_prompts.py` — 12 kasus skenario 12 §3
  - [ ] ⚠️ Golden set menguji **sisi kita** (apa yang diserahkan ke model + apa yang pipeline lakukan dengan jawabannya), bukan kepatuhan model. Kepatuhan hanya terbukti lewat smoke test dengan `OPENROUTER_API_KEY` nyata

### E4 — Percakapan (bagian dasar)
- [x] **E4-S1** (M, F6) Catat conversation & message — find-or-create `(outlet_id, customer_phone)`, arah in/out *(inbound di E6-S2, outbound di E6-S4 — selesai di Sprint 2)*
- [x] **E4-S3** (M, F6) Metadata AI per balasan — `ai_model`, `ai_latency_ms` *(ikut E5-S2: model yang benar-benar menjawab + latensi panggilan; kosong = balasan fallback, bukan hasil generate)*

---

## Sprint 4 — Pengerasan MVP `[x]` (kode selesai) → **akhir sprint = MVP selesai**
Exit: demo stabil 1 minggu tanpa intervensi; semua metrik MVP terukur.
⚠️ Exit belum bisa diklaim: "demo stabil 1 minggu" dan "metrik terukur" hanya terbukti dengan
deployment nyata — dan WUZAPI/OpenRouter sungguhan belum pernah tersentuh (lihat Sprint 2 & 3).
Legenda tambahan: `[→]` dipindahkan ke sprint lain.

- [x] **E5-S5** (M) Fallback saat AI/WUZAPI gagal — retry 2x, pesan fallback ber-bahasa, metrik `ai_failure` (08 §2)
  - [x] Retry `AiGateway.complete()` 2x backoff eksponensial (0.5s, 1s) di `GenerateAiReply`; balasan kosong ikut di-retry, `EntityNotFound` tidak (deterministik)
  - [x] `domain/services/fallback_message.py` — satu teks per bahasa yang bisa dihasilkan `detect_language()` (id/en/ja/ko/zh/th/ar/ru), di luar itu → `id`
  - [x] Port `MetricsSink` (`application/ports/metrics.py`) + counter `ai_failure` bertag `tenant_id`/`outlet_id`/`reason` — identifier saja, tidak pernah isi pesan/token
  - [x] `reason` membedakan `AiGenerationFailed` / `EntityNotFound` / `AiGatewayNotConfigured` (deployment tanpa OpenRouter ikut terhitung)
  - [x] `LoggingMetricsSink` (`infrastructure/observability/`) — counter jadi baris log `metric=... value=1`; transport nyata menyusul di **E7-S1**
  - [x] Retry WUZAPI 2x + outbound tetap tercatat — *selesai di Sprint 2 (E6-S4)*
  - [ ] ⚠️ Nilai retry/backoff hanya teruji terhadap fake; perilaku terhadap timeout & 5xx OpenRouter nyata belum diverifikasi (menyatu dengan smoke test Sprint 3)
- [x] **E5-S6** (M, F4) Kebal prompt injection dasar — golden test injection (12 §1.5)
  - [x] `domain/services/prompt_safety.py` — `neutralise_fence()` + `neutralise_block_markers()`, isi teks utuh, hanya penandanya dipatahkan
  - [x] **Prompt v3**: pesan pelanggan di [HISTORI] ikut dipagari seperti [PESAN BARU] — menutup serangan dua pesan (payload dipagari saat baru, lolos mentah saat jadi histori). Balasan bot sendiri tidak dipagari
  - [x] Penanda `===` dinetralkan di seluruh data tulisan tenant (menu/FAQ/promo/profil) **dan** di `{outlet_name}`/`{brand_name}`/`{outlet_contact}` yang mendarat di luar blok
  - [x] Golden set `TestPromptInjection` (11 kasus) — pagar tak bisa ditutup dini, batas blok tak bisa dipalsukan, teks pelanggan tak pernah masuk blok system, hanya ada satu giliran ber-role `system`
  - [ ] ⚠️ Golden set membuktikan penyerang tak bisa memalsukan **struktur** prompt; kepatuhan model terhadap bujukan prosa polos hanya terbukti lewat smoke test dengan `OPENROUTER_API_KEY` nyata
- [x] Golden test set skenario prompt lengkap (12 §5) — 9 skenario §3 tercakup semua; yang terakhir ditambah: komplain serius (empati + kontak outlet, termasuk saat outlet tak punya telepon)
- [x] Background task balasan (07 §7) + retry (08 §2) — *selesai di Sprint 2 (E6-S4)*
- [x] Rate limit **webhook per instance** (07 §8) — throttle per pelanggan sudah selesai di E6-S6
  - [x] Port `WebhookThrottle` + `WebhookOutcome.RATE_LIMITED`; kuota dicek **setelah** verifikasi secret supaya payload palsu tak bisa menghabiskan jatah outlet nyata
  - [x] Event yang lewat kuota di-drop tanpa dicatat, dijawab `200 {"status":"rate_limited"}` — 429 justru memicu WUZAPI mengulang kiriman yang sedang dibuang
  - [x] `infrastructure/messaging/throttle.py` — satu implementasi fixed-window untuk cap balasan **dan** cap webhook (`reply_throttle.py` lama dihapus); percobaan yang ditolak tidak ikut dihitung, jadi banjir tidak mengunci kunci selamanya
- [x] **E7-S1** (M) Observability — log terstruktur ber-context, metrik latensi/kegagalan, `/healthz` cek DB, alert dasar
  - [x] `observability/logging.py` — JSON satu event satu baris + `log_context()` berbasis `contextvars`; seluruh pipeline balasan berjalan di dalamnya, isi pesan/token tak pernah masuk
  - [x] `MetricsSink` dapat `observe()`; metrik: `message_received`, `ai_success`/`ai_failure`, `whatsapp_send_success`/`whatsapp_send_failure`, `whatsapp_instance_stale`, `ai_latency_ms`, `reply_latency_ms` (end-to-end dari `ReplyContext.received_at`)
  - [x] `/healthz` menjalankan `SELECT 1`; DB mati → 503 `degraded`, alasan hanya ke log (endpoint publik)
  - [x] **Pemicu periodik E6-S5 tertutup** — `StaleInstanceMonitor` jalan sebagai background task dari lifespan, session sendiri tiap ronde; satu ronde gagal tidak mematikan loop
  - [ ] ⚠️ Belum ada backend metrik nyata (Prometheus/OTel) — masih baris log. Penukaran = satu baris di composition root
- [x] Test isolasi multi-tenant menyeluruh (11 §5)
  - [x] `tests/api/test_tenant_isolation.py` — sapuan tabel 28 kasus: GET/PATCH/DELETE lintas tenant → 404, list tak bocor, filter & pencarian tak bisa diarahkan lintas tenant, child tak bisa dilekatkan ke induk tenant lain, pairing nomor WA tenant lain → 404
  - [x] Tambah test isolasi repository yang belum ada: **outlet**, **message**; plus test yang memaku alasan `UserRepository.get()` sengaja tanpa `tenant_id`
  - [x] **Temuan & perbaikan:** `OutletRepository.get_by_slug()` tidak memfilter `tenant_id` (menyalahi AGENTS §7 #1) — sekarang `get_by_slug(tenant_id, brand_id, slug)`. Tidak bisa dieksploitasi lewat API (brand sudah di-resolve dalam scope lebih dulu), tapi aturannya jelas: filter ada di signature, bukan diserahkan ke pemanggil
- [→] Pindahkan throttle ke Redis — **ditunda ke Sprint 5 (keputusan 31 Jul 2026)**, karena butuh dependensi baru `redis` (AGENTS §7). Konsekuensi yang diterima: dengan lebih dari satu container, tiap proses punya jatah sendiri sehingga limit efektif berlipat sebanyak jumlah container. Aman selama deploy MVP masih satu container — **cek ulang sebelum menambah replika app** (09 §7 langkah 2)

---

## Sprint 5 — Admin API Lengkap + RBAC Penuh `[x]` (kode selesai)
Exit: test matriks permission per peran hijau; "OM outlet A tak lihat outlet B" terbukti.
✅ Exit tercapai: `tests/unit/application/test_permission_matrix.py` (29 kasus) + sapuan isolasi
Sprint 4. "OM outlet A tak lihat outlet B" dibuktikan di matriks itu dan di e2e conversations.

- [ ] Pindahkan login/reply/webhook throttle dari in-memory ke Redis — *dipindahkan dari Sprint 4 (31 Jul 2026)*. Butuh persetujuan dependensi `redis` di `pyproject.toml`; sudah disetujui untuk dibahas di sprint ini. Satu implementasi fixed-window sudah terpusat di `infrastructure/messaging/throttle.py`, jadi yang berubah hanya backendnya + fallback ke in-memory saat `REDIS_URL` kosong. Syarat backend benar-benar stateless (AGENTS §10 #14)
- [x] **E2-S4** (2, F9) CRUD user tenant + assignment BM/OM — TA tak bisa buat SA, assignment dalam tenant (15 §1)
  - [x] Use case CRUD + `_AssignmentResolver`; assignment lintas tenant → 404, tak cocok peran → 400, email duplikat → 409, password < 12 → 400
  - [x] `tenant_id` di body **diabaikan** untuk TA (bukan ditolak — menolak justru mengundang penebakan tenant); hanya SA yang boleh menyebut tenant
  - [x] Endpoint `/users` + `UserRead` tanpa field `password_hash` sama sekali (struktural, bukan sekadar kebiasaan)
  - [x] Repo: `get_in_tenant()`, `list()`, `update()`, `set_*_assignments()` (delete-then-insert — set adalah satuan kebenarannya)
- [x] **E2-S5** (2, F9) Tegakkan matriks permission 4 peran — scope violation → 404 (15 §2)
  - [x] Predikat peran dipecah: `can_manage_users`, `can_read_brands`, `can_manage_brand_catalog`, `can_manage_outlet_catalog`, `can_manage_whatsapp` (lihat 15 §3.1)
  - [x] Read ber-scope: brand `only_ids`, outlet `only_brand_ids`/`only_ids`; **himpunan kosong ≠ tanpa filter** — jarak antara nol dan semua
  - [x] OM update outlet terbatas `opening_hours` + `phone`; field lain → 403 tentang *field*, bukan tentang baris
  - [x] OM baca instance WA hanya outlet-nya → di luar itu 404 (mapping nomor→tenant tak boleh terkonfirmasi)
- [x] **E3-S4** (2, F8) OM kelola katalog lokal outlet sendiri saja (15 §2)
  - [x] `require_catalog_writer(ctx)` → `require_catalog_write(ctx, brand_id, outlet_id)` — gerbang **sadar-target**, jalan setelah baris diketahui karena izinnya bergantung pada baris mana
  - [x] Baris brand: SA/TA/BM (BM hanya brand yang di-assign); OM baca saja → 403 bila menulis. Baris outlet: OM boleh, hanya outlet-nya
- [x] **E4-S2** (2, F6) Conversations API read-only — sort last_message_at (07 §6)
  - [x] `GET /conversations` (filter outlet/status/q, urut `last_message_at` desc) + `/{id}` + `/{id}/messages` (paged, **terlama dulu** — transkrip dibaca maju)
  - [x] Pencarian `q` hanya nomor & nama pelanggan, **bukan isi pesan** (privasi, 15 §5); wildcard LIKE di-escape
  - [x] Scope BM: assignment brand di-resolve jadi daftar outlet **per request** — cabut brand, request berikutnya langsung menyempit
  - [x] Tak ada use case tulis sama sekali untuk resource ini (bukan sekadar endpoint yang belum dipasang) — dijaga test 405
- [x] Audit log aksi tulis (15 §4)
  - [x] **Middleware**, bukan dekorator per-endpoint — persis pola yang 15 §3 peringatkan: endpoint baru yang lupa dekorator akan diam-diam tak terekam
  - [x] Percobaan gagal & tanpa auth ikut dicatat (upaya menyentuh tenant lain lebih menarik daripada yang berhasil); body request tidak pernah masuk baris log
  - [x] Webhook dikecualikan — trafik mesin, dan volumenya akan menenggelamkan jejak operator
  - [ ] ⚠️ Masih baris log, belum tabel `audit_logs` — sesuai rencana MVP (06 §6 menunda tabelnya ke Fase 2)

---

## Sprint 6 — Dashboard Web `[x]` (kode selesai)
Exit: TA onboarding brand+outlet+menu lengkap tanpa sentuh API manual.
⚠️ Exit belum bisa **diklaim**: alurnya ada (brand → outlet → menu semua punya layar + form),
tapi belum pernah dijalankan lawan backend hidup — sama seperti utang verifikasi Sprint 2–3.

**Keputusan stack (31 Jul 2026, disetujui user):** Tailwind + shadcn/ui, Vitest + Testing Library.
shadcn/ui menyalin komponen ke repo (`src/components/ui/`), bukan dependensi paket.

- [x] Scaffold `frontend/` — Next.js 16 App Router + TS + Tailwind v4 + Vitest, `src/lib/api.ts`
  - [x] `src/lib/api.ts` sebagai **satu-satunya** pemanggil fetch: amplop 07 §1, `ApiError` (kode+status), body non-amplop (HTML 502 dari proxy) tetap jadi `ApiError`, jaringan mati → `NETWORK_ERROR`, refresh-sekali-lalu-ulang pada 401 (dan refresh sendiri tak pernah me-refresh)
  - [x] `npm run check` = lint + typecheck + test; `npm run build` hijau (7 rute)
  - [ ] ⚠️ Token disimpan di `localStorage` — trade-off MVP yang disengaja; alternatifnya (cookie httpOnly) butuh backend same-site atau skema CSRF. Ditinjau bersama SSO/2FA (15 §5)
- [x] **E7-S2** (2, F9) Login + navigasi sesuai peran — tampilkan hanya scope user
  - [x] Identitas dari `GET /auth/me`, **bukan** decode JWT di browser — assignment di-resolve server per request supaya pencabutannya langsung berlaku (15 §3)
  - [x] `permissions.ts` cermin matriks 15 §2 + test; OM tak melihat menu Brand
  - [x] Login menampilkan satu pesan generik seperti API-nya (07 §3) — tak pernah membocorkan mana yang salah
- [x] **E7-S3** (2, F8) Kelola katalog lewat UI — validasi = API
  - [x] Pembeda baris brand vs baris outlet terlihat (badge); OM tak ditawari opsi "semua outlet brand" (E3-S4)
  - [x] Validasi **tidak** diduplikasi di browser — pesan error API ditampilkan apa adanya
- [x] **E7-S4** (2, F1) Pairing & pantau nomor WA lewat UI — QR + status
  - [x] Polling 10 detik dan **hanya** selagi QR tampil — tab menganggur tak menghantam API
  - [ ] ⚠️ "Real-time" = polling, bukan socket; backend belum punya kanal push
- [x] **E7-S5** (2, F6) Baca percakapan lewat UI — read-only + pencarian
  - [x] Tidak ada kotak tulis sama sekali (handoff = F13, di luar MVP); balasan fallback terlihat sebagai `fallback` alih-alih nama model (E4-S3)
- [x] Layar brand & outlet (syarat exit criteria onboarding, di luar E7-S2..S5)
- [ ] UI pengguna (`/users`) — API-nya sudah ada (E2-S4) tapi layarnya **di luar backlog Sprint 6**; sengaja tidak ditaruh di nav supaya tak jadi tautan mati
- [ ] ⚠️ `npm audit`: 3 high di dependensi bawaan Next 16 (postcss, sharp). `audit fix --force` menurunkan ke next@9 — **jangan**. Tunggu rilis Next yang memutakhirkannya

---

## Sprint 7 — Pilot & Fondasi Fase 2 `[~]`
Exit: laporan pilot + backlog Fase 2 terprioritisasi.
⚠️ Sprint ini beda sifatnya: hanya satu item yang murni tugas kode. Sisanya butuh deployment
nyata, persetujuan dependensi, atau keputusan produk.

- [ ] **Pilot 1–2 outlet nyata + feedback loop harian** — **TERBLOKIR**, bukan belum dikerjakan.
  Butuh WUZAPI + OpenRouter sungguhan dan `docker compose up` yang belum pernah dijalankan
  (utang Sprint 1–3). Tidak ada kode yang bisa membuka blokir ini
- [x] **E7-S6** (3, F12) Analytics dasar — volume, rasio "tidak tahu", latensi per outlet (03 §10)
  - [x] `GET /analytics/outlets` + `/analytics/daily`; agregasi di DB (satu query per endpoint), bukan dengan menarik pesan ke Python
  - [x] Scope per assignment seperti conversations (15 §2); himpunan kosong = tak melihat apa pun, bukan melihat semua
  - [x] Rentang waktu: default 30 hari, wajib tz-aware (naive → 400), maksimal 366 hari supaya satu tahun nyasar tak jadi table scan
  - [x] Layar `/analytics` di dashboard — rasio selalu ditampilkan bersama pencacahnya ("10% (2 dari 20)")
  - [x] Test integrasi vs Postgres nyata termasuk isolasi tenant (Docker-gated)
  - [ ] ⚠️ **`unknown_rate` hanya perkiraan.** Tidak ada kolom yang merekam bahwa model menolak
    menjawab, jadi dipulihkan lewat pencocokan frasa (`domain/services/answer_classification.py`).
    Parafrase tak terdaftar tidak terhitung — penurunan angka bisa berarti model mengubah
    kata-katanya, bukan makin jarang menyerah. Dua opsi versi akurat ada di 12 §5, keduanya
    **butuh keputusan produk**
- [→] **Spike RAG** — **ditunda (keputusan 31 Jul 2026)** sampai WUZAPI/OpenRouter nyata
  terverifikasi dan pilot jalan. Alasannya: RAG menambah sumber data ke prompt yang jalur
  dasarnya sendiri belum pernah diuji lawan model sungguhan — menumpuk yang belum terbukti di
  atas yang belum terbukti. Nol dependensi baru ditambahkan
- [x] **Naikkan keputusan tertunda** — diangkat & **dijawab user 31 Jul 2026**:
  - [x] **Retensi: anonimkan setelah 180 hari menganggur, baris tetap disimpan.** Migrasi `0002`
    (`conversations.anonymized_at` + index parsial), use case `AnonymizeOldConversations`, job
    periodik di lifespan. Pseudonim `anon:<id>` dipakai karena `customer_phone` NOT NULL sekaligus
    separuh UNIQUE; isi pesan ikut dikosongkan — thread yang pesannya masih menyebut nama
    pelanggan bukan thread anonim
  - [x] **Rasio "tidak tahu": kolom boolean.** `messages.declined_to_answer` ditulis saat balasan
    dibuat; analytics menjumlahkan kolom, bukan mencocokkan teks saat query. ⚠️ Yang membaik
    adalah **stabilitas antar periode** (histori tak lagi ditulis ulang tiap daftar frasa berubah),
    **bukan** ketepatan penilainya — masih heuristik kata, jadi `unknown_rate_is_approximate`
    tetap `true` (12 §5)
  - [x] **Eskalasi (F13): prioritas 1 Fase 2.** Dirinci jadi E8-S1..S4 di 17-Backlog, urutan
    disarankan S1 → S4 → S2 → S3 — S4 (stop balas otomatis saat dieskalasi) sengaja mendahului
    notifikasi, karena AI dan staf membalas bersamaan lebih buruk daripada tak ada eskalasi
  - [x] **Batas volume per outlet: sudah terjawab Sprint 4** (throttle webhook per instance)
  - [ ] Kanal notifikasi untuk E8-S2 belum diputuskan — perlu keputusan sendiri sebelum story itu jalan
  - [ ] Model bisnis/pricing tetap terbuka (PRD §12) — di luar cakupan MVP

---

## Icebox (belum dijadwalkan — 17-Backlog)
- Eskalasi/handoff ke manusia + balas manual dari dashboard (F13)
- Billing, kuota, self-service signup (nunggu model bisnis, PRD §12)
- Multi-channel: IG/Telegram/web widget
- Pemesanan transaksional + integrasi POS
- RLS Postgres, HMAC webhook, SSO/2FA
- Custom role per tenant (15 §5)
- **E5-S7** (3, F11) RAG retrieval dari knowledge documents (13 §5)
