"""CI (Windows + Edge): a notification with a video pops up in front, plays, and always closes:
✕ click, Esc key, and the time limit."""
import base64, ctypes, io, os, sys, tempfile, threading, time
from ctypes import wintypes
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()
import updater as up, kiosk, videomsg
import logging; up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
from PIL import ImageGrab
u32 = ctypes.windll.user32
ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name, flush=True); ok &= bool(cond)

def shot(name):
    im = ImageGrab.grab(); im.thumbnail((1100, 700)); b = io.BytesIO(); im.save(b, "JPEG", quality=70)
    print(f"SHOT-{name}:" + base64.b64encode(b.getvalue()).decode(), flush=True)

def window():
    found = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        n = u32.GetWindowTextLengthW(h)
        if n and u32.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(n + 1); u32.GetWindowTextW(h, b, n + 1)
            if b.value.startswith(videomsg.TITLE):
                found.append(h)
        return True
    u32.EnumWindows(each, 0)
    return found[0] if found else None

def wait(cond, secs):
    t = time.time()
    while time.time() - t < secs:
        if cond():
            return time.time() - t
        time.sleep(0.3)
    return None

check("BC Cloud's local service started", kiosk.start_proxy(lambda: None))
msg = {"id": "v1", "title": "🎬 Test video", "text": "**Video** message test", "image": "https://youtu.be/aqz-KE-bpKQ"}
check("YouTube link seen as a video", videomsg.video_of(msg) == {"y": "aqz-KE-bpKQ"})

def run(name, act, limit=None):
    closed = threading.Event()
    if limit:
        videomsg.VIDEO_MAX_S = limit
    check(f"{name}: window opened", videomsg.show(msg, on_done=closed.set))
    t = wait(lambda: window() is not None, 30)
    check(f"{name}: video window on screen", t is not None)
    time.sleep(8)
    h = window()
    if h:
        ex = u32.GetWindowLongW(h, -20)
        check(f"{name}: in front of other windows (topmost)", ex & 0x8 != 0)
    shot(name)
    act(h)
    t = wait(closed.is_set, (limit or 0) + 15)
    check(f"{name}: closed", t is not None)
    check(f"{name}: window gone", wait(lambda: window() is None, 10) is not None)
    videomsg.VIDEO_MAX_S = 20 * 60

def click_x(h):
    from pywinauto import Desktop
    w = Desktop(backend="uia").window(handle=h)
    b = [c for c in w.descendants(control_type="Button") if c.window_text().strip() in ("✕", "Close (Esc)")]
    print("x buttons found:", len(b), flush=True)
    if b:
        b[0].click_input()
    else:
        r = wintypes.RECT(); u32.GetWindowRect(h, ctypes.byref(r))
        u32.SetCursorPos(r.right - 40, r.top + 60); u32.mouse_event(2, 0, 0, 0, 0); u32.mouse_event(4, 0, 0, 0, 0)

def press_esc(h):
    u32.SetForegroundWindow(h); time.sleep(0.5)
    u32.keybd_event(0x1B, 0, 0, 0); time.sleep(0.05); u32.keybd_event(0x1B, 0, 2, 0)

run("x", click_x)
run("esc", press_esc)
run("timeout", lambda h: None, limit=25)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
