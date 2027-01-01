from backend.crud import ensure_station
from backend.database import Base, SessionLocal, engine


def test_known_station_uses_configured_details_and_unknown_has_none():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        assert ensure_station(db, "STN-03").name == "Shimla Peak"
        unknown = ensure_station(db, "STN-NEW-9")
        assert unknown.name == "STN-NEW-9" and unknown.latitude is None
        db.rollback()
