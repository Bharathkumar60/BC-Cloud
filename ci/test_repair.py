"""CI on a throw-away Windows PC, real Edge and real bank software. Publishes nothing.
  cookies   SBI Kiosk opens without the cookies of the last time; PeriServices is restarted
  cutoff    an installation is killed in the middle; the next BC Cloud finishes it by itself; damaged software is found
  app       the BC Cloud window itself goes on with a cut-off installation
  exe EXE   four clicks = one BC Cloud; a stuck one is replaced"""
import ctypes, http.server, json, os, subprocess, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import installhelp, kiosk, repair, svcwatch as sw, updater as up
import desklinks

bad = []


def check(name, cond, info=""):
    print(f"RESULT {'PASS' if cond else 'FAIL'} | {name} | {info}", flush=True)
    if not cond:
        bad.append(name)


def wait(cond, secs, step=0.3):
    t = time.time()
    while time.time() - t < secs:
        if cond():
            return round(time.time() - t, 1) or 0.1
        time.sleep(step)
    return 0


up.setup_logging()
RAW = json.loads((ROOT / "config/manifest-v2.json").read_text("utf-8"))
RAW["kiosk_window"].update(restart_l1=True, restart_peri=True)      # switched off in the live list, tested all the same
M = up.parse_manifest(RAW, "online")
up.apply_bank(M, "sbi")
PK = {p.id: p for p in M.packages}


def pid_of(service):
    out = subprocess.run(["sc", "queryex", service], capture_output=True, text=True).stdout
    return next((int(x.split(":")[1]) for x in out.splitlines() if "PID" in x), 0)


def ports(pid):
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    return sorted({x.split()[1].rsplit(":", 1)[1] for x in out.splitlines() if x.split()[-1:] == [str(pid)] and "LISTENING" in x})


def cookies():
    got = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                got.append(self.headers.get("Cookie", ""))
            b = b"<html><title>t</title><script>localStorage.x=(localStorage.x||'')+'x';fetch('/ls?'+localStorage.x)</script>bank</html>"
            if self.path.startswith("/ls"):
                ls.append(self.path)
            self.send_response(200)
            self.send_header("Set-Cookie", "session=secret; Max-Age=999999")
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b)

        def log_message(self, *a):
            pass
    ls = []
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 11155), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg = dict(kiosk.settings(M, "X"), url="http://127.0.0.1:11155/")
    kiosk.start_proxy(lambda: cfg)
    desklinks._prepare(); kiosk.prepare()
    exe = kiosk.browser(); tmp = desklinks.LINKS / "t.lnk"
    desklinks._make_lnk(tmp, str(exe), kiosk.arg_line(cfg), up.ROOT / "x.ico", "SBI Kiosk", str(exe.parent))
    os.replace(tmp, desklinks.LINKS / "sbikiosk.dat")

    r = up.update_package(PK["periservices"])
    check("PeriServices installed", r.ok, r.message)
    win = sw.Windows()
    wait(lambda: win.state(kiosk.PERI) == sw.RUNNING, 60)
    time.sleep(10)
    print("PeriServices ports before:", ports(pid_of(kiosk.PERI)), flush=True)
    before = pid_of(kiosk.PERI)
    t = time.time()
    check("PeriServices restarts", kiosk.restart_peri(win) and pid_of(kiosk.PERI) not in (0, before), f"{time.time() - t:.1f} s")
    s = wait(lambda: ports(pid_of(kiosk.PERI)), 40)
    print("ports", ports(pid_of(kiosk.PERI)), f"{s} s after it was running", flush=True)

    def close():
        subprocess.run(["taskkill", "/IM", exe.name], capture_output=True)            # like the X: a normal close
        s = wait(lambda: not kiosk.in_use(), 15)
        if not s:
            subprocess.run(["taskkill", "/F", "/T", "/IM", exe.name], capture_output=True)
            wait(lambda: not kiosk.in_use(), 10)
        print("  closed", "normally" if s else "by force", flush=True)
    for n in range(1, 5):
        before, k = pid_of(kiosk.PERI), len(got)
        t = time.time()
        desklinks.open_key("sbikiosk", cfg)
        s = wait(lambda: len(got) > k, 60)
        check(f"opening {n}: no cookie of the last time", s and got[-1] == "", f"cookie {got[k:]!r}, page after {time.time() - t:.1f} s")
        check(f"opening {n}: PeriServices restarted and running", pid_of(kiosk.PERI) not in (0, before) and win.state(kiosk.PERI) == sw.RUNNING)
        time.sleep(6)
        check(f"opening {n}: nothing in local storage", ls and ls[-1] == "/ls?x", ls[-1:])
        if n == 4:
            break
        if n == 3:
            time.sleep(30)
        close()
    before, k = pid_of(kiosk.PERI), len(got)
    desklinks.open_key("sbikiosk", cfg)
    wait(lambda: len(got) > k, 40)
    check("window still open: nothing restarted, same login", pid_of(kiosk.PERI) == before and got[-1:] == ["session=secret"], got[k:])
    close()
    kiosk._launched = -999
    kiosk.clean()
    subprocess.Popen([str(exe), "--headless=new", "--remote-debugging-port=9444", f"--user-data-dir={kiosk.PROFILE}", "http://127.0.0.1:11155/ghost"])
    check("a browser without a window holds the profile", wait(kiosk.in_use, 30))
    time.sleep(6)
    k = len(got)
    desklinks.open_key("sbikiosk", cfg)
    wait(lambda: len(got) > k, 60)
    check("it is ended, the window opens clean", got[k:] == [""], got[k:])
    close()
    slow = 0
    for n in range(40):                                              # closed and opened again at once
        k, t = len(got), time.time()
        desklinks.open_key("sbikiosk", cfg)
        s = wait(lambda: len(got) > k, 40)
        slow += s > 9
        check(f"quick {n + 1}: it opens, without cookies", s and got[k] == "", f"{got[k:]} after {time.time() - t:.1f} s")
        time.sleep(1 + n % 4)
        close()
    print("opened only on the second launch:", slow, flush=True)


CHILD = """
import sys, time; sys.path.insert(0, {root!r})
import test_repair as t, installhelp, repair
p = t.PK[{pid!r}]
repair.begin([p], ())
o = installhelp.install(p, lambda s: print('SAYS', s, flush=True), reinstall={again}, changing=lambda: repair.changing(p.id))
repair.finished(p.id, o.reason)
"""


def child(pid, again):
    return subprocess.Popen([sys.executable, "-X", "utf8", "-c", CHILD.format(root=str(ROOT / "ci"), pid=pid, again=again)], cwd=ROOT)


def go_on():
    """What the next BC Cloud does."""
    up._DRIVER_CACHE["t"] = 0.0
    waited = repair.settle(lambda s: print("  ", s, flush=True))
    st = {p.id: up.package_status(p) for p in M.packages}
    todo, fresh, _ = repair.plan(M.packages, st)
    print("  plan:", [p.id for p in todo], fresh, "waited:", waited, {p.id: st[p.id].state for p in todo}, flush=True)
    out = []
    for p in todo:
        repair.begin([p], fresh)
        o = installhelp.install(p, lambda s: None, reinstall=p.id in fresh, changing=lambda: repair.changing(p.id))
        repair.finished(p.id, o.reason)
        out.append((p.id, o.result.ok, o.result.message, o.detail))
    return out, fresh


def cutoff():
    win = sw.Windows()
    for pid, after, again in (("periservices", 1, False), ("periservices", 5, True), ("periservices", 14, True), ("periservices", 20, True),
                              ("ch341", 0.1, False), ("l1rd", 4, False)):
        c = child(pid, again)
        s = wait(lambda: repair.left().get(pid, {}).get("phase") == "changing", 240, 0.05)
        time.sleep(after)
        c.kill()                                                    # as a power cut or Task Manager
        c.wait()
        check(f"{pid}: killed in the middle, it is remembered", s and pid in repair.left(), repair.left())
        out, fresh = go_on()
        now = up.package_status(PK[pid])
        ok = now.state == "Up to date" and (not out or out[0][1])
        check(f"{pid} cut {after} s in: complete afterwards", ok, f"{out} {now.state}")
        check(f"{pid}: list is empty", repair.left() == {})
        if pid == "l1rd":
            check("Morpho was not wiped", not fresh)
        if pid == "periservices":
            check("its service runs", wait(lambda: win.state(kiosk.PERI) == sw.RUNNING, 60))
    st = {p.id: up.package_status(p) for p in M.packages}
    names = {"PinpadService", "Idemia_L1RD_Service"}
    print("gone?", {n: win.gone(n) for n in names | {"NoSuchService", "Spooler", "MSO_SpUsb_Service"}}, flush=True)
    check("healthy software is not called damaged", repair.damaged(M, st, {"l1rd"}, win) == [], repair.damaged(M, st, {"l1rd"}, win))
    subprocess.run(["sc", "stop", "PinpadService"], capture_output=True)
    time.sleep(5)
    check("a stopped service is not damage", not win.gone("PinpadService"))
    subprocess.run(["sc", "delete", "PinpadService"], capture_output=True)
    time.sleep(3)
    check("one look is not enough", repair.look(M, st, {"l1rd"}, win) == [])
    found = repair.look(M, st, {"l1rd"}, win)
    check("a service that is gone is found", found == ["periservices"], found)
    o = installhelp.install(PK["periservices"], reinstall=True)
    check("and put right", o.result.ok and wait(lambda: win.state("PinpadService") == sw.RUNNING, 60), o.result.message)


def app():
    os.environ.setdefault("X", "1")
    up.load_manifest = lambda *a, **k: up.parse_manifest(json.loads(json.dumps(RAW)), "online")
    up.app_update_available = lambda m: False
    import auth, bc_cloud
    auth.fetch_messages = lambda url: None
    auth.flush_events = lambda *a, **k: None
    bc_cloud.App.ask_rating = lambda self: None
    bc_cloud.App._check_login = lambda self, m: None
    bc_cloud.App.first_questions = lambda self: None
    up.save_my_devices([], {"Fingerprint device"})
    repair.begin([PK["ch341"]], ())
    repair.changing("ch341")
    a = bc_cloud.App(hidden=True)
    a.lock_url = ""
    if a.overlay:
        a.overlay.destroy()
        a.overlay = None

    def finish():
        t = time.time()
        shot = False
        while time.time() - t < 240:
            a.update()
            if a.install_win and a.install_win.winfo_exists() and not shot and time.time() - t > 6:
                shot = True
            if shot and not a.busy and not repair.left():
                break
            time.sleep(0.05)
        check("BC Cloud went on by itself", up.package_status(PK["ch341"]).state == "Up to date" and repair.left() == {}, repair.left())
        check("the window came out of the clock icon", not a.hidden)
        log = (up.LOGS / "bc_cloud.log").read_text("utf-8", "replace")
        check("installed fresh", "putting right: ch341 (fresh)" in log)
        end()
    a.after(500, finish)
    a.mainloop()


def exe():
    src, dst = Path(sys.argv[2]).resolve(), up.installguard.INSTALL_DIR / "BC Cloud.exe"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())
    alive = up.ROOT / "alive.txt"
    count = lambda: len(up._other_pids("BC Cloud.exe"))              # one BC Cloud = its starter and itself
    for _ in range(4):
        subprocess.Popen([str(dst)])
    wait(alive.exists, 90)
    s = wait(lambda: count() == 2, 90)
    time.sleep(15)
    check("four clicks at once: one BC Cloud", s and count() == 2, f"{count()} processes")
    first = int(alive.read_text().split()[1])
    subprocess.Popen([str(dst)])
    time.sleep(25)
    check("a click while it works: the same one stays", count() == 2 and int(alive.read_text().split()[1]) == first)
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x1FFFFF, False, first)
    ctypes.windll.ntdll.NtSuspendProcess(ctypes.c_void_p(h))         # stuck
    subprocess.Popen([str(dst)])
    time.sleep(30)
    check("stuck for a moment only: left alone", first in up._other_pids("BC Cloud.exe"))
    alive.write_text(f"{time.time() - 200:.0f} {first}")
    subprocess.Popen([str(dst)])
    s = wait(lambda: int((alive.read_text().split() or [0, first])[-1]) != first and count() == 2, 90)
    check("stuck: a click ends it and opens a new one", s and first not in up._other_pids("BC Cloud.exe"), f"after {s} s, {count()} processes")
    subprocess.run(["taskkill", "/F", "/T", "/IM", "BC Cloud.exe"], capture_output=True)


def end():
    print((up.LOGS / "bc_cloud.log").read_text("utf-8", "replace")[-9000:])
    print("FAILED: " + ", ".join(bad) if bad else "ALL OK", flush=True)
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    try:
        {"cookies": cookies, "cutoff": cutoff, "app": app, "exe": exe}[sys.argv[1]]()
    except Exception:
        import traceback
        traceback.print_exc()
        bad.append("error")
    end()
