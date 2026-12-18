"""Disposable inbox helper using the public mail.tm API (handy for safe testing)."""
from __future__ import annotations

import json
import random
import string
import urllib.error
import urllib.request
from typing import Optional, Tuple

from .errors import MailError

ACCOUNT_FILE = "mailtm.json"


def _api(base: str, path: str, data=None, token: Optional[str] = None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(base + path, body, headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise MailError(f"mail.tm error: {exc}") from exc


def _rand(n: int) -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


def new_account(base: str, name: Optional[str] = None, path: str = ACCOUNT_FILE) -> str:
    try:
        domain = _api(base, "/domains")["hydra:member"][0]["domain"]
    except (KeyError, IndexError) as exc:
        raise MailError(f"mail.tm error: unexpected response ({exc})") from exc
    acc = {"address": f"{name or _rand(10)}@{domain}", "password": _rand(14)}
    _api(base, "/accounts", acc)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(acc, f)
    return acc["address"]


def fetch_latest(base: str, path: str = ACCOUNT_FILE) -> Optional[Tuple[str, str]]:
    try:
        with open(path, encoding="utf-8") as f:
            acc = json.load(f)
    except OSError as exc:
        raise MailError("No mail.tm account yet. Create one first.") from exc
    try:
        token = _api(base, "/token", acc)["token"]
        msgs = _api(base, "/messages", token=token)["hydra:member"]
        if not msgs:
            return None
        m = _api(base, "/messages/" + msgs[0]["id"], token=token)
        return m["subject"], m["text"]
    except KeyError as exc:
        raise MailError(f"mail.tm error: unexpected response ({exc})") from exc
