"""Windows CI: the Epson PLQ-22 package through BC Cloud's own updater: install, install again, remove, and change
between PLQ-22 and PLQ-50 (both use the same Epson setup program). A real printer is not there."""
import functools, hashlib, http.server, json, logging, subprocess, sys, threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
z = Path(sys.argv[1]).resolve()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(z.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
data = {p["id"]: p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"]}
plq22 = up.Package.from_dict(dict(data["epson-plq20"], url=f"http://127.0.0.1:8099/{z.name}", sha256=hashlib.sha256(z.read_bytes()).hexdigest()))
plq50 = up.Package.from_dict(data["epson-plq50"])
bad = []


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def on(pkg):
    return bool(up.package_status(pkg).installed)


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def names():
    return [f"{a.name} {a.version}" for a in up.list_installed_apps() if "plq" in a.name.lower() or "epson" in a.name.lower()]


def windows():
    return ps("(Get-Process | ? { $_.MainWindowTitle }).MainWindowTitle -join '; '")


# PeriServices 1.1.84 puts these two files there on every SBI PC
b = Path(r"C:\TCSKioskPinpad\bin"); b.mkdir(parents=True, exist_ok=True)
(b / "settings.ini").write_text("PLQ30:B9-B5\nPLQ22:42-F6\n"); (b / "PLQ20W32.dll").write_bytes(b"peri")
before = windows()
check("clean PC: neither is installed", not on(plq22) and not on(plq50), names())
r = up.update_package(plq22)
check("PLQ-22 installed", r.ok and on(plq22), f"{r.message} | {names()}")
check("PLQ-50 does not look installed", not on(plq50))
check("no window opened", windows() == before, windows())
check("PeriServices files not touched", (b / "PLQ20W32.dll").read_bytes() == b"peri")
r = up.update_package(plq22)
check("installed a second time over it", r.ok and on(plq22), r.message)
r = up.uninstall_package(plq22)
check("removed", r.ok and not on(plq22), f"{r.message} | {names()}")
r = up.update_package(plq50)
check("PLQ-50 still installs", r.ok and on(plq50) and not on(plq22), f"{r.message} | {names()}")
r = up.update_package(plq22)
check("PLQ-22 over PLQ-50", r.ok and on(plq22) and not on(plq50), f"{r.message} | {names()}")
r = up.update_package(plq50)
check("PLQ-50 over PLQ-22", r.ok and on(plq50) and not on(plq22), f"{r.message} | {names()}")
check("no window opened at the end", windows() == before, windows())
for f in up.LOGS.glob("epson-plq*"):
    print("LOG", f.name, f.read_text(errors="replace")[-1500:])
sys.exit(1 if bad else 0)
