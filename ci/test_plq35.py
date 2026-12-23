"""Windows CI: the Epson PLQ-35 package through BC Cloud's own updater: install, install again, print to a file, remove.
A real printer is not there: the driver's own output (ESC/P2) shows that Windows can print with it."""
import functools, hashlib, http.server, json, logging, subprocess, sys, threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
NAME = "EPSON PLQ-35 ESC/P2"
z = Path(sys.argv[1]).resolve()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(z.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
d = dict(next(p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"] if p["id"] == "epson-plq35"))
d.update(url=f"http://127.0.0.1:8099/{z.name}", sha256=hashlib.sha256(z.read_bytes()).hexdigest(), testers=[], trial_url="")
pkg = up.Package.from_dict(d)
bad = []


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def state():
    up._DRIVER_CACHE["t"] = 0.0
    return up.package_status(pkg)


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def windows():
    return ps("(Get-Process | ? { $_.MainWindowTitle }).MainWindowTitle -join '; '")


check("clean PC: not installed", not state().installed)
before = windows()
r = up.update_package(pkg); s = state()
check("installed", r.ok and s.state == "Up to date" and s.installed == "1.0.1.0", f"{r.message} | {s.installed} {s.state}")
check("no window opened", windows() == before, windows())
check("Windows knows the driver", ps(f"(Get-PrinterDriver -Name '{NAME}').Name") == NAME)
r = up.update_package(pkg); s = state()
check("installed a second time over it", r.ok and s.state == "Up to date", f"{r.message} | {s.state}")
out = Path(r"C:\plq\out.prn"); out.parent.mkdir(exist_ok=True)
print(ps(f"Add-PrinterPort -Name '{out}'; Add-Printer -Name 'BOB Passbook' -DriverName '{NAME}' -PortName '{out}'; "
         "Add-Printer -Name 'Other Printer' -DriverName 'Microsoft Print To PDF' -PortName 'PORTPROMPT:'; "
         "'01-01-2026 DEPOSIT 500.00' | Out-Printer -Name 'BOB Passbook'; Start-Sleep 20; "
         "Get-Printer | ft Name,DriverName,PrinterStatus | Out-String; Get-PrintJob -PrinterName 'BOB Passbook' | ft | Out-String"))
data = out.read_bytes() if out.exists() else b""
check("a page prints: ESC/P2 data", len(data) > 50 and b"\x1b@" in data, f"{len(data)} bytes, starts {data[:24]!r}")
r = up.uninstall_package(pkg); s = state(); left = ps("(Get-Printer).Name -join ', '")
check("removed, other printers stay", r.ok and not s.installed and "Other Printer" in left and "BOB Passbook" not in left,
      f"{r.message} | {s.installed!r} | {left}")
r = up.update_package(pkg); s = state()
check("installed again after removing", r.ok and s.state == "Up to date", f"{r.message} | {s.state}")
for f in up.LOGS.glob("epson-plq35*"):
    print("LOG", f.name, f.read_text(errors="replace")[-1500:])
sys.exit(1 if bad else 0)
