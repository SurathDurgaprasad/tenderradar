"""SMTP sender STUB. It is permanently disabled: tenderradar never sends email.

Settings are read from environment variables so a future, explicitly approved
implementation has a place to start, but ``send`` always raises. smtplib is
deliberately not imported.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from email.message import EmailMessage


class EmailDisabledError(RuntimeError):
    pass


@dataclass
class SmtpSender:
    host: str = ""
    port: int = 587
    username: str = ""
    password: str = field(default="", repr=False)
    enabled: bool = field(default=False, init=False)

    @classmethod
    def from_env(cls) -> "SmtpSender":
        return cls(
            host=os.environ.get("TENDERRADAR_SMTP_HOST", ""),
            port=int(os.environ.get("TENDERRADAR_SMTP_PORT", "587") or 587),
            username=os.environ.get("TENDERRADAR_SMTP_USER", ""),
            password=os.environ.get("TENDERRADAR_SMTP_PASSWORD", ""),
        )

    def send(self, message: EmailMessage) -> None:
        raise EmailDisabledError(
            "Email sending is disabled in tenderradar. The digest email was written to a file only."
        )
