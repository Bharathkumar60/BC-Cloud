"""Real exe on real Windows: update from the released version, icons only while logged in, a click goes through BC Cloud,
the bank page still opens when our server is down or BC Cloud is not running, copies are useless elsewhere.
usage: test_login_icons.py OLD.exe NEW.exe [build number of OLD]"""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import auth, desklinks, installguard, kiosk, updater as up

OLD, NEW = Path(sys.argv[1]), Path(sys.argv[2])
EXE = desklinks.APP_EXE
DESK = desklinks.PUBLIC_DESKTOP
MINE = Path(os.environ["USERPROFILE"]) / "Desktop"; MINE.mkdir(exist_ok=True)
HOSTS = Path(r"C:\Windows\System32\drivers\etc\hosts"); HOSTS0 = HOSTS.read_text()
ICONS = ["SBI Kiosk.lnk", "SBI BC Portal.lnk"]
WEBSITE = DESK / "BC Cloud Website.lnk"       # made by 1.0.35 and older
ok = True


def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name, extra, flush=True); ok &= bool(cond)


def wait(cond, secs):
    t = time.time()
    while time.time() - t < secs:
        if cond():
            return round(time.time() - t, 1) or 0.1
        time.sleep(1)
    return 0


def icons(): return [f for f in ICONS if (DESK / f).exists()]
def server(up_): HOSTS.write_text(HOSTS0 + ("" if up_ else "\n127.0.0.1 script.google.com\n127.0.0.1 script.googleusercontent.com\n"))
def kill(name): subprocess.run(["taskkill", "/F", "/IM", name, "/T"], capture_output=True); time.sleep(3)
def browsers():
    kill("msedge.exe"); kill("chrome.exe"); kiosk.clean()
def start(*a): subprocess.Popen([str(EXE), *a], close_fds=True)
def running(): return "BC Cloud.exe" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout
def click(p): print("click", p, flush=True); os.startfile(str(p))
def cmdlines():
    return subprocess.run(["powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Process | ? { $_.Name -match 'msedge|chrome' } | % CommandLine"], capture_output=True, text=True).stdout
def windows():
    return subprocess.run(["powershell", "-NoProfile", "-Command",
        "Get-Process | ? MainWindowTitle | % MainWindowTitle"], capture_output=True, text=True).stdout
def login(): auth.save(auth.Session("not-a-real-token", "CITEST", "CI", "SBI", time.time(), time.time()))
def shot(n):
    from PIL import ImageGrab
    os.makedirs("shots", exist_ok=True); ImageGrab.grab().save(f"shots/{n}.png")


# 1. the released version makes icons: up to 25.9.20 without a login (what RD saw), later ones only while logged in.
# It must stay that version: a newer one in the update list would replace it before we have looked.
ASKS_LOGIN = tuple(map(int, (sys.argv[3] if len(sys.argv) > 3 else "25.9.20").split("."))) > (25, 9, 20)
latest = json.loads((Path(__file__).resolve().parent.parent / "config/manifest-v2.json").read_text("utf-8"))["app"]["version"]
up.ROOT.mkdir(parents=True, exist_ok=True)
(up.ROOT / "auto_update.json").write_text(json.dumps({"version": latest, "tries": 3, "at": time.time()}), "utf-8")
EXE.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(OLD, EXE)
(DESK / "My bank.url").write_text("[InternetShortcut]\r\nURL=https://fi.sbi.bank.in/unifyapp/login/\r\n")
if ASKS_LOGIN:
    server(False); login()
start("--tray")
check("old version: icons, " + ("logged in" if ASKS_LOGIN else "without login (the bug)"),
      wait(lambda: len(icons()) == 2 and kiosk.DIR.exists() and (ASKS_LOGIN or (kiosk.DIR / "open.cmd").exists()), 120), icons())
check("old version: website icon", wait(WEBSITE.exists, 30))
check("still the old version", EXE.read_bytes() == OLD.read_bytes())
if not ok:
    print((up.LOGS / "bc_cloud.log").read_text("utf-8", "replace")[-3000:]); sys.exit(1)
time.sleep(5); shutil.copy2(DESK / "SBI Kiosk.lnk", MINE / "old copy.lnk")

# 2. update while nobody is logged in
kill("BC Cloud.exe"); auth.logout(); server(True)
installguard.unlock(); os.replace(EXE, EXE.with_suffix(".old")); shutil.copy2(NEW, EXE); start("--tray", "--after-update")
check("after the update, not logged in: icons gone", wait(lambda: not icons(), 120), icons())
check("website icon gone", not WEBSITE.exists())
check("BC Cloud's own icon stays", (DESK / "BC Cloud.lnk").exists())
check("the agent's own shortcut stays", (DESK / "My bank.url").exists())
time.sleep(15); browsers(); click(MINE / "old copy.lnk")
check("copy of an old icon: login window comes", wait(lambda: "BC Cloud" in windows(), 60)); time.sleep(3); shot("copy-asks-login")
check("...and the bank page does not open", not kiosk.in_use())

# SBI Kiosk opens only with PeriServices and an RD service (kioskgate.py): before they are there, a click does not open it
m = up.load_manifest(Path("config/manifest-v2.json"))
kill("BC Cloud.exe"); server(False); up.save_my_devices(["mantra-l1rd"], {"Fingerprint device"}); login(); start("--tray")
wait(lambda: len(icons()) == 2, 120); time.sleep(5); browsers(); click(DESK / "SBI Kiosk.lnk")
check("PeriServices and RD service missing: the window says so", wait(lambda: "SBI Kiosk" in windows().splitlines(), 60)); shot("gate")
time.sleep(10); check("...and SBI Kiosk does not open", not kiosk.in_use())
kill("BC Cloud.exe")
for i in ("ch341", "periservices", "mantra-l1rd"):
    r = up.update_package(next(p for p in m.packages if p.id == i)); check(i + " installed", r.ok, r.message)
browsers()

# 3. logged in, our server unreachable
kill("BC Cloud.exe"); server(False); login(); start("--tray")
check("logged in, server down: icons there, website icon not", wait(lambda: len(icons()) == 2, 120) and not WEBSITE.exists(), icons()); time.sleep(5); shot("desktop-logged-in")
shutil.copy2(DESK / "SBI Kiosk.lnk", MINE / "new copy.lnk")
(DESK / "SBI Kiosk.lnk").unlink(); (DESK / "BC Cloud.lnk").unlink()
t = wait(lambda: len(icons()) == 2 and (DESK / "BC Cloud.lnk").exists(), 60); check("deleted icons come back by themselves", t, f"{t} s"); time.sleep(3)
browsers(); click(DESK / "SBI Kiosk.lnk"); t = wait(kiosk.in_use, 60); check("SBI Kiosk opens", t, f"{t} s")
browsers(); click(DESK / "SBI BC Portal.lnk"); t = wait(lambda: "sbibc.csccloud.in" in cmdlines(), 40); check("SBI BC Portal opens", t, f"{t} s")

# 4. BC Cloud was closed: the click starts it
kill("BC Cloud.exe"); browsers(); click(DESK / "SBI Kiosk.lnk"); t = wait(kiosk.in_use, 90)
check("BC Cloud closed: click starts it and SBI Kiosk opens", t and running(), f"{t} s")

# 5. BC Cloud cannot start at all: still opens for a logged-in CSP
kill("BC Cloud.exe"); browsers(); installguard.unlock(); os.replace(EXE, EXE.with_suffix(".away"))
click(DESK / "SBI Kiosk.lnk"); t = wait(kiosk.in_use, 120); check("BC Cloud broken: SBI Kiosk still opens", t, f"{t} s")
kill("BC Cloud.exe"); os.replace(EXE.with_suffix(".away"), EXE); browsers()

# 6. the server refuses this login (blocked ID, other PC, new password)
server(True); start("--tray")
check("login refused by the server: icons gone", wait(lambda: not icons() and auth.load() is None, 120), icons())
time.sleep(5); click(MINE / "new copy.lnk"); time.sleep(20)
check("copy of a new icon after that: bank page does not open", not kiosk.in_use())

# 7. another PC (no BC Cloud there): the copy does nothing
kill("BC Cloud.exe"); browsers()
for t in ("Update check at login", "Check every 10 minutes"):
    subprocess.run(["schtasks", "/Delete", "/F", "/TN", "BC Cloud\\" + t], capture_output=True)
shutil.copy2(up.LOGS / "bc_cloud.log", "bc_cloud.log")
installguard.unlock(); shutil.rmtree(EXE.parent, ignore_errors=True); shutil.rmtree(up.ROOT, ignore_errors=True)
raw = (MINE / "new copy.lnk").read_bytes().replace(b"\0", b"").lower()
check("copy holds no bank address", b"http" not in raw and b"sbi.bank" not in raw)
click(MINE / "new copy.lnk"); time.sleep(20)
check("copy on a PC without BC Cloud: nothing opens", not kiosk.PROFILE.exists() and "sbi" not in cmdlines().lower())
print(open("bc_cloud.log", encoding="utf-8", errors="replace").read()[-5000:])
print("RESULT", "PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
