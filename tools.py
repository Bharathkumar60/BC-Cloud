"""
BC Cloud device / repair tools (from V24.1): service restart, Morpho deep cleanup,
Morpho USB disable / enable, firewall port 11100, browser cookies & cache cleanup.
Every function returns a message for the UI and never raises.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import updater as up

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IS_WINDOWS = os.name == "nt"

MORPHO_SERVICES = ("Idemia_L1RD_Service", "ACPL_L1_RDSERVICE", "Morpholm_RDSrv",
                   "MantraMFS110AVDM", "MantraMIS100V2AVDM")
SERVICES = {
    "l1rd": MORPHO_SERVICES,
    "mantra-l1rd": ("MantraMFS110AVDM", "MantraMIS100V2AVDM", "MantraRDService"),
    "morphoagent": ("MORPHO_Agent_Service", "MorphoAgent"),
    "periservices": ("PinpadService", "PeriService", "PeriServices"),
    "gps": ("GPSService",),
}


def _run(cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                          creationflags=NO_WINDOW, check=False, env=up.child_env())


def _ps(script: str, timeout=60):
    return _run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], timeout)


def _service_exists(name: str) -> bool:
    q = _run(["sc.exe", "query", name], 15)
    return q.returncode == 0 and "SERVICE_NAME" in (q.stdout or "")


def service_state(key: str) -> list[tuple[str, str]]:
    out = []
    if not IS_WINDOWS:
        return out
    for name in SERVICES.get(key, ()):
        try:
            q = _run(["sc.exe", "query", name], 15)
            if q.returncode == 0 and "SERVICE_NAME" in q.stdout:
                out.append((name, "Running" if "RUNNING" in q.stdout else "Stopped"))
        except Exception:  # noqa: BLE001
            pass
    return out


def restart_services(key: str) -> tuple[bool, str]:
    if not IS_WINDOWS:
        return False, "Available on Windows only."
    lines = []
    for name in SERVICES.get(key, ()):
        try:
            if not _service_exists(name):
                continue
            _run(["sc.exe", "stop", name], 30)
            time.sleep(2)
            r = _run(["sc.exe", "start", name], 30)
            lines.append(f"{name}: " + ("Started" if r.returncode == 0 else f"start code {r.returncode}"))
        except Exception as e:  # noqa: BLE001
            lines.append(f"{name}: {e}")
    return (bool(lines), "\n".join(lines) if lines else "No matching service was found.")


def allow_morpho_port() -> tuple[bool, str]:
    if not IS_WINDOWS:
        return False, "Available on Windows only."
    try:
        _run(["netsh", "advfirewall", "firewall", "delete", "rule", "name=MorphoRD"])
        a = _run(["netsh", "advfirewall", "firewall", "add", "rule", "name=MorphoRD", "dir=in",
                  "action=allow", "protocol=TCP", "localport=11100"])
        b = _run(["netsh", "advfirewall", "firewall", "add", "rule", "name=MorphoRD", "dir=out",
                  "action=allow", "protocol=TCP", "localport=11100"])
        if a.returncode == 0 and b.returncode == 0:
            return True, "Morpho RD TCP 11100 firewall rules applied."
        return False, "Could not apply firewall rules. Please run BC Cloud as Administrator."
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def morpho_deep_cleanup() -> tuple[bool, str]:
    if not IS_WINDOWS:
        return False, "Available on Windows only."
    try:
        stopped = [n for n in MORPHO_SERVICES if _service_exists(n)]
        for n in stopped:
            _run(["sc.exe", "stop", n], 30)
        removed = []
        for cp in (r"C:\IdemiaL1RdService\certdata", r"C:\Morpho\certdata", r"C:\MorphoL1\certdata"):
            if Path(cp).exists():
                shutil.rmtree(cp, ignore_errors=True)
                removed.append(cp)
        pr = _ps("Remove-Item -LiteralPath 'HKLM:\\SOFTWARE\\Morpho' -Recurse -Force -ErrorAction SilentlyContinue; "
                 "Remove-Item -LiteralPath 'HKLM:\\SOFTWARE\\WOW6432Node\\Morpho' -Recurse -Force "
                 "-ErrorAction SilentlyContinue")
        for n in stopped:
            _run(["sc.exe", "start", n], 30)
        return True, "\n".join([
            "Stopped services: " + (", ".join(stopped) or "None found"),
            "Removed certdata: " + (", ".join(removed) or "None found"),
            "Morpho registry cleanup: " + ("Completed" if pr.returncode == 0 else "Could not complete"),
            "Services were started again where possible.",
        ])
    except Exception as e:  # noqa: BLE001
        return False, str(e)


_MORPHO_FILTER = ("Where-Object { $_.FriendlyName -match '(?i)Morpho|IDEMIA' -or "
                  "$_.InstanceId -match '(?i)Morpho|IDEMIA' }")


# There after "Disable Morpho USB", so the service watcher leaves the Morpho RD service alone until it is re-enabled.
MORPHO_USB_OFF = up.ROOT / "morpho_usb_off.flag"


def morpho_usb_enabled() -> bool:
    """A Morpho device is plugged in and none of them is disabled in Windows."""
    if not IS_WINDOWS:
        return False
    try:
        r = _ps(f"$d=@(Get-PnpDevice -PresentOnly | {_MORPHO_FILTER}); "
                "$off=@($d | Where-Object { $_.Problem -eq 'CM_PROB_DISABLED' }); \"$($d.Count) $($off.Count)\"", 60)
        found, off = r.stdout.split()
        return int(found) > 0 and int(off) == 0
    except Exception:  # noqa: BLE001
        return False


def disable_morpho_usb() -> tuple[bool, str]:
    if not IS_WINDOWS:
        return False, "Available on Windows only."
    try:
        r = _ps(f"Get-PnpDevice -PresentOnly | {_MORPHO_FILTER} | Select-Object FriendlyName,InstanceId "
                "| ConvertTo-Json -Compress")
        data = json.loads(r.stdout) if r.stdout.strip() else []
        devs = data if isinstance(data, list) else [data]
        if not devs:
            return False, "No connected Morpho/IDEMIA device was detected."
        lines = []
        for d in devs:
            iid = d.get("InstanceId") or ""
            x = _ps(f"Disable-PnpDevice -InstanceId {json.dumps(iid)} -Confirm:$false -ErrorAction Stop")
            if x.returncode == 0:
                MORPHO_USB_OFF.write_text("1")
            lines.append(("Disabled: " if x.returncode == 0 else "Failed: ") + (d.get("FriendlyName") or iid))
        return True, "\n".join(lines)
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def enable_morpho_usb() -> tuple[bool, str]:
    if not IS_WINDOWS:
        return False, "Available on Windows only."
    try:
        _ps(f"Get-PnpDevice | {_MORPHO_FILTER} | ForEach-Object {{ Enable-PnpDevice -InstanceId "
            "$_.InstanceId -Confirm:$false -ErrorAction SilentlyContinue }")
        MORPHO_USB_OFF.unlink(missing_ok=True)
        return True, "Re-enable completed. Refresh Morpho RD status to check the device."
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def gps_connected() -> bool:
    """CH341 USB-serial (VID_1A86 / PID_7523) plugged in."""
    if not IS_WINDOWS:
        return False
    try:
        r = _ps("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_1A86&PID_7523' } "
                "| Measure-Object | Select-Object -ExpandProperty Count", 30)
        return r.stdout.strip() not in ("", "0")
    except Exception:  # noqa: BLE001
        return False


BROWSER_TARGETS = ("Cache", "Code Cache", "GPUCache", "Service Worker/CacheStorage",
                   "Network/Cookies", "Network/Cookies-journal", "Cookies", "Cookies-journal")


def clear_browser_cookies() -> tuple[bool, str]:
    """Close Chrome / Edge, then clear Windows TEMP and their cookies & cache."""
    removed = skipped = 0
    if IS_WINDOWS:
        for exe in ("chrome.exe", "msedge.exe"):
            try:
                _run(["taskkill", "/F", "/IM", exe], 10)
            except Exception:  # noqa: BLE001
                pass
        time.sleep(1.5)
    local = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local")))
    temp_dirs = {Path(p) for p in (os.environ.get("TEMP", ""), os.environ.get("TMP", "")) if p}
    for td in temp_dirs:
        if not td.exists():
            continue
        for child in td.iterdir():
            if child.name.startswith("_MEI"):      # a running program (BC Cloud before 1.0.25 too) keeps its own files here
                continue
            try:
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
                removed += 1
            except Exception:  # noqa: BLE001 - files in use
                skipped += 1
    for root in (local / "Google/Chrome/User Data", local / "Microsoft/Edge/User Data"):
        if not root.exists():
            continue
        profiles = [p for p in root.iterdir() if p.is_dir() and (p.name == "Default" or p.name.startswith("Profile "))]
        for prof in profiles:
            for rel in BROWSER_TARGETS:
                t = prof / rel
                try:
                    if t.is_dir():
                        shutil.rmtree(t)
                        removed += 1
                    elif t.is_file():
                        t.unlink()
                        removed += 1
                except Exception:  # noqa: BLE001
                    skipped += 1
    msg = ("Cleanup completed.\n\n✓ Windows TEMP\n✓ Google Chrome cookies & cache\n"
           f"✓ Microsoft Edge cookies & cache\n\nItems removed: {removed}")
    if skipped:
        msg += f"\nSkipped (in use / protected): {skipped}"
    return True, msg
