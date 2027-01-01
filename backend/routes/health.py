import time

from fastapi import APIRouter
from sqlalchemy import func, text

from backend.database import SessionLocal
from backend.models import SensorReading
from backend.schemas.health_check import SystemHealthResponse
from backend.services.reading_service import freshness

router = APIRouter(tags=["Health"])
_STARTED = time.monotonic()


@router.get("/health", response_model=SystemHealthResponse)
@router.get("/api/health", response_model=SystemHealthResponse)
def get_health():
    """Real uptime, database check and number of stations reporting now."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            last_seen = db.query(func.max(SensorReading.recorded_at)).group_by(SensorReading.station_id).all()
        status, active = "healthy", sum(freshness(row[0]) == "live" for row in last_seen)
    except Exception:
        status, active = "degraded", 0
    return SystemHealthResponse(
        status=status, uptime_seconds=round(time.monotonic() - _STARTED, 1), active_stations=active,
    )
