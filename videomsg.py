"""Video in admin notifications.

A message with a video (YouTube or Google Drive link) pops up as its own window that covers the screen like the
other messages: title, the video, the text, and a big ✕. It is an Edge window with no address bar showing
docs/video.html (GitHub Pages), in its own empty profile, so the CSP's browser and the SBI Kiosk window are not
touched. The ✕ (or Esc) in the page tells BC Cloud through 127.0.0.1 to close it; BC Cloud also closes it when a
YouTube video ends, and always after VIDEO_MAX_S, so it can never stay on the screen.
"""
from __future__ import annotations

import base64
import json
import re
import subprocess
import threading
import time

import updater as up
import kiosk

PAGE = "https://bharathkumar60.github.io/BC-Cloud/video.html"
PROFILE = kiosk.DIR / "video-profile"
VIDEO_MAX_S = 20 * 60                       # longest a video message stays without the CSP closing it
TITLE = "BC Cloud video message"
_close = threading.Event()
_proc: dict = {"p": None}
kiosk.on_video_close = lambda: _close.set()


def video_of(m: dict) -> dict | None:
    """{"y": youtube id} or {"d": drive file id} for a message with a video, else None.
    YouTube links also work in the poster field (until the server has the video column)."""
    vid = str(m.get("video") or "").strip()
    for link in (vid, str(m.get("image") or "").strip()):
        y = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/))([\w-]{11})", link)
        if y:
            return {"y": y.group(1)}
    d = re.search(r"/d/([\w-]{20,})|[?&]id=([\w-]{20,})", vid)
    if d and "drive.google.com" in vid:
        return {"d": d.group(1) or d.group(2)}
    return None


def page_url(m: dict) -> str:
    v = video_of(m) or {}
    data = dict(v, t=str(m.get("title") or ""), x=str(m.get("text") or "")[:3000], p=kiosk.PROXY_PORT)
    raw = base64.urlsafe_b64encode(json.dumps(data, ensure_ascii=False).encode("utf-8")).decode().rstrip("=")
    return f"{PAGE}#{raw}"


def request_close() -> None:
    """Called by BC Cloud's 127.0.0.1 service when the page's ✕ is pressed (or the YouTube video ended)."""
    _close.set()


def _keep_on_top(pid_alive) -> None:
    """Keep the video window in front (like the other messages) while it is open."""
    try:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_uint]
        u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u32.IsWindowVisible.argtypes = [wintypes.HWND]
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    except Exception as e:  # noqa: BLE001
        up.log.warning("video on top: %s", e)
        return
    found: list = []

    def each(h, _):
        n = u32.GetWindowTextLengthW(h)
        if n and u32.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(h, b, n + 1)
            if b.value.startswith(TITLE):
                found.append(h)
        return True
    cb = proto(each)
    said = False
    while pid_alive():
        try:
            found.clear()
            u32.EnumWindows(cb, 0)
            for h in found:
                r = u32.SetWindowPos(h, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
                if not said:
                    up.log.info("video window in front: %s (%s)", bool(r), ctypes.GetLastError() if not r else "ok")
                    said = True
        except Exception as e:  # noqa: BLE001
            up.log.warning("video on top: %s", e)
            return
        time.sleep(1)


def show(m: dict, on_done=None, on_top: bool = True) -> bool:
    """Open the video message window. on_done runs (in a thread) once it is closed. False if no Edge/Chrome."""
    exe = kiosk.browser()
    if not exe or not video_of(m):
        return False
    close()
    _close.clear()
    PROFILE.mkdir(parents=True, exist_ok=True)
    args = [str(exe), f"--user-data-dir={PROFILE}", f"--app={page_url(m)}", "--start-maximized",
            "--autoplay-policy=no-user-gesture-required", "--no-first-run", "--no-default-browser-check",
            "--disable-sync", "--disable-extensions", "--disable-background-mode", "--disable-features=Translate"]
    try:
        p = subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        up.log.warning("video message: %s", e)
        return False
    _proc["p"] = p
    up.log.info("video message on screen: %s", m.get("id"))
    t0 = time.time()

    def watch():
        why = "closed"
        while p.poll() is None:
            if _close.wait(0.5):
                why = "✕"
                break
            if time.time() - t0 > VIDEO_MAX_S:
                why = "time limit"
                break
        _kill(p)
        up.log.info("video message closed (%s)", why)
        if on_done:
            try:
                on_done()
            except Exception as e:  # noqa: BLE001
                up.log.warning("video message (after): %s", e)
    threading.Thread(target=watch, daemon=True, name="video-message").start()
    if on_top:
        threading.Thread(target=_keep_on_top, args=(lambda: p.poll() is None and not _close.is_set(),),
                         daemon=True).start()
    return True


def _kill(p) -> None:
    if p.poll() is None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)


def close() -> None:
    p = _proc.get("p")
    if p is not None:
        _close.set()
        _kill(p)
