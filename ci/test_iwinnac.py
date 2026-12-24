"""Windows CI: iWinNAC of PNB or IDBI through BC Cloud's own updater: install, again, force, remove, install after removing.
test_iwinnac.py <package id> [zip]: without a zip the file comes from the address in the list, as on a CSP's PC."""
import functools, hashlib, http.server, json, logging, subprocess, sys, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
PID = sys.argv[1]
d = dict(next(p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"] if p["id"] == PID))
if len(sys.argv) > 2:
    z = Path(sys.argv[2]).resolve()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(z.parent)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    assert hashlib.sha256(z.read_bytes()).hexdigest() == d["sha256"], "not the file of the list"
    d["url"] = f"http://127.0.0.1:8099/{z.name}"
pkg = up.Package.from_dict(d)
bad = []


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def working(what):
    time.sleep(20)
    s = up.package_status(pkg)
    svc = ps("(Get-Service 'Integra WinNAC' -EA 0 | % { \"$($_.Status) $($_.StartType)\" })")
    web = subprocess.run(["curl.exe", "-sk", "-m", "20", "-o", "NUL", "-w", "%{http_code}", "https://localhost:12030/service"],
                         capture_output=True, text=True).stdout
    check(what, s.state == "Up to date" and svc.startswith("Running") and web not in ("", "000"),
          f"{s.installed} {s.state} | service {svc} | https://localhost:12030/service answers {web}")


check("clean PC: not installed", up.package_status(pkg).state == "Not installed")
before = ps("(Get-Process | ? { $_.MainWindowTitle }).MainWindowTitle -join '; '")
r = up.update_package(pkg)
check("install", r.ok, r.message)
check("no window opened", ps("(Get-Process | ? { $_.MainWindowTitle }).MainWindowTitle -join '; '") == before)
working("works after installing")
r = up.update_package(pkg)
check("second click changes nothing", r.ok and r.message.startswith("Already"), r.message)
r = up.uninstall_package(pkg)
check("remove", r.ok and up.package_status(pkg).state == "Not installed", r.message)
check("service gone", not ps("(Get-Service 'Integra WinNAC' -EA 0).Name"))
r = up.update_package(pkg)
check("install after removing", r.ok, r.message)
working("works after installing again")
for f in up.LOGS.glob(PID + "*"):
    print("LOG", f.name, f.read_text(errors="replace")[-1500:])
sys.exit(1 if bad else 0)
