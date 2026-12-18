"""Runtime configuration, read from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465          # 465 = implicit TLS, 587 = STARTTLS
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    notify_host: str = "127.0.0.1"
    notify_port: int = 9999
    timeout: float = 20.0
    metrics_file: str = "measurements.csv"
    mailtm_api: str = "https://api.mail.tm"

    @classmethod
    def from_env(cls) -> "Config":
        env = os.environ.get
        return cls(
            smtp_host=env("SMTP_HOST", cls.smtp_host),
            smtp_port=int(env("SMTP_PORT", cls.smtp_port)),
            imap_host=env("IMAP_HOST", cls.imap_host),
            imap_port=int(env("IMAP_PORT", cls.imap_port)),
            notify_host=env("NOTIFY_HOST", cls.notify_host),
            notify_port=int(env("NOTIFY_PORT", cls.notify_port)),
            timeout=float(env("MAIL_TIMEOUT", cls.timeout)),
            metrics_file=env("METRICS_FILE", cls.metrics_file),
            mailtm_api=env("MAILTM_API", cls.mailtm_api),
        )
