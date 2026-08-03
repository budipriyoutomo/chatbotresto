# RBAC — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 06-ERD.md §3.4, 07-API-Specification.md §2, 14-Multi-Tenant-Design.md

## 1. Model

RBAC memakai **4 peran tetap** (bukan permission matrix custom per tenant — kesederhanaan dulu, custom role dicatat sebagai kemungkinan jauh di depan). Peran disimpan di `users.role`; scope BM/OM lewat tabel junction `user_brand_assignments` / `user_outlet_assignments` (06-ERD.md §3.4).

| Peran | Kode | Scope | Ringkas |
|---|---|---|---|
| Super Admin | `super_admin` | Seluruh platform (lintas tenant) | Operator platform — provisioning tenant, monitoring global |
| Tenant Admin | `tenant_admin` | Satu tenant | Pemilik grup restoran — kelola semua brand/outlet/user tenant-nya |
| Brand Manager | `brand_manager` | Brand yang di-assign (bisa >1) | Kelola katalog brand + pantau outlet-outletnya |
| Outlet Manager | `outlet_manager` | Outlet yang di-assign (bisa >1) | Operasional harian satu/beberapa outlet |

Aturan struktural:

- `super_admin` memiliki `tenant_id = NULL` (satu-satunya peran lintas tenant); peran lain **wajib** ber-`tenant_id`.
- Satu user tepat satu peran. Kebutuhan "BM sekaligus OM di brand lain" dipenuhi dengan assignment BM di kedua brand, atau dua akun — tidak ada multi-role.
- Assignment BM/OM hanya boleh menunjuk brand/outlet **dalam tenant user tersebut** (validasi di Application Layer).
- TA tidak bisa membuat/mengubah user menjadi `super_admin` (11-Coding-Standards / 07-API-Specification catatan users).

## 2. Matriks Permission

Legenda: C=create, R=read, U=update, D=delete(soft), – = tidak ada akses. Semua akses otomatis ter-scope (14-Multi-Tenant-Design.md); "R*" = read hanya dalam assignment.

| Resource | super_admin | tenant_admin | brand_manager | outlet_manager |
|---|---|---|---|---|
| Tenants | CRUD | R (miliknya), U terbatas (profil/settings) | – | – |
| Brands | CRUD | CRUD | R* | – |
| Outlets | CRUD | CRUD | R* (outlet brand-nya) | R* + U terbatas (jam buka, telepon outlet-nya) |
| Users + assignments | CRUD | CRUD (dalam tenant, non-SA) | – | – |
| Menus / FAQs / Promotions (baris brand, `outlet_id NULL`) | CRUD | CRUD | CRUD* (brand-nya) | R |
| Menus / FAQs / Promotions (baris outlet) | CRUD | CRUD | CRUD* (outlet brand-nya) | CRUD* (outlet-nya saja) |
| WhatsApp Instances | CRUD + pair | CRUD + pair | R* | R* (status saja) |
| Conversations & Messages | R | R | R* | R* |
| Knowledge Documents (fase RAG) | CRUD | CRUD | CRUD* (scope brand) | R |
| Platform ops (health, metrik lintas tenant) | R | – | – | – |

Keputusan yang perlu digarisbawahi:

- **OM boleh CRUD katalog outlet-nya** (menu lokal/override, promo lokal, FAQ lokal) tapi hanya **read** baris level brand — konsistensi brand dijaga BM/TA, fleksibilitas lokal tetap ada (sejalan dengan pola override di 14-Multi-Tenant-Design.md §5).
- **Pairing WA hanya SA/TA** — memindahkan nomor WA adalah operasi paling berisiko (14-Multi-Tenant-Design.md §4).
- **Percakapan read-only untuk semua peran** di MVP; membalas manual datang bersama fitur handoff (02-PRD.md F13).

## 3. Penegakan Teknis

- JWT memuat `user_id`, `role`, `tenant_id`; assignment BM/OM di-resolve dari DB per request (bukan di token — agar pencabutan assignment langsung berlaku) dan dibungkus dalam `RequestContext` (04-Clean-Architecture.md §3.2).
- Dua tahap pengecekan di Application Layer: **(1) permission** — bolehkah peran ini melakukan aksi ini (403 bila tidak); **(2) scope** — apakah resource berada dalam tenant/brand/outlet user (404 bila tidak, 07-API-Specification.md §1).
- Penegakan di use case/repository, bukan hanya dekorator router — endpoint baru yang lupa dekorator tidak boleh otomatis terbuka.
- **Status implementasi Sprint 5: matriks §2 sudah ditegakkan untuk keempat peran.** Tabel di atas kini cerminan kode, bukan target.

### 3.1 Predikat peran (domain/value_objects/role.py)

| Predikat | Menjawab | Peran |
|---|---|---|
| `can_manage_tenants()` | CRUD tenant | SA |
| `can_manage_organization()` | CRUD brand & outlet | SA, TA |
| `can_manage_users()` | CRUD user + assignment | SA, TA |
| `can_manage_whatsapp()` | daftar/pair/hapus nomor WA | SA, TA |
| `can_read_brands()` | baca brand | semua kecuali OM |
| `can_manage_brand_catalog()` | tulis baris katalog level brand (`outlet_id NULL`) | SA, TA, BM |
| `can_manage_outlet_catalog()` | tulis baris katalog level outlet | semua, dalam scope-nya |

`can_manage_organization()` dan `can_manage_users()` sengaja dipisah meski hari ini menjawab sama: administrasi user adalah jalan pemberian privilese itu sendiri, jadi melebarkan salah satunya tidak boleh diam-diam melebarkan yang lain.

### 3.2 Di mana scope disaring

| Resource | Penyaringan |
|---|---|
| Brands | BM: `only_ids=ctx.brand_ids` pada list, dan 404 pada get di luar assignment. OM: 403 (tak punya akses brand sama sekali) |
| Outlets | BM: `only_brand_ids`; OM: `only_ids`. Get di luar assignment → 404 |
| Outlet update | OM hanya boleh `opening_hours` dan `phone` (`OUTLET_MANAGER_EDITABLE_FIELDS`); field lain → 403 tentang *field*, bukan tentang baris |
| Katalog | `require_catalog_write(ctx, brand_id, outlet_id)` — gerbang **sadar-target**: baris brand butuh `can_manage_brand_catalog()`, lalu assignment disaring. Karena izinnya bergantung pada baris mana, gerbang ini berjalan **setelah** target diketahui |
| Conversations | BM: outlet-outlet dari brand yang di-assign (di-resolve per request, bukan didenormalisasi — cabut brand, request berikutnya langsung menyempit). OM: `ctx.outlet_ids` |
| WhatsApp instances | OM: hanya instance outlet-nya; di luar itu 404 |

**Beda 403 dan 404 di sini penting.** Peran yang salah untuk *jenis* aksi → **403** (tidak membocorkan apa pun — pernyataan tentang peran, bukan tentang data). Peran yang benar tapi baris di luar assignment → **404**, karena 403 sudah membuktikan barisnya ada (07 §1).

- Satu-satunya read yang **tidak** ber-filter tenant adalah `UserRepository.get()`: lookup itulah yang *menetapkan* tenant sebuah request, dan SA tidak punya tenant untuk difilter. Id-nya selalu dari JWT bertanda tangan, tidak pernah dari URL. Endpoint administrasi memakai `get_in_tenant()` (11 §5).

## 4. Audit

- Semua aksi tulis (C/U/D) oleh operator dicatat: siapa, kapan, resource apa, dari role/scope apa — minimal via log terstruktur ber-`user_id` di MVP; tabel `audit_logs` khusus dipertimbangkan Fase 2 (06-ERD.md §6).

**Status implementasi (Sprint 5).** Terpasang sebagai **middleware** (`api/audit.py`), bukan dekorator per-endpoint — persis pola yang §3 peringatkan: endpoint baru yang lupa dekorator akan diam-diam tak terekam. Satu baris per percobaan tulis pada logger `app.audit`:

```
audit action=POST path=/api/v1/brands status=201 user_id=<uuid> role=tenant_admin tenant_id=<uuid>
```

Tiga keputusan yang disengaja:

- **Percobaan yang gagal ikut dicatat** — upaya menyentuh data tenant lain justru lebih menarik daripada yang berhasil, jadi status code direkam, bukan dipakai sebagai filter. Percobaan tanpa autentikasi tercatat sebagai `user_id=anonymous`.
- **Body request tidak pernah masuk** — di dalamnya ada password, teks katalog, dan data pelanggan. Identifier dan hasilnya sudah cukup menjawab "siapa mengubah apa, kapan" (AGENTS §7 #6).
- **Webhook dikecualikan** — itu trafik mesin ber-secret per-instance, bukan aksi operator, dan volumenya akan menenggelamkan jejak yang justru ingin dibaca.
- Login gagal & rate limit tercatat (07-API-Specification.md §3).

## 5. Pertanyaan Terbuka

- Custom role / permission granular per tenant — tidak direncanakan; ditinjau ulang hanya bila ada permintaan tenant nyata.
- Siapa yang boleh melihat isi percakapan penuh vs ringkasan (pertimbangan privasi pelanggan) — saat ini semua peran ber-scope boleh read penuh; revisit bersama kebijakan retensi (02-PRD.md §12).
- SSO/2FA untuk operator — dipertimbangkan sebelum tenant eksternal pertama.
