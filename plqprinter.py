"""Is the Epson PLQ passbook printer ready for the bank's page? BOB PeriServices (PLQ20W32.dll) looks for a USB printer
that calls itself "PLQ-..", asks its status with ESC j and accepts only the answer ESC r: the Olivetti PR2 language. A
printer that is set to ESC/P2 on USB does not give that answer, and the page shows PERI_INIT_FAILED.
This asks the same question. Nothing is printed and no setting is changed."""
from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

READY, NOT_FOUND, IN_USE, NOT_PR2 = "ready", "not found", "in use", "not PR2"
ASK = b"\x1bj"
_GUID_USBPRINT = (0x28D78FAD, 0x5A12, 0x11D1, (0xAE, 0x5B, 0x00, 0x00, 0xF8, 0x03, 0xA8, 0xC2))
_GET_1284_ID = 0x220034
_INVALID = ctypes.c_void_p(-1).value


def is_plq(device_id: bytes) -> bool:
    return b"MDL:PLQ-" in device_id


def is_pr2(answer: bytes) -> bool:
    return answer.startswith(b"\x1br") and len(answer) >= 3


class _GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


class _InterfaceData(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("guid", _GUID), ("flags", wintypes.DWORD), ("reserved", ctypes.c_void_p)]


class _Overlapped(ctypes.Structure):
    _fields_ = [("internal", ctypes.c_void_p), ("internal_high", ctypes.c_void_p), ("offset", ctypes.c_ulonglong),
                ("event", wintypes.HANDLE)]


def _usb_printers() -> list[str]:
    """The addresses of all printers that are switched on and connected with USB."""
    api = ctypes.WinDLL("setupapi", use_last_error=True)
    api.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    api.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    api.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                                                ctypes.c_void_p]
    api.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                                                     ctypes.c_void_p, ctypes.c_void_p]
    api.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    a, b, c, d = _GUID_USBPRINT
    guid = _GUID(a, b, c, (ctypes.c_ubyte * 8)(*d))
    found = api.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)       # present + device interface
    if found in (None, _INVALID):
        raise ctypes.WinError(ctypes.get_last_error())
    out = []
    try:
        item = _InterfaceData(cbSize=ctypes.sizeof(_InterfaceData))
        while api.SetupDiEnumDeviceInterfaces(found, None, ctypes.byref(guid), len(out), ctypes.byref(item)):
            buf = ctypes.create_unicode_buffer(1024)
            # the buffer starts with the size of the fixed part of the structure: 8 on 64-bit, 6 on 32-bit Windows
            ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            ok = api.SetupDiGetDeviceInterfaceDetailW(found, ctypes.byref(item), buf, ctypes.sizeof(buf), None, None)
            out.append(ctypes.wstring_at(ctypes.addressof(buf) + 4) if ok else "")
    finally:
        api.SetupDiDestroyDeviceInfoList(found)
    return [p for p in out if p]


class _Port:
    """One USB printer, opened for this program alone, like PeriServices does. Every call has a time limit."""

    def __init__(self, path: str):
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = k.CreateEventW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                  wintypes.DWORD, wintypes.HANDLE]
        k.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        k.GetOverlappedResult.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.WriteFile.argtypes = k.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                                      ctypes.c_void_p]
        k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        self.h = k.CreateFileW(path, 0xC0000000, 0, None, 3, 0x40000000, None)
        if self.h in (None, _INVALID):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        self.k.CloseHandle(self.h)

    def _io(self, start, seconds: float) -> int:
        """Bytes done. A call that takes too long is cancelled, and Windows is waited for before its buffer is freed."""
        ov = _Overlapped(event=self.k.CreateEventW(None, True, False, None))
        n = wintypes.DWORD()
        try:
            if not start(ctypes.byref(ov)) and ctypes.get_last_error() != 997:   # 997 = still running
                return 0
            if self.k.WaitForSingleObject(ov.event, int(seconds * 1000)):
                self.k.CancelIoEx(self.h, ctypes.byref(ov))
            return n.value if self.k.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(n), True) else 0
        finally:
            self.k.CloseHandle(ov.event)

    def device_id(self) -> bytes:
        buf = ctypes.create_string_buffer(1024)
        n = self._io(lambda ov: self.k.DeviceIoControl(self.h, _GET_1284_ID, None, 0, buf, 1024, None, ov), 3)
        return buf.raw[:n]

    def write(self, data: bytes) -> None:
        self._io(lambda ov: self.k.WriteFile(self.h, data, len(data), None, ov), 3)

    def read(self, seconds: float) -> bytes:
        buf = ctypes.create_string_buffer(64)
        n = self._io(lambda ov: self.k.ReadFile(self.h, buf, 64, None, ov), seconds)
        return buf.raw[:n]


def ask(port, seconds: float = 3) -> str:
    port.write(ASK)
    end, answer = time.monotonic() + seconds, b""
    while not is_pr2(answer) and (left := end - time.monotonic()) > 0:
        answer += port.read(left)
        time.sleep(0.05)
    if is_pr2(answer):
        return READY
    port.write(b"\0")          # in ESC/P2, ESC j waits for one more byte: 0 = do not move the paper
    return NOT_PR2


def look(paths=None, open_port=None) -> str:
    """READY, NOT_FOUND, IN_USE or NOT_PR2."""
    if paths is None:
        paths = _usb_printers() if os.name == "nt" else []
    busy = False
    for path in paths:
        try:
            port = (open_port or _Port)(path)
        except OSError as e:
            # Epson's USB number is 04b8: another maker's printer that is busy says nothing about this one
            busy = busy or (getattr(e, "winerror", None) in (5, 32) and "vid_04b8" in path.lower())
            continue
        try:
            if is_plq(port.device_id()):
                return ask(port)
        finally:
            port.close()
    return IN_USE if busy else NOT_FOUND
