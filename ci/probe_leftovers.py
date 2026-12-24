"""CI on a throw-away Windows PC: install one package, remove it the normal way, and print the folders, services, drivers
and registry keys that stay behind. Tells what "Reinstall" has to clear (updater.CLEAN). Publishes nothing."""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import updater as up  # noqa: E402

ROOTS = ["C:\\", "C:\\Program Files", "C:\\Program Files (x86)", "C:\\ProgramData", os.environ["LOCALAPPDATA"],
         os.environ["APPDATA"], "C:\\Windows\\System32\\drivers", "C:\\Program Files\\Common Files"]


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, errors="replace")
    return {x.strip() for x in r.stdout.splitlines() if x.strip()}


def snap():
    s = {"path": set(), "service": ps("Get-CimInstance Win32_Service | % { $_.Name + ' | ' + $_.PathName }"),
         "driver": ps("Get-WindowsDriver -Online | % { $_.Driver + ' | ' + (Split-Path $_.OriginalFileName -Leaf) + ' | ' + $_.ProviderName }"),
         "reg": ps("'HKLM:\\SOFTWARE','HKLM:\\SOFTWARE\\WOW6432Node','HKCU:\\SOFTWARE' | % { Get-ChildItem $_ -EA 0 | % Name }"),
         "cert": ps("'Root','My' | % { Get-ChildItem Cert:\\LocalMachine\\$_ | % { $_.PSParentPath.Split(':')[-1] + ' ' + $_.Subject } }"),
         "app": {f"{a.name} | {a.version} | {a.location}" for a in up.list_installed_apps()}}
    for r in ROOTS:
        try:
            for a in os.scandir(r):
                s["path"].add(a.path)
                if a.is_dir() and r in ROOTS[1:4]:
                    try:
                        s["path"] |= {b.path for b in os.scandir(a.path)}
                    except OSError:
                        pass
        except OSError:
            pass
    return s


def show(label, new, old):
    for k in new:
        for x in sorted(new[k] - old[k]):
            print(f"{label} {k}: {x}", flush=True)


up.setup_logging()
m = up.load_manifest(Path("config/manifest-v2.json"))
pkg = next(p for p in m.packages if p.id == sys.argv[1])
a = snap()
r = up.update_package(pkg)
print("INSTALL", r, flush=True)
time.sleep(30)
b = snap()
show("ADDED", b, a)
r = up.uninstall_package(pkg)
print("UNINSTALL", r, flush=True)
time.sleep(20)
c = snap()
show("LEFT", c, a)
for p in sorted(c["path"] - a["path"]):
    if os.path.isdir(p):
        files = [os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs]
        print(f"INSIDE {p}: {len(files)} files", files[:25], flush=True)
