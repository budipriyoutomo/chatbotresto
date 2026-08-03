# Deployment — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 03-System-Architecture.md, 05-Database-Design.md, 11-Coding-Standards.md

## 1. Topologi

Deployment MVP memakai **Docker Compose** di satu VM (mis. 4 vCPU / 8 GB RAM), semua service dalam satu network privat, hanya Nginx yang terekspos publik.

```
Internet ──443──▶ Nginx (TLS, reverse proxy)
                    ├──▶ FastAPI app  ──▶ PostgreSQL
                    │        │            Redis (opsional)
                    │        └─────────▶ OpenRouter (egress HTTPS)
                    └──▶ WUZAPI ◀──────▶ WhatsApp servers (egress)
                             │
                             └── webhook ──▶ FastAPI (internal network)
```

## 2. Services (docker-compose)

| Service | Image | Port | Catatan |
|---|---|---|---|
| nginx | nginx:stable | 80/443 (publik) | TLS terminate (Let's Encrypt/certbot), rate limit dasar, proxy ke app & wuzapi admin |
| app | build dari Dockerfile repo | 8000 (internal) | FastAPI via uvicorn, `--workers 2` untuk MVP |
| postgres | postgres:16 | 5432 (internal) | Volume persisten; extension pgvector disiapkan |
| redis | redis:7 | 6379 (internal) | **Opsional** di MVP — cache/rate limit |
| wuzapi | wuzapi (versi dipin) | 8080 (internal) | Volume persisten untuk sesi WA; webhook → `http://app:8000/api/v1/webhooks/wuzapi` |

Prinsip: PostgreSQL, Redis, dan WUZAPI **tidak pernah** terekspos publik; komunikasi antar service lewat network internal Compose. Endpoint webhook dijangkau WUZAPI secara internal (bukan lewat internet).

## 3. Konfigurasi (environment variables)

Semua konfigurasi lewat env (pydantic-settings, lihat 11-Coding-Standards.md §7). Variabel kunci:

```
# App
APP_ENV=production|staging|development
SECRET_KEY=...                      # JWT signing
DATABASE_URL=postgresql+asyncpg://...
REDIS_URL=redis://redis:6379/0      # opsional
PUBLIC_BASE_URL=https://api.example.com  # origin publik API; dasar URL webhook yang didaftarkan ke WUZAPI

# Auth (default aman; override bila perlu)
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60      # ≤ 60 (07-API-Specification §1)
REFRESH_TOKEN_EXPIRE_DAYS=14
LOGIN_MAX_FAILURES=5                # rate limit login (07 §3)
LOGIN_WINDOW_SECONDS=900
REPLY_THROTTLE_MAX=5                # balasan per nomor pelanggan per window (07 §8, E6-S6)
REPLY_THROTTLE_WINDOW_SECONDS=60
WEBHOOK_THROTTLE_MAX=60             # event webhook per instance per window (07 §8, Sprint 4)
WEBHOOK_THROTTLE_WINDOW_SECONDS=60

# Observability (E7-S1, 03 §9 / §6 di bawah)
LOG_LEVEL=INFO
LOG_FORMAT=json                     # json untuk log shipper; text untuk terminal saat dev
STALE_INSTANCE_CHECK_INTERVAL_SECONDS=60   # periode watchdog instance WA
STALE_INSTANCE_THRESHOLD_SECONDS=300       # disconnected lebih lama dari ini → alert (§6)

# Retensi data pelanggan (PRD §12, keputusan 31 Jul 2026)
CONVERSATION_RETENTION_DAYS=180      # percakapan menganggur lebih lama dari ini → dianonimkan
RETENTION_CHECK_INTERVAL_SECONDS=3600
RETENTION_BATCH_SIZE=500             # baris per ronde, supaya satu pass tak menahan transaksi lama

# Integrasi
OPENROUTER_API_KEY=...
OPENROUTER_DEFAULT_MODEL=...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1   # default; override untuk proxy internal
WUZAPI_BASE_URL=http://wuzapi:8080
WUZAPI_ADMIN_TOKEN=...

# Keamanan data
ENCRYPTION_KEY=...                  # kunci Fernet (urlsafe base64, 32 byte) — enkripsi wuzapi_token di DB (06-ERD §3.5)
```

`.env` produksi tidak di-commit; template di `backend/.env.example`. Secret produksi disimpan di secret manager VM/CI, bukan di repo.

`ENCRYPTION_KEY` di-generate sekali dengan `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Kunci ini **tidak boleh dirotasi tanpa re-enkripsi**: baris `whatsapp_instances` yang ada tidak akan bisa dibaca dan instance harus di-pairing ulang.

Variabel integrasi (`OPENROUTER_*`, `WUZAPI_*`, `ENCRYPTION_KEY`) opsional di kode agar app tetap bisa boot tanpa mereka; endpoint yang membutuhkannya gagal 500 dengan pesan konfigurasi, bukan menyimpan token plaintext. `WUZAPI_*` + `ENCRYPTION_KEY` wajib diisi sejak Sprint 2 (endpoint `/whatsapp-instances`), `OPENROUTER_API_KEY` + `OPENROUTER_DEFAULT_MODEL` sejak Sprint 3 (E5-S2).

Tanpa `OPENROUTER_API_KEY`/`OPENROUTER_DEFAULT_MODEL`, app tetap boot dan webhook tetap membalas 200 — tapi setiap pelanggan menerima **pesan fallback**, bukan jawaban AI, dan barisnya tercatat tanpa `ai_model` (log level WARNING setiap balasan). Ini kondisi degradasi yang disengaja, bukan kegagalan senyap: periksa `messages.ai_model IS NULL` bila balasan terasa "kosong" di produksi.

## 4. Lingkungan

| Lingkungan | Tujuan | Catatan |
|---|---|---|
| development | Lokal developer | `docker compose up`; seed data demo (05-Database-Design.md §7); WUZAPI boleh di-mock |
| staging | Uji integrasi nyata | Nomor WA khusus testing; model AI murah |
| production | Tenant nyata | Backup aktif, monitoring aktif |

## 5. Pipeline CI/CD

1. **CI (setiap PR):** ruff + mypy + pytest (integration via testcontainers) → build image Docker → scan dependensi (pip-audit).
2. **CD (merge ke main):** build & push image ber-tag SHA → deploy ke staging otomatis.
3. **Rilis produksi:** tag versi (`v0.x.y`) → deploy manual-approve ke produksi.
4. **Migrasi DB:** `alembic upgrade head` dijalankan sebagai langkah deploy **sebelum** container app baru menerima traffic; migrasi harus backward-compatible satu versi (app lama masih jalan selama rolling).

## 6. Operasional

- **Backup:** `pg_dump` harian ke object storage + retensi 30 hari; volume sesi WUZAPI ikut di-backup (kehilangan sesi = harus pairing ulang semua outlet).
- **Monitoring:** healthcheck endpoint `/healthz` (app, cek DB) dan status WUZAPI per instance; log JSON dikumpulkan (mis. Loki/CloudWatch); alert untuk: instance WA disconnected > 5 menit, error rate AI > ambang, disk DB > 80% (lihat 03-System-Architecture.md §9).

### 6.1 Status implementasi observability (E7-S1)

**`/healthz` benar-benar menyentuh DB.** Probe menjalankan `SELECT 1` lewat engine (bukan session request-scoped, supaya tetap menjawab ketika justru session yang rusak). DB terjangkau → `200 {"status":"ok","database":"ok"}`; tidak terjangkau → `503 {"status":"degraded","database":"unavailable"}`. Endpoint ini publik, jadi alasan kegagalan **hanya masuk log**, tidak pernah ke body (AGENTS §10 #6) — jangan tambahkan detail DSN/driver ke response.

**Log terstruktur.** `LOG_FORMAT=json` memasang `JsonLogFormatter` + `LogContextFilter` di root handler: satu event = satu baris JSON (`timestamp`, `level`, `logger`, `message`, `exception`). Seluruh pipeline balasan berjalan di dalam `log_context(tenant_id, outlet_id, conversation_id)`, sehingga tiap baris yang dikeluarkan context builder → prompt → panggilan model → pengiriman bisa ditelusuri per outlet. Context memakai `contextvars` (per-task, aman terhadap request paralel) dan **hanya berisi identifier** — isi pesan pelanggan, token, dan secret tidak pernah masuk (AGENTS §7 #6).

**Metrik.** Belum ada backend metrik; `LoggingMetricsSink` menulis ke logger `app.metrics` dengan format `metric=<nama> value=<n> <tag>=<nilai> ...` (tag terurut, jadi baris untuk event yang sama selalu identik dan mudah di-grep). Kegagalan di level WARNING supaya bisa memicu alert; pengukuran di level INFO karena angka latensi rutin tidak boleh membangunkan siapa pun.

| Metrik | Jenis | Menjawab (03 §9) |
|---|---|---|
| `message_received` | counter | jumlah pesan per outlet |
| `ai_success` / `ai_failure` | counter | tingkat keberhasilan panggilan AI |
| `whatsapp_send_success` / `whatsapp_send_failure` | counter | tingkat keberhasilan pengiriman WUZAPI |
| `whatsapp_instance_stale` | counter | instance WA disconnected > ambang |
| `ai_latency_ms` | measurement | latensi panggilan model |
| `reply_latency_ms` | measurement | latensi end-to-end, dari pesan tercatat sampai balasan terkirim |

Semua bertag `tenant_id` + `outlet_id`; `ai_failure` menambah `reason`, `ai_success` menambah `model` (model yang benar-benar menjawab bisa berbeda karena routing OpenRouter).

**Watchdog instance WA.** `StaleInstanceMonitor` dijalankan lifespan sebagai background task dan memanggil `DetectStaleWhatsappInstances` tiap `STALE_INSTANCE_CHECK_INTERVAL_SECONDS`, tiap ronde dengan session DB sendiri. Ini melengkapi E6-S5 yang deteksinya sudah ada tapi tidak pernah ada yang memanggil. Satu ronde yang gagal **tidak** mematikan loop (kegagalan terburuk untuk sebuah watchdog adalah berhenti diam-diam); loop berhenti bersih saat shutdown lewat cancellation.
- **Restart policy:** `restart: unless-stopped` semua service; WUZAPI reconnect otomatis ke sesi tersimpan.
- **Zero-ish downtime:** MVP menerima downtime singkat saat deploy (detik); bila sudah ada tenant produksi aktif, tingkatkan ke rolling deploy dua container app di belakang Nginx.

## 7. Skala Lanjutan (di luar MVP)

Urutan upgrade yang disiapkan arsitektur: (1) pisahkan PostgreSQL ke managed database; (2) beberapa replika app + PgBouncer; (3) pisahkan worker background task (pemrosesan AI) dari web process memakai queue Redis; (4) WUZAPI dipecah per kelompok outlet bila jumlah sesi besar. Kubernetes hanya dipertimbangkan bila kebutuhan multi-node nyata — Compose cukup jauh untuk fase internal tool (02-PRD.md §5).

## 8. Pertanyaan Terbuka

- Lokasi hosting produksi (region Indonesia untuk latensi & pertimbangan data residency pelanggan).
- Strategi enkripsi at-rest kolom sensitif vs full-disk encryption saja.
- SLA target formal setelah tenant eksternal pertama onboard.
