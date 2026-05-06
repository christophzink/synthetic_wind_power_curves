from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
import yaml


DEFAULT_CONFIG_FILE = "config.yml"

# Defaults used when keys are missing in config.yml.
CONFIG_DEFAULTS: dict[str, Any] = {
    "reference_file": "resources/Reference_powercurves_160_460w_m2.xlsx",
    "reference_sheet_name": None,
    "output_dir": "outputs/kennlinien",
    "output_filename": None,
    "hub_height_m": 155.0,
    "save_excel": True,
    "specific_power_wpm2": None,
    "rated_power_mw": 5.0,
    "rotor_diameter_m": 120.0,
}


class PowerCurveSynthesisTool:
    def __init__(
        self,
        reference_file: Optional[Path | str] = None,
        reference_sheet_name: Optional[str] = None,
        output_dir: Optional[Path | str] = None,
        hub_height_m: Optional[float] = None,
    ) -> None:
        self.script_file = Path(__file__).resolve()
        self.pipeline_dir = self.script_file.parent

        self.reference_file = self.pipeline_dir / "resources/Reference_powercurves_160_460w_m2.xlsx" if reference_file is None else Path(reference_file)
        if not self.reference_file.is_absolute():
            self.reference_file = (self.pipeline_dir / self.reference_file).resolve()

        self.reference_sheet_name = reference_sheet_name
        self.output_dir = self.pipeline_dir / "outputs" / "kennlinien" if output_dir is None else Path(output_dir)
        if not self.output_dir.is_absolute():
            self.output_dir = (self.pipeline_dir / self.output_dir).resolve()

        self.hub_height_m = None if hub_height_m is None else float(hub_height_m)
        self.output_wind_speed_min = 0.0
        self.output_wind_speed_max = 30.0
        self.output_wind_speed_step = 0.5

    @property
    def output_wind_speeds(self) -> np.ndarray:
        return np.arange(
            self.output_wind_speed_min,
            self.output_wind_speed_max + self.output_wind_speed_step,
            self.output_wind_speed_step,
        )

    def ensure_directories(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def calculate_specific_power(self, rated_power_mw: float, rotor_diameter_m: float) -> float:
        rotor_radius_m = rotor_diameter_m / 2.0
        rotor_area_m2 = math.pi * rotor_radius_m**2
        return (rated_power_mw * 1e6) / rotor_area_m2

    def calculate_rotor_diameter(self, rated_power_mw: float, specific_power_wpm2: float) -> float:
        rotor_area_m2 = (rated_power_mw * 1e6) / specific_power_wpm2
        rotor_radius_m = math.sqrt(rotor_area_m2 / math.pi)
        return rotor_radius_m * 2.0

    def calculate_rated_power(self, specific_power_wpm2: float, rotor_diameter_m: float) -> float:
        rotor_radius_m = rotor_diameter_m / 2.0
        rotor_area_m2 = math.pi * rotor_radius_m**2
        return (specific_power_wpm2 * rotor_area_m2) / 1e6

    def format_name_number(self, value: float, digits: int = 3) -> str:
        formatted = f"{float(value):.{digits}f}".rstrip("0").rstrip(".")
        return (formatted if formatted else "0").replace(".", "p")

    def build_output_stem(self, specific_power_wpm2: float) -> str:
        return f"zink_et_al_{specific_power_wpm2:.0f}_w_m2"

    def build_yaml_curve_name(self, specs: dict[str, Any]) -> str:
        year = specs.get("year")
        category = specs.get("category")
        prefix = f"{year}_{category}_" if year is not None and category is not None else ""

        if specs["rated_power_mw"] is None:
            specific_power_token = self.format_name_number(specs["specific_power_wpm2"], digits=0)
            return f"synthetic_powercurve_{prefix}{specific_power_token}_w_m2_norm_zink"

        rated_power_token = self.format_name_number(specs["rated_power_mw"], digits=3)
        return f"synthetic_powercurve_{prefix}{rated_power_token}_mw_zink"

    def build_yaml_output_filename(self, result: dict[str, Any]) -> Path:
        specs = self.resolve_turbine_specs(result)
        return self.output_dir / f"{self.build_yaml_curve_name(specs)}.yaml"

    def format_yaml_scalar(self, value: Any, digits: int = 3) -> str:
        if value is None:
            return "null"
        if isinstance(value, (int, np.integer)):
            return str(int(value))
        if isinstance(value, (float, np.floating)):
            formatted = f"{float(value):.{digits}f}".rstrip("0").rstrip(".")
            return formatted if formatted else "0"
        text = str(value).replace('"', '\\"')
        return f'"{text}"'

    def format_yaml_float_fixed(self, value: Optional[float], digits: int = 1) -> str:
        if value is None:
            return "null"
        return f"{float(value):.{digits}f}"

    def build_sorted_reference_power_columns(self, table: pd.DataFrame) -> list[str]:
        power_columns = []
        wind_speeds = []
        for column in table.columns:
            if not str(column).startswith("P_norm_v"):
                continue
            try:
                wind_speed = float(str(column).replace("P_norm_v", ""))
            except ValueError:
                continue
            power_columns.append(str(column))
            wind_speeds.append(wind_speed)

        sorted_indices = np.argsort(wind_speeds)
        return [power_columns[index] for index in sorted_indices]

    def normalize_reference_table(self, table: pd.DataFrame) -> pd.DataFrame:
        normalized_table = table.copy()
        if "P_spec_Wpm2" not in normalized_table.columns:
            if "P_spec_target" in normalized_table.columns:
                normalized_table["P_spec_Wpm2"] = normalized_table["P_spec_target"]
            elif "P_spec_actual" in normalized_table.columns:
                normalized_table["P_spec_Wpm2"] = normalized_table["P_spec_actual"]
        return normalized_table

    def has_valid_reference_structure(self, table: pd.DataFrame) -> bool:
        normalized_table = self.normalize_reference_table(table)
        return "P_spec_Wpm2" in normalized_table.columns and bool(self.build_sorted_reference_power_columns(normalized_table))

    def choose_reference_sheet(self, workbook_path: Path) -> str:
        workbook = pd.ExcelFile(workbook_path, engine="openpyxl")
        candidate_tables: list[tuple[str, pd.DataFrame]] = []
        for sheet_name in workbook.sheet_names:
            try:
                sheet_table = pd.read_excel(workbook_path, sheet_name=sheet_name, engine="openpyxl")
            except Exception:
                continue
            if not self.has_valid_reference_structure(sheet_table):
                continue
            candidate_tables.append((sheet_name, sheet_table))

        if not candidate_tables:
            raise ValueError(f"No valid reference matrix found in workbook: {workbook_path}")

        preferred_names = [
            name
            for name, table in candidate_tables
            if "Cutoff_Speed_ms" in table.columns and ("cutoff" in name.lower() or "bereinigt" in name.lower() or "referenzmatrix" in name.lower())
        ]
        if preferred_names:
            return preferred_names[0]

        cutoff_names = [name for name, table in candidate_tables if "Cutoff_Speed_ms" in table.columns]
        if cutoff_names:
            return cutoff_names[0]

        preferred_matrix_names = [
            name for name, _ in candidate_tables if "bereinigt" in name.lower() or "referenzmatrix" in name.lower()
        ]
        if preferred_matrix_names:
            return preferred_matrix_names[0]

        return candidate_tables[0][0]

    def load_reference_table(self, reference_file: Optional[Path | str] = None):
        file_path = self.reference_file if reference_file is None else Path(reference_file)
        if not file_path.is_absolute():
            file_path = (self.pipeline_dir / file_path).resolve()
        if not file_path.exists():
            raise FileNotFoundError(f"Reference file not found: {file_path}")

        if file_path.suffix.lower() == ".csv":
            table = pd.read_csv(file_path, sep=";")
        else:
            sheet_name = self.reference_sheet_name or self.choose_reference_sheet(file_path)
            table = pd.read_excel(file_path, sheet_name=sheet_name, engine="openpyxl")

        table = self.normalize_reference_table(table)

        power_columns = self.build_sorted_reference_power_columns(table)
        wind_speeds = [float(column.replace("P_norm_v", "")) for column in power_columns]

        if "P_spec_Wpm2" not in table.columns or not power_columns:
            raise ValueError(f"Reference file is incomplete: {file_path}")
        if "Cutoff_Speed_ms" not in table.columns:
            raise ValueError(
                f"Reference file does not contain cutoff speeds: {file_path}. Use the current workbook with reference matrix and cutoff data."
            )

        return file_path, table, power_columns, wind_speeds

    def fit_curve_from_nearest_reference(self, specific_power_wpm2: float) -> dict[str, Any]:
        reference_file_path, reference_table, power_columns, reference_wind_speeds = self.load_reference_table()

        available_specific_powers = reference_table["P_spec_Wpm2"].astype(float).to_numpy()
        minimum_specific_power = float(available_specific_powers.min())
        maximum_specific_power = float(available_specific_powers.max())

        if specific_power_wpm2 < minimum_specific_power:
            raise ValueError(
                f"Specific power is too low: {specific_power_wpm2:.1f} W/m2 (min. {minimum_specific_power:.1f} W/m2)"
            )
        if specific_power_wpm2 > maximum_specific_power:
            raise ValueError(
                f"Specific power is too high: {specific_power_wpm2:.1f} W/m2 (max. {maximum_specific_power:.1f} W/m2)"
            )

        distances = np.abs(available_specific_powers - specific_power_wpm2)
        nearest_index = int(np.argmin(distances))
        nearest_row = reference_table.iloc[nearest_index]
        nearest_specific_power = float(available_specific_powers[nearest_index])

        scale_factor = (specific_power_wpm2 / nearest_specific_power) ** (1.0 / 3.0)
        scaled_output_wind_speeds = self.output_wind_speeds / scale_factor
        nearest_reference_curve = np.array([nearest_row[column] for column in power_columns], dtype=float)

        reference_specific_powers = reference_table["P_spec_Wpm2"].astype(float).to_numpy()
        reference_cutoff_speeds = reference_table["Cutoff_Speed_ms"].astype(float).to_numpy()
        cutoff_speed = float(np.interp(specific_power_wpm2, reference_specific_powers, reference_cutoff_speeds))

        output_curve = []
        reached_rated_plateau = False
        highest_ramp_power = 0.0
        for wind_speed, scaled_wind_speed in zip(self.output_wind_speeds, scaled_output_wind_speeds):
            if wind_speed == 0.0:
                output_power = 0.0
            elif wind_speed > cutoff_speed:
                output_power = 0.0
                reached_rated_plateau = False
            elif reached_rated_plateau:
                output_power = 1.0
            elif scaled_wind_speed <= reference_wind_speeds[0]:
                output_power = 0.0 if scaled_wind_speed < 3.0 else nearest_reference_curve[0]
            elif scaled_wind_speed >= reference_wind_speeds[-1]:
                output_power = 1.0
            else:
                output_power = float(np.interp(scaled_wind_speed, reference_wind_speeds, nearest_reference_curve))

            clipped_output_power = max(0.0, min(1.0, output_power))
            if 0.0 < wind_speed <= cutoff_speed and not reached_rated_plateau:
                clipped_output_power = max(clipped_output_power, highest_ramp_power)
                highest_ramp_power = clipped_output_power

            if wind_speed <= cutoff_speed and clipped_output_power >= 1.0:
                clipped_output_power = 1.0
                highest_ramp_power = 1.0
                reached_rated_plateau = True

            output_curve.append(clipped_output_power)

        return {
            "specific_power_wpm2": specific_power_wpm2,
            "nearest_reference_wpm2": nearest_specific_power,
            "scale_factor": scale_factor,
            "cutoff_speed_ms": cutoff_speed,
            "wind_speeds": self.output_wind_speeds,
            "power_curve": np.array(output_curve),
            "reference_file": reference_file_path,
        }

    def resolve_turbine_specs(self, result: dict[str, Any]) -> dict[str, Any]:
        specific_power_wpm2 = float(result["specific_power_wpm2"])
        rated_power_mw = result.get("rated_power_mw")
        rotor_diameter_m = result.get("rotor_diameter_m")

        if rated_power_mw is not None and rotor_diameter_m is None:
            rotor_diameter_m = self.calculate_rotor_diameter(float(rated_power_mw), specific_power_wpm2)
        elif rotor_diameter_m is not None and rated_power_mw is None:
            rated_power_mw = self.calculate_rated_power(specific_power_wpm2, float(rotor_diameter_m))

        specs = {
            "name": "",
            "manufacturer": "synthetic",
            "specific_power_wpm2": specific_power_wpm2,
            "rated_power_mw": None if rated_power_mw is None else float(rated_power_mw),
            "rotor_diameter_m": None if rotor_diameter_m is None else float(rotor_diameter_m),
            "hub_height_m": self.hub_height_m,
            "year": result.get("year"),
            "category": result.get("category"),
        }
        specs["name"] = self.build_yaml_curve_name(specs)
        return specs

    def build_yaml_curve_series(self, result: dict[str, Any], specs: dict[str, Any]) -> tuple[list[int], list[float], str, dict[str, Optional[float]]]:
        cutoff_speed = float(result["cutoff_speed_ms"])
        sampled_speeds = np.arange(
            int(math.floor(self.output_wind_speed_min)),
            int(math.ceil(cutoff_speed)) + 2,
            1,
            dtype=float,
        )
        sampled_powers = np.interp(sampled_speeds, result["wind_speeds"], result["power_curve"])

        if specs["rated_power_mw"] is None:
            exported_powers = sampled_powers
            power_label = "p.u."
            plateau_value = 1.0
        else:
            exported_powers = sampled_powers * specs["rated_power_mw"]
            power_label = "MW"
            plateau_value = float(specs["rated_power_mw"])

        tolerance = 1e-9 if plateau_value == 0 else max(1e-9, abs(plateau_value) * 1e-6)
        last_nonzero_index = max((index for index, value in enumerate(sampled_powers) if value > 0.0), default=0)
        first_zero_after_cutoff_index = None
        for index in range(last_nonzero_index + 1, len(sampled_powers)):
            if sampled_powers[index] <= 0.0:
                first_zero_after_cutoff_index = index
                break

        plateau_start_index = None
        for index, value in enumerate(exported_powers[: last_nonzero_index + 1]):
            if abs(value - plateau_value) <= tolerance:
                plateau_start_index = index
                break

        kept_indices = list(range(0, last_nonzero_index + 1))
        if plateau_start_index is not None and last_nonzero_index - plateau_start_index > 1:
            kept_indices = list(range(0, plateau_start_index + 1))
            kept_indices.append(last_nonzero_index)
        if first_zero_after_cutoff_index is not None:
            kept_indices.append(first_zero_after_cutoff_index)

        compact_indices = []
        for index in kept_indices:
            if index not in compact_indices:
                compact_indices.append(index)

        compact_speeds = [int(sampled_speeds[index]) for index in compact_indices]
        compact_powers = [float(exported_powers[index]) for index in compact_indices]

        cut_in_speed_ms = next((float(speed) for speed, value in zip(sampled_speeds, sampled_powers) if value > 0.0), None)
        cut_out_speed_ms = None if first_zero_after_cutoff_index is None else float(sampled_speeds[first_zero_after_cutoff_index])
        rated_start_speed_ms = None if plateau_start_index is None else float(sampled_speeds[plateau_start_index])
        curve_summary = {
            "cut_in_speed_ms": cut_in_speed_ms,
            "rated_start_speed_ms": rated_start_speed_ms,
            "cut_out_speed_ms": cut_out_speed_ms,
            "cutoff_speed_ms": cutoff_speed,
        }
        return compact_speeds, compact_powers, power_label, curve_summary

    def save_explicit_curve_workbook(self, result: dict[str, Any], filename: Path) -> Path:
        curve_table = pd.DataFrame(
            {
                "v_wind": result["wind_speeds"],
                "p_norm": result["power_curve"],
            }
        )

        metadata_rows = []
        for key, value in result.items():
            if isinstance(value, np.ndarray):
                continue
            metadata_rows.append({"parameter": key, "value": value})
        metadata_table = pd.DataFrame(metadata_rows)

        with pd.ExcelWriter(filename, engine="openpyxl") as writer:
            curve_table.to_excel(writer, sheet_name="PowerCurve", index=False)
            metadata_table.to_excel(writer, sheet_name="Metadata", index=False)

        return filename

    def save_explicit_curve_yaml(self, result: dict[str, Any], filename: Path) -> Path:
        specs = self.resolve_turbine_specs(result)
        compact_wind_speeds, compact_powers, power_label, curve_summary = self.build_yaml_curve_series(result, specs)
        wind_values = ", ".join(str(value) for value in compact_wind_speeds)
        power_digits = 6 if specs["rated_power_mw"] is None else 3
        power_values = ", ".join(self.format_yaml_scalar(value, digits=power_digits) for value in compact_powers)

        yaml_lines = [
            "# SPDX-License-Identifier: CC-BY-4.0",
            "# Turbine characteristic data based on the synthetic power-curve methodology from Zink et al.",
            "# Reference assignment is based only on specific power density; rated power is only used for denormalizing POW to MW when available.",
            "# Power curve, specified as lists of velocities and powers, including cut-in and cut-out speeds.",
            f"# synthetic_powercurve_id: {self.format_yaml_scalar(specs['name'])}",
            f"name: {self.format_yaml_scalar(specs['name'])}",
            f"manufacturer: {self.format_yaml_scalar(specs['manufacturer'])}",
            f"# rotor_diameter_m: {self.format_yaml_scalar(specs['rotor_diameter_m'], digits=3)}",
            f"# rated_power_mw: {self.format_yaml_scalar(specs['rated_power_mw'], digits=3)}",
            f"# specific_power_w_m2: {self.format_yaml_scalar(specs['specific_power_wpm2'], digits=3)}",
            f"HUB_HEIGHT: {self.format_yaml_float_fixed(specs['hub_height_m'], digits=1)}",
            f"# cut_in_speed_ms: {self.format_yaml_scalar(curve_summary['cut_in_speed_ms'], digits=3)}",
            f"# rated_start_speed_ms: {self.format_yaml_scalar(curve_summary['rated_start_speed_ms'], digits=3)}",
            f"# cut_out_speed_ms: {self.format_yaml_scalar(curve_summary['cut_out_speed_ms'], digits=3)}",
            f"# power_unit: {self.format_yaml_scalar(power_label)}",
            f"V: [{wind_values}]",
            f"# Generated power from the power curve in {power_label}.",
            f"POW: [{power_values}]",
            "",
        ]
        filename.write_text("\n".join(yaml_lines), encoding="utf-8")
        return filename

    def create_explicit_curve(
        self,
        specific_power_wpm2: Optional[float] = None,
        rated_power_mw: Optional[float] = None,
        rotor_diameter_m: Optional[float] = None,
        output_filename: Optional[str | Path] = None,
        save_excel: bool = True,
        year: Optional[int] = None,
        category: Optional[str] = None,
    ) -> dict[str, Any]:
        self.ensure_directories()

        if specific_power_wpm2 is not None:
            if rated_power_mw is not None or rotor_diameter_m is not None:
                raise ValueError("Provide either specific_power_wpm2 or rated_power_mw plus rotor_diameter_m, not both.")
            target_specific_power = float(specific_power_wpm2)
            extra_metadata: dict[str, Any] = {}
        elif rated_power_mw is not None and rotor_diameter_m is not None:
            target_specific_power = self.calculate_specific_power(rated_power_mw, rotor_diameter_m)
            extra_metadata = {
                "rated_power_mw": float(rated_power_mw),
                "rotor_diameter_m": float(rotor_diameter_m),
            }
        else:
            raise ValueError(
                "Provide either specific_power_wpm2 or the combination of rated_power_mw and rotor_diameter_m."
            )

        result = self.fit_curve_from_nearest_reference(target_specific_power)
        result.update(extra_metadata)
        if year is not None:
            result["year"] = year
        if category is not None:
            result["category"] = category

        output_file = Path(output_filename) if output_filename is not None else self.output_dir / f"{self.build_output_stem(target_specific_power)}.xlsx"
        if not output_file.is_absolute():
            output_file = (self.output_dir / output_file).resolve()

        yaml_file = self.build_yaml_output_filename(result)
        if save_excel:
            output_file.parent.mkdir(parents=True, exist_ok=True)
            self.save_explicit_curve_workbook(result, output_file)
            result["excel_file"] = output_file

        self.save_explicit_curve_yaml(result, yaml_file)
        result["yaml_file"] = yaml_file
        return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a synthetic wind turbine power curve from a reference Excel file and export YAML in the same format as the existing pipeline."
    )
    parser.add_argument("--config", default=DEFAULT_CONFIG_FILE, help="Path to the YAML configuration file.")
    parser.add_argument("--reference-file", default=None, help="Path to the reference Excel file or reference matrix CSV.")
    parser.add_argument("--reference-sheet", default=None, help="Optional sheet name inside the reference Excel file.")
    parser.add_argument("--specific-power-wpm2", type=float, default=None, help="Direct specific power input in W/m2.")
    parser.add_argument("--rated-power-mw", type=float, default=None, help="Rated power in MW.")
    parser.add_argument("--rotor-diameter-m", type=float, default=None, help="Rotor diameter in m.")
    parser.add_argument("--hub-height-m", type=float, default=None, help="Optional hub height for the YAML output in m.")
    parser.add_argument("--output-dir", default=None, help="Output directory for Excel and YAML files.")
    parser.add_argument("--output-filename", default=None, help="Optional file name for the Excel output.")
    parser.add_argument("--skip-excel", action="store_true", help="Generate only YAML and skip writing the Excel power curve file.")
    parser.add_argument("--use-cli", action="store_true", help="Use CLI values to override the loaded config.yml settings.")
    return parser.parse_args()


def load_yaml_configuration(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    file_data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if file_data is None:
        file_data = {}
    if not isinstance(file_data, dict):
        raise ValueError(f"Configuration file must contain a mapping at top level: {config_path}")

    config = dict(CONFIG_DEFAULTS)
    config.update(file_data)
    return config


def build_runtime_configuration(args: argparse.Namespace) -> dict[str, Any]:
    script_dir = Path(__file__).resolve().parent
    config_file = Path(args.config)
    if not config_file.is_absolute():
        config_file = (script_dir / config_file).resolve()

    config = load_yaml_configuration(config_file)

    if not args.use_cli:
        return config

    cli_overrides: dict[str, Any] = {
        "reference_file": args.reference_file,
        "reference_sheet_name": args.reference_sheet,
        "output_dir": args.output_dir,
        "output_filename": args.output_filename,
        "hub_height_m": args.hub_height_m,
        "specific_power_wpm2": args.specific_power_wpm2,
        "rated_power_mw": args.rated_power_mw,
        "rotor_diameter_m": args.rotor_diameter_m,
    }
    for key, value in cli_overrides.items():
        if value is not None:
            config[key] = value

    if args.skip_excel:
        config["save_excel"] = False

    return config


def main() -> int:
    args = parse_args()
    config = build_runtime_configuration(args)

    tool = PowerCurveSynthesisTool(
        reference_file=config["reference_file"],
        reference_sheet_name=config["reference_sheet_name"],
        output_dir=config["output_dir"],
        hub_height_m=config["hub_height_m"],
    )

    result = tool.create_explicit_curve(
        specific_power_wpm2=config["specific_power_wpm2"],
        rated_power_mw=config["rated_power_mw"],
        rotor_diameter_m=config["rotor_diameter_m"],
        output_filename=config["output_filename"],
        save_excel=config["save_excel"],
    )

    print("Open-source power curve created.")
    print(f"Reference file: {result['reference_file']}")
    print(f"Target specific power: {result['specific_power_wpm2']:.3f} W/m2")
    print(f"Nearest reference: {result['nearest_reference_wpm2']:.3f} W/m2")
    print(f"YAML: {result['yaml_file']}")
    if "excel_file" in result:
        print(f"Excel: {result['excel_file']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())