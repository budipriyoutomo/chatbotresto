# PRD — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 01-Product-Vision.md, 03-System-Architecture.md, 04-Clean-Architecture.md, 05-Database-Design.md, 06-ERD.md, 07-API-Specification.md, 13-RAG-Architecture.md, 14-Multi-Tenant-Design.md, 15-RBAC.md, 16-Roadmap.md, 17-Backlog.md

## 1. Ringkasan

Platform ini adalah layanan AI chatbot berbasis WhatsApp yang multi-tenant, ditujukan untuk grup restoran yang mengelola beberapa brand dan outlet sekaligus. Chatbot menjawab pertanyaan pelanggan (menu, jam buka, promosi, lokasi, dll.) secara otomatis lewat WhatsApp, dengan jawaban yang bersumber dari data resmi milik masing-masing outlet — bukan dari pengetahuan umum AI — untuk menghindari halusinasi.

Arsitektur mengikuti hierarki **Tenant → Brand → Outlet**: satu grup usaha (tenant) dapat memiliki beberapa brand restoran, dan setiap brand dapat memiliki beberapa outlet/cabang, masing-masing dengan nomor WhatsApp, menu, FAQ, dan promosi sendiri.

## 2. Latar Belakang & Masalah

Grup restoran dengan banyak cabang biasanya menangani pertanyaan pelanggan di WhatsApp secara manual per outlet: staf harus membalas pertanyaan berulang seputar menu, harga, jam operasional, lokasi, dan promosi. Ini memakan waktu staf, respons lambat di luar jam kerja, dan informasi antar outlet gampang tidak konsisten karena setiap outlet mengelola sendiri-sendiri.

Masalah yang ingin diselesaikan:

- Respons pelanggan lambat atau tidak ada di luar jam operasional.
- Beban staf outlet untuk menjawab pertanyaan repetitif.
- Informasi (menu/promo/FAQ) tidak konsisten antar outlet dalam satu brand.
- Pemilik grup restoran tidak punya visibilitas terpusat atas percakapan pelanggan di semua outlet.

## 3. Tujuan & Sasaran

Tujuan produk:

- Menyediakan chatbot WhatsApp berbasis AI yang menjawab pelanggan secara otomatis, akurat, dan sesuai data outlet masing-masing.
- Memungkinkan satu grup restoran mengelola banyak brand dan outlet dalam satu platform terpusat, dengan data dan akses yang terisolasi per tenant.
- Memberi tim internal (Super Admin, Tenant Admin, Brand Manager, Outlet Manager) kontrol atas data yang dijadikan sumber jawaban AI (menu, FAQ, promosi).

Metrik keberhasilan awal (indikatif, perlu divalidasi bersama stakeholder):

| Metrik | Target awal |
|---|---|
| Response time chatbot | < 5 detik dari pesan masuk sampai balasan terkirim |
| Tingkat pertanyaan terjawab otomatis tanpa eskalasi manusia | ≥ 70% di fase awal |
| Uptime integrasi WhatsApp (WUZAPI) | ≥ 99% |
| Tenant aktif menggunakan dashboard admin mingguan | Dilacak sejak MVP tersedia |

Catatan: karena fokus saat ini adalah *internal tool* (lihat §5), metrik bisnis seperti retensi tenant berbayar atau ARPU belum menjadi prioritas dan akan ditambahkan setelah model bisnis ditentukan.

## 4. Target Pengguna

**Pengguna akhir (end customer):** pelanggan restoran yang mengirim pesan WhatsApp ke nomor outlet untuk bertanya seputar menu, harga, promo, jam buka, atau lokasi. Karena target dapat mencakup wisatawan/pasar regional, AI mendeteksi bahasa pesan pelanggan secara otomatis dan membalas dalam bahasa yang sama (multi-bahasa, auto-detect).

**Pengguna internal (operator platform):**

| Peran | Cakupan akses | Kebutuhan utama |
|---|---|---|
| Super Admin | Seluruh tenant | Kelola tenant, monitoring sistem, konfigurasi global |
| Tenant Admin | Satu tenant (semua brand/outlet di dalamnya) | Kelola brand, outlet, user, lihat laporan gabungan |
| Brand Manager | Satu brand (semua outlet di dalamnya) | Kelola menu/FAQ/promosi tingkat brand, pantau performa outlet |
| Outlet Manager | Satu outlet | Kelola data spesifik outlet (menu lokal, jam buka, promo lokal), pantau percakapan |

Detail lengkap ada di 15-RBAC.md.

## 5. Ruang Lingkup

### 5.1 Prioritas MVP (rilis pertama)

Berdasarkan arahan produk, MVP difokuskan pada **integrasi WhatsApp + balasan AI dasar** terlebih dahulu, sebelum fitur dashboard/RBAC lanjutan atau RAG canggih dibangun. Cakupan MVP:

- Koneksi nomor WhatsApp outlet melalui WUZAPI, termasuk pairing/QR login instance.
- Alur terima pesan → webhook FastAPI → resolve tenant/brand/outlet dari nomor tujuan → ambil data dasar (menu, FAQ, promosi aktif) → panggil AI (OpenRouter) → kirim balasan.
- Deteksi bahasa pelanggan otomatis dan balasan dalam bahasa yang sama.
- Guardrail prompt dasar agar AI hanya menjawab dari data resmi outlet dan tidak berhalusinasi (lihat 12-Prompt-Engineering.md).
- Struktur data minimal untuk tenant, brand, outlet, menu, FAQ, promosi, dan riwayat percakapan (lihat 05-Database-Design.md), cukup untuk mendukung alur di atas — belum harus lewat UI dashboard penuh, boleh lewat API/admin sederhana.
- Autentikasi dasar untuk operator internal (login, token) agar endpoint API tidak terbuka publik.

### 5.2 Fase berikutnya (di luar MVP, tapi dalam roadmap)

- Dashboard admin lengkap untuk CRUD menu/FAQ/promosi per peran (Super Admin/Tenant Admin/Brand Manager/Outlet Manager) dengan RBAC penuh.
- Manajemen multi-outlet yang matang: penambahan outlet baru mandiri oleh Tenant Admin, pengaturan override data brand→outlet.
- RAG/knowledge base dengan pgvector/Chroma untuk dokumen pengetahuan yang lebih kaya (SOP, dokumen kebijakan, dsb.) di luar data terstruktur menu/FAQ/promosi (lihat 13-RAG-Architecture.md).
- Laporan/analytics percakapan (volume, topik pertanyaan, tingkat eskalasi ke manusia).
- Eskalasi ke staf manusia (handoff) saat AI tidak yakin menjawab.
- Model bisnis & billing — **belum didesain**, akan ditentukan setelah versi internal tool tervalidasi.

### 5.3 Di luar cakupan (out of scope) untuk saat ini

- Channel selain WhatsApp (Instagram, Telegram, web widget, dst.).
- Pemesanan/pembayaran langsung lewat chatbot (transaksional) — MVP bersifat informasional saja.
- Integrasi POS/inventori restoran.
- Billing/subscription tenant.

## 6. Alur Pengguna Utama

**Alur pelanggan (happy path):**

1. Pelanggan mengirim pesan WhatsApp ke nomor outlet (mis. tanya menu atau jam buka).
2. WUZAPI menerima pesan dan meneruskannya via webhook ke FastAPI.
3. Sistem me-resolve pesan ke tenant/brand/outlet berdasarkan nomor WhatsApp tujuan.
4. Sistem mengambil data relevan (menu, FAQ, promosi aktif) milik outlet tersebut sebagai konteks.
5. AI (lewat OpenRouter) menyusun jawaban berdasarkan konteks tersebut, dalam bahasa yang sama dengan pesan pelanggan.
6. Balasan dikirim kembali ke pelanggan lewat WUZAPI.
7. Percakapan dicatat untuk riwayat/audit.

Detail teknis ada di 08-Sequence-Diagram.md.

**Alur operator internal (MVP):** operator login ke API/admin sederhana → mengelola data menu/FAQ/promosi outlet miliknya → data tersebut langsung menjadi sumber jawaban AI untuk outlet itu.

## 7. Kebutuhan Fungsional

| ID | Kebutuhan | Prioritas |
|---|---|---|
| F1 | Sistem dapat menerima pesan WhatsApp masuk lewat webhook WUZAPI dan meneruskannya ke pipeline AI | MVP |
| F2 | Sistem dapat mengenali outlet tujuan dari nomor WhatsApp yang dihubungi | MVP |
| F3 | Sistem dapat mengambil data menu, FAQ, dan promosi aktif milik outlet sebagai konteks jawaban AI | MVP |
| F4 | AI membalas hanya berdasarkan data resmi outlet, menghindari klaim yang tidak didukung data (guardrail anti-halusinasi) | MVP |
| F5 | AI mendeteksi bahasa pesan pelanggan dan membalas dalam bahasa yang sama | MVP |
| F6 | Sistem mencatat riwayat percakapan per pelanggan/outlet | MVP |
| F7 | Operator internal dapat login dan diautentikasi sebelum mengakses data | MVP |
| F8 | Operator dapat membuat/mengubah/menghapus data menu, FAQ, dan promosi milik outlet/brand yang menjadi tanggung jawabnya | Fase 2 |
| F9 | Sistem menegakkan RBAC sesuai peran (Super Admin, Tenant Admin, Brand Manager, Outlet Manager) | Fase 2 |
| F10 | Tenant Admin dapat menambah brand dan outlet baru dalam tenant miliknya | Fase 2 |
| F11 | Sistem mendukung pencarian jawaban berbasis RAG atas dokumen pengetahuan tidak terstruktur | Fase 2/3 |
| F12 | Sistem menyediakan laporan ringkas volume dan topik percakapan per outlet/brand/tenant | Fase 2/3 |
| F13 | AI dapat mengeskalasi percakapan ke staf manusia saat tidak yakin menjawab | Fase 3 |

## 8. Kebutuhan Non-Fungsional

- **Isolasi multi-tenant:** data satu tenant tidak boleh bocor atau terekspos ke tenant lain di level manapun (database, cache, log). Lihat 14-Multi-Tenant-Design.md.
- **Keamanan:** autentikasi wajib untuk seluruh endpoint API internal; kredensial WhatsApp instance (WUZAPI) disimpan terenkripsi; audit trail untuk perubahan data oleh operator.
- **Keandalan:** integrasi WhatsApp harus tahan terhadap gangguan sementara (retry pada kegagalan kirim/terima pesan).
- **Performa:** waktu balasan chatbot ditargetkan di bawah beberapa detik agar terasa real-time bagi pelanggan WhatsApp.
- **Skalabilitas:** arsitektur (FastAPI + PostgreSQL + Redis opsional, lihat 09-Deployment.md) harus mampu menangani penambahan tenant/brand/outlet baru tanpa perubahan struktural besar.
- **Maintainability:** mengikuti Clean Architecture (Domain/Application/Infrastructure/API) dan prinsip SOLID/DDD sesuai 04-Clean-Architecture.md dan 10-CLAUDE.md, dengan standar kode di 11-Coding-Standards.md (Python, type hints, test, linting).
- **Observability:** log dan metrik dasar untuk memantau kesehatan integrasi WhatsApp dan latensi panggilan AI.

## 9. Ringkasan Arsitektur & Tech Stack

- **Backend:** FastAPI (Python), mengikuti Clean Architecture.
- **Integrasi WhatsApp:** WUZAPI sebagai gateway ke WhatsApp.
- **AI:** OpenRouter sebagai penyedia model AI/LLM.
- **Database:** PostgreSQL sebagai penyimpanan utama; Redis opsional untuk cache/queue.
- **Deployment:** Docker Compose (FastAPI, PostgreSQL, Redis, WUZAPI, Nginx) — lihat 09-Deployment.md.
- **Struktur data inti:** tenants, brands, outlets, users, menus, faqs, promotions, knowledge_documents, conversations, whatsapp_instances — lihat 05-Database-Design.md dan 06-ERD.md.
- **Rencana RAG:** pgvector atau Chroma untuk embeddings dokumen pengetahuan pada fase lanjutan — lihat 13-RAG-Architecture.md.

## 10. Risiko & Asumsi

- **Risiko halusinasi AI:** jika guardrail prompt tidak ketat, AI berisiko menjawab dengan informasi yang tidak ada di data outlet (mis. mengarang harga menu). Mitigasi: prompt engineering ketat + validasi bahwa jawaban harus bersumber dari konteks yang diberikan (lihat 12-Prompt-Engineering.md).
- **Risiko ketergantungan pihak ketiga:** WUZAPI (integrasi WhatsApp tidak resmi) dan OpenRouter adalah dependensi eksternal yang dapat berubah kebijakan/harga/stabilitas.
- **Asumsi:** model bisnis/pricing belum final — dokumen ini akan diperbarui begitu keputusan monetisasi dibuat.
- **Asumsi:** dukungan multi-bahasa mengandalkan kemampuan model AI untuk mendeteksi dan membalas dalam bahasa yang sesuai; kualitas untuk bahasa selain Indonesia/Inggris perlu divalidasi.

## 11. Roadmap Ringkas

Lihat 16-Roadmap.md untuk rincian Sprint 1–7 dan 17-Backlog.md untuk breakdown epic (Auth, Tenant, Brand, Outlet, AI, WhatsApp, Dashboard). Urutan prioritas tingkat tinggi mengikuti §5 di atas: integrasi WhatsApp + AI dasar → autentikasi & struktur data inti → dashboard admin & RBAC penuh → RAG & analytics lanjutan.

## 12. Pertanyaan Terbuka

- Model bisnis/pricing tenant — belum ditentukan, perlu keputusan sebelum fase komersialisasi. **MASIH TERBUKA.**
- ~~Kebijakan eskalasi ke manusia~~ — **DIPUTUSKAN 31 Jul 2026: prioritas 1 Fase 2.** Alur handoff (deteksi + notifikasi staf + balas manual dari dashboard) dirinci jadi story E8-S1..S4 di 17-Backlog.md.
- ~~Batasan volume pesan/rate limiting per outlet~~ — **TERJAWAB Sprint 4:** throttle webhook per instance (default 60 event/60 detik, `WEBHOOK_THROTTLE_*`) plus throttle balasan per pelanggan (5/60 detik). Detail di 07-API-Specification.md §8.
- ~~Kebijakan retensi data percakapan pelanggan~~ — **DIPUTUSKAN 31 Jul 2026: anonimkan setelah 180 hari menganggur, baris tetap disimpan** supaya histori analytics tetap utuh. Mekanismenya di 06-ERD.md §5 dan `application/use_cases/messaging/retention.py`.
