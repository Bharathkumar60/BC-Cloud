"""Serial number of the Morpho fingerprint device that is plugged in (the number printed on its back).

A CSP needs it to pay for the RD service when that has expired. Windows knows it without asking the RD service: the
USB name of a Morpho / IDEMIA device ends in part number-serial number, e.g. USB\\VID_079B&PID_0047\\293715913-2325I007910.
Only a number in that exact form is shown, because a wrong one would be paid for. Other makers' devices do not give theirs.
"""
from __future__ import annotations

import ctypes
import os
import re

import updater as up

# Smart Chip (IDEMIA's company in India) runs this site. The first page shows until when a number is valid.
VALIDITY_URL = "https://rdserviceonline.com/pages/172iserialvalidatenumber"
RENEW_URL = "https://rdserviceonline.com/products/rd-service-device-whitelisting"

MORPHO = re.compile(r"^USB\\VID_(?:079B|225D)&PID_[0-9A-F]{4}\\(?:[0-9A-Z]+-)?(\d{4}I\d{6})$", re.I)


def find(ids: list[str]) -> str:
    for i in ids:
        m = MORPHO.match(i.strip())
        if m:
            return m.group(1).upper()
    return ""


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


def current() -> str:
    """The serial number, or "" when no Morpho device is plugged in."""
    try:
        return find(usb_ids())
    except Exception as e:  # noqa: BLE001
        up.log.warning("device serial: %s", e)
        return ""
