"""System Check: what works on this PC and what does not. Every check only looks; nothing is changed.
Runs in a worker thread. Each result: name, state ("ok" / "warn" / "bad"), detail, fix (what its button does)."""
from __future__ import annotations

import os
import shutil
import socket
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

import devices
import plqprinter
import tools
import updater as up

RD_PORTS = range(11100, 11121)               # the range the fingerprint (RD) services answer on
MIN_FREE_GB = 5
MAX_CLOCK_MIN = 5


def _row(name: str, state: str, detail: str, fix: str = "") -> dict:
    return {"name": name, "state": state, "detail": detail, "fix": fix}


def internet() -> list[dict]:
    try:
        req = urllib.request.Request(up.MANIFEST_URL, method="HEAD", headers={"User-Agent": up.USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as r:
            date = r.headers.get("Date")
    except Exception as e:  # noqa: BLE001
        up.log.info("system check, internet: %s", e)
        return [_row("Internet", "bad", "No internet. Check the cable or Wi-Fi."),
                _row("Date and time", "warn", "Could not check")]
    out = [_row("Internet", "ok", "Connected")]
    try:
        off = abs(time.time() - parsedate_to_datetime(date).timestamp()) / 60
        out.append(_row("Date and time", "ok", "Correct") if off < MAX_CLOCK_MIN else
                   _row("Date and time", "bad", f"Wrong by {off:.0f} minutes. Set the right time in Windows."))
    except (TypeError, ValueError):
        out.append(_row("Date and time", "warn", "Could not check"))
    return out


def disk() -> dict:
    name = "Free space on C:"
    try:
        gb = shutil.disk_usage("C:\\" if os.name == "nt" else "/").free / 1e9
    except OSError:
        return _row(name, "warn", "Could not check")
    if gb < MIN_FREE_GB:
        return _row(name, "bad", f"Only {gb:.1f} GB free. Delete files you do not need.")
    return _row(name, "ok", f"{gb:.0f} GB free")


def service(name: str, key: str) -> dict:
    states = [s for _, s in tools.service_state(key)]
    if not states:
        return _row(name, "warn", "Service was not found", "dashboard")
    if "Running" in states:                  # one maker's service is enough, a PC may have old ones too
        return _row(name, "ok", "Service is running")
    return _row(name, "bad", "Service is stopped", "service:" + key)


def passbook_printer() -> dict:
    """BOB: does the Epson PLQ printer answer the way the passbook page needs it (plqprinter.py)?"""
    name = "Passbook printer"
    got = plqprinter.look()
    if got == plqprinter.READY:
        return _row(name, "ok", "Connected and set to PR2")
    if got == plqprinter.NOT_PR2:
        return _row(name, "bad", "The printer is not set to PR2. The passbook page will show PERI_INIT_FAILED.",
                    "howto:epson-plq35")
    if got == plqprinter.IN_USE:
        return _row(name, "warn", "Another program is using the printer. Close the bank page and check again.",
                    "service:periservices")
    return _row(name, "warn", "Printer is not seen. Switch it on and connect the USB cable.", "howto:epson-plq35")


def plugged(needed: set[str]) -> list[dict]:
    """One line for all devices of this CSP."""
    seen = devices.look(needed)
    if "bob-periservices" in needed:         # passbook_printer() says more about it
        seen.pop("printer", None)
    if not seen:
        return []
    off = ", ".join(devices.NAMES[d] for d, on in seen.items() if not on)
    if off:
        return [_row("Devices", "warn", f"Not connected: {off}. Check the USB cable.")]
    return [_row("Devices", "ok", "All connected")]


def _answers(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def rd_port(key: str) -> dict:
    name = "Fingerprint connection (port 11100)"
    with ThreadPoolExecutor(len(RD_PORTS)) as ex:
        found = any(ex.map(_answers, RD_PORTS))
    if found:
        return _row(name, "ok", "The browser can reach the fingerprint service")
    return _row(name, "warn", "No answer. Restart the fingerprint service.", "service:" + key)


def login_ready(bank: str, needs: list[tuple[str, bool]]) -> list[dict]:
    """Is all the software there that this bank's login asks for? needs: (name, installed)."""
    if not needs:
        return []
    missing = [n for n, ok in needs if not ok]
    if missing:
        return [_row(f"{bank} login", "bad", "Not installed: " + ", ".join(missing), "dashboard")]
    return [_row(f"{bank} login", "ok", "Everything it needs is installed: " + ", ".join(n for n, _ in needs))]


def run(needed: set[str], pending: int, bank: str = "", login: list[tuple[str, bool]] | None = None) -> list[dict]:
    """needed: package ids this PC uses. pending: how many of them must be installed or updated.
    bank, login: see login_ready."""
    jobs = [lambda: login_ready(bank, login or []), internet, lambda: [disk()],
            lambda: [_row("Bank software", "bad", f"{pending} to install or update", "dashboard") if pending else
                     _row("Bank software", "ok", "All installed and up to date")]]
    rd = [(label, key) for label, key in (("Fingerprint service (Morpho)", "l1rd"),
                                          ("Fingerprint service (Mantra)", "mantra-l1rd")) if key in needed]
    for label, key in rd:
        jobs.append(lambda label=label, key=key: [service(label, key)])
    if rd:
        jobs.append(lambda: [rd_port(rd[0][1])])
    if "periservices" in needed:
        jobs.append(lambda: [service("SBI PeriServices", "periservices")])
    if "bob-periservices" in needed:
        jobs.append(lambda: [service("BOB PeriServices", "periservices")])
        jobs.append(lambda: [passbook_printer()])
    jobs.append(lambda: plugged(needed))

    def safe(job):
        try:
            return job()
        except Exception as e:  # noqa: BLE001
            up.log.warning("system check: %s", e)
            return []
    with ThreadPoolExecutor(len(jobs)) as ex:
        return [row for rows in ex.map(safe, jobs) for row in rows]
