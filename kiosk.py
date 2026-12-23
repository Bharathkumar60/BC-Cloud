"""SBI Kiosk window: the bank's site in its own Edge (or Chrome) window, apart from the agent's normal browser.

* Own profile folder: cookies, history, cache and typed data live only there. BC Cloud deletes the folder as
  soon as the window is closed, so every opening starts clean. The agent's normal Edge / Chrome is untouched.
* Only bank addresses open: everything not in the allow list is sent to a proxy address on this PC that
  refuses it. If BC Cloud is not running, nothing answers there, so other sites still do not open.
  Addresses on this PC (Morpho / Mantra RD service, PeriServices, printers) always work.
* Password saving and autofill are off in that profile. BC Cloud never reads what is typed on the bank
  pages; the refusing proxy only notes the NAME of a blocked site (to learn what the bank page needs).
* Launched by a desktop .lnk that starts the browser directly, so the browser runs as the agent
  (not elevated like BC Cloud). BC Cloud opens the same .lnk through explorer.exe.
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
LNK = DIR / "SBI Kiosk.lnk"
OPEN_FLAG = DIR / "open.flag"          # desktop icon asks the running BC Cloud to open the window
OPEN_CMD = DIR / "open.cmd"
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
    url = str(k.get("url") or DEFAULT_URL)
    loc = k.get("location")
    loc = [str(x).strip() for x in loc if str(x).strip()] if isinstance(loc, list) else [url.split("/", 3)[0] + "//" + url.split("/", 3)[2]]
    return {"url": url, "mode": mode, "allow": allow, "block": block,
            "restart_l1": bool(k.get("restart_l1")), "location": loc}


# Browser policy that lets the listed sites read the PC's location without the "wants to know your location" box
# (the kiosk window forgets the answer on every close). Edge 144+ / Chrome read it; other sites still ask.
LOCATION_POLICY_KEYS = (r"SOFTWARE\Policies\Microsoft\Edge\PreciseGeolocationAllowedForUrls",
                        r"SOFTWARE\Policies\Google\Chrome\PreciseGeolocationAllowedForUrls")


def allow_location(sites: list[str]) -> bool:
    """Add the sites to the location allow policy (kept: anything already listed there). Needs admin."""
    if os.name != "nt" or not sites:
        return False
    import winreg
    ok = True
    for path in LOCATION_POLICY_KEYS:
        try:
            with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, path, 0,
                                    winreg.KEY_READ | winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as key:
                have, i = {}, 0
                while True:
                    try:
                        n, v, _ = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    have[n] = str(v)
                    i += 1
                nums = [int(n) for n in have if n.isdigit()]
                nxt = max(nums, default=0) + 1
                for site in sites:
                    if site not in have.values():
                        winreg.SetValueEx(key, str(nxt), 0, winreg.REG_SZ, site)
                        up.log.info("kiosk: location allowed for %s (%s)", site, path.split("\\")[2])
                        nxt += 1
        except OSError as e:
            up.log.warning("kiosk location policy: %s", e)
            ok = False
    return ok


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


def clean() -> bool:
    """Delete everything the last kiosk session left (cookies, history, cache) and start a fresh profile.
    Does nothing while the window is open. Returns True when the profile is fresh."""
    if in_use():
        return False
    try:
        if _used():
            shutil.rmtree(PROFILE, ignore_errors=True)
            up.log.info("kiosk window closed: its cookies and history were deleted")
        if not (PROFILE / "Default" / "Preferences").exists():
            _seed_profile()
            _grant_users(DIR)
        return True
    except OSError as e:
        up.log.warning("kiosk clean: %s", e)
        return False


def _write_open_cmd() -> None:
    """Run by the desktop icon (as the agent, minimized): ask BC Cloud to restart the fingerprint service and open
    the window. If BC Cloud does not answer within 20 s, open the window directly, so the portal always opens."""
    OPEN_CMD.write_text(
        "@echo off\r\n"
        f'type nul > "{OPEN_FLAG}"\r\n'
        "for /l %%i in (1,1,20) do (\r\n"
        f'  if not exist "{OPEN_FLAG}" exit /b\r\n'
        "  ping -n 2 127.0.0.1 >nul\r\n"
        ")\r\n"
        f'del "{OPEN_FLAG}" 2>nul\r\n'
        f'start "" "{LNK}"\r\n', encoding="ascii")


def make_shortcut(cfg: dict, desktop_lnk: Path, ico: Path) -> bool:
    """Desktop icon (and BC Cloud's own copy) that opens the kiosk window."""
    exe = browser()
    if not exe:
        return False
    DIR.mkdir(parents=True, exist_ok=True)
    clean()
    if cfg.get("location"):
        allow_location(cfg["location"])
    if cfg.get("restart_l1"):
        _write_open_cmd()
    a = " ".join(_quote(x) for x in args(cfg))
    while len(a) > 1000 and cfg.get("block"):          # a .lnk holds about 1000 characters of arguments
        cfg = dict(cfg, block=cfg["block"][:-1])
        a = " ".join(_quote(x) for x in args(cfg))
        up.log.warning("kiosk shortcut: block list shortened to %d sites", len(cfg["block"]))
    ps = ("foreach($p in @($env:BCC_LNK2,$env:BCC_LNK)){$s=(New-Object -ComObject WScript.Shell).CreateShortcut($p);"
          "$s.TargetPath=$env:BCC_EXE;$s.Arguments=$env:BCC_ARGS;$s.WorkingDirectory=$env:BCC_DIR;"
          "if($p -eq $env:BCC_LNK -and $env:BCC_CMD){$s.TargetPath=$env:windir+'\\System32\\cmd.exe';"
          "$s.Arguments='/c \"'+$env:BCC_CMD+'\"';$s.WindowStyle=7};"
          "$s.IconLocation=$env:BCC_ICO+',0';$s.Description='SBI Kiosk (cleared after use)';$s.Save()}")
    env = up.child_env()
    env.update(BCC_LNK=str(desktop_lnk), BCC_LNK2=str(LNK), BCC_EXE=str(exe), BCC_ARGS=a, BCC_DIR=str(exe.parent),
               BCC_ICO=str(ico), BCC_CMD=str(OPEN_CMD) if cfg.get("restart_l1") else "")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=60, env=env, check=False,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # noqa: BLE001
        up.log.warning("kiosk shortcut: %s", e)
    return desktop_lnk.exists() and LNK.exists()


def open_window() -> bool:
    """From BC Cloud (administrator): open the .lnk through explorer.exe so the browser runs as the agent."""
    if not LNK.exists():
        return False
    clean()
    subprocess.Popen([os.path.join(os.environ.get("windir", r"C:\Windows"), "explorer.exe"), str(LNK)],
                     close_fds=True, env=up.child_env())
    return True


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


_opening = threading.Lock()


def handle_open(cfg: dict | None) -> bool:
    """Open the kiosk window; first restart the fingerprint service, but never while a window is already open
    (that could break a transaction)."""
    if not _opening.acquire(blocking=False):
        return True                                   # already opening (double click)
    try:
        if cfg and cfg.get("location"):
            allow_location(cfg["location"])
        if cfg and cfg.get("restart_l1") and not in_use():
            restart_l1()
        return open_window()
    finally:
        _opening.release()


def watch_open_requests(get_cfg) -> None:
    """Thread: the desktop icon writes OPEN_FLAG; BC Cloud (administrator) takes it, restarts the service, opens."""
    while True:
        try:
            if OPEN_FLAG.exists():
                OPEN_FLAG.unlink()                    # tells the icon's script that BC Cloud has it
                threading.Thread(target=handle_open, args=(get_cfg(),), daemon=True).start()
        except OSError:
            pass
        time.sleep(1)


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
