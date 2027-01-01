import logging
import math

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError

from backend.config import settings
from backend.database import engine
from backend.db_upgrade import upgrade_database
from backend.routes import api_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("cloudburst.api")

upgrade_database(engine)

app = FastAPI(title=settings.PROJECT_NAME, version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router)


def _json_safe(value):
    """NaN and infinity are not valid JSON, so report them as text."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value if isinstance(value, (str, int, float, bool, type(None))) else str(value)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning("Validation error on %s: %s", request.url.path, exc.errors())
    return JSONResponse(
        status_code=422,
        content={
            "status": "error",
            "error_type": "validation_error",
            "message": "Invalid or incomplete sensor telemetry payload.",
            "details": _json_safe(exc.errors()),
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.warning("HTTP %s on %s: %s", exc.status_code, request.url.path, exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "status": "error",
            "error_type": "http_error",
            "detail": exc.detail,
        },
        headers=exc.headers,
    )


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
async def database_exception_handler(request: Request, exc: Exception):
    """The gateway must not acknowledge a packet that was not stored, so this is never a 2xx."""
    logger.error("Database unavailable on %s: %s", request.url.path, exc.__class__.__name__)
    return JSONResponse(
        status_code=503,
        content={
            "status": "error",
            "error_type": "database_unavailable",
            "message": "The database is not available. Send the reading again later.",
        },
        headers={"Retry-After": "10"},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "error_type": "internal_error",
            "message": "An unexpected server error occurred.",
        },
    )


@app.get("/")
def root():
    return {
        "system": "Cloudburst Early Warning API",
        "project": settings.PROJECT_NAME,
        "author": "Ashish Sharma (Backend Lead)",
        "status": "online",
        "docs": "/docs",
    }
