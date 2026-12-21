"""BC Cloud: login screen (User ID + password + PC lock) and the bell / messages window."""
from __future__ import annotations

import json
import threading
import urllib.request
import webbrowser
from pathlib import Path
import tkinter as tk

import auth
import updater as up

SEEN_FILE = up.ROOT / "messages_seen.json"
POSTERS = up.ROOT / "posters"
MAX_POSTER = 15 * 1024 * 1024


# ---------------------------------------------------------------- seen / popped message ids

def _seen() -> dict:
    try:
        d = json.loads(SEEN_FILE.read_text("utf-8"))
        return {"seen": list(d.get("seen", [])), "popped": list(d.get("popped", []))}
    except (OSError, ValueError):
        return {"seen": [], "popped": []}


def _save_seen(d: dict) -> None:
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        SEEN_FILE.write_text(json.dumps({"seen": d["seen"][-300:], "popped": d["popped"][-300:]}), encoding="utf-8")
    except OSError:
        pass


def unread(messages: list) -> list:
    s = set(_seen()["seen"])
    return [m for m in messages if m.get("id") not in s]


def not_popped(messages: list) -> list:
    s = set(_seen()["popped"])
    return [m for m in messages if m.get("id") not in s]


def mark(messages: list, seen: bool = True, popped: bool = True) -> None:
    d = _seen()
    for m in messages:
        if seen and m.get("id") not in d["seen"]:
            d["seen"].append(m["id"])
        if popped and m.get("id") not in d["popped"]:
            d["popped"].append(m["id"])
    _save_seen(d)


# ---------------------------------------------------------------- posters

def fetch_poster(msg: dict) -> Path | None:
    """Download a message's poster once (runs in a worker thread)."""
    url = str(msg.get("image") or "")
    if not url.startswith("https://"):
        return None
    POSTERS.mkdir(parents=True, exist_ok=True)
    path = POSTERS / f"{msg['id']}.img"
    if path.exists() and path.stat().st_size > 0:
        return path
    try:
        req = urllib.request.Request(url, headers={"User-Agent": up.USER_AGENT})
        with urllib.request.urlopen(req, timeout=40) as r:
            data = r.read(MAX_POSTER + 1)
        if len(data) > MAX_POSTER or data[:15].lower().startswith((b"<!doctype", b"<html")):
            return None
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)
        return path
    except Exception as e:  # noqa: BLE001
        up.log.warning("poster %s: %s", url, e)
        return None


def poster_image(path: Path, width: int):
    """PhotoImage scaled to width (main thread only). JPEG needs Pillow; PNG/GIF work without it."""
    try:
        from PIL import Image, ImageTk
        im = Image.open(path)
        im.thumbnail((width, 3000))
        return ImageTk.PhotoImage(im)
    except ImportError:
        try:
            img = tk.PhotoImage(file=str(path))
            k = max(1, -(-img.width() // width))
            return img.subsample(k, k) if k > 1 else img
        except tk.TclError:
            return None
    except Exception as e:  # noqa: BLE001
        up.log.warning("poster unreadable %s: %s", path, e)
        return None


# ---------------------------------------------------------------- login overlay

def white_logo(path, height: int):
    """The BC Cloud logo in solid white (for the dark side panel). Needs Pillow."""
    try:
        from PIL import Image, ImageOps, ImageTk
        im = Image.open(path).convert("RGBA")          # blue logo on a white ground
        a = ImageOps.invert(im.convert("L")).point(lambda v: min(255, v * 2))
        w = Image.new("RGBA", im.size, (255, 255, 255, 255))
        w.putalpha(a)
        w.thumbnail((height * 4, height))
        return ImageTk.PhotoImage(w)
    except Exception:  # noqa: BLE001
        return None


class LoginOverlay(tk.Frame):
    """Covers the whole BC Cloud window until the PC is logged in: a blue brand panel on the
    left, the login form on the right."""

    FEATURES = ("Automatic software & driver updates", "Morpho RD, PeriServices, GPS in one place",
                "Messages and posters from BC Cloud admin", "Your ID is locked to this PC for safety")

    def __init__(self, app, colors: dict, logo=None, logo_path=None):
        super().__init__(app, bg=colors["navy"])
        self.app, self.C = app, colors
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        self._imgs = []
        # left: brand panel drawn on a canvas (soft gradient + cloud shapes)
        self.side = tk.Canvas(self, bg=colors["navy"], highlightthickness=0)
        self.side.place(relx=0, rely=0, relwidth=0.46, relheight=1)
        wl = white_logo(logo_path, 64) if logo_path else None
        if wl:
            self._imgs.append(wl)
        self._white_logo = wl
        self.side.bind("<Configure>", self._draw_side)
        # right: form
        right = tk.Frame(self, bg="white")
        right.place(relx=0.46, rely=0, relwidth=0.54, relheight=1)
        box = tk.Frame(right, bg="white")
        box.place(relx=0.5, rely=0.5, anchor="center", width=360)
        if logo:
            tk.Label(box, image=logo, bg="white").pack(anchor="w", pady=(0, 18))
        tk.Label(box, text="Welcome back", bg="white", fg=colors["text"],
                 font=("Segoe UI Semibold", 20)).pack(anchor="w")
        self.info = tk.Label(box, text="Checking your login…", bg="white", fg=colors["muted"], font=("Segoe UI", 10),
                             wraplength=350, justify="left")
        self.info.pack(anchor="w", pady=(2, 18))
        self.form = tk.Frame(box, bg="white")
        self.uid = self._field(self.form, "User ID", "👤")
        self.pw = self._field(self.form, "Password", "🔒", secret=True)
        self.btn = tk.Button(self.form, text="Log in", command=self.submit, bg=colors["blue"], fg="white",
                             activebackground=colors["blue2"], activeforeground="white", bd=0, relief="flat",
                             font=("Segoe UI Semibold", 11), cursor="hand2", pady=9)
        self.btn.pack(fill="x", pady=(10, 0))
        self.btn.bind("<Enter>", lambda e: self.btn.config(bg=colors["blue2"]) if str(self.btn["state"]) == "normal" else None)
        self.btn.bind("<Leave>", lambda e: self.btn.config(bg=colors["blue"]))
        self.pw.bind("<Return>", lambda e: self.submit())
        self.uid.bind("<Return>", lambda e: self.pw.focus_set())
        help_ = tk.Frame(right, bg="white")
        help_.place(relx=0.5, rely=1, anchor="s", y=-18)
        tk.Label(help_, text="Need a User ID or forgot your password? Contact BC Cloud support.",
                 bg="white", fg=colors["muted"], font=("Segoe UI", 8)).pack()

    def _field(self, parent, label, icon, secret=False):
        C = self.C
        tk.Label(parent, text=label, bg="white", fg=C["text"], font=("Segoe UI Semibold", 9)).pack(anchor="w")
        wrap = tk.Frame(parent, bg=C["bg"], highlightthickness=1, highlightbackground=C["line"], highlightcolor=C["blue"])
        wrap.pack(fill="x", pady=(4, 14))
        tk.Label(wrap, text=icon, bg=C["bg"], fg=C["muted"], font=("Segoe UI Emoji", 11)).pack(side="left", padx=(10, 4))
        e = tk.Entry(wrap, font=("Segoe UI", 12), relief="flat", bd=0, bg=C["bg"], fg=C["text"],
                     insertbackground=C["text"], show="•" if secret else "")
        e.pack(side="left", fill="x", expand=True, ipady=8, padx=(2, 8))
        e.bind("<FocusIn>", lambda ev: wrap.config(highlightbackground=C["blue"], highlightthickness=2))
        e.bind("<FocusOut>", lambda ev: wrap.config(highlightbackground=C["line"], highlightthickness=1))
        if secret:
            eye = tk.Label(wrap, text="Show", bg=C["bg"], fg=C["blue"], font=("Segoe UI Semibold", 9), cursor="hand2")
            eye.pack(side="right", padx=10)

            def toggle(_ev=None):
                hidden = e.cget("show") != ""
                e.config(show="" if hidden else "•")
                eye.config(text="Hide" if hidden else "Show")
            eye.bind("<Button-1>", toggle)
        return e

    def _draw_side(self, ev=None):
        c, C = self.side, self.C
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        top, bot = (7, 59, 130), (8, 123, 239)          # navy -> blue
        steps = 60
        for i in range(steps):
            t = i / (steps - 1)
            col = "#%02x%02x%02x" % tuple(int(a + (b - a) * t) for a, b in zip(top, bot))
            c.create_rectangle(0, h * i / steps, w, h * (i + 1) / steps + 1, fill=col, outline="")
        # soft cloud shapes
        for cx, cy, r, col in ((w * 0.85, h * 0.12, 90, "#1e63c4"), (w * 0.1, h * 0.92, 120, "#2f86f0"),
                               (w * 0.95, h * 0.8, 70, "#3d95f5")):
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=col, outline="")
        x = 40
        y = h * 0.22
        if self._white_logo:
            c.create_image(x, y, image=self._white_logo, anchor="w")
        else:
            c.create_text(x, y, text="BC Cloud", fill="white", font=("Segoe UI", 28, "bold"), anchor="w")
        c.create_text(x, y + 56, text="Software & Device Management\nfor SBI BC points", fill="white",
                      font=("Segoe UI Semibold", 13), anchor="nw", width=w - 70)
        yy = y + 130
        for f in self.FEATURES:
            c.create_oval(x, yy + 3, x + 16, yy + 19, fill="#19B8E8", outline="")
            c.create_text(x + 8, yy + 11, text="✓", fill="white", font=("Segoe UI", 8, "bold"))
            c.create_text(x + 28, yy + 11, text=f, fill="#E3EEFF", font=("Segoe UI", 10), anchor="w", width=w - 90)
            yy += 32
        c.create_text(x, h - 28, text="Developed by Bharath Kumar", fill="#BCD4F5", font=("Segoe UI", 9), anchor="w")

    def checking(self) -> None:
        self.form.pack_forget()
        self.info.config(text="Checking your login…", fg=self.C["muted"])

    def ask(self, message: str = "") -> None:
        self.info.config(text=message or "Enter the User ID and password you got from BC Cloud support.",
                         fg=self.C["red"] if message else self.C["muted"])
        self.form.pack(fill="x")
        self.btn.config(state="normal", text="Log in", bg=self.C["blue"])
        (self.pw if self.uid.get() else self.uid).focus_set()

    def submit(self) -> None:
        uid, pw = self.uid.get().strip(), self.pw.get()
        if not uid or not pw:
            self.ask("Enter User ID and password.")
            return
        self.btn.config(state="disabled", text="Logging in…", bg=self.C["blue2"])
        url = self.app.lock_url

        def work():
            try:
                s = auth.login(url, uid, pw)
                self.app.events.put(("auth", s, ""))
            except auth.AuthError as e:
                self.app.events.put(("auth", None, str(e)))
            except auth.Offline:
                self.app.events.put(("auth", None, "No internet. Connect to the internet and try again."))
        threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- messages window

class MessagesWindow(tk.Toplevel):
    def __init__(self, app, colors: dict, messages: list):
        super().__init__(app)
        self.app, self.C = app, colors
        self.title("BC Cloud messages")
        self.configure(bg=colors["bg"])
        w, h = 640, 540
        self.geometry(f"{w}x{h}+{app.winfo_rootx() + 130}+{app.winfo_rooty() + 10}")
        self.transient(app)
        self.images: list = []
        top = tk.Frame(self, bg=colors["navy"])
        top.pack(fill="x")
        tk.Label(top, text="🔔  Messages from BC Cloud", bg=colors["navy"], fg="white",
                 font=("Segoe UI Semibold", 12)).pack(side="left", padx=14, pady=10)
        canvas = tk.Canvas(self, bg=colors["bg"], highlightthickness=0)
        sb = tk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True)
        self.inner = tk.Frame(canvas, bg=colors["bg"])
        win = canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        self.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / 120), "units"), add="+")
        if not messages:
            tk.Label(self.inner, text="No messages yet.", bg=colors["bg"], fg=colors["muted"],
                     font=("Segoe UI", 11)).pack(pady=40)
        new = {m["id"] for m in unread(messages)}
        for m in messages:
            self._card(m, m["id"] in new)
        mark(messages)
        app.refresh_bell()

    def _card(self, m: dict, is_new: bool) -> None:
        C = self.C
        f = tk.Frame(self.inner, bg="white", highlightbackground=C["blue"] if is_new else C["line"], highlightthickness=1)
        f.pack(fill="x", padx=14, pady=7)
        head = tk.Frame(f, bg="white")
        head.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(head, text=m.get("title") or "Message", bg="white", fg=C["navy"],
                 font=("Segoe UI Semibold", 12)).pack(side="left")
        if is_new:
            tk.Label(head, text="NEW", bg=C["red"], fg="white", font=("Segoe UI", 7, "bold"), padx=5).pack(side="left", padx=8)
        tk.Label(head, text=m.get("date", ""), bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(side="right")
        if m.get("text"):
            tk.Label(f, text=m["text"], bg="white", fg=C["text"], font=("Segoe UI", 10), justify="left",
                     wraplength=560, anchor="w").pack(fill="x", padx=12, pady=(6, 4))
        if m.get("image"):
            holder = tk.Label(f, text="Loading poster…", bg="white", fg=C["muted"], cursor="hand2")
            holder.pack(padx=12, pady=(4, 10))
            holder.bind("<Button-1>", lambda e, u=m["image"]: webbrowser.open(u))

            def work(msg=m, lbl=holder):
                p = fetch_poster(msg)
                self.after(0, lambda: self._show_poster(lbl, p))
            threading.Thread(target=work, daemon=True).start()
        else:
            tk.Frame(f, bg="white", height=6).pack()

    def _show_poster(self, lbl: tk.Label, path) -> None:
        if not lbl.winfo_exists():
            return
        img = poster_image(path, 570) if path else None
        if img:
            self.images.append(img)
            lbl.config(image=img, text="")
        else:
            lbl.config(text="Open poster in browser", fg=self.C["blue"])


# ---------------------------------------------------------------- pop-up without the main window

def message_popup(msg: dict, colors: dict, open_app, icon_loader=None) -> None:
    """Bottom-right pop-up for a new message while the main window is closed."""
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=colors["navy"])
    text = (msg.get("text") or "").strip()
    if len(text) > 220:
        text = text[:217] + "…"
    if msg.get("image"):
        text = (text + "\n" if text else "") + "(Poster: open BC Cloud to see it)"
    lines = max(1, min(7, len(text) // 48 + text.count("\n") + 1))
    w, h = 380, 104 + 17 * lines
    root.geometry(f"{w}x{h}+{root.winfo_screenwidth() - w - 16}+{root.winfo_screenheight() - h - 56}")
    inner = tk.Frame(root, bg="white")
    inner.pack(fill="both", expand=True, padx=2, pady=2)
    top = tk.Frame(inner, bg="white")
    top.pack(fill="x", padx=12, pady=(10, 2))
    tk.Label(top, text="🔔  " + (msg.get("title") or "New message from BC Cloud"), bg="white", fg=colors["text"],
             font=("Segoe UI Semibold", 11)).pack(side="left")
    tk.Button(top, text="✕", command=root.destroy, bg="white", fg=colors["muted"], bd=0, relief="flat",
              cursor="hand2").pack(side="right")
    tk.Label(inner, text=text, bg="white", fg=colors["muted"], justify="left", wraplength=350,
             font=("Segoe UI", 9)).pack(anchor="w", padx=14, pady=4)
    btns = tk.Frame(inner, bg="white")
    btns.pack(fill="x", padx=12, pady=(4, 10), side="bottom")

    def go():
        root.destroy()
        open_app()
    tk.Button(btns, text="Open", command=go, bg=colors["blue"], fg="white", bd=0, relief="flat", padx=14, pady=5,
              font=("Segoe UI Semibold", 9), cursor="hand2").pack(side="right")
    tk.Button(btns, text="Close", command=root.destroy, bg="white", fg=colors["blue"], bd=0, relief="flat",
              padx=10, pady=5, font=("Segoe UI Semibold", 9), cursor="hand2").pack(side="right", padx=6)
    root.bell()
    root.after(15 * 60 * 1000, root.destroy)
    root.mainloop()
