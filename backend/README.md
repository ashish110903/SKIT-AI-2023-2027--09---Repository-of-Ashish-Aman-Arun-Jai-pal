# Cloudburst Early Warning System - Backend

Lead: Ashish Sharma

FastAPI service that validates sensor readings, stores them with SQLAlchemy, raises alerts and serves the dashboard.

## Run

From the repository root:

    pip install -r backend/requirements.txt
    python -m uvicorn backend.main:app --port 8000

Interactive API documentation: http://localhost:8000/docs

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy database address | `sqlite:///./cloudburst.db` |
| `INGEST_API_KEY` | When set, ingestion needs this value in `X-API-Key` | not set |

Tables are created on first start. Missing columns are added to a database made by an older version; nothing is deleted.

An alert ends after 30 minutes of normal readings (`ALERT_CLEAR_MINUTES`), or when an operator acknowledges it. A silent station never counts as normal. Ingestion is limited to 600 requests a minute for each address.

## API (`/api/v1`)

| Method and path | Purpose |
|---|---|
| `POST /sensors/telemetry` | Store one reading |
| `POST /sensors/telemetry/batch` | Store up to 500 buffered readings |
| `POST /sensors/lora` | Store a raw LoRa frame and return its acknowledgement |
| `GET /sensors/latest`, `GET /sensors/history` | Readings for cards and graphs |
| `GET /sensors/summary` | Rain total, peak rate and pressure range for each hour |
| `GET /sensors/export.csv` | Stored readings as CSV, ready for `python -m ml.data.load_csv` |
| `GET /predict/status` | Current risk level, or `UNKNOWN` without recent data |
| `GET /alerts/active`, `GET /alerts/history`, `POST /alerts/{id}/ack` | Alert management |
| `GET /stations`, `GET /stats` | Station and device health, counts |
| `PUT /stations/{id}/calibration` | Save the bench-tested `mm_per_tip` of a station |

`GET /health` checks the database. `/api/telemetry/*` from PR 14 still works and uses the same database.

## Tests

    python -m pytest backend

Tests use an in-memory database.
