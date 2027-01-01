"""Before SBI Kiosk opens: restart PeriServices and the Morpho service? Nothing is ever restarted without asking.
A small window (RD, 1 Jan 2027): the names, Restart and Close. Restart does both at once; each gets a tick when it is back, and
SBI Kiosk opens by itself. Close opens it without a restart.

The update list: "ask_restart": true asks when one is not ready, with "ask_always": true as well at every opening.

It never keeps SBI Kiosk from opening: the question and the waiting end by themselves, and Close opens it now."""
from __future__ import annotations

import threading
import time
import tkinter as tk

import kiosk
import rdstate
import svcwatch as sw
import updater as up
from lang import T

ASK_S, READY_S = 60, 60                      # question; after the restart (an RD service took 40 s to answer)
TICKS_S = 1
UNPLUGGED_S = 15                             # the service answers but has no device for so long: there is nothing to wait for
STARTED_S = 10                               # services that were started a moment ago get this long
MORPHO, MANTRA = {"l1rd", "morphoagent"}, "mantra-l1rd"
WIDTH = 280
NAMES = {"peri": "PeriServices", "morpho": "Morpho"}


def uses_morpho(chosen: set | None, statuses: dict) -> bool:
    """A CSP with a Mantra as well may work with that one: then an unplugged Morpho is no fault."""
    there = {i for i, s in statuses.items() if s.installed}
    have = chosen if chosen is not None else there
    return bool(MORPHO & have) and MANTRA not in have


def look(win, morpho: bool, silent_is_bad: bool = False) -> dict[str, bool]:
    """{"peri": ready, "morpho": ready}; what this PC does not have is left out. USED = a finger is being taken: ready."""
    out = {}
    s = win.state(kiosk.PERI)
    if s in (sw.RUNNING, sw.STOPPED, sw.START_PENDING):
        out["peri"] = s == sw.RUNNING
    if morpho:
        s = rdstate.state(4)                 # no answer: kioskgate.py and known.py look after the service itself
        if s or silent_is_bad:
            out["morpho"] = bool(s) and s != "NOTREADY"
    return out


def bad(state: dict[str, bool]) -> list[str]:
    return [k for k, ok in state.items() if not ok]


class Ask:
    def __init__(self, app, colors: dict, win=None) -> None:
        self.app, self.C, self.win = app, colors, win
        self.box: tk.Toplevel | None = None
        self.answer = ""
        self.pressed = threading.Event()

    # -------------------------------------------------------------- opening thread
    def before(self, started: list[str]):
        """For kiosk.handle_open(before=…)."""
        def run(cfg: dict) -> None:
            if not cfg.get("ask_restart"):       # as up to 1.0.36, unless the update list switches the question on
                kiosk.restart_services(cfg)
                return
            try:
                self._run(cfg, started)
            except Exception as e:  # noqa: BLE001 - SBI Kiosk must open anyway
                up.log.warning("kiosk question: %s", e)
            finally:
                self._ui(self.close)
        return run

    def _run(self, cfg: dict, started: list[str]) -> None:
        win = self.win or sw.Windows()
        morpho, always = uses_morpho(up.my_devices(), self.app.statuses), cfg.get("ask_always") is True
        t = time.monotonic()

        def now() -> dict[str, bool]:
            return look(win, morpho, always)
        state = self._until(now, STARTED_S) if started else now()
        up.log.info("SBI Kiosk: %s, looked for %.1f s", state or "nothing to look at", time.monotonic() - t)
        if not state or not (always or bad(state)):
            return
        if self._ask("ask", state, ASK_S) != "restart":
            return
        self.pressed.clear()
        self.answer = ""
        names = list(state)
        self._ui(self.show, "wait", dict.fromkeys(names, False))
        job = threading.Thread(target=kiosk.restart_services, args=(dict(cfg, restart_l1=True, restart_peri=True),), daemon=True)
        job.start()
        while job.is_alive() and not self.pressed.is_set():
            job.join(0.3)
        since, end = None, time.monotonic() + READY_S
        while self.answer != "open":
            state = {k: now().get(k, False) for k in names}      # one that does not answer yet is not ready
            self._ui(self.show, "wait", state)
            t = time.monotonic()
            unplugged = bad(state) == ["morpho"] and rdstate.state(4) == "NOTREADY"
            since = (since or t) if unplugged else None
            if not bad(state) or t >= end or (since and t - since >= UNPLUGGED_S):
                break
            self.pressed.wait(1)
        if not bad(state):
            self.pressed.wait(TICKS_S)                           # the ticks are seen
        up.log.info("SBI Kiosk opens after the restart: %s%s", state, ", as the CSP asked" if self.answer == "open" else "")

    def _until(self, now, seconds: float) -> dict[str, bool]:
        end, state = time.monotonic() + seconds, now()
        while bad(state) and time.monotonic() < end:
            time.sleep(1)
            state = now()
        return state

    def _ask(self, mode: str, state: dict, seconds: float) -> str:
        self.answer = ""
        self.pressed.clear()
        self._ui(self.show, mode, state)
        self.pressed.wait(seconds)
        return self.answer or "open"

    def _ui(self, fn, *args) -> None:
        self.app.events.put(("call", fn, *args))

    # -------------------------------------------------------------- window (main thread)
    def _press(self, what: str) -> None:
        self.answer = what
        self.pressed.set()

    def close(self) -> None:
        if self.box is not None and self.box.winfo_exists():
            self.box.destroy()
        self.box, self.drawn = None, None

    drawn = None

    def show(self, mode: str, state: dict) -> None:
        """mode: "ask" | "wait" (restarting: True = it is back, it gets a tick)"""
        if self.drawn == (mode, state) and self.box is not None and self.box.winfo_exists():
            return                           # nothing new: the buttons stay under the mouse
        at = None
        if self.box is not None and self.box.winfo_exists():
            at = self.box.winfo_x(), self.box.winfo_y()
        self.close()
        self.drawn = (mode, dict(state))
        C, app = self.C, self.app
        w = self.box = tk.Toplevel(app)
        w.title("SBI Kiosk")
        w.configure(bg="white")
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", lambda: self._press("open"))
        tk.Label(w, text=T("Restart?" if mode == "ask" else "Restarting…"), bg="white", fg=C["navy"],
                 font=("Segoe UI Semibold", 13)).pack(anchor="w", padx=20, pady=(14, 6))
        for k, ok in state.items():
            f = tk.Frame(w, bg="white")
            f.pack(fill="x", padx=20, pady=1)
            done = mode == "wait" and ok
            tk.Label(f, text="✓" if done else "•", width=2, bg="white", fg=C["green"] if done else C["text"],
                     font=("Segoe UI Semibold", 12)).pack(side="left")
            tk.Label(f, text=NAMES[k], bg="white", fg=C["text"], font=("Segoe UI", 11)).pack(side="left")
        row = tk.Frame(w, bg="white")
        row.pack(fill="x", padx=20, pady=14)
        if mode == "ask":
            app.button(row, "Restart", lambda: self._press("restart"), True).pack(side="right")
        app.button(row, "Close", lambda: self._press("open"), False).pack(side="right", padx=8)
        w.update_idletasks()
        x, y = at or ((w.winfo_screenwidth() - max(WIDTH, w.winfo_reqwidth())) // 2, (w.winfo_screenheight() - w.winfo_reqheight()) // 3)
        w.geometry(f"{max(WIDTH, w.winfo_reqwidth())}x{w.winfo_reqheight()}+{x}+{y}")
        w.lift()
        w.attributes("-topmost", True)       # the CSP pressed SBI Kiosk a moment ago
        # a timer of the window itself would outlive it, and Tk gives its name to the next button: it pressed "Open now"
        app.after(1500, lambda: w.winfo_exists() and w.attributes("-topmost", False))
