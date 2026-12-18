"""High-level client: runs an operation, times it and reports it to the notification server."""
from __future__ import annotations

from typing import Dict, Optional

from . import mail, notify
from .config import Config
from .errors import MailError
from .metrics import timed


class MailClient:
    def __init__(self, cfg: Optional[Config] = None):
        self.cfg = cfg or Config.from_env()
        self.last_timings: Dict[str, float] = {}

    def _notify(self, text: str) -> None:
        with timed("Notification TCP", self.cfg.metrics_file, always=True) as t:
            ok = notify.notify(self.cfg, text)
        self.last_timings["Notification TCP"] = t.elapsed
        if not ok:
            print("[warn] notification server unreachable")

    def send(self, to: str, subject: str, body: str, user: str, password: str) -> bool:
        self.last_timings = {}
        try:
            with timed("SMTP Send", self.cfg.metrics_file) as t:
                mail.send_email(self.cfg, user, password, to, subject, body)
        except MailError:
            self._notify(notify.SEND_FAILED)
            raise
        self.last_timings["SMTP Send"] = t.elapsed
        self._notify(notify.SENT)
        return True

    def fetch(self, user: str, password: str) -> Optional[mail.Message]:
        self.last_timings = {}
        try:
            with timed("IMAP Fetch", self.cfg.metrics_file) as t:
                msg = mail.fetch_latest(self.cfg, user, password)
        except MailError:
            self._notify(notify.RECEIVE_FAILED)
            raise
        self.last_timings["IMAP Fetch"] = t.elapsed
        if msg is not None:
            self._notify(notify.RECEIVED)
        return msg
