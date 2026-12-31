"""Known problems: what was found at one CSP is recognised and cleared at every other one, by fixed rules (no AI service).

Each entry has a check that only looks, and a repair that is part of BC Cloud. The repair runs only on a PC where the check
finds the problem two looks in a row; what works is never touched. After MAX_FAILS repairs that did not help it stops for a
day and tells the admin. A new kind of problem needs a new entry here, so a new BC Cloud.

The update list can only switch an entry (no release needed), it can never bring a command, a path or a script:
    "known_problems": {"black-windows": {"on": false}, "rd-silent": {"only": ["1A68Z559"]}}

Repairs that live elsewhere: stopped services (svcwatch.py), missing Visual C++ (runtimes.py), installations that were cut
off and damaged software (repair.py). Never here by themselves: anything that touches Morpho's certdata (RD, 24 Dec 2026).
"""
from __future__ import annotations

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


# Asks the RD service over and over, also while a finger is being taken. Off until a real Morpho has shown that this does not
# disturb the capture: CSPs reported the finger on 31 Dec 2026, half an hour after 1.0.37 came out.
OFF_BY_ITSELF = {"rd-silent"}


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


# ------------------------------------------------------------------ Morpho does not answer
class Silent:
    """The RD service "runs" but gives no answer any more, for SILENT_S on end. Only when it did answer before, so a PC
    where it cannot be asked is left alone. A capture ends after 10 to 20 seconds, so it is never cut off by this."""
    ASK_EVERY_S, SILENT_S, STUCK_S = 30, 120, 180

    def __init__(self, running, ask=rdstate.state, clock=time.monotonic) -> None:
        self.running, self.ask, self.clock = running, ask, clock
        self.answered, self.since, self.used, self.noted, self.last = False, None, None, False, ""

    def found(self) -> bool:
        now = self.clock()
        if not self.running():
            self.since = self.used = None
            return False
        self.last = self.ask()
        if self.last:
            self.answered, self.since = True, None
            if self.last != "USED":
                self.used, self.noted = None, False
            elif self.used is None:
                self.used = now
            elif now - self.used >= self.STUCK_S and not self.noted:
                self.noted = True            # looked at only, until it is known from real devices what this means
                up.log.warning("Morpho says USED for %d s", now - self.used)
            return False
        if self.since is None:
            self.since = now
        return self.answered and now - self.since >= self.SILENT_S

    def repair(self) -> bool:
        self.since = None
        return restart_rd() != rdstate.NO_ANSWER


def restart_rd(wait: float = 75) -> str:
    """Restart the Morpho RD service. The bank page stays open. Returns what it says afterwards."""
    morphocert.restart()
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


# ------------------------------------------------------------------ start
KEEPER: Keeper | None = None


def start(app) -> None:
    """Called once by the BC Cloud window (also when it only runs as the icon by the clock)."""
    global KEEPER
    if not IS_WINDOWS or KEEPER:
        return
    win = sw.Windows()

    def morpho_runs() -> bool:
        used = {n for _, n in sw.wanted_services(app.manifest, app.statuses, up.my_devices())}
        return morphocert.SERVICE in used and win.state(morphocert.SERVICE) == sw.RUNNING

    def on(pid: str) -> bool:
        return bool(app.manifest) and allowed(app.manifest.raw, pid, app.session.user_id if app.session else "")

    def tell(p: Problem, ok: bool) -> None:
        auth.queue_event("repair", p.name, "", ok, "BC Cloud repaired it by itself" if ok else "BC Cloud could not repair it")
        app.events.put(("call", app.flush_report))

    silent = Silent(morpho_runs)
    lost = morphousb.Lost(morpho_runs, restart_rd)
    KEEPER = Keeper([Problem("black-windows", "Black Morpho windows", lambda: bool(consoles.visible()), consoles.fix),
                     Problem("rd-silent", "Morpho RD service gave no answer", silent.found, silent.repair,
                             every=Silent.ASK_EVERY_S, again=30 * 60),
                     Problem("morpho-usb", "Morpho was plugged in but not connected", lost.found, lost.repair,
                             every=morphousb.Lost.ASK_EVERY_S, again=10 * 60)],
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
