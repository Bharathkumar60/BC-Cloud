"""CI on Windows, real bank software: SBI Kiosk opens only when the GPS driver, PeriServices and the RD service are there.
A PC with nothing on it (as RD's own) -> not opened; "Install now" installs all three -> it opens; services stopped or
disabled -> they are started, then it opens; a service that cannot start -> not opened, Reinstall puts it right;
no fingerprint device picked -> not opened. Pictures in screens/."""
import os
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()

import json  # noqa: E402
import updater as up  # noqa: E402
up.load_manifest = lambda *a, **k: up.parse_manifest(json.loads((ROOT / "config/manifest-v2.json").read_text("utf-8")), "online")
up.app_update_available = lambda m: False
import auth  # noqa: E402
auth.fetch_messages = lambda url: None
auth.flush_events = lambda *a, **k: None
import bc_cloud  # noqa: E402
import kioskgate  # noqa: E402
import lang  # noqa: E402
import svcwatch as sw  # noqa: E402
from PIL import ImageGrab  # noqa: E402

sw.Watcher.tick = lambda self: []            # here only the kiosk check may start services
bc_cloud.App.ask_rating = lambda self: None
bc_cloud.App._check_login = lambda self, m: None
OUT = Path("screens")
OUT.mkdir(exist_ok=True)
PERI, RD = "PinpadService", "MantraMFS110AVDM"
failed, opened = [], []
up.save_my_devices(["epson-plq50", "tvs-speed40plus"])      # an old answer, as on RD's PC
app = bc_cloud.App()
app.lock_url = ""
if app.overlay:
    app.overlay.destroy()
    app.overlay = None
    app._compact(False)
win = app.gate.win


def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text, flush=True)
    if not ok:
        failed.append(text)


def pump(cond, seconds):
    t = time.time()
    while time.time() - t < seconds:
        app.update()
        if cond():
            return round(time.time() - t, 1) or 0.1
        time.sleep(0.05)
    return 0


def shot(name, w=None):
    w = w or app
    w.lift()
    pump(lambda: False, 0.6)
    x, y = w.winfo_rootx(), w.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + w.winfo_width(), y + w.winfo_height())).save(OUT / f"{name}.png")


def texts(w):
    out = []
    for c in w.winfo_children():
        try:
            out.append(str(c.cget("text")))
        except Exception:  # noqa: BLE001
            pass
        out += texts(c)
    return out


def button(w, text):
    for c in w.winfo_children():
        if c.winfo_class() == "Button" and c.cget("text") == text:
            return c
        b = button(c, text)
        if b:
            return b
    return None


def box():
    b = app.gate.box
    return b if b is not None and b.winfo_exists() else None


def click():
    opened.clear()
    app.gate.open(lambda started: opened.append(started))


def sc(*a):
    subprocess.run(["sc.exe", *a], capture_output=True)


def stop(name):
    sc("stop", name)
    return pump(lambda: win.state(name) == sw.STOPPED, 40)


def run():
    pump(lambda: app.manifest and not app.busy, 60)
    # 0. RD's own User ID on a PC without any bank software
    app.session = auth.Session("t", "RD", "RD", "SBI", admin=True)
    click()
    s = pump(lambda: opened, 10)
    check(s and box() is None, f"admin, nothing installed: opened after {s} s, no window")
    app.session = None                       # a made-up login must not stay: the next check asks the real server
    # 1. nothing installed, and no fingerprint device picked
    click()
    check(pump(box, 30), "nothing installed: the window comes")
    t = " | ".join(texts(box()))
    check(all(x in t for x in ("GPS Driver", "PeriServices", "Fingerprint device")), f"it names all three: {t}")
    shot("gate-1-not-chosen", box())
    pump(lambda: False, 10)
    check(not opened, "SBI Kiosk did not open")
    # 2. the device is chosen: Mantra (its service runs without a device, so it can be tested here)
    app.choose_devices = lambda first_time=False: up.save_my_devices(["mantra-l1rd"], {"Fingerprint device"})
    button(box(), "Choose fingerprint device").invoke()
    check(pump(lambda: box() and button(box(), "Install now"), 30), "device chosen: Install now")
    shot("gate-2-missing-english", box())
    lang.choose("te")
    app.gate.show(app.gate._look(), app.gate.installed, "ask")
    shot("gate-2-missing-telugu", box())
    lang.choose("en")
    click()
    pump(lambda: box() and button(box(), "Install now"), 30)
    pump(lambda: not app.busy, 60)
    button(box(), "Install now").invoke()
    s = pump(lambda: opened, 420)
    check(s, f"all three installed, then SBI Kiosk opened by itself after {s} s")
    if app.install_win and app.install_win.winfo_exists():
        app.install_win.destroy()
    pump(lambda: not app.busy, 60)
    pump(lambda: win.state(RD) == sw.RUNNING and win.state(PERI) == sw.RUNNING, 60)
    # 3. all running
    click()
    s = pump(lambda: opened, 30)
    check(s and s < 6, f"all running: opened after {s} s")
    # 4. both stopped
    check(stop(PERI) and stop(RD), "both services stopped")
    click()
    s = pump(lambda: opened, 60)
    check(s, f"both started, then opened after {s} s")
    check(opened == [True] and win.state(PERI) == sw.RUNNING and win.state(RD) == sw.RUNNING, "both run")
    check(pump(lambda: box() is None, 3), "the window is gone")       # closed by the main loop
    # 5. set to Disabled in Windows
    sc("config", PERI, "start=", "disabled")
    stop(PERI)
    click()
    s = pump(lambda: opened, 60)
    check(s and win.state(PERI) == sw.RUNNING, f"disabled service switched on again, opened after {s} s")
    # 6. broken: its program cannot start
    stop(PERI)
    sc("config", PERI, "binPath=", r"C:\nothing\there.exe")
    click()
    check(pump(lambda: box() and button(box(), "Reinstall"), 60), "PeriServices cannot start: the window stays")
    check(not opened and button(box(), "Open anyway") is None, "SBI Kiosk did not open, and there is no way around it")
    shot("gate-3-failed", box())
    pump(lambda: not app.busy, 60)
    button(box(), "Reinstall").invoke()
    s = pump(lambda: opened, 420)
    check(s and win.state(PERI) == sw.RUNNING, f"Reinstall put it right, SBI Kiosk opened after {s} s")
    if app.install_win and app.install_win.winfo_exists():
        app.install_win.destroy()
    pump(lambda: not app.busy, 60)
    # 7. "Not available" as fingerprint device, and no RD service on the PC
    up.save_my_devices([], {"Fingerprint device"})
    real, kioskgate.rd_services = kioskgate.rd_services, lambda: []
    click()
    check(pump(box, 30) and button(box(), "Choose fingerprint device"), "Not available: the window asks for the device")
    pump(lambda: False, 5)
    check(not opened, "SBI Kiosk did not open")
    kioskgate.rd_services = real
    app.gate.close()
    up.save_my_devices(["l1rd", "morphoagent"], {"Fingerprint device"})
    # 8. serial number at the top
    import device_serial
    root = device_serial.usb_ids("ROOT")     # a cloud PC has no USB devices, the same question for another kind
    check(root and all(i.upper().startswith("ROOT\\") for i in root), f"Windows gives the device names: {root[:3]}")
    device_serial.current = lambda: "2325I007910"
    app._serial_tick()
    if app.overlay:
        app.overlay.destroy()
        app.overlay = None
        app._compact(False)
    app.session = auth.Session("t", "1A680001", "Ravi Kumar", "SBI")
    app._show_user()
    app.route("Profile")
    shot("serial-english")
    app.set_language("te")
    shot("serial-telugu")
    app.geometry("900x560")
    shot("serial-small-window")
    button(app.content, lang.T("Copy")).invoke()
    check(app.clipboard_get() == "2325I007910", "Copy puts the serial number on the clipboard")


def main():
    try:
        run()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        failed.append("error")
    print((up.LOGS / "bc_cloud.log").read_text("utf-8", "replace")[-3000:])
    print("RESULT", "FAIL " + "; ".join(failed) if failed else "PASS", flush=True)
    os._exit(1 if failed else 0)


app.after(1000, main)
app.mainloop()
