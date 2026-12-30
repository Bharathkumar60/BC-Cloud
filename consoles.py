"""The black windows of the Morpho software (found at a CSP on 30 Dec 2026).

RDServiceL1.exe and MorphoAgent.exe are console programs that hide their own window as soon as they start. When Windows
Terminal is the default terminal (Windows 11), that does nothing: the two windows stay on the screen, on top of SBI
Kiosk, and installing Morpho again does not help. Closing one ends the program, and its service opens a new one.

Only on a PC where such a window stays open:
* The Windows setting "default terminal" of the signed-in user is set to the classic console, the same two values as in
  IDEMIA's own TerminalSetting.bat. From the next start of the services on, the programs can hide themselves.
* The windows that are open now are hidden, not closed: the fingerprint software goes on working.
"""
from __future__ import annotations

import ctypes
import os
import re

import updater as up

IS_WINDOWS = os.name == "nt"
CLASSIC = "{B23D10C0-E52E-411E-9D5B-C09FDF709C7D}"
KEY = r"Console\%%Startup"
VALUES = ("DelegationConsole", "DelegationTerminal")
CLASSES = ("CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass")
# the whole title, so that a window with the CSP's own work in it is never touched
TITLE = re.compile(r"[A-Z]:\\(IdemiaL1RdService\\(RDService\\)?RDServiceL1|MorphoAgent\\MorphoAgent)\.exe\Z", re.I)


def is_ours(title: str, window_class: str) -> bool:
    return window_class in CLASSES and bool(TITLE.match(title.strip()))


def _user32():
    from ctypes import wintypes as w
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.IsWindowVisible.argtypes = [w.HWND]
    u.GetWindowTextW.argtypes = u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    return u


def visible() -> dict[int, str]:
    """{window: title} of the Morpho console windows on the screen."""
    if not IS_WINDOWS:
        return {}
    from ctypes import wintypes as w
    u, out = _user32(), {}

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(h, _):
        if u.IsWindowVisible(h):
            cls, title = ctypes.create_unicode_buffer(100), ctypes.create_unicode_buffer(300)
            u.GetClassNameW(h, cls, 100)
            if cls.value in CLASSES:
                u.GetWindowTextW(h, title, 300)
                if is_ours(title.value, cls.value):
                    out[h] = title.value
        return True
    u.EnumWindows(each, 0)
    return out


def hide(windows) -> None:
    u = _user32()
    for h in windows:
        u.ShowWindow(h, 0)                   # SW_HIDE


def user_sid() -> str:
    """The Windows user in front of this screen. BC Cloud runs as administrator, which can be another account."""
    from ctypes import wintypes as w
    k, a, u = (ctypes.WinDLL(n, use_last_error=True) for n in ("kernel32", "advapi32", "user32"))
    u.GetShellWindow.restype = w.HWND
    u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    k.OpenProcess.argtypes, k.OpenProcess.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
    k.CloseHandle.argtypes = k.LocalFree.argtypes = [w.HANDLE]
    a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
    a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    pid = w.DWORD()
    u.GetWindowThreadProcessId(u.GetShellWindow(), ctypes.byref(pid))       # explorer.exe
    process = k.OpenProcess(0x1000, False, pid.value) if pid.value else None
    if not process:
        return ""
    token, text, need = w.HANDLE(), ctypes.c_void_p(), w.DWORD()
    try:
        if not a.OpenProcessToken(process, 0x0008, ctypes.byref(token)):
            return ""
        a.GetTokenInformation(token, 1, None, 0, ctypes.byref(need))        # TokenUser
        buf = ctypes.create_string_buffer(need.value or 256)
        if not a.GetTokenInformation(token, 1, buf, len(buf), ctypes.byref(need)):
            return ""
        sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p)).contents.value
        if not a.ConvertSidToStringSidW(sid, ctypes.byref(text)):
            return ""
        return ctypes.wstring_at(text.value)
    finally:
        if text.value:
            k.LocalFree(text)
        if token.value:
            k.CloseHandle(token)
        k.CloseHandle(process)


def _root():
    import winreg
    sid = user_sid()
    return (winreg.HKEY_USERS, sid + "\\" + KEY) if sid else (winreg.HKEY_CURRENT_USER, KEY)


def classic() -> bool:
    import winreg
    try:
        with winreg.OpenKey(*_root()) as k:
            return all(str(winreg.QueryValueEx(k, v)[0]).upper() == CLASSIC for v in VALUES)
    except OSError:
        return False


def set_classic() -> bool:
    import winreg
    root, path = _root()
    try:
        with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as k:
            for v in VALUES:
                winreg.SetValueEx(k, v, 0, winreg.REG_SZ, CLASSIC)
    except OSError as e:
        up.log.warning("default terminal: %s", e)
    return classic()


def fix() -> bool:
    """True when the setting is right and no such window is on the screen any more."""
    ok = classic() or set_classic()
    hide(visible())
    return ok and not visible()
