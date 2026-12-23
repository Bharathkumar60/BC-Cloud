"""CI (Windows): the five notification styles, and a message with only a picture. Each one closes with one real click on ✕ and by itself; the four small
ones never take the keyboard from the window the CSP is typing in. Saves a picture of each in screens/."""
import base64, io, json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()
import updater as up
up.load_manifest = lambda *a, **k: up.Manifest({}, [], [], {}, "none")
import auth, lockui, msgviews, notifystyles, bc_cloud
import tkinter as tk
from PIL import ImageGrab
auth.fetch_messages = lambda url: auth.cached_messages()
auth.verify = lambda url, s: s
NT = os.name == "nt"
OUT = Path("screens"); OUT.mkdir(exist_ok=True)
notifystyles.SECONDS.update(toast=9, popup=9, top=9, bottom=9, image=9)      # shorter, so the test ends sooner
lockui.AUTO_CLOSE_S = 9
app = bc_cloud.App(hidden=True)
app.lock_url = "https://bc-cloud-test.invalid/exec"
errors = []
app.report_callback_exception = lambda *e: errors.append(repr(e[1]))
bank = None
TEXT = {"full": "This is a Full Screen Notification\nfrom BC Cloud.", "toast": "This is a system notification from BC Cloud.",
        "top": "This is a scrolling notification from BC Cloud.", "bottom": "This is a bottom scrolling notification from BC Cloud.",
        "popup": "This is a popup notification from BC Cloud."}
LONG = ("ప్రియమైన CSP లకు, **ఈ రోజు** సాయంత్రం 6 గంటలకు SBI సర్వర్ పని చేయదు. Please finish your work before 6 PM.\n" * 4).strip()


def poster(name, w, h):
    from PIL import Image, ImageDraw
    p = Path(tempfile.mkdtemp()) / f"{name}.jpg"
    im = Image.new("RGB", (w, h), "#FFF3C4"); d = ImageDraw.Draw(im)
    d.rectangle([w // 40, w // 40, w - w // 40, h - w // 40], outline="#C4161C", width=max(2, w // 60))
    d.ellipse([w * .3, h * .3, w * .7, h * .3 + w * .4], fill="#0B57D0"); im.save(p, quality=90)
    return p


POSTERS = {"tall": (2160, 2700), "wide": (3000, 1000), "small": (300, 200), "broken": None}
FILES = {k: poster(k, *v) if v else None for k, v in POSTERS.items()}
lockui.fetch_poster = lambda m: FILES[m["image"].rsplit("/", 1)[1]]


def wins():
    return [w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "BC Cloud message"]


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        app.update(); time.sleep(0.01)


def send(style, title, text, n, image=""):
    auth.MESSAGES_FILE.write_text(json.dumps([{"id": f"{style}-{n}", "date": "23-12-2026",
        "title": title + notifystyles.MARKS.get(style, ""), "text": text, "image": image}]), encoding="utf-8")
    app._messages_arrived()


def view(i):
    d = json.loads(msgviews.FILE.read_text("utf-8")) if msgviews.FILE.exists() else {}
    return d.get(i, ["none", 0, 0])


def fg():
    if not NT:
        return ""
    import ctypes
    b = ctypes.create_unicode_buffer(200)
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetWindowTextW(ctypes.c_void_p(u.GetForegroundWindow()), b, 200)
    return b.value


def click(w):
    x, y = w.winfo_rootx() + w.winfo_width() // 2, w.winfo_rooty() + w.winfo_height() // 2
    if NT:
        import ctypes
        u = ctypes.windll.user32
        u.SetCursorPos(x, y); pump(0.2); u.mouse_event(2, 0, 0, 0, 0); pump(0.05); u.mouse_event(4, 0, 0, 0, 0)
    else:
        w.invoke()


def key(ch):
    if NT:
        import ctypes
        ctypes.windll.user32.keybd_event(ord(ch), 0, 0, 0); ctypes.windll.user32.keybd_event(ord(ch), 0, 2, 0)


def main():
    global bank
    bad = []
    app._on_auth(auth.Session("t", "BC10001", "Ravi", "SBI"), "")
    pump(1.5)
    if NT:                                                  # a separate program the CSP is typing in
        import subprocess, ctypes
        out = Path(tempfile.mkdtemp()) / "typed.txt"
        code = ("import tkinter as tk,sys\nr=tk.Tk();r.title('BANK PAGE');r.geometry('600x400+150+120')\n"
                "e=tk.Entry(r,font=('Segoe UI',16));e.pack(pady=40);r.after(300,e.focus_force)\n"
                "e.bind('<KeyRelease>',lambda _:open(sys.argv[1],'w').write(e.get()))\nr.mainloop()")
        bank = subprocess.Popen([sys.executable, "-c", code, str(out)])
        pump(4)
        x = ctypes.windll.user32
        x.SetCursorPos(400, 175); x.mouse_event(2, 0, 0, 0, 0); x.mouse_event(4, 0, 0, 0, 0); pump(1)
        print("typing in:", fg())
    typed = ""
    for style in ("toast", "top", "bottom", "popup", "full"):
        for n, (title, text) in enumerate((("TEST NOTIFICATION", TEXT[style]), ("🚨 SBI Server Maintenance – December 2026", LONG))):
            before = fg()
            send(style, title, text, n)
            ticker = style in ("top", "bottom")
            pump(2.5)
            w = wins()
            if len(w) != 1:
                bad.append(f"{style}/{n}: {len(w)} windows"); continue
            im = ImageGrab.grab(); im.save(OUT / f"style-{style}-{n}.png")
            if NT:                                          # also in the log, like test_fullscreen_click.py
                b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=80)
                print(f"IMG {style}-{n} " + base64.b64encode(b.getvalue()).decode(), flush=True)
            if ticker:
                c0, t0 = time.process_time(), time.time(); pump(3)
                print(f"{style} {n}: processor {100 * (time.process_time() - c0) / (time.time() - t0):.0f}% of one core, stays {lockui.FS_STATE['limit']} s")
            print(style, n, w[0].geometry(), "front:", fg(), flush=True)
            if NT and style != "full":
                if fg() != "BANK PAGE":
                    bad.append(f"{style}/{n}: took the keyboard ({before!r} -> {fg()!r})")
                key("A"); typed += "a"; pump(0.4)
                if out.read_text().lower() != typed:
                    bad.append(f"{style}/{n}: typing lost ({out.read_text()!r}, expected {typed!r})")
            if n == 0:
                click(w[0]._xbtn); pump(1)
                if wins():
                    bad.append(f"{style}: ✕ did not close it")
                if NT and style != "full":                 # back to the bank page for the next one
                    x.SetCursorPos(400, 175); x.mouse_event(2, 0, 0, 0, 0); x.mouse_event(4, 0, 0, 0, 0); pump(0.5)
            else:
                end = lockui.FS_STATE["open_since"] + lockui.FS_STATE["limit"] + 2
                while wins() and time.time() < end:
                    pump(0.2)
                if wins():
                    bad.append(f"{style}: did not close by itself")
            v = view(f"{style}-{n}")
            print("   report:", v, flush=True)
            if v[0] != ("x" if n == 0 else "t") or not 1 <= v[1] <= 250:
                bad.append(f"{style}/{n}: report says {v}")
            if app.fs_open or lockui.FS_STATE["open_since"]:
                bad.append(f"{style}/{n}: still counted as open")
            app._messages_arrived(); pump(0.5)
            if wins():
                bad.append(f"{style}/{n}: came back"); [z.destroy() for z in wins()]
    # only a picture: its own shape, in the middle, never the whole screen, the keyboard stays in the bank page
    sw, sh = app.winfo_screenwidth(), app.winfo_screenheight()
    for n, (name, size) in enumerate(POSTERS.items()):
        send("full", "Poster" if n else "", "", 10 + n, "https://bc-cloud-test.invalid/" + name)
        pump(2.5)
        w = wins()
        if len(w) != 1:
            bad.append(f"image/{name}: {len(w)} windows"); continue
        w = w[0]; im = ImageGrab.grab(); im.save(OUT / f"image-{name}.png")
        if NT:
            b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=80)
            print(f"IMG image-{name} " + base64.b64encode(b.getvalue()).decode(), flush=True)
        ww, wh = w.winfo_width(), w.winfo_height()
        print("image", name, w.geometry(), "screen", sw, sh, "front:", fg(), flush=True)
        if size:
            if abs(ww / wh - size[0] / size[1]) > 0.05 or ww > sw * .95 or wh > sh * .92 or ww > size[0] + 2:
                bad.append(f"image/{name}: wrong size {ww}x{wh}")
        if abs(w.winfo_rootx() + ww / 2 - sw / 2) > 5:
            bad.append(f"image/{name}: not in the middle")
        if NT:
            if fg() != "BANK PAGE":
                bad.append(f"image/{name}: took the keyboard ({fg()!r})")
            key("A"); typed += "a"; pump(0.4)
            if out.read_text().lower() != typed:
                bad.append(f"image/{name}: typing lost")
        if n % 2 == 0:
            click(w._xbtn); pump(1)
            if NT:
                x.SetCursorPos(400, 175); x.mouse_event(2, 0, 0, 0, 0); x.mouse_event(4, 0, 0, 0, 0); pump(0.5)
        else:
            pump(8.5)
        if wins():
            bad.append(f"image/{name}: did not close")
        if app.fs_open or lockui.FS_STATE["open_since"]:
            bad.append(f"image/{name}: still counted as open")
        app._messages_arrived(); pump(0.5)
        if wins():
            bad.append(f"image/{name}: came back"); [z.destroy() for z in wins()]
    # repeat: comes again after its wait, also when it was closed with ✕; stops when hidden or deleted, and at its end time
    real, wait = notifystyles.repeat_of, 7
    notifystyles.repeat_of = lambda m: (wait, real(m)[1]) if real(m)[0] else (0, 0)

    def repeating(i, until):
        auth.MESSAGES_FILE.write_text(json.dumps([{"id": i, "date": "", "title": "Repeat" + notifystyles.MARKS["top"],
            "text": "again", "image": "", "repeat": {"every": 5, "until": until}}]), encoding="utf-8")
        app._messages_arrived()

    def came(sec):
        t = time.time()
        while time.time() - t < sec:
            pump(0.2)
            if wins():
                return round(time.time() - t, 1)
        return 0
    repeating("repeat-1", time.time() + 600)
    pump(5); click(wins()[0]._xbtn); pump(1)
    first = view("repeat-1")
    for turn in range(2):
        closed = app._repeat_at["repeat-1"]              # when BC Cloud saw it close: the wait counts from here
        s = came(wait + 8) and round(app._repeat_at["repeat-1"] - closed, 1)
        print("repeat", turn, "came again", s, "s after it closed, front:", fg(), flush=True)
        if not wait <= s <= wait + 7:                    # looked at every 5 s
            bad.append(f"repeat {turn}: came after {s} s")
        if NT and turn and fg() != "BANK PAGE":
            bad.append(f"repeat: took the keyboard ({fg()!r})")
        pump(1.5); click(wins()[0]._xbtn); pump(1)
        if NT:
            x.SetCursorPos(400, 175); x.mouse_event(2, 0, 0, 0, 0); x.mouse_event(4, 0, 0, 0, 0); pump(0.5)
    if first[0] != "x" or view("repeat-1") != first:
        bad.append(f"repeat: counted again ({first} -> {view('repeat-1')})")
    auth.MESSAGES_FILE.write_text("[]", encoding="utf-8"); app._messages_arrived()
    if came(wait + 8):
        bad.append("repeat: came after it was deleted"); [z.destroy() for z in wins()]; app.fs_open = False
    repeating("repeat-2", time.time() + 10)
    pump(3); click(wins()[0]._xbtn); pump(8)
    [z.destroy() for z in wins()]; app.fs_open = False; lockui.FS_STATE["open_since"] = 0.0
    if came(wait + 8):
        bad.append("repeat: came after its end time")
    # own time and Skip: offered when the text has run twice, then no repeat any more; ✕ is there all the time
    def timed(i, secs, text="Hi", every=0):
        auth.MESSAGES_FILE.write_text(json.dumps([{"id": i, "date": "", "title": "Time" + notifystyles.MARKS["bottom"], "text": text,
            "image": "", "secs": secs, **({"repeat": {"every": 1, "until": time.time() + 600}} if every else {})}]), encoding="utf-8")
        app._messages_arrived()
    def gone(limit):
        t = time.time()
        while wins() and time.time() - t < limit:
            pump(0.1)
        return round(time.time() - t, 1)
    timed("time-1", 5); s = gone(12); print("5 seconds chosen, closed after", s)
    if not 4 <= s <= 7:
        bad.append(f"time: 5 s became {s} s")
    timed("time-2", 660, "Text to skip", 1); pump(1)
    print("11 minutes chosen:", wins()[0]._xbtn["text"], lockui.FS_STATE["limit"])
    if lockui.FS_STATE["limit"] != 660 or not wins()[0]._xbtn["text"].startswith("✕ 1"):
        bad.append("time: 11 minutes not kept")
    if getattr(wins()[0], "_skip", None):
        bad.append("skip: offered at once")
    t = time.time()
    while not getattr(wins()[0], "_skip", None) and time.time() - t < 60:
        pump(0.2)
    pump(0.5); b = getattr(wins()[0], "_skip", None)
    print("skip offered after", round(time.time() - t, 1), "s, runs", wins()[0]._pos["runs"], "front:", fg(), flush=True)
    im = ImageGrab.grab(); im.save(OUT / "skip.png")
    if NT:
        o = io.BytesIO(); im.convert("RGB").save(o, "JPEG", quality=80); print("IMG skip " + base64.b64encode(o.getvalue()).decode(), flush=True)
    if not b:
        bad.append("skip: never offered")
    else:
        click(b); pump(1)
        if wins():
            bad.append("skip: did not close it")
        if came(wait + 8):
            bad.append("skip: came again"); [z.destroy() for z in wins()]; app.fs_open = False
    timed("time-3", 300); pump(1)                           # hidden by the admin while it is on the screen
    auth.MESSAGES_FILE.write_text("[]", encoding="utf-8"); app._messages_arrived(); pump(1)
    if wins() or app.fs_open:
        bad.append("hidden message stayed on the screen")
    # live only: a PC that was off for days gets old messages under the bell, unread; one that still repeats pops up
    def put(*ms):
        auth.MESSAGES_FILE.write_text(json.dumps([{"date": "", "title": i + notifystyles.MARKS["top"], "text": "x", "image": "",
                                                   "id": i, **more} for i, more in ms]), encoding="utf-8")
        app._messages_arrived(); pump(1)
    put(("old-1", {"old": True}), ("old-2", {"old": True}), ("old-3", {"repeat": {"every": 5, "until": time.time() - 60}}))
    unread = [m["id"] for m in lockui.unseen(app.messages)]
    print("old messages: windows", len(wins()), "unread under the bell", unread, view("old-1"))
    if wins() or app.fs_open or len(unread) != 3 or view("old-1")[0] != "b":
        bad.append("old messages popped up or are not under the bell"); [z.destroy() for z in wins()]; app.fs_open = False
    put(("live-1", {"repeat": {"every": 5, "until": time.time() + 600}}), ("old-1", {"old": True}))
    if len(wins()) != 1:
        bad.append("live: a running repeat did not come up")
    else:
        click(wins()[0]._xbtn); pump(1)
    # three repeats at once: one at a time, each gets its turn
    put(*((f"turn-{n}", {"secs": 4, "repeat": {"every": 5, "until": time.time() + 600}}) for n in range(3)))
    turns, t = [], time.time()
    while time.time() - t < 75:
        pump(0.3)
        if len(wins()) > 1:
            bad.append("repeats: two on the screen at once"); break
        i = lockui.FS_STATE["ticker"] and lockui.FS_STATE["ticker"][0]
        if i and (not turns or turns[-1] != i):
            turns.append(i)
        elif not i and turns and turns[-1]:
            turns.append(None)
    turns = [x for x in turns if x]
    print("turns:", turns, flush=True)
    if min(turns.count(f"turn-{n}") for n in range(3)) < 2:
        bad.append(f"repeats: one did not get its turn {turns}")
    if bank:
        bank.kill()
    bad += errors
    print("\n".join(bad)); print("RESULT FAIL" if bad else "RESULT PASS"); sys.stdout.flush(); os._exit(1 if bad else 0)


app.after(1500, main)
app.mainloop()
