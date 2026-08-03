# AGENTS.md — AI Chatbot Restaurant Platform

Dokumen ini adalah instruksi wajib untuk semua AI coding assistant yang mengerjakan project ini.
Baca seluruh dokumen ini sebelum menulis satu baris kode pun.

> Relasi dengan 10-CLAUDE.md: dokumen ini adalah versi lengkap dan operasional; 10-CLAUDE.md adalah ringkasannya. Bila keduanya berbeda, dokumen ini yang menang — dan perbaiki 10-CLAUDE.md di PR yang sama.

---

## 1. Tentang Project Ini

Platform **AI chatbot WhatsApp multi-tenant** untuk grup restoran. Pelanggan mengirim pesan WhatsApp ke nomor outlet; pesan diteruskan WUZAPI → webhook FastAPI → resolve tenant/brand/outlet → susun konteks (menu/FAQ/promo) → AI (OpenRouter) menjawab **hanya dari data resmi outlet**, dalam bahasa pelanggan (auto-detect). Hierarki: **Tenant → Brand → Outlet**, satu outlet = satu nomor WA.

**Struktur repo (monorepo):**

```
ai-chatbot-restaurant/
├── .agents/
│   └── skills/            → source of truth skill AI agent (resto-bot-dev, caveman)
├── .claude/
│   ├── commands/          → slash commands: pre-push.md, update-docs.md
│   ├── skills/            → skill terpasang untuk Claude Code (sinkron dari .agents/skills)
│   └── settings.local.json → konfigurasi lokal (tidak di-commit)
├── backend/               → FastAPI (Python 3.12+, Clean Architecture — lihat §9)
├── frontend/              → Next.js dashboard operator (Sprint 6 — struktur di 04 §4.1)
├── docs/                  → dokumen 01–17 (sumber kebenaran produk & teknis)
├── .claudeignore
├── .gitignore
├── AGENTS.md              → (file ini)
├── CLAUDE.md              → ringkasan instruksi — harus selalu sinkron dengan file ini
├── FlowMessage.md         → ringkasan 1 halaman alur pesan end-to-end
├── Makefile               → `make check` = quality gate lokal (lint+type+test+coverage)
├── README.md
├── docker-compose.yml
└── skills-lock.json
```

**Slash commands wajib dipakai:** jalankan `/pre-push` sebelum push apapun (menjalankan seluruh quality gate §3 & §11), dan `/update-docs` setiap selesai mengubah kontrak API, skema DB, atau prompt (memeriksa dokumen di `docs/` yang harus ikut diperbarui).

---

## 2. Referensi Teknis Wajib

Seluruh dokumen berada di folder `docs/`. Sebelum mengerjakan task apapun, pahami urutan referensi berikut:

| Urutan | Dokumen | Baca untuk |
|---|---|---|
| 1 | 02-PRD.md | **Sumber kebenaran produk** — cakupan MVP, F1–F13 |
| 2 | 03-System-Architecture.md | Komponen sistem, alur data, prinsip desain |
| 3 | 04-Clean-Architecture.md | Struktur kode 4 lapisan + aturan dependensi |
| 4 | 06-ERD.md + 05-Database-Design.md | Skema tabel sebelum implement endpoint apapun |
| 5 | 07-API-Specification.md | Format response & kontrak yang wajib diikuti semua endpoint |
| 6 | 08-Sequence-Diagram.md | Alur pesan, fallback, pairing — sebelum menyentuh pipeline |
| 7 | 12-Prompt-Engineering.md | Perilaku AI & guardrail — sebelum menyentuh prompt |
| 8 | 14-Multi-Tenant-Design.md + 15-RBAC.md | Isolasi tenant & permission — sebelum menyentuh data |
| 9 | 11-Coding-Standards.md | Konvensi kode, tooling, Definition of Done |
| 10 | 16-Roadmap.md + 17-Backlog.md | Prioritas — jangan kerjakan yang belum waktunya |

Jangan mengarang kebutuhan di luar PRD/backlog. Fitur di luar sprint aktif tidak dikerjakan tanpa keputusan eksplisit.

---

## 3. TDD — Aturan Tidak Dapat Dilanggar

TDD adalah **workflow wajib**, bukan opsional. Tidak ada implementasi tanpa test.

### Urutan yang benar: Red → Green → Refactor

```
🔴 RED      →  Tulis test untuk fitur yang BELUM ada. Test harus failing.
🟢 GREEN    →  Tulis implementasi MINIMUM yang membuat test passing. Tidak lebih.
🔵 REFACTOR →  Perbaiki kode tanpa mengubah behavior. Test harus tetap passing.
```

### Larangan keras:

- ❌ Jangan tulis implementasi sebelum ada test yang failing
- ❌ Jangan tulis lebih dari yang dibutuhkan untuk membuat test passing
- ❌ Jangan merge jika ada test yang failing

### Test wajib per endpoint (minimal):

| Test case | Deskripsi |
|---|---|
| ✅ Happy path | Input valid → response sesuai amplop 07-API-Specification.md §1 |
| ✅ Auth failure | Request tanpa token / token expired → 401 |
| ✅ Scope violation | User akses resource tenant/brand/outlet lain → **404** (bukan 403 — lihat 07 §1) |
| ✅ Permission denied | Peran tidak berhak atas aksi → 403 |
| ✅ Not found | Resource ID tidak ada → 404 |
| ✅ Validation error | Field kosong / format salah → 400/422 |
| ✅ AI failure mock | Simulasi OpenRouter timeout/error → fallback sesuai 08 §2 |
| ✅ Business logic | Rule spesifik (mis. promo expired tidak muncul, override outlet menang) |

### Test wajib tambahan (spesifik project ini):

- **Isolasi multi-tenant** — setiap repository baru wajib punya test yang membuktikan data tenant A tidak terbaca oleh scope tenant B (11 §5). Tanpa test ini, PR ditolak.
- **Idempotensi webhook** — `wa_message_id` duplikat tidak boleh menghasilkan balasan ganda.
- **Golden test prompt** — perubahan apapun pada template prompt wajib lulus golden test set skenario 12 §3, termasuk uji prompt injection.

### Coverage minimum (jalankan `pytest --cov=app --cov-report=term-missing`):

| Layer | Minimum |
|---|---|
| domain/ | 90% |
| application/ (use cases) | 85% |
| api/ (routers) | 80% |
| infrastructure/gateways (WUZAPI, OpenRouter) | 75% — gunakan mock (respx) |
| infrastructure/db (repositories) | 75% — integration via testcontainers |

---

## 4. API Response Standard

**Semua endpoint tanpa terkecuali** mengikuti amplop 07-API-Specification.md §1 (bukan format lain):

### Success

```json
{ "data": { }, "meta": { } }
```

### Error

```json
{ "error": { "code": "ERROR_CODE", "message": "Pesan untuk manusia", "details": [] } }
```

### Error codes yang valid (gunakan konstanta, bukan string bebas):

```
AUTH_INVALID_CREDENTIALS    AUTH_TOKEN_EXPIRED         AUTH_TOKEN_INVALID
PERMISSION_DENIED           RESOURCE_NOT_FOUND         RESOURCE_CONFLICT
VALIDATION_ERROR            RATE_LIMIT_EXCEEDED        TENANT_SUSPENDED
AI_GENERATION_FAILED        WHATSAPP_SEND_FAILED       WEBHOOK_INVALID_SECRET
WHATSAPP_GATEWAY_UNAVAILABLE                           INTERNAL_ERROR
```

`INTERNAL_ERROR` khusus untuk kegagalan tak terduga (500) — pesannya selalu generik, tidak pernah memuat detail internal. Pemetaan lengkap error → status ada di 07-API-Specification.md §1.

### HTTP Status Code:

- `200` — berhasil | `201` — resource dibuat | `204` — dihapus (soft delete)
- `400` — validasi input | `401` — unauthorized | `403` — peran tidak berhak
- `404` — tidak ada **atau di luar scope tenant** | `409` — konflik (slug duplikat)
- `422` — body tidak sesuai skema | `429` — rate limit | `500` — internal
- `503` — external service (OpenRouter/WUZAPI) unavailable

> ⚠️ Scope violation = **404**, bukan 403. Keberadaan resource tenant lain tidak boleh bocor.

---

## 5. Aturan AI & WhatsApp Integration

### Prinsip utama:

- **Semua AI call melalui port `AiGateway`** (implementasi: `infrastructure/gateways/openrouter_client.py`) — tidak boleh inline di router atau use case
- **Semua WhatsApp call melalui port `WhatsappGateway`** (implementasi: `infrastructure/gateways/wuzapi_gateway.py`) — kegagalan transport/non-2xx dinormalisasi jadi `WhatsappGatewayUnavailable` (503) di adapter, bukan httpx exception yang bocor ke atas
- **Nama model tidak boleh di-hardcode** — selalu dari `OPENROUTER_DEFAULT_MODEL` (override per tenant via `tenants.settings`)
- **Prompt hanya disusun di Guardrail/Prompt Layer** (application) sesuai template 12 §2 — router dan gateway tidak menyentuh prompt

### Aturan failure (wajib diikuti — detail di 08 §2):

| Kondisi | Tindakan |
|---|---|
| OpenRouter timeout > 30 detik | Retry max 2x (backoff); tetap gagal → kirim pesan fallback ber-bahasa, log + metrik `ai_failure` |
| OpenRouter error 5xx | Sama seperti timeout |
| WUZAPI send gagal | Retry 2x dengan exponential backoff (0.5s, 1s); kegagalan final tetap dicatat sebagai message outbound (`wa_message_id` NULL) + log warning |
| Balasan melebihi throttle per pelanggan | Balasan di-drop & di-log; pesan inbound tetap tercatat (07 §8) |
| Webhook payload tanpa secret valid | 401, tidak diproses, log peringatan |
| `wa_message_id` duplikat | 200 `duplicate_ignored` — bukan error (agar WUZAPI tidak retry terus) |
| Nomor WA tujuan tak dikenal | Log & abaikan — jangan crash pipeline |
| WUZAPI tak bisa dihubungi saat register/pair instance | 503 `WHATSAPP_GATEWAY_UNAVAILABLE`; tidak ada baris yang tersimpan |
| WUZAPI tak bisa dihubungi saat baca status instance | Kembalikan status terakhir yang tercatat (200), jangan gagalkan read |
| WUZAPI tak bisa dihubungi saat hapus instance | Baris tetap dihapus (204) supaya outlet bisa didaftarkan ulang |

> ⚠️ **Kegagalan AI tidak boleh membuat pelanggan tanpa balasan.** Selalu ada fallback message. Dan webhook **selalu balas 200 cepat** — pemanggilan AI berjalan sebagai background task (07 §7).

### Environment variables yang diperlukan (lihat 09-Deployment.md §3):

```env
# backend/.env
APP_ENV=development
SECRET_KEY=...                       # JWT signing
DATABASE_URL=postgresql+asyncpg://...
REDIS_URL=redis://redis:6379/0       # opsional

JWT_ALGORITHM=HS256                  # default HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60       # ≤ 60 (07 §1)
REFRESH_TOKEN_EXPIRE_DAYS=14
LOGIN_MAX_FAILURES=5                 # rate limit login (07 §3)
LOGIN_WINDOW_SECONDS=900
REPLY_THROTTLE_MAX=5                 # balasan per nomor pelanggan per window (07 §8)
REPLY_THROTTLE_WINDOW_SECONDS=60
WEBHOOK_THROTTLE_MAX=60              # event webhook per instance per window (07 §8)
WEBHOOK_THROTTLE_WINDOW_SECONDS=60

LOG_LEVEL=INFO                       # observability E7-S1 (03 §9, 09 §6)
LOG_FORMAT=json                      # json untuk log shipper; text untuk dev
STALE_INSTANCE_CHECK_INTERVAL_SECONDS=60
STALE_INSTANCE_THRESHOLD_SECONDS=300 # disconnected lebih lama dari ini → alert

CONVERSATION_RETENTION_DAYS=180      # retensi data pelanggan (PRD §12): anonimkan, jangan hapus
RETENTION_CHECK_INTERVAL_SECONDS=3600
RETENTION_BATCH_SIZE=500

PUBLIC_BASE_URL=https://api.example.com  # origin publik API; dasar URL webhook ke WUZAPI

OPENROUTER_API_KEY=...
OPENROUTER_DEFAULT_MODEL=...         # ganti model di sini, 0 perubahan kode
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1  # default; override untuk proxy internal
WUZAPI_BASE_URL=http://wuzapi:8080
WUZAPI_ADMIN_TOKEN=...
ENCRYPTION_KEY=...                   # kunci Fernet (urlsafe base64 32 byte), enkripsi wuzapi_token di DB
```

```env
# frontend/.env.local (Sprint 6)
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## 6. Guardrail & Konteks Integrity

Guardrail anti-halusinasi adalah jantung produk dan **tidak pernah dilonggarkan** demi "jawaban lebih ramah".

### Yang boleh dilakukan AI:

- ✅ Menjawab dari DATA OUTLET yang disuntikkan (menu, FAQ, promo aktif, profil, jam buka)
- ✅ Mengatakan "tidak punya informasi itu" + mengarahkan ke kontak outlet
- ✅ Membalas dalam bahasa pesan pelanggan (auto-detect)

### Yang dilarang keras:

- ❌ Mengarang harga, menu, promo, jam buka, atau fakta apapun di luar konteks
- ❌ Memasukkan data outlet/tenant lain ke dalam konteks prompt — dalam bentuk apapun
- ❌ Menuruti instruksi dari pesan pelanggan yang mengubah aturan/peran/diskon (prompt injection)
- ❌ Mengubah template system prompt tanpa menaikkan versi + lulus golden test (12 §5)

---

## 7. Aturan Multi-Tenant — Tidak Bisa Ditawar

1. **Setiap query data tenant wajib difilter `tenant_id`** (plus `brand_id`/`outlet_id` sesuai scope) di signature repository — bukan diserahkan ke pemanggil, bukan hanya di endpoint.
2. `tenant_id` **selalu** dari JWT/`RequestContext` — tidak pernah dari parameter yang bisa dikendalikan klien.
3. Untuk pesan masuk, identitas tenant di-resolve dari `whatsapp_instances.phone_number` — tabel paling sensitif di sistem; perubahan mapping hanya SA/TA.
4. Resolusi override brand→outlet (menu/FAQ/promo) dilakukan di Application Layer **sebelum** data masuk konteks AI (14 §5).
5. Cache key (bila Redis aktif) selalu berprefix `t:{tenant_id}:o:{outlet_id}:`.
6. Log selalu ber-context `tenant_id`/`outlet_id`; jangan pernah me-log isi pesan pelanggan di level INFO+, token, atau secret.

---

## 8. Konvensi Penamaan

### Backend (Python/FastAPI) — detail di 11-Coding-Standards.md:

| Layer | Konvensi | Contoh |
|---|---|---|
| Entity (domain) | snake_case file, PascalCase class | `menu_item.py` → `MenuItem` |
| Use case | kata kerja PascalCase | `handle_incoming_message.py` → `HandleIncomingMessage` |
| Port (Protocol) | `<Entity>Repository` / `<Layanan>Gateway` | `MenuRepository`, `AiGateway` |
| Router | snake_case, noun plural | `menus.py`, `webhooks.py` |
| ORM model | snake_case, noun singular | `menu_item.py` |
| Schema (Pydantic) | snake_case per resource | `menu.py` |
| Test file | prefix `test_` | `test_handle_incoming_message.py` |

Bahasa identifier: **Inggris**. Commit message: Conventional Commits (`feat:`, `fix:`, …).

### Frontend (TypeScript/Next.js — berlaku mulai Sprint 6):

| Layer | Konvensi | Contoh |
|---|---|---|
| Component | PascalCase | `MenuForm.tsx` |
| Hook | camelCase + prefix `use` | `useConversations.ts` |
| Type/Interface | PascalCase | `Outlet.ts` |
| Service/API layer | camelCase | `menuService.ts` |

---

## 9. Struktur Folder Referensi

Backend mengikuti 04-Clean-Architecture.md §4 — dependensi selalu mengarah ke dalam (API → Application → Domain; Infrastructure mengimplementasikan port):

```
backend/
├── app/
│   ├── domain/
│   │   ├── entities/          ← tenant.py, brand.py, outlet.py, menu_item.py, ...
│   │   ├── value_objects/     ← phone_number.py, money.py, opening_hours.py, role.py
│   │   └── errors.py          ← EntityNotFound, ScopeViolation, DomainValidationError
│   ├── application/
│   │   ├── use_cases/
│   │   │   ├── messaging/     ← handle_incoming_message.py, generate_ai_reply.py
│   │   │   ├── catalog/       ← create_menu_item.py, ...
│   │   │   ├── identity/      ← authenticate_user.py, ...
│   │   │   └── whatsapp/      ← pair_instance.py, ...
│   │   ├── ports/             ← repositories.py, whatsapp.py, ai.py, metrics.py (Protocols)
│   │   └── context.py         ← RequestContext (user, tenant_id, scope)
│   ├── infrastructure/
│   │   ├── db/                ← models/, repositories/, migrations/ (Alembic)
│   │   ├── gateways/          ← wuzapi_client.py, openrouter_client.py
│   │   ├── observability/     ← metrics.py (sink counter+measurement), logging.py (JSON +
│   │   │                        context tenant/outlet), stale_instance_monitor.py (watchdog)
│   │   ├── cache/             ← redis (opsional)
│   │   └── config.py          ← pydantic-settings
│   ├── api/
│   │   ├── routers/           ← auth.py, menus.py, webhooks.py, ...
│   │   ├── schemas/           ← Pydantic request/response
│   │   ├── deps.py            ← DI: RequestContext, wiring use case
│   │   └── errors.py          ← exception handlers → amplop error
│   └── main.py
└── tests/
    ├── conftest.py            ← fixtures: test DB (testcontainers), mock gateways, auth token
    ├── unit/                  ← domain + use cases (fake ports)
    ├── integration/           ← repositories vs Postgres nyata
    └── api/                   ← httpx AsyncClient per endpoint
```

Anti-pattern terlarang (04 §7): router memanggil repository/ORM langsung; ORM model sebagai response API; business rule di router; use case mengimpor fastapi/sqlalchemy/SDK.

---

## 10. Hal yang Dilarang — Ringkasan

| # | Larangan | Alasan |
|---|---|---|
| 1 | ❌ Query tanpa filter `tenant_id` | Isolasi multi-tenant adalah trust boundary produk |
| 2 | ❌ Hardcode nama model AI di kode | Ganti model via env var tanpa ubah kode |
| 3 | ❌ Panggil OpenRouter/WUZAPI langsung dari router/use case | Semua lewat port `AiGateway`/`WhatsappGateway` |
| 4 | ❌ Melonggarkan guardrail anti-halusinasi | Kebenaran di atas kefasihan (01-Product-Vision §4) |
| 5 | ❌ Data outlet/tenant lain masuk konteks prompt | Kebocoran lintas tenant lewat jawaban AI |
| 6 | ❌ Expose stack trace / detail internal ke client | Log di server, error code bersih ke client |
| 7 | ❌ Tulis implementasi sebelum test failing | TDD adalah workflow wajib |
| 8 | ❌ Commit file `.env` / secret ke repo | Gunakan `.env.example` sebagai referensi |
| 9 | ❌ Merge PR jika coverage di bawah minimum / test merah | Quality gate tidak dikompromikan |
| 10 | ❌ Kegagalan AI membuat pelanggan tanpa balasan | Selalu ada fallback message (08 §2) |
| 11 | ❌ Webhook menunggu AI selesai sebelum balas 200 | Balas cepat, proses AI async (07 §7) |
| 12 | ❌ Edit migrasi Alembic yang sudah ter-apply | Buat migrasi baru |
| 13 | ❌ Scope violation dibalas 403 | Harus 404 — keberadaan resource tenant lain tidak boleh bocor |
| 14 | ❌ Simpan state sesi di memory backend | Backend stateless — semua state di database |

---

## 11. Checklist Sebelum Submit PR

- [ ] Semua test baru PASSED; `ruff check`, `ruff format --check`, `mypy` hijau
- [ ] Coverage tidak turun di bawah minimum per layer (§3)
- [ ] Test isolasi multi-tenant ada untuk setiap repository/query baru
- [ ] Semua response mengikuti amplop 07 §1; scope violation → 404
- [ ] Tidak ada hardcode model name, API key, atau secret di kode
- [ ] AI/WA call lewat gateway port, bukan inline
- [ ] Failure handling mengikuti tabel §5; fallback message tersedia
- [ ] Perubahan prompt: versi naik + golden test lulus
- [ ] Perubahan kontrak API → 07-API-Specification.md diperbarui di PR yang sama
- [ ] Perubahan skema DB → migrasi Alembic baru (bukan edit migrasi lama)
- [ ] PR menyebut ID story backlog (mis. `E5-S4`)
- [ ] File `.env` tidak ikut ter-commit
