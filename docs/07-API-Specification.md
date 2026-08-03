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
| WUZAPI tidak bisa dihubungi / menolak request | 503 | `WHATSAPP_GATEWAY_UNAVAILABLE` |
| OpenRouter timeout/error/jawaban tak terpakai | 503 | `AI_GENERATION_FAILED` |
| Kegagalan tak terduga (detail internal tidak dibocorkan) | 500 | `INTERNAL_ERROR` |

`AI_GENERATION_FAILED` tidak pernah sampai ke pelanggan: pipeline balasan menangkapnya dan mengirim pesan fallback (§7). Pemetaan di atas berlaku bila kelak ada endpoint sinkron yang memanggil AI.

## 1a. Health

### GET /healthz

Endpoint liveness tanpa auth dan di luar `/api/v1` (dipakai Docker Compose & reverse proxy, lihat 09-Deployment.md §6).

```json
// Response 200
{ "data": { "status": "ok", "database": "ok" }, "meta": {} }
```

```json
// Response 503 — DB tidak terjangkau
{ "data": { "status": "degraded", "database": "unavailable" }, "meta": {} }
```

Sejak E7-S1 probe menjalankan `SELECT 1` ke database: container yang menjawab 200 padahal DB-nya mati akan tetap dianggap sehat oleh load balancer dan terus menerima trafik. Endpoint ini publik, jadi **alasan kegagalan tidak pernah muncul di body** — hanya di log (AGENTS §10 #6). Perhatikan bentuk amplopnya: kegagalan di sini memakai amplop `data` (status layanan), bukan amplop `error`, karena ini laporan kesehatan, bukan permintaan yang ditolak.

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
| WA Instances | /whatsapp-instances (+ pair/status) | ✓ | ✓ | R* | R* |
| Conversations | R /conversations, /messages | ✓ | ✓ | R* | R* |
| Webhook | POST /webhooks/wuzapi | (secret) | | | |

Fase MVP (lihat 02-PRD.md §5.1): Auth, Webhook, WA Instances, dan CRUD Menu/FAQ/Promotion minimal sudah harus ada (boleh tanpa UI).

**Sejak Sprint 5 matriks ini ditegakkan penuh untuk keempat peran** (E2-S5, E3-S4) — bukan lagi "SA/TA saja, BM/OM 403". Penyaringan per-assignment dan pembagian 403-vs-404 dijelaskan di 15-RBAC.md §3.1–3.2. Ringkasnya: peran yang salah untuk *jenis* aksi → 403; peran yang benar tapi baris di luar assignment → **404**.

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

**Scope pada endpoint list.** Karena repository selalu menuntut scope eksplisit (14-Multi-Tenant-Design.md §3), `GET /brands`, `GET /outlets`, `GET /menus`, `GET /faqs`, dan `GET /promotions` memakai `?tenant_id=` sebagai berikut: untuk SA parameter ini **wajib** (tanpa itu → 400 `VALIDATION_ERROR`), sedangkan untuk peran lain parameter diabaikan dan scope diambil dari token. `GET /outlets` juga menerima `?brand_id=` sebagai filter tambahan.
- **users** — create menyertakan `role` dan (untuk BM/OM) daftar `brand_ids`/`outlet_ids` assignment; password minimal 12 karakter; TA tidak bisa membuat SA (→ 403). `tenant_id` di body hanya dihormati untuk pemanggil SA — TA selalu membuat ke dalam tenant-nya sendiri dan nilai di body **diabaikan**, bukan ditolak (menolaknya justru mengundang penebakan tenant mana yang ada). Assignment yang menunjuk brand/outlet di luar tenant → 404; assignment yang tak cocok dengan perannya (mis. `brand_ids` untuk OM) → 400. Email unik global → 409. Delete bersifat soft. Response **tidak pernah** memuat `password` maupun `password_hash`.
- **menus/faqs/promotions** — `outlet_id: null` berarti berlaku semua outlet brand; baris ber-`outlet_id` adalah override lokal (lihat 06-ERD.md §3.6). OM hanya boleh membuat baris dengan `outlet_id` = outlet miliknya. Body create **tidak** memuat `tenant_id`: tenant diturunkan dari `brand_id` (brand di luar scope → 404). Bila `outlet_id` diisi, outlet wajib milik `brand_id` yang sama — beda brand → 400 `VALIDATION_ERROR`, outlet di luar scope tenant → 404. Sejak E3-S4 hak tulis mengikuti **level baris**: baris brand (`outlet_id: null`) boleh ditulis SA/TA/BM (BM hanya brand yang di-assign), OM hanya boleh membacanya → 403 bila mencoba menulis. Baris outlet boleh ditulis SA/TA, BM untuk outlet brand-nya, dan OM untuk outlet-nya sendiri. Di dalam tenant tapi di luar assignment → 404 (15-RBAC.md §3.2).
- **menus** — `price` dikembalikan sebagai string 2 desimal (`"24000.00"`) mengikuti `NUMERIC(12,2)`; input menerima string atau angka. Nilai negatif, lebih dari 2 desimal, atau `currency` selain 3 huruf → 400 `VALIDATION_ERROR`. Filter list: `brand_id`, `outlet_id`, `category`, `is_available`, `q` (cocok pada `name`, wildcard `%`/`_` di-escape). Urutan: `name` A→Z.
- **faqs** — filter `brand_id`, `outlet_id`, `is_active`; urutan `sort_order` lalu `created_at`.
- **promotions** — validasi `starts_at < ends_at` dan keduanya wajib menyertakan offset timezone (datetime naive → 400). List mendukung `?active=true` = promo yang sedang berjalan saat request (`is_active` ∧ `starts_at ≤ now` ∧ (`ends_at` NULL ∨ `ends_at ≥ now`)); `?active=false` = kebalikannya. Karena kedua batas disimpan TIMESTAMPTZ (instan absolut), evaluasi tidak bergantung timezone outlet — timezone outlet hanya menentukan konversi saat operator memasukkan jam lokal. Urutan: `starts_at` terbaru dulu.

## 5. WhatsApp Instances

| Method & path | Fungsi |
|---|---|
| GET /whatsapp-instances?tenant_id=&outlet_id= | List instance + status koneksi |
| POST /whatsapp-instances | Daftarkan instance untuk sebuah outlet (1:1) |
| POST /whatsapp-instances/{id}/pair | Mulai pairing → response berisi QR code (base64) dari WUZAPI |
| GET /whatsapp-instances/{id}/status | Status real-time: disconnected / pairing / connected |
| DELETE /whatsapp-instances/{id} | Putuskan sesi & hapus instance |

`wuzapi_token` dan `webhook_secret` tidak pernah dikembalikan di response API — keduanya tidak ada di schema response, bukan sekadar disembunyikan.

**Scope pada list.** Sama seperti `GET /brands`/`GET /outlets`: `?tenant_id=` **wajib** untuk SA (tanpa itu → 400 `VALIDATION_ERROR`), diabaikan untuk peran lain (scope dari token). `?outlet_id=` adalah filter tambahan.

**Aturan create.** Body hanya `outlet_id` + `phone_number`; `tenant_id` diturunkan dari outlet (outlet di luar scope → 404), tidak pernah dari input klien. `phone_number` dinormalisasi ke digit format internasional tanpa `+`/pemisah (mis. `+62 812-3456-7890` → `6281234567890`); format lokal berawalan `0` ditolak 400 karena kode negara tidak bisa ditebak. `webhook_secret` di-generate server (`secrets.token_urlsafe`), tidak pernah dikirim klien. Duplikat outlet **atau** nomor → 409 `RESOURCE_CONFLICT`; keduanya dicek sebelum WUZAPI dipanggil agar tidak meninggalkan sesi yatim di provider.

```json
// POST /whatsapp-instances — Request
{ "outlet_id": "0f6c…", "phone_number": "+62 812-3456-7890" }

// Response 201
{
  "data": {
    "id": "9a1e…", "tenant_id": "3b7c…", "outlet_id": "0f6c…",
    "phone_number": "6281234567890", "wuzapi_instance_id": "wz-outlet-17",
    "status": "disconnected", "last_connected_at": null,
    "created_at": "2026-07-23T10:00:00Z", "updated_at": "2026-07-23T10:00:00Z"
  },
  "meta": {}
}

// POST /whatsapp-instances/{id}/pair — Response 200
{ "data": { "qr_code": "iVBORw0KGgo…", "expires_in": 60 }, "meta": {} }

// GET /whatsapp-instances/{id}/status — Response 200
{ "data": { "id": "9a1e…", "status": "connected", "last_connected_at": "2026-07-23T10:02:11Z" }, "meta": {} }
```

**Perilaku status.** Endpoint status menanyakan WUZAPI secara langsung dan menyimpan hasilnya bila berubah (`connected` juga men-stamp `last_connected_at`). Bila WUZAPI tidak bisa dihubungi, endpoint ini mengembalikan **status terakhir yang tercatat** (200) — bukan 503 — agar operator tetap bisa membaca kondisi terakhir. Status di luar kosakata yang dikenal dipetakan ke `disconnected`.

**Kegagalan WUZAPI.** Register dan pair mengembalikan 503 `WHATSAPP_GATEWAY_UNAVAILABLE` bila provider gagal. DELETE bersifat best-effort: bila logout ke WUZAPI gagal, baris tetap dihapus (204) supaya outlet bisa didaftarkan ulang — sesi menggantung di provider dibersihkan manual.

## 6. Conversations (read-only)

| Method & path | Fungsi |
|---|---|
| GET /conversations?outlet_id=&status=&q= | List percakapan (sort: last_message_at desc) |
| GET /conversations/{id} | Detail + info pelanggan |
| GET /conversations/{id}/messages?page= | Riwayat pesan (inbound/outbound) |

Percakapan bersifat read-only lewat API ini di MVP; kirim pesan manual/handoff adalah fitur Fase 3 (lihat 02-PRD.md F13). Tidak ada use case tulis sama sekali di lapisan application untuk resource ini — bukan sekadar endpoint yang belum dipasang.

**Status implementasi (E4-S2).** `GET /conversations` menerima `?outlet_id=`, `?status=`, `?q=` (cocok pada nomor atau nama pelanggan — **bukan** isi pesan, lihat pertimbangan privasi 15 §5; wildcard `%`/`_` di-escape), plus paging `?page=`/`?per_page=`. Urutan `last_message_at` terbaru dulu. `GET /conversations/{id}/messages` dipaging dan diurutkan **terlama dulu** — transkrip dibaca maju, kebalikan dari daftar thread.

Scope: SA wajib menyebut `?tenant_id=` untuk list, tetapi tidak bisa membaca satu thread lintas tenant (→ 400) — membaca isi percakapan pelanggan adalah aksi yang harus berlangsung di dalam satu tenant. BM melihat thread dari outlet-outlet brand yang di-assign; assignment brand di-resolve jadi daftar outlet per request, sehingga mencabut brand langsung mempersempit hasil request berikutnya. OM hanya outlet-nya sendiri. Di dalam tenant tapi di luar assignment → 404.

## 6a. Analytics (read-only, E7-S6)

| Method & path | Fungsi |
|---|---|
| GET /analytics/outlets?tenant_id=&starts_at=&ends_at= | Agregat per outlet dalam rentang waktu |
| GET /analytics/daily?tenant_id=&outlet_id=&starts_at=&ends_at= | Deret harian |

```json
// Response 200 — GET /analytics/outlets
{
  "data": [
    {
      "outlet_id": "…", "conversations": 5,
      "inbound_messages": 20, "outbound_messages": 20,
      "fallback_replies": 2, "fallback_rate": 0.1,
      "unknown_replies": 4, "unknown_rate": 0.2,
      "ai_latency_ms_avg": 900, "ai_latency_ms_p95": 1800
    }
  ],
  "meta": { "starts_at": "…", "ends_at": "…", "unknown_rate_is_approximate": true }
}
```

**Dua angka berbeda, dan hanya satu yang pasti:**

- `fallback_replies` — pipeline **tidak mendapat jawaban sama sekali** (AI mati, tak dikonfigurasi, atau balasan kosong) lalu mengirim teks fallback. Diukur persis dari `messages.ai_model IS NULL` (E4-S3).
- `unknown_replies` — model **menjawab**, tapi menolak mengarang karena datanya tak ada (aturan 2 prompt, 12 §2.1). Dibaca dari `messages.declined_to_answer`, yang ditulis sekali saat balasan dibuat (migrasi 0002) — bukan dipulihkan dari teks saat query jalan. `meta.unknown_rate_is_approximate` **tetap `true`**: yang membaik adalah stabilitasnya antar periode, bukan ketepatan penilainya, yang masih heuristik kata. Penjelasan penuh di 12 §5.

Rasio selalu dikirim bersama pencacahnya: `10%` sendirian menyembunyikan apakah sampelnya 20 balasan atau 2.

**Rentang waktu.** Default 30 hari terakhir; wajib tz-aware (naive → 400, karena akan dibaca sebagai waktu server dan menggeser semua hitungan); maksimal 366 hari (tanpa batas, satu tahun nyasar di kotak tanggal jadi table scan). Scope mengikuti 15 §2 seperti conversations: SA wajib `?tenant_id=`, BM melihat outlet dari brand yang di-assign, OM hanya outlet-nya. Menanyakan outlet milik orang lain menghasilkan **data kosong**, bukan error yang justru mengonfirmasi outlet itu ada.

## 7. Webhook WUZAPI

### POST /webhooks/wuzapi

Endpoint publik (tanpa JWT) yang menerima event pesan masuk dari WUZAPI. Berbeda dari admin API, endpoint ini tetap memakai amplop standar (`{"data": …}` / `{"error": …}`, §1) — WUZAPI hanya butuh status 2xx.

- **Autentikasi:** header `X-Webhook-Secret` dicocokkan (konstan-waktu) dengan `whatsapp_instances.webhook_secret` dari instance yang diidentifikasi `instance_id` di payload. Secret hilang/salah **atau** `instance_id` tak dikenal → **401 `WEBHOOK_INVALID_SECRET`**, tidak diproses. Instance tak dikenal sengaja tidak dibedakan dari secret salah agar keberadaan `instance_id` tidak bisa diprobe.
- **Scope dari instance, bukan payload:** `tenant_id`/`outlet_id` yang dipakai untuk mencatat diambil dari instance hasil resolve — tidak pernah dari body — sehingga payload palsu tidak bisa menulis ke tenant lain.
- **Idempotensi:** `wa_message_id` duplikat → 200 `{"data": {"status": "duplicate_ignored"}}` (bukan error, agar WUZAPI tidak retry terus). Dijamin cek `exists_by_wa_message_id` + constraint UNIQUE sebagai backstop.
- **Respons cepat:** pesan divalidasi & dicatat sinkron (agar idempotensi bertahan lintas retry/restart), lalu 200 dikembalikan; penyusunan + pengiriman balasan berjalan sebagai **FastAPI BackgroundTask** yang membuka session DB sendiri. Kegagalan di background tidak pernah mengubah status webhook — WUZAPI sudah menerima 200-nya.
- **Balasan (E6-S4):** MVP membalas **echo** teks pelanggan untuk memvalidasi jalur outbound; Sprint 3 (E5) menggantinya dengan pipeline AI tanpa mengubah plumbing kirim/catat/throttle. Pengiriman di-retry 2x dengan exponential backoff; kegagalan final tetap tercatat sebagai message `outbound` dengan `wa_message_id` NULL. Balasan yang kena throttle (§8) di-drop dan tidak menghasilkan baris outbound.
- **Normalisasi & nomor asing:** `from` dinormalisasi seperti §5; nomor yang tak bisa diparse → dilog & diabaikan (200 `ignored`), tidak meng-crash pipeline.

```json
// Request (bentuk payload mengikuti WUZAPI; contoh disederhanakan — bentuk final masih asumsi, §9)
{
  "instance_id": "wz-outlet-17",
  "message_id": "3EB0…",
  "from": "6281234567890",
  "sender_name": "Andi",
  "type": "text",
  "text": "Halo, jam buka hari ini sampai jam berapa?",
  "timestamp": 1753167600
}

// Response 200 — pesan baru tercatat
{ "data": { "status": "accepted" }, "meta": {} }

// Response 200 — duplikat / event non-pesan
{ "data": { "status": "duplicate_ignored" }, "meta": {} }
{ "data": { "status": "ignored" }, "meta": {} }
```

Event non-pesan (status koneksi, receipt) dan pesan non-teks di MVP di-abaikan (`ignored`) dan tidak memicu pipeline AI; pencatatannya untuk monitoring menyusul (E6-S5).

## 8. Rate Limiting & Keamanan

- Admin API: 60 request/menit per token (429 bila lewat).
- **Webhook per instance (Sprint 4, sudah aktif):** maksimal `WEBHOOK_THROTTLE_MAX` event per `WEBHOOK_THROTTLE_WINDOW_SECONDS` per instance (default 60/60s) — rem banjir per outlet, bukan aturan bisnis. Event yang melewati kuota **di-drop tanpa dicatat** dan dijawab `200 {"status": "rate_limited"}`, bukan 429: 4xx justru membuat WUZAPI mengulang kiriman yang sedang kita buang. Kuota dihitung **setelah** verifikasi secret, supaya payload palsu ber-`instance_id` tebakan tidak bisa menghabiskan jatah outlet sungguhan.
- **Throttle balasan per pelanggan (E6-S6):** maksimal `REPLY_THROTTLE_MAX` balasan per `REPLY_THROTTLE_WINDOW_SECONDS` per nomor pelanggan (default 5/60s), untuk menahan spam dan biaya AI.
- Kedua counter di atas masih **in-memory per proses** (`infrastructure/messaging/throttle.py`, satu implementasi fixed-window untuk keduanya). Dengan lebih dari satu container, tiap proses punya jatah sendiri, sehingga limit efektif berlipat sebanyak jumlah container. Ini diterima secara sadar selama deploy MVP masih satu container; pemindahan ke Redis (bersama throttle login) dijadwalkan Sprint 5 dan **wajib selesai sebelum menambah replika app** (09 §7 langkah 2, AGENTS §10 #14).
- Semua endpoint hanya lewat HTTPS (Nginx, lihat 09-Deployment.md). CORS dibatasi ke origin dashboard.
- Response error tidak pernah membocorkan detail internal (stack trace, query).

## 9. Pertanyaan Terbuka

- Kontrak WUZAPI final (payload event **dan** endpoint admin/session) perlu diverifikasi terhadap versi WUZAPI yang dipakai — contoh di §7 dan asumsi yang dipakai §5 masih asumsi. Seluruh asumsi terkumpul di satu file (`infrastructure/gateways/wuzapi_gateway.py`) dan dipatok oleh `tests/unit/infrastructure/test_wuzapi_gateway.py`; verifikasi cukup mengubah dua file itu.
- Endpoint manajemen `knowledge_documents` (CRUD + trigger re-embedding) — didetailkan saat fase RAG (13-RAG-Architecture.md).
- Webhook signature berbasis HMAC (bukan shared secret polos) sebagai penguatan Fase 2.
