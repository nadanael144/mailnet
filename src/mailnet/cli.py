"""Command line interface: ``mailnet <command>`` (or ``python -m mailnet``)."""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from typing import List, Optional, Tuple

from . import mailtm, notify
from .client import MailClient
from .config import Config
from .errors import MailError
from .metrics import format_summary, summarize
from .validators import is_valid_address

MENU = """
1) Send email (SMTP)
2) Fetch latest email (IMAP)
3) Create mail.tm address
4) Fetch latest (mail.tm)
5) Show timing statistics
0) Exit
> """


def credentials() -> Tuple[str, str]:
    user = os.getenv("MAIL_USER") or input("Gmail address: ").strip()
    password = os.getenv("MAIL_PASS") or getpass.getpass("App password: ")
    return user, password


def _print_timings(client: MailClient) -> None:
    for op, secs in client.last_timings.items():
        print(f"[time] {op}: {secs:.4f} s")


def do_send(client: MailClient, to=None, subject=None, body=None) -> int:
    user, password = credentials()
    to = to or input("To: ").strip()
    if not is_valid_address(to):
        print("[error] Invalid recipient address.")
        return 2
    subject = subject if subject is not None else input("Subject: ")
    if body is None:
        body = input("Body: ") if sys.stdin.isatty() else sys.stdin.read()
    try:
        client.send(to, subject or "(no subject)", body, user, password)
    except MailError as exc:
        print(f"[error] {exc}")
        _print_timings(client)
        return 1
    print("[ok] Email sent successfully.")
    _print_timings(client)
    return 0


def do_fetch(client: MailClient) -> int:
    user, password = credentials()
    try:
        msg = client.fetch(user, password)
    except MailError as exc:
        print(f"[error] {exc}")
        _print_timings(client)
        return 1
    if msg is None:
        print("[info] Mailbox is empty.")
    else:
        print(f"[ok] Latest email fetched.\nFrom:    {msg.sender}\nDate:    {msg.date}\n"
              f"Subject: {msg.subject}\n\n{msg.body}")
    _print_timings(client)
    return 0


def do_mailtm(cfg: Config, action: str, name: Optional[str] = None) -> int:
    try:
        if action == "new":
            print("mail.tm address:", mailtm.new_account(cfg.mailtm_api, name))
        else:
            result = mailtm.fetch_latest(cfg.mailtm_api)
            if result is None:
                print("[info] Mailbox is empty.")
            else:
                print(f"Subject: {result[0]}\n\n{result[1]}")
    except MailError as exc:
        print(f"[error] {exc}")
        return 1
    return 0


def menu(client: MailClient) -> int:
    while True:
        choice = input(MENU).strip()
        if choice == "1":
            do_send(client)
        elif choice == "2":
            do_fetch(client)
        elif choice == "3":
            do_mailtm(client.cfg, "new", input("Name (optional): ").strip() or None)
        elif choice == "4":
            do_mailtm(client.cfg, "fetch")
        elif choice == "5":
            print(format_summary(summarize(client.cfg.metrics_file)))
        elif choice == "0":
            return 0
        else:
            print("[error] Invalid choice.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mailnet", description="SMTP/IMAP email client with a TCP notification server.")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("server", help="run the notification server")
    s.add_argument("--host", default=None)
    s.add_argument("--port", type=int, default=None)
    s.add_argument("--no-popup", action="store_true", help="disable desktop pop-ups")
    m = sub.add_parser("send", help="send an email over SMTP")
    m.add_argument("--to")
    m.add_argument("--subject")
    m.add_argument("--body", help="message text (default: prompt, or stdin when piped)")
    sub.add_parser("fetch", help="fetch the latest email over IMAP")
    t = sub.add_parser("mailtm", help="disposable mail.tm inbox")
    t.add_argument("action", choices=["new", "fetch"])
    t.add_argument("--name")
    sub.add_parser("stats", help="show timing statistics from the CSV log")
    sub.add_parser("gui", help="open the tkinter GUI")
    sub.add_parser("menu", help="interactive text menu (default)")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.from_env()
    client = MailClient(cfg)
    cmd = args.cmd or "menu"
    try:
        if cmd == "server":
            return notify.serve(args.host or cfg.notify_host, args.port or cfg.notify_port, not args.no_popup)
        if cmd == "send":
            return do_send(client, args.to, args.subject, args.body)
        if cmd == "fetch":
            return do_fetch(client)
        if cmd == "mailtm":
            return do_mailtm(cfg, args.action, args.name)
        if cmd == "stats":
            print(format_summary(summarize(cfg.metrics_file)))
            return 0
        if cmd == "gui":
            from .gui import gui

            gui()
            return 0
        return menu(client)
    except (KeyboardInterrupt, EOFError):
        print()
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
