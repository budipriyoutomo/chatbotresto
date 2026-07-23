# API Specification — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 02-PRD.md, 03-System-Architecture.md, 06-ERD.md, 15-RBAC.md

## 1. Prinsip Umum

- Base path: `/api/v1`. Seluruh endpoint versi-1; breaking change berarti `/api/v2`.
- Format: JSON (`application/json`) untuk request dan response.
- Autentikasi: **JWT Bearer token** (`Authorization: Bearer <token>`) untuk semua endpoint kecuali login dan webhook. Access token berumur pendek (≤ 60 menit) + refresh token.
- Otorisasi: RBAC per endpoint (lihat 15-RBAC.md). Scope data mengikuti hierarki — user hanya melihat/mengubah data dalam tenant/brand/outlet miliknya. Pelanggaran scope mengembalikan **404** (bukan 403) agar keberadaan resource tenant lain tidak bocor.
- ID resource: UUID.
- Pagination: `?page=1&per_page=20` (max 100), response menyertakan `meta: {page, per_page, total}`.
- Soft-deleted resource tidak muncul di list/detail.

**Amplop response:**

```json
// Sukses
{ "data": { ... }, "meta": { ... } }

// Error
{ "error": { "code": "RESOURCE_NOT_FOUND", "message": "Outlet tidak ditemukan", "details": [] } }
```

**Kode status:** 200 (OK), 201 (created), 204 (deleted), 400 (validasi), 401 (token tidak valid), 403 (peran tidak berhak atas aksi), 404 (tidak ditemukan / di luar scope), 409 (konflik, mis. slug duplikat), 422 (body tidak sesuai skema), 429 (rate limit), 500.

Pemetaan error domain → status & `code` (implementasi di `api/errors.py`):

| Kondisi | Status | `code` |
|---|---|---|
| Kredensial login salah / akun nonaktif | 401 | `AUTH_INVALID_CREDENTIALS` |
| Token kedaluwarsa | 401 | `AUTH_TOKEN_EXPIRED` |
| Token tidak valid / bukan tipe yang benar / header hilang | 401 | `AUTH_TOKEN_INVALID` |
| Peran tidak berhak atas aksi | 403 | `PERMISSION_DENIED` |
| Tenant suspended | 403 | `TENANT_SUSPENDED` |
| Resource tidak ada **atau** di luar scope | 404 | `RESOURCE_NOT_FOUND` |
| Uniqueness dilanggar (mis. slug duplikat) | 409 | `RESOURCE_CONFLICT` |
| Validasi aturan bisnis (slug/timezone/jam buka tidak valid) | 400 | `VALIDATION_ERROR` |
| Body tidak sesuai skema Pydantic | 422 | `VALIDATION_ERROR` |
| Rate limit terlampaui | 429 | `RATE_LIMIT_EXCEEDED` |
| Kegagalan tak terduga (detail internal tidak dibocorkan) | 500 | `INTERNAL_ERROR` |

## 1a. Health

### GET /healthz

Endpoint liveness tanpa auth dan di luar `/api/v1` (dipakai Docker Compose & reverse proxy, lihat 09-Deployment.md §6).

```json
// Response 200
{ "data": { "status": "ok" }, "meta": {} }
```

Di MVP endpoint ini belum memeriksa koneksi DB; pengecekan dependensi menyusul bersama observability Sprint 4.

## 2. Ringkasan Endpoint & RBAC

Legenda peran: **SA** = Super Admin, **TA** = Tenant Admin, **BM** = Brand Manager, **OM** = Outlet Manager. ✓* = hanya dalam scope assignment-nya.

| Resource | Endpoint | SA | TA | BM | OM |
|---|---|---|---|---|---|
| Auth | POST /auth/login, /auth/refresh, GET /auth/me | ✓ | ✓ | ✓ | ✓ |
| Tenants | CRUD /tenants | ✓ | R (miliknya) | – | – |
| Brands | CRUD /brands | ✓ | ✓ | R* | – |
| Outlets | CRUD /outlets | ✓ | ✓ | R* | R* |
| Users | CRUD /users | ✓ | ✓ (dalam tenant) | – | – |
| Menus | CRUD /menus | ✓ | ✓ | ✓* | ✓* (hanya outlet-nya) |
| FAQs | CRUD /faqs | ✓ | ✓ | ✓* | ✓* |
| Promotions | CRUD /promotions | ✓ | ✓ | ✓* | ✓* |
| WA Instances | /whatsapp-instances (+ pair/status) | ✓ | ✓ | – | R* |
| Conversations | R /conversations, /messages | ✓ | ✓ | R* | R* |
| Webhook | POST /webhooks/wuzapi | (secret) | | | |

Fase MVP (lihat 02-PRD.md §5.1): Auth, Webhook, WA Instances, dan CRUD Menu/FAQ/Promotion minimal sudah harus ada (boleh tanpa UI). RBAC granular BM/OM boleh menyusul di Fase 2 — MVP cukup SA/TA.

## 3. Auth

### POST /auth/login

```json
// Request
{ "email": "admin@resto.co.id", "password": "..." }

// Response 200
{
  "data": {
    "access_token": "eyJ...",
    "refresh_token": "eyJ...",
    "token_type": "bearer",
    "expires_in": 3600,
    "user": { "id": "…", "full_name": "…", "role": "tenant_admin", "tenant_id": "…" }
  }
}
```

### POST /auth/refresh
Body `{ "refresh_token": "…" }` → access token baru.

### GET /auth/me
Profil user aktif + scope (tenant, daftar brand/outlet assignment).

Rate limit login: 5 percobaan gagal / 15 menit per email+IP → 429.

## 4. Resource CRUD (pola umum)

Semua resource master mengikuti pola yang sama; contoh untuk `menus`, resource lain analog.

| Method & path | Fungsi |
|---|---|
| GET /menus?brand_id=&outlet_id=&category=&is_available=&q= | List + filter + pagination |
| POST /menus | Buat |
| GET /menus/{id} | Detail |
| PATCH /menus/{id} | Update parsial |
| DELETE /menus/{id} | Soft delete → 204 |

### Contoh: POST /menus

```json
// Request
{
  "brand_id": "b1a2…",
  "outlet_id": null,
  "category": "Minuman",
  "name": "Es Kopi Susu",
  "description": "Kopi susu gula aren, gelas 16oz",
  "price": 24000,
  "currency": "IDR",
  "is_available": true
}

// Response 201
{ "data": { "id": "m9f3…", "brand_id": "b1a2…", "outlet_id": null, "name": "Es Kopi Susu", "price": "24000.00", "…": "…" } }
```

Catatan per resource (di luar pola umum):

- **tenants** — hanya SA yang bisa create/update/delete; `slug` unik global. TA boleh `PATCH` tenant-nya sendiri terbatas pada `name`/`settings`; mengubah `status` → 403 (15-RBAC.md §2 "U terbatas").
- **brands** — `slug` unik per tenant; 409 bila duplikat. Body create menyertakan `tenant_id`; untuk non-SA nilainya wajib sama dengan tenant pemanggil (beda → 404).
- **outlets** — menyertakan `opening_hours` (JSONB per hari) dan `timezone`; validasi format jam di Application Layer. Body create **tidak** memuat `tenant_id`: tenant diturunkan dari `brand_id` (brand di luar scope → 404). `slug` unik per brand.

**Scope pada endpoint list.** Karena repository selalu menuntut scope eksplisit (14-Multi-Tenant-Design.md §3), `GET /brands` dan `GET /outlets` memakai `?tenant_id=` sebagai berikut: untuk SA parameter ini **wajib** (tanpa itu → 400 `VALIDATION_ERROR`), sedangkan untuk peran lain parameter diabaikan dan scope diambil dari token. `GET /outlets` juga menerima `?brand_id=` sebagai filter tambahan.
- **users** — create menyertakan `role` dan (untuk BM/OM) daftar `brand_ids`/`outlet_ids` assignment; password minimal 12 karakter; TA tidak bisa membuat SA.
- **menus/faqs/promotions** — `outlet_id: null` berarti berlaku semua outlet brand; baris ber-`outlet_id` adalah override lokal (lihat 06-ERD.md §3.6). OM hanya boleh membuat baris dengan `outlet_id` = outlet miliknya.
- **promotions** — validasi `starts_at < ends_at`; list mendukung `?active=true` (evaluasi pada timezone outlet).

## 5. WhatsApp Instances

| Method & path | Fungsi |
|---|---|
| GET /whatsapp-instances?outlet_id= | List instance + status koneksi |
| POST /whatsapp-instances | Daftarkan instance untuk sebuah outlet (1:1) |
| POST /whatsapp-instances/{id}/pair | Mulai pairing → response berisi QR code (base64) dari WUZAPI |
| GET /whatsapp-instances/{id}/status | Status real-time: disconnected / pairing / connected |
| DELETE /whatsapp-instances/{id} | Putuskan sesi & hapus instance |

`wuzapi_token` dan `webhook_secret` tidak pernah dikembalikan di response API.

## 6. Conversations (read-only)

| Method & path | Fungsi |
|---|---|
| GET /conversations?outlet_id=&status=&q= | List percakapan (sort: last_message_at desc) |
| GET /conversations/{id} | Detail + info pelanggan |
| GET /conversations/{id}/messages?page= | Riwayat pesan (inbound/outbound) |

Percakapan bersifat read-only lewat API ini di MVP; kirim pesan manual/handoff adalah fitur Fase 3 (lihat 02-PRD.md F13).

## 7. Webhook WUZAPI

### POST /webhooks/wuzapi

Endpoint publik yang menerima event pesan masuk dari WUZAPI.

- **Autentikasi:** header `X-Webhook-Secret` dicocokkan dengan `whatsapp_instances.webhook_secret` instance terkait; payload tanpa secret valid → 401 dan tidak diproses.
- **Idempotensi:** `wa_message_id` duplikat → 200 dengan `{"status": "duplicate_ignored"}` (bukan error, agar WUZAPI tidak retry terus).
- **Respons cepat:** endpoint mengembalikan 200 segera setelah pesan tervalidasi & tercatat; pemanggilan AI dan pengiriman balasan berjalan async (background task) agar webhook tidak timeout.

```json
// Request (bentuk payload mengikuti WUZAPI; contoh disederhanakan)
{
  "instance_id": "wz-outlet-17",
  "message_id": "3EB0…",
  "from": "6281234567890",
  "sender_name": "Andi",
  "type": "text",
  "text": "Halo, jam buka hari ini sampai jam berapa?",
  "timestamp": 1753167600
}

// Response 200
{ "status": "accepted" }
```

Event non-pesan (status koneksi, receipt) dicatat untuk monitoring dan tidak memicu pipeline AI.

## 8. Rate Limiting & Keamanan

- Admin API: 60 request/menit per token (429 bila lewat).
- Webhook: dibatasi per instance untuk menahan banjir pesan; pesan pelanggan yang sama di-throttle (mis. maksimal N balasan AI/menit per nomor pelanggan) untuk menahan spam dan biaya AI.
- Semua endpoint hanya lewat HTTPS (Nginx, lihat 09-Deployment.md). CORS dibatasi ke origin dashboard.
- Response error tidak pernah membocorkan detail internal (stack trace, query).

## 9. Pertanyaan Terbuka

- Kontrak payload WUZAPI final (bentuk event nyata) perlu diverifikasi terhadap versi WUZAPI yang dipakai — contoh di §7 masih asumsi.
- Endpoint manajemen `knowledge_documents` (CRUD + trigger re-embedding) — didetailkan saat fase RAG (13-RAG-Architecture.md).
- Webhook signature berbasis HMAC (bukan shared secret polos) sebagai penguatan Fase 2.
