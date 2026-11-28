"""Password hashing, password rules and small security helpers."""

import hashlib
import re
import secrets

from pwdlib import PasswordHash
from sqlalchemy import delete
from sqlalchemy.orm import Session

try:
    from .database import LoginSession, User
    from .i18n import t
except ImportError:  # started from inside backend/ (legacy layout)
    from database import LoginSession, User
    from i18n import t

passwords = PasswordHash.recommended()

# Used when an account does not exist, so password verification still runs
# and response timing does not reveal which accounts exist.
DUMMY_HASH = passwords.hash(secrets.token_urlsafe(32))

COOKIE_NAME = "skychef_session"

# Letters and digits that cannot be confused with each other when an HR
# officer reads a temporary password to an employee.
_ALPHABET_LETTERS = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ"
_ALPHABET_DIGITS = "23456789"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def normalize_work_email(value: str) -> str:
    email = value.strip().casefold()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email):
        raise ValueError(t("v.email"))
    return email


def normalize_employee_number(value: str) -> str:
    number = value.strip().casefold()
    # The official format is not known yet: accept letters, digits and . _ -
    if not re.fullmatch(r"[0-9a-z][0-9a-z._-]{0,49}", number):
        raise ValueError(t("v.invalid"))
    return number


def normalize_phone(value: str) -> str:
    phone = re.sub(r"[\s-]", "", value.strip())
    if not re.fullmatch(r"\+?[0-9]{7,15}", phone):
        raise ValueError(t("invalid_phone"))
    return phone


def generate_temporary_password() -> str:
    """Random one-time password, e.g. ``Kp7x-R4mQ-z9aT``.

    Recommended instead of the national ID: it is not guessable from other
    records and is only valid until the first sign-in forces a change.
    """
    while True:
        chars = [secrets.choice(_ALPHABET_LETTERS + _ALPHABET_DIGITS) for _ in range(12)]
        value = "".join(chars)
        if any(c.isdigit() for c in value) and any(c.isalpha() for c in value):
            return f"{value[:4]}-{value[4:8]}-{value[8:]}"


def password_problems(password: str, user: User | None, min_length: int) -> list[str]:
    problems = []
    if len(password) < min_length:
        problems.append(t("password_too_short", min=min_length))
    if password.isdigit():
        # Blocks national ID numbers and other purely numeric secrets.
        problems.append(t("password_digits_only"))
    elif not (any(c.isdigit() for c in password) and any(c.isalpha() for c in password)):
        problems.append(t("password_needs_letter_and_digit"))
    if user is not None:
        lowered = password.strip().casefold()
        if lowered in {user.identity, (user.email or "").casefold()}:
            problems.append(t("password_matches_identity"))
    return problems


def revoke_sessions(db: Session, user_id: int, keep_token_hash: str | None = None) -> int:
    query = delete(LoginSession).where(LoginSession.user_id == user_id)
    if keep_token_hash:
        query = query.where(LoginSession.token_hash != keep_token_hash)
    return db.execute(query).rowcount or 0
