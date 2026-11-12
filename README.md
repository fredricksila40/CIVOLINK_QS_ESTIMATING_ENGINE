# CIVOLINK — QS, Store Reconciliation & Site Management Engine

CIVOLINK is a unified **Quantity Surveying, Store Reconciliation and Site
Management** engine: one exact-arithmetic kernel that takes off construction
quantities, prices them into a Bill of Quantities, ingests site store logs,
reconciles issued materials against the theoretical allowance, and exports the
result as Excel, Word, PDF or JSON — through a desktop UI, a REST API, or a
single unified CLI.

The product package is **`qs_engine`**; **`civolink`** is the console name of
the same engine (`python -m civolink ...`).

> Status: 1,339 tests passing, no failures. Python 3.14, Windows-first,
> PyInstaller-packaged. See [`ARCHITECTURE.md`](ARCHITECTURE.md),
> [`docs/MODULES.md`](docs/MODULES.md) and
> [`docs/INFRASTRUCTURE.md`](docs/INFRASTRUCTURE.md) for the full system.

---

## Quickstart

```bat
:: 1. from the repository root (CIVOLINK_QS_ESTIMATING_ENGINE)
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

:: 2. verify nothing is broken (1,339 tests, ~2 min)
python -m pytest tests -q

:: 3. run the engine
python -m civolink --help        :: unified CLI (headless)
python run_app.py                :: desktop UI (needs a display)
python -m qs_engine --server     :: REST API on 127.0.0.1:8000
```

There is no `pip install .` — the project is a source-layout application run
from its repository root (the frozen `.exe` is built by
`scripts/build_release.py`, see [`docs/INFRASTRUCTURE.md`](docs/INFRASTRUCTURE.md)).

---

## Engine capabilities at a glance

| Domain | Package | What it does |
| --- | --- | --- |
| **Quantity Surveying & takeoff** | `qs_engine` (`concrete`, `masonry`, `earthworks`, `formwork`, `reinforcement`, `finishes`, `labour`, `plant`, `logistics`, `mixes`, `rates`, `boq`, `valuation`) | Trade takeoff pipelines, BS EN 206 / BS 8500 mix constituents, unit-rate build-up with ordered markups, BOQ compilation with honest unresolved totals, Interim Payment Certificates |
| **Inventory & store management** | `qs_engine.inventory` | Site store-log ingestion (`.xlsx`/`.csv`), material reference resolution, per-material stock ledger (receipts/issues/disposals/balance), stock counts, transaction totals |
| **Reconciliation engine** | `qs_engine.reconciliation` | Theoretical allowance vs actual consumption, exact-Decimal variance, warning/critical classification, Excel variance report, tender return variance |
| **Security & access control** | `qs_engine.core.security`, `qs_engine.licensing` | Two-tier RBAC (Tier 1 operational PIN, Tier 2 owner master key), PBKDF2 PIN hashing + lockout, Ed25519-signed licences, Keygen provider |
| **Infrastructure & integration** | `qs_engine.adapters`, `qs_engine.export`, `qs_engine.web`, `scripts/` | Excel/Word/PDF presentation sinks, FastAPI REST facade, SQLite rate library, PyInstaller + Inno Setup release pipeline, code signing |
| **CLI & core services** | `qs_engine.cli`, `civolink`, `qs_engine.core`, `qs_engine.master_data` | Unified subcommand CLI, Decimal/units/validation/rounding kernel, versioned read-only master-data tables |
| **Desktop & web UI** | `qs_engine.ui`, `qs_engine.web` | Tkinter shell (controller/view-model split, toolkit-free controllers), headless REST API |

---

## Unified CLI

One dispatcher, several front doors — `python -m civolink`,
`python -m qs_engine.cli`, and `python -m qs_engine --cli` all run the same
code (`qs_engine/cli/main.py`).

| Command | Purpose |
| --- | --- |
| `python -m civolink` | Read-only dashboard (default when no arguments) |
| `python -m civolink dashboard` | The same dashboard, explicit |
| `python -m civolink master-data stats` | Verification status counts per master-data domain |
| `python -m civolink master-data list --domain materials` | List records (`--status`, `--limit`) |
| `python -m civolink qs calculate mix --designation C25/30 --volume 10` | Mix-design constituents (verified catalogue) |
| `python -m civolink qs calculate concrete --length 5 --width 4 --thickness 0.15 --class class_c25 --override dry_factor=1.54 ...` | Concrete pipeline for one pour |
| `python -m civolink qs calculate masonry --length 10 --height 3 --unit-key concrete_block_200mm --opening 1.2,0.9` | Masonry pipeline for one wall |
| `python -m civolink reconcile stock --file site_store_log.csv [--strict]` | Ingest a store log; print totals, ledger, unresolved refs |
| `python -m civolink security status` | Session security status + PIN policy |
| `python -m civolink security verify-pin` | Verify the Tier-1 PIN (hidden prompt, `CIVOLINK_PIN`, or `--pin`) |
| `python -m civolink -V` | Version |

Notes:

* Trade calculations **fail closed**: the shipped `concrete_classes` and
  `masonry_units` records are `NEEDS_VERIFICATION`, so those commands demand
  complete `--override FIELD=VALUE` input (the error lists the missing
  fields). The `mix_designs` catalogue is `VERIFIED`, so `qs calculate mix`
  works out of the box.
* `reconcile stock --strict` exits `4` when any site reference is unresolved,
  any row could not be parsed, or any transaction type was unrecognised —
  nothing is ever silently dropped.

**Exit codes:** `0` success · `1` check failed (rejected PIN) · `2` usage ·
`3` domain/engine error · `4` strict-mode findings.

---

## Repository layout

```
CIVOLINK_QS_ESTIMATING_ENGINE/          (git root — run pytest from here)
├── civolink/            # console shim: python -m civolink -> qs_engine.cli
├── qs_engine/           # the product package (public API)
│   ├── core/            # kernel: decimal policy, units, validation, rounding,
│   │                    #         wastage, assumptions, errors, security
│   ├── master_data/     # versioned JSON tables + fail-closed resolver
│   ├── contracts/       # typed takeoff/cost/BOQ contracts
│   ├── concrete/ masonry/ earthworks/ formwork/ reinforcement/ finishes/
│   ├── labour/ plant/ logistics/ mixes/ rates/ boq/ valuation/
│   ├── inventory/       # store ledger + domain facade (store management)
│   ├── reconciliation/  # store log -> transactions -> variance
│   ├── adapters/        # presentation sinks: excel/, document/ (openpyxl here)
│   ├── export/          # PDF (reportlab)
│   ├── persistence/     # .clk project files, SQLite rate library
│   ├── licensing/       # licence models, storage, provider (Keygen)
│   ├── resources/       # user materials, category registry, code policy
│   ├── ui/              # Tkinter shell: views (toolkit) / controllers (pure)
│   ├── web/             # FastAPI REST facade + uvicorn launcher
│   └── cli/             # unified CLI: dashboard, master-data, qs, reconcile, security
├── scripts/             # presentation sinks + release/sign pipeline
├── tests/               # 1,339 tests (sibling layout, run from root)
├── config/              # company profile (runtime, gitignored)
├── data/                # writable runtime data (seed tables live in qs_engine/)
├── docs/                # MODULES, INFRASTRUCTURE, PHASES, LICENSING, assumptions
├── standards/           # SMM / CESMM reference PDFs (docs, not bundled)
└── output/              # generated artefacts (gitignored)
```

---

## Engineering rules the engine never breaks

These are enforced by tests (`test_import_boundary.py`, `test_decimal_policy.py`,
`test_admin_security.py`, …), not by convention:

* **Exact arithmetic.** Quantities, densities, rates, money and percentages are
  `decimal.Decimal`; `float` input raises `TypeError` at the boundary.
  Rounding happens only at presentation; ceiling applies only to discrete
  units (`bag`, `piece`, `pair`, `set`, `sheet`, `tonne`) and only when the
  caller asks.
* **Fail closed.** Unknown units, unverified master data, negative
  dimensions, missing rates and malformed input raise typed errors — never a
  silent zero, never an invented figure. Unresolved totals stay `None` and
  render as `UNRESOLVED`/`—`.
* **Provenance.** Every master-data record carries
  `verification_status` (`NEEDS_VERIFICATION` → `PROVISIONAL` → `VERIFIED`),
  `source` and `version`; `VERIFIED` requires a cited source. Seed tables are
  read-only at runtime.
* **Dependency boundaries.** `openpyxl` only under `qs_engine/adapters/`,
  GUI toolkits only in `qs_engine/ui/views.py` + `widgets.py`, controllers
  toolkit-free, `docx`/`scripts/` loaded lazily at runtime. Core stays
  standard-library + `Decimal`.
* **Least privilege.** Tier 0 site clerk by default; the operational PIN
  unlocks administration; only the owner's Master Recovery Key may rotate a
  PIN or change a security parameter.

---

## Documentation

| Document | Contents |
| --- | --- |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Layering, module map, data pipelines, security model, persistence map |
| [`docs/MODULES.md`](docs/MODULES.md) | Package-by-package API reference with signatures, return types and formulas |
| [`docs/INFRASTRUCTURE.md`](docs/INFRASTRUCTURE.md) | Sync/export adapters, REST API, release pipeline, and the documented gap register (Google Sheets, VPS/SSH, Docker) |
| [`docs/PHASES.md`](docs/PHASES.md) | Phase-by-phase build history |
| [`docs/QS_ASSUMPTION_REGISTER.md`](docs/QS_ASSUMPTION_REGISTER.md) | Which engineering inputs are verified, provisional or unverified |
| [`docs/LICENSING.md`](docs/LICENSING.md) | Licensing architecture |
| [`CHANGELOG.md`](CHANGELOG.md) / [`RELEASE_NOTES.md`](RELEASE_NOTES.md) | Release history |

Cross-workspace documentation changes follow the
[progressive documentation governance standard](../civocore/docs/CROSS_PROJECT_DOCUMENTATION_GOVERNANCE.md).

---

## Versioning note

`qs_engine.__version__` is `1.4.2` (also used by the PyInstaller manifest and
the Inno Setup installer), while `CHANGELOG.md` tracks milestone numbers
(`24.0.0`, `25.0.0`, `25.1.0`). The two schemes coexist; read the changelog
for phase history and the package version for binary identity.
