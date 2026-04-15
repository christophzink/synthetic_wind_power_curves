# Power Curve Pipeline Open Source

This directory contains the reduced open-source version of the power-curve generator.

## Purpose

- The starting point is an existing reference Excel file with reference power curves.
- Input is either `specific_power_wpm2` or the combination of `rated_power_mw` and `rotor_diameter_m`.
- The tool generates the final power curve as Excel and YAML in the same format as before.

## Included Input

- `Referenzkennlinien.xlsx` is the currently copied reference file from the existing pipeline.
- The script expects the reference file to contain a matrix with `P_spec_Wpm2`, `Cutoff_Speed_ms`, and columns named `P_norm_v...`.
- If no sheet is specified, the script prefers a sheet that contains cutoff information and the reference matrix.

## Usage

The tool is intended for direct use through the configuration block at the top of [c:/Datenordner/Hauptprojekte/Kennlinien_Tool/Kennlinien_pipeline_opensource/kennlinien_pipeline_opensource.py](c:/Datenordner/Hauptprojekte/Kennlinien_Tool/Kennlinien_pipeline_opensource/kennlinien_pipeline_opensource.py).

At the top of the script you define directly:

- `reference_file`
- `reference_sheet_name`
- `output_dir`
- `output_filename`
- `hub_height_m`
- `save_excel`
- either `specific_power_wpm2`
- or `rated_power_mw` plus `rotor_diameter_m`

Default use case:

```powershell
python kennlinien_pipeline_opensource.py
```

Example for direct specific power input in the top configuration block:

- `specific_power_wpm2 = 300.0`
- `rated_power_mw = None`
- `rotor_diameter_m = None`

Optional CLI usage is still available. To use it, set `--use-cli`.

Example with direct specific power via CLI:

```powershell
python kennlinien_pipeline_opensource.py --use-cli --specific-power-wpm2 300 --hub-height-m 155
```

Example with rated power and rotor diameter:

```powershell
python kennlinien_pipeline_opensource.py --use-cli --rated-power-mw 8 --rotor-diameter-m 170 --hub-height-m 155
```

Optional arguments:

- `--reference-file` for a different reference Excel file or CSV
- `--reference-sheet` for a specific sheet in the Excel file
- `--output-dir` for a different output directory
- `--output-filename` for a fixed Excel file name
- `--skip-excel` if only the YAML file should be generated