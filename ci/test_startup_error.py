"""Real exes on real Windows: "Failed to start embedded python interpreter!" and the errors of an exe swapped while a
second BC Cloud is starting must not come back.
usage: test_startup_error.py cleaner EXE | leftover EXE | update OLD.exe NEW.exe NEW_VERSION [busy]"""
import ctypes, hashlib, http.server, json, os, shutil, subprocess, sys, threading, time
from ctypes import wintypes
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import installguard as g, updater as up

SCENARIO, SRC = sys.argv[1], Path(sys.argv[2]).resolve()
DIR, EXE = g.INSTALL_DIR, g.INSTALL_DIR / "BC Cloud.exe"
TEMP, RUN, LOG = Path(os.environ["TEMP"]), up.ROOT / "run", up.LOGS / "bc_cloud.log"
u = ctypes.windll.user32
CB = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
errors: list[str] = []
ok, stop = True, False


def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name, extra, flush=True); ok &= bool(cond)


def text(h):
    b = ctypes.create_unicode_buffer(600); u.GetWindowTextW(h, b, 600); return b.value


def watch():
    """Notes and closes every error box of a BC Cloud that could not start."""
    def top(h, _):
        title = text(h)
        if u.IsWindowVisible(h) and (title in ("Error", "Warning") or "Unhandled exception" in title):
            parts = []
            u.EnumChildWindows(h, CB(lambda k, _: parts.append(text(k)) or True), 0)
            errors.append(f"[{title}] " + " | ".join(p.strip() for p in parts if p))
            print(time.strftime("%H:%M:%S"), "ERROR BOX", errors[-1][:200], flush=True)
            u.PostMessageW(h, 0x0010, 0, 0)
        return True
    while not stop:
        u.EnumWindows(CB(top), 0); time.sleep(0.3)


def wait(cond, secs):
    t = time.time()
    while time.time() - t < secs:
        if cond():
            return round(time.time() - t, 1) or 0.1
        time.sleep(0.2)
    return 0


def sha(p):
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return ""


def log(): return LOG.read_text("utf-8", "replace") if LOG.exists() else ""
def pids(): return up._other_pids("BC Cloud.exe")
def kill(): subprocess.run(["taskkill", "/F", "/IM", "BC Cloud.exe", "/T"], capture_output=True); time.sleep(3)
def start(*a): return subprocess.Popen([str(EXE), *a], close_fds=True)
def copies(d): return {p.name for p in d.glob("_MEI*")}


threading.Thread(target=watch, daemon=True).start()
DIR.mkdir(parents=True, exist_ok=True); shutil.copy2(SRC, EXE)
if SCENARIO == "cleaner":
    done = False
    def cleaner():                                       # something that empties TEMP all the time
        while not done:
            for d in TEMP.glob("_MEI*"):
                try:
                    (d / "base_library.zip").unlink(missing_ok=True)
                except OSError:
                    pass
    old = copies(TEMP); threading.Thread(target=cleaner, daemon=True).start()
    for n in range(4):
        before = log().count("started in the background"); start("--tray")
        check(f"start {n + 1} works while TEMP is being emptied", wait(lambda: log().count("started in the background") > before, 60))
        check("nothing unpacked in TEMP", copies(TEMP) <= old, copies(TEMP) - old); check("unpacked in its own folder", copies(RUN))
        if n < 3:
            kill()
    done = True
    def acl(): return subprocess.run(["icacls", str(RUN)], capture_output=True, text=True).stdout
    check("only administrators and Windows can write there", wait(lambda: "Users" not in acl() and "Administrators" in acl(), 20), acl().split("\n"))
    kill()
elif SCENARIO == "leftover":
    start("--tray"); wait(lambda: "started in the background" in log(), 60); time.sleep(8); mine = copies(RUN)
    dead = RUN / "_MEIdead"; shutil.copytree(RUN / sorted(mine)[0], dead); hour = time.time() - 3600
    for d in RUN.glob("_MEI*"):
        os.utime(d, (hour, hour))                        # the copy in use looks old too
    files = {m: sum(1 for _ in (RUN / m).rglob("*")) for m in mine}
    import tools
    tools.clear_browser_cookies(); up.clean_run_dir()
    check("leftover copy deleted", not dead.exists())
    check("the running copy is untouched", files == {m: sum(1 for _ in (RUN / m).rglob("*")) for m in mine}, files)
    check("still running", pids()); kill()
    start("--tray"); time.sleep(12); check("starts again", pids()); kill()
else:
    NEW, NEW_V, BUSY = Path(sys.argv[3]).resolve(), sys.argv[4], "busy" in sys.argv
    asked = threading.Event()
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            asked.set(); super().do_GET()
    os.chdir(NEW.parent)
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8099), Q).serve_forever, daemon=True).start()
    hosts = Path(r"C:\Windows\System32\drivers\etc\hosts"); hosts.write_text(hosts.read_text() + "\n127.0.0.1 raw.githubusercontent.com\n")
    m = json.load(open(Path(__file__).resolve().parent.parent / "config/manifest-v2.json", encoding="utf-8"))
    m["app"] = {"version": NEW_V, "display": NEW_V, "url": f"http://127.0.0.1:8099/{NEW.name}", "sha256": sha(NEW)}
    m["packages"] = []; up.ROOT.mkdir(parents=True, exist_ok=True); up.CACHED_MANIFEST.write_text(json.dumps(m), "utf-8")
    start("--tray")
    if BUSY:                                             # the 10-minute check starts just as the update is about to swap
        check("the new version is being downloaded", asked.wait(150))
        for _ in range(4):
            try:
                start("--background")
            except OSError as e:
                print("start refused:", e)
            time.sleep(0.5)
    t = wait(lambda: sha(EXE) == sha(NEW), 150); check("updated itself", t, f"{t} s")
    check("new version runs", wait(lambda: log().rstrip().count("started in the background") > 1, 60)); time.sleep(15)
    check("still running", pids())
    if not NEW_V.startswith("25.9.2"):
        check("new version unpacks in its own folder", copies(RUN))
    wait(lambda: not list(DIR.glob("*.old")), 150)       # the old copy watches the new one for a while, then it goes
    check("no files left behind", not list(DIR.glob("*.old")) and not list(DIR.glob("*.update")), os.listdir(DIR))
    if BUSY:
        check("the swap waited for the other start", "waited" in log())
    print(log()[-1200:]); kill()
stop = True; time.sleep(1)
check("no error box", not errors, errors[:5])
print("RESULT", "PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
