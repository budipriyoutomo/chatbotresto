# Coding Standards — AI Chatbot Restaurant Platform

**Status:** Draft v1.0
**Terakhir diperbarui:** 22 Juli 2026
**Dokumen terkait:** 04-Clean-Architecture.md, 10-CLAUDE.md

## 1. Bahasa & Versi

- Python **3.12+**.
- Dependensi dikelola dengan **uv** (atau pip-tools) — versi dikunci di lockfile; upgrade dependensi lewat PR tersendiri.
- Async-first: seluruh jalur I/O (endpoint, repository, gateway) memakai `async def`; hindari blocking call di event loop.

## 2. Type Hints & Static Analysis

- Type hints **wajib** di semua fungsi/metode publik dan atribut kelas.
- **mypy** mode strict di `domain/` dan `application/`; minimal `--check-untyped-defs` di lapisan lain — target jangka panjang strict di semua lapisan.
- `Any` hanya dengan alasan tertulis (komentar `# noqa`-style justification). Gunakan `Protocol` untuk ports, `TypedDict`/dataclass untuk struktur data internal.

## 3. Format & Linting

- **ruff** untuk format sekaligus lint (menggantikan black + isort + flake8). Konfigurasi di `pyproject.toml`; aturan minimal: `E,F,I,B,UP,S` (bandit-security via `S`).
- Tidak ada kode ter-merge dengan pelanggaran lint. CI menolak.
- Panjang baris 100. Docstring untuk modul, kelas publik, dan use case (format ringkas, bahasa Inggris).

## 4. Penamaan

- Modul/fungsi/variabel: `snake_case`; kelas: `PascalCase`; konstanta: `UPPER_SNAKE`.
- Use case dinamai kata kerja: `CreateMenuItem`, `HandleIncomingMessage`.
- Repository/port: `<Entity>Repository`, gateway: `<Layanan>Gateway`/`<Layanan>Client`.
- Bahasa kode & identifier: **Inggris**. Bahasa dokumen produk: Indonesia. Jangan campur di identifier.

## 5. Testing

- Framework: **pytest** + `pytest-asyncio`; HTTP test via `httpx.AsyncClient`; mock HTTP eksternal via **respx**; database integration via **testcontainers** (Postgres nyata, bukan SQLite).
- Piramida test mengikuti 04-Clean-Architecture.md §6: terbanyak di domain/application (unit, tanpa I/O), lalu integration, lalu API e2e.
- **Setiap use case baru wajib punya test** sebelum PR di-merge. Setiap bug fix wajib disertai test regresi yang gagal sebelum fix.
- Test isolasi multi-tenant adalah **wajib** untuk setiap repository baru: minimal satu test yang membuktikan data tenant A tidak terbaca oleh scope tenant B.
- Selain test per-repository itu, ada **sapuan menyeluruh** di `backend/tests/api/test_tenant_isolation.py` (Sprint 4): satu tabel yang menyebut setiap resource ber-scope tenant, dan untuk masing-masing membuktikan GET/PATCH/DELETE id tenant lain → 404, endpoint list tidak membocorkan baris tenant lain, filter/pencarian tidak bisa diarahkan lintas tenant, dan child tidak bisa dilekatkan ke induk tenant lain. **Resource baru wajib ditambahkan ke tabel itu** — kalau tidak, resource yang lupa difilter akan lolos hanya karena tak ada yang menulis testnya.
- Pengecualian yang disengaja: `UserRepository.get()` tidak menerima `tenant_id`. Lookup inilah yang **menetapkan** tenant untuk sebuah request (dan SUPER_ADMIN tidak punya tenant untuk difilter), jadi id-nya selalu datang dari JWT bertanda tangan, tidak pernah dari URL. Dipatok oleh test di `tests/integration/test_repositories.py`.
- Coverage bukan target angka buta, tapi CI menampilkan laporan; penurunan drastis harus dijelaskan di PR.

## 6. Error Handling & Logging

- Error domain memakai hierarki exception di `domain/errors.py`; jangan lempar `Exception` telanjang, jangan `except Exception: pass`.
- Logging terstruktur (**structlog**) dalam JSON; setiap log di pipeline pesan menyertakan `tenant_id`, `outlet_id`, `conversation_id` sebagai context (lihat 03-System-Architecture.md §9).
- **Dilarang me-log:** isi pesan pelanggan di level INFO ke atas (privasi), token/secret/API key, payload penuh webhook. Isi pesan hanya di DEBUG untuk lingkungan dev.
- Panggilan eksternal (WUZAPI, OpenRouter) selalu dengan timeout eksplisit + retry terbatas (tenacity) + log latensi.

## 7. Keamanan

- Secret hanya dari environment variable (pydantic-settings); `.env` tidak pernah di-commit (`.env.example` sebagai template).
- Password: hash **argon2** (argon2-cffi). JWT ditandatangani HS256/RS256 dengan secret dari env; masa berlaku sesuai 07-API-Specification.md §1.
- Input dari luar (webhook, API) selalu tervalidasi lewat skema Pydantic sebelum menyentuh use case.
- Query hanya lewat ORM/parameterized — tidak ada f-string SQL.
- Dependensi dipindai (pip-audit / GitHub Dependabot) di CI.

## 8. Git & PR

- Branch: `feat/<ringkas>`, `fix/<ringkas>`, `chore/<ringkas>` dari `main`.
- Commit message: Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`).
- PR kecil (idealnya < 400 baris diff), satu concern, deskripsi menyebut dokumen/backlog item terkait (mis. `17-Backlog.md` story ID).
- CI wajib hijau sebelum merge: `ruff check` + `ruff format --check` + `mypy` + `pytest`.
- Perubahan kontrak API atau skema DB harus memperbarui 07-API-Specification.md / migrasi Alembic di PR yang sama (lihat 10-CLAUDE.md §5).

## 9. Definition of Done

Sebuah story dianggap selesai bila: kode mengikuti lapisan arsitektur (04), lint+type check+test hijau, test multi-tenant ada (bila menyentuh data), dokumentasi terkait diperbarui, dan sudah direview minimal satu orang (atau AI review + satu approval manusia).
