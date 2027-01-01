import os

os.environ["DATABASE_URL"] = "sqlite://"  # never touch a real database from tests
os.environ.pop("INGEST_API_KEY", None)
