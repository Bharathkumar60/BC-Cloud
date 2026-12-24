"""CI on a throw-away Windows PC: the Reinstall button (updater.update_package(reinstall=True)) with the real software.
1. no download and a wrong file: nothing at all may change; 2. reinstall: old files gone, neighbours kept, services run
again; 3. (Inno setups) the same with a broken uninstaller. Publishes nothing.

    python ci/test_reinstall.py l1rd        python ci/test_reinstall.py together
"""
import dataclasses
import os
import subprocess
import sys
import time
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtimes  # noqa: E402
import svcwatch  # noqa: E402
import updater as up  # noqa: E402

up.setup_logging()
M = up.load_manifest(Path("config/manifest-v2.json"))
PK = {p.id: p for p in M.packages}
bad = []
NEIGHBOURS = [Path(p) for p in (r"C:\FingerprintSensors\bcc-keep.txt", r"C:\Program Files\Mantra\RDService\Iris\bcc-keep.txt",
                                r"C:\Morpho\bcc-keep.txt", r"C:\WCH.CN\Other\bcc-keep.txt", r"C:\TCSOther\bcc-keep.txt")]


def check(label, ok, info=""):
    print(f"RESULT {'PASS' if ok else 'FAIL'} | {label} | {info}", flush=True)
    if not ok:
        bad.append(label)


def services(pid):
    names = svcwatch.SERVICES.get(pid) or (("PinpadService",) if "periservices" in pid else ())
    out = {}
    for n in names:
        q = subprocess.run(["sc", "query", n], capture_output=True, text=True)
        if q.returncode == 0:
            print("  ", n, [x.strip() for x in q.stdout.splitlines() if "STATE" in x], flush=True)
            out[n] = "RUNNING" in q.stdout
    return out


def running(pid, limit=90):
    if pid == "ch341":                           # a driver only, no service
        return {}
    end = time.time() + limit
    while time.time() < end:
        s = services(pid)
        if s and all(s.values()):
            return s
        time.sleep(3)
    return services(pid)


def files(pid):
    return {str(f) for c in up.CLEAN[pid].paths for f in Path(os.path.expandvars(c)).rglob("*") if f.is_file()
            and "log" not in str(f).lower()}


def entries(pid):
    return [(a.name, a.version) for a in up.find_installed(PK[pid], up.list_installed_apps())]


def install(pid):
    r = up.update_package(PK[pid])
    check(f"{pid}: first install", r.ok, r.message)
    for a in up.list_installed_apps():
        if "morpho" in a.name.lower():
            print("APP", a, flush=True)


def reinstall(pid, label):
    old = [Path(os.path.expandvars(c)) / "bcc-old.txt" for c in up.CLEAN[pid].paths if "certdata" not in c]
    for f in old + NEIGHBOURS:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x")
    before = files(pid)
    t = time.time()
    r = up.update_package(PK[pid], report=lambda s: print("  ", s, flush=True), reinstall=True)
    check(f"{pid}: {label}", r.ok, f"{r.message} restart={r.reboot} {time.time() - t:.0f}s")
    check(f"{pid}: {label}: old files gone", not any(f.exists() for f in old), [str(f) for f in old if f.exists()])
    check(f"{pid}: {label}: neighbours kept", all(f.exists() for f in NEIGHBOURS), [str(f) for f in NEIGHBOURS if not f.exists()])
    lost = {f for f in before - files(pid) if "bcc-old" not in f}
    print("   not there any more:", sorted(lost)[:15], flush=True)
    check(f"{pid}: {label}: status", up.package_status(PK[pid]).state == "Up to date" and len(entries(pid)) <= 1, entries(pid))
    if services(pid) or pid != "ch341":
        s = running(pid)
        check(f"{pid}: {label}: services run", bool(s) and all(s.values()), s)


def nothing_changes(pid):
    p = PK[pid]
    cached = up.DOWNLOADS / up._safe_filename(p)
    away = cached.with_name("away")
    cached.rename(away)
    state = lambda: (files(pid), entries(pid), up.driver_store().get(p.detect_driver_inf, ""), running(pid, 20))  # noqa: E731
    first = state()
    for label, q in (("no download", dataclasses.replace(p, url="https://github.com/Bharathkumar60/BC-Cloud/releases/download/none/none.exe")),
                     ("wrong file", dataclasses.replace(p, sha256="0" * 64)), ("no link", dataclasses.replace(p, url=""))):
        r = up.update_package(q, reinstall=True)
        now = state()
        check(f"{pid}: {label} changes nothing", not r.ok and "nothing was removed" in r.message and now == first,
              f"{r.message} {len(now[0])} files {now[3]}")
    away.rename(cached)


def one(pid):
    install(pid)
    running(pid)
    nothing_changes(pid)
    reinstall(pid, "reinstall")
    if pid in ("l1rd", "morphoagent", "mantra-l1rd"):
        for a in up.find_installed(PK[pid], up.list_installed_apps()):
            exe = Path(up.split_command(a.uninstall)[0])
            print("   breaking", exe, flush=True)
            exe.unlink()
        reinstall(pid, "broken uninstaller")
    if pid == "periservices":
        key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\bcc-plq50"
        with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "EPSON PLQ-50CSK Test")
        subprocess.run(["sc", "stop", "PinpadService"], capture_output=True)
        time.sleep(5)
        for f in up.PLQ50_FILES:
            (up.PINPAD_BIN / f).write_text("PLQ50 " + f)
        reinstall(pid, "with a PLQ-50 printer")
        check("PLQ-50 files are back", all((up.PINPAD_BIN / f).read_text(errors="replace") == "PLQ50 " + f for f in up.PLQ50_FILES))


def together():
    """The brands on one PC: a reinstall of one leaves the others working."""
    ids = ("l1rd", "morphoagent", "mantra-l1rd", "ch341")
    for pid in ids:
        install(pid)
    for pid in ids:
        reinstall(pid, "next to the others")
        for other in ids:
            if other != pid:
                s = running(other)
                check(f"after {pid}: {other} still fine", up.package_status(PK[other]).installed != "" and all(s.values()), s)


if sys.argv[1] in ("l1rd", "together"):          # the test PC has no 2010 runtime, without it Morpho L1 never runs (runtimes.py)
    for rt in runtimes.parse(M.raw):
        if rt.id in ("vc14-x86", "vc10-x86"):
            print(rt.id, runtimes.present(rt) or runtimes.install(rt), flush=True)
together() if sys.argv[1] == "together" else one(sys.argv[1])
print("FAILED:" if bad else "ALL PASSED", bad)
sys.exit(bool(bad))
