# CIVOLINK Engine — Architecture

How the QS / Store Reconciliation / Site Management engine is put together:
layering, module map, data pipelines, the security model, and the persistence
map. For per-package APIs see [`docs/MODULES.md`](docs/MODULES.md); for
sync/export integrations and the documented gap register see
[`docs/INFRASTRUCTURE.md`](docs/INFRASTRUCTURE.md).

---

## 1. System overview

CIVOLINK is a **single-process, source-layout Python application** with three
runtime front ends over one engine:

```
                          ┌───────────────────────────────┐
   python run_app.py ────▶│  Desktop shell (Tkinter)      │
                          │  views/  ←→  viewmodels/      │
                          │       └→ controllers (pure)   │
                          ├───────────────────────────────┤
   python -m qs_engine    │  FastAPI REST facade (web/)   │
        --server ────────▶│  Bearer token, loopback only  │
                          ├───────────────────────────────┤
   python -m civolink ───▶│  Unified CLI (cli/)           │
                          │  dashboard · master-data ·    │
                          │  qs · reconcile · security    │
                          └──────────────┬────────────────┘
                                         ▼
   ┌─────────────────────────────────────────────────────────────┐
   │                    qs_engine (the product)                  │
   │                                                             │
   │  master_data ──▶ contracts ──▶ trade engines ──▶ rates      │
   │       │                          (concrete, masonry,        │
   │       │                           earthworks, formwork,     │
   │       │                           reinforcement, finishes,  │
   │       │                           mixes, labour, plant,     │
   │       │                           logistics)                │
   │       │                                │                    │
   │       │                                ▼                    │
   │       │                     boq / valuation ──▶ export      │
   │       │                                                     │
   │       └──▶ reconciliation ──▶ inventory   (store domain)    │
   │                                                             │
   │  ── core (kernel: decimal_policy · units · validation ·     │
   │          rounding · wastage · assumptions · errors ·        │
   │          security)                                          │
   │  ── persistence (.clk projects, SQLite rate library)        │
   │  ── licensing (Ed25519 licences, Keygen provider)           │
   └─────────────────────────────────────────────────────────────┘
                     ▲                          ▲
        adapters/excel · adapters/document · export/pdf   (presentation
        (openpyxl, python-docx)                           sinks — lazy)
                     │
              scripts/ (release, signing, Word builders)
```

**Directional rule:** dependencies point *inward* — UI, web, CLI and adapters
call the engine; the engine never imports a toolkit, a printer, or a web
framework. `core` imports only the standard library.

---

## 2. Runtime modes

`qs_engine/main.py` is a pure dispatcher (no calculation, no widgets; heavy
imports happen inside the mode runners):

| Mode | Trigger | Runner |
| --- | --- | --- |
| Desktop GUI | `python run_app.py` (no flags) | `ui/views.py` + `controllers.py` |
| REST API | `--server [--api-host H --api-port P]` | `uvicorn` → `qs_engine.web.api:app` on `127.0.0.1:8000` |
| GUI + API | `--with-api` | desktop shell with a background daemon API thread |
| CLI | `--cli` (or no argv → dashboard) | `qs_engine.cli.main([])` |

Console front doors (all identical code paths):

* `python -m civolink …` → `civolink/__main__.py` → `qs_engine.cli`
* `python -m qs_engine.cli …` → `qs_engine/cli/__main__.py`
* `python -m qs_engine --cli …` → `main.run_cli()` → `cli.main([])`

---

## 3. Package map (domains)

### 3.1 Core kernel — `qs_engine.core`

| Module | Responsibility |
| --- | --- |
| `decimal_policy.py` | `to_decimal` (rejects `float`), `quantize`/`quantize_money` (output only), 2dp `ROUND_HALF_UP` money |
| `units.py` | explicit unit registry, exact conversion factors, dimension checks, `UnknownUnitError` |
| `validation.py` | typed field validators (positive dimensions, codes, dates, percentages) |
| `rounding.py` | ordered rounding: exact intermediate → quantize → ceiling only for discrete units on request |
| `wastage.py` | wastage application on exact Decimals (multiplicative, never pre-rounded) |
| `assumptions.py` | assumption registry used by trade engines |
| `errors.py` | error taxonomy (`QSEngineError` base, `ValidationError`, `UnknownUnitError`, …) |
| `security.py` | roles, sessions, PIN policy, master recovery key, user config |

### 3.2 Master data — `qs_engine.master_data`

`schemas.py` (record structure + provenance rules), `repository.py` (JSON-table
loader with typed lookup errors), `models.py` (typed record wrappers),
`tables/*.json` (seed values, read-only at runtime).

Every record carries `verification_status`
(`NEEDS_VERIFICATION` → `PROVISIONAL` → `VERIFIED`), `source`, `version`.
`VERIFIED` requires a cited source; anything less makes trade engines demand
explicit caller overrides rather than guess.

### 3.3 Trade engines

| Package | Computes |
| --- | --- |
| `concrete` | pour volumes, dry-factor adjusted constituents, class-based mixes (`engine.py`, `results.py`) |
| `mixes` | BS EN 206 / BS 8500 design mix constituents from designation, density, aggregate data (`calculator.py`) |
| `masonry` | wall areas, openings deduction, per-unit block/brick counts, mortar |
| `earthworks` | excavation, filling, cart-away volumes and swell factors |
| `formwork` | contact areas, panel counts, striking allowances |
| `reinforcement` | bar bending schedules, unit masses, lap/wastage, tonnage |
| `finishes` | plaster, screed, tiling, painting areas |
| `labour` | crew compositions, output-based labour costs |
| `plant` | equipment rates, hours, mobilisation |
| `logistics` | haul/trips, payload conversions, distance-based transport |

Each engine follows the same shape: **resolve master data → validate inputs →
exact-Decimal computation → typed result object** (never a bare float dict).

### 3.4 Costing, BOQ, valuation

| Package | Responsibility |
| --- | --- |
| `rates` | unit-rate build-up: material + labour + plant + overheads + profit + contingency, applied **in that order**, each step exact (`engine.py`) |
| `boq` | `measurement.py` measurement rules, `compiler.py` aggregation, `models.py` `BOQItem`/`CompiledBoq` — unresolved lines surface as `UNRESOLVED`, totals stay `None` |
| `valuation` | `ipc_engine.py` interim payment certificates: certified-to-date, retention, VAT (`calculator.py`), export (`exporter.py`) |

### 3.5 Store domain — reconciliation + inventory

```
site store log (.xlsx/.csv)
      │  adapters/excel/store_log.py  (openpyxl — outside qs_engine proper)
      ▼
reconciliation/importer.py
  _read_rows → header fold/map → resolve_reference (policy-controlled)
      ▼
reconciliation/models.py :: StockTransaction   (frozen, Decimal, ≥0)
      │                     unknown types kept and flagged, never dropped
      ├────────────────────▶ inventory/ledger.py :: build_ledger()
      │                        per-material receipts / issues / disposals
      │                        / balance / last_stock_count
      ▼
reconciliation/calculator.py :: reconcile(compiled_boq, transactions, …)
  theoretical_allowance(net, wastage%)  →  variance_qty / variance_pct
  classify_status(...)                  →  NORMAL | WARNING | CRITICAL
      ▼
StoreReconciliationSummary  ──▶ adapters/excel/variance_report.py (export)
```

`qs_engine.inventory` is the **domain façade**: `import_store_log`,
`resolve_reference`, `transaction_totals`, `StockTransaction` are re-exported
from `reconciliation` (the same objects — tests assert identity), and the
ledger view (`build_ledger`, `InventoryLedger`, `MaterialLedgerRow`) is added
on top.

### 3.6 Presentation & infrastructure

| Package / folder | Responsibility |
| --- | --- |
| `adapters/excel/` | **the only place `openpyxl` is allowed**: store log reader, variance report, BOQ/rate/valuation workbooks |
| `adapters/document/` | Word document builders (`python-docx`, loaded lazily) |
| `export/` | PDF rendering (reportlab): BOQ and IPC |
| `persistence/` | `project_file.py` `.clk` session archives, `rate_library.py` SQLite rate library (`data/rate_library.db`) |
| `licensing/` | `models`/`storage`/`provider` (Keygen) / `service` — Ed25519-signed licence files in `%APPDATA%\CIVOLINK\licensing` |
| `web/` | FastAPI `api.py` + uvicorn `server.py` (see §6.4) |
| `ui/` | `views.py`/`widgets.py` (the only Tkinter), `viewmodels.py`, `controllers.py` (toolkit-free), `session.py` (SessionContext + `.clk` archiving) |
| `cli/` | dispatcher `main.py`, `dashboard.py`, `exit_codes.py`, `commands/*` |
| `resources/` | user material/category registries, code policy |
| `scripts/` | release pipeline, code signing, standalone Word builders (outside the import boundary) |

---

## 4. Data pipelines

### 4.1 Quantity surveying (takeoff → BOQ → export)

```
validated inputs (CLI --override / API body / UI form)
        │  complete overrides required when record ≠ VERIFIED (fail closed)
        ▼
trade engine (concrete | masonry | …)  →  Quantity / MaterialRequirement
        │  exact Decimal, unrounded intermediate values
        ▼
rates.engine.build_rate(...)           →  CostLine (ordered markups)
        │  missing rate → None, never a guessed figure
        ▼
boq.compiler.compile(...)              →  CompiledBoq
        │  unresolved materials aggregated as UNRESOLVED, totals None
        ▼
export sinks: Excel · Word · PDF · JSON
```

### 4.2 Store reconciliation (log → variance)

See §3.5. Invariants:

* Unresolved references are **retained on the transaction** and reported in
  `summary.unresolved` — never dropped, never guessed.
* `variance_value` is `None` unless a real unit rate exists for the material.
* Thresholds are data: `warning_threshold_pct` (default 5%) and
  `critical_multiplier` (default 2×) live on the summary.
* `--strict` (CLI) turns any unresolved/unparsed/unknown-type row into exit
  code 4.

### 4.3 Valuation (IPC)

`valuation/ipc_engine.py` consumes a `CompiledBoq` plus percentage-complete
inputs and produces certified amounts, retention and VAT — all exact Decimal,
all rounded only at the presentation boundary.

### 4.4 Export

Every export path is a **presentation sink**: it receives already-computed
result objects and writes bytes to `output/` or a caller-supplied path. No
sink recomputes, rounds, or resolves data (`test_import_boundary.py` keeps
them out of the engine).

---

## 5. Core policies

### 5.1 Decimal policy (`core/decimal_policy.py`)

* Quantities, densities, rates, costs, percentages, conversion factors and
  monetary amounts are `decimal.Decimal`.
* `float` input is **rejected** (`TypeError`) so binary floating point can
  never enter a calculation chain silently.
* `quantize` / `quantize_money` are for **output boundaries only**;
  intermediates stay unrounded. Money = 2dp, `ROUND_HALF_UP`.

### 5.2 Rounding order (`core/rounding.py`)

1. exact intermediate arithmetic,
2. quantize for display,
3. ceiling **only** for discrete units (`bag`, `piece`, `pair`, `set`,
   `sheet`, `tonne`) **and** only when the caller requests it.

### 5.3 Fail-closed rules

| Situation | Behaviour |
| --- | --- |
| Unknown unit | `UnknownUnitError` |
| `float` anywhere in a chain | `TypeError` at the boundary |
| Negative dimension / quantity | `ValidationError` |
| Record not `VERIFIED` | caller must supply every required override; else error listing the missing fields |
| No rate for a material | line/total stays `None` → renders `UNRESOLVED` / `—` |
| Unresolvable site reference | transaction kept, flagged in `unresolved` |
| Missing `.env` (signing) | release build aborts with a clear message |

### 5.4 Provenance

`verification_status`, `source`, `version` on every master-data record;
seed tables are read-only at runtime; the assumption register
(`docs/QS_ASSUMPTION_REGISTER.md`) tracks which engineering inputs are
verified, provisional or unverified.

---

## 6. Security model

### 6.1 Roles

| Role | Default | Capabilities |
| --- | --- | --- |
| `SITE_CLERK` (Tier 0) | **yes** | takeoff, stores, reports; no policy edits |
| `OPERATIONAL_ADMIN` (Tier 1) | via PIN | administration: `admin_setup`, `global_policy_editor` views |
| `SUPER_ADMIN` (Tier 2) | via Master Recovery Key | everything, incl. `security_policy` view |

`ADMIN_ONLY_VIEWS = {admin_setup, global_policy_editor}`;
`SUPER_ADMIN_ONLY_VIEWS = {security_policy}` — enforced centrally, not
per-view.

### 6.2 Credentials

* **Tier 1 PIN:** 6–12 digits (`PIN_RE`), PBKDF2-HMAC-SHA256,
  **100,000 iterations**, 16-byte salt, stored as hex in
  `data/user_config.json`.
* **Lockout:** 5 consecutive failures (`PIN_LOCKOUT_THRESHOLD`) → 300 s
  (`PIN_LOCKOUT_SECONDS`); `get_admin_status()` raises while the window is
  open (the CLI maps that to exit code 1, "PIN rejected").
* **Tier 2 Master Recovery Key:** `CVLK-XXXX-XXXX-XXXX` format; Ed25519-signed
  master-admin licence scanned from
  `%APPDATA%\CIVOLINK\licensing\master_admin.lic`. Only Tier 2 may rotate a
  PIN or change a security parameter.
* **Session:** `SessionContext` (`core/security.py`) holds role + PIN state
  for one process; the default role is least privilege.

### 6.3 API surface

* Every endpoint requires `Authorization: Bearer <token>` compared with
  `hmac.compare_digest`. The token is `CIVOLINK_API_TOKEN` when set (stable
  for scripts/CI), otherwise a random per-process `secrets.token_urlsafe(32)`
  printed by the launcher.
* Bound to `127.0.0.1`; CORS `allow_origins` is **empty** (no browser
  cross-origin access); request bodies capped at `MAX_REQUEST_BYTES`
  (16 MiB) → HTTP 413.

### 6.4 REST endpoints (`qs_engine/web/api.py`)

```
GET  /health
POST /api/v1/takeoff/concrete      POST /api/v1/takeoff/rebar
POST /api/v1/rate/build            POST /api/v1/boq/compile
POST /api/v1/reconcile             POST /api/v1/valuation/ipc
POST /api/v1/export/pdf/boq        POST /api/v1/export/pdf/ipc
POST /api/v1/project/save          POST /api/v1/project/load
GET  /api/v1/library/rates         POST /api/v1/library/rates
```

Response models are explicit pydantic schemas (`ConcreteResponse`,
`ReconcileResponse`, …) — the API surface is typed, not dict passthrough.

---

## 7. Import boundaries (enforced)

`tests/test_import_boundary.py` fails the build if:

* `qs_engine` imports `docx`, `openpyxl`, `scripts.*`,
  `branding`, SOCS, `tkinter`/`pyqt`/`pyside` — **or**
* `openpyxl` appears anywhere except `qs_engine/adapters/`, **or**
* GUI toolkits appear anywhere except `qs_engine/ui/views.py` and
  `widgets.py`.

Consequences: core logic is standard-library + `Decimal` only; controllers
stay toolkit-free and headless-testable; tests may use `pytest` and `tmp_path`.

---

## 8. Persistence map

| Path | Contents | Writable |
| --- | --- | --- |
| `qs_engine/master_data/tables/*.json` | seed master data | **no** (read-only at runtime) |
| `data/user_config.json` | PIN hash/salt/iterations, failed attempts, lockout, role, support email | yes |
| `data/user_materials.json`, `data/user_categories.json` | user-supplied records (default `PROVISIONAL`) | yes |
| `data/rate_library.db` | SQLite rate library | yes |
| `data/sessions/*.clk` | zlib-compressed JSON project snapshots | yes |
| `config/` | company profile (gitignored) | yes |
| `output/` | generated artefacts (gitignored) | yes |
| `%APPDATA%\CIVOLINK\licensing\*.lic` | signed licences | yes |
| `standards/` | SMM / CESMM reference PDFs (docs) | no (repo) |

Never seeded: master data tables. Never committed: `.env`, `config/`,
`output/`, session archives (see `.gitignore`).

---

## 9. Error taxonomy

```
QSEngineError                 (base — caught by the CLI → exit 3)
├── ValidationError           bad/missing input, policy violations
│   └── (also raised for lockouts — message carries the reason)
├── UnknownUnitError          unit outside the registry
├── MasterDataError / typed lookup errors   (repository)
└── …
ValueError                    structural model violations (e.g. negative
                              StockTransaction quantity)
TypeError                     float entered a Decimal chain
```

The CLI catches `QSEngineError` and `OSError`, prints `error: …` to stderr and
returns `EXIT_ERROR` (3); usage problems return 2; a strict reconciliation
finding returns 4.

---

## 10. Testing architecture

* Sibling layout: `tests/` at the repository root, 69 test modules,
  **1,339 tests**, run from the git root with
  `python -m pytest tests -q` (~2 min).
* Contract tests pin legacy behaviour so refactors stay honest — e.g.
  `test_build_config.py` requires `main.run_cli()` → dashboard exit 0,
  `test_phase1_remediation.py` requires
  `from qs_engine.cli import _aggregate_verification`, and the boundary test
  enforces §7.
* Architecture tests (`test_cli_commands.py`, `test_inventory_domain.py`)
  assert façade identity — re-exports must be the *same objects* as
  `reconciliation`, not copies.
* Security tests isolate themselves with `tmp_path` monkeypatching
  `USER_CONFIG_PATH`; nothing writes to the repo's `data/`.
