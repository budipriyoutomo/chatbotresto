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
   │  3. validasi skema + verifikasi secret per-instance
   │  4. cek idempotensi wa_message_id → duplikat? balas 200 duplicate_ignored, STOP
   ▼
HandleIncomingMessage (application/use_cases/messaging/)
   │  5. Tenant Resolver: phone_number → whatsapp_instance → outlet → brand → tenant
   │  6. find-or-create conversation (outlet_id, customer_phone)
   │  7. simpan message inbound  →  ★ balas 200 "accepted" ke WUZAPI DI SINI ★
   │     (langkah 8+ berjalan sebagai background task)
   ▼
GenerateAiReply (background)
   │  8. Context Builder: menu + FAQ + promo aktif (override brand→outlet ter-resolve,
   │     item habis berlabel, promo dievaluasi pada timezone outlet)
   │  9. susun prompt: system prompt v1 + guardrail + DATA OUTLET + 10 pesan terakhir
   │     + pesan pelanggan (sebagai data, bukan instruksi)
   ▼
OpenRouter (via AiGateway)
   │  10. chat completion — temperature 0.3, max_tokens 400, timeout 30s
   │      gagal? → retry 2x backoff → tetap gagal? → pesan fallback ber-bahasa
   ▼
FastAPI
   │  11. simpan message outbound (ai_model, ai_latency_ms)
   │  12. kirim balasan via WhatsappGateway (WUZAPI REST, retry bila gagal)
   ▼
Pelanggan menerima jawaban — dalam bahasa pesannya sendiri (auto-detect)
```

## Aturan yang paling sering dilanggar (jangan)

- Webhook menunggu AI selesai → SALAH. Balas 200 di langkah 7, AI async.
- Konteks berisi data outlet/tenant lain → SALAH. Isolasi tenant mutlak.
- AI menjawab di luar DATA OUTLET → SALAH. "Tidak punya info" + arahkan ke kontak outlet.
- Kegagalan AI dibiarkan tanpa balasan → SALAH. Selalu ada fallback (langkah 10).

## File kunci

| Langkah | Lokasi |
|---|---|
| Webhook & validasi | `backend/app/api/routers/webhooks.py` |
| Resolver + orkestrasi | `backend/app/application/use_cases/messaging/` |
| Prompt & guardrail | template di `docs/12-Prompt-Engineering.md` §2 |
| Gateway WUZAPI/OpenRouter | `backend/app/infrastructure/gateways/` |
