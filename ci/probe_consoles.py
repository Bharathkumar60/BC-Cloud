"""Windows CI, only looks: why the console windows of the Morpho L1 RD service and MorphoAgent stay open on some PCs.
The same services are started with the old console host and with Windows Terminal as the user's default terminal."""
import ctypes, json, subprocess, sys, time, winreg
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(line_buffering=True)
import updater as up

u32 = ctypes.windll.user32
SVC = ("Idemia_L1RD_Service", "MORPHO_Agent_Service")
OLD = ("{B23D10C0-E52E-411E-9D5B-C09FDF709C7D}",) * 2
WT = ("{2EACA947-7F5F-4CFA-BA87-8F7FBEEFBE69}", "{E12CFF52-A866-4C77-9A90-F570A7AA2C6B}")


def ps(c, t=120):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True, errors="replace", timeout=t)
    return (r.stdout + r.stderr).strip()


def windows():
    out = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        if u32.IsWindowVisible(h):
            t = ctypes.create_unicode_buffer(200); u32.GetWindowTextW(h, t, 200)
            c = ctypes.create_unicode_buffer(200); u32.GetClassNameW(h, c, 200)
            if t.value and ("Morpho" in t.value or "Idemia" in t.value or "CASCADIA" in c.value or "ConsoleWindow" in c.value):
                out[h] = (t.value, c.value)
        return True
    u32.EnumWindows(each, 0)
    return out


def default(pair):
    k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Console\%%Startup")
    if pair is None:
        for n in ("DelegationConsole", "DelegationTerminal"):
            try: winreg.DeleteValue(k, n)
            except OSError: pass
        return
    winreg.SetValueEx(k, "DelegationConsole", 0, winreg.REG_SZ, pair[0]); winreg.SetValueEx(k, "DelegationTerminal", 0, winreg.REG_SZ, pair[1])


PROCS = ("Get-CimInstance Win32_Process | ? { $_.ExecutablePath -like 'C:\\Idemia*' -or $_.ExecutablePath -like 'C:\\MorphoAgent*' -or $_.Name -match "
         "'WindowsTerminal|OpenConsole' } | % { $_.Name + ' pid=' + $_.ProcessId + ' parent=' + $_.ParentProcessId + ' session=' + $_.SessionId }")


def answers():
    out = []
    for port in (11100, 11101):
        for s in ("https", "http"):
            c = subprocess.run(["curl.exe", "-sk", "-m", "10", "-X", "RDSERVICE", f"{s}://127.0.0.1:{port}"], capture_output=True, text=True, errors="replace")
            if c.stdout: out.append(f"{s}:{port} {c.stdout[:110]!r}")
    return out or "no answer"


def state():
    return {s: (subprocess.run(["sc.exe", "query", s], capture_output=True, text=True).stdout.split("STATE") + [""])[1].split()[2:3] for s in SVC}


def restart():
    for s in SVC: subprocess.run(["sc.exe", "stop", s], capture_output=True)
    time.sleep(8)
    print("  after stopping, still running:", ps(PROCS).splitlines())
    for n in ("RDServiceL1.exe", "MorphoAgent.exe", "IdemiaInteractiveL1RDService.exe"): subprocess.run(["taskkill", "/F", "/IM", n], capture_output=True)
    time.sleep(2)
    for s in SVC: subprocess.run(["sc.exe", "start", s], capture_output=True)


def look(name, secs=45, start=True):
    print("=====", name)
    if start: restart()
    seen, t = {}, time.time()
    while time.time() - t < secs:
        for h, w in windows().items():
            seen.setdefault((h, w), [round(time.time() - t, 1)] * 2)[1] = round(time.time() - t, 1)
        time.sleep(0.05)
    for (h, w), (a, b) in seen.items(): print(f"  window {w} visible {a}..{b} s of {secs}")
    print("  open at the end:", list(windows().values()))
    print("  services", state(), "\n  processes", ps(PROCS).splitlines(), "\n  RD answers", answers())


print(ps("[Environment]::OSVersion.VersionString; (Get-CimInstance Win32_OperatingSystem).Caption; whoami; (Get-AppxPackage *WindowsTerminal*).PackageFullName; "
         "Get-ItemProperty 'HKCU:\\Console\\%%Startup' -EA 0 | fl Deleg*; qwinsta; 'me: session ' + (Get-Process -Id $PID).SessionId; (Get-ItemProperty HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System).EnableLUA"))
import runtimes as rt
raw = json.loads(Path("config/manifest-v2.json").read_text("utf-8"))
for r in rt.parse(raw):
    print("runtime", r.id, "there" if rt.present(r) else f"installed: {rt.install(r)}")
Q = ("foreach($h in (Get-ChildItem Registry::HKEY_USERS -EA 0 | % PSChildName)) { $v=Get-ItemProperty \"Registry::HKEY_USERS\\$h\\Console\\%%Startup\" -EA 0; "
     "if($v){ $h + ' ' + $v.DelegationConsole + ' ' + $v.DelegationTerminal } }")
print("before:", ps(Q))
for pid in ("l1rd", "morphoagent"):
    default(None)
    r = up.update_package(up.Package.from_dict(next(p for p in raw["packages"] if p["id"] == pid)))
    time.sleep(15)
    print("=====", pid, "installed by BC Cloud", r.ok, "| setting now:", ps(Q), "| windows:", list(windows().values()))
    l1 = r if pid == "l1rd" else None
default(None)
import glob, os
f = next(iter(glob.glob(str(Path(os.environ["TEMP"]) / "**" / "*L1RD*.exe"), recursive=True) + glob.glob(r"C:\ProgramData\BC*\**\*L1RD*.exe", recursive=True)), None)
if not f:
    f = str(Path("l1.exe").resolve())
    subprocess.run(["curl.exe", "-sSL", "-o", f, next(p for p in raw["packages"] if p["id"] == "l1rd")["url"]])
subprocess.run([f, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", r"/LOG=C:\l1.log"], timeout=600)
time.sleep(15)
print("===== vendor setup itself | setting now:", ps(Q), "| windows:", list(windows().values()))
print("\n".join(l for l in open(r"C:\l1.log", errors="replace") if any(x in l for x in ("Filename:", "Parameters:", "Terminal", "exit code", "Run as"))))
