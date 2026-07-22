# Database Design — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 03-System-Architecture.md, 06-ERD.md (skema kolom lengkap), 13-RAG-Architecture.md, 14-Multi-Tenant-Design.md

## 1. Tujuan Dokumen

Dokumen ini menjelaskan desain database di level strategi dan konvensi: teknologi, prinsip penamaan, strategi migrasi, indexing, dan pertimbangan operasional. Definisi kolom per tabel yang lengkap ada di 06-ERD.md — dokumen ini tidak mengulangnya.

## 2. Teknologi

- **PostgreSQL 16+** sebagai database utama (satu database, satu skema `public` untuk MVP).
- **SQLAlchemy 2.0 (async)** sebagai ORM di lapisan Infrastructure (lihat 04-Clean-Architecture.md — entity domain tidak bergantung langsung pada ORM).
- **Alembic** untuk migrasi skema, dijalankan otomatis saat deploy (lihat 09-Deployment.md).
- **pgvector** (extension) disiapkan untuk fase RAG — kolom `embedding` di `knowledge_documents` (lihat 13-RAG-Architecture.md); belum wajib aktif di MVP.
- **Redis** (opsional) bukan bagian skema relasional — dipakai untuk cache konteks outlet dan rate limiting, bukan sumber kebenaran.

## 3. Daftar Tabel Inti

| Tabel | Fungsi | Catatan |
|---|---|---|
| tenants | Grup restoran (akar hierarki) | |
| brands | Brand di dalam tenant | |
| outlets | Cabang di dalam brand | Termasuk jam buka & timezone |
| users | Operator internal (4 peran RBAC) | + junction `user_brand_assignments`, `user_outlet_assignments` |
| whatsapp_instances | 1 nomor WA per outlet (WUZAPI) | Kunci Tenant Resolver |
| menus | Item menu (level brand, override per outlet) | |
| faqs | FAQ (level brand, override per outlet) | |
| promotions | Promo berjangka waktu | |
| knowledge_documents | Dokumen pengetahuan bebas (sumber RAG) | Kolom embedding menyusul |
| conversations | 1 baris per pelanggan per outlet | |
| messages | 1 baris per pesan (inbound/outbound) | **Perubahan dari draft awal** — dipisah dari conversations demi audit, analytics, dan histori konteks AI |

## 4. Konvensi

- **Primary key:** `id UUID DEFAULT gen_random_uuid()` di semua tabel. UUID dipilih agar ID aman diekspos di API dan tidak bocor urutan/volume data antar tenant.
- **Penamaan:** tabel plural snake_case (`whatsapp_instances`), kolom snake_case, FK berpola `<singular>_id`.
- **Timestamp:** `created_at`/`updated_at TIMESTAMPTZ` di semua tabel; `updated_at` diperbarui via trigger atau ORM hook. Selalu simpan UTC; konversi timezone (jam buka, promo aktif) dilakukan di Application Layer memakai `outlets.timezone`.
- **Soft delete:** `deleted_at TIMESTAMPTZ NULL` pada data master. Query normal selalu memfilter `deleted_at IS NULL`. Data percakapan (`conversations`, `messages`) tidak di-soft-delete — tunduk pada kebijakan retensi (terbuka, lihat 02-PRD.md §12).
- **Enum:** disimpan sebagai VARCHAR dengan CHECK constraint (bukan tipe ENUM Postgres) agar penambahan nilai tidak butuh migrasi tipe. Nilai valid didefinisikan di lapisan Domain.
- **JSONB:** dipakai terbatas untuk data berstruktur longgar (`tenants.settings`, `outlets.opening_hours`). Data yang di-query/difilter rutin harus jadi kolom, bukan masuk JSONB.

## 5. Isolasi Multi-Tenant

Strategi: **shared database, shared schema, discriminator column** (`tenant_id`), sesuai 14-Multi-Tenant-Design.md.

- Setiap tabel yang membawa data tenant memiliki kolom `tenant_id` — termasuk tabel level bawah (menus, messages) secara denormalisasi, agar setiap query bisa (dan wajib) difilter `tenant_id` tanpa join.
- Penegakan di lapisan aplikasi: repository di Infrastructure Layer menerima `tenant_id` dari context request dan menyertakannya di semua query — bukan kepercayaan pada filter di endpoint.
- **Row-Level Security (RLS) Postgres** dicatat sebagai lapisan pertahanan kedua yang layak diaktifkan setelah MVP: policy per tabel `USING (tenant_id = current_setting('app.tenant_id')::uuid)`. Ditunda dari MVP untuk mengurangi kompleksitas awal, tapi skema sudah kompatibel.
- `ON DELETE RESTRICT` di FK hierarki; penghapusan entitas hierarki hanya lewat soft delete yang disengaja.

## 6. Strategi Index

Prinsip: index mengikuti jalur query terpanas di pipeline pesan (setiap pesan masuk memicu rangkaian lookup yang sama).

| Index | Melayani |
|---|---|
| `whatsapp_instances(phone_number)` UNIQUE | Tenant Resolver — lookup pertama setiap pesan masuk |
| `conversations(outlet_id, customer_phone)` UNIQUE | Find-or-create percakapan |
| `messages(conversation_id, created_at DESC)` | Ambil N pesan terakhir untuk histori konteks AI |
| `messages(wa_message_id)` UNIQUE (partial, WHERE NOT NULL) | Idempotensi webhook — tolak event duplikat WUZAPI |
| `menus(brand_id, outlet_id) WHERE deleted_at IS NULL` | Context Builder |
| `faqs(brand_id, outlet_id) WHERE deleted_at IS NULL` | Context Builder |
| `promotions(brand_id, outlet_id, starts_at, ends_at)` | Context Builder — promo aktif |
| `users(email)` UNIQUE | Login |
| Semua kolom FK | Join & pengecekan RESTRICT |

Index vektor (`ivfflat`/`hnsw` pada `knowledge_documents.embedding`) menyusul di fase RAG.

## 7. Migrasi & Seed

- Semua perubahan skema lewat Alembic; tidak ada perubahan manual di database.
- Migrasi harus reversible (ada `downgrade`) sepanjang memungkinkan.
- Seed data pengembangan: 1 tenant demo → 2 brand → 3 outlet, beberapa menu/FAQ/promo, dan 1 user per peran — dipakai untuk pengembangan lokal dan test integrasi.
- Urutan pembuatan tabel mengikuti hierarki FK: tenants → brands → outlets → (users, whatsapp_instances, menus, faqs, promotions, knowledge_documents) → conversations → messages.

## 8. Pertimbangan Operasional

- **Backup:** `pg_dump` harian minimal di MVP; PITR (WAL archiving) dipertimbangkan saat sudah ada tenant produksi nyata.
- **Volume:** tabel `messages` adalah satu-satunya tabel yang tumbuh cepat. Rencana bila volume tinggi: partisi per bulan + kebijakan retensi. Ditunda sampai ada data volume nyata (lihat 06-ERD.md §6).
- **Connection pooling:** pool bawaan SQLAlchemy async cukup untuk MVP satu instance FastAPI; PgBouncer dipertimbangkan saat scaling horizontal.
- **Observability:** aktifkan `log_min_duration_statement` di staging untuk menangkap query lambat sejak dini.

## 9. Pertanyaan Terbuka

- Kapan RLS diaktifkan sebagai lapisan pertahanan kedua (target: sebelum tenant eksternal pertama).
- Kebijakan retensi `messages`/`conversations` (privasi & biaya) — menunggu keputusan produk.
- Perlu-tidaknya tabel audit log perubahan data master (lihat 06-ERD.md §6).
