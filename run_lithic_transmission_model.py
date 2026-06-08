#!/usr/bin/env python3
"""
Reproducible lithic transmission-resilience proof-of-concept pipeline.

This script reproduces the stochastic transmission-resilience model discussed in
"Testing the transmission resilience of lithic technologies under population bottlenecks".

Outputs are written to ./results by default:
  - model_parameters.csv
  - simulation_results.csv
  - fidelity_decay_curves.csv
  - teacher_sensitivity.csv
  - lithic_transmission_resilience_results.xlsx
  - survival_probability.png
  - fidelity_decay_curves.png
  - teacher_sensitivity.png
  - run_manifest.txt

The empirical metrics are embedded from the proceduralisation workbook used for the
proof-of-concept. If an Excel file is supplied, the script will try to read a sheet
called 'Empirical_Metrics' or 'Dashboard'. If this fails, it will fall back to the
embedded metrics, ensuring the pipeline remains exactly reproducible.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd


DEFAULT_SETTINGS = {
    "n_runs": 5000,
    "n_steps": 40,
    "base_error": 0.012,
    "recognition_threshold": 0.60,
    "p_bottleneck": 0.20,
    "learning_buffer": 0.25,
    "brittleness_weight": 0.75,
    "forgiveness_buffer": 0.40,
    "bottleneck_extra": 0.65,
    "seed": 42,
}


TECH_ORDER = {
    "Blade": 1,
    "Discoidal": 2,
    "Biface_late": 3,
    "Biface_pooled": 4,
    "Levallois": 5,
}


def build_default_dashboard() -> pd.DataFrame:
    """Proceduralisation metrics used in the proof-of-concept model."""
    return pd.DataFrame({
        "Technology": ["Discoidal", "Biface_pooled", "Levallois", "Blade"],
        "Sequences": [2, 4, 5, 4],
        "Mean prep sec": [0.8673809523809373, 1.773608739194599, 2.6445867696592775, 3.648855252454529],
        "Mean rotation sec": [2.5831688437348737, 2.856912995507404, 3.2260061314774915, 3.3731482194170717],
        "Mean time between rotations sec": [6.039303338171272, 9.224075670806904, 10.152366232239878, 22.87400951867816],
        "Location entropy": [0.9694017753487463, 0.8038883563638946, 0.8138886652538317, 0.6790503597496016],
        "Transition rate": [0.48333333333333334, 0.5834812084812084, 0.5715849089275606, 0.48228599520718546],
        "Primary index": [-0.5687556420148452, -0.1796127387604295, 0.15459374210953933, 0.2707483821309279],
        "Frequency-augmented index": [-0.5518701068096107, -0.15599373687904394, 0.24189134872328238, 0.12956460437974682],
    })


def _normalise_column_names(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    aliases = {
        "Tech": "Technology",
        "technology": "Technology",
        "Sequence N": "Sequences",
        "N": "Sequences",
        "Mean platform preparation sec": "Mean prep sec",
        "Mean platform prep sec": "Mean prep sec",
        "Mean prep seconds": "Mean prep sec",
        "Mean rotation seconds": "Mean rotation sec",
        "Mean time between rotations seconds": "Mean time between rotations sec",
        "Entropy": "Location entropy",
        "Rotation-location entropy": "Location entropy",
        "Primary proceduralisation index": "Primary index",
        "Primary proceduralization index": "Primary index",
        "Proceduralisation index": "Primary index",
        "Proceduralization index": "Primary index",
    }
    df = df.rename(columns={k: v for k, v in aliases.items() if k in df.columns})
    return df


def try_load_dashboard(input_path: Path | None) -> Tuple[pd.DataFrame, str]:
    """Try to read empirical metrics from an input workbook; fall back to defaults."""
    required = {
        "Technology", "Sequences", "Mean prep sec", "Mean rotation sec",
        "Mean time between rotations sec", "Location entropy", "Transition rate", "Primary index"
    }
    if input_path is None or not input_path.exists():
        return build_default_dashboard(), "embedded_defaults_no_input"

    try:
        xl = pd.ExcelFile(input_path)
        candidate_sheets = [s for s in ["Empirical_Metrics", "Dashboard", "Empirical Metrics"] if s in xl.sheet_names]
        candidate_sheets.extend([s for s in xl.sheet_names if s not in candidate_sheets])
        for sheet in candidate_sheets:
            raw = pd.read_excel(input_path, sheet_name=sheet)
            raw = _normalise_column_names(raw)
            # Drop blank rows and columns.
            raw = raw.dropna(axis=0, how="all").dropna(axis=1, how="all")
            if required.issubset(set(raw.columns)):
                out = raw[list(required) + (["Frequency-augmented index"] if "Frequency-augmented index" in raw.columns else [])].copy()
                out = out[out["Technology"].notna()]
                # Keep only the four empirical technologies if extra dashboard rows exist.
                out = out[out["Technology"].isin(["Discoidal", "Biface_pooled", "Levallois", "Blade"])]
                if len(out) >= 4:
                    return out.reset_index(drop=True), f"read_from_{input_path.name}:{sheet}"
    except Exception as exc:  # noqa: BLE001
        return build_default_dashboard(), f"embedded_defaults_after_read_error:{type(exc).__name__}:{exc}"

    return build_default_dashboard(), f"embedded_defaults_required_columns_not_found_in_{input_path.name}"


def minmax_proceduralisation(df: pd.DataFrame, source_col: str = "Primary index", low: float = 0.25, high: float = 0.85) -> pd.Series:
    x = df[source_col].astype(float)
    if math.isclose(float(x.max()), float(x.min())):
        return pd.Series(np.repeat((low + high) / 2, len(x)), index=df.index)
    return low + (high - low) * (x - x.min()) / (x.max() - x.min())


def build_parameters(dashboard: pd.DataFrame) -> pd.DataFrame:
    df = dashboard.copy()
    df["Proceduralization_norm"] = minmax_proceduralisation(df)

    params = df[["Technology", "Proceduralization_norm"]].copy()

    pooled = float(params.loc[params["Technology"] == "Biface_pooled", "Proceduralization_norm"].iloc[0])
    late_biface = pd.DataFrame([{
        "Technology": "Biface_late",
        "Proceduralization_norm": min(0.85, pooled + 0.15),
    }])
    params = pd.concat([params, late_biface], ignore_index=True)

    params["Brittleness"] = params["Technology"].map({
        "Discoidal": 0.20,
        "Blade": 0.45,
        "Biface_late": 0.50,
        "Biface_pooled": 0.60,
        "Levallois": 0.80,
    })
    params["Forgiveness"] = 1 - params["Brittleness"]
    params["Notes"] = params["Technology"].map({
        "Discoidal": "Empirical proceduralisation value; low brittleness/high forgiveness assumption.",
        "Blade": "Empirical proceduralisation value; high repetition/platform-exploitation buffer.",
        "Biface_late": "Derived sensitivity condition: pooled biface proceduralisation +0.15, lower brittleness.",
        "Biface_pooled": "Empirical pooled biface proceduralisation value.",
        "Levallois": "Empirical proceduralisation value; high dependency-brittleness assumption.",
    })
    params["Order"] = params["Technology"].map(TECH_ORDER)
    return params.sort_values("Order").reset_index(drop=True)


def simulate(params: pd.DataFrame, settings: Dict[str, float]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(int(settings["seed"]))
    n_runs = int(settings["n_runs"])
    n_steps = int(settings["n_steps"])
    base_error = float(settings["base_error"])
    recognition_threshold = float(settings["recognition_threshold"])
    p_bottleneck = float(settings["p_bottleneck"])
    learning_buffer = float(settings["learning_buffer"])
    brittleness_weight = float(settings["brittleness_weight"])
    forgiveness_buffer = float(settings["forgiveness_buffer"])
    bottleneck_extra = float(settings["bottleneck_extra"])

    results = []
    curves = []

    for _, row in params.iterrows():
        tech = row["Technology"]
        proc = float(row["Proceduralization_norm"])
        brittleness = float(row["Brittleness"])
        forgiveness = float(row["Forgiveness"])

        fidelity = np.ones(n_runs)
        retained = np.ones(n_runs, dtype=bool)
        extinction_step = np.full(n_runs, np.nan)
        mean_curve = [1.0]

        for step in range(1, n_steps + 1):
            bottleneck = rng.random(n_runs) < p_bottleneck
            teachers = np.where(
                bottleneck,
                rng.choice([1, 2], size=n_runs),
                rng.choice([2, 3, 4, 5, 6], size=n_runs),
            )
            noise = rng.lognormal(mean=0.0, sigma=0.25, size=n_runs)

            effective_error = (
                base_error
                * noise
                * (1 + bottleneck_extra * bottleneck)
                * np.sqrt(3 / teachers)
                * (1 + brittleness_weight * brittleness)
                * (1 - learning_buffer * proc)
                * (1 - forgiveness_buffer * forgiveness)
            )

            correction = 0.0025 * np.maximum(teachers - 2, 0) * proc * (1 - brittleness * 0.3)
            fidelity = np.minimum(1.0, fidelity * (1 - effective_error) + correction)

            newly_extinct = retained & (fidelity < recognition_threshold)
            extinction_step[newly_extinct] = step
            retained[newly_extinct] = False
            mean_curve.append(float(fidelity.mean()))

        results.append({
            "Technology": tech,
            "Survival probability": float(retained.mean()),
            "Mean final fidelity": float(fidelity.mean()),
            "SD final fidelity": float(fidelity.std(ddof=1)),
            "Mean extinction step": float(np.nanmean(extinction_step)) if np.any(~np.isnan(extinction_step)) else np.nan,
            "N extinct": int((~retained).sum()),
            "N runs": int(n_runs),
        })

        for step, value in enumerate(mean_curve):
            curves.append({"Technology": tech, "Step": step, "Mean fidelity": value})

    result_df = pd.DataFrame(results).sort_values("Survival probability", ascending=False).reset_index(drop=True)
    curve_df = pd.DataFrame(curves)
    return result_df, curve_df


def teacher_sensitivity(params: pd.DataFrame, settings: Dict[str, float], teacher_values=range(1, 11)) -> pd.DataFrame:
    rows = []
    base_settings = dict(settings)
    n_runs = int(base_settings["n_runs"])
    n_steps = int(base_settings["n_steps"])
    recognition_threshold = float(base_settings["recognition_threshold"])

    # Use deterministic but separate seeds for each teacher condition.
    for teacher_n in teacher_values:
        rng = np.random.default_rng(int(base_settings["seed"]) + 1000 + teacher_n)
        for _, row in params.iterrows():
            tech = row["Technology"]
            proc = float(row["Proceduralization_norm"])
            brittleness = float(row["Brittleness"])
            forgiveness = float(row["Forgiveness"])
            fidelity = np.ones(n_runs)

            for _step in range(1, n_steps + 1):
                bottleneck = rng.random(n_runs) < float(base_settings["p_bottleneck"])
                effective_teachers = np.where(bottleneck, np.maximum(1, min(teacher_n, 2)), teacher_n)
                noise = rng.lognormal(mean=0.0, sigma=0.25, size=n_runs)
                effective_error = (
                    float(base_settings["base_error"])
                    * noise
                    * (1 + float(base_settings["bottleneck_extra"]) * bottleneck)
                    * np.sqrt(3 / effective_teachers)
                    * (1 + float(base_settings["brittleness_weight"]) * brittleness)
                    * (1 - float(base_settings["learning_buffer"]) * proc)
                    * (1 - float(base_settings["forgiveness_buffer"]) * forgiveness)
                )
                correction = 0.0025 * np.maximum(effective_teachers - 2, 0) * proc * (1 - brittleness * 0.3)
                fidelity = np.minimum(1.0, fidelity * (1 - effective_error) + correction)

            rows.append({
                "Teacher number": teacher_n,
                "Technology": tech,
                "Survival probability": float((fidelity >= recognition_threshold).mean()),
                "Mean final fidelity": float(fidelity.mean()),
            })
    return pd.DataFrame(rows)


def write_excel(out_path: Path, dashboard: pd.DataFrame, params: pd.DataFrame, results: pd.DataFrame, curves: pd.DataFrame, sensitivity: pd.DataFrame, settings: Dict[str, float], source: str) -> None:
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        pd.DataFrame([settings]).T.rename(columns={0: "Value"}).to_excel(writer, sheet_name="Settings")
        pd.DataFrame({"Source": [source]}).to_excel(writer, sheet_name="Run_Source", index=False)
        dashboard.to_excel(writer, sheet_name="Empirical_Metrics", index=False)
        params.to_excel(writer, sheet_name="Model_Parameters", index=False)
        results.to_excel(writer, sheet_name="Simulation_Results", index=False)
        curves.to_excel(writer, sheet_name="Fidelity_Decay", index=False)
        sensitivity.to_excel(writer, sheet_name="Teacher_Sensitivity", index=False)

        # Basic formatting if openpyxl is available via pandas engine.
        wb = writer.book
        for ws in wb.worksheets:
            ws.freeze_panes = "A2"
            for cell in ws[1]:
                cell.font = cell.font.copy(bold=True)
            for col in ws.columns:
                max_len = max((len(str(cell.value)) if cell.value is not None else 0) for cell in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 2, 10), 42)


def make_plots(results: pd.DataFrame, curves: pd.DataFrame, sensitivity: pd.DataFrame, out_dir: Path) -> None:
    try:
        import matplotlib.pyplot as plt
    except Exception as exc:  # noqa: BLE001
        print(f"Plotting skipped because matplotlib could not be imported: {exc}")
        return

    # Survival probability bar plot.
    fig, ax = plt.subplots(figsize=(8, 5))
    ordered = results.sort_values("Survival probability", ascending=True)
    ax.barh(ordered["Technology"], ordered["Survival probability"])
    ax.set_xlabel("Survival probability after 40 transmission steps")
    ax.set_ylabel("Technology")
    ax.set_xlim(0, 1)
    ax.set_title("Transmission-resilience model: survival probability")
    fig.tight_layout()
    fig.savefig(out_dir / "survival_probability.png", dpi=300)
    plt.close(fig)

    # Fidelity decay curves.
    fig, ax = plt.subplots(figsize=(8, 5))
    for tech, group in curves.groupby("Technology"):
        ax.plot(group["Step"], group["Mean fidelity"], label=tech)
    ax.set_xlabel("Transmission / migration step")
    ax.set_ylabel("Mean fidelity")
    ax.set_ylim(0.45, 1.01)
    ax.set_title("Mean fidelity decay through transmission chain")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out_dir / "fidelity_decay_curves.png", dpi=300)
    plt.close(fig)

    # Teacher sensitivity.
    fig, ax = plt.subplots(figsize=(8, 5))
    for tech, group in sensitivity.groupby("Technology"):
        ax.plot(group["Teacher number"], group["Survival probability"], marker="o", label=tech)
    ax.set_xlabel("Available teacher number")
    ax.set_ylabel("Survival probability")
    ax.set_ylim(0, 1.02)
    ax.set_title("Sensitivity to teacher number")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out_dir / "teacher_sensitivity.png", dpi=300)
    plt.close(fig)


def write_manifest(out_dir: Path, settings: Dict[str, float], source: str, results: pd.DataFrame) -> None:
    manifest = {
        "run_timestamp_local": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version,
        "platform": platform.platform(),
        "numpy_version": np.__version__,
        "pandas_version": pd.__version__,
        "input_source": source,
        "settings": settings,
        "result_ranking": results[["Technology", "Survival probability", "Mean final fidelity"]].to_dict(orient="records"),
        "notes": [
            "Late biface is a derived sensitivity condition, not a separate empirical metric in the current workbook.",
            "Brittleness values are explicit model assumptions and should be replaced by action-dependency estimates in a future raw-action implementation.",
            "Random seed is fixed for exact reproducibility under the same numpy version.",
        ],
    }
    (out_dir / "run_manifest.txt").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the lithic transmission-resilience proof-of-concept model.")
    parser.add_argument("--input", type=str, default="input/proceduralisation_metrics_source.xlsx", help="Optional input Excel workbook. Defaults to bundled source workbook.")
    parser.add_argument("--out", type=str, default="results", help="Output directory. Default: results")
    parser.add_argument("--runs", type=int, default=DEFAULT_SETTINGS["n_runs"], help="Number of stochastic runs per technology")
    parser.add_argument("--steps", type=int, default=DEFAULT_SETTINGS["n_steps"], help="Number of transmission/migration steps")
    parser.add_argument("--seed", type=int, default=DEFAULT_SETTINGS["seed"], help="Random seed")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    base_dir = Path(__file__).resolve().parent
    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = base_dir / input_path
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = base_dir / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    settings = dict(DEFAULT_SETTINGS)
    settings["n_runs"] = int(args.runs)
    settings["n_steps"] = int(args.steps)
    settings["seed"] = int(args.seed)

    dashboard, source = try_load_dashboard(input_path)
    params = build_parameters(dashboard)
    results, curves = simulate(params, settings)
    sensitivity = teacher_sensitivity(params, settings)

    dashboard.to_csv(out_dir / "empirical_metrics.csv", index=False)
    params.to_csv(out_dir / "model_parameters.csv", index=False)
    results.to_csv(out_dir / "simulation_results.csv", index=False)
    curves.to_csv(out_dir / "fidelity_decay_curves.csv", index=False)
    sensitivity.to_csv(out_dir / "teacher_sensitivity.csv", index=False)
    write_excel(out_dir / "lithic_transmission_resilience_results.xlsx", dashboard, params, results, curves, sensitivity, settings, source)
    make_plots(results, curves, sensitivity, out_dir)
    write_manifest(out_dir, settings, source, results)

    print("\nLithic transmission-resilience model completed.")
    print(f"Input source: {source}")
    print(f"Results directory: {out_dir}")
    print("\nSimulation results:")
    print(results.to_string(index=False))


if __name__ == "__main__":
    main()
