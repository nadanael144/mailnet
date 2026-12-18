"""Low-level SMTP (send) and IMAP (receive) operations over TLS."""
from __future__ import annotations

import html
import imaplib
import re
import smtplib
import ssl
from contextlib import suppress
from dataclasses import dataclass
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Optional

from .config import Config
from .errors import MailError


@dataclass(frozen=True)
class Message:
    subject: str
    sender: str
    date: str
    body: str


def build_message(sender: str, to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid()
    msg.set_content(body, charset="utf-8")
    return msg


def send_email(cfg: Config, user: str, password: str, to: str, subject: str, body: str) -> None:
    """Send a plain-text email. Port 465 = implicit TLS, anything else = STARTTLS."""
    msg = build_message(user, to, subject, body)
    ctx = ssl.create_default_context()
    try:
        if cfg.smtp_port == 465:
            server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=cfg.timeout, context=ctx)
        else:
            server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=cfg.timeout)
        with server:
            if cfg.smtp_port != 465:
                server.starttls(context=ctx)
            server.login(user, password)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(f"SMTP error: {exc}") from exc


def _strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", html.unescape(text)).strip()


def parse_message(raw: bytes) -> Message:
    """Parse RFC 822 bytes; prefers text/plain, falls back to stripped text/html."""
    msg = message_from_bytes(raw, policy=policy.default)
    part = msg.get_body(preferencelist=("plain", "html"))
    body = ""
    if part is not None:
        body = part.get_content()
        if part.get_content_type() == "text/html":
            body = _strip_html(body)
    return Message(
        subject=str(msg.get("Subject", "")),
        sender=str(msg.get("From", "")),
        date=str(msg.get("Date", "")),
        body=body,
    )


def fetch_latest(cfg: Config, user: str, password: str) -> Optional[Message]:
    """Return the newest INBOX message, or None if the mailbox is empty.

    The mailbox is opened read-only (IMAP EXAMINE), so nothing is marked as read.
    """
    ctx = ssl.create_default_context()
    conn = None
    try:
        conn = imaplib.IMAP4_SSL(cfg.imap_host, cfg.imap_port, timeout=cfg.timeout, ssl_context=ctx)
        conn.login(user, password)
        status, _ = conn.select("INBOX", readonly=True)
        if status != "OK":
            raise MailError("Could not open the inbox.")
        status, data = conn.search(None, "ALL")
        if status != "OK":
            raise MailError("Could not search the inbox.")
        ids = data[0].split()
        if not ids:
            return None
        status, data = conn.fetch(ids[-1], "(RFC822)")
        if status != "OK":
            raise MailError("Could not fetch the latest message.")
        raw = next(item[1] for item in data if isinstance(item, tuple))
        return parse_message(raw)
    except (imaplib.IMAP4.error, OSError) as exc:
        raise MailError(f"IMAP error: {exc}") from exc
    finally:
        if conn is not None:
            with suppress(Exception):
                conn.logout()
