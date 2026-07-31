# System Architecture — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 02-PRD.md, 04-Clean-Architecture.md, 05-Database-Design.md, 06-ERD.md, 07-API-Specification.md, 08-Sequence-Diagram.md, 09-Deployment.md, 13-RAG-Architecture.md, 14-Multi-Tenant-Design.md

## 1. Tujuan Dokumen

Dokumen ini menjelaskan arsitektur teknis platform: komponen utama, bagaimana komponen-komponen tersebut saling berinteraksi, dan bagaimana alur pesan pelanggan WhatsApp diproses sampai menjadi balasan AI. Dokumen ini adalah turunan teknis dari 02-PRD.md — MVP yang diprioritaskan (integrasi WhatsApp + balasan AI dasar) menjadi acuan utama cakupan arsitektur di bawah.

## 2. Gambaran Umum

Platform terdiri dari lima kelompok komponen utama:

1. **WhatsApp Gateway (WUZAPI)** — menangani koneksi ke WhatsApp per outlet (multi-device session) dan meneruskan pesan masuk/keluar lewat webhook/API.
2. **API Layer (FastAPI)** — menerima webhook dari WUZAPI, mengekspos API internal untuk operator (auth, CRUD data), dan mengorkestrasi pipeline balasan AI.
3. **Tenant Resolution & Context Layer** — menerjemahkan nomor WhatsApp tujuan menjadi tenant/brand/outlet yang tepat, lalu mengumpulkan data (menu, FAQ, promosi, dokumen pengetahuan) sebagai konteks jawaban.
4. **AI Orchestration (OpenRouter)** — menyusun prompt (system prompt + guardrail + konteks) dan memanggil model AI untuk menghasilkan balasan.
5. **Persistence Layer** — PostgreSQL sebagai sumber data utama, Redis (opsional) untuk cache/queue/rate-limiting.

Alur inti (ringkas): **Pelanggan (WhatsApp) → WUZAPI → Webhook FastAPI → Tenant Resolver → Context Builder → AI (OpenRouter) → Balasan → WUZAPI → Pelanggan**. Rincian per langkah ada di 08-Sequence-Diagram.md.

## 3. Diagram Komponen

```
                         ┌────────────────────────────────────────────┐
                         │                Pelanggan                    │
                         │              (WhatsApp App)                 │
                         └───────────────────┬──────────────────────────┘
                                              │ pesan masuk/keluar
                                              ▼
                         ┌────────────────────────────────────────────┐
                         │                 WUZAPI                      │
                         │   (WhatsApp multi-device gateway/session)   │
                         └───────────────────┬──────────────────────────┘
                                              │ webhook (inbound) / REST call (outbound)
                                              ▼
┌──────────────────────────────────────────────────────────────────────────────────┐
│                                FastAPI Application                                 │
│                                                                                    │
│  ┌───────────────┐   ┌────────────────────┐   ┌───────────────────────────────┐  │
│  │  API Layer     │   │  Application Layer  │   │  Infrastructure Layer         │  │
│  │  - Webhook ep. │──▶│  - Tenant Resolver  │──▶│  - Repositories (Postgres)    │  │
│  │  - Admin API   │   │  - Context Builder   │   │  - WUZAPI Client               │  │
│  │  - Auth        │   │  - AI Orchestrator   │──▶│  - OpenRouter Client           │  │
│  └───────────────┘   │  - Guardrail/Prompt  │   │  - Cache/Queue (Redis, opt.)   │  │
│                       └────────────────────┘   └───────────────────────────────┘  │
│                                   │ domain entities & rules (Domain Layer)          │
└──────────────────────────────────┼──────────────────────────────────────────────────┘
                                    ▼
                         ┌────────────────────────────────────────────┐
                         │                PostgreSQL                    │
                         │  tenants, brands, outlets, users, menus,    │
                         │  faqs, promotions, knowledge_documents,     │
                         │  conversations, whatsapp_instances          │
                         └────────────────────────────────────────────┘
```

Pemetaan ke Clean Architecture (lihat 04-Clean-Architecture.md): API Layer = lapisan **API/Presentation**; Tenant Resolver, Context Builder, AI Orchestrator, Guardrail = lapisan **Application**; aturan bisnis inti (mis. validasi kepemilikan data per outlet, aturan promosi aktif) = lapisan **Domain**; Repositories, WUZAPI Client, OpenRouter Client, Cache = lapisan **Infrastructure**.

## 4. Komponen Utama

### 4.1 WhatsApp Gateway (WUZAPI)

- Mengelola satu sesi/instance WhatsApp per outlet (nomor WA outlet = satu `whatsapp_instances` record).
- Pairing dilakukan lewat QR code; status koneksi (connected/disconnected/pairing) disimpan dan dipantau.
- Meneruskan pesan masuk ke FastAPI lewat webhook, dan menerima perintah kirim pesan dari FastAPI lewat REST API.
- Dependensi eksternal — perlu strategi retry dan health-check karena bukan API resmi WhatsApp.

### 4.2 API Layer (FastAPI)

Dua kelompok endpoint (lihat 07-API-Specification.md untuk daftar lengkap):

- **Webhook endpoint** — menerima event pesan masuk dari WUZAPI, publik tapi diverifikasi (signature/secret) agar tidak disalahgunakan.
- **Admin/Internal API** — endpoint untuk Auth, Tenant, Brand, Outlet, Menu, FAQ, Promotion, dilindungi autentikasi (token) dan RBAC (lihat 15-RBAC.md).

### 4.3 Tenant Resolution & Context Layer

- **Tenant Resolver:** memetakan nomor WhatsApp tujuan pesan ke `whatsapp_instances` → `outlet` → `brand` → `tenant`. Ini adalah titik kritis untuk isolasi multi-tenant (lihat 14-Multi-Tenant-Design.md) — kesalahan resolve berarti data/salah outlet bisa bocor ke percakapan yang salah.
- **Context Builder:** setelah outlet diketahui, mengambil data relevan yang berlaku untuk outlet tersebut: menu, FAQ, promosi aktif (termasuk yang di-override dari level brand), dan (fase lanjutan) hasil pencarian RAG atas `knowledge_documents`.
- **Guardrail/Prompt Layer:** menyusun system prompt final (lihat 12-Prompt-Engineering.md) yang membatasi AI hanya menjawab dari konteks yang disediakan, mendeteksi bahasa pelanggan, dan menolak menjawab di luar cakupan data outlet.

### 4.4 AI Orchestration (OpenRouter)

- FastAPI memanggil OpenRouter dengan prompt (system prompt + guardrail + konteks outlet + histori percakapan singkat) dan menerima balasan AI.
- Model dapat dikonfigurasi per tenant/brand jika suatu saat diperlukan perbedaan biaya/kualitas, meski untuk MVP cukup satu model default.
- Timeout dan fallback (mis. pesan default "sedang tidak bisa menjawab, coba lagi nanti") wajib ada agar kegagalan panggilan AI tidak membuat pelanggan tidak mendapat balasan sama sekali.

### 4.5 Persistence Layer

- **PostgreSQL:** sumber data utama, satu skema dengan `tenant_id`/`brand_id`/`outlet_id` sebagai kunci isolasi di tabel-tabel terkait (lihat 05-Database-Design.md, 06-ERD.md).
- **Redis (opsional):** untuk cache konteks yang sering diakses (mis. menu outlet aktif), rate-limiting per outlet/nomor pelanggan, dan (fase lanjutan) antrian job async.

## 5. Alur Data Utama

**Inbound (pelanggan → AI → balasan):**

1. WUZAPI menerima pesan WhatsApp dan mem-POST event ke webhook FastAPI.
2. FastAPI memvalidasi payload webhook, lalu Tenant Resolver menentukan outlet tujuan dari nomor WA.
3. Context Builder mengambil menu/FAQ/promosi aktif outlet tsb (dan hasil RAG bila tersedia).
4. Guardrail/Prompt Layer menyusun prompt final, termasuk deteksi bahasa pesan pelanggan.
5. AI Orchestrator memanggil OpenRouter dan menerima balasan.
6. FastAPI menyimpan pesan + balasan ke `conversations`, lalu mengirim balasan lewat WUZAPI ke pelanggan.

**Admin (operator → data):**

1. Operator login lewat Admin API (dapat token terautentikasi).
2. Operator melakukan CRUD menu/FAQ/promosi terbatas pada tenant/brand/outlet sesuai perannya (RBAC ditegakkan di Application Layer).
3. Perubahan data langsung tersedia untuk Context Builder pada percakapan berikutnya (tanpa perlu deploy ulang).

## 6. Prinsip Desain

- **Isolasi multi-tenant di setiap lapisan** — resolusi tenant terjadi sedini mungkin (di awal pipeline webhook), dan setiap query data selalu difilter dengan `tenant_id`/`brand_id`/`outlet_id`, bukan mengandalkan filter di lapisan atas saja.
- **AI hanya menjawab dari data yang disediakan** — konteks yang dikirim ke model dibatasi pada data outlet yang relevan; ini mencegah kebocoran data antar-outlet lewat jawaban AI dan mengurangi risiko halusinasi.
- **Kegagalan komponen eksternal tidak boleh membuat sistem diam** — WUZAPI dan OpenRouter adalah dependensi eksternal; keduanya perlu retry/backoff dan respons fallback yang jelas.
- **Clean Architecture & separation of concerns** — logika bisnis (Domain/Application) tidak bergantung langsung pada detail infrastruktur (WUZAPI SDK, OpenRouter SDK, driver Postgres), agar mudah diuji dan diganti (lihat 04-Clean-Architecture.md, 10-CLAUDE.md).

## 7. Skalabilitas & Deployment

Topologi deployment mengikuti 09-Deployment.md: FastAPI, PostgreSQL, Redis (opsional), WUZAPI, dan Nginx sebagai reverse proxy, dijalankan lewat Docker Compose. Untuk MVP, satu instance FastAPI + satu instance WUZAPI per lingkungan cukup memadai; skalabilitas horizontal (multiple FastAPI worker, WUZAPI per grup outlet) menjadi pertimbangan setelah volume tenant bertambah.

## 8. Keamanan

- Webhook WUZAPI diverifikasi dengan secret/signature agar tidak menerima payload palsu.
- Seluruh Admin API memerlukan autentikasi token dan pengecekan RBAC per request.
- Kredensial sensitif (API key OpenRouter, secret WUZAPI, kredensial database) disimpan sebagai environment variable/secret, tidak pernah di-hardcode atau tercatat di log.
- Isolasi data multi-tenant ditegakkan di level query (lihat §6) sebagai lapisan pertahanan utama, bukan hanya di level API.

## 9. Observability

- Logging terstruktur untuk setiap tahap pipeline (webhook diterima, tenant resolved, AI dipanggil, balasan terkirim) dengan `tenant_id`/`outlet_id` sebagai konteks log agar mudah ditelusuri per outlet.
- Metrik dasar: latensi end-to-end per pesan, tingkat keberhasilan panggilan AI, tingkat keberhasilan pengiriman WUZAPI, jumlah pesan per outlet.
- Alert untuk kondisi kritis: instance WhatsApp terputus, error rate panggilan AI tinggi, database tidak terjangkau.

**Status implementasi (E7-S1).** Ketiga poin di atas sudah terpasang, dengan satu batas yang harus disadari: belum ada backend metrik. Log JSON + context `tenant_id`/`outlet_id`/`conversation_id` aktif di seluruh pipeline balasan; metrik ditulis sebagai baris log terstruktur oleh `LoggingMetricsSink`; `/healthz` memeriksa DB; watchdog instance WA berjalan periodik. Daftar metrik, format barisnya, dan cara memasang alert di atasnya ada di 09-Deployment.md §6.1. Menukar sink ini dengan Prometheus/OTel adalah perubahan satu baris di composition root — tidak ada use case yang perlu disentuh, karena semuanya bicara lewat port `MetricsSink`.

## 10. Pengembangan Lanjutan (di luar MVP)

- **RAG untuk knowledge_documents** — pencarian semantik lewat pgvector/Chroma untuk dokumen pengetahuan tidak terstruktur (lihat 13-RAG-Architecture.md), diintegrasikan ke Context Builder sebagai sumber tambahan di luar data terstruktur (menu/FAQ/promosi).
- **Eskalasi ke manusia (handoff)** — komponen baru untuk mendeteksi kapan AI perlu menyerahkan percakapan ke staf outlet, dan mekanisme notifikasi ke staf.
- **Multi-channel** — arsitektur saat ini disusun agar WUZAPI dapat digantikan/ditambah channel lain (Instagram, Telegram) tanpa mengubah lapisan Application/Domain, karena detail channel terisolasi di Infrastructure Layer.
- **Analytics** — agregasi data `conversations` untuk laporan volume dan topik pertanyaan per outlet/brand/tenant.

## 11. Pertanyaan Terbuka

- Strategi scaling WUZAPI ketika jumlah outlet aktif bertambah signifikan (satu instance per outlet vs pooling).
- Kebijakan retensi log/percakapan untuk kebutuhan privasi dan biaya penyimpanan.
- Apakah AI orchestration perlu mendukung multi-model (berbeda per tenant) di fase awal atau cukup satu model default untuk semua.
