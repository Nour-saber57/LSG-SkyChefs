"""Create a migrated database with synthetic accounts for end-to-end tests."""

import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.config import resolve_database_url
from backend.database import User
from backend.login.main import passwords
from backend.migrate import run_migrations

url = resolve_database_url(sys.argv[1])
engine = create_engine(url)
run_migrations(engine, backup=False)
hashed = passwords.hash("Synthetic-Pass-1234")
with Session(engine) as db:
    db.add_all([
        User(identity="hr.admin@example.com", name="Hana Admin", role="admin", password_hash=hashed, active=True),
        User(identity="emp.one@example.com", name="Employee One", role="user", password_hash=hashed, active=True),
    ])
    db.commit()
engine.dispose()
