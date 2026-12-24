"""Microsoft's Visual C++ runtimes ("Visual Basic" to most CSPs), put on the PC in the background when bank software
does not work without them.

Some bank software is delivered without the Microsoft files it needs: the Morpho L1 RD service does not start on a PC
without the 32-bit Visual C++ 2015-2022 and 2010 runtimes (its setup brings the 64-bit files, for a 32-bit program).
The update list says which runtimes there are ("runtimes"), where Microsoft has them and which service needs them.

RD's rule: check first, and where the software works install nothing. A runtime is installed only when all of this is true:
- its files are not in Windows,
- the software that needs it is installed, is the one this CSP uses, and its service has not been running for a minute,
- Windows really refuses to load that software's own DLL (asked in a 32-bit PowerShell without a window).

No window and no restart. Never while BC Cloud installs, updates or removes something, or while Windows runs another
installation. After a failure it is tried again after 1 hour, then once a day, not in a loop.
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
NOT_WORKING_S = 60                           # a service that is only being restarted is not broken
PROBE_AGAIN_S = 60 * 60                      # stopped, but not because of the runtime: ask Windows again after this


@dataclass
class Runtime:
    id: str
    name: str
    version: str
    url: str
    sha256: str
    args: list[str]
    detect: list[str]                        # files (* allowed); every line must be found. {sys32} = the 32-bit system folder
    needed_by: list[dict] = field(default_factory=list)   # {"service", "dll"}: that service's program folder has this DLL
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


LOADER_ERRORS = (126, 193, 14001)            # DLL not found, wrong kind of DLL (64-bit), Visual C++ 2008 not found
PROBE = r"""$ErrorActionPreference='Stop'
Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class BcLoad {
[DllImport("kernel32.dll")] public static extern uint SetErrorMode(uint m);
[DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern IntPtr LoadLibraryEx(string f, IntPtr h, uint n);
public static int Try(string f) { SetErrorMode(0x8003); return LoadLibraryEx(f, IntPtr.Zero, 8) != IntPtr.Zero ? 0 : Marshal.GetLastWin32Error(); } }'
[Console]::Out.Flush(); [Environment]::Exit([BcLoad]::Try('%s'))"""


def service_folder(name: str) -> str:
    """The folder of the service's program, "" when there is no such service."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{name}") as k:
            path = os.path.expandvars(winreg.QueryValueEx(k, "ImagePath")[0]).strip()
    except OSError:
        return ""
    m = re.match(r'"([^"]+)"|(.+?\.exe)', path, re.I)
    return os.path.dirname(m.group(1) or m.group(2)) if m else ""


def cannot_load(need: dict) -> bool:
    """Does Windows refuse to load this software's DLL because something it needs is not there? Unsure = False."""
    folder = service_folder(need["service"])
    dll = os.path.join(folder, need["dll"])
    if not folder or not os.path.isfile(dll):
        return False
    ps = os.path.join(sys32(), "WindowsPowerShell", "v1.0", "powershell.exe")
    rc = up.run([ps, "-NoProfile", "-Command", PROBE % dll.replace("'", "''")], 60)
    up.log.info("check %s: %s", dll, "loads" if rc == 0 else f"Windows error {rc}")
    return rc in LOADER_ERRORS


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
    def __init__(self, wanted_now, free, works, has=present, broken=cannot_load, put=install, report=lambda r, res: None,
                 clock=time.monotonic) -> None:
        self.wanted = wanted_now             # () -> [Runtime] for this bank
        self.free = free                     # () -> True when nothing else is being installed
        self.works = works                   # (service) -> True when it runs, or this PC does not use it
        self.has, self.broken, self.put, self.report, self.clock = has, broken, put, report, clock
        self.fails: dict[str, int] = {}
        self.next: dict[str, float] = {}
        self.stopped: dict[str, float] = {}  # service -> since when it does not run

    def _needed(self, r: Runtime) -> bool:
        """The software was looked at, does not work, and this runtime is the reason."""
        now, suspects = self.clock(), []
        for need in r.needed_by:
            if self.works(need["service"]):
                self.stopped.pop(need["service"], None)
            elif now - self.stopped.setdefault(need["service"], now) >= NOT_WORKING_S:
                suspects.append(need)
        if not suspects or not self.free():
            return False
        for need in suspects:
            if self.broken(need):
                up.log.info("%s does not work without %s", need["service"], r.name)
                return True
        self.next[r.id] = now + PROBE_AGAIN_S
        return False

    def tick(self) -> list[str]:
        """One look. Returns the ids it installed."""
        done = []
        for r in self.wanted():
            if self.clock() < self.next.get(r.id, 0.0) or self.has(r) or not self._needed(r):
                continue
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

    def works(service):
        used = {n for _, n in svcwatch.wanted_services(app.manifest, app.statuses, up.my_devices())}
        return service not in used or win.state(service) == svcwatch.RUNNING or win.disabled(service)

    keeper = Keeper(wanted_now, lambda: not app.busy and not win.msi_running(), works, report=report)
    threading.Thread(target=keeper.run, daemon=True, name="runtimes").start()
