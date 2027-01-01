"""Brings a database made by an older version up to date.

Only adds missing columns. Nothing is renamed, changed or deleted.
"""

import logging

from sqlalchemy import inspect, text

from backend.database import Base

logger = logging.getLogger("cloudburst.database")


def upgrade_database(engine) -> list[str]:
    """Create missing tables and columns. Returns the added columns."""
    before = inspect(engine)
    old_tables = set(before.get_table_names())
    Base.metadata.create_all(bind=engine)
    added, quote = [], engine.dialect.identifier_preparer.quote
    for table in Base.metadata.sorted_tables:
        if table.name not in old_tables:
            continue
        existing = {c["name"]: c for c in before.get_columns(table.name)}
        for column in table.columns:
            if column.name not in existing:
                if not column.nullable:
                    raise RuntimeError(f"{table.name}.{column.name} needs a manual database migration.")
                kind = column.type.compile(engine.dialect)
                with engine.begin() as connection:
                    connection.execute(text(f"ALTER TABLE {quote(table.name)} ADD COLUMN {quote(column.name)} {kind}"))
                added.append(f"{table.name}.{column.name}")
            elif column.nullable and not existing[column.name]["nullable"]:
                logger.warning(
                    "%s.%s does not accept empty values in this old database. Packets from a node with a failed "
                    "sensor cannot be stored until the table is rebuilt.", table.name, column.name,
                )
    if added:
        logger.info("Database upgraded: %s", ", ".join(added))
    return added
