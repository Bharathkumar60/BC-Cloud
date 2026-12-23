"""CI smoke test on Windows: open the real window, show the login screen, log in with a fake
session, open the bell messages (with a poster), the Settings page, and save screenshots."""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()

import updater as up  # noqa: E402
up.load_manifest = lambda *a, **k: up.Manifest({}, [], [], {}, "none")   # no network in the smoke test
import auth  # noqa: E402
import lockui  # noqa: E402
import bc_cloud  # noqa: E402
from PIL import Image, ImageDraw, ImageGrab  # noqa: E402

OUT = Path("screens"); OUT.mkdir(exist_ok=True)
poster = lockui.POSTERS
poster.mkdir(parents=True, exist_ok=True)
im = Image.new("RGB", (1200, 700), "#087BEF")
ImageDraw.Draw(im).rectangle([60, 60, 1140, 640], outline="white", width=12)
im.save(poster / "m2.img", "JPEG")

app = bc_cloud.App()
app.lock_url = "https://script.google.com/macros/s/TEST/exec"
steps = []


def shot(name):
    app.update()
    time.sleep(0.4)
    app.update()
    w = app.msg_win if name == "messages" and app.msg_win else app
    x, y = w.winfo_rootx(), w.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + w.winfo_width(), y + w.winfo_height())).save(OUT / f"{name}.png")
    steps.append(name)


def run():
    app.show_login("Wrong User ID or password")
    shot("login")
    import json
    auth.MESSAGES_FILE.write_text(json.dumps([
        {"id": "m1", "date": "21-12-2026", "title": "Holiday notice", "text": "Kiosk will be closed on 25 December.", "image": ""},
        {"id": "m2", "date": "20-12-2026", "title": "New poster", "text": "", "image": "https://example.invalid/p.jpg"},
    ]), encoding="utf-8")
    app._on_auth(auth.Session("t", "BC10001", "Ravi Kumar", "SBI"), "")
    app.update()
    assert app.overlay is None and not app.locked()
    assert len(app.messages) == 2, app.messages
    shot("dashboard")
    if not (app.msg_win and app.msg_win.winfo_exists()):
        app.open_messages()
    for _ in range(20):
        app.update(); time.sleep(0.1)
    shot("messages")
    app.msg_win.destroy()
    app.route("Settings")
    shot("settings")
    app.geometry("900x560")                                  # the smallest window: every Settings button must still show
    app.update()
    shot("settings-small")
    foot = max(b.winfo_rooty() + b.winfo_height() for b in app.content.winfo_children())
    end = app.content.winfo_rooty() + app.content.winfo_height()
    assert foot <= end, f"Settings is cut off: {foot} > {end}"
    assert "About" not in app.nav and "System Check" in app.nav, list(app.nav)
    print("smoke ok:", steps)
    app.destroy()


app.after(1500, run)
app.after(60000, lambda: (print("smoke TIMEOUT"), os._exit(1)))
app.mainloop()
assert len(steps) == 5, steps
