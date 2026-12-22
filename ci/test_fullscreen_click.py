"""CI: full-screen admin messages close with real mouse clicks on the X (window open and hidden by the clock)."""
import ctypes, json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()
import updater as up
up.load_manifest = lambda *a, **k: up.Manifest({}, [], [], {}, "none")
import auth, lockui, bc_cloud
u32 = ctypes.windll.user32
hidden = sys.argv[1] == "hidden"
app = bc_cloud.App(hidden=hidden)
app.lock_url = "https://script.google.com/macros/s/TEST/exec"
log = []

def click(w):
    x = w.winfo_rootx() + w.winfo_width() // 2; y = w.winfo_rooty() + w.winfo_height() // 2
    u32.SetCursorPos(x, y); time.sleep(0.2)
    u32.mouse_event(2, 0, 0, 0, 0); time.sleep(0.05); u32.mouse_event(4, 0, 0, 0, 0)
    log.append(f"clicked {x},{y}")

def fs():
    return [w for w in app.winfo_children() if isinstance(w, __import__('tkinter').Toplevel) and w.title() == "BC Cloud message"]

def xbtn(win):
    import tkinter as tk
    return [c for c in win.winfo_children() if isinstance(c, tk.Button)][0]

def step(n=0):
    wins = fs()
    log.append(f"step {n}: fullscreen windows={len(wins)} grab={app.grab_current()}")
    if not wins:
        print("\n".join(log)); print("RESULT PASS" if n == 1 else "RESULT FAIL"); (sys.stdout.flush(), os._exit)[1](0 if n == 1 else 1)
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

def start():
    from PIL import Image, ImageDraw
    lockui.POSTERS.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (1200, 1600), "#087BEF"); ImageDraw.Draw(im).rectangle([60, 60, 1140, 1540], outline="white", width=20)
    im.save(lockui.POSTERS / "poster.png")
    lockui.fetch_poster = lambda m: lockui.POSTERS / "poster.png"
    auth.MESSAGES_FILE.write_text(json.dumps([
        {"id": "a1", "date": "22-12-2026", "title": "First **bold** message", "text": "Dear VLEs,\nComplete the **SSS Weekly Targets** this month.\n**No Target - No Continuation of Services.**", "image": ""},
        {"id": "a2", "date": "22-12-2026", "title": "", "text": "", "image": "poster"}]), encoding="utf-8")
    app._on_auth(auth.Session("t", "BC10001", "Ravi", "SBI"), "")
    if not hidden:
        app.hide_to_tray() if sys.argv[1] == "closed" else None
    app._messages_arrived()
    app.after(2500, step)

app.after(3000, start)
app.after(60000, lambda: (print("\n".join(log)), print("RESULT TIMEOUT"), (sys.stdout.flush(), os._exit)[1](1)))
app.mainloop()
