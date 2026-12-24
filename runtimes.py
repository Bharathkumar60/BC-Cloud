"""Microsoft's Visual C++ runtimes ("Visual Basic" to most CSPs), put on the PC in the background when they are missing.

Some bank software is delivered without the Microsoft files it needs: the Morpho L1 RD service does not start on a PC
without the 32-bit Visual C++ 2015-2022 and 2010 runtimes (its setup brings the 64-bit files, for a 32-bit program). The update list says which runtimes a bank's PCs need ("runtimes"),
where Microsoft has them and how to see that they are there. BC Cloud installs only what is missing:

- no window and no restart; nothing changes on a PC that already has them,
- never while BC Cloud installs, updates or removes something, or while Windows runs another installation,
- after a failure it is tried again after 1 hour, then once a day, not in a loop.
"""
from __future__ import annotations

import glob
import os
import re
import threading
import time
from dataclasses import dataclass, field

import auth
import svcwatch
import updater as up

IS_WINDOWS = os.name == "nt"
LOOK_EVERY_S = 60
FIRST_LOOK_S = 20
RETRY_AFTER_S = (60 * 60, 24 * 60 * 60)
ALREADY_THERE = 1638                         # "another version is already installed"
TIMEOUT_S = 15 * 60


@dataclass
class Runtime:
    id: str
    name: str
    version: str
    url: str
    sha256: str
    args: list[str]
    detect: list[str]                        # files (* allowed); every line must be found. {sys32} = the 32-bit system folder
    match: str = ""                          # its name in Windows' list of apps, to repair it when only its files are gone
    banks: list[str] = field(default_factory=lambda: ["common"])
    testers: list[str] = field(default_factory=list)      # trial: only these User IDs


def sys32() -> str:
    """The folder of Windows' 32-bit DLLs."""
    root = os.environ.get("SystemRoot", r"C:\Windows")
    wow = os.path.join(root, "SysWOW64")
    return wow if os.path.isdir(wow) else os.path.join(root, "System32")


def parse(raw: dict) -> list[Runtime]:
    """The usable entries of the update list; a broken one is left out."""
    out = []
    items = raw.get("runtimes")
    for d in items if isinstance(items, list) else []:
        try:
            r = Runtime(**{k: v for k, v in d.items() if k in Runtime.__dataclass_fields__})
            if r.id and r.url.startswith("https://") and r.args and r.detect:
                out.append(r)
        except (TypeError, AttributeError) as e:
            up.log.warning("runtime entry left out: %s", e)
    return out


def wanted(raw: dict, bank: str, user_id: str) -> list[Runtime]:
    uid = (user_id or "").strip().upper()
    return [r for r in parse(raw) if ("common" in r.banks or bank in r.banks)
            and (not r.testers or uid in {t.strip().upper() for t in r.testers})]


def present(r: Runtime) -> bool:
    return all(glob.glob(os.path.expandvars(p.replace("{sys32}", sys32()))) for p in r.detect)


def repair_command(r: Runtime) -> list[str]:
    """Windows lists the runtime but its files are gone: its own setup, which Windows keeps, puts them back."""
    for a in up.list_installed_apps() if r.match else []:
        if not re.search(r.match, a.name, re.I):
            continue
        if a.msi_product_code:
            return ["msiexec.exe", "/fa", a.msi_product_code, "/qn", "/norestart"]
        cmd = up.split_command(a.quiet_uninstall or a.uninstall)
        if cmd and "package cache" in cmd[0].lower() and os.path.isfile(cmd[0]):
            return [cmd[0], "/repair", "/quiet", "/norestart"]
    return []


def install(r: Runtime) -> up.Result:
    """Download from Microsoft (SHA-256 checked) and install without a window. Never raises."""
    try:
        cmd = repair_command(r)
        if cmd:
            rc = up.run_waiting(cmd, TIMEOUT_S)
            if present(r):
                return up.Result(True, "Repaired", rc in up.REBOOT_EXIT_CODES)
        pkg = up.Package(id=r.id, name=r.name, version=r.version, url=r.url, sha256=r.sha256, installer_type="exe")
        rc = up.run_waiting([str(up.download(pkg)), *r.args], TIMEOUT_S)
        if rc not in up.OK_EXIT_CODES and rc != ALREADY_THERE:
            return up.Result(False, f"Installer returned code {rc}")
        if not present(r):
            return up.Result(False, f"Installer finished (code {rc}) but the files are not in Windows")
        return up.Result(True, "Installed", rc in up.REBOOT_EXIT_CODES)
    except Exception as e:  # noqa: BLE001
        return up.Result(False, str(e))


class Keeper:
    def __init__(self, wanted_now, free, has=present, put=install, report=lambda r, res: None, clock=time.monotonic) -> None:
        self.wanted = wanted_now             # () -> [Runtime] this PC needs
        self.free = free                     # () -> True when nothing else is being installed
        self.has, self.put, self.report, self.clock = has, put, report, clock
        self.fails: dict[str, int] = {}
        self.next: dict[str, float] = {}

    def tick(self) -> list[str]:
        """One look. Returns the ids it installed."""
        done = []
        for r in self.wanted():
            if self.clock() < self.next.get(r.id, 0.0) or self.has(r):
                continue
            if not self.free():
                return done
            up.log.info("runtime %s is missing: installing it in the background", r.name)
            res = self.put(r)
            if res.ok:
                done.append(r.id)
                up.log.info("runtime %s installed%s", r.name, " (complete after the next restart)" if res.reboot else "")
            else:
                n = self.fails.get(r.id, 0)
                self.fails[r.id] = n + 1
                self.next[r.id] = self.clock() + RETRY_AFTER_S[min(n, len(RETRY_AFTER_S) - 1)]
                up.log.warning("runtime %s was not installed: %s", r.name, res.message)
            self.report(r, res)
        return done

    def run(self) -> None:
        time.sleep(FIRST_LOOK_S)
        while True:
            try:
                if self.tick() and svcwatch.WATCHER:
                    svcwatch.WATCHER.seen.clear()        # a service that could not start without it: try again now
            except Exception as e:  # noqa: BLE001 - must never stop looking
                up.log.warning("runtimes: %s", e)
            time.sleep(LOOK_EVERY_S)


def start(app) -> None:
    """Called once by the BC Cloud window (also when it only runs as the icon by the clock)."""
    if not IS_WINDOWS:
        return
    win = svcwatch.Windows()

    def wanted_now():
        m, s = app.manifest, app.session
        return wanted(m.raw, up.bank_id(m, s.bank), s.user_id) if m and s else []      # only for a CSP who is logged in

    def report(r, res):
        auth.queue_event("install", r.name, r.version, res.ok, "" if res.ok else res.message)
        app.events.put(("call", app.flush_report))

    keeper = Keeper(wanted_now, lambda: not app.busy and not win.msi_running(), report=report)
    threading.Thread(target=keeper.run, daemon=True, name="runtimes").start()
