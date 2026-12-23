"""SBI Kiosk window on real Windows + Edge: the CSP presses "Allow" on the location box once; after the window is
closed and cleaned (cookies and history gone) the box does not come back for SBI, but still shows for other sites."""
import base64, io, json, os, subprocess, sys, time
sys.path.insert(0, os.getcwd())
import updater as up, kiosk
from playwright.sync_api import sync_playwright
from PIL import ImageGrab

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name, flush=True)
    ok &= bool(cond)

def shot(name):
    im = ImageGrab.grab().crop((0, 0, 900, 420)); buf = io.BytesIO(); im.save(buf, "PNG")
    print(f"SHOT-{name}:" + base64.b64encode(buf.getvalue()).decode(), flush=True)

def allow_button():
    """The Allow button of Edge's location box (Windows accessibility), or None."""
    from pywinauto import Desktop
    for w in Desktop(backend="uia").windows():
        try:
            for b in w.descendants(control_type="Button"):
                if b.window_text().strip() in ("Allow", "Allow while visiting the site"):
                    return b
        except Exception:
            pass
    return None

m = up.parse_manifest(json.load(open("config/manifest-v2.json")), "online")
m.raw["kiosk_window"].pop("testers", None); m.raw["kiosk_window"]["mode"] = "block"
cfg = kiosk.settings(m, "1A6813"); cfg["url"] = "https://www.sbi.co.in/"
kiosk.start_proxy(lambda: cfg)
desk = up.ROOT / "test-desktop"; desk.mkdir(parents=True, exist_ok=True)
kiosk.make_shortcut(cfg, desk / "SBI Kiosk.lnk", up.ROOT / "x.ico")
args = subprocess.run(["powershell", "-NoProfile", "-Command",
                       f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{kiosk.LNK}');$s.Arguments"],
                      capture_output=True, text=True).stdout.strip()
exe = kiosk.browser()

def session(n, press_allow):
    proc = subprocess.Popen(f'"{exe}" {args} --remote-debugging-port=9333')
    time.sleep(8)
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp("http://127.0.0.1:9333")
        ctx = b.contexts[0]
        pg = ctx.pages[0]
        for _ in range(10):
            try:
                pg.wait_for_load_state("load", timeout=30000)
                pg.evaluate("navigator.geolocation.getCurrentPosition(()=>{},()=>{},{timeout:60000})"); break
            except Exception:
                time.sleep(3)
        print(f"session {n}: {pg.url}")
        time.sleep(4); shot(f"s{n}")
        btn = allow_button()
        print(f"session {n}: Allow button on screen: {bool(btn)}")
        if press_allow:
            check("first time: SBI shows the location box", btn is not None)
            if btn:
                btn.click_input(); time.sleep(2)
            pg.goto("https://example.com/?cookie-test"); pg.evaluate("document.cookie='bc=1; max-age=99999'")
        else:
            check("after closing and cleaning: SBI does not show the box again", btn is None)
            q = ctx.new_page(); q.goto("https://example.com/")
            q.evaluate("navigator.geolocation.getCurrentPosition(()=>{},()=>{},{timeout:60000})")
            time.sleep(4); shot("other")
            check("other sites still show the box", allow_button() is not None)
            check("cookies were cleared", "bc=1" not in q.evaluate("document.cookie"))
        try:
            b.close()
        except Exception:
            pass
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    time.sleep(5)

kiosk.clean()
session(1, True)
pj = json.loads((kiosk.PROFILE / "Default" / "Preferences").read_text("utf-8"))
print("stored by Edge:", {k: v for k, v in pj.get("profile", {}).get("content_settings", {}).get("exceptions", {}).items() if "geo" in k})
check("clean after close", kiosk.clean())
check("history gone", not (kiosk.PROFILE / "Default" / "History").exists())
print("kept:", (kiosk.PROFILE / "Default" / "Preferences").read_text("utf-8")[:600])
session(2, False)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
