# CIVOLINK Infrastructure — Adapters, Runtime & Gap Register

What the engine is wired to **today**, how it is deployed, and — explicitly
labelled — what is **not implemented**. Everything in §1–§5 is real,
load-bearing code covered by the test suite. Everything in §7 is a documented
gap: no stubs, no `TODO` shims, nothing half-built that pretends otherwise.

Companion documents: [`../ARCHITECTURE.md`](../ARCHITECTURE.md) (layering),
[`MODULES.md`](MODULES.md) (APIs).

---

## 1. Runtime dependencies

Pinned in [`../requirements.txt`](../requirements.txt) (Python 3.14,
Windows-first):

| Concern | Packages |
| --- | --- |
| Workbook I/O | `openpyxl` (3.1.5) — **only importable under `qs_engine/adapters/`** |
| Word documents | `python-docx` (1.2.0) — lazy, via `adapters/document/` |
| PDF output | `reportlab` (5.0.1) — `qs_engine/export/pdf_exporter.py` |
| REST API | `fastapi` (0.141.1), `starlette`, `uvicorn` (0.53.0), `pydantic` (2.13.5), `python-multipart` |
| HTTP client (licensing) | `httpx` (0.28.1) — Keygen provider |
| Crypto (licences) | `cryptography` (50.0.1) — Ed25519 signature verification |
| GUI | Tkinter (stdlib, bundled by Python) |
| Packaging | `pyinstaller` (6.22.3), `pyinstaller-hooks-contrib`, `pefile`, `pywin32-ctypes`, `altgraph` |
| Tests | `pytest` (9.1.1) |

**Not present** (see §7): `gspread`/Google API client, `paramiko`/`fabric`,
`docker` SDK, cloud SDKs, database servers — the engine's own persistence is
files + SQLite only.

---

## 2. Implemented adapters (the real sync/export layer)

All adapters live at the **edge**: they accept finished result objects (or a
file path) and never recompute a figure. `openpyxl` is confined to
`qs_engine/adapters/excel/` and is guarded by `tests/test_import_boundary.py`.

### 2.1 Excel — `qs_engine/adapters/excel/`

| Module | Direction | Purpose |
| --- | --- | --- |
| `store_log.py` | **in** | Read a site store log (`.xlsx`) → header-folded rows for `reconciliation.importer` |
| `variance_report.py` | out | Write `StoreReconciliationSummary` → coloured variance workbook |
| `reconciliation.py` | out | Reconciliation detail/working sheets |
| `boq_workbook.py` | out | Bill of Quantivities workbook (sections, items, totals) |
| `tender_workbook.py` | out | Tender return / rate submission workbook |

CLI exercises ingestion end-to-end:
`python -m civolink reconcile stock --file <log>.xlsx`.

### 2.2 Word — `qs_engine/adapters/document/`

`word_export.py` (document builder), `payload.py` (section payloads),
`company_profile.py` (letterhead/profile data). `python-docx` is imported
lazily so CLI/`--help` never needs it. Standalone builders also exist
outside the engine boundary: `scripts/quotation_word.py`,
`scripts/invoice_word.py`.

### 2.3 PDF — `qs_engine/export/pdf_exporter.py`

Renders already-computed BOQ and IPC objects (reportlab). Exposed through the
API as `POST /api/v1/export/pdf/boq` and `POST /api/v1/export/pdf/ipc`.

### 2.4 Delimited text — CSV

`reconciliation.importer._read_rows` accepts `.csv` store logs alongside
`.xlsx` (used heavily by the CLI tests).

### 2.5 Structured files

| Adapter | Format | Notes |
| --- | --- | --- |
| `persistence/project_file.py` | `.clk` = zlib-compressed JSON | bounded decompression (bomb guards), schema-validated `SessionState` |
| `persistence/rate_library.py` | SQLite `data/rate_library.db` | rate library; exposed at `/api/v1/library/rates` |
| `master_data/repository.py` | JSON tables | read-only seed data with typed lookup errors |

### 2.6 Licensing — `licensing/provider.py`

Keygen-backed provider over `httpx` (activate / refresh / deactivate), plus
local Ed25519-signed licence files under
`%APPDATA%\CIVOLINK\licensing\`. See [`LICENSING.md`](LICENSING.md).

### 2.7 In-memory "sync" surface — REST

There is no external sync target yet; the integration surface for one is the
REST API (§3), which is deliberately typed and loopback-only.

---

## 3. Service runtime

```bat
python -m qs_engine --server --api-host 127.0.0.1 --api-port 8000
python -m qs_engine --with-api      :: desktop UI + API on a daemon thread
```

* `qs_engine/web/server.py` prints the active `Authorization: Bearer` token
  and a ready-to-paste `curl` example.
* `qs_engine/web/api.py`:
  * token check with `hmac.compare_digest` on **every** request;
  * CORS middleware with **empty** `allow_origins` (no cross-origin browser
    access);
  * body cap `MAX_REQUEST_BYTES = 16 MiB` → HTTP 413;
  * bind default `127.0.0.1` (not exposed unless the operator says so).

Endpoints and payload models: [`MODULES.md`](MODULES.md) §13.

**Deployment reality:** single Windows host, foreground process or packaged
service. There is no container, no process manager config, and no remote
deployment automation in this repository (§7).

---

## 4. Release & distribution pipeline

`scripts/build_release.py` — strict, fail-closed order:

1. PyInstaller `--onedir` build → `dist/CIVOLINK-QS/CIVOLINK-QS.exe`
   (spec `CIVOLINK-QS.spec`; hidden imports for the FastAPI/uvicorn stack;
   High-DPI app manifest `civolink.manifest`).
2. **Sign** the inner executable (skipped only with `--allow-unsigned`).
3. **Verify** signature + trust chain.
4. Compile the **Inno Setup** installer (`civolink_setup.iss`) →
   `release/CIVOLINK-QS-Setup-<v>.exe` (warns and continues in dev mode when
   Inno Setup is absent).
5. Sign the installer.  6. Verify it.
7. Regenerate `dist/RELEASE_MANIFEST.json` — canonical version from
   `qs_engine.__version__`, fresh SHA-256 of each artefact, carried-forward
   `test_baseline` (never invented), fail-closed for signed releases.

Any required step that fails aborts with exit 1.

Related tooling:

| File | Role |
| --- | --- |
| `scripts/sign_artifacts.py` | Authenticode signing; credentials **only** from environment variables |
| `civolink_setup.iss` | Installer script (shortcuts, files, uninstall) |
| `civolink.manifest` | Windows application manifest (High-DPI aware) |
| `civolink.spec` / `CIVOLINK-QS.spec` | PyInstaller specs (one-file dev / one-dir release) |
| `run_app.py` | Source-tree launcher (desktop mode) |

Dev build: `python scripts/build_release.py --allow-unsigned`.

---

## 5. Configuration & secrets

| Variable | Used by | Meaning |
| --- | --- | --- |
| `CIVOLINK_API_TOKEN` | `web/api.py` | Stable bearer token for scripts/CI; otherwise a random per-process token is generated and printed |
| `CIVOLINK_SIGN_CERT_PATH`, `CIVOLINK_SIGN_CERT_PASS`, `CIVOLINK_SIGN_THUMBPRINT` | `scripts/sign_artifacts.py` | Code-signing certificate source (path or store thumbprint) |
| `CIVOLINK_TIMESTAMP_URL` | signing | Authenticode timestamp server |
| `CIVOLINK_ALLOW_UNSIGNED` | signing | Explicit opt-out for development |
| `CIVOLINK_PIN` | `cli/commands/security.py` | Non-interactive PIN verification (CI/tests); falls back to `--pin` or a hidden prompt |
| `APPDATA` | `core/security.py` | Locates `%APPDATA%\CIVOLINK\licensing\` |

Rules: no secret is ever read, printed or committed by the engine; signing
credentials arrive only via environment; `config/`, `output/`, `.env*` are
gitignored (see workspace policy in `AGENTS.md`).

Runtime data lives under the install/data directory:
`data/user_config.json`, `data/user_materials.json`,
`data/user_categories.json`, `data/rate_library.db`, `data/sessions/*.clk`.

---

## 6. Verification commands

```bat
:: whole suite (1,339 tests, ~2 min, run from the repo root)
python -m pytest tests -q

:: architecture guards specifically
python -m pytest tests/test_import_boundary.py tests/test_cli_commands.py ^
                 tests/test_inventory_domain.py -q

:: engine smoke checks
python -m civolink --help
python -m civolink master-data stats
python -m civolink qs calculate mix --designation C25/30 --volume 10
python -m civolink reconcile stock --file <store_log>.csv --strict
```

---

## 7. Gap register — NOT IMPLEMENTED

The following were audited against the repository (repo-wide search for
`gspread`/Google API, `paramiko`/`fabric`/`SSHClient`, `docker`, cloud SDKs:
**zero matches outside this document**). They are listed as **roadmap
gaps**, not as partial work — no stub modules, placeholder clients, or
config keys were created for them.

| # | Capability | Status | Where it would plug in | Precondition to build it |
| --- | --- | --- | --- | --- |
| G1 | **Google Sheets sync** (push BOQ/variance, pull store logs) | ❌ not implemented — no Sheets client anywhere | new `qs_engine/adapters/sheets/` mirroring `adapters/excel/` (same in/out contract, read/write a worksheet instead of a file); CLI stays unchanged | OAuth service-account credentials; decide write policy (which sheets, conflict handling); keep `test_import_boundary` rule: engine core stays Sheets-free |
| G2 | **VPS / SSH remote deployment** | ❌ not implemented — no `paramiko`/`fabric`/`ssh` usage | deployment tooling only, i.e. `scripts/` (alongside `build_release.py`), never inside `qs_engine` | target host + credentials via environment variables (same rule as signing); idempotent install/upgrade steps |
| G3 | **Docker / container packaging** | ❌ not implemented — no Dockerfile, compose file, or base image | repository root `Dockerfile` running the FastAPI mode (`--server`) headless; desktop UI is explicitly out of scope (needs a display) | decide whether the container serves the API only; volume strategy for `data/` and `config/`; CI build+publish |
| G4 | **Hosted/remote API (beyond loopback)** | ⚠️ partial by design — API is real but bound to `127.0.0.1` with CORS origins empty | configuration in `web/api.py` + a reverse-proxy/firewall story; token remains mandatory | threat model for non-loopback exposure; TLS termination decision |
| G5 | **SautiBase / civic-intelligence integration** | ❌ not implemented — no SautiBase client in this repo | outbound adapter under `qs_engine/adapters/` (REST push of BOQ/variance payloads), driven by the existing typed contracts | API contract with the backend; authentication story; SautiBase lives in a separate repo/workspace project |
| G6 | **Cloud CI (build + release)** | ❌ not implemented — no workflow files in this repository | CI config invoking `python -m pytest tests -q` then `scripts/build_release.py` (secrets via CI environment) | runner with Windows, Inno Setup and a signing certificate |
| G7 | **PostgreSQL/server database** | ❌ not implemented — persistence is JSON files + SQLite only | `persistence/` would gain a backend implementing the rate-library contract; the engine above it must not change | connection pooling/migration story; currently unnecessary for a single-host desktop product |

**Deliberate non-goals:** the desktop UI will never run headless (gap G3's
container serves the API only); no sync target will ever be reachable from
`qs_engine/core` or a trade engine — adapters stay at the edge, which is what
`tests/test_import_boundary.py` enforces.

When one of these gaps is closed, it must arrive as: adapter module +
tests + a change to this table from ❌ to ✅.
