"""Installing one software without the CSP having to phone: a look at the PC first, one more try when that can help,
and, when it still fails, plain words for the CSP and the real reason for the admin page.

What goes to the admin: a short reason, the exit code, the Windows build and at most four error lines of the setup's
own log. Lines about passwords or user names are left out; long numbers, e-mail addresses and Windows user names are
masked (clean()).
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import devices
import updater as up

MIN_FREE = 1_000_000_000                     # bytes on C: needed to start
DETAIL_MAX = 900
RESTART_FILE = up.ROOT / "restart_needed.json"

# reason -> (for the admin, for the CSP). The CSP texts are translated in lang.py.
REASONS = {
    "offline": ("No internet", "No internet. Check the cable or Wi-Fi, then press Install again."),
    "download": ("Download failed", "The file could not be downloaded. Check the internet and press Install again."),
    "damaged": ("Downloaded file was damaged", "The file could not be downloaded. Check the internet and press Install again."),
    "disk": ("C: drive is full", "C: drive is full. Delete files you do not need, then press Install again."),
    "restart": ("PC restart needed", "Restart the PC, then press Install again."),
    "busy": ("Another installation was running", "Another installation is still running. Restart the PC, then press Install again."),
    "blocked": ("Blocked by Windows security or antivirus",
                "Windows security or the antivirus stopped it. BC Cloud support gets the reason by itself."),
    "timeout": ("Setup did not finish in time", "Restart the PC, then press Install again."),
    "old": ("Old version could not be removed", "The old version could not be removed. Restart the PC, then press Install again."),
    "not_seen": ("Setup finished, but Windows does not show the software",
                 "Restart the PC, then press Install again."),
    "no_file": ("No file for this software", "This software is not ready to install yet."),
    "failed": ("Setup failed", "Restart the PC, then press Install again. BC Cloud support gets the reason by itself."),
}
AGAIN = {"failed", "old", "damaged"}         # a second try can help: a file in use, an antivirus scan, a broken download

# no second try by itself while it is looked into whether MorphoAgent disturbs the fingerprint capture on SBI's login page
ONCE = {"morphoagent", "l1rd", "mantra-l1rd"}
# BC Cloud may remove these completely by itself (updater.CLEAN knows all they leave behind) and install them fresh
FRESH = set(up.CLEAN) - ONCE

DISK_FULL = {112, 39}
BLOCKED = {5, 225, 226, 577, 1260, 1625, 1643, 1644, 4551}     # refused by policy, antivirus or missing rights

@dataclass
class Outcome:
    result: up.Result
    reason: str = ""                         # key of REASONS; "" = installed
    advice: str = ""                         # for the CSP
    detail: str = ""                         # for the admin


# ------------------------------------------------------------------ the PC before an installation
def free_bytes() -> int | None:
    try:
        return shutil.disk_usage("C:\\" if up.IS_WINDOWS else "/").free
    except OSError:
        return None


def _boot_time() -> float:
    if not up.IS_WINDOWS:
        return 0.0
    import ctypes
    ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
    return time.time() - ctypes.windll.kernel32.GetTickCount64() / 1000


def note_restart() -> None:
    """A setup asked for a restart. Kept until Windows has really started again."""
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        RESTART_FILE.write_text(json.dumps({"boot": _boot_time()}), encoding="utf-8")
    except OSError as e:
        up.log.warning("restart mark: %s", e)


def restart_pending() -> bool:
    """Is Windows, or something BC Cloud installed, waiting for a restart? The list of files to rename at the next start
    is not looked at: browsers and antivirus fill it every day."""
    try:
        if abs(json.loads(RESTART_FILE.read_text("utf-8"))["boot"] - _boot_time()) < 120:
            return True
    except (OSError, ValueError, KeyError, TypeError):
        pass
    cv = r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion"
    return up.registry_key_exists(cv + r"\Component Based Servicing\RebootPending") or \
        up.registry_key_exists(cv + r"\WindowsUpdate\Auto Update\RebootRequired")


def missing_devices(pkgs: list[up.Package]) -> list[str]:
    """Names of the devices these packages are for that are not plugged in."""
    return [devices.NAMES[d] for d, on in devices.look({p.id for p in pkgs}).items() if not on]


def _online(url: str) -> bool:
    for address in (url, up.MANIFEST_URL):       # the bank's own server may be down while the internet works
        try:
            up._probe(address)
            return True
        except Exception as e:  # noqa: BLE001
            up.log.info("before the installation, %s: %s", address.split("?")[0], e)
    return False


def before(pkg: up.Package) -> str:
    """A reason not to start at all, or ""."""
    free = free_bytes()
    if free is not None and free < MIN_FREE:
        return "disk"
    if pkg.url and not (up.DOWNLOADS / up._safe_filename(pkg)).exists() and not _online(pkg.url):
        return "offline"
    return ""


# ------------------------------------------------------------------ why it failed
_REFUSED = re.compile(r"cannot be loaded because|running scripts is disabled|not digitally signed|group policy|application control|contains a virus", re.I)


def why(pkg: up.Package, r: up.Result, lines: list[str] = ()) -> str:
    code, text = r.code, r.message
    if text.startswith("Download failed"):
        return "damaged" if "SHA-256" in text else "disk" if "No space" in text else "download"
    if "could not be downloaded" in text:
        return "download"
    if text.startswith(("No download URL", "Manifest has no", "There is no file")):
        return "no_file"
    if code in DISK_FULL:
        return "disk"
    if code == up.MSI_BUSY:
        return "busy"
    if (code in BLOCKED and not (code == 5 and pkg.kind() == "inno")) or any(_REFUSED.search(x) for x in lines):
        return "blocked"
    if code == -1:
        return "timeout"
    if text.startswith("Old version"):
        return "old"
    if text.startswith(("Installed, but", "Installer finished")):
        return "not_seen"
    if code == 8 and pkg.kind() == "inno":       # Inno Setup: cannot go on before a restart
        return "restart"
    return "failed"


# ------------------------------------------------------------------ the setup's own log
_BAD = re.compile(r"\berror\b|fail|denied|cannot|could not|not found|missing|exit code|blocked|policy|disabled|exception"
                  r"|not in windows|stopped|pnputil.*\d", re.I)
_BAD_MSI = re.compile(r"\bError \d{4}\b|return value 3|returned actual error code (?!0\b)|-- Error", re.I)
_PRIVATE = re.compile(r"passw|pwd|token|secret|\bpin\b|\botp\b|aadhaar|user ?name|logonuser|Property\(", re.I)


def clean(line: str) -> str:
    line = re.sub(r"([A-Za-z]:\\Users\\)[^\\\"']+", r"\1*", line)
    line = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "*", line)
    line = re.sub(r"(?<![\w.])\d{4}([ -])\d{4}\1\d{4}(?!\w)", "###", line)       # Aadhaar as it is printed
    line = re.sub(r"(?<![0-9A-Fa-fxX])\d{8,}(?![0-9A-Fa-f])", "###", line)
    return " ".join(line.split())[:200]


def _read(path: Path, start: int = 0) -> str:
    try:
        with open(path, "rb") as f:
            head = f.read(2)
            size = path.stat().st_size
            f.seek(start if start else max(0, size - 4_000_000) & ~1)
            raw = f.read()
    except OSError:
        return ""
    return raw.decode("utf-16-le" if head == b"\xff\xfe" else "utf-8", "replace").lstrip("\ufeff")


def log_lines(pkg: up.Package, since: float, start: int = 0) -> list[str]:
    """At most four lines that say what went wrong, from the logs written since then. Zip packages add to one log, so
    there `start` is where this installation began."""
    out: list[str] = []
    msi = pkg.kind() == "msi"
    for name in (f"{pkg.id}-install.log", f"{pkg.id}-install-retry.log"):
        path = up.LOGS / name
        try:
            if path.stat().st_mtime < since - 2:
                continue
        except OSError:
            continue
        for line in _read(path, start if pkg.kind() == "zip" else 0).splitlines():
            if (_BAD_MSI if msi else _BAD).search(line) and not _PRIVATE.search(line):
                line = clean(re.sub(r"^MSI \(.*?\]: (?:Product: .*? -- )?", "", line) if msi else line)
                if line and line not in out:
                    out.append(line)
    return out[:4] if msi else out[-4:]          # Windows Installer: the first error is the cause


def _log_size(pkg: up.Package) -> int:
    try:
        return (up.LOGS / f"{pkg.id}-install.log").stat().st_size
    except OSError:
        return 0


def _windows() -> str:
    if not up.IS_WINDOWS:
        return ""
    v = sys.getwindowsversion()
    return f"Windows {v.major}.{v.minor}.{v.build}" + (" (too old)" if v.build < 14393 else "")     # before 1607


def describe(pkg: up.Package, reason: str, r: up.Result | None, tries: int, lines: list[str]) -> str:
    """The most useful first: a server from before 1.0.31 keeps only 200 characters."""
    parts = [REASONS[reason][0]]
    if r and r.code is not None:
        parts.append(f"code {r.code}")
    if tries > 1:
        parts.append(f"{tries} tries")
    if restart_pending():
        parts.append("Windows restart pending")
    parts += [f"{name} not connected" for name in missing_devices([pkg])]
    parts += [_windows(), *lines]
    if r and (r.code is None or not lines):
        parts.append(clean(r.message))
    return " · ".join(p for p in parts if p)[:DETAIL_MAX]


# ------------------------------------------------------------------ how far it is
# A silent setup does not say how far it is. So while installing, the percentage is the steps that are done, never a guess;
# the download has a real one.
STEPS = 4
_STEP = (("Stopping related services", 0), ("Removing old", 1), ("Installing new version", 2), ("Retrying installation", 2),
         ("Verifying", 3))


def steps_done(msg: str) -> int | None:
    """Of STEPS, how many are done when update_package() reports msg. None: it is not a step of the installation."""
    return next((n for start, n in _STEP if msg.startswith(start)), None)


# ------------------------------------------------------------------ install one package
def install(pkg: up.Package, report: Callable[[str], None] = lambda s: None,
            progress: Callable[[int, int], None] = lambda a, b: None, reinstall: bool = False,
            changing: Callable[[], None] = lambda: None) -> Outcome:
    """update_package() with a look at the PC before it and one more try after it. Never raises."""
    try:
        return _install(pkg, report, progress, reinstall, changing)
    except Exception as e:  # noqa: BLE001
        up.log.exception("install %s", pkg.id)
        return Outcome(up.Result(False, str(e)), "failed", REASONS["failed"][1], clean(f"Setup failed · {e}"))


def _fresh_try(pkg: up.Package, reason: str, code: int | None) -> bool:
    """The second try removes everything the software left on the PC, then installs. Not while an old version is still
    there and may work, unless it is the old version that cannot be removed."""
    if pkg.id not in FRESH or not (reason in ("failed", "timeout", "old") or code == 1603):
        return False
    return reason == "old" or not up.package_status(pkg).installed


def _install(pkg, report, progress, reinstall, changing) -> Outcome:
    report("Checking this PC")
    reason = before(pkg)
    if reason:
        return Outcome(up.Result(False, REASONS[reason][0]), reason, REASONS[reason][1], describe(pkg, reason, None, 1, []))
    since, start, tries = time.time(), _log_size(pkg), 1
    r = up.update_package(pkg, report, progress, reinstall=reinstall, changing=changing)
    first = ""
    if not r.ok:
        lines = log_lines(pkg, since, start)
        reason = why(pkg, r, lines)
        if reason == "not_seen" and _seen_later(pkg):
            r = up.Result(True, "Installed", r.reboot)
        elif pkg.id not in ONCE and not r.reboot and not restart_pending() and (
                (fresh := _fresh_try(pkg, reason, r.code)) or (reason in AGAIN and not (pkg.kind() == "msi" and r.code == 1603))):
            # (1603: update_package has already tried a second way, only a clean start can still help)
            first = describe(pkg, reason, r, 1, lines)
            up.log.info("%s failed, trying once more: %s", pkg.id, first)
            report("Did not install. Removing what is left of it, then installing fresh" if fresh else
                   "Did not install. Trying once more")
            time.sleep(10)
            tries, since, start = 2, time.time(), _log_size(pkg)
            r = up.update_package(pkg, report, progress, reinstall=reinstall or fresh, changing=changing)
    if r.reboot:
        note_restart()
    if r.ok:
        return Outcome(r, detail=("Installed on the second try. First: " + first)[:DETAIL_MAX] if first else "")
    lines = log_lines(pkg, since, start)
    reason = why(pkg, r, lines)
    if reason == "failed" and (r.reboot or restart_pending()):
        reason = "restart"
    detail = describe(pkg, reason, r, tries, lines)
    up.log.error("%s not installed: %s", pkg.id, detail)
    return Outcome(r, reason, REASONS[reason][1], detail)


def _seen_later(pkg: up.Package) -> bool:
    """Some setups go on for a moment after they have ended."""
    time.sleep(15)
    up._DRIVER_CACHE["t"] = 0.0
    return up.package_status(pkg).state in ("Up to date", "Newer than server")
