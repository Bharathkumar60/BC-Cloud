"""CI: Quick Link icons follow the login: none before it, one of each after it, gone after log out; no web address inside;
the agent's own shortcuts are never touched."""
import os, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
tmp = Path(tempfile.mkdtemp()); os.environ["PROGRAMDATA"] = str(tmp / "data"); os.environ["PUBLIC"] = str(tmp / "public")
desk = tmp / "public" / "Desktop"; desk.mkdir(parents=True)
import auth, desklinks, bc_cloud as bc

ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name, extra, flush=True); ok &= bool(cond)

def ls(): return sorted(os.listdir(desk))
ALL = ["SBI BC Portal.lnk", "SBI Kiosk.lnk"]
OWN = ["My SBI.url", "Notes.txt"]
def own_lnk(name, target):
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{desk / name}');$s.TargetPath='{target}';$s.Save()"])

(desk / "My SBI.url").write_text("[InternetShortcut]\r\nURL=https://fi.sbi.bank.in/unifyapp/login/\r\n")
(desk / "Notes.txt").write_text("x")
(desk / "SBI Unify.url").write_text("[InternetShortcut]\r\nURL=https://fi.sbi.bank.in/unifyapp/login/\r\n")
bc.make_quick_link_shortcuts()
check("not logged in: no icons, old SBI Unify gone, own files kept", ls() == OWN, ls())

s = auth.Session("tok", "BC1", "Ravi", "SBI", time.time(), time.time(), must_change=True)
auth.save(s); bc.make_quick_link_shortcuts()
check("default password not changed yet: still no icons", ls() == OWN, ls())
s.must_change = False; auth.save(s); bc.make_quick_link_shortcuts()
check("logged in: one of each", ls() == sorted(ALL + OWN), ls())
WEB = "BC Cloud Website.lnk"                 # made by 1.0.35 and older, removed now
def old_web(ours=True):
    ico = desklinks.ICONS / "link_bc.ico" if ours else Path(r"C:\Windows\notepad.exe")
    desklinks._make_lnk(desk / WEB, r"C:\Windows\System32\cmd.exe", f'/c ""{desklinks.OPEN_CMD}" bc"', ico, "x")
    return WEB in ls()
(desklinks.LINKS / "bc.dat").write_bytes(b"x")
check("an old website icon is there", old_web()); bc.make_quick_link_shortcuts()
check("logged in: website icon removed, SBI Kiosk stays", ls() == sorted(ALL + OWN), ls())
check("...and nothing left to open for it", not (desklinks.LINKS / "bc.dat").exists())
old_web(ours=False); bc.make_quick_link_shortcuts()
check("the CSP's own shortcut with that name is untouched", WEB in ls()); (desk / WEB).unlink()
for f in ALL:
    raw = (desk / f).read_bytes().replace(b"\0", b"").lower()
    check(f"{f}: no web address inside", b"http" not in raw and b"sbi.bank" not in raw and b"open.cmd" in raw)
(desk / ALL[1]).unlink(); bc.make_quick_link_shortcuts()
check("a deleted icon comes back", ALL[1] in ls())
t = time.time(); bc.make_quick_link_shortcuts(); check("nothing to do = quick", time.time() - t < 0.5)
s.last_ok -= 30 * 86400; auth.save(s); bc.make_quick_link_shortcuts()
check("no server contact for long: icons stay", ALL[1] in ls())
check("...but the page needs a login", not auth.may_open(None)); s.last_ok = time.time(); auth.save(s)
check("server down for a short time: page opens", auth.may_open(None))
auth.logout(); bc.make_quick_link_shortcuts()
check("logged out: icons gone, own files kept", ls() == OWN, ls())
old_web(); bc.make_quick_link_shortcuts(); check("logged out: website icon removed too", ls() == OWN, ls())
check("logged out: nothing left to open", not list(desklinks.LINKS.glob("*.dat")) and not list(desklinks.LINKS.glob("*.ok")))

# another bank: its own icons, and SBI's go away; an admin sees the bank picked at the top
def dats(): return sorted(p.stem for p in desklinks.LINKS.glob("*.dat"))
def args_of(p):
    q = tmp / "q.lnk"; q.write_bytes(p.read_bytes())
    return subprocess.run(["powershell", "-NoProfile", "-Command", f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q}');$s.TargetPath+' '+$s.Arguments"], capture_output=True, text=True).stdout.strip()
s.bank = "SBI"; auth.save(s); bc.make_quick_link_shortcuts()
s.bank = "BOB"; auth.save(s); bc.make_quick_link_shortcuts()
check("BOB: only its own icons", ls() == sorted(["BOB Kiosk.lnk"] + OWN) and dats() == ["bobkiosk"], (ls(), dats()))
a_ = args_of(desklinks.LINKS / "bobkiosk.dat")
check("BOB Kiosk opens the whole address", "rundll32" in a_.lower() and a_.endswith("usertype=agent&language=E&stChannelId=1"), a_)
s.bank = "PNB"; auth.save(s); bc.make_quick_link_shortcuts()
check("PNB: only its own icons", ls() == sorted(["PNB Kiosk.lnk"] + OWN), ls())
s.bank = "BOI"; auth.save(s); bc.make_quick_link_shortcuts()
a_ = args_of(desklinks.LINKS / "boikiosk.dat")
check("BOI: only its own icons, and the whole address", ls() == sorted(["BOI Kiosk.lnk"] + OWN) and "bankofindia" in a_ and a_.endswith("usertype=agent&language=E&stChannelId=1"), (ls(), a_))
s.bank = "IDBI"; auth.save(s); bc.make_quick_link_shortcuts()
check("IDBI: only its own icons", ls() == sorted(["IDBI Kiosk.lnk"] + OWN) and dats() == ["idbikiosk"], (ls(), dats()))
a_ = args_of(desklinks.LINKS / "idbikiosk.dat")
check("IDBI Kiosk opens the whole address", a_.endswith('explorer.exe "https://kbs.idbi.bank.in/kiosk3/bclogin#page-top"'), a_)
# explorer has to open an address with "#" (IDBI, PNB) in the browser: ask for such a page on this PC
import http.server, threading
asked = []
class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append(self.path); self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), Page); threading.Thread(target=srv.serve_forever, daemon=True).start()
subprocess.Popen(f'C:\\Windows\\explorer.exe "http://127.0.0.1:{srv.server_port}/kiosk3/bclogin#page-top"')
end = time.time() + 45
while time.time() < end and "/kiosk3/bclogin" not in asked: time.sleep(0.5)
check("explorer opens an address with # in the browser", "/kiosk3/bclogin" in asked, asked)
s.bank = "PNB"; auth.save(s); bc.make_quick_link_shortcuts()
bc.ADMIN_BANK_FILE.write_text('{"bank": "bob"}'); bc.make_quick_link_shortcuts()
check("a CSP does not get the bank the admin picked", "PNB Kiosk.lnk" in ls() and "BOB Kiosk.lnk" not in ls(), ls())
s.bank = "SBI"; s.admin = True; auth.save(s); bc.make_quick_link_shortcuts()
check("admin: icons of the picked bank", "BOB Kiosk.lnk" in ls() and "SBI Kiosk.lnk" not in ls(), ls())
bc.ADMIN_BANK_FILE.unlink(); s.admin = False; auth.save(s); bc.make_quick_link_shortcuts()
check("SBI again: one of each", ls() == sorted(ALL + OWN), ls())
auth.logout(); bc.make_quick_link_shortcuts()

own_lnk("SBI Kiosk.lnk", r"C:\Windows\notepad.exe"); before = (desk / "SBI Kiosk.lnk").read_bytes()
bc.make_quick_link_shortcuts(); auth.save(s); bc.make_quick_link_shortcuts(); auth.logout(); bc.make_quick_link_shortcuts()
check("the agent's own shortcut with the same name is untouched", (desk / "SBI Kiosk.lnk").exists() and (desk / "SBI Kiosk.lnk").read_bytes() == before)
(desk / "SBI Kiosk.lnk").unlink()
# the real window: Log out in the menu takes the icons away
import tkinter.messagebox, updater as up
up.load_manifest = lambda *a, **k: up.Manifest({}, [], [], {}, "none")
auth.resume = lambda url: (auth.load(), ""); auth.verify = lambda url, s: s
bc.messagebox.askyesno = lambda *a, **k: True
auth.save(s); app = bc.App()
def run_until(cond, secs):
    end = time.time() + secs
    while time.time() < end and not cond():
        app.update(); time.sleep(0.05)
    return cond()
check("window opens logged in: icons made", run_until(lambda: set(ALL) <= set(ls()), 60), ls())
s.admin = True; app.session = s; app.logout()          # an admin ID: no permission needed
check("Log out in BC Cloud: icons gone", run_until(lambda: ls() == OWN, 20), ls())
app.destroy()
print("RESULT", "PASS" if ok else "FAIL"); sys.stdout.flush(); os._exit(0 if ok else 1)
