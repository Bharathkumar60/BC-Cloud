"""BC Cloud puts its own work right, with fixed rules and only where something does not work.

* An installation that was cut off (PC switched off, BC Cloud ended, internet gone) is written down in FILE while it runs.
  At the next check it is taken up again by itself. If the setup had already begun to change the PC, what it left is
  removed first and the software is installed fresh. A download goes on where it stopped.
* Software that Windows lists as installed, but whose service or program file is gone, is installed fresh.

Limits, so that a PC is never kept busy with something that cannot work: MAX_CUT / MAX_NET starts for one installation,
one repair in a week. Never while an SBI Kiosk window is open (bc_cloud.py), never while nobody is logged in.

Morpho, MorphoAgent and Mantra (installhelp.ONCE) are not wiped by themselves: on 24 Dec 2026 a wiped and reinstalled
Morpho brought an old certificate file back and stopped the finger capture. Half installed, they are installed again the
normal way; damaged, the admin is told and SBI Kiosk offers the CSP "Reinstall" (kioskgate.py).
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Iterable

import installhelp
import svcwatch as sw
import updater as up

FILE = up.ROOT / "install_running.json"
REPAIRED = up.ROOT / "repaired.json"
MAX_CUT, MAX_NET = 2, 5
REPAIR_AGAIN_S = 7 * 86400
SETTLE_S = 10 * 60
TIDY_AFTER_S = 14 * 86400
NET = ("offline", "download")                # reasons of installhelp.py that go away by themselves

_lock = threading.RLock()


def _read(path: Path) -> dict:
    try:
        d = json.loads(path.read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: Path, d: dict) -> None:
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(d))
            f.flush()
            os.fsync(f.fileno())             # it must survive a power cut
        os.replace(tmp, path)
    except OSError as e:
        up.log.warning("%s: %s", path.name, e)


# ------------------------------------------------------------------ what is being installed
def left() -> dict[str, dict]:
    return {k: v for k, v in _read(FILE).items() if isinstance(v, dict)}


def begin(pkgs: Iterable[up.Package], fresh: Iterable[str]) -> None:
    """Called before an installation. phase: "waiting" | "changing" (the PC was touched)."""
    with _lock:
        d, fresh = left(), set(fresh)
        for p in pkgs:
            old = d.get(p.id, {})
            d[p.id] = {"fresh": p.id in fresh, "phase": old.get("phase", "waiting"), "tries": int(old.get("tries", 0)) + 1}
        _write(FILE, d)


def changing(pid: str) -> None:
    with _lock:
        d = left()
        if pid in d and d[pid].get("phase") != "changing":
            d[pid]["phase"] = "changing"
            _write(FILE, d)


def finished(pid: str, reason: str = "") -> None:
    """It ended, well or not. Without internet it stays on the list and goes on by itself later."""
    with _lock:
        d = left()
        if pid in d and not (reason in NET and int(d[pid].get("tries", 0)) < MAX_NET):
            del d[pid]
            _write(FILE, d)


def plan(packages: list[up.Package], statuses: dict) -> tuple[list[up.Package], set[str], list[up.Package]]:
    """(to install now, those of them to install fresh, given up). Cleans the list."""
    by_id = {p.id: p for p in packages}
    todo, fresh, gave_up = [], set(), []
    for pid, it in left().items():
        p, st = by_id.get(pid), statuses.get(pid)
        cut = it.get("phase") == "changing"
        clean = bool(it.get("fresh")) or (cut and pid in installhelp.FRESH)
        if not p or not p.url or not st or not (clean or st.needs_action):
            finished(pid)
        elif int(it.get("tries", 0)) >= (MAX_CUT + 1 if cut else MAX_NET):
            finished(pid)
            gave_up.append(p)
        else:
            todo.append(p)
            if clean:
                fresh.add(pid)
    return todo, fresh, gave_up


# ------------------------------------------------------------------ a setup that outlived BC Cloud
def _setups_running() -> bool:
    """Is a setup BC Cloud had started still at work, or Windows Installer?"""
    if not up.IS_WINDOWS:
        return False
    if sw.Windows().msi_running():
        return True
    return bool(up.programs_in(up.DOWNLOADS))


def settle(report: Callable[[str], None] = lambda s: None) -> bool:
    """Wait for it, at most 10 minutes, then end it: two setups at once spoil each other. True if there was one."""
    end, seen = time.monotonic() + SETTLE_S, False
    while _setups_running():
        if not seen:
            up.log.info("a setup from before is still running: waiting for it")
            report("Waiting for another installation to finish")
        seen = True
        if time.monotonic() > end:
            up.log.warning("the setup from before does not end: ending it")
            up.close_programs_in(up.DOWNLOADS)
            break
        time.sleep(5)
    return seen


# ------------------------------------------------------------------ installed, but damaged
_suspect: set[str] = set()                   # damaged at the last check too


def damaged(manifest, statuses: dict, chosen: set | None, win) -> list[str]:
    """Package ids that Windows calls installed while the service or its program is not there (or all of its services)."""
    names: dict[str, list[str]] = {}
    for pid, name in sw.wanted_services(manifest, statuses, chosen):
        names.setdefault(pid, []).append(name)
    return [pid for pid, all_ in names.items() if statuses[pid].state in ("Up to date", "Newer than server")
            and all(win.gone(n) for n in all_)]


def look(manifest, statuses: dict, chosen: set | None, win=None) -> list[str]:
    """Worker thread, at every check (10 minutes). Only what was damaged at two checks in a row and was not repaired
    this week: a setup that is just running must not look like damage."""
    global _suspect
    if win is None:
        if not up.IS_WINDOWS:
            return []
        win = sw.Windows()
    now = set(damaged(manifest, statuses, chosen, win))
    sure, _suspect = now & _suspect, now
    done = _read(REPAIRED)
    return sorted(p for p in sure if abs(time.time() - float(done.get(p, 0) or 0)) > REPAIR_AGAIN_S)


def note_repair(pid: str) -> None:
    with _lock:
        _write(REPAIRED, {**_read(REPAIRED), pid: time.time()})


# ------------------------------------------------------------------ files nobody needs any more
def tidy() -> None:
    """Half downloads that were not touched for two weeks."""
    for f in (*up.DOWNLOADS.glob("*.part"), *up.DOWNLOADS.glob("*.part.state")):
        try:
            if time.time() - f.stat().st_mtime > TIDY_AFTER_S:
                f.unlink()
        except OSError:
            continue
