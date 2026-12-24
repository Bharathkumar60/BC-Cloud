"""CI on a throw-away Windows PC: installhelp.py with real setups that fail and real ones that work. Publishes nothing."""
import dataclasses
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import device_serial  # noqa: E402
import devices  # noqa: E402
import installhelp as ih  # noqa: E402
import updater as up  # noqa: E402

up.setup_logging()
PK = {p.id: p for p in up.load_manifest(Path("config/manifest-v2.json")).packages}
bad = []


def check(label, ok, info=""):
    print(f"RESULT {'PASS' if ok else 'FAIL'} | {label} | {info}", flush=True)
    if not ok:
        bad.append(label)


def install(pkg):
    said, t = [], time.time()
    o = ih.install(pkg, said.append)
    print(f"  {pkg.id}: ok={o.result.ok} reason={o.reason} {time.time() - t:.0f}s\n  said: {said}\n  admin: {o.detail}\n  csp: {o.advice}", flush=True)
    return o, said


usb = device_serial.usb_ids()                             # the test PC is virtual: it may have no USB at all
print("USB names:", usb[:4], devices.look({"ch341", "l1rd"}), flush=True)
check("Windows gives the device names", len(device_serial.usb_ids("ROOT")) > 3, device_serial.usb_ids("ROOT")[:3])
check("no USB: nothing is said to be unplugged", bool(usb) or devices.look({"ch341"}) == {})
boot = ih._boot_time()
check("time of the last start", 0 < time.time() - boot < 86400 * 3, f"{(time.time() - boot) / 60:.0f} min ago")
print("restart pending on this PC:", ih.restart_pending(), flush=True)
real = ih.restart_pending
ih.restart_pending = lambda: False                       # the test PC may wait for one; it must not hide the second try

POLICY = r"HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell"
subprocess.run(["reg", "add", POLICY, "/v", "EnableScripts", "/t", "REG_DWORD", "/d", "0", "/f"], check=True)
script = dataclasses.replace(PK["mantra-iris"], id="policy-test")
o, _ = install(script)
check("PowerShell blocked by policy", o.reason == "blocked" and "cannot be loaded" in o.detail, o.detail)
subprocess.run(["reg", "delete", POLICY, "/f"], check=True)

WRONG = ["TARGETDIR=Q:\\no", "INSTALLDIR=Q:\\no", "INSTALLFOLDER=Q:\\no"]
run = up.run
up.run = lambda cmd, *a, **k: run([*cmd, *WRONG] if "/passive" in cmd else cmd, *a, **k)      # its second way must fail too
o, said = install(dataclasses.replace(PK["periservices"], silent_args=" ".join(["/qn", "/norestart", *WRONG]), id="peri-test"))
up.run = run
check("MSI failure says why", o.reason == "failed" and "code 1603" in o.detail and len(o.detail.split(" · ")) >= 4, o.detail)
o, said = install(dataclasses.replace(PK["l1rd"], sha256="0" * 64, id="damaged-test"))
check("wrong file: tried twice", o.reason == "damaged" and "2 tries" in o.detail, o.detail)
o, _ = install(dataclasses.replace(PK["l1rd"], url="https://github.com/Bharathkumar60/BC-Cloud/releases/download/none/none.exe", id="gone-test"))
check("file is not there", o.reason == "download" and "404" in o.detail, o.detail)

for pid in ("ch341", "l1rd"):
    o, _ = install(PK[pid])
    check(f"{pid} installs", o.result.ok, o.result.message)
check("Inno Setup writes its log", (up.LOGS / "l1rd-install.log").exists(), ih.log_lines(PK["l1rd"], 0))

ih.note_restart()
check("restart is remembered", real())
print("FAILED: " + ", ".join(bad) if bad else "ALL OK")
sys.exit(1 if bad else 0)
