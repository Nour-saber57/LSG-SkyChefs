"""External notification channels (email, SMS).

In-app notifications are always created. Copies by email or SMS are sent
by the worker through an adapter chosen by configuration:

* ``off``  – no copies are made (default until a provider is configured).
* ``log``  – development only: the message is recorded with status
  ``simulated``. It is NOT delivered and is never reported as delivered.
* ``smtp`` – email through the company's SMTP server (settings below).

An SMS provider has not been chosen yet; only ``off`` and ``log`` exist.
Copies are only sent to contact details that HR has validated.
"""

import logging
import smtplib
from email.message import EmailMessage

log = logging.getLogger("skychef.delivery")


class DeliveryError(Exception):
    pass


def mask(destination: str) -> str:
    if "@" in destination:
        name, _, domain = destination.partition("@")
        return f"{name[:2]}***@{domain}"
    return f"{destination[:3]}****{destination[-2:]}" if len(destination) > 5 else "****"


class LogAdapter:
    status = "simulated"

    def __init__(self, channel: str):
        self.channel = channel

    def send(self, destination: str, subject: str, body: str) -> str:
        # Content is not logged: it may contain private HR information.
        log.info("[simulated %s] to %s: %s", self.channel, mask(destination), subject[:80])
        return "simulated"


class SmtpAdapter:
    def __init__(self, settings):
        self.settings = settings

    def send(self, destination: str, subject: str, body: str) -> str:
        s = self.settings
        message = EmailMessage()
        message["From"] = s.smtp_from
        message["To"] = destination
        message["Subject"] = subject
        message.set_content(body)
        try:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as client:
                if s.smtp_starttls:
                    client.starttls()
                if s.smtp_username:
                    client.login(s.smtp_username, s.smtp_password.get_secret_value() if s.smtp_password else "")
                client.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            raise DeliveryError(str(error)) from error
        return "sent"


_settings = None


def configure(settings) -> None:
    global _settings
    _settings = settings


def channel_modes() -> dict[str, str]:
    if _settings is None:
        return {"email": "off", "sms": "off"}
    return {"email": _settings.email_delivery, "sms": _settings.sms_delivery}


def adapter_for(channel: str):
    mode = channel_modes().get(channel, "off")
    if mode == "log":
        return LogAdapter(channel)
    if mode == "smtp" and channel == "email":
        return SmtpAdapter(_settings)
    return None


def public_link(path: str | None) -> str:
    base = (_settings.public_base_url if _settings else "") or ""
    return f"{base.rstrip('/')}{path}" if base and path else ""
