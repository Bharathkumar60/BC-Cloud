"""Known problems: what was found at one CSP is recognised and cleared at every other one, by fixed rules (no AI service).

Each entry has a check that only looks, and a repair that is part of BC Cloud. The repair runs only on a PC where the check
finds the problem two looks in a row; what works is never touched. After MAX_FAILS repairs that did not help it stops for a
day and tells the admin. A new kind of problem needs a new entry here, so a new BC Cloud.

The update list can only switch an entry (no release needed), it can never bring a command, a path or a script:
    "known_problems": {"black-windows": {"on": true, "only": ["1A68Z559"]}}

Repairs that live elsewhere: stopped services (svcwatch.py), missing Visual C++ (runtimes.py), installations that were cut
off and damaged software (repair.py). Nothing here asks the Morpho RD service over and over: CSPs reported the finger on 31 Dec
2026, half an hour after a version that did so. Never here by themselves: anything that touches Morpho's certdata (RD, 24 Dec 2026).
"""
from __future__ import annotations

import ctypes
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import auth
import consoles
import kiosk
import morphocert
import morphousb
import rdstate
import svcwatch as sw
import updater as up

IS_WINDOWS = os.name == "nt"
LOOK_EVERY_S = 5
MAX_FAILS, REST_S = 2, 24 * 3600
TELL_AGAIN_S = 24 * 3600                     # the same problem on the same PC: one line a day for the admin


@dataclass
class Problem:
    id: str
    name: str                                # for the admin
    found: Callable[[], bool]
    repair: Callable[[], bool]               # True = it is gone
    every: float = LOOK_EVERY_S
    again: float = 60                        # not sooner after a repair
    next: float = 0.0
    seen: bool = False
    fails: int = 0
    told: dict = field(default_factory=dict)


# Off until the update list switches them on.
OFF_BY_ITSELF = {"black-windows"}


def allowed(raw: dict | None, pid: str, user_id: str) -> bool:
    """The switch in the update list. Without one, or with one that makes no sense, the entry is on (OFF_BY_ITSELF: off)."""
    all_ = (raw or {}).get("known_problems")
    s = all_.get(pid) if isinstance(all_, dict) else None
    if pid in OFF_BY_ITSELF and not (isinstance(s, dict) and s.get("on") is True):
        return False
    if not isinstance(s, dict):
        return True
    only = s.get("only")
    if isinstance(only, list) and user_id.upper() not in {str(x).strip().upper() for x in only}:
        return False
    return s.get("on") is not False


class Keeper:
    def __init__(self, problems, on, free, tell, clock=time.monotonic) -> None:
        self.problems, self.on, self.free, self.tell, self.clock = problems, on, free, tell, clock

    def _tell(self, p: Problem, ok: bool) -> None:
        now = self.clock()
        if now - p.told.get(ok, -TELL_AGAIN_S) >= TELL_AGAIN_S:
            p.told[ok] = now
            self.tell(p, ok)

    def tick(self) -> list[str]:
        """One look at each entry that is due. Returns the ids it repaired."""
        done = []
        for p in self.problems:
            now = self.clock()
            if now < p.next or not self.on(p.id) or not self.free():
                continue
            p.next = now + p.every
            try:
                if not p.found():
                    p.seen = False
                    continue
                if not p.seen:               # it can be there for a moment on a healthy PC too
                    p.seen = True
                    continue
                p.seen = False
                ok = bool(p.repair())
            except Exception as e:  # noqa: BLE001 - one entry must not stop the others
                up.log.warning("known problem %s: %s", p.id, e)
                ok = False
            (up.log.info if ok else up.log.warning)("known problem %s: %s", p.id, "repaired" if ok else "not repaired")
            self._tell(p, ok)
            p.fails = 0 if ok else p.fails + 1
            p.next = self.clock() + (REST_S if p.fails >= MAX_FAILS else p.again)
            if p.fails >= MAX_FAILS:
                p.fails = 0
            if ok:
                done.append(p.id)
        return done


# ------------------------------------------------------------------ the Morpho RD service
def restart_rd(wait: float = 75, how=morphocert.restart) -> str:
    """Restart the Morpho RD service. The bank page stays open. Returns what it says afterwards."""
    how()
    end, last = time.monotonic() + wait, rdstate.NO_ANSWER
    while time.monotonic() < end:
        time.sleep(2)
        last = rdstate.state(5)
        if last == "READY":
            break
        if last and time.monotonic() > end - wait + 15:      # it answers, but it has no device
            break
    up.log.info("Morpho RD service restarted: %s", last or "no answer")
    return last


# ------------------------------------------------------------------ the button "Fix fingerprint"
AGAIN = ("Put the finger again. If the amount was already submitted, check that transaction first.\n\n"
         "If the finger is still not captured, press Fix fingerprint again.")
_restarted = -1e9


def finger_help() -> tuple[str, str]:
    """The CSP says the finger is not captured. Works while the bank page is open and never closes it.
    ("done" | "cable" | "ready" | "missing", text). "ready" = Morpho says it is ready and was restarted a short while ago
    already: then only morphocert.fix() is left, which needs the CSP's yes."""
    global _restarted
    if not IS_WINDOWS or not up.service_exists(morphocert.SERVICE):
        return "missing", "Morpho L1 RD Service is not installed on this PC."
    before = rdstate.state()
    if before == "READY" and time.monotonic() - _restarted < 15 * 60:
        return "ready", ""
    if before in ("NOTREADY", rdstate.NO_ANSWER):        # plugged in, but Windows has not connected it?
        try:
            seen = morphousb.errors()
            if morphousb.broken(seen):
                morphousb.connect()
            elif seen and not any(seen) and before == "NOTREADY":
                morphousb.reset()
        except Exception as e:  # noqa: BLE001
            up.log.warning("Morpho USB: %s", e)
    now = restart_rd()
    _restarted = time.monotonic()
    auth.queue_event("repair", "Fix fingerprint", "", now == "READY", f"Morpho before: {before or 'no answer'}, after: {now or 'no answer'}")
    if now == "READY":
        return "done", "Morpho is ready.\n" + AGAIN
    if now == "USED":
        return "done", AGAIN
    return "cable", "Morpho is not ready. Take its USB cable out, plug it in again, wait 1 minute and put the finger again."


# ------------------------------------------------------------------ once after each update of BC Cloud
ONCE_FILE = up.ROOT / "morpho-restarted.json"
IDLE_S = 60


def _idle() -> float:
    """Seconds since the last key or mouse movement."""
    class Info(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]
    i = Info(ctypes.sizeof(Info))
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(i)):
        return 0
    return ((ctypes.windll.kernel32.GetTickCount() - i.tick) & 0xFFFFFFFF) / 1000


def _had_the_faulty_one() -> bool:
    """Was 25.9.46 on this PC, the version after which CSPs reported the finger? Its installation is in the log; and when
    25.9.48 was the next one, its guard wrote that 25.9.48 works (versions before 25.9.46 had no guard). Never the number of a later
    version here: the guard of 25.9.48 writes that line on every PC."""
    try:
        text = (up.LOGS / "bc_cloud.log").read_text("utf-8", "replace")
    except OSError:
        return False
    return "self-update: 25.9.46 " in text or "self-update: 25.9.48 works" in text


def once(app, win, idle=_idle, wait=time.sleep) -> bool:
    """RD, 31 Dec 2026: the first press of Fix fingerprint, by itself, one time after each update of BC Cloud. It
    restarts the Morpho RD service. PCs that had 25.9.46 (SBI only, the first time only) also get a new certdata: the old file goes
    to the backup folder and the service registers the device again, which needs the internet. Only when nobody has used the PC for a minute, no SBI Kiosk is open and no finger is being taken."""
    first = not ONCE_FILE.exists()
    try:
        if json.loads(ONCE_FILE.read_text("utf-8"))["version"] == up.APP_VERSION:
            return False
    except (OSError, ValueError, KeyError, TypeError):
        pass
    while True:
        wait(15)
        try:
            if not app.manifest or not app.statuses or app.busy or morphocert.working.is_set() or kiosk._opening.locked():
                continue
            used = {n for _, n in sw.wanted_services(app.manifest, app.statuses, up.my_devices())}
            if morphocert.SERVICE not in used or win.state(morphocert.SERVICE) != sw.RUNNING:
                continue                         # a stopped one gets a fresh start from svcwatch.py
            cert = first and morphocert.for_this_bank() and any(f.exists() for f in morphocert.FILES) and _had_the_faulty_one()
            if cert and app.manifest.source != "online":
                continue
            if idle() < IDLE_S or win.msi_running() or kiosk.in_use() or rdstate.state(5) == "USED":
                continue
            up.ROOT.mkdir(parents=True, exist_ok=True)
            ONCE_FILE.write_text(json.dumps({"version": up.APP_VERSION}), "utf-8")      # first: never twice for one version
            now = restart_rd(how=morphocert.renew) if cert else restart_rd()
            auth.queue_event("repair", "Fix fingerprint", "", now == "READY", f"By itself after the update{', new certdata' if cert else ''}: "
                             f"{now or 'no answer'}")
            app.events.put(("call", app.flush_report))
            return True
        except Exception as e:  # noqa: BLE001 - must never disturb BC Cloud
            up.log.warning("morpho restart: %s", e)
            return False


# ------------------------------------------------------------------ start
KEEPER: Keeper | None = None


def start(app) -> None:
    """Called once by the BC Cloud window (also when it only runs as the icon by the clock)."""
    global KEEPER
    if not IS_WINDOWS or KEEPER:
        return
    win = sw.Windows()
    threading.Thread(target=once, args=(app, win), daemon=True, name="morpho-once").start()

    def on(pid: str) -> bool:
        return bool(app.manifest) and allowed(app.manifest.raw, pid, app.session.user_id if app.session else "")

    def tell(p: Problem, ok: bool) -> None:
        auth.queue_event("repair", p.name, "", ok, "BC Cloud repaired it by itself" if ok else "BC Cloud could not repair it")
        app.events.put(("call", app.flush_report))

    KEEPER = Keeper([Problem("black-windows", "Black Morpho windows", lambda: bool(consoles.visible()), consoles.fix)],
                    on, lambda: not app.busy and not morphocert.working.is_set() and not win.msi_running()
                    and not kiosk._opening.locked(), tell)

    def run() -> None:
        while True:
            time.sleep(LOOK_EVERY_S)
            try:
                KEEPER.tick()
            except Exception as e:  # noqa: BLE001 - must never stop looking
                up.log.warning("known problems: %s", e)
    threading.Thread(target=run, daemon=True, name="known-problems").start()
