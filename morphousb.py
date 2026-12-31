"""The Morpho is plugged in, but Windows has not really connected it. RD's way by hand: Device Manager, the device in the USB list, look
for changes, repair the driver; then the Morpho is there. The same steps here, by themselves (known.py) and with Fix fingerprint.

* Found: Windows shows an error at the plugged-in Morpho, or the Morpho RD service says NOTREADY for NOT_READY_S although the
  device is plugged in.
* Repair, one step after the other until it is connected: look for new devices, switch the device off and on, put its driver
  in again (only the maker's own files that are on this PC already), restart the RD service.

Windows' names for a USB device end with its serial number. They are only used inside this file to reach the device: never logged,
kept, shown or sent. A Morpho that somebody disabled in Windows is left alone.
"""
from __future__ import annotations

import ctypes
import os
import time
from pathlib import Path

import device_serial
import devices
import rdstate
import tools
import updater as up

NOT_READY_S = 120                            # after plugging in, the RD service needs up to a minute by itself
DISABLED = 22                                # Windows' error number for "switched off by hand"
INF = "usbbiodriver.inf"
FOLDERS = (Path(r"C:\Morpho\MorphoSmart USB Driver"),
           Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "DriverStore" / "FileRepository")
_HAS_PROBLEM = 0x400


def _cfg():
    return ctypes.WinDLL("cfgmgr32")


def _names() -> list[str]:
    return [n for n in device_serial.usb_ids() if devices.USB["morpho"].match(n)]


def _node(cfg, name: "str | None"):
    n = ctypes.c_ulong()
    return n if cfg.CM_Locate_DevNodeW(ctypes.byref(n), name, 0) == 0 else None


def errors() -> "list[int] | None":
    """Windows' error number of each plugged-in Morpho, 0 = none. None = no Morpho is plugged in."""
    if os.name != "nt":
        return None
    cfg, out = _cfg(), []
    for name in _names():
        n = _node(cfg, name)
        status, problem = ctypes.c_ulong(), ctypes.c_ulong()
        if n is not None and cfg.CM_Get_DevNode_Status(ctypes.byref(status), ctypes.byref(problem), n, 0) == 0:
            out.append(problem.value if status.value & _HAS_PROBLEM else 0)
    return out or None


def broken(found: "list[int] | None") -> bool:
    return bool(found) and any(found) and DISABLED not in found


def _look_for_devices() -> None:
    cfg = _cfg()
    root = _node(cfg, None)
    if root is not None:
        cfg.CM_Reenumerate_DevNode(root, 1)              # 1 = wait until Windows is done


def _off_and_on() -> None:
    cfg = _cfg()
    for name in _names():
        n = _node(cfg, name)
        if n is None:
            continue
        rc = cfg.CM_Disable_DevNode(n, 0)
        time.sleep(1.5)
        on = cfg.CM_Enable_DevNode(n, 0)                 # always, also when switching off did not work
        up.log.info("Morpho USB: off %s, on %s", rc, on)
        if on:
            time.sleep(2)
            cfg.CM_Enable_DevNode(n, 0)


def driver_files() -> list[Path]:
    """The maker's driver on this PC, the newest first."""
    found = []
    for f in FOLDERS:
        try:
            found += list(f.glob(f"{INF}_*/{INF}")) if f.name == "FileRepository" else list(f.rglob(INF))
        except OSError:
            pass
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def _driver_again() -> None:
    for inf in driver_files()[:1]:
        rc = up.run(["pnputil.exe", "/add-driver", str(inf), "/install"], 120)
        up.log.info("Morpho USB: driver put in again: %s", rc)
    _look_for_devices()


def connect(wait: float = 12) -> bool:
    """Until Windows shows no error at the Morpho any more. False = no Morpho, or it did not help."""
    for step in (_look_for_devices, _off_and_on, _driver_again, _off_and_on):
        now = errors()
        if now is None:
            return False
        if not any(now) and step is not _look_for_devices:
            return True
        step()
        end = time.monotonic() + wait
        while time.monotonic() < end and broken(errors()):
            time.sleep(1)
    now = errors()
    return now is not None and not any(now)


def reset() -> None:
    """Windows shows no error, but the RD service does not see the device: switch it off and on once."""
    _off_and_on()


class Lost:
    """The check of known.py. used() = this PC works with a Morpho (its RD service is installed and runs)."""
    ASK_EVERY_S = 15

    def __init__(self, used, restart, look=errors, ask=rdstate.state, clock=time.monotonic) -> None:
        self.used, self.restart, self.look, self.ask, self.clock = used, restart, look, ask, clock
        self.since: "float | None" = None
        self.error = False

    def found(self) -> bool:
        self.error = False
        now = self.look() if self.used() and not tools.MORPHO_USB_OFF.exists() else None
        if now is None or DISABLED in now:
            self.since = None
            return False
        if any(now):
            self.since, self.error = None, True
            return True
        if self.ask() != "NOTREADY":
            self.since = None
            return False
        if self.since is None:
            self.since = self.clock()
        return self.clock() - self.since >= NOT_READY_S

    def repair(self) -> bool:
        up.log.info("Morpho is plugged in but not connected (%s)", "error in Windows" if self.error else "RD service: NOTREADY")
        self.since = None
        if self.error:
            if not connect():
                return False
            if self.ask() in ("READY", "USED"):
                return True
        else:
            reset()
        return self.restart() in ("READY", "USED")
