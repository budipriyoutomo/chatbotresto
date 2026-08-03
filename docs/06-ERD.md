# ERD — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 02-PRD.md, 03-System-Architecture.md, 05-Database-Design.md, 14-Multi-Tenant-Design.md, 15-RBAC.md

## 1. Tujuan Dokumen

Dokumen ini merinci entity-relationship diagram (ERD) platform: entitas inti, kolom, tipe data, dan relasi antar tabel. Skema mengikuti hierarki multi-tenant **Tenant → Brand → Outlet** (lihat 14-Multi-Tenant-Design.md) dan daftar tabel inti di 05-Database-Design.md.

Konvensi umum:

- Primary key semua tabel: `id UUID` (default `gen_random_uuid()`).
- Semua tabel punya `created_at TIMESTAMPTZ NOT NULL DEFAULT now()` dan `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()` (tidak diulang di tiap tabel di bawah).
- Soft delete memakai `deleted_at TIMESTAMPTZ NULL` pada tabel data master (tenants, brands, outlets, users, menus, faqs, promotions, knowledge_documents).
- Kolom denormalisasi `tenant_id` disertakan di tabel level bawah (outlets, menus, dst.) untuk mempermudah penegakan isolasi tenant di setiap query, meski secara relasional bisa diturunkan lewat join.

## 2. Diagram ERD

```mermaid
erDiagram
    TENANTS ||--o{ BRANDS : "memiliki"
    TENANTS ||--o{ USERS : "memiliki"
    BRANDS ||--o{ OUTLETS : "memiliki"
    BRANDS ||--o{ MENUS : "menu level brand"
    BRANDS ||--o{ FAQS : "faq level brand"
    BRANDS ||--o{ PROMOTIONS : "promo level brand"
    OUTLETS ||--o{ MENUS : "override/menu lokal"
    OUTLETS ||--o{ FAQS : "faq lokal"
    OUTLETS ||--o{ PROMOTIONS : "promo lokal"
    OUTLETS ||--|| WHATSAPP_INSTANCES : "punya 1 nomor WA"
    OUTLETS ||--o{ CONVERSATIONS : "percakapan pelanggan"
    CONVERSATIONS ||--o{ MESSAGES : "berisi"
    TENANTS ||--o{ KNOWLEDGE_DOCUMENTS : "dokumen pengetahuan"
    BRANDS ||--o{ KNOWLEDGE_DOCUMENTS : "opsional scope brand"
    OUTLETS ||--o{ KNOWLEDGE_DOCUMENTS : "opsional scope outlet"
    USERS }o--o{ BRANDS : "assignment brand manager"
    USERS }o--o{ OUTLETS : "assignment outlet manager"
```

Catatan: `MESSAGES` dipisah dari `CONVERSATIONS` (satu percakapan berisi banyak pesan). Jika 05-Database-Design.md menganggap `conversations` sekaligus menyimpan pesan, pemisahan ini adalah penyempurnaan yang disarankan — satu baris per pesan jauh lebih mudah untuk audit, analytics, dan pembatasan histori konteks AI.

## 3. Definisi Tabel

### 3.1 tenants

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| name | VARCHAR(150) | NOT NULL | Nama grup restoran |
| slug | VARCHAR(100) | NOT NULL, UNIQUE | Identifier URL-safe |
| status | VARCHAR(20) | NOT NULL, DEFAULT 'active' | active / suspended |
| settings | JSONB | NOT NULL, DEFAULT '{}' | Konfigurasi tenant (mis. default bahasa, model AI) |
| deleted_at | TIMESTAMPTZ | NULL | Soft delete |

### 3.2 brands

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | |
| name | VARCHAR(150) | NOT NULL | Nama brand restoran |
| slug | VARCHAR(100) | NOT NULL | UNIQUE per tenant: `(tenant_id, slug)` |
| description | TEXT | NULL | Deskripsi brand, bisa dipakai dalam konteks AI |
| logo_url | VARCHAR(500) | NULL | |
| status | VARCHAR(20) | NOT NULL, DEFAULT 'active' | |
| deleted_at | TIMESTAMPTZ | NULL | |

### 3.3 outlets

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | Denormalisasi untuk isolasi query |
| brand_id | UUID | NOT NULL, FK → brands.id | |
| name | VARCHAR(150) | NOT NULL | Nama outlet/cabang |
| slug | VARCHAR(100) | NOT NULL | UNIQUE per brand: `(brand_id, slug)` |
| address | TEXT | NULL | |
| city | VARCHAR(100) | NULL | |
| latitude / longitude | NUMERIC(9,6) | NULL | Untuk jawaban lokasi/maps |
| phone | VARCHAR(30) | NULL | Telepon outlet (bukan nomor WA bot) |
| opening_hours | JSONB | NOT NULL, DEFAULT '{}' | Jam buka per hari, sumber jawaban AI |
| timezone | VARCHAR(50) | NOT NULL, DEFAULT 'Asia/Jakarta' | Untuk evaluasi jam buka & promo aktif |
| status | VARCHAR(20) | NOT NULL, DEFAULT 'active' | |
| deleted_at | TIMESTAMPTZ | NULL | |

### 3.4 users

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NULL, FK → tenants.id | NULL hanya untuk Super Admin (lintas tenant) |
| email | VARCHAR(255) | NOT NULL, UNIQUE | Login credential |
| password_hash | VARCHAR(255) | NOT NULL | bcrypt/argon2 |
| full_name | VARCHAR(150) | NOT NULL | |
| role | VARCHAR(30) | NOT NULL | super_admin / tenant_admin / brand_manager / outlet_manager (lihat 15-RBAC.md) |
| is_active | BOOLEAN | NOT NULL, DEFAULT true | |
| last_login_at | TIMESTAMPTZ | NULL | |
| deleted_at | TIMESTAMPTZ | NULL | |

Assignment scope untuk brand_manager/outlet_manager memakai tabel junction:

**user_brand_assignments**: `user_id UUID FK → users.id`, `brand_id UUID FK → brands.id`, PK `(user_id, brand_id)`.
**user_outlet_assignments**: `user_id UUID FK → users.id`, `outlet_id UUID FK → outlets.id`, PK `(user_id, outlet_id)`.

### 3.5 whatsapp_instances

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | |
| outlet_id | UUID | NOT NULL, FK → outlets.id, UNIQUE | 1 outlet = 1 instance WA |
| phone_number | VARCHAR(30) | NOT NULL, UNIQUE | Nomor WA bot outlet — kunci Tenant Resolver |
| wuzapi_instance_id | VARCHAR(100) | NOT NULL, UNIQUE | ID instance di WUZAPI |
| wuzapi_token | VARCHAR(255) | NOT NULL | Disimpan terenkripsi (lihat 03 §8) |
| status | VARCHAR(20) | NOT NULL, DEFAULT 'disconnected' | disconnected / pairing / connected |
| last_connected_at | TIMESTAMPTZ | NULL | |
| webhook_secret | VARCHAR(255) | NOT NULL | Verifikasi payload webhook |

### 3.6 menus

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | |
| brand_id | UUID | NOT NULL, FK → brands.id | Menu didefinisikan minimal di level brand |
| outlet_id | UUID | NULL, FK → outlets.id | NULL = berlaku semua outlet brand; terisi = menu/override khusus outlet |
| category | VARCHAR(100) | NULL | Mis. "Makanan", "Minuman", "Dessert" |
| name | VARCHAR(200) | NOT NULL | |
| description | TEXT | NULL | Sumber konteks AI |
| price | NUMERIC(12,2) | NOT NULL | |
| currency | VARCHAR(3) | NOT NULL, DEFAULT 'IDR' | |
| is_available | BOOLEAN | NOT NULL, DEFAULT true | Habis/tersedia |
| image_url | VARCHAR(500) | NULL | |
| deleted_at | TIMESTAMPTZ | NULL | |

Aturan resolusi konteks AI: ambil menu `brand_id = X AND (outlet_id IS NULL OR outlet_id = Y)`; bila nama sama, baris ber-`outlet_id` menang (override lokal).

### 3.7 faqs

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | |
| brand_id | UUID | NOT NULL, FK → brands.id | |
| outlet_id | UUID | NULL, FK → outlets.id | NULL = berlaku semua outlet brand |
| question | TEXT | NOT NULL | |
| answer | TEXT | NOT NULL | |
| is_active | BOOLEAN | NOT NULL, DEFAULT true | |
| sort_order | INTEGER | NOT NULL, DEFAULT 0 | |
| deleted_at | TIMESTAMPTZ | NULL | |

### 3.8 promotions

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | |
| brand_id | UUID | NOT NULL, FK → brands.id | |
| outlet_id | UUID | NULL, FK → outlets.id | NULL = berlaku semua outlet brand |
| title | VARCHAR(200) | NOT NULL | |
| description | TEXT | NOT NULL | Detail promo — sumber jawaban AI |
| starts_at | TIMESTAMPTZ | NOT NULL | |
| ends_at | TIMESTAMPTZ | NULL | NULL = berlaku sampai dicabut |
| is_active | BOOLEAN | NOT NULL, DEFAULT true | Kill switch manual |
| terms | TEXT | NULL | Syarat & ketentuan |
| deleted_at | TIMESTAMPTZ | NULL | |

Promo "aktif" = `is_active = true AND starts_at <= now() AND (ends_at IS NULL OR ends_at >= now())`, dievaluasi pada timezone outlet.

### 3.9 knowledge_documents

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | |
| brand_id | UUID | NULL, FK → brands.id | NULL = berlaku seluruh tenant |
| outlet_id | UUID | NULL, FK → outlets.id | NULL = berlaku seluruh brand/tenant |
| title | VARCHAR(200) | NOT NULL | |
| content | TEXT | NOT NULL | Isi dokumen (sumber RAG, lihat 13-RAG-Architecture.md) |
| doc_type | VARCHAR(50) | NOT NULL, DEFAULT 'general' | general / sop / policy / dll. |
| is_active | BOOLEAN | NOT NULL, DEFAULT true | |
| embedding | VECTOR | NULL | Kolom pgvector — fase RAG. **Belum dibuat**: migrasi `0001_initial` sengaja menghilangkannya agar MVP tidak bergantung pada extension pgvector; ditambahkan lewat migrasi tersendiri saat fase RAG (13-RAG-Architecture.md) |
| deleted_at | TIMESTAMPTZ | NULL | |

### 3.10 conversations

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | |
| outlet_id | UUID | NOT NULL, FK → outlets.id | |
| customer_phone | VARCHAR(30) | NOT NULL | Nomor WA pelanggan; UNIQUE per outlet: `(outlet_id, customer_phone)` |
| customer_name | VARCHAR(150) | NULL | Dari profil WA bila tersedia |
| detected_language | VARCHAR(10) | NULL | Bahasa terakhir terdeteksi (mis. 'id', 'en', 'ja') |
| status | VARCHAR(20) | NOT NULL, DEFAULT 'active' | active / closed / escalated (fase handoff) |
| last_message_at | TIMESTAMPTZ | NOT NULL | Untuk sorting & retensi |
| anonymized_at | TIMESTAMPTZ | NULL | Terisi setelah job retensi melucuti identitas pelanggan (migrasi 0002). NULL = belum diproses — inilah yang membuat job-nya idempoten |

### 3.11 messages

| Kolom | Tipe | Constraint | Keterangan |
|---|---|---|---|
| id | UUID | PK | |
| conversation_id | UUID | NOT NULL, FK → conversations.id | |
| tenant_id | UUID | NOT NULL, FK → tenants.id | Denormalisasi isolasi |
| direction | VARCHAR(10) | NOT NULL | inbound (pelanggan) / outbound (AI/sistem) |
| content | TEXT | NOT NULL | Isi pesan |
| message_type | VARCHAR(20) | NOT NULL, DEFAULT 'text' | text / image / dll. (MVP: text) |
| wa_message_id | VARCHAR(100) | NULL, UNIQUE | ID pesan dari WUZAPI — idempotensi webhook |
| ai_model | VARCHAR(100) | NULL | Model OpenRouter yang dipakai (outbound) |
| ai_latency_ms | INTEGER | NULL | Observability |
| declined_to_answer | BOOLEAN | NOT NULL, DEFAULT false | Model menjawab tapi menolak mengarang (12 §2.1 aturan 2). Ditulis saat balasan dibuat, dibaca analytics E7-S6. Baris sebelum migrasi 0002 bernilai `false` — belum pernah diklasifikasi |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

## 4. Index Penting

- `whatsapp_instances(phone_number)` — lookup Tenant Resolver di setiap pesan masuk (paling sering diakses).
- `menus(brand_id, outlet_id)`, `faqs(brand_id, outlet_id)`, `promotions(brand_id, outlet_id, starts_at, ends_at)` — Context Builder.
- `conversations(outlet_id, customer_phone)` UNIQUE — temukan/buat percakapan per pelanggan.
- `messages(conversation_id, created_at)` — ambil N pesan terakhir untuk histori konteks AI.
- `messages(wa_message_id)` UNIQUE — tolak webhook duplikat (idempotensi).
- Semua FK di-index sesuai kebiasaan PostgreSQL.

## 5. Aturan Isolasi Multi-Tenant

- Setiap query dari Application Layer wajib menyertakan filter `tenant_id` (dan `brand_id`/`outlet_id` sesuai scope user) — bukan hanya mengandalkan join.
- `ON DELETE` untuk FK hierarki memakai `RESTRICT` (bukan CASCADE) — penghapusan tenant/brand/outlet harus lewat soft delete yang disengaja, untuk mencegah kehilangan data percakapan/audit secara tidak sengaja.
- **Kebijakan retensi data pelanggan (diputuskan 31 Jul 2026, PRD §12): anonimkan, jangan hapus.** Percakapan yang menganggur lebih lama dari `CONVERSATION_RETENTION_DAYS` (default 180 hari) diproses job periodik: `customer_name` dikosongkan, `customer_phone` diganti pseudonim `anon:<conversation_id>`, dan `messages.content` dikosongkan. Baris `conversations`/`messages` **tetap ada** sehingga angka volume, latensi, dan fallback untuk periode itu tidak berubah — menghapus baris akan diam-diam menulis ulang analytics tahun lalu setiap job berjalan.
  - Pseudonim dipakai karena `customer_phone` NOT NULL sekaligus separuh UNIQUE `(outlet_id, customer_phone)`; mengosongkannya akan bertabrakan antar percakapan.
  - Index parsial `ix_conversations_pending_anonymization` (`WHERE anonymized_at IS NULL`) — job hanya mencari baris yang belum diproses, dan itu jadi minoritas seiring histori menumpuk.

## 6. Pertanyaan Terbuka

- Apakah perlu tabel `menu_categories` terpisah (saat ini kategori cukup VARCHAR di `menus`)?
- Versi/riwayat perubahan data master (audit log tabel terpisah vs event sourcing ringan)?
- Partisi tabel `messages` per bulan bila volume pesan tinggi (ditunda sampai ada data volume nyata).
