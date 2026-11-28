"""Imports every model module so ``Base.metadata`` knows all tables.

Used by Alembic autogenerate and by tests that need the full schema.
"""

try:
    from . import audit, documents, notifications, policies  # noqa: F401
    from .automation import jobs  # noqa: F401
    from .courses import activities, dashboard  # noqa: F401
    from .database import Base  # noqa: F401
    from .hr_requests import models as hr_request_models  # noqa: F401
    from .hr_services import holidays, salary  # noqa: F401
    from .insurance import changing, insuranceRequest  # noqa: F401
except ImportError:  # started from inside backend/ (legacy layout)
    import audit  # noqa: F401
    import documents  # noqa: F401
    import notifications  # noqa: F401
    import policies  # noqa: F401
    from automation import jobs  # noqa: F401
    from courses import activities, dashboard  # noqa: F401
    from database import Base  # noqa: F401
    from hr_requests import models as hr_request_models  # noqa: F401
    from hr_services import holidays, salary  # noqa: F401
    from insurance import changing, insuranceRequest  # noqa: F401
