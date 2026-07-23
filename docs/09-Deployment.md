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

# Auth (default aman; override bila perlu)
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60      # ≤ 60 (07-API-Specification §1)
REFRESH_TOKEN_EXPIRE_DAYS=14
LOGIN_MAX_FAILURES=5                # rate limit login (07 §3)
LOGIN_WINDOW_SECONDS=900

# Integrasi
OPENROUTER_API_KEY=...
OPENROUTER_DEFAULT_MODEL=...
WUZAPI_BASE_URL=http://wuzapi:8080
WUZAPI_ADMIN_TOKEN=...

# Keamanan data
ENCRYPTION_KEY=...                  # enkripsi wuzapi_token di DB (06-ERD §3.5)
```

`.env` produksi tidak di-commit; template di `backend/.env.example`. Secret produksi disimpan di secret manager VM/CI, bukan di repo.

Variabel integrasi (`OPENROUTER_*`, `WUZAPI_*`, `ENCRYPTION_KEY`) belum dipakai sampai Sprint 2–3; di kode nilainya opsional agar app tetap bisa boot tanpa keduanya, tapi wajib diisi sebelum pipeline WhatsApp/AI diaktifkan.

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
- **Restart policy:** `restart: unless-stopped` semua service; WUZAPI reconnect otomatis ke sesi tersimpan.
- **Zero-ish downtime:** MVP menerima downtime singkat saat deploy (detik); bila sudah ada tenant produksi aktif, tingkatkan ke rolling deploy dua container app di belakang Nginx.

## 7. Skala Lanjutan (di luar MVP)

Urutan upgrade yang disiapkan arsitektur: (1) pisahkan PostgreSQL ke managed database; (2) beberapa replika app + PgBouncer; (3) pisahkan worker background task (pemrosesan AI) dari web process memakai queue Redis; (4) WUZAPI dipecah per kelompok outlet bila jumlah sesi besar. Kubernetes hanya dipertimbangkan bila kebutuhan multi-node nyata — Compose cukup jauh untuk fase internal tool (02-PRD.md §5).

## 8. Pertanyaan Terbuka

- Lokasi hosting produksi (region Indonesia untuk latensi & pertimbangan data residency pelanggan).
- Strategi enkripsi at-rest kolom sensitif vs full-disk encryption saja.
- SLA target formal setelah tenant eksternal pertama onboard.
