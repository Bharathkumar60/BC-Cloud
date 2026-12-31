"""Windows CI: TVS Speed 40+ package 1.3 through BC Cloud's own updater. argv: the new zip, then "update" or "periservices".
update        1.2 -> 1.3 on a PC with a TVS printer whose USB part has no driver (a made-up device with its hardware name), again, remove
periservices  the same update next to SBI PeriServices, which must stay exactly as it was
There is no real printer here: whether the passbook prints is not checked."""
import ctypes, functools, hashlib, http.server, json, logging, subprocess, sys, threading, time, uuid
from ctypes import wintypes as w
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
z, mode = Path(sys.argv[1]).resolve(), sys.argv[2]
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(z.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
data = {p["id"]: p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"]}
RELEASED = {"version": "1.2.0", "url": "https://github.com/Bharathkumar60/BC-Cloud/releases/download/sbi-tvs-1.2/TVS-Speed40Plus-Printer-1.2.zip",
            "sha256": "9f04848e5705fa74d3ddd1fdee40ae9e6e9df3e8467f16419fb56defb996ff10"}
old = up.Package.from_dict(dict(data["tvs-speed40plus"], **RELEASED))
new = up.Package.from_dict(dict(data["tvs-speed40plus"], version="1.3.0", url=f"http://127.0.0.1:8099/{z.name}",
                                sha256=hashlib.sha256(z.read_bytes()).hexdigest(),
                                uninstall_infs=["sp40plus10_64.inf", "mdcomvirt.inf", "compuscn.inf"]))
HWID = r"USB\VID_3509&PID_8B0D&MI_01"
bad = []


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def state(p):
    up._DRIVER_CACHE["t"] = 0.0
    return up.package_status(p).state


def usb_driver():
    return "compuscn.inf" in ps("pnputil /enum-drivers").lower()


def windows():
    return ps("(Get-Process | ? { $_.MainWindowTitle }).MainWindowTitle -join '; '")


def printers():
    return ps("Get-Printer | Sort Name | % { \"$($_.Name)=$($_.PortName)\" }")


def peri():
    return ps("(Get-CimInstance Win32_Service -Filter \"Name='PinpadService'\" | % { \"$($_.State) $($_.StartMode) pid $($_.ProcessId) $($_.PathName)\" });"
              "(Get-ChildItem C:\\TCSKioskPinpad -Recurse -File -EA 0 | ? { $_.Extension -ne '.log' } | Get-FileHash -EA 0).Hash -join ''")


class Info(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("cls", ctypes.c_byte * 16), ("inst", w.DWORD), ("res", ctypes.c_void_p)]


def make_device():
    s = ctypes.WinDLL("setupapi", use_last_error=True)
    s.SetupDiCreateDeviceInfoList.restype = ctypes.c_void_p
    cls = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("36fc9e60-c465-11cf-8056-444553540000").bytes_le)
    h = ctypes.c_void_p(s.SetupDiCreateDeviceInfoList(cls, None))
    d = Info(); d.size = ctypes.sizeof(d)
    hw = ctypes.create_unicode_buffer(HWID + "\0")
    ok = s.SetupDiCreateDeviceInfoW(h, "TVSTEST", cls, None, None, 1, ctypes.byref(d)) \
        and s.SetupDiSetDeviceRegistryPropertyW(h, ctypes.byref(d), 1, hw, ctypes.sizeof(hw)) \
        and s.SetupDiCallClassInstaller(0x19, h, ctypes.byref(d))
    name = ctypes.create_unicode_buffer(300)
    s.SetupDiGetDeviceInstanceIdW(h, ctypes.byref(d), name, 300, None)
    return name.value if ok else ""


def device(name):
    return ps(f"Get-PnpDevice -InstanceId '{name}' | % {{ \"$($_.Problem) | $($_.Service) | $($_.FriendlyName)\" }}")


if mode == "periservices":
    print("PeriServices:", up.update_package(up.Package.from_dict(data["periservices"])).message)
r = up.update_package(old)
check("1.2 is on the PC, without the USB driver", r.ok and not usb_driver() and state(old) == "Up to date", r.message)
check("BC Cloud offers the update", state(new) == "Update available", state(new))
name = "" if mode == "periservices" else make_device()
if name:
    print("device before:", device(name))
elif mode == "update":
    check("a device without a driver is made", False, ctypes.get_last_error())
if mode == "periservices":
    time.sleep(15)
    was = peri()
    check("PeriServices runs before", was.startswith("Running"), was[:120])
ps("Add-Printer -Name 'Other Printer' -DriverName 'Microsoft Print To PDF' -PortName 'PORTPROMPT:'")
prn, win = printers(), windows()
t = time.monotonic(); r = up.update_package(new); took = time.monotonic() - t
log = (Path(r"C:\ProgramData\BC Cloud\logs\tvs-printer.log"))
said = log.read_text(errors="replace") if log.exists() else "no log"
print(said)
check("the script knows that each driver went in", "(port driver ok: True, printer driver ok: True, USB driver ok: True)" in said)
check("updated to 1.3", r.ok and state(new) == "Up to date" and usb_driver(), f"{r.message} | {took:.0f} s")
check("printers and their ports stay", printers() == prn, printers())
check("no window opened", windows() == win, windows())
if name:
    time.sleep(5)
    got = device(name)
    check("Windows gives the driver to the printer's USB part", "compuscn" in got.lower(), got)
    check("Windows accepts its signature", not any(x in got for x in ("UNSIGNED", "FAILED_INSTALL", "DRIVER_BLOCKED")), got)
if mode == "periservices":
    now = peri()
    check("PeriServices: same files, settings, start-up, not restarted", now == was, now[:120])
if mode == "update":                      # a package with an incomplete USB driver must not count as installed
    import shutil, zipfile
    ps("pnputil /enum-drivers | Select-String -Context 1,0 'compuscn.inf' | % { ($_.Context.PreContext[0] -split ':')[1].Trim() } | % { pnputil /delete-driver $_ /uninstall /force }")
    check("the USB driver is taken away for the next check", not usb_driver())
    d = Path("broken"); shutil.rmtree(d, True); zipfile.ZipFile(z).extractall(d)
    (d / "usbdriver" / "compuscn.sys").unlink()        # (a changed file makes Windows ask a question instead)
    r = subprocess.run(["powershell", "-NonInteractive", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(d / "install.ps1")], capture_output=True, text=True, timeout=120)
    check("a USB driver that does not go in is reported as failed", r.returncode == 1 and not usb_driver(), f"{r.returncode} {r.stdout[-200:]}")
r = up.update_package(new, reinstall=True)
check("a second time over it", r.ok and state(new) == "Up to date", r.message)
r = up.uninstall_package(new)
check("removed, other printers stay", r.ok and not usb_driver() and "Other Printer" in printers() and "SP40PlusT" not in printers(), f"{r.message} | {printers()}")
if mode == "periservices":
    check("PeriServices is still the same", peri() == was)
print("FAILED" if bad else "ALL OK", bad)
sys.exit(bool(bad))
