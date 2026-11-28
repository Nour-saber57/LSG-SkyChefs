"""Apply database migrations, backing up SQLite files first.

Usage (from the repository root)::

    python -m backend.migrate            # upgrade to the latest schema
    python -m backend.migrate --status   # show current and latest revision
"""

import argparse
import logging
import sqlite3
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

try:
    from .config import BACKEND_DIR, Settings, make_engine
except ImportError:  # started from inside backend/ (legacy layout)
    from config import BACKEND_DIR, Settings, make_engine

log = logging.getLogger("skychef.migrate")


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


def revisions(engine: Engine) -> tuple[str | None, str]:
    with engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    head = ScriptDirectory.from_config(_alembic_config()).get_current_head()
    return current, head


def backup_sqlite(engine: Engine) -> Path | None:
    """Copy a file-based SQLite database next to itself (online-safe backup)."""
    if engine.dialect.name != "sqlite":
        return None
    database = engine.url.database
    if not database or database == ":memory:":
        return None
    source = Path(database)
    if not source.is_file() or source.stat().st_size == 0:
        return None
    target = source.with_name(f"{source.name}.backup-{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}")
    with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    return target


def run_migrations(engine: Engine, *, backup: bool = True) -> str | None:
    """Upgrade the database to the latest revision.

    Returns the path of the backup that was made, if any.
    """
    current, head = revisions(engine)
    if current == head:
        return None
    backup_path = None
    with engine.connect() as connection:
        has_tables = bool(inspect(connection).get_table_names())
    if backup and has_tables:
        backup_path = backup_sqlite(engine)
        if backup_path:
            log.warning("Database backed up to %s before migrating", backup_path)
    config = _alembic_config()
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            # Several app instances may start at once: migrate one at a time.
            connection.execute(text("SELECT pg_advisory_xact_lock(482301)"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    log.warning("Database migrated from %s to %s", current or "an unversioned schema", head)
    return str(backup_path) if backup_path else None


def main():
    parser = argparse.ArgumentParser(description="Apply SkyChef database migrations.")
    parser.add_argument("--status", action="store_true", help="Show revisions without migrating.")
    parser.add_argument("--no-backup", action="store_true", help="Skip the SQLite backup copy.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    settings = Settings()
    engine = make_engine(settings.database_url)
    try:
        if args.status:
            current, head = revisions(engine)
            print(f"current: {current or 'none'}\nlatest:  {head}")
            return
        backup = run_migrations(engine, backup=settings.backup_before_migrate and not args.no_backup)
        print("Database is up to date." + (f" Backup: {backup}" if backup else ""))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
