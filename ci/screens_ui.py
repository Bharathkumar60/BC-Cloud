"""Every page of BC Cloud in English and Telugu, with made-up data: saves pictures in screens/ and fails when a page
does not fit in the smallest window. Nothing is installed and no server is asked.

    python ci/screens_ui.py
"""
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
HAVE = {"ch341": "3.8.2023.02", "l1rd": "5.0.0.10", "morphoagent": "1.11.23.500", "tvs-speed40plus": "1.2.0"}


def status(p, apps=None):
    v = HAVE.get(p.id, "")
    state = "No download link yet" if not p.url and not v else "Not installed" if not v else \
        "Up to date" if v == p.version else "Update available"
    return up.Status(**{**{f: None for f in up.Status.__dataclass_fields__ if f not in ("state", "installed")},
                        "state": state, "installed": v})


up.package_status = status
up.list_installed_apps = lambda: []
import tools  # noqa: E402
tools.service_state = lambda key: {"l1rd": [("Idemia_L1RD_Service", "Running")],
                                   "periservices": [("PinpadService", "Stopped")]}.get(key, [])
import devices as plugs  # noqa: E402
import installhelp  # noqa: E402
plugs.look = lambda ids, *a: {d: d not in ("printer", "atm") for d in plugs.NAMES if d in {plugs.OF.get(i) for i in ids} - plugs.OFF}
import auth  # noqa: E402
auth.fetch_messages = lambda url: None
auth.flush_events = lambda *a, **k: None
import checks  # noqa: E402
checks.internet = lambda: [checks._row("Internet", "ok", "Connected"), checks._row("Date and time", "ok", "Correct")]
checks._answers = lambda port: port == 11100
import bc_cloud  # noqa: E402
import lang  # noqa: E402
import lockui  # noqa: E402
import rating  # noqa: E402
from PIL import ImageGrab  # noqa: E402

OUT = Path("screens")
OUT.mkdir(exist_ok=True)
auth.MESSAGES_FILE.parent.mkdir(parents=True, exist_ok=True)
MSGS = [{"id": "m1", "date": "23-12-2026", "title": "Holiday notice", "image": "",
         "text": "Kiosk will be closed on **25 December**.\nPlease tell your customers today."},
        {"id": "m2", "date": "22-12-2026", "title": "కొత్త సాఫ్ట్ వేర్", "text": "PeriServices కొత్త వెర్షన్ వచ్చింది.", "image": ""},
        {"id": "m3", "date": "21-12-2026", "title": "Welcome", "text": "Thank you for using BC Cloud.", "image": ""}]
auth.MESSAGES_FILE.write_text(json.dumps(MSGS), encoding="utf-8")
lockui.mark(MSGS, seen=False, popped=True)               # they do not pop up over the pictures
lockui.mark(MSGS[1:], seen=True, popped=True)

app = bc_cloud.App()
app.lock_url = "https://bc-cloud-test.invalid/exec"
app._asked_devices = True
up.save_my_devices({"l1rd", "morphoagent", "tvs-speed40plus"})
problems = []


def settle(s=0.4):
    end = time.time() + s
    while time.time() < end:
        app.update()
        time.sleep(0.02)


def shot(name, w=None):
    w = w or app
    w.lift()
    settle()
    x, y = w.winfo_rootx(), w.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + w.winfo_width(), y + w.winfo_height())).save(OUT / f"{name}.png")


def fits(name):
    """In the smallest window: the page, the header and the menu need no more room than they have.
    (Notifications scrolls. The Dashboard draws itself: Dash.cut() tells what does not fit.)"""
    app._finish_page()
    c = app.content
    if name not in ("Notifications", "Dashboard") and c.winfo_reqheight() > c.winfo_height() + 1:
        problems.append(f"{lang.current()} {name}: {c.winfo_reqheight() - c.winfo_height()} px too high")
    if c.winfo_reqwidth() > c.winfo_width() + 1:
        problems.append(f"{lang.current()} {name}: {c.winfo_reqwidth() - c.winfo_width()} px too wide")
    if name == "Dashboard" and app.dash:
        problems.extend(f"{lang.current()} Dashboard {app.bank_name()}: {t}" for t in app.dash.cut())
    print(f"{lang.current()} {name} at {app.winfo_width()}x{app.winfo_height()}: needs {c.winfo_reqheight()} of {c.winfo_height()}")
    for what in ("soft", "shortcuts"):
        w = getattr(app, what, None)
        if w and w.winfo_exists():
            problems.extend(f"{lang.current()} {name}: {t}" for t in w.cut())
    if bool(app.foot.winfo_ismapped()) != (app.winfo_height() >= bc_cloud.FULL_H):
        problems.append(f"{lang.current()} {name}: the bar at the foot is {'there' if app.foot.winfo_ismapped() else 'missing'}")
    if app.head.winfo_exists():
        problems.extend(f"{lang.current()} {name}: {t}" for t in bc_cloud.dashboard.overlaps(app.head))
    for n, b in app.nav.items():
        if b.right > app.side.W - 12 - (16 if b.note else 0):
            problems.append(f"{lang.current()} menu {n}: too wide")
    side = app.side
    if app.nav["About"].y + side.ROW > side.winfo_height() - 8:
        problems.append(f"{lang.current()} menu: too high")
    boxes = [(side.itemcget(i, "text"), side.bbox(i)) for i in side.find_all() if side.type(i) == "text"]
    if any(b[0] < 4 or b[2] > side.W - 4 for _, b in boxes):
        problems.append(f"{lang.current()} menu: a text is too wide: {boxes}")
    kids = [k for k in app.header.winfo_children() if k.winfo_ismapped()]
    for a in kids:
        if a.winfo_width() + 1 < a.winfo_reqwidth():
            problems.append(f"{lang.current()} header: '{a.cget('text') if 'text' in a.keys() else a}' is cut")


def login_fits(what):
    """Nothing on the small login window is cut or on top of something else."""
    o = app.overlay
    settle(0.2)
    right = o.uid.master.master.master.master
    box, switch, help_ = [w for w in right.winfo_children() if w not in right._corners][:3]
    if (app.winfo_width(), app.winfo_height()) != o.SIZE:
        problems.append(f"{lang.current()} {what}: window is {app.winfo_width()}x{app.winfo_height()}")
    if box.winfo_y() < switch.winfo_y() + switch.winfo_height() or box.winfo_y() + box.winfo_height() > help_.winfo_y():
        problems.append(f"{lang.current()} {what}: the form is {box.winfo_height()} px high, too much")
    if help_.winfo_y() + help_.winfo_height() > right.winfo_height() - 18:
        problems.append(f"{lang.current()} {what}: no room for the update line")
    texts = [o.side.bbox(i) for i in o.side.find_all() if o.side.type(i) == "text"]
    if any(b[2] > o.side.winfo_width() or b[3] > o.side.winfo_height() for b in texts) or \
            any(a[3] > b[1] + 3 for a, b in zip(texts, texts[1:])):
        problems.append(f"{lang.current()} {what}: text on the blue side does not fit")


def devices(name, first):
    def snap():
        d = [w for w in app.winfo_children() if isinstance(w, bc_cloud.tk.Toplevel)][-1]
        try:
            boxes = {p.group for p in opts}
            if len(d._pics) != len(boxes):
                problems.append(f"My devices: {len(d._pics)} pictures for {len(boxes)} boxes")
            if d.winfo_width() > d.winfo_screenwidth():
                problems.append(f"My devices: {d.winfo_width() - d.winfo_screenwidth()} px wider than the screen")
            shot(name, d)
        finally:
            d.destroy()
    app.after(500, snap)
    opts = [p for p in app.packages("all") if not p.required and p.group]
    lockui.choose_devices(app, bc_cloud.C, opts, {"l1rd", "morphoagent"}, first)


def printer(code):
    """BOB: the passbook printer is set by hand. Asked only when the printer says it is not on PR2, and checked."""
    p, look, events = bc_cloud.plqsetup, bc_cloud.plqprinter, []
    keep = auth.queue_event, p.look, p.check, bc_cloud.kiosk.in_use, app.focus_displayof
    auth.queue_event = lambda kind, item="", version="", ok=True, detail="", rating=0: events.append((kind, ok, detail))
    answer = [look.NOT_FOUND]
    p.look = p.check = lambda *a: answer[0]
    app.focus_displayof = lambda: app
    had = app.statuses.get(p.PACKAGE)

    def tick():
        app._plq_next = 0
        app._plq_tick()
        settle(0.8)

    def bad(what):
        problems.append(f"{code} printer: {what}")
    try:
        p.FILE.unlink(missing_ok=True)
        p._memory.clear()
        pkg = next(x for x in app.packages("all") if x.id == p.PACKAGE)
        app.statuses[p.PACKAGE] = up.Status(pkg, "1.0.1.0", "Up to date")
        for got in (look.NOT_FOUND, look.IN_USE):
            answer[0] = got
            tick()
            if app.plq or events:
                bad(f"asked when the printer is {got}")
        answer[0] = look.NOT_PR2
        bank, app.session.bank = app.session.bank, "SBI"
        tick()
        if app.plq:
            bad("asked an SBI agent")
        app.session.bank = bank
        app.geometry("900x560")
        tick()
        if not app.plq or events != [("printer", False, f"Printer: {look.NOT_PR2}")]:
            bad(f"not asked: {events}")
            return
        shot(f"{code}-printer")
        app.plq.yes.invoke()
        settle(0.8)
        if not app.plq or p.done():
            bad("believed the button")
        box = app.plq.box
        if box.winfo_height() > app.winfo_height() - 60:
            bad(f"the card is {box.winfo_height()} px high, too much")
        if box.winfo_width() < box.winfo_reqwidth() - 1 and any(
                b.winfo_width() + 1 < b.winfo_reqwidth() for b in (app.plq.yes, app.plq.help, app.plq.close)):
            bad("a button is cut")
        shot(f"{code}-printer-not-yet")
        app.plq.help.invoke()
        settle(0.2)
        if events[-1][0] != "feedback":
            bad("help was not sent")
        app.set_language("en" if code == "te" else "te")
        app.set_language(code)
        if not app.plq:
            bad("gone after another language")
        app.plq.close.invoke()
        tick()
        if app.plq:
            bad("came back on the same day")
        p._save(t=time.time() - 2 * 86400)
        tick()
        if not app.plq:
            bad("not asked on the next day")
            return
        answer[0] = look.READY
        app.plq.yes.invoke()
        settle(0.8)
        if not p.done() or not events[-1][1]:
            bad("the right setting was not kept")
        shot(f"{code}-printer-ok")
        app.plq.close.invoke()
        p._save(t=0)
        answer[0] = look.NOT_PR2
        tick()
        if app.plq:
            bad("came back after it was right")
    finally:
        app._plq_close()
        auth.queue_event, p.look, p.check, bc_cloud.kiosk.in_use, app.focus_displayof = keep
        app.statuses.pop(p.PACKAGE)
        if had:
            app.statuses[p.PACKAGE] = had
        p.FILE.unlink(missing_ok=True)
        p._memory.clear()


def stars(code):
    """The star rating: no way to skip it, a reason under 5 stars, and asked again until there are 5."""
    sent = []
    keep, auth.queue_event = auth.queue_event, lambda kind, *a, **k: sent.append((kind, k.get("rating"), k.get("detail")))
    try:
        rating.FILE.unlink(missing_ok=True)
        rating._memory.clear()
        app._rate_if_due()
        if app.rate:
            problems.append("the rating came without an installation")
        app._just_installed = True
        app.install_win = tk = bc_cloud.tk.Toplevel(app)
        app._rate_if_due()
        if app.rate:
            problems.append("the rating came over the installation window")
        tk.destroy()
        app.geometry("900x560")
        settle(2.4)
        if not app.rate:
            problems.append("no rating after an installation")
            return
        shot(f"{code}-rating")
        app.rate.form.pick(2)
        settle(0.2)
        app.rate.form.send_btn.invoke()                  # no reason yet
        if sent or not app.rate:
            problems.append("2 stars went without a reason")
        settle(0.2)
        shot(f"{code}-rating-reason-missing")
        app.rate.form.chips[rating.REASONS[1]].invoke()
        app.rate.form.box.insert("1.0", "Morpho red light")
        app.rate.form._keep()
        app.set_language("en" if code == "te" else "te")  # nothing typed is lost
        app.set_language(code)
        settle(0.2)
        box = app.rate.form.master
        if box.winfo_height() > app.winfo_height() - 40:
            problems.append(f"{code} rating: the card is {box.winfo_height()} px high, too much")
        for b in app.rate.form.chips.values():
            if b.winfo_width() + 1 < b.winfo_reqwidth():
                problems.append(f"{code} rating: '{b.cget('text')}' is cut")
        shot(f"{code}-rating-reason")
        app.rate.form.send_btn.invoke()
        if sent != [("rating", 2, "Fingerprint device does not work: Morpho red light")] or app.rate:
            problems.append(f"the rating was not sent: {sent}")
        user = app.session.user_id
        if rating.due(user) or not rating.due(user, now=time.time() + 5 * 86400 + 60):
            problems.append("2 stars: not asked again after 5 days")
        # no stars yet, only the icon by the clock: once a day, and only over the empty desktop
        rating.save(user, 0, time.time() - 2 * 86400)
        keep_free, free = rating.desk_free, []
        rating.desk_free = lambda: bool(free)
        app.hidden = True
        app.withdraw()
        app._rate_from_tray()
        if app.rate or not app.hidden:
            problems.append("the rating came over another program")
        free.append(1)
        app._rate_from_tray()
        settle(1.2)
        if not app.rate or app.hidden or app.state() == "withdrawn":
            problems.append("no rating from the icon by the clock")
        app.close_rating()
        app.hidden = True
        app._rate_from_tray()
        app._rate_if_due()
        if app.rate or not app.hidden:
            problems.append("asked twice on one day")
        app.hidden = False
        rating.desk_free = keep_free
        rating.desk_free()                               # the real one must not fail on Windows
        rating.save(user, 2, time.time() - 6 * 86400)
        app.first_questions()
        if not app.rate:
            problems.append("not asked again after 6 days")
            return
        app.rate.form.pick(5)
        if app.rate or sent[-1] != ("rating", 5, "") or rating.due(user, True, time.time() + 99 * 86400):
            problems.append("5 stars did not end it")
        # the Feedback page: typing survives a refresh, stars are not needed
        app.nav["Feedback"].invoke()
        app._fb_form.box.insert("1.0", "Please add\nIDBI")
        app.route("Feedback")
        app._fb_form.send_btn.invoke()
        settle(0.2)
        if sent[-1] != ("feedback", 0, "Please add IDBI") or not app._fb_thanks:
            problems.append(f"feedback was not sent: {sent[-1]}")
        shot(f"{code}-feedback-thanks")
        app.nav["Feedback"].invoke()
        app._fb_form.pick(3)
        settle(0.2)
        fits("Feedback with stars")
        shot(f"{code}-feedback-stars")
        app._fb_draft.clear()
    finally:
        auth.queue_event = keep
        app.close_rating()
        app.geometry(f"960x{bc_cloud.FULL_H}")
        settle()


def install_window(code):
    """What can go wrong is said before the installation, and what to do after a failed one."""
    pk = [p for p in app.packages("all") if p.id in ("ch341", "periservices", "l1rd")]
    app._open_install_window(pk)
    go = bc_cloud.threading.Event()
    app._iw_ask(True, ["GPS device"], go)
    settle(0.3)

    def whole(what):
        w = app.install_win
        w.update_idletasks()
        if w.winfo_reqheight() > w.winfo_height() or w.winfo_reqwidth() > w.winfo_width():
            problems.append(f"{code} {what}: {w.winfo_reqwidth()}x{w.winfo_reqheight()} does not fit in {w.winfo_width()}x{w.winfo_height()}")
    whole("before installing")
    shot(f"{code}-install-before", app.install_win)
    app.iw_btns.winfo_children()[0].invoke()             # Install now
    if not go.is_set() or app.iw_btns.winfo_children():
        problems.append("Install now did not go on")
    why = installhelp.REASONS
    bad = [(p, installhelp.Outcome(up.Result(False, "x", code=1), k, why[k][1])) for p, k in zip(pk, ("blocked", "failed", "old"))]
    for p, _ in bad:
        app._iw("row", p.id, "✗ Failed", "red")
    app._install_done(bad)
    app._just_installed = False
    settle(0.3)
    whole("failed installation")
    shot(f"{code}-install-failed", app.install_win)
    app.install_win.destroy()


def install_progress(code):
    """The real installation with a stand-in for the setup: real percent of the download, steps of the installation, no GitHub."""
    pk = [p for p in app.packages("all") if p.id in ("periservices", "l1rd")]
    go = bc_cloud.threading.Event()

    def install(p, report, progress, reinstall=False, changing=lambda: None):
        report("Downloading")
        progress(11.7e6, 26e6)
        for msg in ("Stopping related services", "Removing old version 1.1.82", "Installing new version", "Verifying"):
            go.wait(20)
            go.clear()
            report(msg)
        go.wait(20)
        go.clear()
        return installhelp.Outcome(up.Result(True, "Installed"))
    keep = installhelp.install, installhelp.restart_pending, installhelp.missing_devices, bc_cloud.CLOSE_AFTER_MS
    installhelp.install, installhelp.restart_pending, installhelp.missing_devices = install, lambda: False, lambda pkgs: []
    bc_cloud.CLOSE_AFTER_MS = 1500
    app._check_login = lambda m: None                    # the look after an installation must not ask the server about the made-up login

    def seen(want, name=""):
        settle(0.5)
        w = app.install_win
        text = " ".join(words(w))
        if bc_cloud.T(want) not in text or "github" in text.lower():
            problems.append(f"{code} progress: {want} is not in: {text}")
        if w.winfo_reqheight() > w.winfo_height() or w.winfo_reqwidth() > w.winfo_width():
            problems.append(f"{code} progress: {want} does not fit")
        if name:
            shot(f"{code}-{name}", w)
    try:
        app.run_install(pk, ask=False)
        for i in range(len(pk)):
            seen("Downloading 45%", "" if i else "install-downloading")
            for want in ("Installing 0%", "Installing 25%", "Installing 50%", "Installing 75%"):
                go.set()
                seen(want, "install-installing" if "50" in want and not i else "")
            go.set()
        seen("Installation completed successfully.", "install-done")
        w = app.install_win
        settle(2)
        if w.winfo_exists():
            problems.append(f"{code} progress: the window did not close by itself")
    finally:
        installhelp.install, installhelp.restart_pending, installhelp.missing_devices, bc_cloud.CLOSE_AFTER_MS = keep
        app._just_installed = False


def words(w):
    """Every text inside a part of the window."""
    try:
        own = [w.cget("text")]
    except Exception:  # noqa: BLE001 - a frame has no text
        own = []
    return own + [t for c in w.winfo_children() for t in words(c)]


def run():
    for _ in range(100):                                 # the first check of the update list
        settle(0.1)
        if app.manifest and not app.busy:
            break
    for code in ("en", "te"):
        app.session = None
        app.set_language(code)
        app.show_login("Wrong User ID or password" if code == "en" else "")
        shot(f"{code}-login")
        login_fits("login")
        app.show_update_card("1.0.99", False)
        app.overlay.ask_new(auth.Session("t", "BC10001"), "")
        shot(f"{code}-login-new-password")
        login_fits("new password")
        app.overlay.ask("")
        app.hide_update_card()
        app._on_auth(auth.Session("t", "BC10001", "Ravi Kumar", "SBI", mobile="9000000000", district="Guntur", region="Vijayawada"), "")
        lockui.AGREED_FILE.unlink(missing_ok=True)
        app._later = False
        app.first_questions()
        shot(f"{code}-agree")
        app.notice.yes.invoke()
        settle(0.3)
        if app.notice or not lockui.agreed():
            problems.append("I agree did not close the notice")
        stars(code)
        install_window(code)
        install_progress(code)
        app._plug_tick()
        app.check_rows = None
        if app.winfo_width() < 900:
            problems.append("the window stayed small after the login")
        if code == "en":                                 # a refresh must not count as reading
            app.route("Notifications")
            if [m["id"] for m in lockui.unread(app.messages)] != ["m1"]:
                problems.append("a refresh marked messages as read")
        for _, page in bc_cloud.NAV:
            app.nav[page].invoke()
            settle(0.3)
            while app.checking:
                settle(0.1)
            if page == "Notifications" and lockui.unread(app.messages):
                problems.append("opening Notifications did not mark them as read")
            shot(f"{code}-{page.lower().replace(' & ', '-').replace(' ', '-')}")
        devices(f"{code}-my-devices", True)
        for size in (f"960x{bc_cloud.FULL_H}", "900x560"):
            app.geometry(size)
            settle()
            for _, page in bc_cloud.NAV:
                app.route(page)
                settle(0.15)
                fits(page)
                if size == "900x560":
                    shot(f"{code}-small-{page.lower().replace(' & ', '-').replace(' ', '-')}")
        mantra = next(p for p in app.manifest.packages if p.id == "mantra-l1rd")     # Morpho and Mantra on one PC
        app.statuses["mantra-l1rd"] = up.Status(mantra, "1.5.2", "Up to date")
        app.route("Device Tools")
        settle(0.15)
        fits("Device Tools")
        shot(f"{code}-device-tools-both")
        app.statuses["mantra-l1rd"] = up.Status(mantra, "", "Not installed")
        app.route("About")
        settle(0.15)
        fits("About")
        # a CSP of every other bank, then the admin looking at another bank
        app._check_login = lambda m: None
        for bank, admin in (("BOB", False), ("BOI", False), ("PNB", False), ("IDBI", False), ("Indian Bank", False),
                            ("SBI", True)):
            app._on_auth(auth.Session("t", "BC10001", "Ravi Kumar", bank, admin=admin), "")
            app.geometry("900x560")
            if admin:
                app.pick_bank("bob")
                bank = "admin-bob"
                if app.bank_key() != "bob":
                    problems.append("the admin could not pick a bank")
                settle(0.3)
                if not app.bank_btn.winfo_ismapped() or "Baroda" not in app.bank_btn.cget("text"):
                    problems.append("the admin's bank list is not in the top bar")
                if app.nametowidget(app.bank_btn["menu"]).index("end") + 1 != len(app.manifest.banks):
                    problems.append("the admin's bank list does not have every bank")
                if "epson-plq35" not in [p.id for p in app.my_packages()]:
                    problems.append("admin, BOB: the passbook printer is missing on the Dashboard")
            elif app.bank_key() == "sbi" or any("SBI" in p.name for p in app.packages()):
                problems.append(f"{bank}: SBI's software is shown")
            elif app.bank_btn.winfo_manager():
                problems.append(f"{bank}: a CSP sees the admin's bank list")
            if bank == "BOB":
                printer(code)
            own = bc_cloud.palette.of(app.bank_key())
            if bc_cloud.C != own or app.side.C["navy"] != "#0B2A55" or app.cget("bg") != own["bg"]:
                problems.append(f"{bank}: not in the colours of the bank")
            app.route("Dashboard")
            settle(0.3)
            fits("Dashboard")
            shot(f"{code}-bank-{bank.lower().replace(' ', '-')}")
            if bank == "IDBI":                       # the only bank with a phone app under the list
                app.route("Software")
                settle(0.3)
                fits("Software")
                shot(f"{code}-bank-idbi-software")
            app.route("About")                       # the button to the list of changes is for the admin only
            settle(0.15)
            fits("About")
            if (bc_cloud.T("What changed in each version") in words(app.content)) != admin:
                problems.append(f"{bank}: What changed in each version, admin {admin}")
            if bank in ("BOB", "admin-bob"):
                shot(f"{code}-about-{bank.lower()}")
            app.route("Browser & Cookies")
            settle(0.15)
            fits("Browser & Cookies")
            for p in app.my_packages():
                if not p.url and p.id in bc_cloud.howto.STEPS:
                    w = bc_cloud.howto.show(app, bc_cloud.C, p)
                    shot(f"{code}-howto-{p.id}", w)
                    w.destroy()
        bc_cloud.ADMIN_BANK_FILE.unlink(missing_ok=True)
        app.session = auth.Session("t", "BC10001", "Ravi Kumar", "SBI")
        app._bank_labels()
        if bc_cloud.C != bc_cloud.palette.SBI:
            problems.append("SBI is not blue again")
        app.geometry(f"960x{bc_cloud.FULL_H}")
        settle()
    print("\n".join(problems) or "every page fits")


def main():
    code = 1
    try:
        run()
        code = 1 if problems else 0
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    print("SCREENS", "OK" if not code else "FAILED")
    sys.stdout.flush()
    os._exit(code)


app.after(1000, main)
app.after(150000, lambda: (print("SCREENS TIMEOUT"), os._exit(1)))
app.mainloop()
