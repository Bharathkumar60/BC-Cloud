"""CI on Windows: install the real PeriServices, Morpho and Mantra packages from the update list and print
every Windows service each one adds, with its start type and state (which services BC Cloud must keep running)."""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import updater as up  # noqa: E402

PS = ("Get-CimInstance Win32_Service | ForEach-Object { $_.Name + '|' + $_.State + '|' + $_.StartMode + '|' + "
      "$_.StartName + '|' + $_.ExitCode + '|' + $_.PathName }")


def services():
    out = subprocess.run(["powershell", "-NoProfile", "-Command", PS], capture_output=True, text=True).stdout
    return {line.split("|")[0]: line for line in out.splitlines() if "|" in line}


up.setup_logging()
m = up.load_manifest(Path("config/manifest-v2.json"))
for pid in sys.argv[1:] or ["periservices", "l1rd", "mantra-l1rd", "morphoagent"]:
    pkg = next(p for p in m.packages if p.id == pid)
    before = services()
    r = up.update_package(pkg)
    print(f"== {pid}: ok={r.ok} {r.message}", flush=True)
    time.sleep(20)
    now = services()
    for name in sorted(set(now) - set(before)):
        print("   NEW", now[name], flush=True)
        for cmd in (["sc", "qc", name], ["sc", "qfailure", name], ["sc", "qtriggerinfo", name]):
            print(subprocess.run(cmd, capture_output=True, text=True).stdout, flush=True)
print(subprocess.run(["tasklist"], capture_output=True, text=True).stdout)
