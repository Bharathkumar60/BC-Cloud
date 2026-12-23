"""SBI Kiosk with fingerprint restart: BC Cloud restarts the L1 service and opens the window, but does not restart
it again while a window is open. (The desktop icon itself is tested with the real exe in test_login_icons.py.)"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.getcwd())
import updater as up, kiosk, desklinks

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name, flush=True)
    ok &= bool(cond)

m = up.parse_manifest(json.load(open("config/manifest-v2.json")), "online")
m.raw["kiosk_window"]["restart_l1"] = True
m.raw["kiosk_window"].pop("testers", None)
cfg = kiosk.settings(m, "X")
cfg["url"] = "https://www.sbi.co.in/"
t0 = time.time(); names = kiosk.restart_l1(); print("real restart on this PC:", names, round(time.time() - t0, 1), "s")
check("restart with no fingerprint service returns quickly", time.time() - t0 < 25)

desklinks._prepare(); kiosk.prepare()
exe = kiosk.browser(); tmp = desklinks.LINKS / "t.lnk"
check("shortcut made", desklinks._make_lnk(tmp, str(exe), kiosk.arg_line(cfg), up.ROOT / "x.ico", "SBI Kiosk", str(exe.parent)))
os.replace(tmp, desklinks.LINKS / "sbikiosk.dat")
calls = []
kiosk.restart_l1 = lambda timeout=25: calls.append(1)
desklinks.KEEP_LNK_S = 5
check("opened", desklinks.open_key("sbikiosk", cfg))
for _ in range(25):
    time.sleep(1)
    if kiosk.in_use():
        break
check("window opened after one fingerprint restart", kiosk.in_use() and len(calls) == 1)
time.sleep(5)
check("the short-lived shortcut is deleted again", not (desklinks.OPEN / "sbikiosk.lnk").exists())
desklinks.open_key("sbikiosk", cfg); time.sleep(4)
check("second click while open: no restart (transaction safe)", len(calls) == 1)
subprocess.run(["taskkill", "/F", "/IM", "msedge.exe", "/T"], capture_output=True)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
