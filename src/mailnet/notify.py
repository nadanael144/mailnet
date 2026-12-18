"""TCP notification protocol: a tiny client and a threaded server.

Every send/receive result is reported to the server as one short UTF-8 text
message on its own TCP connection. The server replies with ``ACK``.
"""
from __future__ import annotations

import os
import socket
import socketserver
from datetime import datetime
from typing import Callable, Optional, Tuple

from .config import Config

SENT = "Email Sent Successfully"
RECEIVED = "Email Received Successfully"
SEND_FAILED = "Email Sending Failed"
RECEIVE_FAILED = "Email Receiving Failed"

LABELS = {
    SENT: "SENT",
    RECEIVED: "INBOX",
    SEND_FAILED: "FAILURE",
    RECEIVE_FAILED: "FAILURE",
}

EventCallback = Callable[[str, str, Tuple[str, int]], None]


def notify(cfg: Config, text: str, timeout: float = 2.0) -> bool:
    """Send one notification. Returns False (never raises) if the server is unreachable."""
    try:
        with socket.create_connection((cfg.notify_host, cfg.notify_port), timeout=timeout) as s:
            s.sendall(text.encode("utf-8"))
            s.recv(16)
        return True
    except OSError:
        return False


def desktop_popup(title: str, message: str) -> None:
    """Optional desktop push notification through plyer (silently skipped if missing)."""
    try:
        from plyer import notification

        notification.notify(title=title, message=message[:200], timeout=5)
    except Exception:
        pass


def print_event(label: str, text: str, addr: Tuple[str, int]) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] {label:<8} | {text} (from {addr[0]}:{addr[1]})", flush=True)


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(5)
        try:
            text = self.request.recv(1024).decode("utf-8", errors="replace").strip()
            if text:
                label = LABELS.get(text, "UNKNOWN")
                self.server.on_event(label, text, self.client_address)  # type: ignore[attr-defined]
                if self.server.popup:  # type: ignore[attr-defined]
                    desktop_popup("Mailer", text)
                self.request.sendall(b"ACK")
        except OSError as exc:
            print(f"[error] client {self.client_address}: {exc}", flush=True)


class NotificationServer(socketserver.ThreadingTCPServer):
    """One thread per connection; binds to loopback by default."""

    allow_reuse_address = os.name != "nt"   # SO_REUSEADDR has different semantics on Windows
    daemon_threads = True

    def __init__(self, address=("127.0.0.1", 9999), on_event: Optional[EventCallback] = None,
                 popup: bool = False):
        super().__init__(address, _Handler)
        self.on_event = on_event or print_event
        self.popup = popup


def serve(host: str, port: int, popup: bool = True) -> int:
    try:
        server = NotificationServer((host, port), popup=popup)
    except OSError as exc:
        print(f"Cannot bind {host}:{port}: {exc}")
        return 1
    with server:
        print(f"Notification server listening on {host}:{port} (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
    return 0
