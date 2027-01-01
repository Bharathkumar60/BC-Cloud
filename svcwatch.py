"""
Keeps the bank services running: when the PeriServices or RD (fingerprint) service of this PC is stopped,
BC Cloud starts it again within seconds, in the background, without any window.

- Only services of software that is installed, and only for the fingerprint device the CSP picked.
- Nothing is started while BC Cloud installs, updates, repairs or removes something, while Windows runs an MSI
  installer, or (Morpho) after "Disable Morpho USB".
- A service that is set to Disabled in Windows is left alone.
- A service that does not stay running is tried again after 1, 5 and then every 30 minutes, not in a loop.

Windows is asked directly (advapi32), so checking every few seconds costs nothing and no console can appear.
"""

from __future__ import annotations

import ctypes
import os
import re
import threading
import time

import morphocert
import tools
import updater as up

IS_WINDOWS = os.name == "nt"
CHECK_EVERY_S = 5
STOPPED_FOR_S = 8                    # "Restart service" and setups stop a service for a moment: do not get in between
RETRY_AFTER_S = (60, 5 * 60, 30 * 60)
STABLE_AFTER_S = 10 * 60             # running this long = healthy again, the retry waits start over
USB_RECHECK_S = 10 * 60

# package id -> the services its software needs (names as the installers register them, see ci/probe_services.py)
SERVICES = {
    "periservices": ("PinpadService",),
    "l1rd": ("MSO_SpUsb_Service", "Idemia_L1RD_Service"),
    "morphoagent": ("MORPHO_Agent_Service",),
    "pnb-iwinnac": ("Integra WinNAC",),
    "idbi-iwinnac": ("Integra WinNAC",),
    "mantra-l1rd": ("MantraMFS110AVDM", "MantraMIS100V2AVDM"),
}
MORPHO = ("l1rd", "morphoagent")

# Files beside the service's program without which the software cannot work. On RD's PC (1 Jan 2027) an uninstall had left
# MorphoAgent and its service but not its key: each start showed "MorphoAgent Key or Certificate for https not Found!!".
PARTS = {"MORPHO_Agent_Service": ("MorphoAgent.exe", "MorphoAgentserver.key")}

STOPPED, START_PENDING, RUNNING = 1, 2, 4
DISABLED = 4
ERROR_ALREADY_RUNNING = 1056
NO_SUCH_SERVICE = 1060


def wanted_services(manifest, statuses: dict, chosen: set | None) -> list[tuple[str, str]]:
    """(package id, service name) of every service this PC needs."""
    if not manifest:
        return []
    out = []
    for p in manifest.packages:
        names = SERVICES.get(p.id)
        st = statuses.get(p.id)
        if not names or not st or not st.installed:
            continue
        if p.group and chosen is not None and p.id not in chosen:
            # The CSP picked another fingerprint device. (No fingerprint device in the answer at all: the question
            # was answered before BC Cloud asked about them, so what is installed counts.)
            if any(q.group == p.group and q.id in chosen for q in manifest.packages):
                continue
        out += [(p.id, n) for n in names]
    return out


def program_missing(command: str, parts: tuple[str, ...] = ()) -> bool:
    """The command line of a service: is its .exe, or one of the parts beside it, not there? Only for a plain path on a
    drive; else it is not known."""
    m = re.match(r'^\s*(?:"([A-Za-z]:\\[^"]+?\.exe)"|([A-Za-z]:\\.+?\.exe)(?=\s|$))', os.path.expandvars(command), re.I)
    if not m:
        return False
    exe = m.group(1) or m.group(2)
    folder = exe.rpartition("\\")[0]
    return os.path.exists(exe[:3]) and not all(os.path.exists(f) for f in (exe, *(folder + "\\" + p for p in parts)))


# ---------------------------------------------------------------------- Windows service control
class Windows:
    """The few service calls needed, straight from advapi32."""

    def __init__(self) -> None:
        from ctypes import wintypes as w

        class STATUS(ctypes.Structure):
            _fields_ = [(n, w.DWORD) for n in ("type", "state", "accepted", "exit", "specific", "checkpoint", "wait")]

        class CONFIG(ctypes.Structure):
            _fields_ = [("type", w.DWORD), ("start", w.DWORD), ("error", w.DWORD), ("path", w.LPWSTR),
                        ("group", w.LPWSTR), ("tag", w.DWORD), ("deps", w.LPWSTR), ("user", w.LPWSTR),
                        ("display", w.LPWSTR)]
        self._status, self._config = STATUS, CONFIG
        a = self.a = ctypes.WinDLL("advapi32", use_last_error=True)
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        a.OpenSCManagerW.argtypes, a.OpenSCManagerW.restype = [w.LPCWSTR, w.LPCWSTR, w.DWORD], w.HANDLE
        a.OpenServiceW.argtypes, a.OpenServiceW.restype = [w.HANDLE, w.LPCWSTR, w.DWORD], w.HANDLE
        a.CloseServiceHandle.argtypes = [w.HANDLE]
        a.QueryServiceStatus.argtypes = [w.HANDLE, ctypes.POINTER(STATUS)]
        a.QueryServiceConfigW.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        a.StartServiceW.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p]
        self.k.OpenMutexW.argtypes, self.k.OpenMutexW.restype = [w.DWORD, w.BOOL, w.LPCWSTR], w.HANDLE
        self.k.CloseHandle.argtypes = [w.HANDLE]
        self._dword = w.DWORD

    def _with_service(self, name: str, access: int, fn):
        """fn(handle), or the Windows error code (as a negative number) if the service cannot be opened."""
        scm = self.a.OpenSCManagerW(None, None, 0x0001)              # SC_MANAGER_CONNECT
        if not scm:
            return -ctypes.get_last_error()
        try:
            h = self.a.OpenServiceW(scm, name, access)
            if not h:
                return -ctypes.get_last_error()
            try:
                return fn(h)
            finally:
                self.a.CloseServiceHandle(h)
        finally:
            self.a.CloseServiceHandle(scm)

    def state(self, name: str) -> int:
        """1 stopped, 2 starting, 3 stopping, 4 running; 0 = no such service / cannot be read."""
        def query(h):
            s = self._status()
            return s.state if self.a.QueryServiceStatus(h, ctypes.byref(s)) else 0
        return max(0, self._with_service(name, 0x0004, query))        # SERVICE_QUERY_STATUS

    def disabled(self, name: str) -> bool:
        def query(h):
            need = self._dword()
            self.a.QueryServiceConfigW(h, None, 0, ctypes.byref(need))
            buf = ctypes.create_string_buffer(need.value or 8192)
            if not self.a.QueryServiceConfigW(h, buf, len(buf), ctypes.byref(need)):
                return 0
            return ctypes.cast(buf, ctypes.POINTER(self._config)).contents.start
        return self._with_service(name, 0x0001, query) == DISABLED    # SERVICE_QUERY_CONFIG

    def gone(self, name: str) -> bool:
        """The service is not in Windows, or the program it runs (or one of its PARTS) is not on the disk. What cannot be
        read is not gone."""
        def query(h):
            need = self._dword()
            self.a.QueryServiceConfigW(h, None, 0, ctypes.byref(need))
            buf = ctypes.create_string_buffer(need.value or 8192)
            if not self.a.QueryServiceConfigW(h, buf, len(buf), ctypes.byref(need)):
                return 0
            c = ctypes.cast(buf, ctypes.POINTER(self._config)).contents
            return int(program_missing(c.path or "", PARTS.get(name, ())))
        return self._with_service(name, 0x0001, query) in (1, -NO_SUCH_SERVICE)

    def start(self, name: str) -> int:
        """0 = Windows accepted the start, else the Windows error code (5 = no administrator rights)."""
        def go(h):
            return 0 if self.a.StartServiceW(h, 0, None) else ctypes.get_last_error()
        return abs(self._with_service(name, 0x0010, go))              # SERVICE_START

    def msi_running(self) -> bool:
        h = self.k.OpenMutexW(0x00100000, False, "Global\\_MSIExecute")
        if h:
            self.k.CloseHandle(h)
        return bool(h)


# ---------------------------------------------------------------------- the watcher
class Watcher:
    def __init__(self, win, services, paused, clock=time.monotonic) -> None:
        self.win = win
        self.services = services               # () -> [(package id, service name)]
        self.paused = paused                   # () -> True while BC Cloud works on this PC's software
        self.clock = clock
        self.seen: dict[str, dict] = {}
        self.usb_checked = -USB_RECHECK_S

    def _morpho_off(self, now: float) -> bool:
        """"Disable Morpho USB" was used. Forgotten once the device is found enabled again some other way."""
        if not tools.MORPHO_USB_OFF.exists():
            return False
        if now - self.usb_checked >= USB_RECHECK_S:
            self.usb_checked = now
            if tools.morpho_usb_enabled():
                tools.MORPHO_USB_OFF.unlink(missing_ok=True)
                return False
        return True

    def tick(self) -> list[str]:
        """One look at every service. Returns the names it asked Windows to start."""
        started = []
        now = self.clock()
        if self.paused():
            for s in self.seen.values():
                s["stopped"] = None            # count the stopped time afresh once the work is done
            return started
        for pid, name in self.services():
            s = self.seen.setdefault(name, {"stopped": None, "running": None, "fails": 0, "next": 0.0, "waiting": False,
                                            "note": ""})
            state = self.win.state(name)
            if state == RUNNING:
                s["stopped"] = None
                if s["running"] is None:
                    s["running"] = now
                    if s["waiting"]:
                        up.log.info("service %s is running again", name)
                s["waiting"] = False
                s["note"] = ""
                if now - s["running"] >= STABLE_AFTER_S:
                    s["fails"], s["next"] = 0, 0.0
                continue
            s["running"] = None
            if state != STOPPED:               # not on this PC, starting or stopping: look again later
                s["stopped"] = None
                continue
            if s["stopped"] is None:
                s["stopped"] = now
            if now - s["stopped"] < STOPPED_FOR_S or now < s["next"]:
                continue
            if self.win.disabled(name):
                s["note"] = "disabled"
                continue
            if name in PARTS and self.win.gone(name):
                s["note"] = "damaged"          # starting it only puts an error window on the screen
                continue
            if self.win.msi_running() or (pid in MORPHO and self._morpho_off(now)):
                continue
            if self.paused():                  # an install began during this look
                return started
            code = self.win.start(name)
            wait = RETRY_AFTER_S[min(s["fails"], len(RETRY_AFTER_S) - 1)]
            s["fails"] += 1
            s["next"] = now + wait
            s["stopped"] = None
            if code in (0, ERROR_ALREADY_RUNNING):
                s["waiting"] = True
                s["note"] = "starting"
                started.append(name)
                up.log.info("service %s was stopped: starting it (try %d)", name, s["fails"])
            else:
                s["note"] = f"error {code}"
                up.log.warning("service %s was stopped and could not be started: Windows error %s, next try in %d min",
                               name, code, wait // 60)
        return started

    def run(self) -> None:
        while True:
            time.sleep(CHECK_EVERY_S)
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001 - must never stop watching
                up.log.warning("service watch: %s", e)


def drop_leftovers(statuses: dict, win=None) -> list[str]:
    """Worker thread, at every check. An uninstall that left its service behind, without the files it needs: Windows
    starts it with every restart, and all it does is show an error window. Only what Windows no longer lists as installed;
    the files stay."""
    if win is None:
        if not IS_WINDOWS:
            return []
        win = Windows()
    out = []
    for pid, names in SERVICES.items():
        st = statuses.get(pid)
        if not st or st.installed or win.msi_running():
            continue
        for name in names:
            if name in PARTS and win.state(name) and win.gone(name):
                up.log.warning("service %s is left over from an uninstall and cannot work: removing it", name)
                up.delete_service(name)
                for exe in st.pkg.kill_processes:          # its error window
                    up.run(["taskkill.exe", "/F", "/T", "/IM", exe], 30)
                out.append(name)
    return out


WATCHER: Watcher | None = None


def start(app) -> None:
    """Called once by the BC Cloud window (also when it only runs as the icon by the clock)."""
    global WATCHER
    if not IS_WINDOWS or WATCHER:
        return
    try:
        WATCHER = Watcher(Windows(), lambda: wanted_services(app.manifest, app.statuses, up.my_devices()),
                          lambda: app.busy or morphocert.working.is_set())
    except Exception as e:  # noqa: BLE001
        up.log.warning("service watch: %s", e)
        return
    threading.Thread(target=WATCHER.run, daemon=True, name="service-watch").start()


def summary() -> list[tuple[str, str]]:
    """For the screens: (service name, "Running" | "Starting" | "Stopped" | "Disabled") of this PC's services."""
    if not WATCHER:
        return []
    out = []
    for _, name in WATCHER.services():
        state = WATCHER.win.state(name)
        if not state:
            continue
        text = {RUNNING: "Running", START_PENDING: "Starting"}.get(state, "Stopped")
        if text == "Stopped" and WATCHER.win.disabled(name):
            text = "Disabled"
        out.append((name, text))
    return out
