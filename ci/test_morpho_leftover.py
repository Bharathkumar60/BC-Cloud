"""CI on a throw-away Windows PC, with the real MorphoAgent: what an uninstall of 23 Dec 2026 left on RD's PC.
1. a normal install has its key file, also after the service was started again, and is never taken for damaged;
2. without the key file the service shows "MorphoAgent Key or Certificate for https not Found!!": BC Cloud does not
   start it, and removes the service once Windows does not list MorphoAgent any more; 3. installing it again works.

    python ci/test_morpho_leftover.py
"""
import ctypes
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import svcwatch as sw  # noqa: E402
import updater as up  # noqa: E402

up.setup_logging()
SVC, KEY = "MORPHO_Agent_Service", Path(r"C:\MorphoAgent\MorphoAgentserver.key")
win, failed = sw.Windows(), []
m = up.load_manifest(Path(__file__).resolve().parents[1] / "config" / "manifest-v2.json")
pkg = next(p for p in m.packages if p.id == "morphoagent")


def check(ok, what):
    print("ok  " if ok else "FAIL", what, flush=True)
    if not ok:
        failed.append(what)


def error_window():
    return bool(ctypes.windll.user32.FindWindowW(None, "Morpho Agent Error"))


def wait(cond, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(1)
    return bool(cond())


def sc(*args):
    subprocess.run(["sc.exe", *args], capture_output=True, check=False)


def restart():
    sc("stop", SVC)
    wait(lambda: win.state(SVC) == sw.STOPPED, 20)
    subprocess.run(["taskkill.exe", "/F", "/IM", "MorphoAgent.exe"], capture_output=True, check=False)
    sc("start", SVC)


def statuses():
    return {"morphoagent": up.package_status(pkg)}


print(up.update_package(pkg).message)
check(KEY.is_file(), "the installer brings the key file")
restart()
check(wait(lambda: win.state(SVC) == sw.RUNNING, 30), "the service runs")
time.sleep(20)
check(KEY.is_file() and not win.gone(SVC), "complete after a restart of the service")
check(not error_window(), "no error window")
check(sw.drop_leftovers(statuses(), win) == [] and win.state(SVC), "a working MorphoAgent is left alone")

KEY.rename(KEY.with_suffix(".away"))
restart()
check(wait(error_window, 60), "without the key: the error window of RD's screenshot")
check(win.gone(SVC), "BC Cloud sees that it cannot work")
check(sw.drop_leftovers(statuses(), win) == [], "still listed as installed: nothing is removed")
sc("stop", SVC)
wait(lambda: win.state(SVC) == sw.STOPPED, 20)
t = [0.0]
w = sw.Watcher(win, lambda: [("morphoagent", SVC)], lambda: False, clock=lambda: t[0])
for _ in range(6):
    w.tick()
    t[0] += 5
check(win.state(SVC) == sw.STOPPED, "the service watch does not start it")

sc("start", SVC)
wait(error_window, 60)
gone = {"morphoagent": up.Status(pkg, "", "Not installed")}
check(sw.drop_leftovers(gone, win) == [SVC], "left over from an uninstall: removed")
check(wait(lambda: not win.state(SVC), 20), "the service is gone")
time.sleep(20)
check(not error_window(), "the error window is gone and stays away")

print(up.update_package(pkg, reinstall=True).message)
check(KEY.is_file() and wait(lambda: win.state(SVC) == sw.RUNNING, 60) and not win.gone(SVC), "installed again: it works")
print("RESULT", "FAIL " + "; ".join(failed) if failed else "PASS", flush=True)
sys.exit(1 if failed else 0)
