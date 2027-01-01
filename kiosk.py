"""SBI Kiosk window: the bank's site in its own Edge (or Chrome) window, apart from the agent's normal browser.

* Own profile folder: cookies, history, cache and typed data live only there. BC Cloud deletes the folder as
  soon as the window is closed and again before it opens, so every opening starts clean. A browser that stays behind
  without a window (it would keep the old cookies) is ended first. The agent's normal Edge / Chrome is untouched.
* Only bank addresses open: everything not in the allow list is sent to a proxy address on this PC that
  refuses it. If BC Cloud is not running, nothing answers there, so other sites still do not open.
  Addresses on this PC (Morpho / Mantra RD service, PeriServices, printers) always work.
* Password saving and autofill are off in that profile. BC Cloud never reads what is typed on the bank
  pages; the refusing proxy only notes the NAME of a blocked site (to learn what the bank page needs).
* Launched from a .lnk through explorer.exe, so the browser runs as the agent (not elevated like BC Cloud).
  desklinks.py keeps that .lnk and opens it only when a CSP is logged in.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import updater as up

DIR = up.ROOT / "kiosk"
PROFILE = DIR / "profile"
BLOCKED_LOG = up.LOGS / "kiosk_blocked.log"
PROXY_PORT = 47831                     # 127.0.0.1 only
DEFAULT_URL = "https://fi.sbi.bank.in/unifyapp/login/"
DEFAULT_ALLOW = ["*.sbi.bank.in", "sbi.bank.in", "*.sbi.co.in", "sbi.co.in", "*.onlinesbi.sbi", "*.sbi"]
LOCAL = ["localhost", "127.0.0.1", "[::1]"]   # bank page talks to device services here
# "block" mode: every site opens (so whatever the bank portal needs keeps working) except these
DEFAULT_BLOCK = ["youtube.com", "youtu.be", "googlevideo.com", "mail.google.com", "gmail.com", "facebook.com",
                 "instagram.com", "whatsapp.com", "twitter.com", "x.com", "netflix.com", "hotstar.com",
                 "primevideo.com", "jiocinema.com", "outlook.live.com", "mail.yahoo.com", "telegram.org",
                 "snapchat.com", "sharechat.com", "dream11.com", "chatgpt.com"]


def settings(m: "up.Manifest", user_id: str) -> dict | None:
    """The kiosk window settings from the update list, or None when this agent does not get it yet.
    "kiosk_window": {"url": ..., "allow": [...], "testers": [...]} (no testers = everyone)."""
    k = (m.raw or {}).get("kiosk_window") if m else None
    if not isinstance(k, dict) or k.get("off"):
        return None
    testers = {str(t).strip().upper() for t in k.get("testers") or []}
    if testers and (user_id or "").strip().upper() not in testers:
        return None
    if (user_id or "").strip().upper() in {str(t).strip().upper() for t in k.get("off_for") or []}:
        return None
    mode = "allow" if k.get("mode") == "allow" else "block"
    allow = [str(a).strip() for a in (k.get("allow") or DEFAULT_ALLOW) if str(a).strip()]
    block = [str(a).strip().lower() for a in (k.get("block") or DEFAULT_BLOCK) if str(a).strip()]
    return {"url": str(k.get("url") or DEFAULT_URL), "mode": mode, "allow": allow, "block": block,
            "restart_l1": bool(k.get("restart_l1")), "restart_peri": k.get("restart_peri") is True, "need_services": k.get("need_services") is not False,
            "ask_restart": k.get("ask_restart") is True, "ask_always": k.get("ask_always") is True}


def browser() -> Path | None:
    for base in (os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 os.environ.get("ProgramFiles", r"C:\Program Files")):
        for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            p = Path(base) / rel
            if p.exists():
                return p
    return None


def args(cfg: dict) -> list[str]:
    if cfg.get("mode") == "allow":                 # only the allow list opens; the rest goes to the refusing proxy
        bypass = ";".join(cfg["allow"] + LOCAL)
        net = [f"--proxy-server=http://127.0.0.1:{PROXY_PORT}", f"--proxy-bypass-list={bypass}"]
    else:                                          # everything opens except the block list
        # BC Cloud serves a proxy script that sends only the blocked sites to its refusing proxy. (A host-resolver
        # rule would do the same but makes Edge show a warning bar with the whole list on top of the bank page.)
        net = [f"--proxy-pac-url=http://127.0.0.1:{PROXY_PORT}/kiosk.pac"]
    return [f"--app={cfg['url']}", f"--user-data-dir={PROFILE}", *net,
            "--disable-popup-blocking", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--disable-extensions",
            "--disable-background-mode", "--start-maximized"]


def _quote(a: str) -> str:
    return f'"{a}"' if " " in a or ";" in a else a


def _grant_users(path: Path) -> None:
    """The browser runs as the agent, BC Cloud as administrator: let normal users write the kiosk folder."""
    subprocess.run(["icacls", str(path), "/grant", "*S-1-5-32-545:(OI)(CI)M", "/T", "/C", "/Q"],
                   capture_output=True, stdin=subprocess.DEVNULL, timeout=60, check=False,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _seed_profile() -> None:
    """Fresh profile with background running, password saving and autofill switched off."""
    (PROFILE / "Default").mkdir(parents=True, exist_ok=True)
    (PROFILE / "Local State").write_text(json.dumps({"background_mode": {"enabled": False}}), "utf-8")
    prefs = {"credentials_enable_service": False, "credentials_enable_autosignin": False,
             "profile": {"password_manager_enabled": False,
                         # receipts and other windows the bank portal opens must never be stopped
                         "default_content_setting_values": {"popups": 1}},
             "autofill": {"enabled": False, "profile_enabled": False, "credit_card_enabled": False},
             "browser": {"has_seen_welcome_page": True}, "translate": {"enabled": False}}
    (PROFILE / "Default" / "Preferences").write_text(json.dumps(prefs), "utf-8")


def in_use() -> bool:
    """Chromium keeps PROFILE\\lockfile open while any window of this profile runs."""
    lock = PROFILE / "lockfile"
    if not lock.exists():
        return False
    try:
        lock.unlink()
        return False
    except OSError:
        return True


def _used() -> bool:
    """Anything in the profile besides the two files BC Cloud puts there = a session ran."""
    if not PROFILE.exists():
        return False
    for f in PROFILE.iterdir():
        if f.name == "Local State":
            continue
        if f.name != "Default" or any(x.name != "Preferences" for x in f.iterdir()):
            return True
    return False


STARTING_S = 30                              # the browser needs a moment before it locks its profile
_launched = -float(STARTING_S)
_cleaning = threading.Lock()


def _delete_profile() -> bool:
    for _ in range(6):                       # an antivirus or the closing browser may hold a file for a moment
        shutil.rmtree(PROFILE, ignore_errors=True)
        if not _used():
            return True
        time.sleep(0.5)
    aside = DIR / f"old-{int(time.time())}"
    try:
        os.replace(PROFILE, aside)           # the next window gets a new folder, whatever happens to this one
    except OSError as e:
        up.log.warning("kiosk clean: the last session could not be deleted: %s", e)
        return False
    shutil.rmtree(aside, ignore_errors=True)
    return True


def clean(opening: bool = False) -> bool:
    """Delete everything the last kiosk session left (cookies, history, cache) and start a fresh profile.
    Does nothing while the window is open or just opening. Returns True when the profile is fresh."""
    with _cleaning:
        if not opening and time.monotonic() - _launched < STARTING_S:
            return False
        return _clean()


def _clean() -> bool:
    if in_use():
        return False
    try:
        for f in DIR.glob("old-*"):
            shutil.rmtree(f, ignore_errors=True)
        if _used():
            if not _delete_profile():
                return False
            up.log.info("kiosk window closed: its cookies and history were deleted")
        if not (PROFILE / "Default" / "Preferences").exists():
            _seed_profile()
            _grant_users(DIR)
        return True
    except OSError as e:
        up.log.warning("kiosk clean: %s", e)
        return False


def prepare() -> None:
    """Fresh profile folder, before the window is opened for the first time."""
    DIR.mkdir(parents=True, exist_ok=True)
    clean()


def arg_line(cfg: dict) -> str:
    """The browser's arguments for the .lnk."""
    a = " ".join(_quote(x) for x in args(cfg))
    while len(a) > 1000 and cfg.get("block"):          # a .lnk holds about 1000 characters of arguments
        cfg = dict(cfg, block=cfg["block"][:-1])
        a = " ".join(_quote(x) for x in args(cfg))
        up.log.warning("kiosk shortcut: block list shortened to %d sites", len(cfg["block"]))
    return a


L1_MATCH = ("$_.DisplayName -match 'L1 ?RD|L1 AVDM|RD ?Service|RDService' -or "
            "$_.Name -match 'L1RD|AVDM|RDSERVICE|RDSrv'")


def restart_l1(timeout: int = 25) -> list[str]:
    """Restart the running fingerprint (L1 RD) services: Idemia / Morpho, Mantra, ... Never waits longer than
    timeout; the window opens anyway."""
    ps = (f"Get-Service | Where-Object {{ $_.Status -eq 'Running' -and ({L1_MATCH}) }} | ForEach-Object {{ "
          "Restart-Service -Name $_.Name -Force -ErrorAction SilentlyContinue; $_.Name }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=timeout, check=False,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        names = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
        up.log.info("kiosk window: restarted fingerprint service %s", ", ".join(names) or "(none running)")
        return names
    except subprocess.TimeoutExpired:
        up.log.warning("kiosk window: fingerprint service restart took over %d s; opening anyway", timeout)
    except OSError as e:
        up.log.warning("kiosk window: fingerprint restart: %s", e)
    return []


def _browser(end: bool) -> str:
    """The processes of the kiosk's browser: "none" | "window" | "no window" ("ended" with end=True) | "other user" | "".
    The kiosk's browser runs, but none of its processes has a window: the CSP closed it and it did not end. It holds
    the old cookies and a click would go on with them. Only this Windows user's is ended, and only this profile's."""
    ps = ("$me=(Get-Process -Id $PID).SessionId;"
          "$p=@(Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' or Name='chrome.exe'\" | "
          "Where-Object { $_.CommandLine -and $_.CommandLine.Contains($env:BCC_PROFILE) });"
          "if(-not $p){'none';exit}"
          "if($p | Where-Object { $_.SessionId -ne $me }){'other user';exit}"
          "$g=@($p | ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue });"
          "if($g | Where-Object { $_.MainWindowHandle -ne 0 }){'window';exit}"
          "if(-not $env:BCC_END){'no window';exit}"
          "$g | Stop-Process -Force -ErrorAction SilentlyContinue;'ended'")
    env = up.child_env()
    env.update(BCC_PROFILE=str(PROFILE), BCC_END="1" if end else "")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                           capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=20, env=env,
                           check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        up.log.warning("kiosk window check: %s", e)
        return ""
    return (r.stdout or "").strip()


def end_without_window() -> bool:
    if _browser(end=True) != "ended":
        return False
    up.log.info("kiosk window: a browser without a window was left from before: ended")
    end = time.monotonic() + 5
    while in_use() and time.monotonic() < end:
        time.sleep(0.2)
    return True


OPEN_WITHIN_S = 10
STAYS_S = 2


def _make_sure(launch) -> None:
    """A window that is opened in the moment the last one closes is sometimes swallowed by the browser that is just
    ending: nothing opens. Then open it once more. The ending browser can hold the new profile for a moment and leave
    files in it, so only a profile that stays in use for 2 seconds counts as an open window."""
    global _launched
    end = time.monotonic() + OPEN_WITHIN_S
    since = None
    while time.monotonic() < end or since is not None:
        if not in_use():
            since = None
        elif since is None:
            since = time.monotonic()
        elif time.monotonic() - since >= STAYS_S:
            return
        time.sleep(0.5)
    if _browser(end=False) != "none":                  # it is slow
        return
    up.log.info("kiosk window: it did not open, opening it once more")
    clean(opening=True)
    launch()
    _launched = time.monotonic()


PERI = "PinpadService"                       # PeriServices: passbook printer, Micro ATM


def restart_peri(win=None, timeout: float = 12) -> bool:
    """Restart PeriServices when it runs. True when it runs at the end. A service that does not stop is ended; one that
    does not come back is started again by svcwatch.py."""
    import svcwatch as sw                    # it needs this module, so not at the top
    win = win or sw.Windows()
    if win.state(PERI) != sw.RUNNING:
        return False

    def wait(state: int) -> bool:
        end = time.monotonic() + timeout
        while win.state(PERI) != state and time.monotonic() < end:
            time.sleep(0.2)
        return win.state(PERI) == state
    t = time.monotonic()
    up.run(["sc.exe", "stop", PERI], 15)
    if not wait(sw.STOPPED):
        up.run(["taskkill.exe", "/F", "/FI", f"SERVICES eq {PERI}"], 15)
        wait(sw.STOPPED)
    code = win.start(PERI)
    ok = wait(sw.RUNNING)
    (up.log.info if ok else up.log.warning)("kiosk window: PeriServices %s in %.1f s (%s)", "restarted" if ok else
                                            "did not come back", time.monotonic() - t, code or "ok")
    return ok


def restart_services(cfg: dict) -> None:
    """The fingerprint service and PeriServices, both at the same time, so that the window opens no later than before."""
    def safe(fn) -> None:
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - the window must open anyway
            up.log.warning("kiosk window: %s", e)
    jobs = [f for f, on in ((restart_l1, cfg.get("restart_l1")), (restart_peri, cfg.get("restart_peri"))) if on]
    threads = [threading.Thread(target=safe, args=(f,), daemon=True) for f in jobs]
    for t in threads:
        t.start()
    for t in threads:
        t.join(45)


_opening = threading.Lock()


def handle_open(cfg: dict | None, launch, before=None) -> bool:
    """Open the kiosk window with launch(); first restart the bank services, but never while a window is already open
    (that could break a transaction). before(cfg) takes the place of that restart: it looks and asks the CSP first, and
    returns when the page may open. The cookies are cleared in any case."""
    global _launched
    if not _opening.acquire(blocking=False):
        return True                                   # already opening (double click)
    try:
        starting = time.monotonic() - _launched < STARTING_S
        if starting and not in_use() and not _used():
            return launch()                           # clicked again while the browser is still starting: it is clean
        if in_use() and not starting:
            end_without_window()
        if not in_use():
            (before or restart_services)(cfg or {})
            clean(opening=True)
            starting = False                          # the last window was closed: this is a new one, also within half a minute
        done = launch()
        _launched = time.monotonic()
        if done and not starting and not in_use():
            threading.Thread(target=_make_sure, args=(launch,), daemon=True, name="kiosk-open").start()
        return done
    finally:
        _opening.release()


# ---------------------------------------------------------------------- refusing proxy
_seen: dict[str, float] = {}


def _note_blocked(host: str) -> None:
    host = host.lower()[:120]
    now = time.time()
    if now - _seen.get(host, 0) < 3600:
        return
    _seen[host] = now
    try:
        BLOCKED_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(BLOCKED_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} blocked {host}\n")
    except OSError:
        pass
    up.log.info("kiosk window: blocked %s", host)


PAGE = (b"<html><body style='font-family:Segoe UI;padding:40px'><h2>Not allowed in the SBI Kiosk window</h2>"
        b"<p>Only bank pages open here. Use your normal browser for other sites.</p></body></html>")


on_video_close = None                        # set by videomsg: the ✕ of a video message was pressed
_get_cfg = lambda: None                      # set by start_proxy: the current kiosk settings


def pac(block: list[str]) -> bytes:
    """Proxy script for the kiosk window: blocked sites -> refusing proxy, everything else direct."""
    names = json.dumps(sorted({b.strip().lower().lstrip("*.") for b in block if b.strip()}))
    return ("function FindProxyForURL(url, host) {\n  host = host.toLowerCase();\n  var b = " + names + ";\n"
            "  for (var i = 0; i < b.length; i++)\n"
            "    if (host == b[i] || dnsDomainIs(host, '.' + b[i])) return 'PROXY 127.0.0.1:" + str(PROXY_PORT) + "';\n"
            "  return 'DIRECT';\n}\n").encode()


def _serve(c: socket.socket) -> None:
    try:
        c.settimeout(10)
        head = c.recv(2048).split(b"\r\n", 1)[0].decode("latin-1", "replace")
        parts = head.split(" ")
        host = ""
        if len(parts) >= 2 and parts[0].upper() == "GET" and parts[1].split("?")[0] == "/kiosk.pac":
            cfg = _get_cfg() or {}
            body = pac(cfg.get("block") or DEFAULT_BLOCK)
            c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/x-ns-proxy-autoconfig\r\nCache-Control: no-store\r\n"
                      b"Content-Length: " + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)
            return
        if len(parts) >= 2 and parts[1].split("?")[0] == "/video-close":   # ✕ in a video message (videomsg.py)
            if parts[0].upper() != "OPTIONS" and on_video_close:
                on_video_close()
            c.sendall(b"HTTP/1.1 204 No Content\r\nAccess-Control-Allow-Origin: *\r\n"
                      b"Access-Control-Allow-Private-Network: true\r\nAccess-Control-Allow-Methods: GET, POST\r\n"
                      b"Content-Length: 0\r\nConnection: close\r\n\r\n")
            return
        if len(parts) >= 2:
            target = parts[1]
            if parts[0].upper() == "CONNECT":
                host = target.rsplit(":", 1)[0]
            elif "://" in target:
                host = target.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0]
        if host:
            _note_blocked(host.strip("[]"))
        if parts and parts[0].upper() == "CONNECT":
            c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        else:
            c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/html\r\nContent-Length: "
                      + str(len(PAGE)).encode() + b"\r\nConnection: close\r\n\r\n" + PAGE)
    except OSError:
        pass
    finally:
        try:
            c.close()
        except OSError:
            pass


def start_proxy(get_cfg=None) -> bool:
    """Refuse every site the kiosk window may not open (127.0.0.1 only). False if the port is taken."""
    global _get_cfg
    if get_cfg:
        _get_cfg = get_cfg
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", PROXY_PORT))
        s.listen(32)
    except OSError as e:
        up.log.warning("kiosk proxy: %s", e)
        s.close()
        return False

    def loop():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            threading.Thread(target=_serve, args=(c,), daemon=True).start()
    threading.Thread(target=loop, daemon=True, name="kiosk-proxy").start()
    return True
