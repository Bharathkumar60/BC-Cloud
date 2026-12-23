"""CI (Windows): the admin message screen can never trap the CSP.
  countdown  - nobody clicks: it closes by itself after 15 s
  nodestroy  - Tk fails to destroy the screen: it is hidden anyway and removed by the 5 s sweep
  hang       - BC Cloud's window stops responding with the message up: the watchdog ends it (exit 3)"""
import ctypes, json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PROGRAMDATA"] = tempfile.mkdtemp()
import updater as up
up.load_manifest = lambda *a, **k: up.Manifest({}, [], [], {}, "none")
import auth, lockui, bc_cloud
import tkinter as tk
auth.fetch_messages = lambda url: auth.cached_messages()
auth.verify = lambda url, s: s
mode = sys.argv[1]
app = bc_cloud.App(hidden=True)
app.lock_url = "https://bc-cloud-test.invalid/exec"
t0 = {}

def fs():
    return [w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "BC Cloud message"]

def visible():
    return [w for w in fs() if w.winfo_exists() and w.winfo_viewable()]

def done(ok, why):
    print(f"{mode}: {why}"); print("RESULT PASS" if ok else "RESULT FAIL"); sys.stdout.flush(); os._exit(0 if ok else 1)

def start():
    auth.MESSAGES_FILE.write_text(json.dumps([{"id": "m-" + mode, "date": "23-12-2026", "title": "Test",
                                                "text": "Nobody clicks", "image": ""}]), encoding="utf-8")
    app._on_auth(auth.Session("t", "BC10001", "Ravi", "SBI"), "")
    if mode == "nodestroy":
        tk.Toplevel.destroy = lambda self: (_ for _ in ()).throw(tk.TclError("simulated destroy failure")) \
            if self.title() == "BC Cloud message" and not getattr(self, "_swept", False) else tk.BaseWidget.destroy(self)
    app._messages_arrived()
    t0["t"] = time.time()
    print("on screen:", len(visible()), flush=True)
    if mode == "hang":
        app.after(5000, lambda: (print("main thread now frozen (message still up)", flush=True), time.sleep(120)))
    app.after(1000, watch)

def watch():
    el = time.time() - t0["t"]
    if mode == "countdown" and not fs():
        done(14 <= el <= 18, f"closed by itself after {el:.1f} s")
    if mode == "nodestroy":
        if not visible() and "hidden" not in t0:
            t0["hidden"] = el; print(f"hidden after {el:.1f} s (destroy failed)", flush=True)
            for w in fs():
                w._swept = True                       # from now on destroy works again, like the sweep's retry
        if "hidden" in t0 and not fs():
            done(t0["hidden"] < 18 and not app.fs_open, f"hidden at {t0['hidden']:.1f} s, removed by sweep at {el:.1f} s, fs_open={app.fs_open}")
    if el > 60:
        done(False, f"still on screen after {el:.0f} s, windows={len(fs())} visible={len(visible())}")
    app.after(500, watch)

app.after(2000, start)
app.mainloop()
