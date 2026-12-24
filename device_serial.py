"""Names of the USB devices that are plugged in, from Windows' own list (no device is opened). kioskgate.py looks there for
a GPS that is not a CH341. BC Cloud does not read the serial number of the fingerprint device (removed on 24 Dec 2026)."""
from __future__ import annotations

import ctypes
import os


def usb_ids(kind: str = "USB") -> list[str]:
    """Names of the USB devices plugged in now."""
    if os.name != "nt":
        return []
    cfg = ctypes.WinDLL("cfgmgr32")
    flags = 0x1 | 0x100                      # CM_GETIDLIST_FILTER_ENUMERATOR | ..._PRESENT
    for _ in range(3):                       # the list can grow between the two calls
        n = ctypes.c_ulong()
        if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(n), kind, flags) or not n.value:
            return []
        buf = ctypes.create_unicode_buffer(n.value + 64)
        if cfg.CM_Get_Device_ID_ListW(kind, buf, len(buf), flags) == 0:
            return [x for x in buf[:].split("\0") if x]
    return []
