"""CI on a throw-away Windows PC: after an update the old copy watches the new BC Cloud and comes back when that one does not work.
   test_update_guard.py EXE"""
import hashlib, os, shutil, subprocess, sys, time
from pathlib import Path

GOOD = Path(sys.argv[1]).resolve()
DIR = Path(os.environ["ProgramFiles"]) / "BC Cloud"
DATA = Path(os.environ["PROGRAMDATA"]) / "BC Cloud"
CUR, OLD, ALIVE, FAILED = DIR / "BC Cloud.exe", DIR / "BC Cloud.old", DATA / "alive.txt", DATA / "update-failed.json"
bad = []
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "-"


def check(name, cond, info=""):
    print(f"RESULT {'PASS' if cond else 'FAIL'} | {name} | {info}", flush=True)
    if not cond:
        bad.append(name)


def running(name):
    return name in subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}"], capture_output=True, text=True).stdout


def clean():
    for n in ("BC Cloud.exe", "BC Cloud.old"):
        subprocess.run(["taskkill", "/F", "/T", "/IM", n], capture_output=True)
    time.sleep(3)
    subprocess.run(["icacls", str(DIR), "/reset", "/T", "/Q"], capture_output=True)
    shutil.rmtree(DIR, ignore_errors=True)
    DIR.mkdir(parents=True, exist_ok=True); DATA.mkdir(parents=True, exist_ok=True)
    ALIVE.unlink(missing_ok=True); FAILED.unlink(missing_ok=True)


def case(name, new):
    """new: what lies in the place of the new BC Cloud.exe (None = an antivirus removed it)."""
    clean()
    shutil.copy2(GOOD, OLD)
    begin = time.time()
    if new:
        shutil.copy2(new, CUR)
        try:
            subprocess.Popen([str(CUR), "--tray", "--after-update"], cwd=str(DIR))
        except OSError as e:
            print("start:", e)
    guard = subprocess.Popen([str(OLD), "--guard-update", str(CUR), "99.0.0", f"{begin:.0f}"], cwd=str(DIR))
    try:
        guard.wait(420)
    except subprocess.TimeoutExpired:
        check(f"{name}: guard ended", False)
    took = round(time.time() - begin)
    t = time.time()
    while time.time() - t < 90 and not (ALIVE.exists() and float(ALIVE.read_text().split()[0]) > begin and running("BC Cloud.exe")):
        time.sleep(1)
    time.sleep(10)
    check(f"{name}: a working BC Cloud runs", sha(CUR) == sha(GOOD) and ALIVE.exists() and running("BC Cloud.exe"), f"guard {took} s")
    if new != GOOD:
        check(f"{name}: told to the app", not FAILED.exists(), "note read by the BC Cloud that came back")
    log = DATA / "logs" / "bc_cloud.log"
    text = log.read_text("utf-8", "replace") if log.exists() else ""
    print("\n".join(x for x in text.splitlines() if "self-update" in x), flush=True)
    check(f"{name}: log", ("99.0.0 works" in text) if new == GOOD else ("Putting the old BC Cloud back" in text))
    if new == GOOD:
        t = time.time()
        while OLD.exists() and time.time() - t < 60:
            time.sleep(1)
        check(f"{name}: old copy deleted afterwards", not OLD.exists())
    if log.exists():
        subprocess.run(["taskkill", "/F", "/T", "/IM", "BC Cloud.exe"], capture_output=True); time.sleep(2)
        log.unlink(missing_ok=True)


junk = Path("junk.exe"); junk.write_bytes(b"not a program" * 1000)
case("good update", GOOD)
case("new file removed", None)
case("new one closes at once", Path(os.environ["WINDIR"]) / "System32" / "whoami.exe")
case("new file broken", junk.resolve())
clean()
sys.exit(1 if bad else 0)
