# Product Vision — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 02-PRD.md, 16-Roadmap.md

## 1. Pernyataan Visi

**Menjadi platform AI WhatsApp multi-tenant yang membuat setiap outlet restoran — dari warung satu cabang sampai grup multi-brand — mampu melayani pelanggannya 24/7 dengan jawaban yang cepat, akurat, dan konsisten, tanpa menambah beban staf.**

Dalam satu kalimat: *setiap nomor WhatsApp outlet menjadi "staf terbaik" yang selalu online, hafal seluruh menu dan promo, dan tidak pernah mengarang jawaban.*

## 2. Masalah yang Kami Percaya Layak Dipecahkan

WhatsApp adalah kanal utama pelanggan restoran di Indonesia dan Asia Tenggara untuk bertanya sebelum datang atau memesan: menu, harga, jam buka, lokasi, promo. Namun bagi grup restoran, kanal ini justru jadi titik lemah — dijawab manual per outlet oleh staf yang sedang sibuk melayani tamu, lambat di luar jam kerja, dan isinya tidak konsisten antar cabang. Chatbot berbasis aturan (keyword/menu bernomor) sudah dicoba pasar dan terasa kaku; pelanggan ingin bertanya dengan bahasa natural.

LLM mengubah persamaan ini: chatbot kini bisa memahami pertanyaan natural dalam bahasa apa pun. Yang belum dipecahkan dengan baik adalah **membumikan jawaban LLM pada data resmi tiap outlet** (bukan halusinasi) dan **mengelolanya dalam skala multi-brand/multi-outlet dengan isolasi data yang benar**. Dua hal itulah inti diferensiasi platform ini.

## 3. Untuk Siapa

- **Primer:** grup restoran (tenant) dengan beberapa brand dan/atau beberapa outlet, yang butuh kontrol terpusat + fleksibilitas per outlet.
- **Sekunder:** restoran tunggal yang ingin otomasi WhatsApp — secara teknis didukung (1 tenant, 1 brand, 1 outlet), tapi bukan fokus desain awal.
- **Pengguna akhir:** pelanggan restoran, termasuk wisatawan — karenanya dukungan multi-bahasa dengan auto-detect menjadi kebutuhan inti, bukan fitur tambahan (lihat 02-PRD.md §4).

## 4. Prinsip Produk

1. **Kebenaran di atas kefasihan** — AI hanya menjawab dari data resmi outlet. Lebih baik berkata "saya tidak punya informasi itu" daripada mengarang harga atau promo.
2. **Hierarki mencerminkan bisnis nyata** — Tenant → Brand → Outlet bukan sekadar struktur data; kelola sekali di level brand, override seperlunya di level outlet.
3. **Isolasi tenant tanpa kompromi** — data satu grup restoran tidak boleh bocor ke grup lain, termasuk lewat jawaban AI.
4. **Operator tetap memegang kendali** — semua yang diucapkan AI dapat dilacak ke data yang dikelola operator; ubah data, jawaban ikut berubah, tanpa deploy.
5. **Mulai sederhana, arsitektur siap tumbuh** — MVP fokus WhatsApp + balasan AI dasar (02-PRD.md §5.1), tapi arsitektur sejak awal siap untuk RAG, analytics, dan multi-channel.

## 5. Gambaran Masa Depan (3 Horizon)

| Horizon | Fokus | Wujudnya |
|---|---|---|
| H1 — Sekarang (MVP) | Jawab otomatis akurat via WhatsApp | Pipeline WUZAPI → FastAPI → OpenRouter, data menu/FAQ/promo terstruktur |
| H2 — Berikutnya | Kontrol & wawasan untuk operator | Dashboard admin penuh + RBAC, RAG atas dokumen bebas, analytics percakapan, handoff ke manusia |
| H3 — Nanti | Dari informasional ke transaksional | Pemesanan/reservasi lewat chat, multi-channel (IG/Telegram/web), integrasi POS |

## 6. Apa yang Bukan Visi Kami

- Bukan platform omnichannel generik untuk semua industri — fokus domain restoran membuat konteks AI, template data, dan UX operator bisa jauh lebih tajam.
- Bukan pengganti staf manusia untuk keluhan serius — AI menangani yang repetitif; kasus sensitif dieskalasi (H2).
- Bukan chatbot berbasis aturan/keyword — pengalaman percakapan natural adalah standar minimum.

## 7. Ukuran Keberhasilan Visi

Jangka pendek mengikuti metrik MVP di 02-PRD.md §3 (respons < 5 detik, ≥ 70% pertanyaan terjawab otomatis). Jangka panjang, visi dianggap berjalan bila: operator mempercayakan kanal WhatsApp-nya sepenuhnya pada platform (bot tetap aktif > 6 bulan), dan pelanggan memperlakukan bot sebagai kanal informasi utama (mayoritas pertanyaan selesai tanpa manusia). Metrik bisnis (jumlah tenant berbayar, dsb.) menyusul setelah model bisnis ditentukan — saat ini platform diposisikan sebagai internal tool yang divalidasi dulu.
