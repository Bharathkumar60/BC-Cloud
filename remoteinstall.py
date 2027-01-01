"""Install now of the admin page: BC Cloud installs what this PC needs, and nobody has to press anything here.

The quick poll (every 3 minutes, auth.py) tells the server what is missing, old or broken here, and brings back the number of a
request when the admin pressed Install now, with the software the admin chose or none = all this PC needs. Chosen software is
installed also when the CSP never picked that device; nothing else is touched.

* It waits while SBI Kiosk is open or opening. Banks also work in the normal browser (some SBI CSPs too), which BC Cloud cannot
  see: it waits until nobody has touched the PC for IDLE_S.
* It goes through App.run_install like every other installation, so one that was cut off goes on by itself (repair.py).
* The CSP sees a small note in the corner. It never takes the keyboard.
* Morpho and Mantra are never wiped (installhelp.ONCE): missing or old they are installed the normal way, damaged they are left
  to the CSP's Reinstall.
"""
from __future__ import annotations

import ctypes
import json
import re
import threading
import time
import tkinter as tk
from tkinter import ttk

import auth
import installhelp
import kiosk
import notifystyles
import repair
import svcwatch as sw
import updater as up
from lang import T

FILE = up.ROOT / "remote_install.json"
TICK_MS = 15000
IDLE_S = 180
MAX_TRIES = 3                                # starts for one request (PC switched off in the middle)
SAY_AGAIN_S = 30 * 60
KINDS = {"Not installed": "m", "Update available": "o"}


# ------------------------------------------------------------------ what this PC needs
def needs(packages: list[up.Package], statuses: dict, chosen: set | None, broken=()) -> list[tuple[up.Package, str]]:
    """[(package, "m" missing | "o" old | "b" broken)]. A CSP who was never asked about the devices gets no driver for one
    that is only the usual choice of the bank."""
    out = []
    for p in packages:
        st = statuses.get(p.id)
        if not st or not p.url or not up.wanted(p, st, chosen if chosen is not None else set()):
            continue
        kind = KINDS.get(st.state) if st.needs_action else "b" if p.id in broken and p.id in installhelp.FRESH else None
        if kind:
            out.append((p, kind))
    return out


def picked(packages: list[up.Package], statuses: dict, only: tuple, broken=()) -> list[tuple[up.Package, str]]:
    """Of the software the admin chose, what is missing, old or broken here."""
    return needs([p for p in packages if p.id in only], statuses, set(only), broken)


def for_server(found: list, statuses: dict) -> str:
    """ "id~kind~version there~version wanted,…" (cleanNeeds_ in Code.gs)"""
    def clean(v: str) -> str:
        return re.sub(r"[^\w. -]", "", str(v or ""), flags=re.A)[:24]
    return ",".join(f"{p.id}~{k}~{clean(statuses[p.id].installed)}~{clean(p.version)}" for p, k in found)


def idle_seconds() -> float:
    """How long nobody has touched the keyboard or the mouse."""
    class Info(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    try:
        i = Info(ctypes.sizeof(Info), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(i)):
            return 0
        return ((ctypes.windll.kernel32.GetTickCount() - i.dwTime) & 0xFFFFFFFF) / 1000
    except (AttributeError, OSError):
        return 0


def _load() -> dict:
    try:
        d = json.loads(FILE.read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(d), encoding="utf-8")
    except OSError as e:
        up.log.warning("install now: %s", e)


class Remote:
    def __init__(self, app, colors: dict) -> None:
        self.app, self.C = app, colors
        self.mine = _load()                  # {"req", "state", "note", "tries", "said"}: the request this PC works on
        self.running = False
        self.broken: set[str] = set()
        self._before: set[str] = set()       # broken at the last look: only what is broken twice in a row counts
        self._seen: dict | None = None       # the check the last look was for
        self.note = Note(app, colors)

    # -------------------------------------------------------------- what is needed
    def look(self) -> None:
        """Worker thread, before every poll."""
        app = self.app
        m, st = app.manifest, app.statuses
        if not m or not st or app.locked() or m.source != "online":
            return                           # keep the last answer: without the update list nothing is known
        if st is not self._seen and up.IS_WINDOWS:
            self._seen = st
            now = set(repair.damaged(m, st, up.my_devices(), sw.Windows()))
            self.broken, self._before = now & self._before, now
        auth.needs_report = for_server(self.found(), st)

    def found(self, only: tuple = ()) -> list[tuple[up.Package, str]]:
        app = self.app
        if only:
            return picked(app.packages(app.bank_key()), app.statuses, only, self.broken)
        return needs(app.packages(app.bank_key()), app.statuses, up.my_devices(), self.broken)

    # -------------------------------------------------------------- main thread
    def start(self) -> None:
        self.app.after(TICK_MS, self._again)

    def _again(self) -> None:
        try:
            self.tick()
        except Exception:  # noqa: BLE001 - it must go on at the next tick
            up.log.exception("install now")
        self.app.after(TICK_MS, self._again)

    def _say(self, state: str, note: str = "") -> None:
        """Tell the admin page, once for each change."""
        if (self.mine.get("state"), self.mine.get("note")) == (state, note) and \
                abs(time.time() - self.mine.get("said", 0)) < SAY_AGAIN_S:
            return
        self.mine.update(state=state, note=note, said=time.time())
        _save(self.mine)
        auth.queue_event("remote", str(self.mine["req"]), state, state != "failed", note)
        self.app.flush_report()

    def wait_for(self) -> str:
        """Why it cannot start now; the admin reads this."""
        app = self.app
        if kiosk.in_use() or kiosk._opening.locked() or time.monotonic() - kiosk._launched < kiosk.STARTING_S or app.gate.lock.locked():
            return "SBI Kiosk is open"
        if idle_seconds() < IDLE_S:
            return "The CSP is using the PC"
        return ""

    def tick(self) -> None:
        req, only, app = auth.install_request, auth.install_only, self.app
        if not req or self.running or app.busy or app.locked() or not app.manifest or app.manifest.source != "online":
            return
        if self.mine.get("req") != req:
            self.mine = {"req": req, "tries": 0}
        elif self.mine.get("state") in ("done", "failed"):
            self._say(self.mine["state"], self.mine.get("note", ""))      # the server has not heard it yet
            return
        if app.updating():                   # the new BC Cloud comes first, it goes on after the restart
            return
        found = self.found(only)
        if not found:
            # after an installation the state is already "done" or "failed": here there was nothing to do from the start
            have = {p.id for p in app.packages(app.bank_key()) if p.url}
            if only and not have & set(only):
                self._say("failed", "This software is not for this bank")
            else:
                self._say("done", "It was installed already" if only and not self.mine.get("tries") else "")
            return
        if self.mine.get("tries", 0) >= MAX_TRIES:
            self._say("failed", "The PC was switched off in the middle, again and again")
            return
        why = self.wait_for()
        if why:
            self._say("waiting", why)
            return
        self.mine["tries"] = self.mine.get("tries", 0) + 1
        _save(self.mine)                     # before it starts: a power cut must count
        self._say("installing", ", ".join(p.name for p, _ in found))
        up.log.info("install now, asked by the admin: %s", ", ".join(f"{p.id} ({k})" for p, k in found))
        self.running = True
        self.note.show(found[0][0].name)
        app.run_install([p for p, _ in found], force={p.id for p, k in found if k == "b"}, ask=False, quiet=True)
        if not app.busy:                     # it did not start
            self.running = False
            self.note.close()

    def finished(self, results: list) -> None:
        """Called at the end of every installation."""
        if not self.running:
            return
        self.running = False
        bad = [(p, o) for p, o in results if not o.result.ok]
        reboot = any(o.result.reboot for _, o in results)
        self.broken -= {p.id for p, o in results if o.result.ok}
        if bad:
            self._say("failed", "; ".join(f"{p.name}: {o.detail.split(' · ')[0]}" for p, o in bad)[:280])
        else:
            self._say("done", "The PC must be restarted once" if reboot else "")
        self.note.end(not bad, reboot)


class Note:
    """The small note in the corner."""
    def __init__(self, app, colors: dict) -> None:
        self.app, self.C, self.win = app, colors, None

    def _alive(self) -> bool:
        return self.win is not None and bool(self.win.winfo_exists())

    def show(self, name: str) -> None:
        self.close()
        C = self.C
        w = self.win = tk.Toplevel(self.app)
        w.overrideredirect(True)
        w.geometry("+-9000+0")               # built out of sight; it opens without taking the keyboard
        w.attributes("-topmost", True)
        w.configure(bg="white", highlightbackground=C["line"], highlightcolor=C["line"], highlightthickness=1)
        top = tk.Frame(w, bg="white")
        top.pack(fill="x", padx=16, pady=(10, 0))
        tk.Label(top, text="BC Cloud", bg="white", fg=C["muted"], font=("Segoe UI Semibold", 10)).pack(side="left")
        tk.Button(top, text="✕", command=self.close, bg="white", fg=C["muted"], activebackground=C["soft"], bd=0,
                  relief="flat", font=("Segoe UI", 11), cursor="hand2").pack(side="right")
        self.head = tk.Label(w, bg="white", fg=C["text"], font=("Segoe UI Semibold", 12), wraplength=330, justify="left")
        self.head.pack(anchor="w", padx=16, pady=(4, 0))
        self.line = tk.Label(w, bg="white", fg=C["text"], font=("Segoe UI", 10), wraplength=330, justify="left")
        self.line.pack(anchor="w", padx=16, pady=(2, 10))
        self.bar = ttk.Progressbar(w, mode="determinate", maximum=100, length=330)
        self.bar.pack(fill="x", padx=16)
        self.pct = tk.Label(w, bg="white", fg=C["muted"], font=("Segoe UI Semibold", 10))
        self.pct.pack(anchor="w", padx=16, pady=(2, 10))
        self._text(f"Installing {name}", "You need not press anything. Do not switch off the PC until it ends.")

    def _text(self, head: str, line: str) -> None:
        self.head.config(text=T(head))
        self.line.config(text=T(line))
        w = self.win
        w.update_idletasks()
        _, _, right, bottom = notifystyles._work_area(w)
        w.geometry(f"+{right - w.winfo_reqwidth() - 16}+{bottom - w.winfo_reqheight() - 16}")

    def step(self, name: str) -> None:
        if self._alive():
            self.bar.config(value=0)
            self.pct.config(text="")
            self._text(f"Installing {name}", "You need not press anything. Do not switch off the PC until it ends.")

    def progress(self, what: str, percent: float) -> None:
        """what: Downloading or Installing"""
        if self._alive():
            self.bar.config(value=percent)
            self.pct.config(text=T(f"{what} {percent:.0f}%"))

    def end(self, ok: bool, reboot: bool) -> None:
        if not self._alive():
            return
        self.bar.pack_forget()
        self.pct.pack_forget()
        if ok:
            self._text("Installed", "Restart the PC once when your work is finished." if reboot else "You can go on with your work.")
        else:
            self._text("Did not install", "BC Cloud support was told. You need not do anything.")
        w = self.win                         # the timer belongs to the app: one of the window would outlive it (kioskask.py)
        self.app.after(30000 if reboot else 12000, lambda: self.close() if self.win is w else None)

    def close(self) -> None:
        if self._alive():
            self.win.destroy()
        self.win = None
