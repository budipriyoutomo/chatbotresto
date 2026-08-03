# Backlog — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 02-PRD.md §7 (F1–F13), 16-Roadmap.md (pemetaan sprint)

Format: 7 epic (E1–E7) → user story (E#-S#). Prioritas: **M** = MVP (Sprint 1–4), **2** = Fase dashboard/RBAC (Sprint 5–6), **3** = Fase lanjutan (Sprint 7+). Kolom PRD merujuk kebutuhan fungsional 02-PRD.md §7. Acceptance criteria (AC) ringkas — detail diuraikan saat story masuk sprint.

## E1 — Auth & Fondasi

| ID | Story | PRD | Prio | AC ringkas |
|---|---|---|---|---|
| E1-S1 | Sebagai developer, saya punya kerangka proyek Clean Architecture + CI agar semua kode berikutnya punya fondasi | – | M | Struktur 04 §4; ruff+mypy+pytest hijau di CI; compose dev jalan |
| E1-S2 | Sebagai developer, saya punya skema DB inti termigrasi + seed demo | – | M | Semua tabel 06-ERD; `alembic upgrade head` bersih; seed 1 tenant/2 brand/3 outlet |
| E1-S3 | Sebagai operator, saya bisa login dan mendapat token | F7 | M | 07 §3: login/refresh/me, argon2, rate limit 5/15mnt, 401 generik |
| E1-S4 | Sebagai sistem, semua endpoint terlindungi auth kecuali login & webhook | F7 | M | Request tanpa token → 401; test menyapu semua route |

## E2 — Tenant, Brand, Outlet & Users

| ID | Story | PRD | Prio | AC ringkas |
|---|---|---|---|---|
| E2-S1 | Sebagai SA, saya bisa CRUD tenant | – | M | Pola 07 §4; slug unik global; soft delete |
| E2-S2 | Sebagai SA/TA, saya bisa CRUD brand dalam tenant | F10 | M | Slug unik per tenant (409); scope tenant ditegakkan |
| E2-S3 | Sebagai SA/TA, saya bisa CRUD outlet dengan jam buka & timezone | F10 | M | Validasi opening_hours; default timezone Asia/Jakarta |
| E2-S4 | Sebagai TA, saya bisa CRUD user tenant + assignment BM/OM | F9 | 2 | 15 §1: TA tak bisa buat SA; assignment hanya dalam tenant |
| E2-S5 | Sebagai sistem, saya menegakkan matriks permission 4 peran | F9 | 2 | Test matriks 15 §2 per peran; scope violation → 404 |

## E3 — Katalog: Menu, FAQ, Promotion

| ID | Story | PRD | Prio | AC ringkas |
|---|---|---|---|---|
| E3-S1 | Sebagai TA/BM, saya bisa CRUD menu level brand & override outlet | F8 | M* | `outlet_id NULL` = default brand; override by name (14 §5) |
| E3-S2 | Sebagai TA/BM, saya bisa CRUD FAQ | F8 | M* | Sort order dihormati; is_active difilter |
| E3-S3 | Sebagai TA/BM, saya bisa CRUD promo berjangka | F8 | M* | Validasi starts<ends; `?active=true` pakai timezone outlet |
| E3-S4 | Sebagai OM, saya bisa kelola katalog lokal outlet saya saja | F8 | 2 | OM create hanya dengan outlet_id miliknya (15 §2) |

\* M = endpoint tersedia untuk SA/TA di MVP (dibutuhkan Sprint 3 sebagai sumber konteks AI); granularitas BM/OM menyusul di prio 2.

## E4 — Percakapan & Riwayat

| ID | Story | PRD | Prio | AC ringkas |
|---|---|---|---|---|
| E4-S1 | Sebagai sistem, saya mencatat conversation & message per pelanggan/outlet | F6 | M | Find-or-create `(outlet_id, customer_phone)`; arah in/outbound |
| E4-S2 | Sebagai operator ber-scope, saya bisa membaca daftar & isi percakapan | F6 | 2 | 07 §6 read-only; sort last_message_at |
| E4-S3 | Sebagai sistem, saya menyimpan metadata AI per balasan (model, latensi) | F6 | M | Kolom ai_model, ai_latency_ms terisi |

## E5 — AI Pipeline

| ID | Story | PRD | Prio | AC ringkas |
|---|---|---|---|---|
| E5-S1 | Sebagai sistem, saya membangun konteks outlet (profil+menu+FAQ+promo) | F3 | M | Override brand→outlet ter-resolve; promo aktif per timezone; item habis berlabel |
| E5-S2 | Sebagai sistem, saya memanggil OpenRouter dengan prompt v1 + histori | F4 | M | Template 12 §2; histori 10 pesan; temp 0.3, timeout 30s |
| E5-S3 | Sebagai pelanggan, saya dijawab dalam bahasa pesan saya | F5 | M | Uji id/en + 1 bahasa lain; detected_language tercatat |
| E5-S4 | Sebagai pelanggan, pertanyaan di luar data dijawab "tidak tahu" + kontak outlet | F4 | M | Golden test skenario 12 §3; tanpa harga/fakta karangan |
| E5-S5 | Sebagai sistem, saya punya fallback saat AI/WUZAPI gagal | – | M | 08 §2: retry 2x, pesan fallback ber-bahasa, metrik ai_failure |
| E5-S6 | Sebagai sistem, saya kebal prompt injection dasar | F4 | M | Golden test injection (12 §1.5); aturan tidak berubah |
| E5-S7 | Sebagai sistem, saya menjawab dengan retrieval RAG dari knowledge documents | F11 | 3 | 13 §5; feature flag per tenant; test isolasi retrieval |

## E6 — WhatsApp Integration

| ID | Story | PRD | Prio | AC ringkas |
|---|---|---|---|---|
| E6-S1 | Sebagai TA, saya bisa mendaftarkan & pairing nomor WA outlet via QR | F1 | M | 08 §3; token terenkripsi; 1 outlet = 1 instance |
| E6-S2 | Sebagai sistem, saya menerima webhook WUZAPI dengan aman & idempoten | F1 | M | Secret per instance (401 bila salah); duplikat → diabaikan; 200 cepat + async |
| E6-S3 | Sebagai sistem, saya me-resolve pesan ke outlet/tenant yang benar | F2 | M | Lookup phone_number; nomor tak dikenal → log & abaikan |
| E6-S4 | Sebagai sistem, saya mengirim balasan via WUZAPI dengan retry | F1 | M | Retry/backoff; kegagalan tercatat |
| E6-S5 | Sebagai operator, saya bisa melihat status koneksi instance & mendapat alert saat putus | – | M | Status endpoint; alert disconnected > 5 mnt (09 §6) |
| E6-S6 | Sebagai sistem, saya membatasi laju balasan per pelanggan (anti-spam/biaya) | – | M | Throttle N balasan/menit/nomor (07 §8) |

## E7 — Dashboard & Observability

| ID | Story | PRD | Prio | AC ringkas |
|---|---|---|---|---|
| E7-S1 | Sebagai developer/ops, saya punya log terstruktur, metrik & healthcheck | – | M | Context tenant/outlet di log; /healthz; metrik latensi & kegagalan |
| E7-S2 | Sebagai operator, saya bisa login & melihat navigasi sesuai peran saya | F9 | 2 | Dashboard menampilkan hanya scope user |
| E7-S3 | Sebagai TA/BM/OM, saya bisa kelola katalog lewat UI | F8 | 2 | 4 layar inti; validasi sama dengan API |
| E7-S4 | Sebagai TA, saya bisa pairing & memantau nomor WA lewat UI | F1 | 2 | QR tampil; status real-time |
| E7-S5 | Sebagai operator ber-scope, saya bisa membaca percakapan lewat UI | F6 | 2 | Read-only; pencarian sederhana |
| E7-S6 | Sebagai TA, saya melihat analytics dasar (volume, rasio tidak-tahu, latensi) | F12 | 3 | Per outlet/brand; agregasi harian |

## E8 — Eskalasi ke Manusia (Fase 2, prioritas 1)

**Diputuskan 31 Jul 2026** (PRD §12): eskalasi naik dari icebox ke prioritas teratas Fase 2.
Alasannya konkret — hari ini, ketika AI menjawab "tidak tahu", tidak ada jalan lanjut sama
sekali kecuali pelanggan berinisiatif menelepon sendiri. Itu kebocoran yang sudah berjalan,
bukan fitur yang kurang.

| ID | Story | F | Prioritas | Catatan |
|---|---|---|---|---|
| E8-S1 | Sebagai sistem, saya menandai percakapan yang perlu ditangani manusia | F13 | 1 | Pemicu: `declined_to_answer` (sudah ada, E7-S6), kegagalan AI beruntun, atau kata kunci komplain. `conversations.status` sudah punya nilai `escalated` di 06 §3.10 — belum pernah dipakai |
| E8-S2 | Sebagai staf outlet, saya diberi tahu saat ada percakapan yang perlu saya tangani | F13 | 1 | Kanal notifikasi belum diputuskan (WA ke nomor staf? email? hanya badge di dashboard?) — perlu keputusan tersendiri sebelum S2 dimulai |
| E8-S3 | Sebagai staf outlet, saya membaca dan membalas percakapan itu dari dashboard | F13 | 2 | Melanggar sifat read-only E4-S2: butuh use case tulis baru + endpoint kirim pesan manual. Balasan manual harus terlihat berbeda dari balasan AI di transkrip (`ai_model` NULL sudah membedakannya dari jawaban model, tapi bukan dari fallback — perlu penanda sendiri) |
| E8-S4 | Sebagai sistem, saya berhenti membalas otomatis selama percakapan dieskalasi | F13 | 1 | Tanpa ini, AI dan staf akan membalas pelanggan yang sama bersamaan. Titik pasangnya jelas: `SendWhatsappReply` sudah punya gerbang throttle, gerbang status menyusul di sebelahnya |

Urutan yang disarankan: **S1 → S4 → S2 → S3.** S4 sengaja lebih dulu daripada notifikasi:
membiarkan AI tetap membalas percakapan yang sudah dieskalasi lebih buruk daripada tidak ada
eskalasi sama sekali.

## Icebox (belum dijadwalkan, menunggu keputusan/fase)

- Billing, kuota, self-service signup — menunggu model bisnis (02-PRD.md §12, satu-satunya pertanyaan terbuka yang tersisa di sana).
- Multi-channel: Instagram/Telegram/web widget (01 H3).
- Pemesanan transaksional & integrasi POS (01 H3).
- RLS Postgres, HMAC webhook, SSO/2FA (pengerasan pra-tenant-eksternal).
- Custom role per tenant (15 §5).

## Aturan Pengelolaan Backlog

- Story ditulis dari sudut pandang pengguna/sistem dengan AC terverifikasi lewat test (11 §5, §9 Definition of Done).
- PR menyebut ID story (mis. `E5-S4`) di deskripsi (11 §8).
- Perubahan prioritas dicatat di dokumen ini, bukan hanya di alat manajemen tugas — dokumen ini sumber kebenaran urutan Fase, 16-Roadmap.md sumber kebenaran jadwal.
