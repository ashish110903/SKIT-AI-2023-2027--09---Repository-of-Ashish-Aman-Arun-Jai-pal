# Cloudburst Early Warning System - AI/ML Module

Lead: Aman Sharma (AI/ML Lead)

Rainfall anomaly and pressure-drop risk assessment.

- `ml/inference.py`: `assess(readings)` combines the rules with an experimental model. The backend uses this.
- `ml/data/quality.py`: cleaning and data-quality report.
- `ml/data/load_csv.py`: check a real data file, and test the rules and the model on it with `--evaluate`:

      python -m ml.data.load_csv readings.csv --evaluate

- `ml/evaluation/robustness.py`: results with lost packets, noise and failed sensors.
- `ml/features/window_features.py`: last-hour features.
- `ml/training/train_model.py`: repeatable training and comparison.

The model is trained on simulated data only, and can raise the level no higher than MODERATE by itself. See [model comparison](docs/model_comparison.md) and [limitations](docs/model_limitations.md).

Setup: `pip install -r ml/requirements.txt`. Tests: `python -m pytest ml`.
