"""CI on Windows, the real window: one size without maximise; "Install now" of the admin page puts a missing program on this PC
with nobody pressing anything and only a note in the corner; it waits while SBI Kiosk is open; the question before SBI Kiosk
opens comes only when something is not ready. The program is a small stand-in, made here. Pictures in screens/."""
import ctypes
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()

import json  # noqa: E402
import updater as up  # noqa: E402
RAW = json.loads((ROOT / "config/manifest-v2.json").read_text("utf-8"))
up.load_manifest = lambda *a, **k: up.parse_manifest(json.loads(json.dumps(RAW)), "online")
up.app_update_available = lambda m: False
import auth  # noqa: E402
auth.fetch_messages = lambda url: None
auth.flush_events = lambda *a, **k: None
events = []
auth.queue_event = lambda kind, item="", version="", ok=True, detail="", rating=0: events.append((kind, item, version, detail))
import installhelp  # noqa: E402
import kiosk  # noqa: E402
import kioskask  # noqa: E402
import remoteinstall  # noqa: E402
import svcwatch as sw  # noqa: E402
from PIL import ImageGrab  # noqa: E402
import bc_cloud  # noqa: E402

sw.Watcher.tick = lambda self: []
bc_cloud.App.ask_rating = lambda self: None
bc_cloud.App._check_login = lambda self, m: None
OUT = Path("screens")
OUT.mkdir(exist_ok=True)
failed, gone = [], {"periservices"}


def status(p, apps=None):                     # everything is there but what is in `gone`
    v = "" if p.id in gone else p.version or "1"
    return up.Status(p, v, "Not installed" if p.id in gone else "Up to date")


def install(p, report, progress, reinstall=False, changing=lambda: None):
    report("Downloading")
    for i in range(1, 11):
        progress(i * 1e6, 1e7)
        time.sleep(0.3)
    changing()
    gone.discard(p.id)
    return installhelp.Outcome(up.Result(True, "Installed"))


up.package_status, installhelp.install = status, install
installhelp.restart_pending, installhelp.missing_devices = lambda: False, lambda pkgs: []
bc_cloud.repair.look = lambda *a: []
remoteinstall.repair.damaged = lambda *a: []
remoteinstall.idle_seconds = lambda: remoteinstall.IDLE_S                 # nobody has touched this PC (the wait itself: tests/test_remoteinstall.py)
up.save_my_devices({"l1rd", "morphoagent"})
app = bc_cloud.App()
app.lock_url = ""


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text, flush=True)
    if not ok:
        failed.append(text)


def pump(cond, seconds):
    t = time.time()
    while time.time() - t < seconds:
        app.update()
        if cond():
            return True
        time.sleep(0.03)
    return False


def shot(name, w=None):
    pump(lambda: False, 0.5)
    w = w or app
    x, y = w.winfo_rootx(), w.winfo_rooty()
    box = (x - 8, y - 32, x + w.winfo_width() + 8, y + w.winfo_height() + 8)
    ImageGrab.grab(bbox=tuple(max(0, v) for v in box)).save(OUT / f"{name}.png")


def styles(w):
    h = ctypes.windll.user32.GetParent(w.winfo_id())
    return ctypes.windll.user32.GetWindowLongW(h, -16)


def run():
    app.set_language("te")
    pump(lambda: app.manifest and not app.busy, 60)
    # ---- the window
    size = lambda: (app.winfo_width(), app.winfo_height())  # noqa: E731
    app.show_login("")
    pump(lambda: False, 0.5)
    check(not styles(app) & 0x50000, "the login window cannot be maximised or resized")
    app._on_auth(auth.Session("t", "BC10001", "Ravi Kumar", "SBI"), "")
    if app.notice:
        app.notice.yes.invoke()
    pump(lambda: False, 1)
    full = size()
    check(full[0] == 960 and not styles(app) & 0x50000, f"after the login: {full}, no maximise, no resize")
    app.hide_to_tray()
    pump(lambda: False, 0.5)
    app.show_window()
    pump(lambda: False, 1.5)
    check(size() == full and not styles(app) & 0x50000, "the same after it was closed to the clock and opened")
    shot("1-window")
    for t in list(app.winfo_children()):
        if t.winfo_class() == "Toplevel":
            t.destroy()
    # ---- install now
    app.check_now()
    pump(lambda: not app.busy, 30)
    app.remote.look()
    check(auth.needs_report.startswith("periservices~m~~"), f"it tells what is missing: {auth.needs_report}")
    app.hide_to_tray()
    is_open = [True]
    kiosk.in_use = lambda: is_open[0]
    auth.install_request = "1798640000000"
    app.remote.tick()
    check(not app.busy and events[-1][:3] == ("remote", "1798640000000", "waiting"), f"it waits while SBI Kiosk is open: {events[-1]}")
    is_open[0] = False
    front = ctypes.windll.user32.GetForegroundWindow()
    app.remote.tick()
    check(app.busy, "SBI Kiosk is closed: it starts by itself")
    pump(lambda: False, 1.5)
    n = app.remote.note.win
    check(bool(n and n.winfo_ismapped()) and not app.winfo_viewable(), "a note in the corner, the window of BC Cloud stays closed")
    check(ctypes.windll.user32.GetForegroundWindow() == front, "the note did not take the keyboard")
    shot("2-note", n)
    check(n.winfo_rootx() + n.winfo_width() <= app.winfo_screenwidth() and n.winfo_rooty() + n.winfo_height() <= app.winfo_screenheight(), "the note is on the screen")
    check(pump(lambda: not app.remote.running, 30), "it ended")
    shot("3-note-done", app.remote.note.win)
    check([e[2] for e in events if e[0] == "remote"] == ["waiting", "installing", "done"], f"the admin was told: {events}")
    check(any(e[0] == "install" and e[1].endswith("PeriServices") for e in events), "it is in the reports as an installation")
    pump(lambda: not app.busy, 30)
    app.remote.look()
    check(auth.needs_report == "", "nothing is needed any more")
    app.remote.note.close()
    # ---- the question
    class Win:
        s = sw.RUNNING
        def state(self, name): return self.s
    app.ask_kiosk.win = Win()
    morpho, restarts = ["READY"], []
    kioskask.rdstate.state = lambda t=8: morpho[0]

    def restart(cfg):
        time.sleep(1.5)
        restarts.append(cfg)
    kiosk.restart_services = restart
    press = app.ask_kiosk._press
    app.ask_kiosk._press = lambda what: (up.log.info("pressed: %s", what), press(what))
    kioskask.READY_S, kioskask.TICKS_S = 10, 2
    app.show_window()

    def go(**cfg):
        done = threading.Event()
        threading.Thread(target=lambda: (app.ask_kiosk.before([])({"ask_restart": True, **cfg}), done.set()), daemon=True).start()
        return done
    box = lambda: app.ask_kiosk.box  # noqa: E731
    button = lambda i: box().winfo_children()[-1].winfo_children()[i].invoke()  # noqa: E731
    d = go()
    check(pump(d.is_set, 5) and not box() and not restarts, "all is ready: no question, no restart")
    d = go(ask_always=True)
    check(pump(box, 5), "asked at every opening: the question comes although all is ready")
    shot("3-ask-all-ready", box())
    button(1)
    check(pump(d.is_set, 5) and not restarts, "Close: it opens at once, nothing is restarted")
    pump(lambda: not box(), 3)
    for n in range(int(os.environ.get("TIMES", "1"))):
        morpho[0] = "NOTREADY"
        d = go()
        check(pump(box, 5), "Morpho is not ready: the question comes")
        shot("4-ask", box())
        button(1)
        check(pump(d.is_set, 5) and len(restarts) == n, "Close: it opens at once, nothing is restarted")
        pump(lambda: not box(), 3)
        d = go()
        pump(box, 5)
        button(0)
        check(pump(lambda: box() and app.ask_kiosk.drawn[0] == "wait", 5), "Restart: it says that it restarts")
        shot("5-restarting", box())
        pump(lambda: len(restarts) > n, 5)
        morpho[0] = "READY"
        check(pump(lambda: box() and all(app.ask_kiosk.drawn[1].values()), 5), "each that is back has a tick")
        shot("6-ticks", box())
        check(pump(d.is_set, 8) and len(restarts) == n + 1, "SBI Kiosk opens by itself")
        pump(lambda: False, 0.5)
        check(not box(), "the question is gone")


def main():
    code = 1
    try:
        run()
        code = 1 if failed else 0
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    if code:
        print("LOG " + "\nLOG ".join(app.log_path.read_text("utf-8", "replace").splitlines()[-40:]))
    print("EASY APP", "OK" if not code else f"FAILED {failed}")
    sys.stdout.flush()
    os._exit(code)


app.after(1500, main)
app.after(400000, lambda: (print("TIMEOUT"), os._exit(1)))
app.mainloop()
