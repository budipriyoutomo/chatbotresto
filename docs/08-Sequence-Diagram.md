# Sequence Diagrams — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 03-System-Architecture.md, 04-Clean-Architecture.md, 07-API-Specification.md, 12-Prompt-Engineering.md

## 1. Alur Utama: Pesan Pelanggan → Balasan AI

```mermaid
sequenceDiagram
    autonumber
    actor C as Pelanggan (WhatsApp)
    participant W as WUZAPI
    participant API as FastAPI Webhook
    participant UC as HandleIncomingMessage<br/>(Application)
    participant DB as PostgreSQL
    participant AI as OpenRouter

    C->>W: Pesan teks ("jam buka sampai jam berapa?")
    W->>API: POST /webhooks/wuzapi (payload + X-Webhook-Secret)
    API->>API: Validasi skema + verifikasi secret
    API->>UC: dto pesan masuk
    UC->>DB: find whatsapp_instance by phone_number
    DB-->>UC: instance → outlet → brand → tenant
    UC->>DB: cek wa_message_id (idempotensi)
    alt duplikat
        UC-->>API: duplicate_ignored
        API-->>W: 200 {"status":"duplicate_ignored"}
    else pesan baru
        UC->>DB: find-or-create conversation + simpan message (inbound)
        UC-->>API: accepted
        API-->>W: 200 {"status":"accepted"}
        Note over UC: Lanjut sebagai background task
        UC->>DB: ambil menu/FAQ/promo aktif outlet + N pesan terakhir
        DB-->>UC: konteks outlet
        UC->>UC: susun prompt (system + guardrail + konteks)<br/>deteksi bahasa pelanggan
        UC->>AI: chat completion
        AI-->>UC: balasan AI
        UC->>DB: simpan message (outbound, model, latensi)
        UC->>W: POST send message (via WUZAPI REST)
        W->>C: Balasan terkirim
    end
```

Titik penting: webhook membalas **200 secepat mungkin** setelah pesan tercatat (langkah 10–11); pemanggilan AI dan pengiriman balasan berjalan async agar WUZAPI tidak timeout/retry (lihat 07-API-Specification.md §7).

## 2. Alur Kegagalan AI (fallback)

```mermaid
sequenceDiagram
    autonumber
    participant UC as GenerateAiReply
    participant AI as OpenRouter
    participant DB as PostgreSQL
    participant W as WUZAPI
    actor C as Pelanggan

    UC->>AI: chat completion (timeout 30s)
    alt timeout / error 5xx
        UC->>AI: retry (max 2x, backoff)
        AI--xUC: tetap gagal
        UC->>DB: simpan message outbound (fallback, flag error)
        UC->>W: kirim pesan fallback
        W->>C: "Maaf, saya sedang tidak bisa menjawab.<br/>Silakan coba beberapa saat lagi."
        Note over UC: Log error + metrik ai_failure
    else sukses
        UC->>DB: simpan balasan normal
        UC->>W: kirim balasan AI
    end
```

Pesan fallback dikirim dalam bahasa terakhir yang terdeteksi di percakapan (`conversations.detected_language`), default Bahasa Indonesia.

## 3. Alur Pairing Nomor WhatsApp Outlet

```mermaid
sequenceDiagram
    autonumber
    actor A as Admin (TA/SA)
    participant API as FastAPI Admin API
    participant DB as PostgreSQL
    participant W as WUZAPI
    actor P as Ponsel Outlet

    A->>API: POST /whatsapp-instances {outlet_id}
    API->>W: create instance
    W-->>API: instance_id + token
    API->>DB: simpan whatsapp_instances (status: disconnected,<br/>token terenkripsi, webhook_secret digenerate)
    API-->>A: 201 instance
    A->>API: POST /whatsapp-instances/{id}/pair
    API->>W: request QR code
    W-->>API: QR (base64)
    API-->>A: QR ditampilkan
    P->>W: Scan QR (WhatsApp linked device)
    W->>API: webhook event: connected
    API->>DB: update status = connected, last_connected_at
    A->>API: GET /whatsapp-instances/{id}/status
    API-->>A: {"status": "connected"}
```

## 4. Alur Admin: Update Data → Jawaban AI Berubah

```mermaid
sequenceDiagram
    autonumber
    actor M as Outlet Manager
    participant API as FastAPI Admin API
    participant UC as UpdateMenuItem
    participant DB as PostgreSQL
    actor C as Pelanggan

    M->>API: PATCH /menus/{id} {"is_available": false} + JWT
    API->>API: auth + resolve RequestContext (role, scope)
    API->>UC: dto + context
    UC->>DB: cek menu ∈ scope outlet manager (tenant/brand/outlet)
    alt di luar scope
        UC-->>API: ScopeViolation
        API-->>M: 404
    else dalam scope
        UC->>DB: update is_available = false
        API-->>M: 200
    end
    Note over C,DB: Percakapan berikutnya
    C->>API: (via WUZAPI) "masih ada es kopi susu?"
    API->>DB: Context Builder ambil menu — item sudah is_available=false
    API->>C: AI menjawab item sedang tidak tersedia
```

Tidak ada cache invalidation khusus di MVP — Context Builder membaca langsung dari database sehingga perubahan data langsung berlaku. Bila Redis cache konteks diaktifkan nanti, update data harus meng-invalidate cache outlet terkait.

## 5. Alur Login Operator

```mermaid
sequenceDiagram
    autonumber
    actor U as Operator
    participant API as FastAPI
    participant DB as PostgreSQL

    U->>API: POST /auth/login {email, password}
    API->>DB: find user by email (is_active, deleted_at IS NULL)
    API->>API: verifikasi argon2 hash + rate limit (5 gagal/15 mnt)
    alt valid
        API->>DB: update last_login_at
        API-->>U: access_token (≤60 mnt) + refresh_token
    else tidak valid
        API-->>U: 401 (pesan generik, tanpa membocorkan email terdaftar/tidak)
    end
```

## 6. Alur Fase Lanjutan (placeholder)

Akan didetailkan saat fasenya tiba: **RAG retrieval** di dalam Context Builder (13-RAG-Architecture.md), dan **eskalasi ke manusia** ketika AI tidak yakin (02-PRD.md F13) — keduanya menyisip di antara langkah "ambil konteks" dan "panggil AI" pada alur §1.
