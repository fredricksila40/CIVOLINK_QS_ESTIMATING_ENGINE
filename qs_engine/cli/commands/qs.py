"""``qs`` command group: headless take-off calculations.

Runs the real trade engines against the shipped master-data tables —
no UI, no floats, no invented figures. Unverified records fail closed
with the list of missing fields (exit code 3); supply the numerics
yourself with ``--override FIELD=VALUE`` when the catalogue entry is
still ``NEEDS_VERIFICATION``.
"""

from __future__ import annotations

import argparse
from decimal import Decimal
from typing import List, Tuple

from ...concrete.engine import MIX_FIELDS, ConcreteMixOverride
from ...concrete.engine import calculate_concrete_requirement
from ...core.decimal_policy import to_decimal
from ...masonry.engine import MASONRY_FIELDS, MasonryUnitOverride
from ...masonry.engine import calculate_masonry_requirement
from ...master_data.repository import MasterDataRepository
from ...mixes.calculator import ConstituentCalculator
from ..exit_codes import EXIT_OK

_Opening = Tuple[Decimal, Decimal]
_Override = Tuple[str, Decimal]


def _opening(value: str) -> _Opening:
    """Parse one ``WIDTH,HEIGHT`` opening pair (wall units)."""
    parts = [part.strip() for part in value.split(",")]
    if len(parts) != 2 or not all(parts):
        raise argparse.ArgumentTypeError(
            f"opening must be WIDTH,HEIGHT (e.g. 1.2,0.9); got {value!r}")
    try:
        return (to_decimal(parts[0], "opening width"),
                to_decimal(parts[1], "opening height"))
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _override_for(fields: Tuple[str, ...]):
    """Build an argparse type that validates ``FIELD=VALUE`` against fields."""

    def parse(value: str) -> _Override:
        name, separator, raw = value.partition("=")
        name = name.strip()
        if not separator or not name:
            raise argparse.ArgumentTypeError(
                f"override must be FIELD=VALUE; got {value!r}")
        if name not in fields:
            raise argparse.ArgumentTypeError(
                f"unknown override field {name!r}; allowed: "
                f"{', '.join(fields)}")
        try:
            return name, to_decimal(raw.strip(), name)
        except (TypeError, ValueError) as exc:
            raise argparse.ArgumentTypeError(str(exc)) from None

    return parse


def _overrides(pairs, cls):
    """Turn parsed ``FIELD=VALUE`` pairs into a complete-or-nothing model."""
    if not pairs:
        return None
    return cls(**dict(pairs))


def _print_kv(pairs: List[Tuple[str, object]], indent: str = "  ") -> None:
    width = max((len(label) for label, _ in pairs), default=0)
    for label, value in pairs:
        print(f"{indent}{label:<{width}}  {value}")


def run_concrete(args) -> int:
    """Concrete pipeline: wet volume -> split -> masses -> bags -> water."""
    requirement = calculate_concrete_requirement(
        length=args.length, width=args.width, thickness=args.thickness,
        unit=args.unit, class_key=args.class_key,
        repository=MasterDataRepository(),
        overrides=_overrides(args.override, ConcreteMixOverride),
        element=args.element)
    mix = requirement.resolved_mix
    print(f"Concrete requirement — {requirement.element or args.class_key}")
    _print_kv([
        ("wet volume", f"{requirement.wet_volume.value} m3"),
        ("dry volume", f"{requirement.constituents.dry_volume_m3} m3"),
        ("cement volume", f"{requirement.constituents.cement_m3} m3"),
        ("sand volume", f"{requirement.constituents.sand_m3} m3"),
        ("aggregate volume", f"{requirement.constituents.aggregate_m3} m3"),
        ("cement mass", f"{requirement.masses.cement_kg} kg"),
        ("sand mass", f"{requirement.masses.sand_kg} kg"),
        ("aggregate mass", f"{requirement.masses.aggregate_kg} kg"),
        ("bags (calculated)", requirement.bags.calculated_bags),
        ("bags (ordering)", requirement.bags.ordering_bags),
        ("bag mass", f"{requirement.bags.bag_mass_kg} kg"),
        ("mixing water", f"{requirement.water.water_litres} L"),
        ("mix source", f"{mix.class_key} (table {mix.master_version or '-'}"
                       f"{', overrides' if mix.overrides_used else ''})"),
        ("overridden fields", ", ".join(mix.overridden_fields) or "-"),
    ])
    return EXIT_OK


def run_masonry(args) -> int:
    """Masonry pipeline: net area -> units -> mortar split -> bags."""
    openings: List[_Opening] = list(args.opening or ())
    requirement = calculate_masonry_requirement(
        wall_length=args.length, wall_height=args.height, unit=args.unit,
        openings=openings, unit_key=args.unit_key,
        repository=MasterDataRepository(),
        overrides=_overrides(args.override, MasonryUnitOverride),
        element=args.element)
    wall = requirement.wall
    takeoff = requirement.takeoff
    mortar = requirement.mortar_volumes
    print(f"Masonry requirement — {requirement.element or args.unit_key}")
    _print_kv([
        ("gross wall area", f"{wall.gross_m2} m2"),
        ("openings deducted", f"{wall.openings_m2} m2"),
        ("net wall area", f"{wall.net_m2} m2"),
        ("unit face area", f"{takeoff.unit_face_area_m2} m2"),
        ("units (exact)", takeoff.units_exact),
        ("units (with waste)", takeoff.units_with_waste),
        ("units (ordering)", takeoff.units_order),
        ("gross wall volume", f"{mortar.gross_wall_volume_m3} m3"),
        ("net unit volume", f"{mortar.net_unit_volume_m3} m3"),
        ("wet mortar", f"{mortar.wet_mortar_m3} m3"),
        ("dry mortar", f"{mortar.dry_mortar_m3} m3"),
        ("cement (mortar)", f"{mortar.cement_m3} m3"),
        ("sand (mortar)", f"{mortar.sand_m3} m3"),
        ("cement mass", f"{requirement.mortar_constituents.cement_kg} kg"),
        ("sand mass", f"{requirement.mortar_constituents.sand_kg} kg"),
        ("bags (calculated)", requirement.bags.calculated_bags),
        ("bags (ordering)", requirement.bags.ordering_bags),
        ("unit source", requirement.resolved_unit.unit_key),
        ("overridden fields",
         ", ".join(requirement.resolved_unit.overridden_fields) or "-"),
    ])
    return EXIT_OK


def run_mix(args) -> int:
    """BS EN 206 / BS 8500 mix-design constituents for one net volume."""
    result = ConstituentCalculator(MasterDataRepository()).compute(
        args.designation, to_decimal(args.volume, "volume"),
        to_decimal(args.wastage, "wastage"))
    print(f"Mix design constituents — {result.designation} "
          f"({result.bs_8500_designation})")
    _print_kv([
        ("net volume", f"{result.net_volume} m3"),
        ("gross volume (with wastage)", f"{result.gross_volume} m3"),
        ("cement mass", f"{result.cement_mass} kg"),
        ("cement bags (50 kg)", result.cement_bags),
        ("water", f"{result.water_liters} L"),
        ("combined aggregate", f"{result.aggregate_mass} kg"),
        ("sand (fine aggregate)", f"{result.sand_mass} kg "
                                  f"({result.sand_volume} m3)"),
        ("coarse aggregate", f"{result.coarse_agg_mass} kg "
                             f"({result.coarse_agg_volume} m3)"),
        ("cement code", result.cement_code),
        ("fine aggregate code", result.fine_agg_code),
        ("coarse aggregate code", result.coarse_agg_code),
    ])
    return EXIT_OK


def register(subparsers) -> None:
    """Attach the ``qs`` group to the top-level parser."""
    group = subparsers.add_parser(
        "qs", help="quantity take-off calculations")
    calculations = group.add_subparsers(dest="calculation",
                                        metavar="<calculation>", required=True)

    calculate = calculations.add_parser(
        "calculate", help="run one trade engine")
    engines = calculate.add_subparsers(dest="engine", metavar="<engine>",
                                       required=True)

    concrete = engines.add_parser(
        "concrete", help="concrete mix requirement for one pour")
    concrete.add_argument("--length", required=True, help="element length")
    concrete.add_argument("--width", required=True, help="element width")
    concrete.add_argument("--thickness", required=True,
                          help="element thickness/slab depth")
    concrete.add_argument("--unit", default="m",
                          help="dimension unit (default: m)")
    concrete.add_argument("--class", dest="class_key", required=True,
                          metavar="KEY",
                          help="concrete class key, e.g. class_c25")
    concrete.add_argument("--element", default="",
                          help="element label for the report")
    concrete.add_argument(
        "--override", type=_override_for(MIX_FIELDS), action="append",
        metavar="FIELD=VALUE", default=None,
        help="explicit mix numeric (repeatable); required when the class "
             "record is unverified. fields: " + ", ".join(MIX_FIELDS))
    concrete.set_defaults(func=run_concrete)

    masonry = engines.add_parser(
        "masonry", help="masonry wall requirement for one wall")
    masonry.add_argument("--length", required=True, help="wall length")
    masonry.add_argument("--height", required=True, help="wall height")
    masonry.add_argument("--unit", default="m",
                         help="wall dimension unit (default: m)")
    masonry.add_argument("--unit-key", required=True, metavar="KEY",
                         help="masonry unit key, e.g. concrete_block_200mm")
    masonry.add_argument("--opening", type=_opening, action="append",
                         metavar="W,H",
                         help="opening to deduct (repeatable), wall units")
    masonry.add_argument("--element", default="",
                         help="element label for the report")
    masonry.add_argument(
        "--override", type=_override_for(MASONRY_FIELDS), action="append",
        metavar="FIELD=VALUE", default=None,
        help="explicit unit numeric (repeatable); required when the unit "
             "record is unverified. fields: " + ", ".join(MASONRY_FIELDS))
    masonry.set_defaults(func=run_masonry)

    mix = engines.add_parser(
        "mix", help="BS EN 206 / BS 8500 mix-design constituents")
    mix.add_argument("--designation", required=True, metavar="CLASS",
                     help="mix designation, e.g. C25/30 or M4 "
                          "(all shipped mix designs are VERIFIED)")
    mix.add_argument("--volume", required=True, metavar="M3",
                     help="target net volume in m3")
    mix.add_argument("--wastage", default="0.05", metavar="FRAC",
                     help="wastage fraction applied to net volume "
                          "(default: 0.05 = 5 percent)")
    mix.set_defaults(func=run_mix)
