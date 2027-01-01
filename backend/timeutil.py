"""UTC helpers. SQLite drops time zones, so the database stores naive UTC."""

from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def iso_utc(value: Optional[datetime]) -> Optional[str]:
    """ISO text with an explicit offset, so browsers never read it as local time."""
    return None if value is None else value.replace(tzinfo=timezone.utc).isoformat()
