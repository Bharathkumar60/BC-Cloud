"""CI: full-screen admin messages close with real mouse clicks on the X (window open and hidden by the clock)."""
import ctypes, json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()
import updater as up
up.load_manifest = lambda *a, **k: up.Manifest({}, [], [], {}, "none")
import auth, lockui, bc_cloud
auth.fetch_messages = lambda url: auth.cached_messages()      # offline: no real messages from the live server
auth.verify = lambda url, s: s
u32 = ctypes.windll.user32
hidden = sys.argv[1] == "hidden"
app = bc_cloud.App(hidden=hidden)
import traceback
_orig_fs = lockui.show_fullscreen
def _spy(*a, **k):
    log.append("show_fullscreen called from: " + " <- ".join(f"{f.name}:{f.lineno}" for f in traceback.extract_stack()[-6:-1]))
    log.append("  showing ids=" + str([m.get("id") for m in a[0]]) + " seen-file=" + (lockui.SEEN_FILE.read_text() if lockui.SEEN_FILE.exists() else "none") + " at " + str(lockui.SEEN_FILE))
    r = _orig_fs(*a, **k)
    log.append("  after show seen-file=" + (lockui.SEEN_FILE.read_text() if lockui.SEEN_FILE.exists() else "none"))
    for w in fs():
        if not getattr(w, "_spied", False):
            w._spied = True
            w.bind("<ButtonPress-1>", lambda e: log.append(f"press seen by {e.widget} at {e.x_root},{e.y_root}"), add="+")
            w.bind("<Destroy>", lambda e, w=w: log.append("fullscreen destroyed") if e.widget is w else None, add="+")
    return r
lockui.show_fullscreen = _spy
bc_cloud.lockui.show_fullscreen = _spy
app.lock_url = "https://bc-cloud-test.invalid/exec"     # offline: no real messages from the server
log = []

def click(w):
    x = w.winfo_rootx() + w.winfo_width() // 2; y = w.winfo_rooty() + w.winfo_height() // 2
    u32.SetCursorPos(x, y); time.sleep(0.2)
    u32.mouse_event(2, 0, 0, 0, 0); time.sleep(0.05); u32.mouse_event(4, 0, 0, 0, 0)
    log.append(f"clicked {x},{y} widget-under={app.winfo_containing(x, y)}")

def fs():
    return [w for w in app.winfo_children() if isinstance(w, __import__('tkinter').Toplevel) and w.title() == "BC Cloud message"]

def xbtn(win):
    import tkinter as tk
    return [c for c in win.winfo_children() if isinstance(c, tk.Button)][0]

LAG = {"t": time.time(), "max": 0}
def tick():
    now = time.time(); LAG["max"] = max(LAG["max"], now - LAG["t"]); LAG["t"] = now; app.after(100, tick)
app.after(100, tick)

def step(n=0):
    wins = fs()
    log.append(f"step {n}: fullscreen windows={len(wins)} grab={app.grab_current()} max main-loop gap={LAG['max']:.2f}s")
    if not wins:
        log.append(f"closed after {n} click(s)")
        RES["clicks"] = n
        app.after(500, after_close, 0)
        return
    if n >= 4:
        print("\n".join(log)); print("RESULT FAIL (X did not close)"); (sys.stdout.flush(), os._exit)[1](1)
    if n == 0:
        from PIL import ImageGrab
        pass
        import base64, io
        im = ImageGrab.grab(); im.thumbnail((1024, 768)); b = io.BytesIO(); im.save(b, "JPEG", quality=70)
        print("Z B64:" + base64.b64encode(b.getvalue()).decode(), flush=True)
    click(xbtn(wins[0]))
    app.after(1500, lambda: step(n + 1))

RES = {}
def after_close(k):
    # the 3-minute poll runs again: a closed message must not come back
    app._messages_arrived()
    app.after(800, lambda: check_back(k))
def check_back(k):
    back = len(fs())
    log.append(f"poll {k + 1}: message back on screen = {back}")
    if back:
        RES["back"] = True
        for w in fs(): w.destroy()
    if k < 2:
        app.after(500, after_close, k + 1)
    else:
        esc_test()
def esc_test():
    # a new message arrives; focus another window (main window), then press Esc
    msgs = json.loads(auth.MESSAGES_FILE.read_text(encoding="utf-8"))
    msgs.append({"id": "esc1", "date": "22-12-2026", "title": "Esc test", "text": "Press Esc", "image": ""})
    auth.MESSAGES_FILE.write_text(json.dumps(msgs), encoding="utf-8")
    app._messages_arrived()
    def press():
        if not hidden:
            app.focus_force()
        u32.keybd_event(0x1B, 0, 0, 0); time.sleep(0.05); u32.keybd_event(0x1B, 0, 2, 0)
        app.after(1200, esc_done)
    app.after(1500, press)
def esc_done():
    left = len(fs())
    log.append(f"after Esc: fullscreen windows={left}")
    import subprocess as sp
    dummy = sp.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    bc_cloud.ALIVE_FILE.write_text(f"{time.time() - 3600:.0f} {dummy.pid}")
    killed = bc_cloud.kill_if_frozen(); time.sleep(1)
    log.append(f"watchdog: frozen process ended={killed} exit={dummy.poll()}")
    bc_cloud.ALIVE_FILE.write_text(f"{time.time():.0f} {dummy.pid}")
    log.append(f"watchdog leaves a live one alone: {not bc_cloud.kill_if_frozen()}")
    ok = (RES.get("clicks") == 1 and not RES.get("back") and left == 0 and LAG["max"] < 2
          and killed and dummy.poll() is not None)
    log.append(f"max main-loop gap {LAG['max']:.2f}s")
    print("\n".join(log)); print("RESULT PASS" if ok else "RESULT FAIL"); sys.stdout.flush(); os._exit(0 if ok else 1)

def start():
    from PIL import Image, ImageDraw
    lockui.POSTERS.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (1200, 1600), "#087BEF"); ImageDraw.Draw(im).rectangle([60, 60, 1140, 1540], outline="white", width=20)
    im.save(lockui.POSTERS / "poster.png")
    lockui.fetch_poster = lambda m: lockui.POSTERS / "poster.png"
    te = "ప్రియమైన వినియోగదారులకు, ఈ నెల లక్ష్యాలను పూర్తి చేయాలి. "
    long1 = ("🚨 **Important** notice\n\n" + te * 6 + "\n\n🎯 **" + te[:20] + "**\n◦ PMSBY – 15\n◦ PMJJBY – 15\n\n⚠️ **" + te[:15] + "**\n"
             + te * 4 + " **KO Code / Services Block** " + te * 3 + "\n\n**No Target – No Continuation of Services.**\n\n**TEAM – TEST**")
    long2 = "Dear BC Partners,\n\n" + "Welcome to **BC Cloud – Your Digital Banking Support Platform!**\n\n" + ("Stay connected with updates and support. " * 8) + "\n\n**Together, Let's Grow!**\n\nBest Regards,\n**BC Cloud Team**"
    msgs = [{"id": "a1", "date": "22-12-2026", "title": "🚨 SBI CSP – December 2026 Target Drive", "text": long1, "image": ""},
            {"id": "a2", "date": "22-12-2026", "title": "🎉 Welcome to BC Cloud!", "text": long2, "image": ""}]
    if len(sys.argv) > 2 and sys.argv[2] == "poster":
        msgs.append({"id": "a3", "date": "22-12-2026", "title": "", "text": "", "image": "poster"})
    auth.MESSAGES_FILE.write_text(json.dumps(msgs), encoding="utf-8")
    app._on_auth(auth.Session("t", "BC10001", "Ravi", "SBI"), "")
    if not hidden:
        app.hide_to_tray() if sys.argv[1] == "closed" else None
    app._messages_arrived()
    app.after(2500, step)

app.after(3000, start)
app.after(60000, lambda: (print(f'max gap {LAG["max"]:.1f}s, last tick {time.time()-LAG["t"]:.1f}s ago'), print("\n".join(log)), print("RESULT TIMEOUT"), (sys.stdout.flush(), os._exit)[1](1)))
app.mainloop()
