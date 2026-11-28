"""Create a migrated database with synthetic accounts for end-to-end tests."""

import sys
import time

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.config import resolve_database_url
from backend.database import Department, User
from backend.migrate import run_migrations
from backend.policies import AppSetting
from backend.security import passwords

url = resolve_database_url(sys.argv[1])
engine = create_engine(url)
run_migrations(engine, backup=False)
hashed = passwords.hash("Synthetic-Pass-1234")
with Session(engine) as db:
    operations = db.scalar(select(Department.id).where(Department.name == "العمليات"))
    catering = db.scalar(select(Department.id).where(Department.name == "التموين"))
    db.add_all([
        User(identity="hr.admin@example.com", name="هناء المسؤولة", role="admin", password_hash=hashed, active=True),
        User(identity="e1001", name="أحمد محمود", role="user", password_hash=hashed, active=True, department_id=operations,
             job_title="مشرف عمليات"),
        User(identity="e1002", name="سارة علي", role="user", password_hash=hashed, active=True, department_id=catering),
        # Every day is a working day so the run does not depend on today's date;
        # the test switches the weekend rule back on to check it.
        AppSetting(key="working_days", value=[0, 1, 2, 3, 4, 5, 6], updated_at=int(time.time())),
    ])
    db.commit()
engine.dispose()
