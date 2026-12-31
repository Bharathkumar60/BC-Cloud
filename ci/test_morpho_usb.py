"""Windows CI, after test_known.py (the real Morpho driver files are on the PC): a device with the Morpho's hardware name and no
driver, as in Device Manager with a yellow mark. morphousb.py must see the error, switch it off and on, and put the driver in.
There is no real Morpho here, so the driver itself may not start; what is checked is each step that Windows does for us."""
import ctypes, logging, re, sys, time, uuid
from ctypes import wintypes as w
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(line_buffering=True)
import morphousb as mu
import updater as up

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
bad = []


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more)
    if not ok: bad.append(what)


class Info(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("cls", ctypes.c_byte * 16), ("inst", w.DWORD), ("res", ctypes.c_void_p)]


files = mu.driver_files()
check("the maker's driver files are found on the PC", bool(files), [str(f) for f in files])
if not files:
    sys.exit(1)
raw = files[0].read_bytes()
text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "latin-1")
ids = sorted(set(x.upper() for x in re.findall(r"USB\\VID_[0-9A-F]{4}&PID_[0-9A-F]{4}", text, re.I)))
print("hardware names in the driver:", ids)
s = ctypes.WinDLL("setupapi", use_last_error=True)
s.SetupDiCreateDeviceInfoList.restype = ctypes.c_void_p
cls = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("36fc9e60-c465-11cf-8056-444553540000").bytes_le)
h = ctypes.c_void_p(s.SetupDiCreateDeviceInfoList(cls, None))
d = Info(); d.size = ctypes.sizeof(d)
hw = ctypes.create_unicode_buffer(ids[0] + "\0")
ok = s.SetupDiCreateDeviceInfoW(h, "BCTEST", cls, None, None, 1, ctypes.byref(d)) \
    and s.SetupDiSetDeviceRegistryPropertyW(h, ctypes.byref(d), 1, hw, ctypes.sizeof(hw)) \
    and s.SetupDiCallClassInstaller(0x19, h, ctypes.byref(d))
name = ctypes.create_unicode_buffer(300)
s.SetupDiGetDeviceInstanceIdW(h, ctypes.byref(d), name, 300, None)
check("a device without a driver is made", bool(ok), f"{name.value} {ctypes.get_last_error()}")
mu._names = lambda: [name.value]
mu._look_for_devices()
for _ in range(20):                                          # Windows needs a moment for the new device
    first = mu.errors()
    if mu.broken(first): break
    time.sleep(1)
check("Windows' error is seen", mu.broken(first), first)
cfg = mu._cfg()
print("off:", cfg.CM_Disable_DevNode(mu._node(cfg, name.value), 0))
check("switched off by hand is seen and left alone", mu.errors() == [22] and not mu.broken(mu.errors()), mu.errors())
print("on:", cfg.CM_Enable_DevNode(mu._node(cfg, name.value), 0))
check("it is on again", mu.errors() != [22], mu.errors())
print("connect:", mu.connect(5))
last = mu.errors()
check("the driver is in, and the device was not left switched off", last is not None and not {1, 18, 22, 28} & set(last), last)
s.SetupDiCallClassInstaller(5, h, ctypes.byref(d))
print("FAILED" if bad else "ALL OK", bad)
sys.exit(bool(bad))
