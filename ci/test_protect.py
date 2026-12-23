"""Real exes on real Windows: the program folder cannot be deleted or renamed even by an administrator, BC Cloud still
updates itself (into and out of the protected state), and the admin's remove tool takes it off.
usage: test_protect.py RELEASED.exe NEW.exe NEW_VERSION NEXT.exe NEXT_VERSION"""
import hashlib, http.server, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import installguard as g, updater as up

OLD, NEW, NEW_V, NEXT, NEXT_V = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]), sys.argv[5]
DIR, EXE = g.INSTALL_DIR, g.INSTALL_DIR / "BC Cloud.exe"
HOSTS = Path(r"C:\Windows\System32\drivers\etc\hosts"); LOG = up.LOGS / "bc_cloud.log"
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


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return ""


def ps(cmd): return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
def kill(): subprocess.run(["taskkill", "/F", "/IM", "BC Cloud.exe", "/T"], capture_output=True); time.sleep(3)
def running(): return "BC Cloud.exe" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout
def acl(): return subprocess.run(["icacls", str(EXE)], capture_output=True, text=True).stdout
def locked(): return "BUILTIN\\Administrators:(I)(RX,WDAC,WO)" in acl()
def offer(exe, version):
    """The update list on this PC (GitHub is blocked in hosts, so BC Cloud uses its saved copy)."""
    m = json.load(open("config/manifest-v2.json", encoding="utf-8"))
    m["app"] = {"version": version, "display": version, "url": f"http://127.0.0.1:8099/{exe.as_posix()}".replace(" ", "%20"), "sha256": sha(exe)}
    m["packages"] = []; up.ROOT.mkdir(parents=True, exist_ok=True); up.CACHED_MANIFEST.write_text(json.dumps(m), "utf-8")


class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8099), Q).serve_forever, daemon=True).start()
HOSTS.write_text(HOSTS.read_text() + "\n127.0.0.1 raw.githubusercontent.com\n")

DIR.mkdir(parents=True, exist_ok=True); shutil.copy2(OLD, EXE); offer(NEW, NEW_V)
subprocess.Popen([str(EXE), "--tray"], close_fds=True)
t = wait(lambda: sha(EXE) == sha(NEW), 150); check("released version updates itself to the protected one", t, f"{t} s")
t = wait(locked, 60); check("program folder is protected", t, acl())
check("Windows itself / antivirus keep full access", "SYSTEM:(I)(F)" in acl())
wait(lambda: not list(DIR.glob("*.old")), 40); check("old copy cleaned up", not list(DIR.glob("*.old")), os.listdir(DIR))
wait(locked, 30); time.sleep(5)

for how, cmd in (("delete the exe", f"Remove-Item -Force '{EXE}'"), ("delete the folder", f"Remove-Item -Recurse -Force '{DIR}'"),
                 ("rename the exe", f"Rename-Item '{EXE}' x.exe"), ("rename the folder", f"Rename-Item '{DIR}' x")):
    r = ps(cmd + " -ErrorAction Stop"); check(f"administrator cannot {how} (running)", r.returncode and sha(EXE) == sha(NEW), r.stderr.strip()[:90])
kill()
for how, cmd in (("delete the exe", f"Remove-Item -Force '{EXE}'"), ("delete the folder", f"Remove-Item -Recurse -Force '{DIR}'"),
                 ("overwrite the exe", f"Copy-Item C:\\Windows\\notepad.exe '{EXE}' -Force")):
    r = ps(cmd + " -ErrorAction Stop"); check(f"administrator cannot {how} (closed)", r.returncode and sha(EXE) == sha(NEW), r.stderr.strip()[:90])

offer(NEXT, NEXT_V); subprocess.Popen([str(EXE), "--tray"], close_fds=True)
t = wait(lambda: sha(EXE) == sha(NEXT), 150); check("protected version updates itself to the next one", t, f"{t} s")
t = wait(lambda: locked() and running() and not list(DIR.glob("*.old")), 60); check("protected again, running, old copy gone", t, os.listdir(DIR))
print(LOG.read_text("utf-8", "replace")[-3500:])

r = subprocess.run(["cmd", "/c", str(Path("tools/Remove BC Cloud.bat").resolve()), "/yes"], capture_output=True, text=True, timeout=120)
tasks = subprocess.run(["schtasks", "/Query"], capture_output=True, text=True).stdout
check("the admin's tool removes it", not DIR.exists() and not up.ROOT.exists() and not running() and "Check every 10 minutes" not in tasks,
      (r.stdout.strip(), "folder", DIR.exists(), "data", [str(p) for p in up.ROOT.rglob("*")][:9], "running", running(), "task", "Check every 10 minutes" in tasks))
print("RESULT", "PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
