"""
Cloudburst Early Warning & Alarm System - Database Engine & Session
Author: Ashish Sharma (Backend Lead)
Project ID: SKIT/AI/2023-2027/09
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool
from backend.config import settings

_options = {}
if settings.DATABASE_URL.startswith("sqlite"):
    _options["connect_args"] = {"check_same_thread": False}
    if settings.DATABASE_URL in ("sqlite://", "sqlite:///:memory:"):
        _options["poolclass"] = StaticPool  # one shared in-memory database

engine = create_engine(settings.DATABASE_URL, **_options)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    """Dependency that yields database session for API endpoints."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
