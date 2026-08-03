# Clean Architecture — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 03-System-Architecture.md, 10-CLAUDE.md, 11-Coding-Standards.md

## 1. Tujuan Dokumen

Dokumen ini mendefinisikan struktur kode aplikasi FastAPI: empat lapisan Clean Architecture, aturan dependensi, struktur direktori, dan contoh alur satu use case. 03-System-Architecture.md menjelaskan *komponen sistem*; dokumen ini menjelaskan *bagaimana kode di dalam service FastAPI diorganisir*.

## 2. Empat Lapisan

```
        ┌──────────────────────────────────────────┐
        │  API (Presentation)                       │  FastAPI routers, schemas (Pydantic),
        │                                           │  dependency injection, error handler
        ├──────────────────────────────────────────┤
        │  Application                              │  Use cases, orchestration, RBAC/scope
        │                                           │  enforcement, interface (port) definitions
        ├──────────────────────────────────────────┤
        │  Domain                                   │  Entities, value objects, aturan bisnis
        │                                           │  murni — TANPA dependensi eksternal
        ├──────────────────────────────────────────┤
        │  Infrastructure                           │  SQLAlchemy repos, WUZAPI client,
        │                                           │  OpenRouter client, Redis, config
        └──────────────────────────────────────────┘
```

**Aturan dependensi (satu-satunya aturan yang tidak boleh dilanggar):** dependensi selalu mengarah ke dalam — API → Application → Domain. Infrastructure mengimplementasikan interface milik Application/Domain (dependency inversion). `domain/` tidak mengimpor apa pun dari lapisan lain, tidak juga dari FastAPI/SQLAlchemy/Pydantic.

## 3. Tanggung Jawab per Lapisan

### 3.1 Domain

- **Entities:** `Tenant`, `Brand`, `Outlet`, `User`, `MenuItem`, `Faq`, `Promotion`, `Conversation`, `Message`, `WhatsappInstance` — dataclass murni Python dengan perilaku (mis. `Promotion.is_active_at(now, tz)`).
- **Value objects:** `PhoneNumber` (normalisasi nomor WA), `Money`, `OpeningHours`, `Role`.
- **Aturan bisnis murni:** aturan override brand→outlet untuk menu/FAQ/promo, validasi hierarki, nilai enum yang sah.
- Tidak tahu-menahu soal database, HTTP, atau AI.

### 3.2 Application

- **Use cases** (satu kelas/fungsi per aksi): `HandleIncomingMessage`, `BuildOutletContext`, `GenerateAiReply`, `CreateMenuItem`, `PairWhatsappInstance`, `AuthenticateUser`, dst.
- **Ports (interface):** `MenuRepository`, `ConversationRepository`, `WhatsappGateway`, `AiGateway`, `Clock`, plus port keamanan `PasswordHasher`/`TokenService`/`LoginThrottle` — didefinisikan sebagai `Protocol` di sini, diimplementasikan di Infrastructure (aplikasi tidak pernah mengimpor SDK kripto/JWT langsung).
- **Penegakan scope multi-tenant & RBAC:** use case menerima `RequestContext` (user, tenant_id, scope) dan meneruskan filter ke repository. Ini titik penegakan utama (lihat 14-Multi-Tenant-Design.md).
- **DTO:** input/output use case sebagai dataclass sederhana — bukan skema Pydantic API, bukan model ORM.

### 3.3 Infrastructure

- **Repositories:** implementasi SQLAlchemy 2.0 async atas port repository; mapping ORM model ↔ domain entity di sini. **Enkripsi secret at-rest juga di sini** (mis. `whatsapp_instances.wuzapi_token`): entity membawa plaintext, repository yang membungkus/membuka lewat `Cipher` — use case tidak pernah tahu soal enkripsi.
- **Gateways:** `WuzapiGateway` (implementasi `WhatsappGateway`), `OpenRouterClient` (implementasi `AiGateway`) — httpx async, retry/backoff, timeout. Kegagalan transport/non-2xx dinormalisasi jadi domain error (mis. `WhatsappGatewayUnavailable`) supaya exception httpx tidak bocor ke lapisan atas.
- **Config:** pydantic-settings membaca environment variable.
- **Cache/queue Redis** (opsional MVP).

### 3.4 API (Presentation)

- FastAPI routers per resource (mengikuti 07-API-Specification.md), skema request/response Pydantic, mapping DTO ↔ skema.
- Dependency injection: resolve `RequestContext` dari JWT, wiring use case dengan implementasi infrastructure.
- Exception handler global: domain/application error → amplop error API (mis. `EntityNotFound` → 404, `ScopeViolation` → 404, `ValidationError` → 400).

## 4. Struktur Direktori

Struktur di bawah berada di dalam folder `backend/` pada monorepo (layout root repo — termasuk `frontend/`, `docs/`, `.claude/` — didefinisikan di AGENTS.md §1).

```
app/
├── domain/
│   ├── entities/          # tenant.py, brand.py, outlet.py, whatsapp_instance.py,
│   │                      # conversation.py, message.py, menu_item.py, faq.py,
│   │                      # promotion.py, ...
│   ├── value_objects/     # phone_number.py, opening_hours.py, role.py, money.py,
│   │                      # whatsapp_status.py, message_direction.py
│   ├── services/          # catalog_resolution.py (override brand→outlet, 14 §5),
│   │                      # language_detection.py (E5-S3),
│   │                      # fallback_message.py (teks fallback per bahasa, 08 §2),
│   │                      # answer_classification.py (heuristik "tidak tahu", 12 §5),
│   │                      # prompt_safety.py (netralisasi pagar & batas blok, 12 §1.5)
│   └── errors.py          # EntityNotFound, ScopeViolation, DomainValidationError
├── application/
│   ├── use_cases/
│   │   ├── messaging/     # handle_incoming_message.py, send_reply.py,
│   │   │                  # conversations.py (baca thread & pesan, E4-S2),
│   │   │                  # build_outlet_context.py (blok DATA OUTLET, 12 §2.2),
│   │   │                  # build_prompt.py (prompt v1), generate_reply.py
│   │   ├── catalog/       # menus.py, faqs.py, promotions.py (CRUD), scope.py (helper
│   │   │                  # permission + scope parent brand/outlet)
│   │   ├── analytics/     # summary.py (agregat per outlet + deret harian, E7-S6)
│   │   ├── identity/      # authenticate_user.py, refresh_token.py, get_current_user.py,
│   │   │                  # users.py (CRUD user + assignment BM/OM, E2-S4)
│   │   ├── organization/  # tenants.py, brands.py, outlets.py (CRUD hierarki)
│   │   └── whatsapp/      # instances.py (register/pair/status/list/delete), monitoring.py
│   ├── ports/             # repositories.py, whatsapp.py, ai.py, security.py, clock.py,
│   │                      # metrics.py (MetricsSink + nama counter) (Protocols)
│   └── context.py         # RequestContext (user, tenant_id, scope)
├── infrastructure/
│   ├── db/
│   │   ├── models/        # ORM models SQLAlchemy
│   │   ├── repositories/  # implementasi ports
│   │   ├── migrations/    # Alembic
│   │   └── seed.py        # data demo (05 §7)
│   ├── gateways/          # wuzapi_gateway.py, openrouter_client.py (model dari env)
│   ├── messaging/         # reply_dispatcher.py (background task, session sendiri),
│   │                      # throttle.py (fixed-window; dipakai cap balasan per pelanggan
│   │                      # sekaligus cap webhook per instance)
│   ├── security/          # password_hasher.py (argon2), token_service.py (JWT), login_throttle.py,
│   │                      # cipher.py (Fernet, enkripsi secret at-rest), secret_generator.py
│   ├── observability/     # metrics.py (LoggingMetricsSink — counter & measurement jadi
│   │                      # baris log), logging.py (JSON + context tenant/outlet lewat
│   │                      # contextvars), stale_instance_monitor.py (watchdog periodik E6-S5)
│   ├── cache/             # redis (opsional)
│   ├── clock.py           # SystemClock
│   └── config.py
├── api/
│   ├── routers/           # auth.py, tenants.py, brands.py, outlets.py, menus.py,
│   │                      # faqs.py, promotions.py, users.py, conversations.py,
│   │                      # analytics.py,
│   │                      # whatsapp_instances.py, webhooks.py
│   ├── schemas/           # Pydantic request/response
│   ├── audit.py           # middleware jejak aksi tulis operator (15 §4)
│   ├── deps.py            # DI: current_user, request_context, use cases
│   └── errors.py          # exception handlers
└── main.py
tests/
├── unit/                  # domain + use cases (port di-fake)
├── integration/           # repositories vs Postgres nyata (testcontainers)
└── api/                   # httpx AsyncClient end-to-end per endpoint
```

### 4.1 Struktur `frontend/` (Sprint 6)

Dashboard operator: Next.js App Router + TypeScript + Tailwind, komponen dasar dari shadcn/ui.
Lapisannya jauh lebih tipis daripada backend karena tidak ada aturan bisnis di sini — server
tetap satu-satunya penegak (AGENTS §8).

```
frontend/src/
├── app/
│   ├── layout.tsx           # AuthProvider + Toaster, lang="id"
│   ├── login/page.tsx
│   └── (dashboard)/         # route group: semua layar butuh sesi
│       ├── layout.tsx       # DashboardShell (nav ter-filter peran + redirect)
│       ├── page.tsx         # beranda: kartu sesuai peran
│       ├── brands/ outlets/ catalog/ whatsapp/ conversations/ analytics/
├── components/
│   ├── AuthProvider.tsx     # identitas dari GET /auth/me, bukan dari decode JWT
│   ├── DashboardShell.tsx   # kerangka + navigasi
│   ├── LoginForm.tsx, DataState.tsx
│   └── ui/                  # shadcn/ui (di-copy ke repo, bukan dependensi)
├── hooks/useApiList.ts      # loading/error/data untuk setiap layar daftar
├── lib/
│   ├── api.ts               # SATU-SATUNYA pemanggil fetch (amplop, ApiError, refresh 401)
│   ├── authService.ts, resourceService.ts
│   └── permissions.ts       # cermin matriks 15 §2 — presentasi, bukan penegakan
└── types/                   # auth.ts, api.ts (cermin kontrak 07)
```

Dua aturan yang menahan bentuknya:

- **Tidak ada `fetch` di komponen.** Semua lewat `lib/api.ts`, supaya amplop 07 §1, `ApiError`, dan refresh token hanya ditulis sekali.
- **`permissions.ts` adalah presentasi.** Menyembunyikan menu hanya menghemat pengguna dari 403 yang toh tak bisa ditindaklanjuti. Bila berkas itu dan backend berbeda, **backend yang benar** dan berkas itulah bug-nya.

Identitas diambil dari `GET /auth/me`, bukan dari decode JWT di browser: assignment BM/OM di-resolve server per request justru supaya pencabutannya langsung berlaku (15 §3), dan token yang di-decode di sini akan menampilkan scope basi.

## 5. Contoh Alur: Pesan WhatsApp Masuk

1. `api/routers/webhooks.py` menerima POST, memvalidasi skema Pydantic + webhook secret.
2. Router memanggil use case `HandleIncomingMessage(dto)`.
3. Use case: resolve instance via `WhatsappInstanceRepository.find_by_phone()` → dapatkan outlet/tenant → find-or-create `Conversation` → simpan `Message` inbound (idempoten via `wa_message_id`).
4. Use case `GenerateAiReply`: `BuildOutletContext` mengambil menu/FAQ/promo via ports → susun prompt (aturan di 12-Prompt-Engineering.md) → panggil `AiGateway.complete()`.
5. Balasan disimpan sebagai `Message` outbound, dikirim via `WhatsappGateway.send_text()`.
6. Kegagalan gateway → fallback message + log; router webhook sendiri sudah mengembalikan 200 lebih awal (proses AI berjalan sebagai background task — lihat 07-API-Specification.md §7).

Domain dan Application di alur ini sepenuhnya bisa diuji tanpa Postgres, WUZAPI, maupun OpenRouter — cukup fake ports.

## 6. Konvensi Pengujian per Lapisan

| Lapisan | Jenis test | Dependensi |
|---|---|---|
| Domain | Unit murni | Tidak ada |
| Application | Unit dengan fake ports | Tidak ada I/O |
| Infrastructure | Integration | Postgres via testcontainers; WUZAPI/OpenRouter di-mock di level HTTP (respx) |
| API | End-to-end ringan | App penuh dengan infrastruktur test |

Target: logika bisnis (domain + application) memiliki cakupan test tertinggi karena paling murah diuji. Detail tooling di 11-Coding-Standards.md.

## 7. Anti-Pattern yang Dilarang

- Router FastAPI memanggil repository/ORM langsung (melewati use case).
- Model ORM dipakai sebagai response API atau dikirim ke domain.
- Business rule di router atau di model ORM.
- Use case mengimpor `fastapi`, `sqlalchemy`, atau SDK eksternal.
- Filter `tenant_id` "diserahkan ke pemanggil" — repository harus menuntutnya secara eksplisit di signature.
