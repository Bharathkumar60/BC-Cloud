"""BC Cloud login: User ID + password, locked to one PC.

The PC logs in once, the server ties the User ID to this PC's machine id and
returns a token. The token is checked on every start and in the background.
Installers and the update list come from the server only with a valid token.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

import updater as up

SERVER = "https://bccloud.rddzyns.com"
AUTH_FILE = up.ROOT / "auth.json"
OFFLINE_GRACE_DAYS = 7          # keep working this long without internet after the last good check

log = logging.getLogger("bccloud.auth")


@dataclass
class Session:
    token: str
    user_id: str
    name: str = ""
    bank: str = ""
    last_ok: float = 0.0


class AuthError(Exception):
    """Server said no (wrong password, blocked, other PC). `relogin` = ask for the password again."""

    def __init__(self, message: str, relogin: bool = True):
        super().__init__(message)
        self.relogin = relogin


class Offline(Exception):
    pass


def machine_id() -> str:
    """Stable id of this Windows install (MachineGuid), hashed so the raw value never leaves the PC."""
    raw = ""
    if up.IS_WINDOWS:
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                               winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
            raw = str(winreg.QueryValueEx(k, "MachineGuid")[0])
            winreg.CloseKey(k)
        except OSError as e:
            log.warning("MachineGuid unreadable: %s", e)
    if not raw:
        raw = platform.node() + "|" + os.environ.get("PROCESSOR_IDENTIFIER", "")
    return hashlib.sha256(("bc-cloud|" + raw.strip().lower()).encode()).hexdigest()


def pc_name() -> str:
    return (os.environ.get("COMPUTERNAME") or platform.node() or "")[:60]


# ---------------------------------------------------------------- stored session

def load() -> Optional[Session]:
    try:
        d = json.loads(AUTH_FILE.read_text("utf-8"))
        if d.get("machine_id") != machine_id() or not d.get("token"):
            return None                      # copied from another PC
        return Session(d["token"], d.get("user_id", ""), d.get("name", ""), d.get("bank", ""),
                       float(d.get("last_ok", 0)))
    except (OSError, ValueError, KeyError):
        return None


def save(s: Session) -> None:
    up.ROOT.mkdir(parents=True, exist_ok=True)
    tmp = AUTH_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"token": s.token, "user_id": s.user_id, "name": s.name, "bank": s.bank,
                               "last_ok": s.last_ok, "machine_id": machine_id()}), encoding="utf-8")
    os.replace(tmp, AUTH_FILE)


def logout() -> None:
    try:
        AUTH_FILE.unlink()
    except OSError:
        pass
    up.set_server_auth(None)


# ---------------------------------------------------------------- server calls

def _call(path: str, body: Optional[dict] = None, token: str = "") -> dict:
    headers = {"User-Agent": up.USER_AGENT, "X-App-Version": up.APP_VERSION, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-Machine-Id"] = machine_id()
    req = urllib.request.Request(SERVER + path, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read().decode("utf-8"))
        except ValueError:
            d = {}
        if e.code in (400, 401, 403, 409, 429):
            raise AuthError(d.get("message") or f"Login refused ({e.code})",
                            relogin=e.code != 429) from None
        raise Offline(f"server error {e.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise Offline(str(e)) from None


def login(user_id: str, password: str) -> Session:
    d = _call("/api/login.php", {"user_id": user_id.strip(), "password": password, "machine_id": machine_id(),
                                 "pc_name": pc_name(), "app_version": up.APP_VERSION})
    if not d.get("ok"):
        raise AuthError(d.get("message") or "Login failed")
    s = Session(d["token"], d.get("user_id", user_id), d.get("name", ""), d.get("bank", ""), time.time())
    save(s)
    up.set_server_auth(SERVER, s.token, machine_id())
    return s


def verify(s: Session) -> Session:
    """Ask the server whether this PC may still use BC Cloud.
    Raises AuthError (blocked / moved / expired) or Offline."""
    d = _call("/api/check.php", token=s.token)
    if not d.get("ok"):
        raise AuthError(d.get("message") or "Please log in again")
    s.name, s.bank, s.last_ok = d.get("name", s.name), d.get("bank", s.bank), time.time()
    save(s)
    up.set_server_auth(SERVER, s.token, machine_id())
    return s


def resume() -> tuple[Optional[Session], str]:
    """At start-up: (session, message). session None = show the login screen with message."""
    s = load()
    if not s:
        return None, ""
    try:
        return verify(s), ""
    except AuthError as e:
        log.warning("session refused: %s", e)
        if e.relogin:
            logout()
        return None, str(e)
    except Offline as e:
        log.warning("login server not reachable: %s", e)
        if time.time() - s.last_ok < OFFLINE_GRACE_DAYS * 86400:
            up.set_server_auth(SERVER, s.token, machine_id())
            return s, ""
        return None, "No internet. Connect to the internet and log in again."
