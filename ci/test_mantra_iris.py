"""Windows CI: the Mantra Iris package through BC Cloud's own updater, on a PC that already has the Morpho L1 RD Service:
install, install again, remove. The scanner itself is not there."""
import functools, hashlib, http.server, json, logging, subprocess, sys, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
z = Path(sys.argv[1]).resolve()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(z.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
data = {p["id"]: p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"]}
iris = up.Package.from_dict(dict(data["mantra-iris"], url=f"http://127.0.0.1:8099/{z.name}", sha256=hashlib.sha256(z.read_bytes()).hexdigest()))
l1rd, mantra = up.Package.from_dict(data["l1rd"]), up.Package.from_dict(data["mantra-l1rd"])
bad = []


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def state(p=iris):
    up._DRIVER_CACHE["t"] = 0.0
    return up.package_status(p)


def names():
    return [f"{a.name} [{a.version}]" for a in up.list_installed_apps() if any(k in a.name.lower() for k in ("mantra", "mis100", "l1", "idemia"))]


def services():
    return ps("(Get-CimInstance Win32_Service | ? { $_.PathName -match 'mantra|idemia|morpho' } | % { \"$($_.Name)=$($_.State)/$($_.StartMode)\" }) -join '; '")


def windows():
    return ps("(Get-Process | ? { $_.MainWindowTitle }).MainWindowTitle -join '; '")


r = up.update_package(l1rd); print("L1 RD:", r.message)
morpho = services(); print("services before:", morpho)
before = windows()
check("clean PC: not installed", not state().installed and not state(mantra).installed, names())
r = up.update_package(iris); time.sleep(15); s = state()
check("installed", r.ok and s.state == "Up to date" and s.installed == "1.2.2", f"{r.message} | {s.installed} {s.state} | {names()}")
now = services()
check("iris service runs", "iris" in now.lower() or "mis100" in now.lower(), now)
check("Morpho service still as before", all(x in now for x in morpho.split("; ") if x), now)
check("Mantra fingerprint does not look installed", not state(mantra).installed)
check("no window opened", windows() == before, windows())
check("driver in Windows", "msipl.inf" in ps("pnputil /enum-drivers").lower())
print(ps("Get-NetTCPConnection -State Listen | ? { (Get-Process -Id $_.OwningProcess).Name -match 'mantra|idemia|morpho|l1' } "
         "| % { \"LISTEN $($_.LocalAddress):$($_.LocalPort) $((Get-Process -Id $_.OwningProcess).Name)\" } | sort -Unique"))
r = up.update_package(iris); s = state()
check("installed a second time", r.ok and s.state == "Up to date", f"{r.message} | {s.state}")
r = up.uninstall_package(iris); s = state()
check("removed", r.ok and not s.installed and not any("mis100" in n.lower() for n in names()), f"{r.message} | {names()}")
check("Morpho service still there", all(x in services() for x in morpho.split("; ") if x), services())
r = up.update_package(iris); s = state()
check("installed again after removing", r.ok and s.state == "Up to date", f"{r.message} | {s.state}")
for f in up.LOGS.glob("mantra-iris*"):
    print("LOG", f.name, f.read_text(errors="replace")[-1500:])
sys.exit(1 if bad else 0)
