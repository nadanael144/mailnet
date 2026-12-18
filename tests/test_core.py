import smtplib
import threading
from email.message import EmailMessage

import pytest

from mailnet import mail, notify
from mailnet.client import MailClient
from mailnet.config import Config
from mailnet.errors import MailError
from mailnet.metrics import format_summary, record, summarize, timed
from mailnet.validators import is_valid_address


# ---------- validators ----------
@pytest.mark.parametrize("addr", ["a@b.co", "test@gmail.com", "first.last+tag@sub.example.org"])
def test_valid_addresses(addr):
    assert is_valid_address(addr)


@pytest.mark.parametrize("addr", ["", "plain", "a@b", "a b@c.com", "@x.com", "a@@b.com"])
def test_invalid_addresses(addr):
    assert not is_valid_address(addr)


# ---------- message parsing ----------
def _raw(plain=None, html=None, subject="Hi"):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "a@x.com", "b@y.com", subject
    if plain is not None:
        m.set_content(plain)
        if html is not None:
            m.add_alternative(html, subtype="html")
    else:
        m.set_content(html, subtype="html")
    return m.as_bytes()


def test_parse_prefers_plain():
    msg = mail.parse_message(_raw("hello", "<b>ignored</b>"))
    assert msg.body.strip() == "hello" and msg.sender == "a@x.com"


def test_parse_html_fallback_strips_tags():
    msg = mail.parse_message(_raw(html="<style>p{}</style><p>Hi&nbsp;<b>there</b></p>"))
    assert "Hi" in msg.body and "<" not in msg.body and "p{}" not in msg.body


def test_parse_non_ascii_subject_roundtrip():
    built = mail.build_message("a@x.com", "b@y.com", "مرحبا ✓", "نص")
    parsed = mail.parse_message(built.as_bytes())
    assert parsed.subject == "مرحبا ✓" and parsed.body.strip() == "نص"


# ---------- SMTP ----------
class FakeSMTP:
    instances = []
    fail = False

    def __init__(self, host, port, timeout=None, context=None):
        self.calls = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        self.calls.append("starttls")

    def login(self, user, pw):
        if FakeSMTP.fail:
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")
        self.calls.append(("login", user))

    def send_message(self, msg):
        self.calls.append(("send", msg["To"]))


@pytest.fixture(autouse=True)
def _reset_fake():
    FakeSMTP.instances, FakeSMTP.fail = [], False


def test_send_implicit_tls(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    mail.send_email(Config(), "me@x.com", "pw", "you@y.com", "s", "b")
    assert FakeSMTP.instances[0].calls == [("login", "me@x.com"), ("send", "you@y.com")]


def test_send_starttls_on_587(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    mail.send_email(Config(smtp_port=587), "me@x.com", "pw", "you@y.com", "s", "b")
    assert FakeSMTP.instances[0].calls[0] == "starttls"


def test_send_failure_raises_mailerror(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    FakeSMTP.fail = True
    with pytest.raises(MailError):
        mail.send_email(Config(), "me@x.com", "bad", "you@y.com", "s", "b")


# ---------- IMAP ----------
class FakeIMAP:
    def __init__(self, ids=(b"1 2",), raw=b"", readonly_seen=None):
        FakeIMAP.last = self
        self.ids, self.raw, self.logged_out, self.readonly = ids, FakeIMAP.raw, False, None

    raw = b""
    ids_data = b"1 2"

    def login(self, u, p):
        return "OK", []

    def select(self, box, readonly=False):
        self.readonly = readonly
        return "OK", [b"2"]

    def search(self, charset, crit):
        return "OK", [FakeIMAP.ids_data]

    def fetch(self, num, parts):
        self.fetched = num
        return "OK", [(b"2 (RFC822 {n}", FakeIMAP.raw), b")"]

    def logout(self):
        self.logged_out = True


def test_fetch_latest_is_readonly_and_picks_last(monkeypatch):
    import imaplib

    monkeypatch.setattr(imaplib, "IMAP4_SSL", lambda *a, **k: FakeIMAP())
    FakeIMAP.raw, FakeIMAP.ids_data = _raw("body", subject="newest"), b"1 2"
    msg = mail.fetch_latest(Config(), "u", "p")
    assert msg.subject == "newest"
    assert FakeIMAP.last.readonly is True and FakeIMAP.last.fetched == b"2"
    assert FakeIMAP.last.logged_out


def test_fetch_empty_mailbox(monkeypatch):
    import imaplib

    monkeypatch.setattr(imaplib, "IMAP4_SSL", lambda *a, **k: FakeIMAP())
    FakeIMAP.ids_data = b""
    assert mail.fetch_latest(Config(), "u", "p") is None


# ---------- notification protocol ----------
@pytest.fixture
def server():
    events = []
    srv = notify.NotificationServer(("127.0.0.1", 0), on_event=lambda *e: events.append(e))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, events
    srv.shutdown()
    srv.server_close()


def test_notify_roundtrip_and_labels(server):
    srv, events = server
    cfg = Config(notify_port=srv.server_address[1])
    for text in (notify.SENT, notify.RECEIVED, notify.SEND_FAILED, notify.RECEIVE_FAILED, "weird"):
        assert notify.notify(cfg, text)
    assert [e[0] for e in events] == ["SENT", "INBOX", "FAILURE", "FAILURE", "UNKNOWN"]


def test_notify_unreachable_returns_false():
    assert notify.notify(Config(notify_port=1), "x", timeout=0.5) is False


# ---------- metrics ----------
def test_metrics_record_summary_and_failure_not_logged(tmp_path):
    path = str(tmp_path / "m.csv")
    record(path, "A", 1.0)
    record(path, "A", 3.0)
    with timed("B", path):
        pass
    with pytest.raises(RuntimeError):
        with timed("C", path):
            raise RuntimeError
    stats = summarize(path)
    assert stats["A"]["mean"] == 2.0 and stats["A"]["n"] == 2
    assert "B" in stats and "C" not in stats
    assert "mean" in format_summary(stats)


# ---------- client integration ----------
def test_client_send_reports_to_server(server, monkeypatch, tmp_path):
    srv, events = server
    cfg = Config(notify_port=srv.server_address[1], metrics_file=str(tmp_path / "m.csv"))
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    client = MailClient(cfg)
    assert client.send("you@y.com", "s", "b", "me@x.com", "pw")
    assert events[-1][0] == "SENT"
    assert {"SMTP Send", "Notification TCP"} <= set(summarize(cfg.metrics_file))

    FakeSMTP.fail = True
    with pytest.raises(MailError):
        client.send("you@y.com", "s", "b", "me@x.com", "bad")
    assert events[-1][0] == "FAILURE"


def test_client_works_when_server_down(monkeypatch, tmp_path):
    cfg = Config(notify_port=1, metrics_file=str(tmp_path / "m.csv"))
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    assert MailClient(cfg).send("you@y.com", "s", "b", "me@x.com", "pw")
