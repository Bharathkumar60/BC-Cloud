"""SBI Kiosk desktop icon with fingerprint restart: the icon asks BC Cloud, BC Cloud restarts the L1 service and
opens the window; not again while a window is open; if BC Cloud is not running the icon opens it by itself."""
import json, os, subprocess, sys, threading, time
sys.path.insert(0, os.getcwd())
import updater as up, kiosk

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name, flush=True)
    ok &= bool(cond)

def kill_edge():
    subprocess.run(["taskkill", "/F", "/IM", "msedge.exe", "/T"], capture_output=True)
    time.sleep(4)
    kiosk.clean()

m = up.parse_manifest(json.load(open("config/manifest-v2.json")), "online")
m.raw["kiosk_window"]["restart_l1"] = True
m.raw["kiosk_window"].pop("testers", None)
cfg = kiosk.settings(m, "X")
cfg["url"] = "https://www.sbi.co.in/"
t0 = time.time(); names = kiosk.restart_l1(); print("real restart on this PC:", names, round(time.time() - t0, 1), "s")
check("restart with no fingerprint service returns quickly", time.time() - t0 < 25)

desk = up.ROOT / "test-desktop"; desk.mkdir(parents=True, exist_ok=True)
icon = desk / "SBI Kiosk.lnk"
check("shortcuts made", kiosk.make_shortcut(cfg, icon, up.ROOT / "x.ico"))
r = subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{icon}');$s.TargetPath+' | '+$s.Arguments+' | '+$s.WindowStyle"],
                   capture_output=True, text=True)
print("icon:", r.stdout.strip())
check("desktop icon runs the small open script, minimized", "cmd.exe" in r.stdout and "open.cmd" in r.stdout and r.stdout.strip().endswith("7"))
print(kiosk.OPEN_CMD.read_text())

calls = []
kiosk.restart_l1 = lambda timeout=25: (calls.append(time.time()), time.sleep(3), ["Idemia_L1RD_Service"])[2]
threading.Thread(target=kiosk.watch_open_requests, args=(lambda: cfg,), daemon=True).start()

def click_icon():
    subprocess.Popen(["explorer.exe", str(icon)])

kill_edge()
click_icon()
for _ in range(25):
    time.sleep(1)
    if kiosk.in_use():
        break
check("icon -> BC Cloud restarted the fingerprint service", len(calls) == 1)
check("icon -> window opened", kiosk.in_use())
time.sleep(3)
click_icon(); time.sleep(8)
check("second click while open: no restart (transaction safe)", len(calls) == 1)
kill_edge()

# BC Cloud not running: no watcher answers -> the icon opens the window itself after about 20 s
kiosk.watch_open_requests = None
stop = threading.Event()
for t in threading.enumerate():
    pass
# simulate by removing the flag watcher: point it at another flag name
kiosk.OPEN_FLAG = kiosk.DIR / "unused.flag"
t0 = time.time(); click_icon()
for _ in range(40):
    time.sleep(1)
    if kiosk.in_use():
        break
print("fallback opened after", round(time.time() - t0), "s")
check("without BC Cloud the icon still opens the window", kiosk.in_use())
kill_edge()
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
