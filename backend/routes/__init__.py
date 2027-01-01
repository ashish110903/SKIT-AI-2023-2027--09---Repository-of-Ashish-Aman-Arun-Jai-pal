from fastapi import APIRouter

from backend.config import settings
from backend.routes.alerts import router as alerts_router
from backend.routes.health import router as health_router
from backend.routes.predict import router as predict_router
from backend.routes.sensors import router as sensors_router
from backend.routes.v1_sensors import router as v1_sensors_router
from backend.routes.v1_system import router as v1_system_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(sensors_router)
for _router in (v1_sensors_router, alerts_router, predict_router, v1_system_router):
    api_router.include_router(_router, prefix=settings.API_V1_STR)
