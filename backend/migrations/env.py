"""Alembic environment.

Two entry points:
* the API / CLI call ``backend.migrate.run_migrations`` which passes an open
  connection in ``config.attributes["connection"]``;
* developers run ``alembic upgrade head`` from backend/, which builds an
  engine from the normal application settings.
"""

import sys
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine

config = context.config
target_metadata = config.attributes.get("target_metadata")


def _load_application():
    repository = Path(__file__).resolve().parents[2]
    if str(repository) not in sys.path:
        sys.path.insert(0, str(repository))
    from backend.config import Settings, resolve_database_url
    from backend.models import Base

    return resolve_database_url(Settings().database_url), Base.metadata


def run_migrations_online() -> None:
    global target_metadata
    connection = config.attributes.get("connection")
    if connection is not None:
        context.configure(
            connection=connection, target_metadata=target_metadata, render_as_batch=True
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    url, metadata = _load_application()
    target_metadata = target_metadata or metadata
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, render_as_batch=True
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline SQL generation is not supported; run against a database.")
run_migrations_online()
