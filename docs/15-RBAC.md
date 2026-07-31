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
- Fase MVP: cukup `super_admin` + `tenant_admin` yang aktif dipakai (07-API-Specification.md §2); BM/OM sudah ada di skema tapi UI/alurnya menyusul Fase 2.
- Status implementasi Sprint 1: pada endpoint tenant/brand/outlet, peran BM/OM masih ditolak **403** (belum ada penyaringan per-assignment). Hak baca ber-scope (`R*`) untuk BM/OM di tabel §2 dikerjakan bersama E2-S5 di Sprint 5 — matriks di atas tetap jadi target, bukan cerminan kode saat ini.
- Status implementasi Sprint 3 (katalog `/menus`, `/faqs`, `/promotions`): aksi tulis hanya SA/TA (`Role.can_manage_catalog()`), BM/OM → **403**; aksi baca terbuka untuk semua peran tapi ter-scope ke tenant token (belum disaring per assignment brand/outlet). Hak `CRUD*` BM dan `CRUD*` OM atas baris outlet-nya menyusul di E3-S4 (Sprint 5) — pelebarannya cukup mengubah predikat `can_manage_catalog()` plus penyaringan assignment.

## 4. Audit

- Semua aksi tulis (C/U/D) oleh operator dicatat: siapa, kapan, resource apa, dari role/scope apa — minimal via log terstruktur ber-`user_id` di MVP; tabel `audit_logs` khusus dipertimbangkan Fase 2 (06-ERD.md §6).
- Login gagal & rate limit tercatat (07-API-Specification.md §3).

## 5. Pertanyaan Terbuka

- Custom role / permission granular per tenant — tidak direncanakan; ditinjau ulang hanya bila ada permintaan tenant nyata.
- Siapa yang boleh melihat isi percakapan penuh vs ringkasan (pertimbangan privasi pelanggan) — saat ini semua peran ber-scope boleh read penuh; revisit bersama kebijakan retensi (02-PRD.md §12).
- SSO/2FA untuk operator — dipertimbangkan sebelum tenant eksternal pertama.
