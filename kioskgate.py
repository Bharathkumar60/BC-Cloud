"""SBI Kiosk opens only when this PC is ready for it: PeriServices and a fingerprint (RD) service installed and running.

* A stopped service is started first, then the kiosk opens by itself.
* Missing software: a small window says what is missing and installs it with one click, then the kiosk opens.
* A CSP must never be locked out of work by something BC Cloud cannot put right. So nothing is asked for when the CSP
  has no fingerprint device ("Not available"), or a device whose software is not in the update list; and after a start
  or an installation that failed, the window also offers "Open anyway".
* Any maker's RD service that runs is enough. "kiosk_window": {"need_services": false} in the update list turns this off.
"""
from __future__ import annotations

import os
import re
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field

import svcwatch as sw
import tools
import updater as up
from lang import T

FINGERPRINT = "Fingerprint device"           # group name in the update list
RD_IDS = ("l1rd", "mantra-l1rd")
RD_NAME = re.compile(r"L1_?RD|AVDM|RDSERVICE|RDService|RDSrv")
RD_TITLE = re.compile(r"L1 ?RD|L1 AVDM|\bRD ?Service|RDService|Registered Device")
START_WAIT_S = 30
PENDING_OK_S = 8                             # Idemia's service stays "starting" until the device is plugged in


@dataclass
class Need:
    name: str
    state: str                               # "missing" | "stopped" | "ask" (which fingerprint device?)
    pkgs: list = field(default_factory=list)
    services: list[str] = field(default_factory=list)


def rd_services() -> list[str]:
    """Every RD service on this PC, also of makers BC Cloud does not install."""
    if os.name != "nt":
        return []
    import winreg
    out = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services") as root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                name = winreg.EnumKey(root, i)
                with winreg.OpenKey(root, name) as k:
                    if not winreg.QueryValueEx(k, "Type")[0] & 0x30:      # drivers are listed here too
                        continue
                    try:
                        title = str(winreg.QueryValueEx(k, "DisplayName")[0])
                    except OSError:
                        title = ""
            except OSError:
                continue
            if RD_NAME.search(name) or RD_TITLE.search(title):
                out.append(name)
    return out


def needs(packages, chosen: set | None, asked: bool, installed, win, rd: list[str]) -> list[Need]:
    """What is not ready. installed(pkg) -> bool. asked: the CSP answered the fingerprint question.
    win.state(service): see svcwatch. rd: the RD services on this PC."""
    by_id = {p.id: p for p in packages}
    out = []
    peri = by_id.get("periservices")
    if peri:
        have = [n for n in sw.SERVICES["periservices"] if win.state(n)]
        if have:
            if not any(win.state(n) == sw.RUNNING for n in have):
                out.append(Need(peri.name, "stopped", services=have))
        elif peri.url and not installed(peri):
            out.append(Need(peri.name, "missing", [peri]))

    chosen = chosen or set()
    mine = [by_id[i] for i in RD_IDS if i in by_id and i in chosen]
    if any(win.state(n) == sw.RUNNING for n in rd):
        return out
    if rd:
        wish = [n for p in mine for n in sw.SERVICES[p.id] if n in rd]
        out.append(Need("Fingerprint RD service", "stopped", services=wish or rd))
    elif mine:
        if not any(installed(p) for p in mine) and any(p.url for p in mine):
            out += [Need(p.name, "missing", [p]) for p in mine if p.url]
    elif not asked:
        out.append(Need("Fingerprint RD service", "ask"))
    return out


class Gate:
    def __init__(self, app, colors: dict, enabled, win=None) -> None:
        self.app, self.C, self.enabled = app, colors, enabled
        self.win = win or (sw.Windows() if os.name == "nt" else None)
        self.lock = threading.Lock()
        self.box: tk.Toplevel | None = None
        self.after_install = None            # what to open when the installation is finished

    # ------------------------------------------------------------------ worker thread
    def open(self, go) -> None:
        """Any thread. go(started) opens the kiosk; started = the RD service was started just now."""
        threading.Thread(target=self._run, args=(go, False), daemon=True, name="kiosk-gate").start()

    def _run(self, go, tried: bool) -> None:
        if not self.lock.acquire(blocking=False):
            return                           # already on it (double click)
        try:
            ready, started = self._ready(go, tried)
        except Exception as e:  # noqa: BLE001 - a fault in the check must not keep the CSP from working
            up.log.warning("kiosk check: %s", e)
            ready, started = True, False
        finally:
            self.lock.release()
        if ready:
            self._ui(self.close)
            go(started)

    def _look(self) -> list[Need]:
        m = self.app.manifest
        apps = up.list_installed_apps()
        found = needs(m.packages if m else [], up.my_devices(), up.device_asked(FINGERPRINT),
                      lambda p: bool(up.package_status(p, apps).installed), self.win, rd_services())
        if tools.MORPHO_USB_OFF.exists():    # the Morpho device is switched off on purpose for a repair
            found = [n for n in found if n.name != "Fingerprint RD service"]
        return found

    def _ready(self, go, tried: bool) -> tuple[bool, bool]:
        if not self.win or not self.enabled():
            return True, False
        self._wait(lambda: self.app.manifest, 60)
        found = self._look()
        if not found:
            return True, False
        if self.app.busy:                    # e.g. an installation: its services come back at the end
            self._ui(self.show, found, go, "wait")
            self._wait(lambda: not self.app.busy, 20 * 60)
            found = self._look()
        stopped = [n for n in found if n.state == "stopped"]
        if stopped:
            self._ui(self.show, found, go, "wait")
            self._start([s for n in stopped for s in n.services])
            left = [n for n in stopped if not self._up(n.services)]
            tried = tried or bool(left)
            found = [n for n in found if n.state != "stopped"] + left
        if found:
            up.log.info("SBI Kiosk not opened yet: %s", ", ".join(f"{n.name} {n.state}" for n in found))
            self._ui(self.show, found, go, "tried" if tried else "ask")
        return not found, bool(stopped)

    def _start(self, names: list[str]) -> None:
        for n in names:
            if self.win.state(n) == sw.STOPPED:
                code = self.win.start(n)
                up.log.info("SBI Kiosk: starting service %s (%s)", n, code or "ok")
        t = time.time()
        while time.time() - t < START_WAIT_S:
            states = [self.win.state(n) for n in names]
            if all(s == sw.RUNNING for s in states) or all(s == sw.STOPPED for s in states):
                return
            if time.time() - t > PENDING_OK_S and sw.STOPPED not in states and self._up(names):
                return
            time.sleep(0.5)

    def _up(self, names: list[str]) -> bool:
        ok = (sw.RUNNING,) if "PinpadService" in names else (sw.RUNNING, sw.START_PENDING)
        return any(self.win.state(n) in ok for n in names)

    @staticmethod
    def _wait(cond, seconds: float) -> None:
        end = time.time() + seconds
        while not cond() and time.time() < end:
            time.sleep(0.3)

    def _ui(self, fn, *args) -> None:
        self.app.events.put(("call", fn, *args))

    # ------------------------------------------------------------------ window (main thread)
    def close(self) -> None:
        if self.box is not None and self.box.winfo_exists():
            self.box.destroy()
        self.box = None

    def show(self, found: list[Need], go, mode: str) -> None:
        """mode: "wait" (services are starting) | "ask" (one click puts it right) | "tried" (that did not work)."""
        self.close()
        C, app = self.C, self.app
        w = self.box = tk.Toplevel(app)
        w.title("SBI Kiosk")
        w.configure(bg="white")
        w.resizable(False, False)
        head = {"wait": "Getting this PC ready for SBI Kiosk…", "ask": "SBI Kiosk is not ready to open",
                "tried": "This could not be put right"}[mode]
        tk.Label(w, text=T(head), bg="white", fg=C["navy"], font=("Segoe UI Semibold", 14)).pack(
            anchor="w", padx=22, pady=(18, 2))
        text = {"wait": "It opens by itself when everything is running.",
                "ask": "SBI Kiosk needs the software below. BC Cloud puts it right first, then opens SBI Kiosk.",
                "tried": "Restart the PC and try again. If you must work now, you can open SBI Kiosk anyway."}[mode]
        tk.Label(w, text=T(text), bg="white", fg=C["text"], font=("Segoe UI", 10), wraplength=430,
                 justify="left").pack(anchor="w", padx=22, pady=(0, 10))
        look = {"missing": ("Not Installed", "red"), "stopped": ("Not running", "red"), "ask": ("Not chosen", "orange")}
        for n in found:
            f = tk.Frame(w, bg="#F7FAFE", highlightbackground=C["line"], highlightthickness=1)
            f.pack(fill="x", padx=22, pady=2)
            tk.Label(f, text=T(n.name), bg="#F7FAFE", fg=C["text"], font=("Segoe UI Semibold", 10)).pack(
                side="left", padx=10, pady=7)
            label, col = ("Starting…", "orange") if mode == "wait" and n.state == "stopped" else look[n.state]
            tk.Label(f, text=T(label), bg="#F7FAFE", fg=C[col], font=("Segoe UI Semibold", 9)).pack(
                side="right", padx=10)
        row = tk.Frame(w, bg="white")
        row.pack(fill="x", padx=22, pady=16)
        if mode != "wait":
            pkgs = [p for n in found for p in n.pkgs]
            if any(n.state == "ask" for n in found):
                app.button(row, "Choose fingerprint device", lambda: self._choose(go), True).pack(side="right")
            elif pkgs:
                app.button(row, "Install now", lambda: self._install(pkgs, found, go), True).pack(side="right")
            else:
                app.button(row, "Try again", lambda: self._again(go), True).pack(side="right")
            if mode == "tried":
                app.button(row, "Open anyway", lambda: self._anyway(go), False).pack(side="right", padx=8)
        app.button(row, "Close", self.close, False).pack(side="left")
        w.update_idletasks()
        w.geometry(f"+{(w.winfo_screenwidth() - w.winfo_reqwidth()) // 2}"
                   f"+{(w.winfo_screenheight() - w.winfo_reqheight()) // 3}")
        w.lift()
        w.attributes("-topmost", True)       # it was asked for by a click on the desktop
        w.after(1500, lambda: w.attributes("-topmost", False))

    def _again(self, go, tried: bool = False) -> None:
        self.close()
        threading.Thread(target=self._run, args=(go, tried), daemon=True, name="kiosk-gate").start()

    def _anyway(self, go) -> None:
        up.log.info("SBI Kiosk: opened anyway by the agent")
        self.close()
        threading.Thread(target=go, args=(False,), daemon=True).start()

    def _choose(self, go) -> None:
        self.close()
        self.app.show_window()
        self.app.choose_devices()
        if up.device_asked(FINGERPRINT):
            self._again(go)

    def _install(self, pkgs, found, go) -> None:
        if self.app.locked():                # server not reachable, so nothing can be installed now
            self.show(found, go, "tried")
            return
        if self.app.busy:                    # the 10-minute check: a few seconds
            self.app.after(500, lambda: self._install(pkgs, found, go))
            return
        self.close()
        self.after_install = go
        self.app.show_window()
        self.app.run_install(pkgs, ask=False)

    def installed(self) -> None:
        """The installation started here has ended, well or not: look again."""
        go, self.after_install = self.after_install, None
        if go:
            self.app.after(1500, lambda: self._again(go, True))
