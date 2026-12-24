"""Install the other banks' packages on a throw-away Windows PC with BC Cloud's own updater. Publishes nothing."""
import functools, hashlib, http.server, json, subprocess, sys, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up

work = Path("bankpk").resolve()
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(work))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
data = json.load(open("config/manifest-v2.json", encoding="utf-8"))
bad = 0


def sh(cmd):
    return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True).stdout.strip()


def pkg(pid, file=None):
    d = dict(next(p for p in data["packages"] if p["id"] == pid))
    if file and not d["url"]:                    # on in the list: test the very file the CSPs get
        d["url"] = f"http://127.0.0.1:8099/{file}"
        d["sha256"] = hashlib.sha256((work / file).read_bytes()).hexdigest()
    return up.Package.from_dict(d)


sbi, bob, boi = pkg("periservices"), pkg("bob-periservices", "bob.msi"), pkg("boi-periservices", "boi.msi")
for label, p in (("BOB on a clean PC", bob), ("SBI over BOB", sbi), ("BOB over SBI", bob), ("BOI over BOB", boi)):
    t = time.time()
    r = up.update_package(p)
    time.sleep(15)
    apps = [f"{a.name} {a.version}" for a in up.list_installed_apps() if "peri" in a.name.lower()]
    svc = sh("(Get-Service PinpadService -EA 0 | % { \"$($_.Status) $($_.StartType)\" })")
    files = sh("(Get-ChildItem C:\\TCSKioskPinpad -Recurse -File -EA 0 | measure).Count")
    states = {x.id: up.package_status(x).state for x in (sbi, bob, boi)}
    ok = r.ok and len(apps) == 1 and svc.startswith("Running")
    bad += not ok
    print(f"RESULT {'PASS' if ok else 'FAIL'} | {label} | {r.message} | apps {apps} | service {svc} | files {files} "
          f"| status {states} | {time.time() - t:.0f}s", flush=True)
    print(sh("Get-NetTCPConnection -State Listen | ? { (Get-Process -Id $_.OwningProcess).Name -match 'peri|pinpad|tcs|kiosk' } "
             "| % { \"LISTEN $($_.LocalAddress):$($_.LocalPort) $((Get-Process -Id $_.OwningProcess).Name)\" } | sort -Unique"))
    print(sh("Get-ChildItem C:\\TCSKioskPinpad -EA 0 | "
             "% { \"FOLDER $($_.Name) $((Get-ChildItem $_.FullName -Recurse -File -EA 0 | measure).Count)\" }"))
    if not ok:
        print(sh("Get-WinEvent -FilterHashtable @{LogName='Application','System';Level=1,2} -MaxEvents 8 -EA 0 | "
                 "% { $_.ProviderName + ': ' + $_.Message.Substring(0,[Math]::Min(300,$_.Message.Length)) }"))
sys.exit(1 if bad else 0)
