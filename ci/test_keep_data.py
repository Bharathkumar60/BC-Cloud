"""An update must not ask the CSP again: the login and "My devices" saved by an older BC Cloud stay.
    python ci/test_keep_data.py <folder with the older source>
The older code writes its files in one process, the new window starts on them in another."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRITE = """
import sys, time; sys.path.insert(0, sys.argv[1])
import updater as up, auth
up.save_my_devices({"l1rd", "morphoagent", "tvs-speed40plus"})
now = time.time()
auth.save(auth.Session("tok", "BC10001", "Ravi Kumar", "SBI", now, now, False))
auth.lock_url({"auth_url": "https://script.google.com/macros/s/TEST/exec"})
print("old version", up.DISPLAY_VERSION, "wrote", sorted(p.name for p in up.ROOT.iterdir() if p.is_file()))
"""


def new() -> None:
    sys.path.insert(0, str(ROOT))
    import json
    import updater as up
    up.load_manifest = lambda *a, **k: up.parse_manifest(json.loads((ROOT / "config/manifest-v2.json").read_text("utf-8")), "online")
    up.app_update_available = lambda m: False
    import auth
    auth.verify = lambda url, s: s
    auth.fetch_messages = lambda url: None
    auth.flush_events = lambda *a, **k: None
    import bc_cloud
    import lockui
    asked = []
    lockui.choose_devices = lambda *a, **k: asked.append("devices")
    app = bc_cloud.App()
    end = time.time() + 45
    while time.time() < end and not (app.session and app.manifest and not app.busy):
        app.update()
        time.sleep(0.05)
    t = time.time() + 3                                  # the device question would come within a second
    while time.time() < t:
        app.update()
        time.sleep(0.05)
    print("new version", up.DISPLAY_VERSION, "session", app.session and app.session.user_id, "login page", bool(app.overlay),
          "devices", sorted(up.my_devices() or []), "asked", asked)
    ok = app.session and app.session.user_id == "BC10001" and not app.overlay and not asked and \
        up.my_devices() == {"l1rd", "morphoagent", "tvs-speed40plus"}
    print("PASS" if ok else "FAIL")
    sys.stdout.flush()
    os._exit(0 if ok else 1)


if __name__ == "__main__":
    if sys.argv[1] == "--new":
        new()
    env = dict(os.environ, PROGRAMDATA=tempfile.mkdtemp())
    subprocess.run([sys.executable, "-c", WRITE, sys.argv[1]], env=env, check=True)
    sys.exit(subprocess.run([sys.executable, __file__, "--new"], env=env).returncode)
