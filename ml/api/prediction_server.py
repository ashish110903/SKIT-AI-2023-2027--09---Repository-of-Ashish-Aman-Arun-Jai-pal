from typing import Any, Dict, List

from fastapi import Body, FastAPI, HTTPException

from ml.cloudburst_predictor import predict_cloudburst

app = FastAPI(title="Cloudburst Prediction Service")


def is_model_available() -> bool:
    """Check whether the rule-based/ML predictor function is loaded."""
    return callable(predict_cloudburst)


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
    result = predict_cloudburst(payload)
    if result["valid_readings"] == 0:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "All provided sensor readings were invalid or incomplete.",
                "warnings": result["warnings"],
            },
        )
    return result
