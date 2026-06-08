# Lithic transmission-resilience model: reproducible pipeline

This package reproduces the proof-of-concept simulation for:

**Testing the transmission resilience of lithic technologies under population bottlenecks: a proof-of-concept simulation using proceduralisation metrics**

## One-click Windows run

1. Unzip the package.
2. Double-click `run_pipeline.bat`.
3. The script will create a local `.venv`, install the required packages, run the model, and write outputs to `results/`.

Python 3 must be installed and available on PATH, or available through the Windows `py` launcher.

## Main outputs

After running, open:

- `results/lithic_transmission_resilience_results.xlsx` — combined workbook of settings, empirical metrics, model parameters, simulation results, fidelity decay curves and teacher sensitivity.
- `results/simulation_results.csv` — main survival-probability results.
- `results/model_parameters.csv` — proceduralisation, brittleness and forgiveness parameters.
- `results/fidelity_decay_curves.csv` — mean fidelity by technology and transmission step.
- `results/teacher_sensitivity.csv` — survival probability by available teacher number.
- `results/*.png` — 300 dpi figures.
- `results/run_manifest.txt` — exact settings, software versions and run notes.

## Model defaults

Default settings:

- 5,000 stochastic runs per technology
- 40 transmission / migration steps
- baseline copying error = 0.012
- recognition threshold = 0.60
- bottleneck probability = 0.20
- random seed = 42

You can change these by running the Python script directly, for example:

```bash
python run_lithic_transmission_model.py --runs 10000 --steps 60 --seed 123
```

## Important modelling notes

- The empirical proceduralisation values are based on the proof-of-concept metrics used in the accompanying paper.
- `Biface_late` is a derived sensitivity condition, because the current empirical metric table contains pooled biface rather than separately measured early and late biface values.
- Brittleness and forgiveness are explicit model assumptions. A future raw-action version should replace these with action-dependency networks, targeted action deletion/substitution, Markov transition matrices and k-mer decay estimates.
- The random seed is fixed for exact reproducibility under the same Python/numpy versions.

## File contents

- `run_pipeline.bat` — one-click Windows runner.
- `run_lithic_transmission_model.py` — full reproducible Python pipeline.
- `requirements.txt` — Python package dependencies.
- `input/proceduralisation_metrics_source.xlsx` — bundled source workbook.
- `results/` — output folder created/populated by the run.
