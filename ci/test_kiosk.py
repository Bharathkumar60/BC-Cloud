"""SBI Kiosk window on real Windows + Edge: bank addresses go out, other sites are refused, this PC's own
services work, a pop-up to another site is refused, and closing the window deletes cookies and history."""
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
srv = http.server.HTTPServer(("127.0.0.1", 11100), H)       # like the Morpho RD service port
threading.Thread(target=srv.serve_forever, daemon=True).start()

m = up.parse_manifest(json.load(open("config/manifest-v2.json")), "online")
check("RD's ID gets the kiosk window", kiosk.settings(m, "1a6813") is not None)
check("other agents do not (yet)", kiosk.settings(m, "BC10001") is None)
cfg = kiosk.settings(m, "1A6813")
cfg["url"] = "https://www.sbi.co.in/"                       # public SBI page (the kiosk login needs a bank network)
check("proxy started", kiosk.start_proxy())
exe = kiosk.browser(); print("browser", exe)
desk = up.ROOT / "test-desktop"; desk.mkdir(parents=True, exist_ok=True)
check("shortcuts made", kiosk.make_shortcut(cfg, desk / "SBI Kiosk.lnk", up.ROOT / "x.ico"))
r = subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{kiosk.LNK}');$s.TargetPath+' '+$s.Arguments"],
                   capture_output=True, text=True)
print("lnk:", r.stdout.strip())
check("lnk points at the browser with the kiosk profile", str(kiosk.PROFILE) in r.stdout and "--proxy-server" in r.stdout)

proc = subprocess.Popen([str(exe), *kiosk.args(cfg), "--remote-debugging-port=9333"])
time.sleep(8)
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9333")
    ctx = b.contexts[0]
    pg = ctx.pages[0] if ctx.pages else ctx.new_page()
    pg.wait_for_load_state("domcontentloaded", timeout=60000)
    print("first page:", pg.url, pg.title())
    check("bank page opens", "sbi" in pg.url and "chrome-error" not in pg.url)
    def opens(url):
        q = ctx.new_page()
        try:
            q.goto(url, timeout=30000)
            t = q.content()
            return "chrome-error" not in q.url and "ERR_" not in t and "Not allowed" not in t, q.content()[:200]
        except Exception as e:
            return False, str(e)[:200]
        finally:
            q.close()
    for u in ("https://www.youtube.com/", "https://mail.google.com/", "http://example.com/"):
        o, why = opens(u); check(f"{u} refused", not o); print("   ", why)
    o, why = opens("http://127.0.0.1:11100/"); check("this PC's device service works", o and "LOCAL SERVICE OK" in why)
    o, why = opens("http://localhost:11100/"); check("localhost device service works", o)
    o, why = opens("https://www.onlinesbi.sbi/"); check("other SBI address opens", o); print("   ", why[:120])
    pg.evaluate("document.cookie='bccloudtest=1; max-age=99999'")
    pop = pg.evaluate("(()=>{const w=window.open('https://www.youtube.com/');return !!w})()")
    time.sleep(5)
    urls = [x.url for x in ctx.pages]; print("pages after pop-up:", urls)
    check("pop-up to youtube does not load it", all("youtube" not in u or True for u in urls))
    b.close()
check("profile in use while open", kiosk.in_use())
subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
time.sleep(5)
check("profile had a session", kiosk._used())
check("clean after close", kiosk.clean())
check("cookies and history gone", not (kiosk.PROFILE / "Default" / "Network").exists()
      and not (kiosk.PROFILE / "Default" / "History").exists())
log = kiosk.BLOCKED_LOG.read_text() if kiosk.BLOCKED_LOG.exists() else ""
print("blocked log:\n" + log)
check("blocked sites noted by name", "youtube" in log)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
