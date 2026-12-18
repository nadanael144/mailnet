# mailnet

A small, dependency-free **email client written with raw network protocols in mind**: it sends mail over
**SMTP+TLS**, reads mail over **IMAP+TLS**, reports every result to a local **TCP notification server**,
and **times every operation**. It ships with a command line, an interactive menu, a **tkinter GUI**,
optional **desktop push notifications**, a disposable **mail.tm** inbox helper, a test-suite, and a
[Wireshark analysis](docs/ANALYSIS.md) of the real traffic.

*Originally a networking course project; the standard library is all you need.*

## Features

- **SMTP send** — implicit TLS (465) or STARTTLS (587), certificate verification on, UTF-8/Arabic-safe headers and bodies
- **IMAP fetch** — latest message, opened **read-only** (`EXAMINE`) so nothing is marked as read; `text/plain` preferred, HTML stripped as fallback
- **TCP notification server** — threaded, loopback-only, replies `ACK`; labels `SENT` / `INBOX` / `FAILURE`
- **Metrics** — each operation is timed with `perf_counter`, logged to CSV, summarised with `mailnet stats`
- **Resilient** — network failures become clean errors; the client keeps working if the notification server is down
- **GUI** — Compose / Inbox / Account pages, background threads (never freezes), input validation, keyboard shortcuts
- **Desktop pop-ups** — via [`plyer`](https://pypi.org/project/plyer/) if installed (optional)
- **Tested** — 22 unit/integration tests (fake SMTP/IMAP, real socket server), CI on Python 3.9–3.12

## Architecture

```mermaid
flowchart LR
    CLI[cli.py / gui.py] --> C[MailClient]
    C -->|SMTP over TLS :465| S[(SMTP server)]
    C -->|IMAP over TLS :993| I[(IMAP server)]
    C -->|timing| M[(measurements.csv)]
    C -->|TCP :9999 text msg| N[Notification server]
    N -->|ACK| C
    N --> P[console log + desktop pop-up]
```

```
src/mailnet/
  config.py      settings from environment variables
  mail.py        SMTP send / IMAP fetch / message parsing
  notify.py      notification client + threaded server
  metrics.py     timing context manager, CSV log, statistics
  client.py      MailClient: operation + timing + notification
  mailtm.py      disposable inbox helper (mail.tm API)
  cli.py         command line + interactive menu
  gui.py         tkinter interface
tests/           pytest suite
docs/ANALYSIS.md Wireshark capture analysis and performance results
```

## Quick start

```bash
pip install -e .            # or: pip install -e ".[popup]" for desktop pop-ups
```

Use a **throw-away Gmail account** with 2-Step Verification and an
[App Password](https://myaccount.google.com/apppasswords) — never your real password.

```bash
export MAIL_USER="you@gmail.com"
export MAIL_PASS="your-app-password"      # PowerShell: $env:MAIL_USER = "..."

mailnet server                            # terminal 1: notification server
mailnet send --to friend@example.com --subject "Hi" --body "Hello!"
mailnet fetch                             # latest message
mailnet stats                             # timing statistics
mailnet gui                               # graphical client
mailnet                                   # interactive menu
```

If `MAIL_USER` / `MAIL_PASS` are not set, you are prompted (password hidden). Credentials are never
written to disk. Without installing, use `PYTHONPATH=src python -m mailnet ...`.

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `MAIL_USER`, `MAIL_PASS` | – | account address and App Password |
| `SMTP_HOST`, `SMTP_PORT` | `smtp.gmail.com`, `465` | 465 = TLS, other (e.g. 587) = STARTTLS |
| `IMAP_HOST`, `IMAP_PORT` | `imap.gmail.com`, `993` | IMAP over TLS |
| `NOTIFY_HOST`, `NOTIFY_PORT` | `127.0.0.1`, `9999` | notification server |
| `MAIL_TIMEOUT` | `20` | socket timeout (s) |
| `METRICS_FILE` | `measurements.csv` | timing log |

## Notification protocol

One TCP connection per event, one UTF-8 text message, reply `ACK`:

| Client sends | Server prints |
|---|---|
| `Email Sent Successfully` | `SENT` |
| `Email Received Successfully` | `INBOX` |
| `Email Sending Failed` / `Email Receiving Failed` | `FAILURE` |

## What the traffic looks like

A single SMTP send is **39 packets / 11 KB** to deliver a 375-byte message; an IMAP fetch is **36 packets /
11.7 KB**. Time is dominated by TCP + TLS handshakes and authentication, not payload.
Full packet-level walk-through, tables and how to decrypt TLS in Wireshark: **[docs/ANALYSIS.md](docs/ANALYSIS.md)**.

## Development

```bash
pip install -e ".[dev]"
pytest
```

## Security notes

- TLS certificates are verified (`ssl.create_default_context()`).
- The notification server binds to loopback only and its traffic is plain text — do not expose it.
- Capture files and TLS key logs contain credentials; they are git-ignored. Keep it that way.
- `mailtm.json` stores a disposable mail.tm password in plain text (throw-away inbox only).

## License

MIT — see [LICENSE](LICENSE).
