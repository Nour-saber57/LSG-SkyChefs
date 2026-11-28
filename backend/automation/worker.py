"""Automation worker.

Production: run one (or more) worker processes next to the web server::

    python -m backend.automation.worker            # runs until stopped
    python -m backend.automation.worker --once     # one pass (e.g. from cron)

Development: the API starts the same loop in a background thread when
RUN_AUTOMATION_IN_PROCESS=true (the default outside production).
"""

import argparse
import logging
import threading

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from . import delivery, scans  # noqa: F401  (registers job handlers)
from .jobs import enqueue, run_due_jobs

try:
    from .. import business_calendar
    from ..config import Settings, resolve_database_url
except ImportError:  # started from inside backend/ (legacy layout)
    import business_calendar
    from config import Settings, resolve_database_url

log = logging.getLogger("skychef.automation")


def schedule_periodic(session_factory) -> int:
    """Queue each periodic scan once per interval (safe across workers)."""
    now = business_calendar.now()
    created = 0
    with session_factory() as db:
        for kind, interval in scans.PERIODIC.items():
            if enqueue(db, kind, key=f"{kind}:{now // interval}", max_attempts=3):
                created += 1
        db.commit()
    return created


def tick(session_factory) -> dict:
    scheduled = schedule_periodic(session_factory)
    summary = run_due_jobs(session_factory)
    return {"scheduled": scheduled, **summary}


def start_background(session_factory, interval: int) -> threading.Event:
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                tick(session_factory)
            except Exception:  # noqa: BLE001 - keep the loop alive; errors are logged
                log.exception("Automation tick failed")
            stop.wait(interval)

    threading.Thread(target=loop, name="automation-worker", daemon=True).start()
    return stop


def main():
    parser = argparse.ArgumentParser(description="Run SkyChef automation jobs.")
    parser.add_argument("--once", action="store_true", help="Run a single pass and exit.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings()
    business_calendar.configure(settings.business_timezone)
    delivery.configure(settings)
    url = resolve_database_url(settings.database_url)
    engine = create_engine(url, connect_args={"timeout": 30} if url.startswith("sqlite") else {}, pool_pre_ping=True)
    factory = sessionmaker(engine, expire_on_commit=False)
    if args.once:
        print(tick(factory))
        return
    log.info("Automation worker started (every %ss)", settings.automation_interval_seconds)
    stop = threading.Event()
    try:
        while not stop.is_set():
            try:
                log.info("tick %s", tick(factory))
            except Exception:  # noqa: BLE001
                log.exception("Automation tick failed")
            stop.wait(settings.automation_interval_seconds)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
