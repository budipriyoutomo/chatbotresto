# RAG Architecture — AI Chatbot Restaurant Platform

**Status:** Draft v1.0 (fase lanjutan — belum masuk MVP)
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 02-PRD.md (F11, Fase 2/3), 03-System-Architecture.md §10, 06-ERD.md §3.9, 12-Prompt-Engineering.md

## 1. Posisi RAG dalam Produk

MVP menjawab dari **data terstruktur** (menu/FAQ/promo) yang seluruhnya muat di konteks prompt — belum butuh retrieval. RAG masuk ketika tenant mulai mengunggah **dokumen pengetahuan tidak terstruktur** (`knowledge_documents`): SOP layanan, kebijakan reservasi/pembatalan, info katering, cerita brand, dsb. — yang terlalu besar untuk selalu disertakan penuh di prompt.

Prinsip: RAG **menambah** sumber konteks di Context Builder, tidak menggantikan data terstruktur. Menu/harga/promo tetap disuntik langsung (deterministik, tidak boleh bergantung pada kualitas retrieval).

## 2. Pilihan Teknologi: pgvector (keputusan) 

**Keputusan: pgvector**, bukan Chroma, dengan alasan: (1) data sudah di PostgreSQL — tanpa service baru di Compose (09-Deployment.md); (2) isolasi multi-tenant tinggal mengikuti filter `tenant_id` yang sama dengan tabel lain — di vector store terpisah, isolasi harus dibangun ulang; (3) transaksi & backup ikut database utama. Chroma dicatat sebagai alternatif bila kelak butuh fitur vector store khusus, tapi tidak ada indikasi ke arah itu.

- Extension `pgvector` sudah disiapkan di image postgres (09-Deployment.md §2).
- Index: mulai `hnsw` (`vector_cosine_ops`) — kualitas recall baik tanpa tuning `lists` ala ivfflat.

## 3. Skema Data

`knowledge_documents` (06-ERD.md §3.9) menyimpan dokumen sumber. Untuk retrieval, tambah tabel chunk saat fase RAG dimulai:

**knowledge_chunks**

| Kolom | Tipe | Keterangan |
|---|---|---|
| id | UUID PK | |
| document_id | UUID FK → knowledge_documents.id | ON DELETE CASCADE |
| tenant_id | UUID NOT NULL | Denormalisasi isolasi — wajib difilter di query |
| brand_id / outlet_id | UUID NULL | Diwarisi dari dokumen (scope) |
| chunk_index | INTEGER NOT NULL | Urutan dalam dokumen |
| content | TEXT NOT NULL | Isi chunk |
| embedding | VECTOR(n) NOT NULL | Dimensi mengikuti model embedding terpilih |
| token_count | INTEGER | Untuk budget konteks |

Kolom `embedding` di `knowledge_documents` sendiri kemudian tidak dipakai (chunk-level lebih tepat) — akan di-drop via migrasi saat fase RAG; ERD dicatat menyesuaikan.

## 4. Pipeline Indexing

```
Dokumen dibuat/diubah (API admin)
  → chunking (±300–500 token, overlap ±50, pecah di batas paragraf)
  → embedding per chunk (via OpenRouter/embedding API, batch)
  → simpan knowledge_chunks (replace-all per dokumen, satu transaksi)
```

- Berjalan async (background task/queue Redis) — penulisan dokumen tidak menunggu embedding.
- Dokumen di-nonaktifkan (`is_active=false`) atau soft-delete → chunk ikut dikeluarkan dari retrieval.
- Model embedding dipilih satu untuk seluruh platform; ganti model = re-embed semua (simpan `embedding_model` di chunk untuk deteksi ketidakcocokan).

## 5. Pipeline Retrieval (di Context Builder)

1. Pertanyaan pelanggan di-embed dengan model yang sama.
2. Query top-k (k=4 awal) dengan cosine similarity, **wajib** difilter scope:
   `tenant_id = :tid AND (outlet_id IS NULL OR outlet_id = :oid) AND (brand_id IS NULL OR brand_id = :bid)` + dokumen aktif.
3. Ambang similarity minimum (mis. 0.35 cosine distance) — di bawah ambang, chunk tidak disertakan sama sekali (lebih baik AI bilang tidak tahu daripada diberi konteks tidak relevan).
4. Chunk lolos dimasukkan ke blok konteks prompt sebagai segmen terpisah:

```
[INFO TAMBAHAN — kutip hanya jika relevan dengan pertanyaan]
(sumber: {document_title})
{chunk_content}
```

5. Budget token konteks RAG dibatasi (mis. maksimal 1.500 token) agar tidak mendesak data terstruktur dan histori.

Guardrail 12-Prompt-Engineering.md tetap berlaku utuh: chunk RAG adalah bagian dari "DATA OUTLET"; yang tidak ada di sana tetap dijawab "tidak tahu".

## 6. Isolasi Multi-Tenant di RAG

- Filter `tenant_id` di query SQL adalah penegakan utama (bukan post-filter di aplikasi) — sama seperti aturan 14-Multi-Tenant-Design.md.
- Test wajib: retrieval dengan pertanyaan identik pada dua tenant berbeda tidak pernah mengembalikan chunk milik tenant lain (11-Coding-Standards.md §5).
- Embedding pertanyaan pelanggan tidak disimpan permanen (privasi) — hanya dipakai in-flight.

## 7. Evaluasi

- Retrieval eval set per tenant demo: daftar (pertanyaan → dokumen/chunk yang seharusnya terambil), diukur recall@k saat mengubah chunking/model/ambang.
- Metrik runtime: rasio pertanyaan yang memicu retrieval, rasio chunk di bawah ambang, kontribusi RAG pada jawaban (log id chunk yang dipakai per balasan outbound).

## 8. Urutan Implementasi (saat fasenya tiba)

1. Migrasi: extension pgvector + tabel `knowledge_chunks` + index hnsw.
2. CRUD `knowledge_documents` di Admin API (07-API-Specification.md §9 — pertanyaan terbuka di sana terjawab di fase ini).
3. Worker indexing async.
4. Integrasi retrieval ke Context Builder di belakang feature flag per tenant.
5. Eval set + golden test, lalu aktifkan bertahap per tenant.

## 9. Pertanyaan Terbuka

- Pilihan model embedding (multibahasa — penting karena pelanggan multi-bahasa; kandidat dievaluasi saat fase dimulai).
- Perlu-tidaknya hybrid search (vector + full-text `tsvector`) untuk nama menu/istilah lokal yang embedding-nya lemah.
- Batas ukuran/jumlah dokumen per tenant (kuota) sebelum ada model bisnis.
