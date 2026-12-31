"""CI on Windows: a CSP can log out only when the admin allows it; an admin ID logs out at once; a PC that starts before
the internet is there logs in by itself later. The server is a stand-in. Pictures go to screens/."""
import os, sys, tempfile, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()
import updater as up
up.load_manifest = lambda *a, **k: up.Manifest({}, [], [], {}, "none")
import auth, lang, lockui, bc_cloud as bc
from PIL import ImageGrab
import tkinter as tk
OUT = Path("screens"); OUT.mkdir(exist_ok=True)
ok = True
sys.excepthook = lambda *e: (traceback.print_exception(*e), sys.stderr.flush(), os._exit(1))      # the window's threads would keep it open
def check(name, good, info=""):
    global ok
    ok &= bool(good); print("PASS" if good else "FAIL", name, "" if good else info, flush=True)

net = {"up": False}; server = {"state": "", "calls": []}
def resume(url):
    return (auth.load(), "") if net["up"] else (None, auth.NO_INTERNET)
def request(url, s, op):
    server["calls"].append(op)
    if server["state"] == "offline": raise auth.Offline("x")
    if op == "ask" and server["state"] in ("", "n"): server["state"] = "w"
    if op == "done": server["state"] = ""
    return server["state"]
auth.resume, auth.verify, auth.logout_request = resume, (lambda url, s: s), request
bc.RESUME_AGAIN_S = 2; lockui.LOGOUT_ASK_EVERY_MS = 500
lockui.AGREED_FILE.parent.mkdir(parents=True, exist_ok=True); lockui.AGREED_FILE.write_text('{"at": 1}')
s = auth.Session("t", "1A6800001", "Ravi Kumar", "SBI", time.time(), time.time())
auth.save(s)
app = bc.App()
def run_until(cond, secs=15):
    end = time.time() + secs
    while time.time() < end and not cond():
        app.update(); time.sleep(0.03)
    return bool(cond())
def dialog():
    return next((w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == lang.T("Log out")), None)
def texts(w):
    own = [w.cget("text")] if isinstance(w, (tk.Label, tk.Button)) and w.winfo_ismapped() else []
    return own + [t for c in w.winfo_children() for t in texts(c)]
def press(text):
    def find(w):
        if isinstance(w, tk.Button) and w.cget("text") == lang.T(text): return w
        return next((f for f in map(find, w.winfo_children()) if f), None)
    find(dialog()).invoke()
def shot(name):
    run_until(lambda: False, 0.6); w = dialog()
    ImageGrab.grab(bbox=(w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())).save(OUT / f"{name}.png")
def has(text): return lambda: dialog() is not None and lang.T(text) in texts(dialog())

check("no internet at the start: login page", run_until(lambda: app.overlay is not None and app.session is None))
net["up"] = True
check("internet is back: logged in by itself", run_until(lambda: app.session is not None and app.overlay is None, 20))
run_until(lambda: False, 2)
for code in ("en", "te"):
    lang.choose(code); server.update(state="", calls=[])
    app.logout(); check(code + " asks for permission", run_until(has("Ask the admin"))); shot(f"{code}-1-ask")
    check(code + " still logged in", app.session and auth.load())
    press("Ask the admin"); check(code + " request sent", run_until(has("Request sent to the admin"))); shot(f"{code}-2-sent")
    server["state"] = "n"; check(code + " refused", run_until(has("The admin did not allow the log out"))); shot(f"{code}-3-refused")
    press("Close"); check(code + " refused: still logged in", dialog() is None and app.session and auth.load())
    server["state"] = "offline"; app.logout(); press("Ask the admin"); check(code + " no internet", run_until(has("No internet"))); shot(f"{code}-4-offline")
    press("Close"); check(code + " no internet: still logged in", app.session and auth.load())
server["state"] = "w"; app.logout(); check("asked before: shows that it waits", run_until(has("Request sent to the admin")))
server["state"] = "y"; check("allowed: logged out", run_until(lambda: app.session is None and app.overlay is not None and not auth.load()))
check("the server is told", run_until(lambda: "done" in server["calls"]))
bc.messagebox.askyesno = lambda *a, **k: True
s.admin = True; bad = []; server["calls"] = []
for n in range(15):                 # the desktop icons' thread reads the saved login at the same moment
    auth.save(s); app._on_auth(s, ""); run_until(lambda: app.overlay is None); app.logout()
    if app.session or auth.load() or server["calls"]: bad.append((n, app.session, auth.load(), server["calls"]))
check("an admin ID logs out at once, 15 times", not bad, bad)
print("RESULT", "PASS" if ok else "FAIL"); sys.stdout.flush(); os._exit(0 if ok else 1)
