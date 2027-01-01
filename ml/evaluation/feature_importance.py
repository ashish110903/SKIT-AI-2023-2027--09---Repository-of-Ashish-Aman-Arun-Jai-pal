import json
from pathlib import Path

RESULTS = Path(__file__).with_name("synthetic_results.json")


def get_feature_importances() -> dict:
    """Permutation importance measured by ml.training.train_model on synthetic test data."""
    return json.loads(RESULTS.read_text(encoding="utf-8"))["permutation_importance"]
