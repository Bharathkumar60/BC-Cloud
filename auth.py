"""BC Cloud login: User ID + password, locked to one PC.

The PC logs in once, the server ties the User ID to this PC's machine id and
returns a token. The token is checked on every start and in the background.
The "server" is a Google Apps Script web app on RD's own Google Sheet
(google-sheet/Code.gs); its address comes from "auth_url" in the update list.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

import msgviews
import notifystyles
import updater as up

AUTH_FILE = up.ROOT / "auth.json"
LOCK_FILE = up.ROOT / "lock.url"
MESSAGES_FILE = up.ROOT / "messages.json"
OFFLINE_GRACE_DAYS = 3          # keep working this long without internet after the last good check
# Built in, so deleting lock.url or blocking GitHub does not unlock BC Cloud.
BUILTIN_AUTH_URL = "https://script.google.com/macros/s/AKfycbzCqm7b4DespFyx2fR4CB2ppBpEJGRIyKPLjZ4d5-CuK2JMMC635xz0Mb6jk84hotMH/exec"

log = logging.getLogger("bccloud.auth")


@dataclass
class Session:
    token: str
    user_id: str
    name: str = ""
    bank: str = ""
    last_ok: float = 0.0
    login_at: float = 0.0        # when the password was last typed on this PC
    must_change: bool = False    # logged in with the default password: choose an own one first
    mobile: str = ""             # for the Profile page, when the server sends them
    district: str = ""
    region: str = ""
    admin: bool = False          # RD's own User ID: SBI Kiosk opens without the bank software


DETAILS = ("mobile", "district", "region")


def _details(s: Session, d: dict) -> None:
    for k in DETAILS:
        if k in d:
            setattr(s, k, str(d[k] or ""))
    s.admin = d.get("admin") is True         # only while the server says so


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
        s = Session(d["token"], d.get("user_id", ""), d.get("name", ""), d.get("bank", ""),
                    float(d.get("last_ok", 0)), float(d.get("login_at", 0)), bool(d.get("must_change")))
        _details(s, d)
        return s
    except (OSError, ValueError, KeyError):
        return None


def save(s: Session) -> None:
    up.ROOT.mkdir(parents=True, exist_ok=True)
    tmp = AUTH_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"token": s.token, "user_id": s.user_id, "name": s.name, "bank": s.bank,
                               "last_ok": s.last_ok, "login_at": s.login_at, "must_change": s.must_change,
                               **{k: getattr(s, k) for k in DETAILS}, "admin": s.admin,
                               "machine_id": machine_id()}), encoding="utf-8")
    os.replace(tmp, AUTH_FILE)


def logout() -> None:
    for _ in range(20):
        try:
            AUTH_FILE.unlink()
            return
        except FileNotFoundError:
            return
        except OSError as e:                 # Windows: another thread is reading it just now
            err = e
            time.sleep(0.05)
    log.warning("saved login not removed: %s", err)


def signed_in() -> bool:
    """A CSP has logged in on this PC and was not logged out or blocked since (works without internet)."""
    s = load()
    return bool(s and not s.must_change)


def may_open(session: Optional[Session]) -> bool:
    """May a desktop icon open its page now? Yes when BC Cloud is unlocked; while it is still starting, the saved
    login counts for as long as BC Cloud itself would accept it without internet."""
    if session:
        return True
    s = load()
    return bool(s and not s.must_change and login_mode() == "once"
                and time.time() - s.last_ok < OFFLINE_GRACE_DAYS * 86400)


# ---------------------------------------------------------------- server calls

def _call(url: str, body: dict) -> dict:
    """POST to the Google Apps Script web app. Google answers with a redirect that
    urllib follows as GET; the JSON comes back with status 200 even for a refusal."""
    data = json.dumps({**body, "machine_id": machine_id(), "app_version": up.APP_VERSION}).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"User-Agent": up.USER_AGENT, "Content-Type": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            raise Offline(str(e)) from None
        if d.get("ok"):
            return d
        if d.get("retry") and attempt < 2:
            time.sleep(2 + attempt * 3)
            continue
        if d.get("retry"):
            raise Offline(d.get("message", "server busy"))
        raise AuthError(d.get("message") or "Login refused", relogin=bool(d.get("relogin")))
    raise Offline("server busy")


def _remember_messages(d: dict) -> None:
    msgs = d.get("messages")
    if isinstance(msgs, list):
        try:
            up.ROOT.mkdir(parents=True, exist_ok=True)
            MESSAGES_FILE.write_text(json.dumps(msgs, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def cached_messages() -> list:
    try:
        d = json.loads(MESSAGES_FILE.read_text("utf-8"))
        return notifystyles.decode(d) if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def login(url: str, user_id: str, password: str) -> Session:
    d = _call(url, {"action": "login", "user_id": user_id.strip(), "password": password, "pc_name": pc_name()})
    s = Session(d["token"], d.get("user_id", user_id.strip()), d.get("name", ""), d.get("bank", ""), time.time(),
                time.time(), bool(d.get("must_change")))
    _details(s, d)
    save(s)
    _remember_messages(d)
    return s


def change_password(url: str, s: Session, new_password: str, old_password: Optional[str] = None) -> Session:
    """Set the agent's own password. Raises AuthError (with the server's reason) or Offline."""
    body = {"action": "changepass", "user_id": s.user_id, "token": s.token, "new_password": new_password}
    if old_password is not None:
        body["old_password"] = old_password
    d = _call(url, body)
    s.token, s.must_change, s.last_ok, s.login_at = d["token"], False, time.time(), time.time()
    save(s)
    return s


def logout_request(url: str, s: Session, op: str) -> str:
    """Log out only with the admin's permission. op: ask / state / done (logged out now).
    Answer: "w" waiting for the admin, "y" allowed, "n" refused, "" nothing asked. Raises AuthError or Offline."""
    return str(_call(url, {"action": "logout", "op": op, "user_id": s.user_id, "token": s.token,
                           "pc_name": pc_name()}).get("state") or "")


def verify(url: str, s: Session) -> Session:
    """Ask the sheet whether this PC may still use BC Cloud. Raises AuthError or Offline."""
    d = _call(url, {"action": "check", "user_id": s.user_id, "token": s.token})
    s.name, s.bank, s.last_ok = d.get("name", s.name), d.get("bank", s.bank), time.time()
    s.must_change = bool(d.get("must_change"))
    _details(s, d)
    save(s)
    _remember_messages(d)
    return s


device_report = ""                       # which devices are plugged in (devices.for_server), kept up to date by the window


needs_report: Optional[str] = None       # what is missing, old or broken here (remoteinstall.py), None = not looked yet
install_request = ""                     # the admin pressed "Install now" for this PC: the number of the request
install_only: tuple = ()                 # … and the software the admin chose; empty = all this PC needs


def fetch_messages(url: str) -> list:
    """Quick poll for admin notices (no login check). Raises Offline / AuthError."""
    global install_request, install_only
    s = load()
    body = {"action": "messages"}
    if s:
        body["user_id"] = s.user_id               # "online now" heartbeat for the admin page (cache only)
        import lockui
        body["views"] = msgviews.for_server(lockui.popped_ids(), cached_messages())    # notification report
        body["devices"] = device_report
        if needs_report is not None:
            body["needs"] = needs_report
            body["pick"] = 1                      # this BC Cloud can install only the software the admin chose
    d = _call(url, body)
    install_only = tuple(x for x in str(d.get("only") or "").split(",") if x)[:20]
    install_request = str(d.get("install") or "")[:20]
    _remember_messages(d)
    return cached_messages()


NO_INTERNET = "No internet. Connect to the internet and log in again."


def resume(url: str) -> tuple[Optional[Session], str]:
    """At start-up: (session, message). session None = show the login screen with message."""
    s = load()
    if not s:
        return None, ""
    mode = login_mode()
    if mode == "always":
        return None, ""                      # password on every start (saved login still feeds pop-ups)
    if mode == "daily" and time.strftime("%Y%m%d", time.localtime(s.login_at)) != time.strftime("%Y%m%d"):
        return None, ""
    try:
        return verify(url, s), ""
    except AuthError as e:
        log.warning("session refused: %s", e)
        if e.relogin:
            logout()
        return None, str(e)
    except Offline as e:
        log.warning("login server not reachable: %s", e)
        if time.time() - s.last_ok < OFFLINE_GRACE_DAYS * 86400:
            return s, ""
        return None, NO_INTERNET


# ---------------------------------------------------------------- is the lock switched on?

def lock_url(manifest_data: dict) -> str:
    """The login web app address from the update list. Once a PC has seen it, it is
    remembered, so taking it out of the list (or blocking GitHub) does not unlock BC Cloud."""
    url = str((manifest_data or {}).get("auth_url") or "").strip()
    if url.startswith("https://script.google.com/"):
        try:
            up.ROOT.mkdir(parents=True, exist_ok=True)
            LOCK_FILE.write_text(url, encoding="utf-8")
        except OSError:
            pass
        return url
    try:
        saved = LOCK_FILE.read_text("utf-8").strip()
    except OSError:
        saved = ""
    return saved if saved.startswith("https://script.google.com/") else BUILTIN_AUTH_URL


LOGIN_MODE_FILE = up.ROOT / "login_mode.txt"
LOGIN_MODES = ("always", "daily", "once")


def login_mode(manifest_data: Optional[dict] = None) -> str:
    """How often the main window asks for the password: always / daily / once (per PC).
    Set by "login_mode" in the update list and remembered on the PC."""
    mode = str((manifest_data or {}).get("login_mode") or "").strip().lower()
    if mode in LOGIN_MODES:
        try:
            up.ROOT.mkdir(parents=True, exist_ok=True)
            LOGIN_MODE_FILE.write_text(mode, encoding="utf-8")
        except OSError:
            pass
        return mode
    try:
        mode = LOGIN_MODE_FILE.read_text("utf-8").strip().lower()
    except OSError:
        mode = ""
    return mode if mode in LOGIN_MODES else "once"


# ---------------------------------------------------------------- activity report for the admin page
REPORT_QUEUE = up.ROOT / "report_queue.json"
_queue_lock, _send_lock = threading.Lock(), threading.Lock()       # the file; one sender at a time, or events go twice


def queue_event(kind: str, item: str = "", version: str = "", ok: bool = True, detail: str = "",
                rating: int = 0) -> None:
    """Remember one event (open / install / uninstall / rating / feedback); sent with flush_events()."""
    with _queue_lock:
        _queue(kind, item, version, ok, detail, rating)


def _queue(kind: str, item: str, version: str, ok: bool, detail: str, rating: int) -> None:
    try:
        q = json.loads(REPORT_QUEUE.read_text("utf-8"))
        if not isinstance(q, list):
            q = []
    except (OSError, ValueError):
        q = []
    q.append({"t": int(time.time()), "type": kind, "item": item[:80], "ver": version[:40], "ok": bool(ok),
              "detail": detail[:900], "rating": int(rating)})
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        REPORT_QUEUE.write_text(json.dumps(q[-200:]), encoding="utf-8")
    except OSError:
        pass


def flush_events(url: str, s: "Session") -> None:
    """Send queued events (keeps them when offline). Runs in a worker thread."""
    if not url or not s:
        return
    with _send_lock:
        _flush(url, s)


def _flush(url: str, s: "Session") -> None:
    try:
        q = json.loads(REPORT_QUEUE.read_text("utf-8"))
    except (OSError, ValueError):
        return
    if not q:
        return
    try:
        _call(url, {"action": "report", "user_id": s.user_id, "token": s.token, "pc_name": pc_name(),
                    "events": q[:50]})
    except Offline:
        return
    except AuthError as e:
        up.log.warning("report refused: %s", e)
        return
    with _queue_lock:
        try:
            rest = json.loads(REPORT_QUEUE.read_text("utf-8"))[len(q[:50]):]
            REPORT_QUEUE.write_text(json.dumps(rest), encoding="utf-8")
        except (OSError, ValueError):
            pass
