"""Keeps BC Cloud's program folder from being deleted by mistake or by the CSP.

Ordinary Windows folder permissions, nothing else: administrators may read and run BC Cloud but not change or delete
it, SYSTEM (Windows itself, antivirus) keeps full access. An administrator can always give the rights back
(tools/Remove BC Cloud.bat does that), so this stops the Delete key, not somebody who really knows Windows.
BC Cloud opens the folder for a moment when it updates itself: every change in the folder goes inside unlocked().
"""
from __future__ import annotations

import logging
import os
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

INSTALL_DIR = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "BC Cloud"
log = logging.getLogger("bccloud.guard")
_mutex = threading.RLock()
_depth = 0
SYSTEM, ADMINS, USERS = "*S-1-5-18", "*S-1-5-32-544", "*S-1-5-32-545"      # same on every Windows language


def _icacls(*args: str) -> bool:
    try:
        r = subprocess.run(["icacls", *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=60, check=False,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode:
            log.warning("icacls %s: %s", args[1], (r.stderr or r.stdout).decode("utf-8", "replace").strip()[:200])
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("icacls: %s", e)
        return False


def lock() -> bool:
    if os.name != "nt" or not INSTALL_DIR.is_dir():
        return False
    # files first: they must take their rights from the folder and have none of their own
    _icacls(str(INSTALL_DIR / "*"), "/reset", "/C", "/Q")
    return _icacls(str(INSTALL_DIR), "/inheritance:r", "/grant:r", f"{SYSTEM}:(OI)(CI)F",
                   f"{ADMINS}:(OI)(CI)(RX,WDAC,WO)", f"{USERS}:(OI)(CI)RX", "/Q")


def unlock() -> bool:
    if os.name != "nt" or not INSTALL_DIR.is_dir():
        return False
    return _icacls(str(INSTALL_DIR), "/reset", "/Q")        # back to the normal rights of Program Files


@contextmanager
def unlocked(folder: Path = INSTALL_DIR):
    """Change files in the program folder. Any other folder (BC Cloud run from Downloads) is left as it is."""
    global _depth
    if os.name != "nt" or os.path.normcase(str(folder)) != os.path.normcase(str(INSTALL_DIR)):
        yield
        return
    with _mutex:
        _depth += 1
        try:
            if _depth == 1:
                unlock()
            yield
        finally:
            _depth -= 1
            if _depth == 0:
                lock()
