from itertools import product

from ml.evaluation.metrics import classification_metrics
from ml.models.rule_based_model import rule_based_predict


def run_grid_search(samples, rain_thresholds=(20, 28, 40, 60), pressure_thresholds=(3, 5, 7)):
    """Score rule thresholds on (rain_rate, pressure_drop, humidity, is_event) samples by F2."""
    best = None
    for rain, pressure in product(rain_thresholds, pressure_thresholds):
        predicted = [rule_based_predict(r, p, h, rain, pressure) in ("HIGH", "CRITICAL") for r, p, h, _ in samples]
        metrics = classification_metrics([s[3] for s in samples], predicted)
        if best is None or metrics["f2"] > best["f2"]:
            best = {"best_rain_th": rain, "best_pressure_th": pressure, **metrics}
    return best
