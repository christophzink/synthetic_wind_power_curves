"""Run all turbine scenarios from turbine_scenarios.csv."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from wind_power_curves import PowerCurveSynthesisTool

SCENARIOS_CSV = Path(__file__).parent / "resources/turbine_scenarios.csv"
REFERENCE_FILE = Path(__file__).parent / "resources/Reference_powercurves_160_460w_m2.xlsx"
OUTPUT_DIR = Path(__file__).parent / "outputs/kennlinien"


DEFAULT_START_YEAR = 2030
DEFAULT_END_YEAR = 2050


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run synthetic power-curve generation for a year range from resources/turbine_scenarios.csv."
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=DEFAULT_START_YEAR,
        help=f"First year to include (default: {DEFAULT_START_YEAR}).",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=DEFAULT_END_YEAR,
        help=f"Last year to include (default: {DEFAULT_END_YEAR}).",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop immediately if one scenario fails instead of skipping failed scenarios.",
    )
    return parser.parse_args()


def find_out_of_range_scenarios(
    tool: PowerCurveSynthesisTool,
    scenarios: pd.DataFrame,
) -> tuple[pd.DataFrame, float, float]:
    _, reference_table, _, _ = tool.load_reference_table()
    reference_specific_powers = reference_table["P_spec_Wpm2"].astype(float)
    min_specific_power = float(reference_specific_powers.min())
    max_specific_power = float(reference_specific_powers.max())

    scenarios_with_specific_power = scenarios.copy()
    scenarios_with_specific_power["specific_power_wpm2_computed"] = scenarios_with_specific_power.apply(
        lambda row: tool.calculate_specific_power(
            rated_power_mw=float(row["rated_power_mw"]),
            rotor_diameter_m=float(row["rotor_diameter_m"]),
        ),
        axis=1,
    )

    out_of_range_scenarios = scenarios_with_specific_power[
        (scenarios_with_specific_power["specific_power_wpm2_computed"] < min_specific_power)
        | (scenarios_with_specific_power["specific_power_wpm2_computed"] > max_specific_power)
    ]
    return out_of_range_scenarios, min_specific_power, max_specific_power


def main() -> int:
    args = parse_args()
    if args.start_year > args.end_year:
        raise ValueError("--start-year must be smaller than or equal to --end-year.")

    scenarios = pd.read_csv(SCENARIOS_CSV)
    scenarios = scenarios[
        (scenarios["year"] >= args.start_year) & (scenarios["year"] <= args.end_year)
    ]

    if scenarios.empty:
        print(f"No scenarios found for years {args.start_year}-{args.end_year}.")
        return 0

    print(f"Running scenarios for years {args.start_year}-{args.end_year}...")

    tool = PowerCurveSynthesisTool(
        reference_file=REFERENCE_FILE,
        output_dir=OUTPUT_DIR,
    )

    out_of_range_scenarios, min_specific_power, max_specific_power = find_out_of_range_scenarios(tool, scenarios)
    if out_of_range_scenarios.empty:
        print(
            f"Pre-check: all scenarios are inside reference specific power range "
            f"{min_specific_power:.1f}-{max_specific_power:.1f} W/m2."
        )
    else:
        print(
            f"Pre-check: {len(out_of_range_scenarios)} scenario(s) outside reference specific power range "
            f"{min_specific_power:.1f}-{max_specific_power:.1f} W/m2:"
        )
        for _, row in out_of_range_scenarios.iterrows():
            print(
                f"  - {int(row['year'])} {row['category']} {row['wind_class']}: "
                f"{row['specific_power_wpm2_computed']:.1f} W/m2"
            )

        if args.fail_fast:
            print("Fail-fast enabled: stopping before generation.")
            return 1

    generated_count = 0
    skipped_count = 0

    for _, row in scenarios.iterrows():
        print(f"Running {row['year']} {row['wind_class']:4s}  "
              f"{row['rated_power_mw']} MW  ⌀{row['rotor_diameter_m']} m  "
              f"hub {row['hub_height_m']} m")
        tool.hub_height_m = float(row["hub_height_m"])
        try:
            result = tool.create_explicit_curve(
                rated_power_mw=float(row["rated_power_mw"]),
                rotor_diameter_m=float(row["rotor_diameter_m"]),
                year=int(row["year"]),
                category=str(row["category"]),
            )
        except ValueError as exc:
            if args.fail_fast:
                raise
            skipped_count += 1
            print(f"  -> skipped: {exc}")
            continue

        generated_count += 1
        print(f"  -> specific power: {result['specific_power_wpm2']:.1f} W/m²  "
              f"nearest ref: {result['nearest_reference_wpm2']:.0f} W/m²  "
              f"YAML: {result['yaml_file'].name}")

    print("\nAll scenarios done.")
    print(f"Generated: {generated_count}, skipped: {skipped_count}.")

    if generated_count == 0 and skipped_count > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
