"""CI on Windows, the real window: the first page says what is wrong and its buttons do the right thing, the Quick Links open
their page, the four repairs and the B at the lower right work. Nothing is installed and no server is asked. Pictures in screens/."""
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()

import updater as up  # noqa: E402
up.load_manifest = lambda *a, **k: up.parse_manifest(json.loads((ROOT / "config/manifest-v2.json").read_text("utf-8")), "online")
up.app_update_available = lambda m: False
gone, off, rd, peri = {"mantra-l1rd", "mantra-iris", "ingenico-move2500"}, set(), ["READY"], ["Running"]


def status(p, apps=None):
    v = "" if p.id in gone or not p.url else p.version or "1"
    return up.Status(p, v, "Up to date" if v else "Not installed")


up.package_status, up.list_installed_apps = status, lambda: []
import auth  # noqa: E402
auth.fetch_messages = lambda url: None
auth.flush_events = lambda *a, **k: None
import checks  # noqa: E402
import devices  # noqa: E402
import kiosk  # noqa: E402
import rdstate  # noqa: E402
import tools  # noqa: E402
asked = []
devices.look = lambda ids, *a: {d: d not in off for d in devices.NAMES if d in {devices.OF.get(i) for i in ids} - devices.OFF}
rdstate.state = lambda timeout=8: asked.append(1) or rd[0]
tools.service_state = lambda key: [("PinpadService", peri[0])] if key == "periservices" else [("Idemia_L1RD_Service", "Running")]
checks.internet = lambda: [checks._row("Internet", "ok", "Connected"), checks._row("Date and time", "ok", "Correct")]
import bc_cloud  # noqa: E402
import svcwatch  # noqa: E402
from PIL import ImageGrab  # noqa: E402

svcwatch.Watcher.tick = lambda self: []
bc_cloud.App.ask_rating = lambda self: None
bc_cloud.App._check_login = lambda self, m: None
bc_cloud.repair.look = lambda *a: []
OUT = Path("screens")
OUT.mkdir(exist_ok=True)
failed = []
app = bc_cloud.App()
app.lock_url, app._asked_devices, app._later = "", True, True
up.save_my_devices({"l1rd", "morphoagent", "tvs-speed40plus"})


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text, flush=True)
    if not ok:
        failed.append(text)


def pump(seconds, cond=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not cond():
        app.update()
        time.sleep(0.02)
    return cond()


def shot(name):
    pump(0.5)
    app.lift()
    x, y = app.winfo_rootx(), app.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + app.winfo_width(), y + app.winfo_height())).save(OUT / f"{name}.png")


def look():
    app.look_again()
    pump(5, lambda: not app.health.asking)
    pump(0.3)
    return app.dash.said.title


def press(widget, x, y):
    widget.event_generate("<Enter>", x=x, y=y)
    widget.event_generate("<Motion>", x=x, y=y)
    widget.event_generate("<ButtonPress-1>", x=x, y=y)
    widget.event_generate("<ButtonRelease-1>", x=x, y=y)
    pump(0.3)


def press_tag(canvas, tag):
    x0, y0, x1, y1 = canvas.bbox(tag)
    press(canvas, (x0 + x1) // 2, (y0 + y1) // 2)


def run():
    done = []
    pump(60, lambda: bool(app.manifest) and not app.busy)
    app._on_auth(auth.Session("t", "BC10001", "Ravi Kumar", "SBI", mobile="9000000000"), "")
    app.set_language("te")
    app.check_now()
    pump(0.3)
    pump(20, lambda: not app.busy)
    check(look() == "Everything is ready", f"all there: {app.dash.said.title}")
    check([c.kind for c in app.dash.shown] == ["ok"] * 4, f"four devices, all fine: {[(c.name, c.state) for c in app.dash.shown]}")
    shot("1-ready")
    check(set(app.dash.software.values()) == {"check"} and len(app.dash.software) >= 5, f"the software is listed: {app.dash.software}")
    seen = app.bai._frame(20)._PhotoImage__photo if hasattr(app.bai._frame(20), "_PhotoImage__photo") else app.bai._frame(20)
    rgb = app.tk.call(seen, "get", 6, 42)
    check(app.winfo_rgb(bc_cloud.C["bg"]) == app.winfo_rgb("#%02x%02x%02x" % tuple(int(v) for v in (rgb if isinstance(rgb, tuple) else str(rgb).split()))),
          f"no orange light around the B: {rgb}")
    # Quick Links
    app.open_link = lambda url, normal=False: done.append(url)
    for i, (_, label, url) in enumerate(bc_cloud.QUICK_LINKS):
        press_tag(app.dash, f"link{i}")
        check(done[-1:] == [url], f"Quick Link {label}")
    # the menu and its four repairs
    app.run_tool = lambda fn, *a, **k: done.append((fn, *a))
    app.fix_fingerprint = lambda: done.append("finger")
    app.clear_cookies = lambda: done.append("cookies")
    app._bank_labels()
    for i, want in enumerate(("finger", (tools.restart_services, "periservices"), (tools.restart_services, "l1rd"), "cookies")):
        press_tag(app.side, f"repair{i}")
        check(done[-1:] == [want], f"repair {i}: {done[-1:]}")
    y = app.nav["Drivers"].y + 10
    press(app.side, 60, y)
    check(app.page == "Drivers" and app.nav["Drivers"].on and not app.nav["Dashboard"].on, "the menu opens a page")
    app.route("Dashboard")
    pump(0.3)
    # what is wrong comes first
    rd[0] = "NOTREADY"
    off.add("gps")
    check(look() == "Morpho is not ready", f"no Morpho: {app.dash.said.title}")
    check({c.name: c.kind for c in app.dash.shown}["Morpho"] == "bad" and sum(c.kind == "bad" for c in app.dash.shown) == 2, "Morpho and GPS are red")
    shot("2-morpho")
    n = len(asked)
    press_tag(app.dash, "b0")
    pump(1)
    check(len(asked) > n, "Look again asks again")
    rd[0] = ""
    check(look() == "Morpho gives no answer", f"RD service silent: {app.dash.said.title}")
    press_tag(app.dash, "b0")
    check(done[-1:] == ["finger"], "its button is Fix fingerprint")
    rd[0] = "USED"
    check(look().endswith(": not connected"), f"a capture is running, GPS is out: {app.dash.said.title}")
    peri[0] = "Stopped"
    check(look() == "PeriServices is not running", app.dash.said.title)
    press_tag(app.dash, "b0")
    check(done[-1:] == [(tools.restart_services, "periservices")], "its button restarts PeriServices")
    peri[0], rd[0] = "Running", "READY"
    off.clear()
    off.add("printer")
    check(look() == "You can start your work", f"only the printer is off: {app.dash.said.title}")
    shot("3-printer-off")
    off.clear()
    kiosk_open, kiosk.in_use = kiosk.in_use, lambda: True
    n = len(asked)
    app.health.ask()
    pump(1)
    check(len(asked) == n, "Morpho is not asked while the bank page is open")
    kiosk.in_use = kiosk_open
    gone.update({"periservices", "l1rd"})
    app.check_now()
    pump(0.3)
    pump(20, lambda: not app.busy)
    check(look() == "2 programs to install", f"software is missing: {app.dash.said.title}")
    check(list(app.dash.software.values())[:3] == ["x", "x", "check"], f"what is not installed comes first: {app.dash.software}")
    shot("4-install")
    app.install_all = lambda: done.append("install")
    app.route("Dashboard")
    pump(0.3)
    press_tag(app.dash, "b0")
    check(done[-1:] == ["install"], "its button installs")
    press_tag(app.dash, "list")
    check(app.page == "Software", "See the list opens Software")
    shot("5-software")
    gone.difference_update({"periservices", "l1rd"})
    app.check_now()
    pump(0.3)
    pump(20, lambda: not app.busy)
    # the B
    app.route("Dashboard")
    look()
    b = app.bai
    right = app.winfo_rootx() + app.winfo_width() - b.winfo_rootx() - b.winfo_width()
    low = app.winfo_rooty() + app.winfo_height() - b.winfo_rooty() - b.winfo_height()
    check((right, low) == (6, 6), f"the B is 18 px from both edges ({right + 12}, {low + 12})")
    first, seen = b.n, set()
    pump(1.5, lambda: seen.add(b.n) and False)
    check(len(seen) > 6, f"the dot moves: {len(seen)} pictures in 1.5 s")
    check(b.panel is None, "it does not open by itself")
    press(b, 40, 40)
    pump(1.5)
    check(bool(b.panel and b.panel.winfo_ismapped()), "a press opens it")
    pump(15, lambda: not app.checking)
    pump(0.5)
    shot("6-bai")
    p = b.panel
    check(p.winfo_rooty() > app.winfo_rooty() + 5 and p.winfo_height() >= p.winfo_reqheight(), f"the panel fits: {p.winfo_height()} px high")
    press(b, 40, 40)
    pump(1.2)
    check(b.panel is None and int(b["width"]) == 84, "a second press closes it")
    app.geometry("900x560")
    pump(0.5)
    b.toggle()
    pump(1.5)
    pump(15, lambda: not app.checking)
    pump(0.5)
    p = b.panel
    check(p.winfo_rooty() > app.winfo_rooty() and p.winfo_height() >= p.winfo_reqheight(), f"also in the smallest window: {p.winfo_height()} px")
    shot("7-bai-small")
    app.set_language("en")
    pump(0.8)
    check(app.bai.panel is None and app.bai.winfo_ismapped(), "another language: the B is there, closed")
    app.geometry("960x664")
    look()
    shot("8-english")
    off.add("gps")
    look()
    shot("9-english-gps")
    # round buttons: as large as asked, and they do not grow by themselves
    for page in ("Software", "Device Tools", "Profile"):
        app.route(page)
        pump(0.5)
        every = lambda w: [w] * hasattr(w, "_round") + [x for c in w.winfo_children() for x in every(c)]  # noqa: E731
        first = [(b.winfo_width(), b.winfo_height()) for b in every(app.content)]
        pump(1.5)
        then = [(b.winfo_width(), b.winfo_height()) for b in every(app.content)]
        check(first and first == then and max(w for w, _ in then) < 260 and max(h for _, h in then) < 50, f"{page}: {then}")
    app.route("Dashboard")
    pump(0.3)
    pictures = len(app.look._made)
    for _ in range(30):
        app.route("Software")
        pump(0.05)
        app.route("Dashboard")
        pump(0.05)
    check(len(app.look._made) - pictures < 90, f"pictures are kept and not made again: {pictures} -> {len(app.look._made)}")
    for lang_ in ("en", "te"):                               # nothing is cut, whatever is wrong
        app.set_language(lang_)
        for size in ("960x664", "900x560"):
            app.geometry(size)
            for rd[0], peri[0], away in (("READY", "Running", set()), ("NOTREADY", "Running", {"gps"}), ("", "Running", set()),
                                         ("READY", "Stopped", {"printer"}), ("READY", "Running", {"gps"}), ("READY", "Running", {"printer"})):
                off.clear()
                off.update(away)
                title = look()
                check(not app.dash.cut(), f"{lang_} {size} {title}: {app.dash.cut()}")


def main():
    try:
        run()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        failed.append("stopped")
    print("NEW LOOK", "FAILED: " + "; ".join(failed) if failed else "OK", flush=True)
    os._exit(1 if failed else 0)


app.after(1000, main)
app.after(240000, lambda: (print("TIMEOUT"), os._exit(1)))
app.mainloop()
