"""certdata of the Morpho L1 RD service (C:\\IdemiaL1RdService\\certdata, a file of 184 bytes).

The RD service compares it with the certificates in the fingerprint device at every capture. Idemia's setup puts an old
copy there (23 Sep 2025). When the device already holds newer certificates the two do not fit: the device is found, but no
finger is captured, and the service does not repair this as long as the file exists. Without the file it registers the
device again (internet needed) and writes a new one. RD tried it on CSPs' PCs on 24 Dec 2026: the capture works again.

* after_install(): the setup's old copy is taken away right after BC Cloud installed the RD service.
* fix(): the "Fix fingerprint" button on Device Tools.
* start(): only with "morpho_certdata_auto": true in the update list, PCs that have exactly the setup's old copy are
  repaired by themselves, once, while no kiosk window is open. Off by default: BC Cloud cannot see whether a capture works.

Only for SBI KO codes (RD, 24 Dec 2026). The file is moved to BC Cloud's backup folder, never deleted.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import threading
import time
from pathlib import Path

import kiosk
import kioskgate
import updater as up

IS_WINDOWS = os.name == "nt"
SERVICE = "Idemia_L1RD_Service"
FILES = (Path(r"C:\IdemiaL1RdService\certdata"), Path(r"C:\Morpho\certdata"), Path(r"C:\MorphoL1\certdata"))
SETUP_COPY = "aed4d58115915e012d65e5cc0186367a80e1cccfaff90de13f115bf33da389ab"     # SHA-256, L1 RD setup 5.0.0.10
BACKUP = up.ROOT / "backup"
CHECK_EVERY_S = 60
for_this_bank = lambda: False                 # set by start(): is this an SBI KO code?
working = threading.Event()                  # svcwatch.py must not start the service in between


def is_setup_copy(file: Path = FILES[0]) -> bool:
    try:
        return hashlib.sha256(file.read_bytes()).hexdigest() == SETUP_COPY
    except OSError:
        return False


def set_aside() -> list[str]:
    """Move certdata (a folder in old versions) to the backup folder. Returns what was moved; raises OSError."""
    moved = []
    if not for_this_bank():
        return moved
    for f in FILES:
        if f.exists():
            BACKUP.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(BACKUP / f"certdata-{f.parent.name}-{time.strftime('%Y%m%d-%H%M%S')}"))
            moved.append(str(f))
    return moved


def _stop_service() -> None:
    up.run(["sc.exe", "stop", SERVICE], 30)
    time.sleep(3)
    # still "starting" (no device plugged in) it does not take a stop, and its program may outlive it
    up.run(["taskkill.exe", "/F", "/FI", f"SERVICES eq {SERVICE}"], 30)
    up.run(["taskkill.exe", "/F", "/IM", "RDServiceL1.exe"], 30)
    time.sleep(1)


def renew() -> list[str]:
    """Stop the RD service, move certdata away, start it again (also when the file could not be moved)."""
    working.set()
    try:
        _stop_service()
        try:
            return set_aside()
        finally:
            up.run(["sc.exe", "start", SERVICE], 60)
    finally:
        working.clear()


def restart() -> None:
    """Stop and start the RD service; certdata stays as it is."""
    working.set()
    try:
        _stop_service()
        up.run(["sc.exe", "start", SERVICE], 60)
    finally:
        working.clear()


def after_install() -> None:
    """Called by updater.py before it starts the service of a fresh L1 RD installation."""
    if not for_this_bank() or not is_setup_copy():
        return
    try:
        _stop_service()
        up.log.info("L1 RD setup's old certdata moved away: %s", ", ".join(set_aside()))
    except OSError as e:
        up.log.warning("L1 RD setup's old certdata: %s", e)


def fix() -> tuple[bool, str]:
    if not IS_WINDOWS:
        return False, "Available on Windows only."
    if not up.service_exists(SERVICE):
        return False, "Morpho L1 RD Service is not installed on this PC."
    if kiosk.in_use():
        return False, "Close the SBI Kiosk window first, then press Fix fingerprint again."
    try:
        moved = renew()
    except OSError as e:
        up.log.warning("fix fingerprint: %s", e)
        return False, str(e)
    up.log.info("fix fingerprint: moved %s", ", ".join(moved) or "nothing, there was no certdata")
    return True, ("Now take the Morpho device out, plug it in again and wait 2 minutes with the internet on. "
                  "Then open SBI Kiosk and try the finger.")


def auto_tick(app) -> bool:
    """True when this PC was repaired now."""
    m = app.manifest
    if not m or m.raw.get("morpho_certdata_auto") is not True or m.source != "online":     # online = internet works
        return False
    if not for_this_bank() or app.busy or kiosk.in_use() or not is_setup_copy() or not up.service_exists(SERVICE):
        return False
    up.log.info("Morpho: the setup's old certdata is on this PC, moved %s", ", ".join(renew()))
    return True


def start(app) -> None:
    global for_this_bank
    for_this_bank = lambda: kioskgate.for_bank(app.bank_name())

    def loop():
        while True:
            time.sleep(CHECK_EVERY_S)
            try:
                if auto_tick(app):
                    return
            except Exception as e:  # noqa: BLE001 - must never disturb BC Cloud
                up.log.warning("morpho certdata: %s", e)
                return
    if IS_WINDOWS:
        threading.Thread(target=loop, daemon=True, name="morpho-certdata").start()
