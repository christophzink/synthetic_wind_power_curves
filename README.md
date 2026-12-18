# Synthetic Wind Power Curves - Open Source

[![Paper](https://img.shields.io/badge/DOI-10.1049%2Ficp.2025.4350-blue)](https://doi.org/10.1049/icp.2025.4350)
[![Preprint](https://img.shields.io/badge/Preprint-ResearchGate-00CCBB)](https://www.researchgate.net/profile/Christoph-Zink-2/publication/401503312_Generating_synthetic_power_curves_from_real_turbine_data_a_scalable_approach_based_on_specific_power_density/links/69a851cbceb31f79ab2342e4/Generating-synthetic-power-curves-from-real-turbine-data-a-scalable-approach-based-on-specific-power-density.pdf)
[![Conference](https://img.shields.io/badge/Wind%20%26%20Solar%20Integration%20Workshop-Berlin%202025-green)](https://www.windintegrationworkshop.org/)
[![Python](https://img.shields.io/badge/Python-3.10%2B-yellow)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-lightgrey)](LICENSE)

Open-source implementation of the synthetic power curve methodology published in:

> **Zink, C., Häckner, B., Basse, A., Süllner, T. M., Geiger, D., & Knorr, K. (2025).**  
> *Generating Synthetic Power Curves from Real Turbine Data: A Scalable Approach Based on Specific Power Density.*  
> 24th Wind & Solar Integration Workshop, Berlin, Germany.  
> DOI: [10.1049/icp.2025.4350](https://doi.org/10.1049/icp.2025.4350)  
> Preprint available on [ResearchGate](https://www.researchgate.net/profile/Christoph-Zink-2/publication/401503312_Generating_synthetic_power_curves_from_real_turbine_data_a_scalable_approach_based_on_specific_power_density/links/69a851cbceb31f79ab2342e4/Generating-synthetic-power-curves-from-real-turbine-data-a-scalable-approach-based-on-specific-power-density.pdf)

---

## Overview

This tool generates synthetic wind turbine power curves from minimal input parameters.
It is designed as a building block for energy system modelling workflows — in particular
for direct integration into [PyPSA](https://pypsa.org/)-based power system models.

This open-source version implements the **global data-driven approach** from the paper.
It operates on pre-computed reference curves (`Reference_powercurves_160_460w_m2.xlsx`) derived from
509 quality-filtered real turbine power curves. The underlying raw turbine data cannot
be redistributed due to licensing restrictions.

The global methodology achieves:

| Method | RMSE |
|---|---|
| **This tool (global, data-driven)** | **2.14 %** |
| Saint-Drenan (physical) | 2.37 % |
| Sørensen / PyWake (physical) | 4.56 % |

> The manufacturer-specific variant described in the paper (RMSE up to 1.27 %) requires
> proprietary training data and is not part of this open-source release.

---

## Method Summary

The approach follows a two-stage pipeline:

1. **Reference selection** — weighted average of similar real power curves

   within a specific power density interval (Gaussian weighting)
2. **Physical scaling** — wind speed rescaling via specific power density:

$$v_a = v_b \cdot \sqrt[3]{\frac{P_{\text{spec},a}}{P_{\text{spec},b}}}$$

## Installation

```bash
pip install -r requirements.txt
```

## Configuration

Runtime settings are now stored in [config.yml](config.yml).

```yaml
reference_file: resources/Reference_powercurves_160_460w_m2.xlsx
reference_sheet_name: null
output_dir: outputs/kennlinien
output_filename: null
hub_height_m: 155.0
save_excel: true
specific_power_wpm2: null
rated_power_mw: 5.0
rotor_diameter_m: 120.0
```

Input options:
- Either `specific_power_wpm2`
- Or `rated_power_mw` plus `rotor_diameter_m`

Optional:
- `hub_height_m`
- `reference_sheet_name`
- `output_filename`

## Usage

Generate one synthetic curve from config.yml:

```bash
python wind_power_curves.py
```

Use a custom config file:

```bash
python wind_power_curves.py --config custom_config.yml
```

Override config values from CLI (only when using `--use-cli`):

```bash
python wind_power_curves.py --use-cli --rated-power-mw 7.5 --rotor-diameter-m 170 --hub-height-m 165
```

Skip Excel export and only write YAML:

```bash
python wind_power_curves.py --use-cli --specific-power-wpm2 300 --skip-excel
```

## Batch Scenarios

Run all scenarios in [Turbine Scenarios.csv](resources/turbine_scenarios.csv):

```bash
python run_scenarios.py
```

Scenarios that are outside the reference matrix range are skipped and reported.
An upfront pre-check lists all out-of-range scenarios before generation starts.

To stop on the first failed scenario, use strict mode:

```bash
python run_scenarios.py --fail-fast
```

Run a custom year horizon:

```bash
python run_scenarios.py --start-year 2025 --end-year 2060
```

If no year range is provided, the default fallback remains 2030-2050.

## Output

Generated files are written to `outputs/kennlinien` by default.

- YAML: `synthetic_powercurve_<...>.yaml`
- Excel (optional): `zink_et_al_<specific_power>_w_m2.xlsx`

## License

MIT License. See [LICENSE](LICENSE).

## Scientific Attribution

If this software or its methodology is used in scientific publications, research projects, or other academic work, please cite the original publication:

Zink, C., Häckner, B., Basse, A., Süllner, T. M., Geiger, D., & Knorr, K. (2025).
*Generating Synthetic Power Curves from Real Turbine Data: A Scalable Approach Based on Specific Power Density.*
24th Wind & Solar Integration Workshop, Berlin, Germany.
https://doi.org/10.1049/icp.2025.4350
