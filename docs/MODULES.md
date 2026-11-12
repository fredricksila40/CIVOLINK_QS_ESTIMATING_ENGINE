# CIVOLINK Module Reference

Package-by-package API reference for `qs_engine` (and the `civolink` console
shim). Companion documents: [`../ARCHITECTURE.md`](../ARCHITECTURE.md) for
layering and data flows, [`INFRASTRUCTURE.md`](INFRASTRUCTURE.md) for
integrations, [`QS_ASSUMPTION_REGISTER.md`](QS_ASSUMPTION_REGISTER.md) for
which engineering inputs are verified.

**Conventions used throughout**

* `Numeric` = `Decimal | int | str`. **`float` raises `TypeError`.**
* Every quantity returns `decimal.Decimal` unless documented otherwise.
* "fail closed" = raises a typed error or returns `None`; never a silent
  zero, never an invented figure.
* Rounding happens at presentation only (`quantize`, `quantize_money`,
  `apply_ceiling`); intermediates stay exact.
* Overrides: trade engines accept an `*Override` dataclass — supplying it
  bypasses master-data resolution for that record, which is how unverified
  catalogue entries are driven from explicit caller input.

---

## 1. `qs_engine.core` — the kernel

Standard library + `Decimal` only. Nothing in `core` imports any other
`qs_engine` package.

### 1.1 `decimal_policy`

| Function | Behaviour |
| --- | --- |
| `to_decimal(value, name="value") -> Decimal` | Accepts `Decimal`/`int`/`str`; **`float` → `TypeError`**; malformed string → `ValidationError` |
| `quantize(value, places, rounding=ROUND_HALF_UP) -> Decimal` | Output-boundary rounding to `places` decimals |
| `quantize_money(value) -> Decimal` | 2dp, `ROUND_HALF_UP` |
| `apply_percentage(base, percent) -> Decimal` | Exact `(base × percent) / 100` |

### 1.2 `units`

| Function | Behaviour |
| --- | --- |
| `dimension_of(unit) -> str` | Dimension of a registered unit (`length`, `area`, `volume`, `mass`, `count`, `time`); unknown → `UnknownUnitError` |
| `convert(value, from_unit, to_unit) -> Decimal` | Exact factors, identity always allowed; cross-dimension → `IncompatibleUnitsError` |

Registry: `mm/cm/m`, `mm²/m²`, `mm³/m³/L`, `kg/tonne`,
`bag/piece/pair/set/sheet`, `hour/day`. Nothing else exists — unknown units
fail rather than pass through.

### 1.3 `validation`

```python
require_present(mapping, field)                     # missing → ValidationError
validate_dimension(value, name="dimension") -> Decimal   # > 0
validate_quantity(value,  name="quantity")  -> Decimal   # >= 0
validate_density(value,   name="density")   -> Decimal   # > 0
validate_rate(value,      name="rate")      -> Decimal   # >= 0
validate_percentage(value, name=..., ...)            # bounded, exact
require_master_key(records, key, domain)            # typed lookup errors
```

### 1.4 `rounding`

```python
ceiling_units(value) -> int            # CEILING of a discrete quantity; negatives rejected
apply_ceiling(calculated_quantity, unit) -> RoundingResult
RoundingResult.calculated_quantity     # exact engineered value
RoundingResult.ordering_quantity       # whole units to order (ceiling applied)
```

Ceiling applies **only** when asked and only makes sense for discrete units.

### 1.5 `wastage`

```python
apply_wastage(base_quantity, wastage_pct) -> WastageResult
# WastageResult: .base  .wastage  .total   (all Decimal, never pre-rounded)
```

### 1.6 `errors`

```
QSEngineError                     base — caught by the CLI (exit 3)
├── UnitError
│   ├── UnknownUnitError
│   └── IncompatibleUnitsError
└── ValidationError
    ├── MissingFieldError          NonPositiveDimensionError
    ├── NegativeQuantityError      NonPositiveDensityError
    ├── NegativeRateError          PercentageRangeError
    └── UnknownMasterDataDomainError / UnknownMasterDataKeyError
                                   UnverifiedMasterDataError
```

### 1.7 `assumptions`

`VerificationStatus`, `AssumptionRecord`, `validate_assumption(record)` —
the provenance type behind every engineering input.

---

## 2. `qs_engine.core.security` — sessions & credentials

Constants: `PIN_MIN_LEN = 6`, `PIN_MAX_LEN = 12`, `PIN_LOCKOUT_THRESHOLD = 5`,
`PIN_LOCKOUT_SECONDS = 300`, `PBKDF2_ITERATIONS = 100_000`,
`MASTER_KEY_PREFIX = "CVLK"` (`CVLK-XXXX-XXXX-XXXX`), `DEFAULT_ROLE =
UserRole.SITE_CLERK`.

Module functions:

```python
hash_pin(pin) -> (pin_hash_hex, salt_hex, iterations)
verify_pin(pin, pin_hash_hex, salt_hex, iterations=PBKDF2_ITERATIONS) -> bool
```

`SessionContext` (one per process/UI session; role + PIN state):

| Method | Notes |
| --- | --- |
| `set_operational_pin(pin)` | Tier-1 PIN creation/update (policy-checked) |
| `unlock_with_pin(pin) -> UserRole` | verifies and promotes the session |
| `verify_operational_pin(pin) -> bool` | constant-time compare; increments failure count |
| `load_master_recovery_key(lic_path=MASTER_ADMIN_LIC_PATH) -> bool` | scans the signed master-admin licence |
| `reset_pin_with_recovery(master_key, new_pin)` | **Tier 2 only** — rotate a forgotten PIN |
| `set_role(role)` / `role` / `is_admin()` / `is_super_admin()` | session state |
| `check_access(view) -> bool` | view policy: `admin_setup`, `global_policy_editor` = admin; `security_policy` = super-admin |
| `support_email` / `set_support_email(email)` | persisted in `data/user_config.json` |
| `get_admin_status() -> dict` | `role`, `is_admin`, `is_super_admin`, `failed_attempts`, `lockout_remaining_seconds`, `pin_configured`, `master_key_configured`, `support_email` — **raises while locked out** |

---

## 3. `qs_engine.master_data`

* `schemas.py` — record schemas + provenance rules
  (`verification_status ∈ {NEEDS_VERIFICATION, PROVISIONAL, VERIFIED}`,
  `VERIFIED` requires `source`).
* `repository.py` — `MasterDataRepository` loads the JSON tables with typed
  lookup errors (never `None` on a missing key).
* `models.py` — typed record wrappers.

Seed tables (`qs_engine/master_data/tables/`, read-only at runtime — 72
records total, 10 `VERIFIED`):

```
concrete_classes.json  coverages.json      labour.json      masonry_units.json
materials.json         mix_designs.json    plant.json       rate_templates.json
rebar_bars.json        soils.json          trucks.json
```

CLI: `python -m civolink master-data stats` (counts by status),
`master-data list --domain materials [--status VERIFIED] [--limit N]`.

---

## 4. `qs_engine.contracts`

`MasterRecord`, `Quantity`, `TakeoffResult`, `MaterialRequirement`,
`CostLine`, `BOQItem` — the typed interchange objects passed between the
kernel, trade engines, costing and the BOQ. Engines return these; nothing
returns an untyped float dict.

---

## 5. Trade engines

All engines share the pattern: **resolve master data (or accept an
`*Override`) → validate → exact arithmetic → typed results.**

### 5.1 `qs_engine.concrete`

```python
wet_concrete_volume(...) -> Decimal            # pour volume
dry_constituent_volume(wet_volume_m3, dry_factor) -> Decimal
split_constituents(...)                        # cement / sand / aggregate split
constituent_masses(...)                        # density-based kg
cement_bags(...)                               # 50 kg bags (discrete, ceil on request)
ConcreteMixOverride                            # explicit caller-supplied mix
results: ResolvedMix, ConstituentVolumes, ConstituentMasses, CementBags,
         WaterRequirement, ConcreteRequirement
```

### 5.2 `qs_engine.mixes` — BS EN 206 / BS 8500

`ConstituentCalculator` / `ConstituentResult`: design-mix constituents from
designation (e.g. `C25/30`), density and aggregate data.
This catalogue (`mix_designs.json`) is **`VERIFIED`**, so
`python -m civolink qs calculate mix --designation C25/30 --volume 10`
works out of the box.

### 5.3 `qs_engine.masonry`

```python
wall_areas(...) -> WallAreas                    # gross − openings
unit_takeoff(...) -> MasonryTakeoff             # blocks/bricks + mortar
gross_wall_volume(net_area_m2, thickness_mm)
net_unit_volume(...)
wet_mortar_volume(gross_wall_volume_m3, mortar_ratio...)
MasonryUnitOverride
results: ResolvedMasonryUnit, WallAreas, MasonryTakeoff, MortarVolumes,
         MortarConstituents, MasonryRequirement
```

### 5.4 `qs_engine.earthworks`

```python
clearance_area(length, width, unit="m") -> Quantity
topsoil_strip_volume(area_m2, strip_depth, ...)
excavation_volume(length, width, depth, ...)
swell_volume(bank_volume_m3, swell_factor) -> Decimal
loose_for_compacted_target(compacted_m3, ...)
SoilOverride   |   results: ResolvedSoil, EarthworksBalance
```

### 5.5 `qs_engine.formwork`

```python
slab_soffit_area(length, width, unit="m")       slab_edge_area(length, width, depth)
beam_formwork_area(length, width, depth)        column_formwork_area(length, width, height)
footing_formwork_area(length, width, depth)     wall_formwork_area(length, height, faces=2)
results: FormworkDeduction, FormworkAreas, BoardingSchedule, PropSchedule,
         ReleaseAgent
```

### 5.6 `qs_engine.reinforcement`

```python
nominal_bar_mass(diameter_mm, ...)              # kg/m from bar table
resolve_rebar_bar(key, override=None)
calculate_bar_line(line: BarLineInput, resolved) -> BarLineResult
calculate_rebar_schedule(...) -> RebarSchedule  # laps, wastage, total tonnage
RebarBarOverride
```

### 5.7 `qs_engine.finishes`

```python
takeoff.py: normalize_openings(openings, unit="m")
            plaster_takeoff(...)  screed_takeoff(...)  tile_takeoff(...)  paint_takeoff(...)
resolution.py: resolve_mortar_materials / resolve_paint_materials /
               resolve_tile_consumables (+ the matching *Override types)
results: PlasterTakeoff, ScreedTakeoff, TileTakeoff, PaintTakeoff,
         UnresolvedRequirement
```

### 5.8 `qs_engine.labour` / `plant` / `logistics`

```python
labour:  gang_cost_per_rate_unit(...)  labour_duration_days(work_quantity, ...)
         calculate_labour_requirement(...) -> LabourRequirement   (+ LabourTradeOverride)
plant:   plant_duration(work_quantity, ...)  calculate_plant_requirement(...) -> PlantRequirement
logistics: bin_volume(length, width, depth)  load_tonnage(volume, density)
           limiting_load(bin_volume_m3, payload_tonnes) -> LimitingLoad
           cycle_time_minutes(distance_km, speed_loaded_kmh, ...)
           trips_per_day(available_minutes, cycle_minutes, ...)
           -> HaulagePlan / HaulageCosts   (+ TruckOverride)
```

---

## 6. `qs_engine.rates` — unit-rate build-up

Component builders (each returns a `RateComponent`, exact Decimal):

```python
material_component(...)            labour_component_from_requirement(...)
labour_component_direct(...)       plant_component_from_requirement(...)
logistics_component(...)           subcontract_component(...)
other_component(*, amount_per_unit, label...)
composite_rate(components, ...) -> CostLine   # ordered markups:
   material + labour + plant + logistics + subcontract + other
   → overheads% → profit% → contingency%      (each step exact, 2dp money at output)
get_rate_template(template_key, repository)   template_is_priced(template) -> bool
```

`rate_templates.json` drives the templates; an unpriced template keeps its
total `None` rather than guessing a figure.

---

## 7. `qs_engine.boq`

```python
compile_boq(boq: Boq, ...) -> CompiledBoq
```

* `measurement.py` — measurement/rounding rules applied to items.
* `models.py` — `BOQItem`, `CompiledBoq` (sections, totals,
  per-material aggregation).
* Unresolved materials are aggregated as `UNRESOLVED`; any affected total is
  `None` and renders as `—`.

Reconciliation pulls from a compiled BOQ via
`boq_material_quantities(compiled_boq)` and `boq_material_rates(compiled_boq)`
(see §9).

---

## 8. `qs_engine.valuation` — IPC

```python
compute_ipc(contract_sum, retention_rate_pct, retention_limit, ...) -> IPCValuation
class IPCCalculator     # line-by-line certification
class IPCLine           # previous / current / to-date certified amounts
exporter.export_ipc(...)  # Excel/Word/PDF sink
```

All money exact Decimal, quantized 2dp only at the output boundary;
retention and VAT applied in the documented order.

---

## 9. Store domain: `reconciliation` + `inventory`

### 9.1 Ingestion — `reconciliation.importer`

```python
import_store_log(path, resolver=None, policy=None)
    -> (List[StockTransaction], List[str])     # (transactions, warnings)
```

Reads `.xlsx` (openpyxl, via `adapters/excel/store_log.py`) or `.csv`,
folds/matches headers, and resolves each material reference through
`resolve_reference(reference, resolver=None, policy=...) -> (key, name, …)`.

**Invariant:** *every* data row becomes a transaction — rows whose reference
does not resolve are kept with `resolved_key=None` and named in `warnings`.
An unreadable file / missing header raises `ValidationError`.
`transaction_totals(transactions) -> dict` sums quantities per transaction
type.

```python
@dataclass(frozen=True)
class StockTransaction:
    date: str; transaction_type: str; material_ref: str
    quantity: Decimal            # to_decimal()ed, must be >= 0
    unit: str = ""; document_ref: str = ""
    resolved_key: Optional[str] = None; resolved_name: str = ""
```

Transaction types: `RECEIPT`, `ISSUE`, `WASTAGE_DISPOSAL`, `STOCK_COUNT`
(anything else is retained and flagged as unknown — never silently mapped).

### 9.2 Ledger — `qs_engine.inventory`

```python
from qs_engine.inventory import build_ledger, import_store_log, \
    resolve_reference, transaction_totals, StockTransaction, \
    RECEIPT, ISSUE, WASTAGE_DISPOSAL, STOCK_COUNT

build_ledger(transactions) -> InventoryLedger
InventoryLedger.rows -> Tuple[MaterialLedgerRow, ...]   # sorted by material_key
InventoryLedger.unresolved -> Tuple[str, ...]            # sorted site refs
InventoryLedger.unknown_types -> Tuple[str, ...]         # never move a balance
InventoryLedger.total_transactions -> int
```

`MaterialLedgerRow`: `material_key`, `receipts`, `issues`, `disposals`,
`balance`, `units`, `last_stock_count`, `transaction_count`.

Ledger rules (pinned by `tests/test_inventory_domain.py`):

* `balance = receipts − issues − disposals`; a `STOCK_COUNT` is a **level**,
  it never enters the balance.
* `last_stock_count` is `None` when no count exists (never invented); with
  several counts, the **latest date** wins.
* Unresolved lines are reported, not ledgered; unknown transaction types are
  reported and do not move the balance.

The façade re-exports the *same objects* as `qs_engine.reconciliation`
(identity asserted in tests) — it organises the domain, it does not copy it.

### 9.3 Reconciliation maths — `reconciliation.calculator`

```python
theoretical_allowance(net_qty, wastage_pct) -> Decimal
    # net_qty × (1 + wastage_pct/100), exact
variance_pct(variance_qty, theoretical_qty) -> Optional[Decimal]
    # None when theoretical_qty == 0 (no invented percentage)
classify_status(variance_pct, variance_qty, ...) -> status
    # NORMAL | WARNING (|variance| > warning_threshold_pct=5%)
    #       | CRITICAL_OVERRUN (> 5% × critical_multiplier=2)
boq_material_quantities(compiled_boq) -> Dict[str, Decimal]
boq_material_rates(compiled_boq)      -> Dict[str, Decimal]

reconcile(compiled_boq, transactions, resolver=None,
          unit_rates: Optional[Mapping[str, object]] = None,
          warning_threshold_pct=5, critical_multiplier=2) -> StoreReconciliationSummary
```

`unit_rates` maps material key → rate; when omitted the BOQ's effective rate
is used. **Monetary totals are `None` unless every tracked material has a
rate** — a budget value is only stated when it can be stated completely.

Models (`reconciliation.models`):

```python
MaterialVarianceRow:   material_key, code, name, unit, theoretical_qty,
                       actual_issued, store_balance, variance_qty,
                       variance_pct (Optional), variance_value (Optional),
                       unit_rate (Optional), status, wastage_pct, unresolved
StoreReconciliationSummary: rows, unresolved, total_materials_tracked,
                       theoretical_budget_value, actual_issued_value,
                       overall_variance_value, warning_threshold_pct,
                       critical_multiplier, transactions
```

Export: `reconciliation.exporter.export_variance_report(path, summary, ...)`
→ Excel workbook via `adapters/excel/variance_report.py`.

---

## 10. `qs_engine.licensing`

```python
class LicensingService:
    snapshot() -> LicenseInfo
    activate(key, ...) -> LicenseInfo
    refresh() -> LicenseInfo
    deactivate() -> LicenseInfo
```

`models.py` (licence payload), `storage.py` (file storage under
`%APPDATA%\CIVOLINK\licensing\`), `provider.py` (Keygen provider — real
HTTP integration, optional). Licences are Ed25519-signed; see
[`LICENSING.md`](LICENSING.md) and
[`LICENSING_MIGRATION.md`](LICENSING_MIGRATION.md).

---

## 11. `qs_engine.persistence`

| Module | API |
| --- | --- |
| `project_file.py` | `encode(state) -> bytes`, `decode(payload) -> SessionState`, save/load `.clk` — **zlib-compressed JSON** with decompression-bomb guards (bounded `decompressobj`) |
| `rate_library.py` | SQLite rate library on `data/rate_library.db`; CRUD rows surfaced by `GET/POST /api/v1/library/rates` |

---

## 12. Presentation sinks

* `qs_engine.adapters.excel` — **the only `openpyxl` zone**: store-log
  reader, variance report, BOQ/rate/valuation workbooks.
* `qs_engine.adapters.document` — Word builders (`python-docx`, lazy).
* `qs_engine.export` — PDF (reportlab): BOQ and IPC.
* `scripts/quotation_word.py`, `scripts/invoice_word.py` — standalone Word
  generators outside the engine import boundary.

All sinks take finished result objects and write bytes; none recompute.

---

## 13. `qs_engine.web` — REST facade

```
GET  /health
POST /api/v1/takeoff/concrete      POST /api/v1/takeoff/rebar
POST /api/v1/rate/build            POST /api/v1/boq/compile
POST /api/v1/reconcile             POST /api/v1/valuation/ipc
POST /api/v1/export/pdf/boq        POST /api/v1/export/pdf/ipc
POST /api/v1/project/save          POST /api/v1/project/load
GET  /api/v1/library/rates         POST /api/v1/library/rates
```

* Auth: `Authorization: Bearer <token>` (`hmac.compare_digest`), token from
  `CIVOLINK_API_TOKEN` or per-process random; printed by the launcher.
* Bind: `127.0.0.1`; CORS origins empty; body cap 16 MiB (413).
* Typed pydantic response models (`ConcreteResponse`, `ReconcileResponse`, …).

Run: `python -m qs_engine --server [--api-host H --api-port P]`.

---

## 14. `qs_engine.cli` — unified command reference

Dispatcher: `qs_engine/cli/main.py` (`build_parser()`, `main(argv)`).
Groups: `dashboard.py`, `commands/{master_data,qs,reconcile,security}.py`,
`exit_codes.py`.

| Command | Options | Exit |
| --- | --- | --- |
| `python -m civolink` / `dashboard` | — (read-only health summary) | 0 |
| `master-data stats` | — | 0 |
| `master-data list` | `--domain`, `--status`, `--limit` | 0 |
| `qs calculate mix` | `--designation`, `--volume` | 0 / 3 |
| `qs calculate concrete` | `--length --width --thickness --class` + repeatable `--override FIELD=VALUE` | 0 / 3 (unverified record without complete overrides → 3) |
| `qs calculate masonry` | `--length --height --unit-key`, `--opening W,H` + `--override` | 0 / 3 |
| `reconcile stock` | `--file PATH`, `--strict` | 0 / 3 / **4** in strict with findings |
| `security status` | — (role, lockout, PIN policy) | 0 |
| `security verify-pin` | `--pin` \| `CIVOLINK_PIN` \| hidden prompt | 0 ok · 1 rejected/locked · 3 not configured |
| `-V` / `--version` | — | 0 |

Exit codes (`cli/exit_codes.py`): `EXIT_OK=0`, `EXIT_FAILED=1`,
`EXIT_USAGE=2`, `EXIT_ERROR=3`, `EXIT_UNRESOLVED=4`.

Compatibility contracts (kept green by tests):

* `from qs_engine.cli import _aggregate_verification, main, build_parser` —
  plus the re-exported constants `EXIT_*`.
* `qs_engine.main.run_cli()` → `cli.main([])` → dashboard, exit 0.
* `python -m qs_engine.cli`, `python -m civolink`, `python -m qs_engine --cli`
  are the same program.

---

## 15. `qs_engine.ui` — desktop shell

| Layer | Module | Rule |
| --- | --- | --- |
| Views | `views.py`, `widgets.py` | only place `tkinter` may appear |
| View models | `viewmodels.py` (`KV`, `ConcreteView`, `BoqView`, `ExportView`, …) | toolkit-free, testable |
| Controllers | `controllers.py` | toolkit-free; call engines only |
| Session | `session.py` | `SessionContext` wiring + `.clk` archive (`save_archive`, `_archive_payload`) |

The UI is a shell over the same engine functions the CLI and API call — no
UI-side calculation.

---

## 16. Finding things quickly

| You want… | Go to |
| --- | --- |
| Decimal rules | `qs_engine/core/decimal_policy.py` |
| A unit conversion | `qs_engine/core/units.py` |
| The store ledger | `qs_engine/inventory/ledger.py` |
| Variance maths | `qs_engine/reconciliation/calculator.py` |
| PIN/lockout policy | `qs_engine/core/security.py` |
| CLI subcommand | `qs_engine/cli/commands/*.py` |
| REST endpoint | `qs_engine/web/api.py` |
| Which inputs are verified | [`QS_ASSUMPTION_REGISTER.md`](QS_ASSUMPTION_REGISTER.md) |
