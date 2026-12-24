"""Windows CI: why the GPS driver (CH341) install can return 1, and the package that replaces it. Publishes nothing.
    python ci/test_ch341.py <folder with the live package> <new package zip>"""
import functools, hashlib, http.server, json, shutil, subprocess, sys, threading, winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import updater as up  # noqa: E402

up.setup_logging()
live, z = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
LOG = up.LOGS / "ch341-install.log"
INF = "ch341ser.inf"
PS = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "install.ps1"]
KEY = r"SOFTWARE\Policies\Microsoft\Windows\PowerShell"
bad = []


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def fresh():
    up.clean_driver(INF)
    LOG.unlink(missing_ok=True)
    assert not up.driver_published_names(INF)


def log():
    return LOG.read_text(errors="replace")[-900:] if LOG.exists() else "(no log)"


def policy(on):
    with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, KEY) as k:
        winreg.SetValueEx(k, "EnableScripts", 0, winreg.REG_DWORD, 1 if on else 0)
        winreg.SetValueEx(k, "ExecutionPolicy", 0, winreg.REG_SZ, "AllSigned")
    if not on:
        winreg.DeleteKey(winreg.HKEY_LOCAL_MACHINE, KEY)


# ---- facts
for a in (["/bogus", "x.inf"], ["/add-driver", "none.inf", "/install"]):
    r = subprocess.run(["pnputil.exe", *a], capture_output=True, text=True)
    print("FACT pnputil", a, "exit", r.returncode, "|", r.stdout.strip()[:200].replace("\n", " / "), flush=True)
fresh()
print("FACT live package exit", up.run(PS, 300, cwd=live, output=LOG), "| log:", log(), flush=True)
fresh()
policy(True)
print("FACT live package, scripts blocked by policy: exit", up.run(PS, 300, cwd=live, output=LOG), "| log:", log(), flush=True)

# ---- new package through BC Cloud, scripts still blocked
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(z.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
data = next(p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"] if p["id"] == "ch341")
pkg = up.Package.from_dict(dict(data, url=f"http://127.0.0.1:8099/{z.name}", sha256=hashlib.sha256(z.read_bytes()).hexdigest(),
                                install_cmd=["cmd.exe", "/c", "install.cmd"]))


def state():
    up._DRIVER_CACHE["t"] = 0.0
    return up.package_status(pkg).state


fresh()
r = up.update_package(pkg)
check("new package, scripts blocked by policy", r.ok and state() == "Up to date", f"{r.message} | {log()}")
policy(False)
r = up.update_package(pkg, reinstall=True)
check("reinstall", r.ok and state() == "Up to date", r.message)
r = up.uninstall_package(pkg)
check("uninstall", r.ok and state() == "Not installed", r.message)

# ---- an older Windows: pnputil does not know /add-driver and /enum-drivers
real = subprocess.run


def old_pnputil(cmd, *a, **k):
    cmd = list(cmd)
    if Path(cmd[0]).name.lower() == "pnputil.exe" and cmd[1].startswith("/"):
        cmd[1] = "/bogus"
    return real(cmd, *a, **k)


up.subprocess.run = old_pnputil
folder = up.DOWNLOADS / "old"
shutil.rmtree(folder, ignore_errors=True)
shutil.unpack_archive(z, folder)
s = folder / "install.cmd"
s.write_bytes(s.read_bytes().replace(b"/add-driver \"", b"/bogus \""))
LOG.unlink(missing_ok=True)
rc = up.run(["cmd.exe", "/c", "install.cmd"], 300, cwd=folder, output=LOG)
check("older pnputil: install", rc == 0, f"exit {rc} | {log()}")
check("older pnputil: BC Cloud sees the driver", state() == "Up to date", up.driver_store().get(INF))
check("older pnputil: published name", len(up.driver_published_names(INF)) == 1, up.driver_published_names(INF))
r = up.uninstall_package(pkg)
check("older pnputil: uninstall", r.ok and state() == "Not installed", r.message)
up.subprocess.run = real
check("really gone", not up.driver_published_names(INF))

# ---- a damaged file must still fail, with the reason in the log
(folder / "driver" / "CH341S64.sys").write_bytes(b"x")
LOG.unlink(missing_ok=True)
rc = up.run(["cmd.exe", "/c", "install.cmd"], 300, cwd=folder, output=LOG)
check("damaged driver is refused", rc not in up.OK_EXIT_CODES and not up.driver_published_names(INF), f"exit {rc} | {log()}")
print("FAILED:" if bad else "ALL PASSED", bad)
sys.exit(bool(bad))
