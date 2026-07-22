# Multi-Tenant Design — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 05-Database-Design.md §5, 06-ERD.md, 15-RBAC.md, 04-Clean-Architecture.md

## 1. Hierarki

```
Tenant (grup restoran)
 └── Brand (merek restoran)          — 1 tenant : N brand
      └── Outlet (cabang)            — 1 brand : N outlet
           └── WhatsApp Instance     — 1 outlet : 1 nomor WA
```

Semantik tiap level:

- **Tenant** = batas kepemilikan data dan batas kepercayaan (trust boundary). Tidak ada data yang menyeberang antar tenant, dalam bentuk apa pun — termasuk lewat jawaban AI, log, atau statistik agregat.
- **Brand** = batas identitas & katalog. Menu/FAQ/promo didefinisikan di sini sebagai default semua outlet-nya; persona AI (nama brand di system prompt) juga per brand.
- **Outlet** = batas operasional & percakapan. Nomor WA, jam buka, timezone, override katalog, dan seluruh percakapan pelanggan hidup di level ini.

Kasus tepi yang valid: restoran tunggal = 1 tenant, 1 brand, 1 outlet (01-Product-Vision.md §3) — hierarki tidak boleh menghalangi kasus paling sederhana ini (onboarding cukup satu alur).

## 2. Model Isolasi Data

**Keputusan: shared database, shared schema, discriminator column (`tenant_id`)** — bukan schema-per-tenant atau database-per-tenant.

Alasan: jumlah tenant fase awal kecil dan bertumbuh pelan (internal tool dulu, 02-PRD.md §5), operasional migrasi jauh lebih sederhana (satu skema untuk semua), dan biaya infrastruktur minimum. Trade-off-nya — isolasi bergantung pada disiplin query — dimitigasi berlapis (§3). Eskalasi ke schema-per-tenant hanya dipertimbangkan bila ada tenant dengan tuntutan compliance khusus.

Konsekuensi skema (sudah diterapkan di 06-ERD.md):

- Kolom `tenant_id` ada di **semua** tabel data tenant, termasuk level bawah (menus, messages) secara denormalisasi — supaya setiap query bisa difilter tanpa join.
- Kunci unik selalu di-scope: `brands(tenant_id, slug)`, `outlets(brand_id, slug)`, `conversations(outlet_id, customer_phone)` — tidak ada uniqueness global yang bisa membocorkan keberadaan data tenant lain (kecuali yang memang global: `users.email`, `whatsapp_instances.phone_number`).

## 3. Penegakan Berlapis

| Lapisan | Mekanisme | Status |
|---|---|---|
| 1. Autentikasi | `tenant_id` diambil dari JWT/`RequestContext` — **tidak pernah** dari parameter request klien (10-CLAUDE.md §3) | MVP |
| 2. Repository | Signature method repository **menuntut** scope secara eksplisit (`tenant_id`, plus `brand_id`/`outlet_id` sesuai kebutuhan); tidak ada method "find all" tanpa scope | MVP |
| 3. API behavior | Resource di luar scope → 404, bukan 403 (07-API-Specification.md §1) | MVP |
| 4. Konteks AI | Context Builder hanya menyusun data outlet yang sedang dilayani; prompt tidak pernah memuat data lintas outlet/tenant (12-Prompt-Engineering.md) | MVP |
| 5. Testing | Test isolasi wajib per repository & per retrieval RAG (11-Coding-Standards.md §5) | MVP |
| 6. Postgres RLS | Policy `tenant_id = current_setting('app.tenant_id')` sebagai jaring pengaman terakhir | Fase 2 — target aktif sebelum tenant eksternal pertama |

## 4. Resolusi Tenant di Pipeline Pesan

Untuk pesan WhatsApp masuk, identitas tenant **tidak berasal dari user** melainkan dari infrastruktur: `whatsapp_instances.phone_number` (nomor tujuan) → outlet → brand → tenant (08-Sequence-Diagram.md §1 langkah 5–6). Implikasi:

- Tabel `whatsapp_instances` adalah titik paling sensitif — salah mapping nomor = percakapan dilayani dengan data outlet yang salah. Karenanya `phone_number` dan `outlet_id` UNIQUE, dan perubahan mapping hanya oleh SA/TA (15-RBAC.md).
- Webhook secret per instance (bukan satu secret global) — kompromi satu instance tidak membuka instance tenant lain.

## 5. Aturan Pewarisan & Override (Brand → Outlet)

Untuk `menus`, `faqs`, `promotions` (06-ERD.md):

1. Baris dengan `outlet_id IS NULL` = default brand, berlaku untuk semua outlet brand tsb.
2. Baris dengan `outlet_id` terisi = data lokal outlet; untuk **item bernama sama**, versi outlet menang (override), dievaluasi di Application Layer sebelum data masuk konteks AI.
3. `knowledge_documents` menambah satu level: `brand_id IS NULL` = berlaku seluruh tenant.

Aturan resolusi ini adalah domain logic (04-Clean-Architecture.md §3.1) dan punya golden test sendiri — bug di sini berarti AI menjawab dengan data cabang lain.

## 6. Isolasi Non-Database

- **Log:** selalu ber-context `tenant_id`/`outlet_id` (03-System-Architecture.md §9) sehingga bisa difilter per tenant; tidak pernah menampilkan data tenant di pesan error yang sampai ke tenant lain.
- **Cache (Redis, bila aktif):** key selalu berprefix `t:{tenant_id}:o:{outlet_id}:…`; flush per tenant harus mungkin.
- **Rate limit & kuota:** dihitung per outlet/instance, bukan global — satu tenant yang kebanjiran pesan tidak boleh menghabiskan kapasitas tenant lain (fair use; kuota formal menunggu model bisnis).
- **Metrik/analytics:** agregasi lintas-tenant hanya untuk operasional internal SA, tidak pernah terekspos di API tenant.

## 7. Lifecycle Tenant

- **Provisioning (MVP, oleh SA):** buat tenant → tenant admin user → brand → outlet → pairing WA. Belum ada self-service signup (menunggu model bisnis).
- **Suspend:** `tenants.status = suspended` → seluruh login user tenant ditolak dan pipeline pesan membalas pesan non-AI netral (atau diam — perlu diputuskan); data tidak dihapus.
- **Offboarding:** soft delete + ekspor data atas permintaan; jadwal purge permanen mengikuti kebijakan retensi (terbuka, 02-PRD.md §12).

## 8. Pertanyaan Terbuka

- Perilaku bot saat tenant suspended: diam total vs auto-reply netral.
- Kebutuhan data residency per tenant (region penyimpanan) bila kelak ada tenant enterprise.
- Kuota per tenant (pesan/bulan, jumlah dokumen RAG) — menunggu model bisnis.
