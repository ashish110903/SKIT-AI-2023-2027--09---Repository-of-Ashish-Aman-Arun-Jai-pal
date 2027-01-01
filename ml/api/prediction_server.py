from typing import Any, Dict, List

from fastapi import Body, FastAPI, HTTPException

from ml.inference import assess

app = FastAPI(title="Cloudburst Prediction Service")


def is_model_available() -> bool:
    """Check whether the rule-based/ML predictor function is loaded."""
    return callable(assess)


@app.post("/predict")
def predict(payload: List[Dict[str, Any]] = Body(...)):
    if not is_model_available():
        raise HTTPException(
            status_code=503,
            detail="Prediction model is currently unavailable.",
        )
    if not isinstance(payload, list) or len(payload) == 0:
        raise HTTPException(
            status_code=422,
            detail="Prediction payload must be a non-empty list of sensor readings.",
        )
    result = assess(payload)
    if result["valid_readings"] == 0 and not result["pressure_missing"]:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "All provided sensor readings were invalid or incomplete.",
                "warnings": result["warnings"],
            },
        )
    return result
