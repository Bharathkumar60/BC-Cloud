"""Windows CI: a PC without the 32-bit Visual C++ files. The real Morpho L1 RD Service is installed, then the real BC Cloud
window (logged in as an SBI test user, update list from this checkout) must put them there by itself.
usage: test_runtimes.py clean|damaged|works
damaged = Windows lists the runtime but its files are gone
works   = the files are not in Windows either, but the Morpho service runs (it has its own copies): nothing may be installed"""
import ctypes, glob, json, os, subprocess, sys, threading, time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(line_buffering=True)
import updater as up
import svcwatch as sw
import runtimes as rt

MODE = sys.argv[1]
raw = json.loads(Path("config/manifest-v2.json").read_text("utf-8"))
raw.pop("auth_url", None)
raw["app"] = {}
RTS = {r.id: r for r in rt.parse(raw)}
bad = []
u32 = ctypes.windll.user32


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def vc():
    return [a for a in up.list_installed_apps() if "Visual C++" in a.name]


def windows():
    found = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        if u32.IsWindowVisible(h):
            t = ctypes.create_unicode_buffer(200); u32.GetWindowTextW(h, t, 200)
            if t.value and not t.value.startswith("BC Cloud"):
                found.add(t.value)
        return True
    u32.EnumWindows(each, 0)
    return found


def exits(exe):
    """How the 32-bit program ends when started by hand: 0xC0000135 = a DLL is missing, 0xC000007B = wrong kind of DLL."""
    try:
        p = subprocess.run([exe, "-?"], capture_output=True, timeout=15, stdin=subprocess.DEVNULL)
        return hex(p.returncode & 0xFFFFFFFF)
    except subprocess.TimeoutExpired:
        return "runs"
    except OSError as e:
        return str(e)


import logging
LOGGED = []


class Keep(logging.Handler):
    def emit(self, r):
        LOGGED.append(r.getMessage())


up.log.addHandler(Keep())
up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
ctypes.windll.kernel32.SetErrorMode(0x8007)          # no "DLL not found" boxes from this test's own children
print("at first:", [f"{a.name} {a.version}" for a in vc()], {i: rt.present(r) for i, r in RTS.items()})
if MODE == "clean":
    for a in vc():
        if "x86" in a.name.lower() or "2008" in a.name:
            cmd = getattr(a, "quiet_uninstall", "") or a.uninstall
            code = a.msi_product_code
            c = ["msiexec.exe", "/x", code, "/qn", "/norestart"] if code else up.split_command(cmd) + ([] if "/quiet" in cmd else ["/quiet", "/norestart"])
            print("remove", a.name, a.version, subprocess.run(c, capture_output=True).returncode, flush=True)
COPIES = Path(os.environ["TEMP"]) / "own_copies"
if MODE == "works":
    COPIES.mkdir(exist_ok=True)
    for i in ("vc14-x86", "vc10-x86"):
        print("ready", i, rt.present(RTS[i]) or rt.install(RTS[i]))
    for f in ("vcruntime140.dll", "msvcp140.dll", "msvcr100.dll", "msvcp100.dll"):
        (COPIES / f).write_bytes((Path(rt.sys32()) / f).read_bytes())
for f in ("vcruntime140.dll", "msvcp140.dll", "msvcr100.dll", "msvcp100.dll"):
    p = Path(rt.sys32()) / f
    if p.exists():
        print("still there, taken away:", f)
        subprocess.run(["takeown", "/F", str(p)], capture_output=True); subprocess.run(["icacls", str(p), "/grant", "*S-1-5-32-544:F"], capture_output=True)
        try:
            p.unlink()
        except OSError:
            p.rename(p.with_suffix(".gone"))
print("after removing:", [f"{a.name} {a.version}" for a in vc()], {i: rt.present(r) for i, r in RTS.items()})
check("2015-2022 x86 is missing", not rt.present(RTS["vc14-x86"]))
had9 = rt.present(RTS["vc9-x86"])
print("2008 x86 present before:", had9)

m = up.parse_manifest(raw, "online")
l1 = next(p for p in m.packages if p.id == "l1rd")
r = up.update_package(l1); print("L1 RD installed:", r.message, flush=True)
import winreg
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\Idemia_L1RD_Service") as k:
    path = winreg.QueryValueEx(k, "ImagePath")[0]
print("service path:", path)
exe = str(Path(path.split('"')[1] if path.startswith('"') else path[:path.lower().index(".exe") + 4]).with_name("RDServiceL1.exe"))
print("DLLs beside it:", [f.name for f in Path(exe).parent.glob("*140*.dll")])
print("2008 files in Windows:", glob.glob(r"C:\Windows\WinSxS\x86_microsoft.vc90.crt*"))
time.sleep(5)
win = sw.Windows()
svc = "Idemia_L1RD_Service"
print("RDServiceL1.exe:", exe, "| started by hand:", exits(exe), "| service state:", win.state(svc), flush=True)
if MODE == "works":
    subprocess.run(["taskkill", "/F", "/IM", "IdemiaInteractiveL1RDService.exe"], capture_output=True)
    for f in COPIES.iterdir():
        (Path(exe).parent / f.name).write_bytes(f.read_bytes())
    subprocess.run(["sc.exe", "start", svc], capture_output=True)
    end = time.time() + 40
    while win.state(svc) != sw.RUNNING and time.time() < end:
        time.sleep(1)
    check("the Morpho service runs although Windows has no runtime files", win.state(svc) == sw.RUNNING and not rt.present(RTS["vc14-x86"]), win.state(svc))
else:
  broken = exits(exe)
  check("without it the Morpho L1 program cannot start", broken.startswith("0xc0"), broken)

import auth, bc_cloud, lockui
bc_cloud.up.load_manifest = lambda *a, **k: up.parse_manifest(json.loads(json.dumps(raw)), "online")
rt.FIRST_LOOK_S, rt.LOOK_EVERY_S, rt.NOT_WORKING_S = 5, 10, 20
app = bc_cloud.App()
app.first_questions = lambda *a: None
app.lock_url = ''
SESSION = auth.Session("t", "ZZTEST", "Test", "SBI")
up.save_my_devices(["l1rd"], ["Fingerprint device"])
before = windows(); seen = set(); t0 = time.time(); took = {}


last, first = [0], {}


def watch():
    app.session = SESSION                     # there is no login server in this test
    if time.time() - last[0] > 15:
        last[0] = time.time()
        print(f'  {time.time() - t0:.0f}s busy={app.busy} msi={win.msi_running()} page={app.page} took={took}')
    app.withdraw()
    for w in windows() - before - seen:
        seen.add(w)
        first[w] = (round(time.time() - t0, 1), win.state(svc))
    for i, x in RTS.items():
        if i not in took and rt.present(x) and MODE != "works":
            took[i] = round(time.time() - t0)
    if time.time() - t0 > (75 if MODE == "works" else 140) or (MODE != "works" and "vc14-x86" in took and win.state(svc) == sw.RUNNING and time.time() - t0 > max(took.values()) + 40):
        app.quit(); return
    app.after(500, watch)


app.after(500, watch)
app.mainloop()
tries = [l for l in LOGGED if "installing it in the background" in l]
if MODE == "works":
    check("nothing was installed", not tries and not rt.present(RTS["vc14-x86"]) and not rt.present(RTS["vc10-x86"]), tries)
    check("the Morpho service still runs", win.state(svc) == sw.RUNNING, win.state(svc))
    os._exit(1 if bad else 0)
needs = {i: any(rt.cannot_load(n) for n in x.needed_by) for i, x in RTS.items()}
check("BC Cloud installed what the software needed", "vc14-x86" in took and not any(needs.values()), f"seconds: {took}, still refused: {needs}")
check("the Morpho service runs again", win.state(svc) == sw.RUNNING, win.state(svc))
# IDEMIA's service opens its own console window for a moment at every start, also on a healthy PC: shown here, not BC Cloud's
subprocess.run(["sc.exe", "stop", svc], capture_output=True)
subprocess.run(["taskkill", "/F", "/IM", "IdemiaInteractiveL1RDService.exe"], capture_output=True)
subprocess.run(["taskkill", "/F", "/IM", "RDServiceL1.exe"], capture_output=True)
time.sleep(2)
gone, own, t1 = windows(), {}, time.time()
subprocess.run(["sc.exe", "start", svc], capture_output=True)
while time.time() - t1 < 20:
    for w in windows() - gone:
        own.setdefault(w, [round(time.time() - t1, 1)] * 2)[1] = round(time.time() - t1, 1)
    time.sleep(0.05)
print("windows when the healthy service starts without BC Cloud (first, last second seen):", own)
print("windows while BC Cloud worked (second, service state):", first)
check("no window opened, except the ones the service itself opens at its start",
      all((w == exe or w in own) and st in (sw.START_PENDING, sw.RUNNING) for w, (_, st) in first.items()), first)
now = exits(exe)
check("the Morpho L1 program starts now", not now.startswith("0xc0"), now)
print("service state:", win.state(svc), "|", [f"{a.name} {a.version}" for a in vc()])
check("Windows lists the runtime", any(("2015-2022" in a.name or "v14" in a.name) and "x86" in a.name for a in vc()))
check("each installed at most once, only what is there now", len(tries) == len(set(tries)) == len(took) - had9, tries)
sys.stdout.flush()
os._exit(1 if bad else 0)
