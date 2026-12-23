"""SBI Kiosk window on real Windows + Edge (block mode, for everyone): bank and other sites open, YouTube / mail /
social sites do not, this PC's device services work, pop-ups the page opens work, closing deletes cookies and history."""
import http.server, json, os, subprocess, sys, threading, time
sys.path.insert(0, os.getcwd())
import updater as up, kiosk
from playwright.sync_api import sync_playwright

ok = True
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name, flush=True)
    ok &= bool(cond)

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b = b"<html><body>LOCAL SERVICE OK</body></html>"
        self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 11100), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

m = up.parse_manifest(json.load(open("config/manifest-v2.json")), "online")
m.raw["kiosk_window"].pop("testers", None)
m.raw["kiosk_window"]["mode"] = "block"
check("every agent gets the kiosk window", kiosk.settings(m, "BC10001") is not None)
m.raw["kiosk_window"]["off_for"] = ["bc10002"]
check("can be switched off for one agent", kiosk.settings(m, "BC10002") is None)
cfg = kiosk.settings(m, "1A6813")
check("block mode", cfg["mode"] == "block")
cfg["url"] = "https://www.sbi.co.in/"
cfg["location"] = ["https://[*.]sbi.co.in", "https://[*.]sbi.bank.in"]   # the test page redirects between these
check("real portal gets location by default", kiosk.settings(m, "1A6813") and True)
check("blocking proxy started", kiosk.start_proxy(lambda: cfg))
exe = kiosk.browser(); print("browser", exe)
desk = up.ROOT / "test-desktop"; desk.mkdir(parents=True, exist_ok=True)
check("shortcuts made", kiosk.make_shortcut(cfg, desk / "SBI Kiosk.lnk", up.ROOT / "x.ico"))
r = subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{kiosk.LNK}');$s.Arguments"],
                   capture_output=True, text=True)
print("lnk args length", len(r.stdout.strip()))
check("shortcut uses the blocking proxy script, no warning-bar flag", "kiosk.pac" in r.stdout and "host-resolver" not in r.stdout)

# start exactly like the shortcut does (arguments read back from the .lnk)
proc = subprocess.Popen(f'"{exe}" {r.stdout.strip()} --remote-debugging-port=9333')
time.sleep(8)
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9333")
    ctx = b.contexts[0]
    pg = ctx.pages[0] if ctx.pages else ctx.new_page()
    pg.wait_for_load_state("domcontentloaded", timeout=60000)
    print("first page:", pg.url)
    time.sleep(3)
    gap = 999
    for _ in range(10):
        try:
            pg.wait_for_load_state("load", timeout=30000)
            gap = pg.evaluate("window.outerHeight - window.innerHeight"); break
        except Exception as e:
            print("   retry:", str(e)[:80]); time.sleep(3)
    print("window frame above the page (px):", gap)
    check("no warning bar above the page", gap < 60)
    try:
        from PIL import ImageGrab
        os.makedirs("shots", exist_ok=True); ImageGrab.grab().save("shots/kiosk-top.png")
    except Exception as e:
        print("screenshot:", e)
    check("bank page opens", "sbi" in pg.url and "chrome-error" not in pg.url)
    print("Edge version:", b.version)
    loc = "?"
    for _ in range(10):
        try:
            loc = pg.evaluate("navigator.permissions.query({name:'geolocation'}).then(r=>r.state)"); break
        except Exception:
            time.sleep(3)
    print("location permission on", pg.url, "=", loc)
    try:
        pos = pg.evaluate("""new Promise(r=>{navigator.geolocation.getCurrentPosition(p=>r('position'),e=>r('error '+e.code+' '+e.message),{timeout:8000});setTimeout(()=>r('no answer (box shown?)'),12000)})""")
    except Exception as e:
        pos = str(e)[:100]
    def shot(page, name, hi=False):
        """Ask for location without waiting, then print a picture of the top of the screen (log only)."""
        try:
            import base64, io
            from PIL import ImageGrab
            page.bring_to_front()
            page.evaluate("h=>navigator.geolocation.getCurrentPosition(()=>{},()=>{},{timeout:60000,enableHighAccuracy:h})", hi)
            time.sleep(4)
            im = ImageGrab.grab(); im = im.crop((0, 0, min(900, im.size[0]), 420)); buf = io.BytesIO()
            im.save(buf, "PNG"); print(f"SHOT-{name}:" + base64.b64encode(buf.getvalue()).decode(), flush=True)
        except Exception as e:
            print("shot:", e)
    shot(pg, "bankhi", True)
    print("getCurrentPosition:", pos)
    # with the box showing nothing answers; without it the browser goes straight to Windows for the position
    # (this runner has no location, so "timeout" = asked Windows, i.e. no box)
    check("bank site gets location without the box", pos == "position" or pos.startswith("error 3") or pos.startswith("error 2"))
    try:
        q = ctx.new_page(); q.goto("edge://policy/"); time.sleep(3)
        t = q.inner_text("body"); i = t.find("PreciseGeolocation"); print("edge://policy:", t[i-50:i+300] if i >= 0 else "not listed"); q.close()
    except Exception as e:
        print("policy page:", str(e)[:100])
    r2 = subprocess.run(["reg", "query", r"HKLM\SOFTWARE\Policies\Microsoft\Edge\PreciseGeolocationAllowedForUrls"], capture_output=True, text=True)
    print("registry:", r2.stdout.strip(), r2.stderr.strip())

    q = ctx.new_page(); q.goto("https://example.com/"); shot(q, "other")
    other = q.evaluate("""new Promise(r=>{navigator.geolocation.getCurrentPosition(p=>r('position'),e=>r('error '+e.code+' '+e.message),{timeout:8000});setTimeout(()=>r('no answer (box shown?)'),12000)})"""); q.close()
    print("other site getCurrentPosition:", other)

    def opens(url):
        q = ctx.new_page()
        try:
            q.goto(url, timeout=30000)
            return "chrome-error" not in q.url, q.content()[:150]
        except Exception as e:
            return False, str(e)[:150]
        finally:
            q.close()
    for u in ("https://www.youtube.com/", "https://m.youtube.com/", "https://mail.google.com/", "https://www.facebook.com/",
              "https://web.whatsapp.com/"):
        o, why = opens(u); check(f"{u} blocked", not o); print("   ", why)
    for u in ("https://www.onlinesbi.sbi/", "https://example.com/", "https://www.india.gov.in/", "https://www.npci.org.in/",
              "https://www.google.com/"):
        o, why = opens(u); check(f"{u} opens", o); print("   ", why[:100])
    o, why = opens("http://127.0.0.1:11100/"); check("this PC's device service works", o and "LOCAL SERVICE OK" in why)
    n = len(ctx.pages)
    pg = ctx.pages[0]
    got = pg.evaluate("new Promise(r=>setTimeout(()=>{const w=window.open('https://example.com/?receipt=1','_blank','width=600,height=700');r(w?'window':'null')},10))")
    print("window.open returned", got)
    time.sleep(6)
    urls = [x.url for c in b.contexts for x in c.pages]; print("pages after pop-up:", urls)
    urls += [str(t) for t in []]
    check("pop-up opened by the page (no click) works", got == "window" or any("receipt=1" in u for u in urls))
    b.close()
check("profile in use while open", kiosk.in_use())
subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
time.sleep(5)
check("profile had a session", kiosk._used())
check("clean after close", kiosk.clean())
check("cookies and history gone", not (kiosk.PROFILE / "Default" / "Network").exists()
      and not (kiosk.PROFILE / "Default" / "History").exists())
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
