"""Desktop icons for the Quick Links (SBI Kiosk, SBI BC Portal): only while a CSP is logged in.

* The icons are made after the login and removed at log out / when the User ID is blocked. BC Cloud's own icon is
  not handled here: it always stays, because that is where a CSP logs in.
* An icon holds no web address. It runs open.cmd on this PC, which asks BC Cloud; BC Cloud opens the page only when
  a CSP is logged in. So a copy of the icon does nothing on another PC, and shows the login on this PC.
* The real shortcuts are kept as links\\<key>.dat. For one opening, a copy is put in the open folder as a .lnk,
  started through explorer.exe (so the browser runs as the agent, not as administrator) and deleted again.
* No internet / server down: the saved login counts (see auth.may_open), so a logged-in CSP can go on working.
  If BC Cloud itself does not answer, open.cmd opens the page when this PC was left logged in.
* Only shortcuts made by BC Cloud are changed or removed; they are recognised by their icon file.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import zlib
from pathlib import Path

import auth
import kiosk
import updater as up

PUBLIC_DESKTOP = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop"
STAMP = up.ROOT / "quick_links.json"         # icons BC Cloud made: name -> what they were made from
ICONS = up.ROOT / "icons"
LINKS = up.ROOT / "links"                    # <key>.dat, open.cmd
OPEN = up.ROOT / "open"                      # open-<key>.flag, short-lived <key>.lnk (normal users may write here)
OPEN_CMD = LINKS / "open.cmd"
OLD_NAMES = ("SBI Unify", "BC Cloud Website")   # earlier desktop icons: removed where they still are
OLD_URLS = ("https://www.bccloud.in/",)      # up to 1.0.35: CSPs mixed up the website's icon with the app's
FLAG_MAX_AGE_S = 120                         # an older request is from before a restart: ignore it
KEEP_LNK_S = 20
START_TASK = r"BC Cloud\Update check at login"
APP_EXE = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "BC Cloud" / "BC Cloud.exe"

_lock = threading.Lock()
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def key_of(png: str) -> str:
    return png.replace("link_", "").replace(".png", "")


def _marker() -> Path:
    """Says "a CSP is logged in on this PC" to open.cmd. The PC name in it makes a copied folder useless."""
    return LINKS / f"session-{os.environ.get('COMPUTERNAME', 'PC')}.ok"


def on_desktop(name: str) -> bool:
    return (PUBLIC_DESKTOP / f"{name}.lnk").exists()


def _unlink(p: Path) -> None:
    try:
        p.unlink(missing_ok=True)
    except OSError as e:
        up.log.warning("remove %s: %s", p.name, e)


def is_ours(f: Path, urls: list[str]) -> bool:
    """Made by BC Cloud? A .lnk of ours has our icon file in it, an (old) .url of ours one of our addresses."""
    try:
        data = f.read_bytes()
    except OSError:
        return False
    if f.suffix.lower() == ".url":
        text = data.decode("latin-1").lower()
        return any(u.rstrip("/").lower() in text for u in urls)
    low = data.lower()                       # bytes.lower() changes ASCII letters only, also inside UTF-16
    return "\\icons\\link_".encode("utf-16-le") in low or b"\\icons\\link_" in low


def _make_lnk(path: Path, target: str, args: str, ico: Path, desc: str, workdir: str = "", minimized: bool = False) -> bool:
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:BCC_LNK);"
          "$s.TargetPath=$env:BCC_EXE;$s.Arguments=$env:BCC_ARGS;if($env:BCC_DIR){$s.WorkingDirectory=$env:BCC_DIR};"
          "if($env:BCC_MIN){$s.WindowStyle=7};$s.IconLocation=$env:BCC_ICO+',0';$s.Description=$env:BCC_DESC;$s.Save()")
    env = up.child_env()
    env.update(BCC_LNK=str(path), BCC_EXE=target, BCC_ARGS=args, BCC_DIR=workdir, BCC_ICO=str(ico), BCC_DESC=desc,
               BCC_MIN="1" if minimized else "")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=60, env=env, check=False,
                       creationflags=_NO_WINDOW)
    except Exception as e:  # noqa: BLE001
        up.log.warning("shortcut %s: %s", path.name, e)
    return path.exists()


def _open_cmd_text() -> str:
    flag, dat, lnk = OPEN / "open-%~1.flag", LINKS / "%~1.dat", OPEN / "%~1.lnk"
    marker = LINKS / "session-%COMPUTERNAME%.ok"
    wait = ("for /l %%i in (1,1,{n}) do (\r\n"
            f'  if not exist "{flag}" exit /b\r\n'
            "  ping -n 2 127.0.0.1 >nul\r\n"
            ")\r\n")
    return ("@echo off\r\n"
            "rem BC Cloud: ask BC Cloud to open this page. It opens only when a CSP is logged in.\r\n"
            'if "%~1"=="" exit /b\r\n'
            f'type nul > "{flag}"\r\n'
            + wait.format(n=6) +
            "rem BC Cloud is not running: start it\r\n"
            f'schtasks /run /tn "{START_TASK}" >nul 2>&1 || start "" "{APP_EXE}"\r\n'
            + wait.format(n=40) +
            "rem BC Cloud cannot start: open the page when this PC was left logged in\r\n"
            f'del "{flag}" 2>nul\r\n'
            f'if not exist "{marker}" exit /b\r\n'
            f'if not exist "{dat}" exit /b\r\n'
            "rem SBI Kiosk: without the cookies of the last time, unless its window is open (then lockfile cannot be deleted)\r\n"
            f'if /i "%~1"=="sbikiosk" del /f /q "{kiosk.PROFILE}\\lockfile" 2>nul\r\n'
            f'if /i "%~1"=="sbikiosk" if not exist "{kiosk.PROFILE}\\lockfile" '
            f'for %%d in (Network Sessions "Session Storage" "Local Storage" IndexedDB) do '
            f'rmdir /s /q "{kiosk.PROFILE}\\Default\\%%~d" 2>nul\r\n'
            f'copy /y "{dat}" "{lnk}" >nul\r\n'
            f'start "" "{lnk}"\r\n'
            "ping -n 20 127.0.0.1 >nul\r\n"
            f'del "{lnk}" 2>nul\r\n')


def _write_if_new(path: Path, text: str) -> None:
    data = text.encode("ascii")
    try:
        if path.read_bytes() == data:
            return
    except OSError:
        pass
    path.write_bytes(data)


def _prepare() -> None:
    LINKS.mkdir(parents=True, exist_ok=True)
    if not OPEN.exists():
        OPEN.mkdir(parents=True)
        kiosk._grant_users(OPEN)
    _write_if_new(OPEN_CMD, _open_cmd_text())


def _drop_old_direct_files() -> None:
    """1.0.15 and older: a shortcut that opened the bank page directly, and a script copies of its icon still call."""
    _unlink(kiosk.DIR / "SBI Kiosk.lnk")
    old = kiosk.DIR / "open.cmd"
    if old.exists():
        _write_if_new(old, f'@call "{OPEN_CMD}" sbikiosk\r\n')


def _read_stamp() -> dict:
    try:
        d = json.loads(STAMP.read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_stamp(d: dict) -> None:
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        STAMP.write_text(json.dumps(d), encoding="utf-8")
    except OSError as e:
        up.log.warning("quick link stamp: %s", e)


def sync(links, resource, kcfg: dict | None) -> None:
    """Make the desktop icons match the login. links: (png, desktop name, url). Safe to call often, from any thread."""
    if os.name != "nt":
        return
    with _lock:                              # the login is read inside: the last caller always sees the newest state
        try:
            _prepare()
            _drop_old_direct_files()
            if auth.signed_in():
                _make_all(links, resource, kcfg)
            else:
                _remove_all(links)
        except OSError as e:
            up.log.warning("quick link icons: %s", e)


def _remove(names, keep, urls) -> int:
    n = 0
    for name in names:
        for ext in (".url", ".lnk"):
            f = PUBLIC_DESKTOP / f"{name}{ext}"
            if (ext == ".url" or name not in keep) and f.exists() and is_ours(f, urls):
                _unlink(f)
                n += 1
    return n


def _remove_all(links) -> None:
    _unlink(_marker())
    stamp = _read_stamp()
    n = _remove(set(stamp) | set(OLD_NAMES) | {name for _, name, _ in links}, (), [u for _, _, u in links] + list(OLD_URLS))
    for f in list(LINKS.glob("*.dat")) + list(OPEN.glob("*.lnk")):
        _unlink(f)
    if n:
        up.log.info("nobody is logged in: %d desktop icons removed", n)
    if stamp:
        _write_stamp({})


def _make_all(links, resource, kcfg: dict | None) -> None:
    _write_if_new(_marker(), "ok")
    stamp, new = _read_stamp(), {}
    urls = [u for _, _, u in links]
    names = {name for _, name, _ in links}
    _remove(set(stamp) | set(OLD_NAMES) | names, names, urls + list(OLD_URLS))
    kexe = kiosk.browser() if kcfg else None
    cmd = os.path.join(os.environ.get("windir", r"C:\Windows"), "System32", "cmd.exe")
    explorer = os.path.join(os.environ.get("windir", r"C:\Windows"), "explorer.exe")
    rundll = os.path.join(os.environ.get("windir", r"C:\Windows"), "System32", "rundll32.exe")
    for f in LINKS.glob("*.dat"):            # of another bank (another CSP logged in on this PC)
        if f.stem not in {key_of(png) for png, _, _ in links}:
            _unlink(f)
    for png, name, url in links:
        key, lnk = key_of(png), PUBLIC_DESKTOP / f"{name}.lnk"
        dat, src = LINKS / f"{key}.dat", resource(png.replace(".png", ".ico"))
        data = src.read_bytes() if src.exists() else b""
        ico = ICONS / f"{src.stem}-{zlib.crc32(data):08x}.ico"    # a new picture needs a new name: Windows keeps the old one
        as_kiosk = bool(kexe) and url.rstrip("/") == kcfg["url"].rstrip("/")
        mark = f"gate1|{url}|{zlib.crc32(data):08x}"
        if as_kiosk:
            mark += "|kiosk|" + json.dumps(kcfg, sort_keys=True) + "|" + str(kexe)
        fresh = stamp.get(name) == mark and ico.exists()
        if fresh and lnk.exists() and dat.exists():
            new[name] = mark
            continue
        ICONS.mkdir(parents=True, exist_ok=True)
        if src.exists():
            shutil.copy2(src, ico)
        try:
            up.repair_dotnet_config()        # a broken .NET config stops PowerShell
        except Exception:  # noqa: BLE001
            pass
        tmp = LINKS / f"{key}.new.lnk"
        if as_kiosk:
            kiosk.prepare()
            made = _make_lnk(tmp, str(kexe), kiosk.arg_line(kcfg), ico, "SBI Kiosk (cleared after use)", str(kexe.parent))
        elif "?" in url:                     # explorer opens the Documents folder for an address with "?" and "="
            made = _make_lnk(tmp, rundll, f"url.dll,FileProtocolHandler {url}", ico, name)
        else:
            made = _make_lnk(tmp, explorer, f'"{url}"', ico, name)
        if not made:
            continue
        os.replace(tmp, dat)
        if lnk.exists() and not is_ours(lnk, urls):
            up.log.info("%s on the desktop is the agent's own shortcut: left alone", lnk.name)
            new[name] = mark
            continue
        _unlink(lnk)
        if _make_lnk(lnk, cmd, f'/c ""{OPEN_CMD}" {key}"', ico, f"{name} (opens through BC Cloud)", str(LINKS), True):
            new[name] = mark
    if new != stamp:
        _write_stamp(new)


# ---------------------------------------------------------------------- opening
def saved(key: str) -> bool:
    return (LINKS / f"{key}.dat").exists()


def launch(key: str) -> bool:
    """Open the saved shortcut as the agent. False when there is none."""
    dat, lnk = LINKS / f"{key}.dat", OPEN / f"{key}.lnk"
    try:
        shutil.copyfile(dat, lnk)
        subprocess.Popen([os.path.join(os.environ.get("windir", r"C:\Windows"), "explorer.exe"), str(lnk)],
                         close_fds=True, env=up.child_env())
    except OSError as e:
        up.log.warning("open %s: %s", key, e)
        return False
    t = threading.Timer(KEEP_LNK_S, _unlink, (lnk,))
    t.daemon = True
    t.start()
    return True


def open_key(key: str, kcfg: dict | None, before=None) -> bool:
    if key == "sbikiosk" and kcfg:
        return kiosk.handle_open(kcfg, lambda: launch(key), before)
    return launch(key)


def watch(allowed, denied, opener) -> None:
    """Thread: a desktop icon was clicked (open.cmd left a flag). allowed() may wait for the login check at start-up;
    opener(key) opens the page, denied(key) shows the login."""
    def work(key: str) -> None:
        try:
            if allowed():
                opener(key)
            else:
                up.log.info("desktop icon %s: nobody is logged in", key)
                denied(key)
        except Exception as e:  # noqa: BLE001
            up.log.warning("desktop icon %s: %s", key, e)

    for f in OPEN.glob("*.lnk"):             # left behind by a BC Cloud that was closed within KEEP_LNK_S
        _unlink(f)
    while True:
        try:
            for f in OPEN.glob("open-*.flag"):
                age = time.time() - f.stat().st_mtime
                f.unlink()                   # tells open.cmd that BC Cloud has it
                if age < FLAG_MAX_AGE_S:
                    threading.Thread(target=work, args=(f.stem[5:],), daemon=True).start()
        except OSError:
            pass
        time.sleep(1)
