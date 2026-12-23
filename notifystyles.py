"""How an admin notification looks on the CSP's screen. The admin picks one of five styles:

  full    covers the screen (lockui.show_fullscreen; the look for a message without a poster is here)
  toast   card at the bottom right, above the taskbar
  top     scrolling line across the top
  bottom  the same line, just above the taskbar
  popup   card in the middle of the screen

A poster without a message text ("image") is shown as it is: only the picture, in the middle of the screen.

A scrolling line can stay for as long as the admin chose ("secs") and come again ("repeat"). When its text has run
SKIP_AFTER times it also offers Skip, which ends its repeats on this PC.

Every style closes with ✕ and also by itself. Only "full" takes the keyboard: the others never do, so a CSP who is
typing in a bank page is not interrupted.

The style travels as four invisible characters at the end of the title. The Google script needs no change for it,
and a BC Cloud too old to know the styles just shows the message full screen.
"""
from __future__ import annotations

import json
import os
import threading
import time
import tkinter as tk

import updater as up
from lang import T

# keep in step with docs/admin.html (MARK) and the Android admin app
MARKS = {"toast": "\u200b\u200b\u200c\u200b", "top": "\u200b\u200c\u200b\u200b",
         "bottom": "\u200b\u200c\u200c\u200b", "popup": "\u200b\u200b\u200b\u200b"}
SECONDS = {"toast": 20, "popup": 30, "top": 60, "bottom": 60, "image": 15}      # closes by itself after this
SKIP_AFTER = 2                                         # runs of the text (or showings) before Skip is offered
SKIPS = up.ROOT / "message_skips.json"
_runs: dict[str, int] = {}                             # message -> how often its text has run through
RED, YELLOW, NAVY = "#C4161C", "#FFE100", "#06205C"


def split_title(title: str) -> tuple[str, str]:
    """(title without the invisible mark, style)."""
    for style, mark in MARKS.items():
        if title.endswith(mark):
            return title[:-len(mark)].rstrip(), style
    return title, "full"


def decode(messages: list) -> list:
    """Messages as the server sent them -> a clean title plus "style" on each."""
    out = []
    for m in messages:
        if isinstance(m, dict):
            title, style = split_title(str(m.get("title") or ""))
            out.append(dict(m, title=title, style=style))
    return out


def repeat_of(m: dict) -> tuple[float, float]:
    """(seconds between two showings, end time) of a scrolling message the admin set to repeat, else (0, 0)."""
    r = m.get("repeat")
    try:
        if m.get("style") in ("top", "bottom") and not m.get("image") and float(r["every"]) >= 1:
            return float(r["every"]) * 60, float(r["until"])
    except (TypeError, KeyError, ValueError):
        pass
    return 0, 0


def seconds_of(m: dict, style: str) -> int:
    """How long it stays on the screen. Only a scrolling line has its own time."""
    try:
        s = round(float(m.get("secs") or 0))
        if style in ("top", "bottom") and 3 <= s <= 3600:
            return s
    except (TypeError, ValueError):
        pass
    return SECONDS[style]


def _skips() -> dict:
    try:
        d = json.loads(SKIPS.read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def skipped(m: dict) -> bool:
    """The CSP pressed Skip for this repeat. A new end time from the admin is a new repeat."""
    return _skips().get(str(m.get("id"))) == repeat_of(m)[1]


def skip(m: dict) -> None:
    now, until = time.time(), repeat_of(m)[1]
    if until <= now:
        return
    d = {k: v for k, v in _skips().items() if isinstance(v, (int, float)) and v > now}
    d[str(m.get("id"))] = until
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        SKIPS.write_text(json.dumps(d), encoding="utf-8")
    except OSError as e:
        up.log.warning("skip: %s", e)


def next_repeat(messages: list, shown_at: dict, now: float) -> dict | None:
    """The repeating message whose turn it is: due, and waiting longest. So however often one comes and however long it
    stays, the others get their turn. shown_at: when each was last on the screen (one not in it starts to wait now)."""
    best, late = None, -1.0
    for m in messages:
        every, until = repeat_of(m)
        if not every or now >= until or skipped(m):
            continue
        over = now - shown_at.setdefault(m.get("id"), now) - every
        if over >= 0 and over > late:
            best, late = m, over
    return best


def is_old(m: dict) -> bool:
    """No longer news: the server says so (more than a day old, or its repeat is over), or its repeat ended meanwhile."""
    try:
        return bool(m.get("old")) or bool(m.get("repeat")) and time.time() >= float(m["repeat"]["until"])
    except (TypeError, KeyError, ValueError):
        return False


def clock(s: int) -> str:
    return str(s) if s < 100 else f"{s // 60}:{s % 60:02d}"


def one_line(m: dict) -> str:
    return "   •   ".join(s.strip() for s in str(m.get("text") or "").replace("**", "").splitlines() if s.strip())


# ---------------------------------------------------------------- pictures

def megaphone(size: int, body: str, front: str, rays: bool = False):
    """Megaphone picture, size px high. None without Pillow (the message then shows without it)."""
    try:
        from PIL import Image, ImageDraw, ImageTk
        k = 4 * size / 100
        im = Image.new("RGBA", (int((140 if rays else 100) * k), int(100 * k)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)

        def poly(color, *pts):
            d.polygon([(x * k, y * k) for x, y in pts], fill=color)
        poly(body, (24, 62), (42, 62), (48, 92), (32, 94))                              # handle
        d.rounded_rectangle([4 * k, 36 * k, 34 * k, 68 * k], 9 * k, fill=body)          # back
        poly(front, (30, 36), (78, 12), (78, 90), (30, 68))                             # horn
        d.ellipse([68 * k, 8 * k, 92 * k, 94 * k], fill=body)                           # mouth
        d.ellipse([75 * k, 24 * k, 87 * k, 78 * k], fill=front if front != body else "white")
        if rays:
            for x1, y1, x2, y2 in ((98, 26, 110, 6), (104, 42, 130, 28), (106, 58, 134, 60)):
                d.line([x1 * k, y1 * k, x2 * k, y2 * k], fill="#FFD400", width=int(6 * k))
        return ImageTk.PhotoImage(im.resize((im.width // 4, im.height // 4), Image.LANCZOS))
    except Exception as e:  # noqa: BLE001
        up.log.warning("megaphone picture: %s", e)
        return None


def _picture(parent, img, bg):
    lb = tk.Label(parent, image=img or "", bg=bg, bd=0)
    lb.image = img
    return lb


# ---------------------------------------------------------------- full screen, message without a poster

def build_full(win, m: dict, close) -> None:
    import lockui
    bg, inner = "#062A9B", "#0A36B8"
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    win.configure(bg=bg)
    panel = tk.Frame(win, bg=inner, highlightbackground="#4F86F7", highlightthickness=2)
    panel.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.96, relheight=0.94)
    box = tk.Frame(panel, bg=inner)
    box.place(relx=0.5, rely=0.5, anchor="center")
    text = str(m.get("text") or "")
    short = len(text) <= 220 and text.count("\n") <= 3        # a long notice gets smaller type, from the left
    img = megaphone(int(sh * (0.18 if short else 0.09)), "#E3222A", "#FFFFFF", rays=True)
    if img:
        _picture(box, img, inner).pack(pady=(0, 10))
    tk.Label(box, text=(m.get("title") or "Message").replace("**", ""), bg=inner, fg="white", justify="center",
             font=("Segoe UI", 36 if short else 24, "bold"), wraplength=int(sw * 0.84)).pack()
    if text:
        size = 20 if short else 13
        t = lockui.rich_text(box, text, inner, "white", size, int(sw * (0.6 if short else 0.7)), YELLOW,
                             max_lines=max(5, int(sh * 0.5) // (size * 2)))
        if short:
            t.tag_configure("mid", justify="center")
            t.tag_add("mid", "1.0", "end")
        t.pack(pady=(12, 0))
    tk.Button(box, text="OK", command=close, bg="#FFD400", fg="#0B1E3F", activebackground="#FFE566", bd=0,
              relief="flat", cursor="hand2", width=10, pady=4,
              font=("Segoe UI", 20 if short else 16, "bold")).pack(pady=(24, 0))


# ---------------------------------------------------------------- the four small styles

def _work_area(win) -> tuple[int, int, int, int]:
    """Main screen without the taskbar: left, top, right, bottom."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            r = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0) and r.right > r.left:
                return r.left, r.top, r.right, r.bottom
        except Exception as e:  # noqa: BLE001
            up.log.warning("work area: %s", e)
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()


def _round(win, radius: int) -> None:
    """Rounded corners: Windows 11 draws them itself, on Windows 10 the window is cut to shape."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes
        u32, gdi = ctypes.windll.user32, ctypes.windll.gdi32
        u32.GetAncestor.argtypes, u32.GetAncestor.restype = [wintypes.HWND, ctypes.c_uint], wintypes.HWND
        h = u32.GetAncestor(win.winfo_id(), 2)
        v = ctypes.c_int(2)
        if ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(h), 33, ctypes.byref(v), 4) == 0:
            return
        gdi.CreateRoundRectRgn.restype = wintypes.HANDLE
        rgn = gdi.CreateRoundRectRgn(0, 0, win.winfo_width() + 1, win.winfo_height() + 1, radius, radius)
        u32.SetWindowRgn(wintypes.HWND(h), wintypes.HANDLE(rgn), True)
    except Exception as e:  # noqa: BLE001
        up.log.warning("round corners: %s", e)


def _card(win, m: dict, close, k: float, popup: bool) -> None:
    """White card: BC Cloud and ✕ on top, megaphone, red title, text (and OK in the popup)."""
    import lockui
    width = int((520 if popup else 400) * k)
    win.configure(bg="#B9C9E2")
    f = tk.Frame(win, bg="white")
    f.pack(padx=1, pady=1)
    pad = int(16 * k)
    head = tk.Frame(f, bg="white")
    head.pack(fill="x", padx=(pad, 6), pady=(6, 0))
    tk.Label(head, text="☁", bg="white", fg="#1462E6", font=("Segoe UI Symbol", 15)).pack(side="left")
    tk.Label(head, text="BC Cloud", bg="white", fg="#0B1E3F", font=("Segoe UI", 11, "bold")).pack(side="left", padx=6)
    win._xbtn = tk.Button(head, command=close, bg="white", fg="#0B1E3F", activebackground="#C62828", bd=0,
                          activeforeground="white", relief="flat", font=("Segoe UI", 13), cursor="hand2", padx=8)
    win._xbtn.pack(side="right")
    tk.Frame(f, bg="#D5E0F0", height=1).pack(fill="x", padx=pad, pady=(4, 0))
    body = tk.Frame(f, bg="white")
    body.pack(fill="x", padx=pad, pady=(12, 14))
    icon = int((76 if popup else 56) * k)
    img = megaphone(icon, "#D81E26", "#D81E26")
    if img:
        _picture(body, img, "white").pack(side="left", anchor="n", pady=4)
        tk.Frame(body, bg="#8FA6CC", width=1).pack(side="left", fill="y", padx=12)
    tw = width - 2 * pad - icon - 26
    right = tk.Frame(body, bg="white")
    right.pack(side="left", fill="both", expand=True)
    tk.Label(right, text=(m.get("title") or "Message").replace("**", ""), bg="white", fg=RED, justify="left",
             font=("Segoe UI", 16 if popup else 13, "bold"), wraplength=tw).pack(anchor="w")
    if m.get("text"):
        t = lockui.rich_text(right, m["text"], "white", "#142F4B", 12 if popup else 10, tw, NAVY,
                             max_lines=12 if popup else 8)
        t.pack(anchor="w", pady=(2, 0))

        def more():                                      # a long text is cut here: say where the rest is
            if t.winfo_exists() and t.yview()[1] < 1:
                tk.Label(right, text="Read all of it in BC Cloud, under the 🔔 bell", bg="white", fg="#1462E6",
                         font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 0))
        win.after(180, more)
    if popup:
        tk.Button(f, text="OK", command=close, bg="#1462E6", fg="white", activebackground="#0F4FBB",
                  activeforeground="white", bd=0, relief="flat", cursor="hand2", width=12, pady=4,
                  font=("Segoe UI", 12, "bold")).pack(pady=(0, 16))


def _ticker(win, m: dict, close, k: float, width: int, alive, seconds: int) -> None:
    """One line across the screen: the title stays at the left, the text runs from right to left."""
    import tkinter.font as tkfont
    h = int(46 * k)
    bg, fg, title_bg, title_fg = YELLOW, "#0B1E3F", "#D3121A", "white"
    c = tk.Canvas(win, width=width, height=h, bg=bg, bd=0, highlightthickness=0)
    c.pack()
    big, font = tkfont.Font(family="Segoe UI", size=15, weight="bold"), tkfont.Font(family="Segoe UI", size=14,
                                                                                    weight="bold")
    title, text = (m.get("title") or "Message").replace("**", ""), one_line(m)
    short = title
    while big.measure(short) > width * 0.4 and len(short) > 4:
        short = short[:-2].rstrip()
    if short != title or not text:                       # what does not fit at the left runs with the text
        text = title + ("   •   " + text if text else "")
        short += "…" if short != title else ""
    icon = megaphone(int(h * 0.62), "white", "white")
    c._icon = icon
    iw = int(h * 0.62) if icon else 0
    end = 14 + iw + 12 + big.measure(short) + 18         # where the title block ends
    run = c.create_text(width, h // 2, text=text, fill=fg, font=font, anchor="w")
    slant = int(h * 0.35)
    c.create_polygon(0, 0, end + slant, 0, end, h, 0, h, fill=title_bg, outline=title_bg)      # hides the text behind it
    for i in (1, 2):
        x = end + i * 11
        c.create_polygon(x + slant - 5, 0, x + slant, 0, x, h, x - 5, h, fill=title_bg, outline=title_bg)
    if icon:
        c.create_image(14, h // 2, image=icon, anchor="w")
    c.create_text(14 + iw + 12, h // 2, text=short, fill=title_fg, font=big, anchor="w")
    win._xbtn = tk.Button(win, command=close, bg=title_bg, fg="white", bd=0, relief="flat",
                          activebackground="#8E0F14", activeforeground="white", font=("Segoe UI", 13, "bold"),
                          cursor="hand2", width=5 if seconds < 100 else 7)
    win._xbtn.place(x=width, y=0, height=h, anchor="ne")
    i = str(m.get("id"))

    def on_skip():
        up.log.info("message skipped: %s", i)
        skip(m)
        close()

    def ran():                                           # the text (or the message) came once more
        _runs[i] = _runs.get(i, 0) + 1
        offer()

    def offer():
        if _runs.get(i, 0) >= SKIP_AFTER and not getattr(win, "_skip", None):
            win._skip = tk.Button(win, text=T("Skip"), command=on_skip, bg=NAVY, fg="white", bd=0, relief="flat",
                                  activebackground="#0B57D0", activeforeground="white", cursor="hand2", padx=18,
                                  font=("Segoe UI", 13, "bold"))
            win._skip.place(x=width - win._xbtn.winfo_reqwidth(), y=0, height=h, anchor="ne")
    offer()
    length, speed = font.measure(text), 130 * k          # px a second: readable, and the same on slow PCs
    pos = win._pos = {"x": width * 0.75, "t": time.time(), "runs": 0}

    def move():
        if not alive():
            return
        now = time.time()
        pos["x"] -= speed * min(0.2, now - pos["t"])
        pos["t"] = now
        if pos["x"] < end - length:
            pos["x"] = width
            pos["runs"] += 1
            ran()
        c.coords(run, pos["x"], h // 2)
        win.after(25, move)
    move()


# ---------------------------------------------------------------- only a picture

def image_only(m: dict) -> bool:
    return bool(m.get("image")) and not str(m.get("text") or "").strip()


def _load_picture(m: dict, width: int, height: int):
    """Worker thread: download the poster and make it fit in width x height. None if that fails."""
    import lockui
    try:
        from PIL import Image, ImageOps
        path = lockui.fetch_poster(m)
        if not path:
            return None
        with Image.open(path) as src:
            src.draft("RGB", (width, height))             # a big JPEG opens faster, already smaller
            im = ImageOps.exif_transpose(src).convert("RGBA")
        im.thumbnail((width, height), Image.LANCZOS)      # only ever smaller, always in its own shape
        flat = Image.new("RGB", im.size, "white")
        flat.paste(im, mask=im.getchannel("A"))
        return flat
    except Exception as e:  # noqa: BLE001
        up.log.warning("poster picture: %s", e)
        return None


def _show_image(messages: list, master, on_done) -> None:
    """Load the picture first, then open its window: the CSP never sees an empty one."""
    import lockui
    m = messages[0]
    left, top, right, bottom = _work_area(master)
    size = int((right - left) * 0.9), int((bottom - top) * 0.88)
    lockui.FS_STATE.update(open_since=time.time(), limit=60)
    got: list = []
    threading.Thread(target=lambda: got.append(_load_picture(m, *size)), daemon=True).start()

    def poll():                                           # Tk only from the main thread
        if not got:
            master.after(150, poll)
        elif got[0]:
            _open(messages, "image", master, on_done, got[0])
        else:
            text = "The picture could not load. Open BC Cloud and press the 🔔 bell to see it."
            _open([dict(m, text=text)] + messages[1:], "popup", master, on_done)
    poll()


def _picture_window(win, pic, close) -> None:
    """Just the picture, with a red ✕ on its top right corner."""
    from PIL import ImageTk
    win.configure(bg="#8796AD")
    img = ImageTk.PhotoImage(pic, master=win)
    f = tk.Frame(win, bg="white", width=max(120, pic.width), height=max(60, pic.height))
    f.pack_propagate(False)
    f.pack(padx=1, pady=1)
    _picture(f, img, "white").pack(expand=True)
    win._xbtn = tk.Button(win, command=close, bg="#C62828", fg="white", activebackground="#8E0F14", bd=0,
                          activeforeground="white", relief="flat", font=("Segoe UI", 15, "bold"), cursor="hand2",
                          width=5, pady=2)
    win._xbtn.place(relx=1, x=-1, y=1, anchor="ne")


def show(messages: list, colors: dict, master, on_done=None) -> None:
    """Show the newest message in its own style."""
    import lockui
    if not messages:
        return
    m = messages[0]
    if image_only(m):
        _show_image(messages, master, on_done)
    elif m.get("style") not in MARKS or m.get("image"):   # a poster beside a text needs the whole screen
        lockui.show_fullscreen(messages, colors, master=master, on_done=on_done)
    else:
        _open(messages, m["style"], master, on_done)


def _open(messages: list, style: str, master, on_done, pic=None) -> None:
    """One small window: it opens without taking the keyboard, counts down in its ✕ and closes."""
    import lockui
    m = messages[0]
    seconds = seconds_of(m, style)
    win = tk.Toplevel(master)
    win.title("BC Cloud message")                         # BC Cloud's 5 s sweep looks for this title
    win.overrideredirect(True)
    win.geometry("+-9000+0")                              # built out of sight (hiding and showing it would take the focus)
    win.attributes("-topmost", True)
    win.protocol("WM_DELETE_WINDOW", lambda: None)
    lockui.mark(messages, seen=True, popped=True)         # the older ones stay under the bell
    lockui.FS_STATE.update(open_since=time.time(), limit=seconds)
    state = {"open": True}

    def closed():
        lockui.FS_STATE["ticker"] = None
        if getattr(win, "_pos", None) and not win._pos["runs"]:
            _runs[str(m.get("id"))] = _runs.get(str(m.get("id")), 0) + 1      # too short for its text: a showing counts
        if on_done:
            on_done()
    close = lockui.closer(win, state, closed)

    def end():                                            # by BC Cloud, not by the CSP
        state["auto"] = True
        close()
    k = max(1.0, win.winfo_fpixels("1i") / 96)
    left, top, right, bottom = _work_area(win)
    try:
        if style in ("top", "bottom"):
            _ticker(win, m, close, k, right - left, lambda: state["open"], seconds)
            lockui.FS_STATE["ticker"] = (m.get("id"), end)
        elif style == "image":
            _picture_window(win, pic, close)
        else:
            _card(win, m, close, k, style == "popup")
    except Exception as e:  # noqa: BLE001
        up.log.warning("message style %s: %s", style, e)
        end()                                             # not the CSP's doing
        return

    def place():
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        x, y = {"top": (left, top), "bottom": (left, bottom - h), "toast": (right - w - 16, bottom - h - 16),
                }.get(style, ((left + right - w) // 2, (top + bottom - h) // 2))
        win.geometry(f"{w}x{h}+{x}+{y}")

    def settle(n=0):                                      # the text finds its height a moment after it is drawn
        if not state["open"]:
            return
        place()
        win.update_idletasks()
        if style in ("toast", "popup"):
            _round(win, int(22 * k))
        if n < 2:
            win.after(200, settle, n + 1)
    win.update_idletasks()
    settle()
    t0 = time.time()

    def tick():
        if not state["open"]:
            return
        s = round(seconds - (time.time() - t0))
        if s <= 0:
            end()
            return
        try:
            win._xbtn.configure(text=f"✕ {clock(s)}")
            win.lift()
        except tk.TclError:
            pass
        win.after(1000, tick)
    tick()
