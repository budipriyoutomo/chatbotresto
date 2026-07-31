# FlowMessage.md — Alur Pesan End-to-End (1 halaman)

Ringkasan cepat alur inti platform. Detail lengkap: `docs/08-Sequence-Diagram.md`.

```
Pelanggan (WhatsApp)
   │  1. kirim pesan ke nomor WA outlet
   ▼
WUZAPI
   │  2. POST /api/v1/webhooks/wuzapi  (payload + X-Webhook-Secret)
   ▼
FastAPI Webhook (api/routers/webhooks.py)
   │  3. validasi skema payload (instance_id wajib)
   ▼
HandleIncomingMessage (application/use_cases/messaging/)
   │  4. Resolver: instance_id (payload) → whatsapp_instance; verifikasi X-Webhook-Secret
   │     (konstan-waktu). Instance tak dikenal / secret salah → 401 WEBHOOK_INVALID_SECRET
   │  5. cek idempotensi wa_message_id → duplikat? balas 200 duplicate_ignored, STOP.
   │     Non-teks / nomor `from` tak terparse → 200 ignored, STOP
   │  6. find-or-create conversation (outlet_id, customer_phone) — tenant/outlet dari instance
   │  7. simpan message inbound  →  ★ balas 200 "accepted" ke WUZAPI DI SINI ★
   │     (langkah 8+ berjalan sebagai background task)
   ▼
SendWhatsappReply (background task, session DB sendiri)
   │  8. throttle per nomor pelanggan → lewat kuota? drop + log, STOP (E6-S6)
   │  9. susun balasan (E5-S1/S2 — sudah terpasang, echo Sprint 2 sudah diganti)
   │     BuildOutletContext: menu + FAQ + promo aktif, override brand→outlet ter-resolve,
   │     promo per timezone outlet, item habis berlabel → blok DATA OUTLET
   │     build_prompt v2: system+guardrail + DATA OUTLET + 10 pesan terakhir
   │     + bahasa terdeteksi (dicatat di conversations.detected_language saat inbound)
   │     + pesan pelanggan dibungkus sebagai data
   │     → OpenRouter via AiGateway (temp 0.3, max_tokens 400, timeout 30s)
   │     gagal? → retry 2x exponential backoff (0.5s, 1s) — E5-S5
   │     tetap gagal / AI belum dikonfigurasi? → pesan fallback dalam bahasa terdeteksi
   │     + counter ai_failure (tag tenant/outlet/reason), pelanggan tak pernah didiamkan
   ▼
WhatsappGateway.send_text (WUZAPI REST)
   │  10. gagal? → retry 2x exponential backoff (0.5s, 1s)
   │      tetap gagal? → tetap catat outbound (wa_message_id NULL) + log warning
   ▼
FastAPI
   │  11. simpan message outbound (Sprint 3 menambah ai_model, ai_latency_ms)
   ▼
Pelanggan menerima balasan (Sprint 3: dalam bahasa pesannya sendiri, auto-detect)
```

## Aturan yang paling sering dilanggar (jangan)

- Webhook menunggu AI selesai → SALAH. Balas 200 di langkah 7, balasan async.
- Konteks berisi data outlet/tenant lain → SALAH. Isolasi tenant mutlak.
- AI menjawab di luar DATA OUTLET → SALAH. "Tidak punya info" + arahkan ke kontak outlet.
- Kegagalan AI dibiarkan tanpa balasan → SALAH. Selalu ada fallback (langkah 9–10).
- Error di background task bocor ke response webhook → SALAH. WUZAPI sudah dapat 200; log saja.

## File kunci

| Langkah | Lokasi |
|---|---|
| Webhook & validasi | `backend/app/api/routers/webhooks.py` |
| Resolver + orkestrasi | `backend/app/application/use_cases/messaging/` |
| Background dispatch + throttle | `backend/app/infrastructure/messaging/` |
| Prompt & guardrail | template di `docs/12-Prompt-Engineering.md` §2 |
| Gateway WUZAPI/OpenRouter | `backend/app/infrastructure/gateways/` |
