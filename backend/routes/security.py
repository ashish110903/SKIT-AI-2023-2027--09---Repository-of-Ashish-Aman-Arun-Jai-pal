import hmac
from typing import Optional

from fastapi import Header, HTTPException

from backend.config import settings


def require_ingest_key(x_api_key: Optional[str] = Header(None)):
    """Checks the gateway key when INGEST_API_KEY is configured."""
    expected = settings.INGEST_API_KEY
    if expected and not hmac.compare_digest((x_api_key or "").encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="A valid X-API-Key header is required.")
