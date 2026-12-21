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

class LoginOverlay(tk.Frame):
    """Covers the whole BC Cloud window until the PC is logged in."""

    def __init__(self, app, colors: dict, logo=None):
        super().__init__(app, bg=colors["bg"])
        self.app, self.C = app, colors
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        box = tk.Frame(self, bg="white", highlightbackground=colors["line"], highlightthickness=1)
        box.place(relx=0.5, rely=0.47, anchor="center", width=380, height=390)
        if logo:
            tk.Label(box, image=logo, bg="white").pack(pady=(22, 4))
        else:
            tk.Label(box, text="BC Cloud", bg="white", fg=colors["blue"], font=("Segoe UI", 24, "bold")).pack(pady=(22, 4))
        tk.Label(box, text="Log in to BC Cloud", bg="white", fg=colors["text"], font=("Segoe UI Semibold", 13)).pack()
        self.info = tk.Label(box, text="Checking your login…", bg="white", fg=colors["muted"], font=("Segoe UI", 9),
                             wraplength=330, justify="center")
        self.info.pack(pady=(4, 10))
        self.form = tk.Frame(box, bg="white")
        tk.Label(self.form, text="User ID", bg="white", fg=colors["muted"], font=("Segoe UI", 9)).pack(anchor="w")
        self.uid = tk.Entry(self.form, font=("Segoe UI", 11), relief="solid", bd=1, highlightthickness=0)
        self.uid.pack(fill="x", ipady=4, pady=(0, 8))
        tk.Label(self.form, text="Password", bg="white", fg=colors["muted"], font=("Segoe UI", 9)).pack(anchor="w")
        self.pw = tk.Entry(self.form, font=("Segoe UI", 11), show="•", relief="solid", bd=1, highlightthickness=0)
        self.pw.pack(fill="x", ipady=4, pady=(0, 12))
        self.btn = tk.Button(self.form, text="LOG IN", command=self.submit, bg=colors["blue"], fg="white",
                             activebackground=colors["blue2"], activeforeground="white", bd=0, relief="flat",
                             font=("Segoe UI Semibold", 10), cursor="hand2", pady=6)
        self.btn.pack(fill="x")
        self.pw.bind("<Return>", lambda e: self.submit())
        self.uid.bind("<Return>", lambda e: self.pw.focus_set())
        tk.Label(box, text="Your User ID works only on this PC.\nFor a new ID, contact BC Cloud support.",
                 bg="white", fg=colors["muted"], font=("Segoe UI", 8), justify="center").pack(side="bottom", pady=12)

    def checking(self) -> None:
        self.form.pack_forget()
        self.info.config(text="Checking your login…", fg=self.C["muted"])

    def ask(self, message: str = "") -> None:
        self.info.config(text=message or "Enter the User ID and password you got from BC Cloud support.",
                         fg=self.C["red"] if message else self.C["muted"])
        self.form.pack(fill="x", padx=34)
        self.btn.config(state="normal", text="LOG IN")
        (self.pw if self.uid.get() else self.uid).focus_set()

    def submit(self) -> None:
        uid, pw = self.uid.get().strip(), self.pw.get()
        if not uid or not pw:
            self.ask("Enter User ID and password.")
            return
        self.btn.config(state="disabled", text="Logging in…")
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
