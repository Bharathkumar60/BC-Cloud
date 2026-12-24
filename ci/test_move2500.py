"""Windows CI: the Ingenico MOVE2500 package through BC Cloud's own updater, on a PC with SBI PeriServices and the TVS printer
driver: install, install again, remove; both others must stay as they were. The Micro ATM itself is not there."""
import functools, hashlib, http.server, json, logging, subprocess, sys, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
z = Path(sys.argv[1]).resolve()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(z.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
data = {p["id"]: p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"]}
move = up.Package.from_dict(dict(data["ingenico-move2500"], url=f"http://127.0.0.1:8099/{z.name}", sha256=hashlib.sha256(z.read_bytes()).hexdigest()))
old, peri, tvs = (up.Package.from_dict(data[i]) for i in ("ingenico-micro-old", "periservices", "tvs-speed40plus"))
bad = []


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def state(p=move):
    up._DRIVER_CACHE["t"] = 0.0
    return up.package_status(p)


def names():
    return [f"{a.name} [{a.version}] {a.quiet_uninstall or a.uninstall}" for a in up.list_installed_apps() if "ingenico" in a.name.lower()]


def windows():
    return ps("(Get-Process | ? { $_.MainWindowTitle }).MainWindowTitle -join '; '")


def drivers(word):
    t = ps("pnputil /enum-drivers").lower()
    return sorted({l.split(":")[1].strip() for l in t.splitlines() if l.startswith("original name") and word in l})


def others():
    """What must not change: Windows' usbser driver, the TVS drivers and PeriServices."""
    return {"usbser": ps("(Get-FileHash C:\\Windows\\System32\\drivers\\usbser.sys -EA 0).Hash; (Test-Path C:\\Windows\\INF\\usbser.inf)"
                         "; (Get-ChildItem C:\\Windows\\System32\\DriverStore\\FileRepository -Filter usbser.inf_* -EA 0).Name -join ','"),
            "tvs": drivers("mdcomvirt") + drivers("sp40"),
            "pinpad": ps("(Get-Service PinpadService -EA 0 | % { \"$($_.Status) $($_.StartType)\" })"),
            "peri files": ps("(Get-ChildItem C:\\TCSKioskPinpad\\bin -Recurse -File -EA 0 | ? { $_.Extension -ne '.log' } | Get-FileHash).Hash -join '' ")}


print("PeriServices:", up.update_package(peri).message)
print("TVS:", up.update_package(tvs).message)
time.sleep(15)
was = others()
print("others before:", {k: v[:120] for k, v in was.items()})
check("set-up: PeriServices, TVS driver and usbser are there",
      was["pinpad"].startswith("Running") and "mdcomvirt.inf" in was["tvs"] and "True" in was["usbser"])
before = windows()
check("clean PC: not installed", not state().installed, names())
r = up.update_package(move); s = state()
check("installed", r.ok and s.state == "Up to date", f"{r.message} | {s.installed} {s.state} | {names()}")
check("old Micro ATM does not look installed", not state(old).installed)
check("no window opened", windows() == before, windows())
print("drivers:", drivers("ingenico"), ps("Get-ChildItem 'C:\\Program Files*\\Ingenico*' -EA 0 | % FullName"))
check("MOVE2500 driver ready in Windows", "ingenicovbus.inf" in drivers("ingenico") and "ingenicovcom.inf" in drivers("ingenico"), drivers("ingenico"))
now = others()
for k in was:
    check(f"{k} as before", now[k] == was[k], str(now[k])[:120])
r = up.update_package(move); s = state()
check("installed a second time", r.ok and s.state == "Up to date", f"{r.message} | {s.state}")
r = up.uninstall_package(move); s = state()
check("removed", r.ok and not s.installed, f"{r.message} | {names()}")
now = others()
for k in was:
    check(f"{k} as before, after removing", now[k] == was[k], str(now[k])[:120])
r = up.update_package(move); s = state()
check("installed again after removing", r.ok and s.state == "Up to date", f"{r.message} | {s.state}")
for f in up.LOGS.glob("ingenico*"):
    print("LOG", f.name, f.read_text(errors="replace")[-1500:])
sys.exit(1 if bad else 0)
