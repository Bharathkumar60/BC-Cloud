"""Before SBI Kiosk opens: are PeriServices and the Morpho ready? If they are, it opens at once and nothing is restarted.
Only if one is not ready, the CSP is asked whether to restart them (RD's choice, 30 Dec 2026).

With "ask_always": true as well, the CSP is asked at every opening, also when all is ready (RD, 1 Jan 2027: never restart without
asking). Then a Morpho service that gives no answer counts as not ready.

Off unless the update list says "ask_restart": true: "ready" does not prove that a finger is taken, and up to 1.0.36 the restart at
every opening gave a fresh service each time (31 Dec 2026).

It never keeps SBI Kiosk from opening: every question ends by itself, and every window has a button that opens it now."""
from __future__ import annotations

import threading
import time
import tkinter as tk

import kiosk
import rdstate
import svcwatch as sw
import updater as up
from lang import T

ASK_S, READY_S, WAIT_S = 60, 60, 120         # question; after the restart (an RD service took 40 s to answer); for the USB cable
STARTED_S = 10                               # services that were started a moment ago get this long
MORPHO, MANTRA = {"l1rd", "morphoagent"}, "mantra-l1rd"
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
        asked = set(state)

        def after() -> dict[str, bool]:      # a service that was just restarted and does not answer yet is not ready
            s = now()
            return {k: s.get(k, False) for k in NAMES if k in asked or k in s}
        self.pressed.clear()
        self.answer = ""
        self._ui(self.show, "wait", {k: None for k in state})
        job = threading.Thread(target=kiosk.restart_services, args=(dict(cfg, restart_l1=True, restart_peri=True),), daemon=True)
        job.start()
        while job.is_alive() and not self.pressed.is_set():
            job.join(0.3)
        state = self._until(after, READY_S, "wait")
        end = time.monotonic() + WAIT_S
        while bad(state) and self.answer != "open" and time.monotonic() < end:
            self._ask("cable", state, 3, ended="again")          # looks again every 3 seconds by itself
            if self.answer != "open":
                state = after()
        up.log.info("SBI Kiosk opens after the restart: %s%s", state, ", as the CSP asked" if self.answer == "open" else "")

    def _until(self, now, seconds: float, mode: str = "") -> dict[str, bool]:
        end, state = time.monotonic() + seconds, now()
        while bad(state) and time.monotonic() < end and self.answer != "open":
            if mode:
                self._ui(self.show, mode, {k: ok or None for k, ok in state.items()})
            self.pressed.wait(1)
            state = now()
        return state

    def _ask(self, mode: str, state: dict, seconds: float, ended: str = "open") -> str:
        self.answer = ""
        self.pressed.clear()
        self._ui(self.show, mode, state)
        self.pressed.wait(seconds)
        self.answer = self.answer or ended
        return self.answer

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
        """mode: "ask" | "wait" (restarting) | "cable" (still not ready). state: True ready, False not, None = being looked at"""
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
        cable = mode == "cable" and state.get("morpho") is False
        head = {"ask": "Restart PeriServices and Morpho?" if "morpho" in state else "Restart PeriServices?", "wait": "Restarting…",
                "cable": "Morpho is still not ready" if cable else "PeriServices is still not ready"}[mode]
        text = {"ask": "What is shown in red is not ready. The restart takes up to half a minute." if bad(state) else
                "Everything is ready. If the fingerprint was not taken last time, press Yes. It takes up to half a minute.",
                "wait": "SBI Kiosk opens by itself when everything is ready.",
                "cable": "Pull out the USB cable of the Morpho and plug it in again. SBI Kiosk opens when it is ready." if cable else
                "Restart the PC when your work is finished. If it stays like this, tell BC Cloud support."}[mode]
        tk.Label(w, text=T(head), bg="white", fg=C["red"] if mode == "cable" else C["navy"], font=("Segoe UI Semibold", 14),
                 wraplength=420, justify="left").pack(anchor="w", padx=22, pady=(18, 2))
        tk.Label(w, text=T(text), bg="white", fg=C["text"], font=("Segoe UI", 10), wraplength=420, justify="left").pack(
            anchor="w", padx=22, pady=(0, 10))
        for k, ok in state.items():
            f = tk.Frame(w, bg=C["soft"], highlightbackground=C["line"], highlightthickness=1)
            f.pack(fill="x", padx=22, pady=2)
            tk.Label(f, text=NAMES[k], bg=C["soft"], fg=C["text"], font=("Segoe UI Semibold", 10)).pack(side="left", padx=10, pady=7)
            label, col = ("Ready", "green") if ok else ("Not ready", "red") if ok is False else ("Looking…", "orange")
            tk.Label(f, text=T(label), bg=C["soft"], fg=C[col], font=("Segoe UI Semibold", 9)).pack(side="right", padx=10)
        row = tk.Frame(w, bg="white")
        row.pack(fill="x", padx=22, pady=16)
        if mode == "ask":
            app.button(row, "Yes, restart", lambda: self._press("restart"), True).pack(side="right")
        elif mode == "cable":
            app.button(row, "Look again", lambda: self._press("again"), True).pack(side="right")
        app.button(row, "No, open now" if mode == "ask" else "Open now", lambda: self._press("open"), False).pack(
            side="right", padx=8)
        w.update_idletasks()
        x, y = at or ((w.winfo_screenwidth() - max(440, w.winfo_reqwidth())) // 2, (w.winfo_screenheight() - w.winfo_reqheight()) // 3)
        w.geometry(f"{max(440, w.winfo_reqwidth())}x{w.winfo_reqheight()}+{x}+{y}")
        w.lift()
        w.attributes("-topmost", True)       # the CSP pressed SBI Kiosk a moment ago
        # a timer of the window itself would outlive it, and Tk gives its name to the next button: it pressed "Open now"
        app.after(1500, lambda: w.winfo_exists() and w.attributes("-topmost", False))
