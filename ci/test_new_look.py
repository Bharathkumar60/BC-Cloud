"""CI on Windows, the real window: the first page says what is wrong and its buttons do the right thing, the
software list, the page Shortcuts and the window of an installation work. Nothing is installed and no server is asked. Pictures in screens/."""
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
    print("PASS" if ok else "FAIL", text, flush=True)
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
    soft = lambda: app.dash.list  # noqa: E731
    check(len(soft().rows) >= 5 and set(soft().buttons.values()) == {"Uninstall"}, f"the software is listed: {soft().buttons}")
    check(app.dash.said.helps == "" and not any("BC Cloud" in r.pkg.name for r in soft().rows), "BC Cloud itself is not in the list")
    # the buttons at the top, Install all next to Restart RD
    app.open_link = lambda url, normal=False: done.append(url)
    app.run_tool = lambda fn, *a, **k: done.append((fn, *a))
    app.fix_fingerprint, app.clear_cookies, keep_all = lambda: done.append("finger"), lambda: done.append("cookies"), app.install_all
    app.install_all = lambda: done.append("install")
    app.route("Dashboard")
    pump(0.3)
    check([r[0] for r in app.repairs()] == ["cookies", "finger", "peri", "rd", "install"], "five buttons in RD's order")
    for key, want in (("cookies", "cookies"), ("finger", "finger"), ("peri", (tools.restart_services, "periservices")),
                      ("rd", (tools.restart_services, "l1rd")), ("install", "install")):
        press_tag(app.dash, f"do-{key}")
        check(done[-1:] == [want], f"button {key}: {done[-1:]}")
    # the list: tick boxes, the three buttons over it, a button in each line
    app.install_selected, app.uninstall_selected, app.choose_devices = (lambda: done.append("sel"), lambda: done.append("unsel"), lambda: done.append("dev"))
    app.run_uninstall, app.run_install = lambda p: done.append(("un", p.id)), lambda pk, *a, **k: done.append(("in", pk[0].id))
    app.route("Dashboard")
    pump(0.3)
    for tag, want in (("install", "sel"), ("away", "unsel"), ("devices", "dev")):
        press_tag(soft(), tag)
        check(done[-1:] == [want], f"over the list, {tag}: {done[-1:]}")
    press_tag(soft(), "rowl1rd")
    check(app.selected == {"l1rd"}, f"a tick: {app.selected}")
    press_tag(soft(), "all")
    check(app.selected == {r.pkg.id for r in soft().rows}, "all ticked")
    shot("1b-ticked")
    press_tag(soft(), "all")
    check(not app.selected, "none ticked")
    press_tag(soft(), "actl1rd")
    check(done[-1:] == [("un", "l1rd")], f"Uninstall: {done[-1:]}")
    # Shortcuts
    app.route("Shortcuts")
    pump(0.4)
    names = [x[1] for x in app.shortcuts.links]
    check(names == ["SBI Kiosk", "SBI BC Portal", "BC Cloud"], names)
    for i, (_, label, url) in enumerate(app.shortcuts.links):
        press_tag(app.shortcuts, f"open{i}")
        check(done[-1:] == [url], f"Shortcuts opens {label}")
    check(app.shortcuts.find_withtag("add0") and app.shortcuts.find_withtag("add1") and not app.shortcuts.find_withtag("add2"),
          "Add to desktop for the two bank pages, not for our website")
    desk = set()
    bc_cloud.desklinks.on_desktop, bc_cloud.make_quick_link_shortcuts = lambda n: n in desk, lambda: desk.update(("SBI Kiosk", "SBI BC Portal"))
    press_tag(app.shortcuts, "add0")
    pump(3, lambda: bool(app.shortcuts.find_withtag("there0")))
    check(app.shortcuts.find_withtag("there0") and app.shortcuts.find_withtag("there1"), "a press puts them there")
    shot("6-shortcuts")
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
    check(app.dash.said.helps == "finger", "Fix fingerprint is the golden button")
    rd[0] = ""
    check(look() == "Morpho gives no answer", f"RD service silent: {app.dash.said.title}")
    check(app.dash.said.helps == "finger", "its button is Fix fingerprint")
    rd[0] = "USED"
    check(look().endswith(": not connected"), f"a capture is running, GPS is out: {app.dash.said.title}")
    peri[0] = "Stopped"
    check(look() == "PeriServices is not running", app.dash.said.title)
    check(app.dash.said.helps == "peri", "its button restarts PeriServices")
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
    check(soft().buttons.get("l1rd") == "Install" and app.dash.said.helps == "install", f"Install in its line, Install all is golden: {soft().buttons}")
    shot("4-install")
    press_tag(soft(), "actl1rd")
    check(done[-1:] == [("in", "l1rd")], f"it installs: {done[-1:]}")
    app.route("Software")
    pump(0.4)
    check(app.soft.buttons.get("periservices") == "Install" and not app.soft.cut(), f"the page Software has the same list: {app.soft.cut()}")
    shot("5-software")
    gone.difference_update({"periservices", "l1rd"})
    app.check_now()
    pump(0.3)
    pump(20, lambda: not app.busy)
    # many programs in the lowest window: the wheel moves the list
    app.geometry("900x560")
    mine = app.my_packages
    app.my_packages = lambda: [p for p in app.packages() if p.url][:12]
    app.route("Dashboard")
    pump(0.5)
    n, first = len(soft().rows), list(soft().buttons)
    check(n > len(first) >= 5, f"{len(first)} of {n} lines at once")
    for _ in range(n):
        soft().event_generate("<MouseWheel>", delta=-120, x=50, y=100)
        pump(0.02)
    last = list(soft().buttons)
    check(set(first) | set(last) == {r.pkg.id for r in soft().rows} or n > 2 * len(first), "the wheel reaches the last one")
    check(not app.dash.cut(), app.dash.cut())
    shot("7-many")
    app.my_packages, app.soft_top = mine, 0
    # an installation that went well closes its window, one that failed does not
    p = app.packages()[0]
    for ok in (True, False):
        app._open_install_window([p])
        w = app.install_win
        app._install_done([(p, bc_cloud.installhelp.Outcome(up.Result(ok, "x", code=0 if ok else 1), "" if ok else "failed", ""))])
        app._just_installed = False
        pump(3)
        check(w.winfo_exists(), "the result can be read")
        pump(4)
        check(bool(w.winfo_exists()) != ok, f"installed {ok}: the window is {'there' if w.winfo_exists() else 'closed'}")
    app.install_win.destroy()
    app.set_language("en")
    app.geometry(f"960x{bc_cloud.FULL_H}")
    look()
    check(app.foot.winfo_ismapped(), "the bar with the maker and the version")
    check(app.user_btn.cget("text").strip() == "BC10001 · Ravi Kumar", app.user_btn.cget("text"))
    shot("8-english")
    off.add("gps")
    look()
    shot("9-english-gps")
    # round buttons: as large as asked, and they do not grow by themselves
    for page in ("Device Tools", "Profile"):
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
        for size in (f"960x{bc_cloud.FULL_H}", "900x560"):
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
