"""Real exe on real Windows: what makes BC Cloud say "Failed to start embedded python interpreter!"?
usage: test_startup_error.py BCCloud.exe SCENARIO     (missing | cleaner | update)"""
import ctypes, json, os, subprocess, sys, threading, time
from ctypes import wintypes
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

EXE, SCENARIO = Path(sys.argv[1]).resolve(), sys.argv[2]
TEMP = Path(os.environ["TEMP"])
u = ctypes.windll.user32
CB = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
seen: list[str] = []


def text(h):
    b = ctypes.create_unicode_buffer(600); u.GetWindowTextW(h, b, 600); return b.value


def dialogs():
    """Text of every message box on screen; each one is noted once and closed."""
    def top(h, _):
        c = ctypes.create_unicode_buffer(40); u.GetClassNameW(h, c, 40)
        if c.value == "#32770" and u.IsWindowVisible(h):
            parts = []
            u.EnumChildWindows(h, CB(lambda k, _: parts.append(text(k)) or True), 0)
            seen.append(f"[{text(h)}] " + " | ".join(p for p in parts if p))
            print(time.strftime("%H:%M:%S"), "DIALOG", seen[-1], flush=True)
            u.PostMessageW(h, 0x0010, 0, 0)
        return True
    u.EnumWindows(CB(top), 0)


stop = False
def watch():
    while not stop:
        dialogs(); time.sleep(0.4)
threading.Thread(target=watch, daemon=True).start()


def meis(): return {p for p in TEMP.glob("_MEI*")}
def kill(): subprocess.run(["taskkill", "/F", "/IM", "BC Cloud.exe", "/T"], capture_output=True); time.sleep(3)
def start(*a): return subprocess.Popen([str(EXE), *a], close_fds=True)


print("exe", EXE, EXE.stat().st_size, "TEMP", TEMP)
if SCENARIO == "missing":                      # base_library.zip vanishes while BC Cloud is starting
    for n in range(4):
        before = meis(); start("--tray"); hit = False; t = time.time()
        while time.time() - t < 40 and not hit:
            for d in meis() - before:
                f = d / "base_library.zip"
                if f.exists():
                    try:
                        f.unlink(); hit = True
                    except OSError:
                        pass
        time.sleep(6); print("try", n, "deleted:", hit, "dialogs so far:", len(seen)); kill()
elif SCENARIO == "cleaner":                    # BC Cloud's own "clear cookies" while another BC Cloud is starting
    import tools
    for n in range(12):
        start("--background"); time.sleep(0.4 + n * 0.25)
        print("try", n, tools.clear_browser_cookies()[1].splitlines()[-1]); time.sleep(6); kill()
    print("a running BC Cloud, then the cleaner:")
    before = meis(); start("--tray"); time.sleep(20)
    for d in meis() - before:
        a = sum(1 for p in d.rglob("*") if p.is_file()); z = (d / "base_library.zip").exists()
        tools.clear_browser_cookies()
        print(d.name, "files", a, "->", sum(1 for p in d.rglob("*") if p.is_file()), "base_library", z, "->", (d / "base_library.zip").exists())
    kill()
else:                                          # self-update, with the 10-minute check starting at any moment
    t = time.time(); start("--tray")
    log = Path(os.environ["PROGRAMDATA"]) / "BC Cloud/logs/bc_cloud.log"; done = 0
    while time.time() - t < 240 and (not done or time.time() - done < 45):
        try:
            start("--background")
        except OSError as e:
            print("start refused:", e)
        time.sleep(1.5)
        if not done and log.exists() and "self-update:" in log.read_text("utf-8", "replace"):
            done = time.time(); print("updated after", round(done - t), "s")
    print(log.read_text("utf-8", "replace")[-1500:] if log.exists() else "no log"); kill()
stop = True
print("RESULT", SCENARIO, json.dumps(sorted(set(seen))), "count", len(seen))
