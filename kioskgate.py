"""SBI Kiosk opens only when this PC has everything it must have: the GPS driver, PeriServices, and the fingerprint
device's software (RD service; for Morpho also MorphoAgent), installed and running. Printer and Micro ATM do not matter.

* A stopped service is started first (also one that is set to Disabled), then the kiosk opens by itself.
* Missing software: a small window says what is missing and installs it with one click, then the kiosk opens.
* "Not available" as fingerprint device: the kiosk does not open, the window asks for the device.
* What BC Cloud cannot check does not stop a CSP: an RD service of any maker that runs is enough, a GPS on another
  USB driver counts, and software that has no download in the update list is not asked for.
* Only for SBI KO codes (for_bank), and not for RD's own User ID (App.is_admin): that PC has no bank software.
* "kiosk_window": {"need_services": false} in the update list turns all of this off, without a new version.
"""
from __future__ import annotations

import os
import re
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field

import device_serial
import svcwatch as sw
import updater as up
from lang import T

FINGERPRINT = "Fingerprint device"           # group name in the update list
RD_IDS = ("l1rd", "mantra-l1rd")
IDEMIA = "Idemia_L1RD_Service"
# USB chips of GPS devices that are not a CH341: Prolific, Silicon Labs, FTDI, u-blox
OTHER_GPS_USB = re.compile(r"USB\\VID_(067B|10C4|0403|1546)&", re.I)
OTHER_GPS_INF = re.compile(r"(ser2pl|silabser|slabvcp|ftdiport|ftdibus|ublox|ubx)", re.I)
RD_NAME = re.compile(r"L1_?RD|AVDM|RDSERVICE|RDService|RDSrv")
RD_TITLE = re.compile(r"L1 ?RD|L1 AVDM|\bRD ?Service|RDService|Registered Device")
START_WAIT_S = 30
PENDING_OK_S = 8                             # Idemia's service stays "starting" until the device is plugged in


@dataclass
class Need:
    name: str
    state: str                               # "missing" | "stopped" | "ask" (no fingerprint device was picked)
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


def for_bank(bank: str) -> bool:
    """Only SBI KO codes. The PeriServices asked for here is SBI's: another bank's CSP must not be made to install it."""
    return bank.strip().upper() in ("", "SBI", "STATE BANK OF INDIA")


def other_gps(usb: list[str], drivers) -> bool:
    """A GPS that does not use the CH341 driver: its USB chip is plugged in, or that chip's driver is installed."""
    return any(OTHER_GPS_USB.match(i) for i in usb) or any(OTHER_GPS_INF.match(d) for d in drivers)


def gps_ready(pkg, status) -> bool:
    if status and status.installed:          # found at the last check (every 10 minutes, and after each change)
        return True
    drivers = up.driver_store()
    if not drivers:                          # Windows did not give the list: BC Cloud cannot tell
        up.log.warning("SBI Kiosk: the GPS driver could not be checked")
        return True
    return pkg.detect_driver_inf.lower() in drivers or other_gps(device_serial.usb_ids(), drivers)


def needs(packages, chosen: set | None, installed, win, rd: list[str]) -> list[Need]:
    """What is not ready. installed(pkg) -> bool. win.state(service): see svcwatch. rd: the RD services on this PC."""
    by_id = {p.id: p for p in packages}
    chosen = chosen or set()
    out = []

    def lost(pid: str) -> bool:
        """Windows calls it installed, but its service is not there any more: only a reinstall helps."""
        names = sw.SERVICES.get(pid, ())
        return bool(names) and all(win.gone(n) for n in names)

    def software(pid: str) -> None:
        p = by_id.get(pid)
        if not p:
            return
        have = [n for n in sw.SERVICES.get(pid, ()) if win.state(n)]
        if have and all(win.gone(n) for n in have):      # its program is not complete: starting it only shows its error
            if p.url:
                out.append(Need(p.name, "stopped" if installed(p) else "missing", [p]))
        elif have:
            if not any(win.state(n) == sw.RUNNING for n in have):
                out.append(Need(p.name, "stopped", [p] if p.url else [], have))
        elif p.url and not installed(p):
            out.append(Need(p.name, "missing", [p]))
        elif p.url and lost(pid):
            out.append(Need(p.name, "stopped", [p], []))

    software("ch341")
    software("periservices")
    mine = [by_id[i] for i in RD_IDS if i in by_id and i in chosen]
    if not any(win.state(n) == sw.RUNNING for n in rd):
        if rd:
            wish = [n for p in mine for n in sw.SERVICES[p.id] if n in rd]
            pkgs = [p for p in mine if p.url and any(n in rd for n in sw.SERVICES[p.id])]
            out.append(Need("Fingerprint RD service", "stopped", pkgs, wish or rd))
        elif mine:
            if not any(installed(p) for p in mine):
                out += [Need(p.name, "missing", [p]) for p in mine if p.url]
            else:
                out += [Need(p.name, "stopped", [p], []) for p in mine if p.url and installed(p) and lost(p.id)]
        else:
            out.append(Need(FINGERPRINT, "ask"))
    if "morphoagent" in chosen and (IDEMIA in rd or any(p.id == "l1rd" for n in out for p in n.pkgs)):
        software("morphoagent")              # not when another maker's RD service does the work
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
        """Any thread. go(started) opens the kiosk; started = the services that were started just now."""
        threading.Thread(target=self._run, args=(go, False), daemon=True, name="kiosk-gate").start()

    def _run(self, go, tried: bool) -> None:
        if not self.lock.acquire(blocking=False):
            return                           # already on it (double click)
        try:
            ready, started = self._ready(go, tried)
        except Exception as e:  # noqa: BLE001 - a fault in the check must not keep the CSP from working
            up.log.warning("kiosk check: %s", e)
            ready, started = True, []
        finally:
            self.lock.release()
        if ready:
            self._ui(self.close)
            go(started)

    def _look(self) -> list[Need]:
        m = self.app.manifest
        apps = up.list_installed_apps()

        def installed(p) -> bool:
            if p.id == "ch341":
                return gps_ready(p, self.app.statuses.get(p.id))
            return bool(up.package_status(p, apps).installed)
        return needs(m.packages if m else [], up.my_devices(), installed, self.win, rd_services())

    def _ready(self, go, tried: bool) -> tuple[bool, list[str]]:
        if not self.win or not self.enabled():
            return True, []
        self._wait(lambda: self.app.manifest, 60)
        found = self._look()
        if not found:
            return True, []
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
        return not found, [s for n in stopped for s in n.services]

    def _start(self, names: list[str]) -> None:
        if not names:                        # the service is not there: nothing to start
            return
        for n in names:
            if self.win.state(n) == sw.STOPPED:
                if self.win.disabled(n):     # nothing else can start it, and the CSP asked for SBI Kiosk
                    up.run(["sc.exe", "config", n, "start=", "auto"], 30)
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
                "ask": "SBI Kiosk needs what is shown below. BC Cloud puts it right first, then opens SBI Kiosk.",
                "tried": "Restart the PC and try again. If it still does not open, tell BC Cloud support what is shown here."}[mode]
        tk.Label(w, text=T(text), bg="white", fg=C["text"], font=("Segoe UI", 10), wraplength=430,
                 justify="left").pack(anchor="w", padx=22, pady=(0, 10))
        look = {"missing": ("Not Installed", "red"), "stopped": ("Not running", "red"), "ask": ("Not chosen", "red")}
        for n in found:
            f = tk.Frame(w, bg=C["soft"], highlightbackground=C["line"], highlightthickness=1)
            f.pack(fill="x", padx=22, pady=2)
            tk.Label(f, text=T(n.name), bg=C["soft"], fg=C["text"], font=("Segoe UI Semibold", 10)).pack(
                side="left", padx=10, pady=7)
            label, col = ("Starting…", "orange") if mode == "wait" and n.state == "stopped" else look[n.state]
            tk.Label(f, text=T(label), bg=C["soft"], fg=C[col], font=("Segoe UI Semibold", 9)).pack(
                side="right", padx=10)
        row = tk.Frame(w, bg="white")
        row.pack(fill="x", padx=22, pady=16)
        if mode != "wait":
            pkgs = [p for n in found for p in n.pkgs]
            if any(n.state == "ask" for n in found):
                app.button(row, "Choose fingerprint device", lambda: self._choose(go), True).pack(side="right")
            elif pkgs:
                again = all(n.state == "stopped" for n in found)      # it is there, but does not run
                app.button(row, "Reinstall" if again else "Install now", lambda: self._install(pkgs, go), True).pack(
                    side="right")
            if mode == "tried":
                app.button(row, "Try again", lambda: self._again(go), not pkgs).pack(side="right", padx=8)
        app.button(row, "Close", self.close, False).pack(side="left")
        w.update_idletasks()
        w.geometry(f"+{(w.winfo_screenwidth() - w.winfo_reqwidth()) // 2}"
                   f"+{(w.winfo_screenheight() - w.winfo_reqheight()) // 3}")
        w.lift()
        w.attributes("-topmost", True)       # it was asked for by a click on the desktop
        # the app's timer, not the window's: one that outlives a closed window can press a button of the next window
        app.after(1500, lambda: w.winfo_exists() and w.attributes("-topmost", False))

    def _again(self, go, tried: bool = False) -> None:
        self.close()
        threading.Thread(target=self._run, args=(go, tried), daemon=True, name="kiosk-gate").start()

    def _choose(self, go) -> None:
        self.close()
        self.app.show_window()
        self.app.choose_devices()
        if set(RD_IDS) & (up.my_devices() or set()):
            self._again(go)

    def _install(self, pkgs, go) -> None:
        if self.app.busy:                    # the 10-minute check: a few seconds
            self.app.after(500, lambda: self._install(pkgs, go))
            return
        self.close()
        self.after_install = go
        self.app.show_window()
        self.app.run_install(pkgs, force=True, ask=False)      # force: also what is there but does not run

    def installed(self) -> None:
        """The installation started here has ended, well or not: look again."""
        go, self.after_install = self.after_install, None
        if go:
            self.app.after(1500, lambda: self._again(go, True))
