"""Windows CI: the real BC Cloud window with the real Morpho L1 RD service and MorphoAgent (no fingerprint device).
1. Windows Terminal is the default terminal: the black windows stay open. BC Cloud must clear them, both programs go on,
   and they stay away when the services start again.
2. After the update the RD service is restarted one time, when nobody works; never again. The button Fix fingerprint restarts a frozen one.
3. A PC without these problems is not touched."""
import ctypes, json, os, subprocess, sys, time, winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(line_buffering=True)
import logging
import updater as up
import consoles, known, morphocert, rdstate, runtimes as rt, svcwatch as sw

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
raw = json.loads(Path("config/manifest-v2.json").read_text("utf-8")); raw.pop("auth_url", None); raw["known_problems"] = {"black-windows": {"on": True}}; raw["app"] = {}
bad = []


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more)
    if not ok: bad.append(what)


def pids():
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    return {n: [l.split('","')[1] for l in out.splitlines() if l.startswith(f'"{n}"')] for n in ("RDServiceL1.exe", "MorphoAgent.exe")}


def terminal(pair):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, consoles.KEY) as k:
        for n, v in zip(consoles.VALUES, pair): winreg.SetValueEx(k, n, 0, winreg.REG_SZ, v)


def setting():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, consoles.KEY) as k: return tuple(winreg.QueryValueEx(k, v)[0] for v in consoles.VALUES)
    except OSError: return None


def services_again():
    for s in ("Idemia_L1RD_Service", "MORPHO_Agent_Service"): subprocess.run(["sc.exe", "stop", s], capture_output=True)
    time.sleep(6)
    for n in pids(): subprocess.run(["taskkill", "/F", "/IM", n], capture_output=True)
    time.sleep(2)
    for s in ("Idemia_L1RD_Service", "MORPHO_Agent_Service"): subprocess.run(["sc.exe", "start", s], capture_output=True)


def freeze():
    k, n = ctypes.windll.kernel32, ctypes.windll.ntdll
    k.OpenProcess.restype = ctypes.c_void_p
    for p in pids()["RDServiceL1.exe"]: n.NtSuspendProcess(ctypes.c_void_p(k.OpenProcess(0x0800, False, int(p))))


WT = ("{2EACA947-7F5F-4CFA-BA87-8F7FBEEFBE69}", "{E12CFF52-A866-4C77-9A90-F570A7AA2C6B}")
for r in rt.parse(raw): print("runtime", r.id, rt.present(r) or rt.install(r))
m = up.parse_manifest(raw, "online")
for i in ("l1rd", "morphoagent"): print(i, up.update_package(next(p for p in m.packages if p.id == i)).message)

import auth, bc_cloud
bc_cloud.up.load_manifest = lambda *a, **k: up.parse_manifest(json.loads(json.dumps(raw)), "online")
up.save_my_devices(["l1rd", "morphoagent"], ["Fingerprint device"])
known.ONCE_FILE.unlink(missing_ok=True); idle = [0.0]; known._idle = lambda: idle[0]; known.once.__defaults__ = (known._idle, time.sleep)
app = bc_cloud.App(); app.first_questions = lambda *a: None; app.lock_url = ""
events = []; auth.queue_event = lambda *a, **k: events.append(a)
S = auth.Session("t", "ZZTEST", "Test", "SBI")


def pump(secs, until=lambda: False):
    end = time.time() + secs
    while time.time() < end and not until():
        app.session = S; app.update(); app.withdraw(); time.sleep(0.05)


# ---- 3 first: a healthy PC
terminal((consoles.CLASSIC,) * 2); services_again(); pump(60)
before = pids(); value = setting(); events.clear(); pump(60)
check("a healthy PC is not touched", pids() == before and setting() == value and not [e for e in events if e[0] == "repair"], (before, events))
check("the RD service answers", rdstate.state() in ("READY", "NOTREADY"), (rdstate.state(), rdstate._known))
check("the signed-in user was found", consoles.user_sid().startswith("S-1-5-21-"), consoles.user_sid()[:9])

# ---- 1 the black windows
terminal(WT); known.KEEPER.free = lambda: False; services_again(); pump(20)
check("the test shows both black windows", len(consoles.visible()) == 2, consoles.visible())
before = pids(); known.KEEPER.free = lambda: not app.busy; t = time.time()
pump(60, lambda: not consoles.visible()); took = time.time() - t
pump(5)
check("BC Cloud cleared them", not consoles.visible() and consoles.classic(), f"{took:.0f} s")
check("both programs went on without a restart", pids() == before and all(before.values()), (before, pids()))
check("the RD service still answers", rdstate.state() != "", rdstate.state())
services_again(); pump(20)
check("they stay away when the services start again", not consoles.visible() and all(pids().values()), consoles.visible())
check("one line for the admin", [e[1:4] for e in events if e[0] == "repair"] == [("Black Morpho windows", "", True)], events)

# ---- 2 one restart after the update
before = pids(); pump(40)
check("somebody works at the PC: not restarted", pids() == before and not known.ONCE_FILE.exists(), pids())
morphocert.FILES[0].write_bytes(b"old" * 60)
(up.LOGS / "bc_cloud.log").parent.mkdir(parents=True, exist_ok=True); open(up.LOGS / "bc_cloud.log", "a").write("self-update: 25.9.46 -> x\n")
idle[0] = 100.0; t = time.time()
pump(150, lambda: known.ONCE_FILE.exists() and not morphocert.working.is_set() and pids()["RDServiceL1.exe"] not in ([], before["RDServiceL1.exe"]) and rdstate.state(3) != "")
check("quiet: restarted, MorphoAgent goes on", pids()["RDServiceL1.exe"] != before["RDServiceL1.exe"] and pids()["MorphoAgent.exe"] == before["MorphoAgent.exe"] and rdstate.state() != "", f"{time.time() - t:.0f} s, {before} -> {pids()}")
kept = [f for f in morphocert.BACKUP.glob("certdata-*") if f.read_bytes() == b"old" * 60]
check("this PC had 25.9.46: its certdata is in the backup folder", len(kept) == 1 and (not morphocert.FILES[0].exists() or morphocert.FILES[0].read_bytes() != b"old" * 60), kept)
before = pids(); pump(60)
check("never a second time", pids() == before, (before, pids()))
known.KEEPER.free = lambda: False; freeze(); t = time.time()
what = known.finger_help()
check("Fix fingerprint restarts it too, and says that no device is there", what[0] == "cable" and rdstate.state() != "", f"{time.time() - t:.0f} s {what}")
print("RESULT", "FAIL" if bad else "PASS", "| all |", bad); sys.stdout.flush(); os._exit(1 if bad else 0)
