"""Minimal in-process domain event dispatcher.

Handlers run synchronously inside the caller's database transaction, so an
event and its side effects (in-app notifications, audit entries) are committed
or rolled back together. Time-based work (reminders, overdue checks) is not
handled here: it belongs to the persistent job runner planned in
docs/ARCHITECTURE.md, which will publish events through this same interface.

Event names follow ``<entity>.<action>``, for example ``request.created``.
"""

from collections import defaultdict
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

Handler = Callable[..., None]

_handlers: dict[str, list[Handler]] = defaultdict(list)


def on(event_name: str) -> Callable[[Handler], Handler]:
    """Register a handler: ``@on("request.created")``."""

    def register(handler: Handler) -> Handler:
        if handler not in _handlers[event_name]:
            _handlers[event_name].append(handler)
        return handler

    return register


def emit(db: Session, event_name: str, **payload: Any) -> None:
    for handler in list(_handlers.get(event_name, ())):
        handler(db, **payload)
