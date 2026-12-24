"""CI on Windows, one package per run: the built BC Cloud.exe runs the way it does on a CSP's PC (task with highest
rights, only the icon by the clock). The real bank software is installed, its services are stopped, and BC Cloud
must start them again by itself, without any new window.   usage: test_service_watch.py PACKAGE_ID"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import svcwatch as sw  # noqa: E402
import updater as up  # noqa: E402

PID = sys.argv[1]
EXE = Path(os.environ["ProgramFiles"]) / "BC Cloud" / "BC Cloud.exe"
LOG = up.LOGS / "bc_cloud.log"
u32 = ctypes.windll.user32
win = sw.Windows()
failed = []


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text, flush=True)
    if not ok:
        failed.append(text)


def windows():
    """(class, title) of every visible window, except BC Cloud's own."""
    found = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        if u32.IsWindowVisible(h):
            c, t = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(200)
            u32.GetClassNameW(h, c, 200)
            u32.GetWindowTextW(h, t, 200)
            if not t.value.startswith("BC Cloud"):
                found.add((c.value, t.value))
        return True
    u32.EnumWindows(each, 0)
    return found


def sc(*a):
    return subprocess.run(["sc.exe", *a], capture_output=True, text=True).returncode


def wait_state(name, want, seconds):
    t = time.time()
    while time.time() - t < seconds:
        if win.state(name) == want:
            return time.time() - t
        time.sleep(0.25)
    return None


def log_count(text):
    return LOG.read_text("utf-8", "replace").count(text) if LOG.exists() else 0


import morphocert as mc  # noqa: E402
mc.for_this_bank = lambda: True
m = up.load_manifest(Path("config/manifest-v2.json"))
pkg = next(p for p in m.packages if p.id == PID)
r = up.update_package(pkg)
check(r.ok, f"{pkg.name} installed: {r.message}")
if PID == "l1rd":                                 # the setup's old certdata must not stay (morphocert.py)
    kept = [f for f in mc.BACKUP.glob("certdata-*")]
    check(not mc.FILES[0].exists(), "the setup's old certdata is not there after the installation")
    check(len(kept) == 1 and mc.is_setup_copy(kept[0]), f"it is in the backup folder: {kept}")
    mc.FILES[0].write_bytes(kept[0].read_bytes())
    ok, text = mc.fix()
    check(ok and not mc.FILES[0].exists(), f"Fix fingerprint moves it away again: {text}")
    check(win.state(mc.SERVICE) in (sw.START_PENDING, sw.RUNNING), "and the RD service is started again")
names = [n for n in sw.SERVICES[PID] if win.state(n)]
check(bool(names), f"services: {names}")
up.save_my_devices([PID])
healthy = []
for n in names:
    t = wait_state(n, sw.RUNNING, 60)
    print(f"{n}: running after install = {t is not None}, state {win.state(n)}", flush=True)
    if t is not None:
        healthy.append(n)
check(bool(healthy), f"services that run on this PC without a device: {healthy}")

EXE.parent.mkdir(parents=True, exist_ok=True)
EXE.write_bytes(Path("dist/BC Cloud.exe").read_bytes())
subprocess.run(["schtasks", "/Create", "/F", "/TN", "BCCTest", "/TR", f'"{EXE}" --tray', "/RL", "HIGHEST", "/SC",
                "ONCE", "/ST", "00:00"], check=True, capture_output=True)
subprocess.run(["schtasks", "/Run", "/TN", "BCCTest"], check=True, capture_output=True)
t = time.time()
while time.time() - t < 90 and not up.ROOT.joinpath("alive.txt").exists():
    time.sleep(1)
time.sleep(25)                                    # first check of this PC's software
before = windows()

for n in healthy:
    sc("stop", n)
    if wait_state(n, sw.STOPPED, 40) is None:
        subprocess.run(["taskkill", "/F", "/FI", f"SERVICES eq {n}"], capture_output=True)   # as in a crash
        wait_state(n, sw.STOPPED, 15)
    check(win.state(n) == sw.STOPPED, f"{n} is stopped")
    t = wait_state(n, sw.RUNNING, 60)
    check(t is not None, f"{n} runs again by itself after {t and round(t, 1)} s")
    tries = log_count(f"service {n} was stopped: starting it")
    check(tries >= 1, f"it was BC Cloud that started {n} (tries in its log: {tries})")
for n in names:
    if n in healthy:
        continue                                  # e.g. Idemia: stays "starting" until a device is plugged in
    print(f"{n}: state now {win.state(n)}", flush=True)
    subprocess.run(["taskkill", "/F", "/FI", f"SERVICES eq {n}"], capture_output=True)
    check(wait_state(n, sw.STOPPED, 20) is not None, f"{n} is stopped (its program was ended)")
    t = time.time()
    while win.state(n) not in (sw.START_PENDING, sw.RUNNING) and time.time() - t < 60:
        time.sleep(0.25)
    check(win.state(n) in (sw.START_PENDING, sw.RUNNING),
          f"{n} is started again after {time.time() - t:.1f} s (state {win.state(n)})")
    check(log_count(f"service {n} was stopped: starting it") >= 1, f"it was BC Cloud that started {n}")
new = windows() - before
check(not new, f"no new window on the screen: {new or 'none'}")

n = healthy[0] if healthy else None
if n:
    sc("config", n, "start=", "disabled")
    sc("stop", n)
    wait_state(n, sw.STOPPED, 40)
    time.sleep(25)
    check(win.state(n) == sw.STOPPED, f"{n} set to Disabled is left alone")
print("---- BC Cloud log")
print("\n".join(LOG.read_text("utf-8", "replace").splitlines()[-25:]))
print("RESULT", "FAIL " + "; ".join(failed) if failed else "PASS")
sys.exit(1 if failed else 0)
