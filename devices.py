"""Which of the CSP's devices are plugged in right now. Asks Windows for the USB names, nothing is opened or changed.
Morpho is left out (OFF): RD wants BC Cloud not to look at the Morpho device (24 Dec 2026). Only the question "My devices"
looks for its USB name (fingerprint), so that a CSP is shown the one that is connected (RD, 1 Jan 2027).

The USB numbers come from the makers' own driver files (the packages BC Cloud installs)."""
from __future__ import annotations

import re

import device_serial
import updater as up

# Ingenico Micro ATMs of the Telium series carry Morpho's maker number (079B, both were Sagem)
_TELIUM = r"(?:0028|0029|006D|006E|0081|0088|008B|008C|008D|0090|009C)"
_IRIS = r"(?:1006|1200|2100)"
USB = {
    "morpho": rf"VID_(?:225D|079B&PID_(?!{_TELIUM}))",
    "mantra": rf"VID_2C0F&PID_(?!{_IRIS})",
    "iris": rf"VID_2C0F&PID_{_IRIS}",
    # CH341; then the chips of other GPS devices: Prolific, Silicon Labs, FTDI, u-blox
    "gps": r"VID_(?:1A86&PID_(?:7523|7522|5523|E523)|4348&PID_5523|067B|10C4|0403|1546)",
    "tvs": r"VID_3509",
    "atm": rf"VID_(?:0B00|079B&PID_{_TELIUM})",
}
USB = {k: re.compile(r"^USB\\" + v, re.I) for k, v in USB.items()}
OFF = {"morpho"}
NAMES = {"morpho": "Morpho", "mantra": "Mantra", "iris": "Iris device", "gps": "GPS device",
         "printer": "Passbook printer", "atm": "Micro ATM"}
OF = {"l1rd": "morpho", "morphoagent": "morpho", "mantra-l1rd": "mantra", "mantra-iris": "iris", "ch341": "gps",
      "tvs-speed40plus": "printer", "epson-plq20": "printer", "epson-plq50": "printer", "epson-plq35": "printer",
      "ingenico-move2500": "atm", "ingenico-micro-old": "atm"}


def _epson(usb: list[str], printers: list[str]) -> bool:
    """A PLQ passbook printer. An ordinary Epson printer next to it must not count."""
    if any("PLQ" in p.upper() for p in printers):
        return True
    epson = [u for u in usb if re.match(r"USB\\VID_04B8&PID_[0-9A-F]{4}\\", u, re.I)]
    return len(epson) > sum("EPSON" in p.upper() for p in printers)


def look(ids: set[str], usb: list[str] | None = None, printers: list[str] | None = None) -> dict[str, bool]:
    """{device: plugged in} for the devices these packages belong to. {} = Windows did not say."""
    want = {OF[i]: None for i in OF if i in ids and OF[i] not in OFF}
    try:
        usb = device_serial.usb_ids() if usb is None else usb
        printers = device_serial.usb_ids("USBPRINT") if printers is None else printers
    except Exception as e:  # noqa: BLE001
        up.log.warning("devices: %s", e)
        return {}
    if not usb or not want:
        return {}
    out = {}
    for d in want:
        if d == "printer":
            out[d] = ("tvs-speed40plus" in ids and any(USB["tvs"].match(u) for u in usb)) or \
                (any(i.startswith("epson-") for i in ids) and _epson(usb, printers))
        else:
            out[d] = any(USB[d].match(u) for u in usb)
    return {d: out[d] for d in NAMES if d in out}


def fingerprint(usb: list[str] | None = None) -> set[str] | None:
    """The makers ("Morpho", "Mantra") whose fingerprint device is plugged in. None = Windows did not say."""
    try:
        usb = device_serial.usb_ids() if usb is None else usb
    except Exception as e:  # noqa: BLE001
        up.log.warning("fingerprint device: %s", e)
        return None
    return {NAMES[d] for d in ("morpho", "mantra") if any(USB[d].match(u) for u in usb)} if usb else None


def for_server(state: dict[str, bool]) -> str:
    return ",".join(f"{d}:{int(on)}" for d, on in state.items())
