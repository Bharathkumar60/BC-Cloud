"""BC Cloud: login screen (User ID + password + PC lock) and the bell / messages window."""
from __future__ import annotations

import json
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk

import auth
import devices
import msgviews
import updater as up
import lang
import look
from lang import T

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


def popped_ids() -> list:
    return _seen()["popped"]


def mark(messages: list, seen: bool = True, popped: bool = True) -> None:
    if not popped:                                 # read in a list, not shown over the screen
        msgviews.record([m.get("id") for m in messages], "l", only_over="bsto")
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


def language_switch(parent, bg: str, fg: str, on: str, choose) -> tk.Frame:
    """Small "English | తెలుగు" switch. choose(code) is called with the picked language."""
    f = tk.Frame(parent, bg=bg)
    for code, name in lang.LANGS:
        now = code == lang.current()
        tk.Button(f, text=name, command=lambda c=code: f.after_idle(choose, c), bg=on if now else bg,
                  fg="white" if now else fg, activebackground=on, activeforeground="white", bd=0, relief="flat",
                  highlightthickness=0, padx=9, pady=2, cursor="hand2",
                  font=("Segoe UI Semibold", 8)).pack(side="left")
    return f


class LoginOverlay(tk.Frame):
    """Covers BC Cloud until the PC is logged in: a navy box on the left, the login form in a white one on the right.
    The window is SIZE while it is there (App._compact)."""

    SIZE = (660, 410)

    FEATURES = ("Automatic software & driver updates", "Morpho RD, PeriServices, GPS in one place",
                "Messages and posters from BC Cloud admin", "Your ID is locked to this PC for safety")

    def __init__(self, app, colors: dict, logo=None, logo_path=None):
        super().__init__(app, bg=colors["bg"])
        self.app, self.C = app, colors
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        self._imgs = []
        self.side = tk.Canvas(self, bg=colors["bg"], highlightthickness=0)
        self.side.place(relx=0, rely=0, x=10, y=10, relwidth=0.46, width=-10, relheight=1, height=-20)
        self._white_logo = white_logo(logo_path, 40) if logo_path else None
        self.side.bind("<Configure>", self._draw_side)
        right = tk.Frame(self, bg="white")
        right.place(relx=0.46, rely=0, x=10, y=10, relwidth=0.54, width=-20, relheight=1, height=-20)
        app.look.corners(right, 20, "white", colors["bg"], colors["line"])
        box = tk.Frame(right, bg="white")
        box.place(relx=0.5, rely=0.5, anchor="center", y=-6, width=284)
        tk.Label(box, image=app.look.picture("look_logo.png", 130), bg="white").pack(anchor="w", pady=(0, 8))
        tk.Label(box, text=T("Welcome back"), bg="white", fg=colors["text"],
                 font=("Segoe UI", 15, "bold")).pack(anchor="w")
        self.info = tk.Label(box, text=T("Checking your login…"), bg="white", fg=colors["muted"], font=("Segoe UI", 9),
                             wraplength=290, justify="left")
        self.info.pack(anchor="w", pady=(0, 9))
        self.form = tk.Frame(box, bg="white")
        self.uid = self._field(self.form, "User ID", "user")
        self.pw = self._field(self.form, "Password", "lock", secret=True)
        self.btn = tk.Button(self.form, text=T("Log in"), command=self.submit, bg=colors["blue"], fg="white",
                             activebackground=colors["blue2"], activeforeground="white", bd=0, relief="flat",
                             font=("Segoe UI Semibold", 10), cursor="hand2", pady=5)
        self.btn.pack(fill="x", pady=(3, 0))
        self.pw.bind("<Return>", lambda e: self.submit())
        self.uid.bind("<Return>", lambda e: self.pw.focus_set())
        # second step after a login with the default password: choose an own password
        self.form2 = tk.Frame(box, bg="white")
        self.np1 = self._field(self.form2, "New password", "lock", secret=True)
        self.np2 = self._field(self.form2, "New password again", "lock", secret=True)
        self.btn2 = tk.Button(self.form2, text=T("Save password"), command=self.submit_new, bg=colors["blue"], fg="white",
                              activebackground=colors["blue2"], activeforeground="white", bd=0, relief="flat",
                              font=("Segoe UI Semibold", 10), cursor="hand2", pady=5)
        self.btn2.pack(fill="x", pady=(3, 0))
        self.np1.bind("<Return>", lambda e: self.np2.focus_set())
        self.np2.bind("<Return>", lambda e: self.submit_new())
        self._pending = None
        self._mode = ("checking", "")
        look.Switch(right, app.look, lang.LANGS, lang.current(), colors, app.set_language).place(relx=1, x=-12, y=10, anchor="ne")
        help_ = tk.Frame(right, bg="white")
        help_.place(relx=0.5, rely=1, anchor="s", y=-20)          # the update line fits below it
        tk.Label(help_, text=T("Need a User ID or forgot your password? Contact BC Cloud support."),
                 bg="white", fg=colors["muted"], font=("Segoe UI", 7), wraplength=330).pack()

    def _field(self, parent, label, icon, secret=False):
        C = self.C
        tk.Label(parent, text=T(label), bg="white", fg=C["text"], font=("Segoe UI Semibold", 9)).pack(anchor="w")
        wrap = tk.Frame(parent, bg=C["bg"], highlightthickness=1, highlightbackground=C["line"], highlightcolor=C["blue"])
        round_ = lambda line: (wrap.config(highlightbackground=line), self.app.look.corners(wrap, 10, C["bg"], "white", line))  # noqa: E731
        wrap.pack(fill="x", pady=(2, 8))
        tk.Label(wrap, image=self.app.look.icon(icon, 15, C["navy"]), bg=C["bg"]).pack(side="left", padx=(11, 3))
        e = tk.Entry(wrap, font=("Segoe UI", 10), relief="flat", bd=0, highlightthickness=0, bg=C["bg"], fg=C["text"],
                     insertbackground=C["text"], show="•" if secret else "")
        e.pack(side="left", fill="x", expand=True, ipady=5, padx=(2, 8))
        e.bind("<FocusIn>", lambda ev: round_(C["blue"]))
        e.bind("<FocusOut>", lambda ev: round_(C["line"]))
        if secret:
            eye = tk.Label(wrap, text=T("Show"), bg=C["bg"], fg=C["blue"], font=("Segoe UI Semibold", 9), cursor="hand2")
            eye.pack(side="right", padx=12, before=e)

            def toggle(_ev=None):
                hidden = e.cget("show") != ""
                e.config(show="" if hidden else "•")
                eye.config(text=T("Hide" if hidden else "Show"))
            eye.bind("<Button-1>", toggle)
        round_(C["line"])
        return e

    def _draw_side(self, ev=None):
        c, C = self.side, self.C
        c.delete("all")
        w, h, L = c.winfo_width(), c.winfo_height(), self.app.look
        if w < 100:
            return
        c.create_image(0, 0, image=L.box(w, h, 20, C["navy"], C["bg"]), anchor="nw")
        x = 22
        if self._white_logo:
            c.create_image(x, 42, image=self._white_logo, anchor="w")
        else:
            c.create_text(x, 42, text="BC Cloud", fill="white", font=("Segoe UI", 20, "bold"), anchor="w")
        c.create_text(x, 70, text=T("Software & Device Management\nfor SBI BC points"), fill="white",
                      font=("Segoe UI Semibold", 11), anchor="nw", width=w - 36)
        y = 132
        for f in self.FEATURES:
            c.create_image(x + 8, y, image=L.icon("check", 15, "#F0C766"))
            c.create_text(x + 24, y, text=T(f), fill="#D5DFF0", font=("Segoe UI", 8), anchor="w", width=w - x - 34)
            y += 27
        c.create_image(w - 12, h - 34, image=L.picture("look_hero.png", 131, 120), anchor="se")
        c.create_text(x, h - 18, text=T("Developed by Bharath Kumar"), fill="#9DB0D0", font=("Segoe UI", 8), anchor="w")

    def keep(self) -> tuple:
        """What is on the page now, so that it survives a change of language."""
        return self._mode, self._pending, self.uid.get(), self.pw.get()

    def restore(self, kept: tuple) -> None:
        (mode, message), pending, uid, pw = kept
        self.uid.insert(0, uid)
        self.pw.insert(0, pw)
        if mode == "new":
            self.ask_new(pending, message)
        elif mode == "ask":
            self.ask(message)
        else:
            self.checking()

    def checking(self) -> None:
        self.form.pack_forget()
        self.form2.pack_forget()
        self._mode = ("checking", "")
        self.info.config(text=T("Checking your login…"), fg=self.C["muted"])

    def ask(self, message: str = "") -> None:
        self.form2.pack_forget()
        self._mode = ("ask", message)
        self.info.config(text=T(message or "Log in with your BC Cloud User ID and password"),
                         fg=self.C["red"] if message else self.C["muted"])
        self.form.pack(fill="x")
        self.btn.config(state="normal", text=T("Log in"))
        (self.pw if self.uid.get() else self.uid).focus_set()

    def ask_new(self, session, message: str = "") -> None:
        """Logged in with the default password: the agent must choose an own password first."""
        self._pending = session
        self.form.pack_forget()
        self._mode = ("new", message)
        self.info.config(text=T(message or "Welcome! Choose your own password (at least 6 characters). "
                                "Do not share it with anyone."), fg=self.C["red"] if message else self.C["text"])
        self.form2.pack(fill="x")
        self.btn2.config(state="normal", text=T("Save password"), bg=self.C["blue"])
        self.np1.focus_set()

    def submit_new(self) -> None:
        a, b, s = self.np1.get(), self.np2.get(), self._pending
        if not s:
            return self.ask()
        err = new_password_problem(a, b, s.user_id)
        if err:
            return self.ask_new(s, err)
        self.btn2.config(state="disabled", text=T("Saving…"), bg=self.C["blue2"])
        url = self.app.lock_url

        def work():
            try:
                s2 = auth.change_password(url, s, a)
                self.app.events.put(("auth", s2, ""))
            except auth.AuthError as e:
                if e.relogin:
                    self.app.events.put(("auth", None, str(e)))
                else:
                    self.app.events.put(("call", self.ask_new, s, str(e)))
            except auth.Offline:
                self.app.events.put(("call", self.ask_new, s, "No internet. Connect to the internet and try again."))
        threading.Thread(target=work, daemon=True).start()

    def submit(self) -> None:
        uid, pw = self.uid.get().strip(), self.pw.get()
        if not uid or not pw:
            self.ask("Enter User ID and password.")
            return
        self.btn.config(state="disabled", text=T("Logging in…"))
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


def new_password_problem(a: str, b: str, user_id: str = "") -> str:
    if len(a) < 6:
        return "Password must have at least 6 characters."
    if a != b:
        return "The two passwords are not the same. Type them again."
    if user_id and a.strip().upper() == user_id.strip().upper():
        return "Password must not be the same as the User ID."
    return ""


def change_password_dialog(parent, colors: dict, url: str, session, on_done=None) -> None:
    """Settings > Change password: current password + new password twice."""
    C = colors
    w = tk.Toplevel(parent)
    w.title(T("Change password"))
    w.configure(bg="white")
    w.resizable(False, False)
    w.transient(parent)
    w.grab_set()
    w.geometry(f"340x300+{parent.winfo_rootx() + 180}+{parent.winfo_rooty() + 90}")
    tk.Label(w, text=T("Change your BC Cloud password"), bg="white", fg=C["text"],
             font=("Segoe UI Semibold", 11)).pack(pady=(16, 4))
    info = tk.Label(w, text=T("At least 6 characters. Do not share it."), bg="white", fg=C["muted"],
                    font=("Segoe UI", 8), wraplength=290)
    info.pack(pady=(0, 8))
    ents = []
    for label in ("Current password", "New password", "New password again"):
        tk.Label(w, text=T(label), bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(anchor="w", padx=26)
        e = tk.Entry(w, show="•", font=("Segoe UI", 10), relief="solid", bd=1)
        e.pack(fill="x", padx=26, pady=(0, 6), ipady=3)
        ents.append(e)
    btn = tk.Button(w, text=T("Save password"), bg=C["blue"], fg="white", bd=0, relief="flat",
                    font=("Segoe UI Semibold", 10), cursor="hand2", pady=5)
    btn.pack(fill="x", padx=26, pady=(6, 0))

    def say(t, bad=True):
        info.config(text=T(t), fg=C["red"] if bad else C["green"])
        btn.config(state="normal", text=T("Save password"))

    def go():
        old, a, b = (e.get() for e in ents)
        err = "Type your current password." if not old else new_password_problem(a, b, session.user_id)
        if err:
            return say(err)
        btn.config(state="disabled", text=T("Saving…"))

        def work():
            try:
                s2 = auth.change_password(url, session, a, old)
                parent.events.put(("call", done, s2))
            except auth.AuthError as e:
                parent.events.put(("call", say, str(e)))
            except auth.Offline:
                parent.events.put(("call", say, "No internet. Connect to the internet and try again."))
        threading.Thread(target=work, daemon=True).start()

    def done(s2):
        if on_done:
            on_done(s2)
        say("Password changed.", bad=False)
        w.after(1200, w.destroy)
    btn.config(command=go)
    ents[0].focus_set()


LOGOUT_ASK_EVERY_MS = 10_000


def logout_dialog(parent, colors: dict, url: str, session, on_allowed) -> None:
    """Log out: only with the admin's permission. The request goes to the Admin page; while this window is open it looks
    for the answer. In English for everyone, also with the app in Telugu (RD, 31 Dec 2026). Closed in the meantime: the request stays, and Log out pressed again shows where it stands."""
    C = colors
    w = tk.Toplevel(parent)
    w.title("Log out")
    w.configure(bg="white")
    w.resizable(False, False)
    w.transient(parent)
    w.grab_set()
    w.geometry(f"400x230+{parent.winfo_rootx() + 180}+{parent.winfo_rooty() + 90}")
    head = tk.Label(w, text="Admin permission is needed to log out", bg="white", fg=C["text"],
                    font=("Segoe UI Semibold", 12), wraplength=350)
    head.pack(pady=(20, 6))
    info = tk.Label(w, text="You do not need to log out at the end of the day. Just close BC Cloud.", bg="white",
                    fg=C["muted"], font=("Segoe UI", 10), wraplength=350, justify="center")
    info.pack(pady=(0, 10), fill="x", expand=True)
    row = tk.Frame(w, bg="white")
    row.pack(fill="x", padx=22, pady=(0, 18))
    stay = tk.Button(row, text="Stay logged in", bg=C["blue"], fg="white", bd=0, relief="flat",
                     font=("Segoe UI Semibold", 10), cursor="hand2", pady=7, command=w.destroy)
    stay.pack(side="left", fill="x", expand=True, padx=(0, 8))
    btn = tk.Button(row, text="Ask the admin", bg="white", fg=C["text"], bd=1, relief="solid",
                    font=("Segoe UI", 10), cursor="hand2", pady=6)
    btn.pack(side="left", fill="x", expand=True)

    def say(title: str, text: str, color: str, again: bool) -> None:
        head.config(text=title, fg=color)
        info.config(text=text)
        stay.config(text="Close")
        btn.config(state="normal", text="Ask again")
        if again:
            btn.pack(side="left", fill="x", expand=True)
        else:
            btn.pack_forget()

    def answer(result) -> None:
        if not w.winfo_exists():
            return
        if result == "y":
            w.destroy()
            threading.Thread(target=tell_done, daemon=True).start()
            on_allowed()
        elif result == "w":
            say("Request sent to the admin", "BC Cloud logs out when the admin allows it. You can close this window "
                                                  "and go on working. Press Log out again later to see the answer.",
                C["text"], False)
            w.after(LOGOUT_ASK_EVERY_MS, lambda: w.winfo_exists() and send("state"))
        elif result == "n":
            say("The admin did not allow the log out", "You stay logged in. Call the admin if you need to log out.",
                C["red"], True)
        elif result == "offline":
            say("No internet", "The admin's permission is needed. Connect to the internet and try again.", C["red"], True)
        else:
            say("The request could not be sent", "You stay logged in. Try again later or call the admin.", C["red"], True)

    def tell_done() -> None:
        try:
            auth.logout_request(url, session, "done")
        except (auth.AuthError, auth.Offline) as e:
            up.log.warning("log out not reported: %s", e)

    def first(result) -> None:                       # asked before, and the window was closed meanwhile
        if result in ("w", "y", "n") and w.winfo_exists() and btn["state"] == "normal":
            answer(result)

    def send(op: str, then=answer) -> None:
        def work():
            try:
                r = auth.logout_request(url, session, op)
            except auth.AuthError as e:
                up.log.warning("log out request: %s", e)
                r = "y" if e.relogin else "failed"          # the server no longer takes this login anyway
            except auth.Offline:
                r = "" if then is first else "w" if op == "state" else "offline"     # a short cut while waiting: look again
            parent.events.put(("call", then, r))
        threading.Thread(target=work, daemon=True).start()

    def ask() -> None:
        btn.config(state="disabled", text="Sending…")
        send("ask")
    btn.config(command=ask)
    stay.focus_set()
    send("state", first)


# ---------------------------------------------------------------- messages window

AGREED_FILE = up.ROOT / "agreed.json"


def agreed() -> bool:
    return AGREED_FILE.exists()


def agreed_at() -> float | None:
    try:
        return float(json.loads(AGREED_FILE.read_text("utf-8"))["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


class NoticeOverlay(tk.Frame):
    """What BC Cloud does on this PC, with "I agree", like the page of a software installer. It covers the window only,
    so messages, installs and the desktop icons go on behind it. done(True) = agreed, done(False) = asked again later."""

    LINES = ("Messages, posters and videos from the BC Cloud admin come on your screen. You can close them.",
             "BC Cloud installs and updates the bank software for your devices, and itself, without asking each time.",
             "It starts PeriServices and the fingerprint service again when they stop.",
             "The desktop shortcuts work only while you are logged in.",
             "BC Cloud is protected, so it is not deleted by mistake. Only the admin can remove it from this PC.",
             "The admin can see your ID, this PC's name, the software BC Cloud installs, why an installation failed, which devices are connected and which messages were shown.")

    def __init__(self, app, colors: dict, done):
        super().__init__(app, bg=colors["bg"])
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        language_switch(self, colors["bg"], colors["muted"], colors["blue"], app.set_language).place(
            relx=1, x=-18, y=16, anchor="ne")
        box = tk.Frame(self, bg="white", highlightbackground=colors["line"], highlightthickness=1)
        box.place(relx=0.5, rely=0.5, anchor="center", width=640)
        app.look.corners(box, 20, "white", colors["bg"], colors["line"])
        tk.Label(box, text=T("Before you start"), bg="white", fg=colors["navy"], font=("Segoe UI", 16, "bold")).pack(
            anchor="w", padx=28, pady=(22, 0))
        tk.Label(box, text=T("Please read what BC Cloud does on this PC."), bg="white", fg=colors["muted"],
                 font=("Segoe UI", 10)).pack(anchor="w", padx=28, pady=(0, 10))
        for line in self.LINES:
            row = tk.Frame(box, bg="white")
            row.pack(fill="x", padx=28, pady=4)
            tk.Label(row, image=app.look.icon("check", 17, colors["green_text"]), bg="white").pack(side="left", anchor="n", pady=2)
            tk.Label(row, text=T(line), bg="white", fg=colors["text"], font=("Segoe UI", 10), wraplength=540,
                     justify="left").pack(side="left", padx=10)
        btns = tk.Frame(box, bg="white")
        btns.pack(fill="x", padx=28, pady=(14, 22))
        self.yes = tk.Button(btns, text=T("I agree"), command=lambda: (self._save(), done(True)), bg=colors["blue"], fg="white",
                             activebackground=colors["blue2"], activeforeground="white", bd=0, relief="flat", padx=34,
                             pady=8, font=("Segoe UI Semibold", 11), cursor="hand2")
        self.yes.pack(side="right")
        tk.Button(btns, text=T("Not now"), command=lambda: done(False), bg="white", fg=colors["muted"], bd=0,
                  relief="flat", padx=14, pady=8, font=("Segoe UI", 10), cursor="hand2").pack(side="right", padx=6)

    @staticmethod
    def _save() -> None:
        try:
            up.ROOT.mkdir(parents=True, exist_ok=True)
            AGREED_FILE.write_text(json.dumps({"version": up.APP_VERSION, "at": int(time.time())}), "utf-8")
        except OSError as e:
            up.log.warning("agreed: %s", e)


class MessagesWindow(tk.Toplevel):
    def __init__(self, app, colors: dict, messages: list):
        super().__init__(app)
        self.app, self.C = app, colors
        self.title(T("BC Cloud messages"))
        self.configure(bg=colors["bg"])
        w, h = 640, 540
        self.geometry(f"{w}x{h}+{app.winfo_rootx() + 130}+{app.winfo_rooty() + 10}")
        self.transient(app)
        top = tk.Frame(self, bg=colors["navy"])
        top.pack(fill="x")
        tk.Label(top, text=T("🔔  Messages from BC Cloud"), bg=colors["navy"], fg="white",
                 font=("Segoe UI Semibold", 12)).pack(side="left", padx=14, pady=10)
        MessageList(self, app, colors, messages, 560).pack(fill="both", expand=True)


class MessageList(tk.Frame):
    """The admin's messages as cards, newest first. Used by the bell's window and the Notifications page.
    Opening it counts as reading them; one that has not popped up yet still pops up.
    read=False: only drawn again by BC Cloud itself, the agent may not be looking."""

    def __init__(self, parent, app, colors: dict, messages: list, text_width: int,
                 read: bool = True):
        super().__init__(parent, bg=colors["bg"])
        self.app, self.C, self.text_width = app, colors, text_width
        self.images: list = []
        self.canvas = canvas = tk.Canvas(self, bg=colors["bg"], highlightthickness=0)
        sb = look.Bar(self, colors["bg"], colors["frame"], canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True)
        self.inner = tk.Frame(canvas, bg=colors["bg"])
        win = canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        if not messages:
            tk.Label(self.inner, text=T("No messages yet."), bg=colors["bg"], fg=colors["muted"],
                     font=("Segoe UI", 11)).pack(pady=40)
        new = {m["id"] for m in unread(messages)}
        for m in messages:
            self._card(m, m["id"] in new)
        self._wheel(self)
        if read:
            mark(messages, popped=False)
        app.refresh_bell()

    def _wheel(self, w) -> None:
        """The mouse wheel scrolls the list wherever the pointer is on it."""
        w.bind("<MouseWheel>", self._scroll)
        for c in w.winfo_children():
            self._wheel(c)

    def _scroll(self, e) -> str:
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-e.delta / 120), "units")
        return "break"

    def _card(self, m: dict, is_new: bool) -> None:
        C = self.C
        f = tk.Frame(self.inner, bg="white", highlightbackground=C["blue"] if is_new else C["line"], highlightthickness=1)
        f.pack(fill="x", padx=(0, 8), pady=(0, 8))
        self.app.look.corners(f, 16, "white", C["bg"], C["blue"] if is_new else C["line"])
        head = tk.Frame(f, bg="white")
        head.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(head, image=self.app.look.tile("mail", 28, C["navy"], "white"), bg="white", bd=0).pack(side="left", padx=(0, 10))
        tk.Label(head, text=m.get("title") or T("Message"), bg="white", fg=C["navy"],
                 font=("Segoe UI Semibold", 12)).pack(side="left")
        if is_new:
            new = look.Pill(head, self.app.look, ("Segoe UI", 7, "bold"), 18, 8)
            new.set(T("NEW"), C["red"], "white")
            new.pack(side="left", padx=8)
        tk.Label(head, text=m.get("date", ""), bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(side="right")
        if m.get("text"):
            rich_text(f, m["text"], "white", C["text"], 10, self.text_width, C["navy"]).pack(fill="x", padx=12, pady=(6, 4))
        import videomsg
        if videomsg.video_of(m):
            tk.Button(f, text=T("▶  Play video"), bg=C["blue"], fg="white", bd=0, cursor="hand2", font=("Segoe UI Semibold", 11),
                      padx=14, pady=6, command=lambda msg=m: videomsg.show(msg, on_top=False) or
                      webbrowser.open(str(msg.get("video") or msg.get("image")))).pack(anchor="w", padx=12, pady=(4, 12))
            return
        if m.get("image"):
            holder = tk.Label(f, text=T("Loading poster…"), bg="white", fg=C["muted"], cursor="hand2")
            holder.pack(padx=12, pady=(4, 10))
            holder.bind("<Button-1>", lambda e, u=m["image"]: webbrowser.open(u))

            def work(msg=m, lbl=holder):
                p = fetch_poster(msg)
                self.app.events.put(("call", self._show_poster, lbl, p))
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
            lbl.config(text=T("Open poster in browser"), fg=self.C["blue"])


# ---------------------------------------------------------------- pop-up without the main window

def rich_text(parent, text: str, bg: str, fg: str, size: int, width_px: int, bold_color: str | None = None,
              max_lines: int = 0):
    """Read-only text where **words** show in bold (the stars are hidden). Height fits the text, up to
    max_lines (then it scrolls with the mouse wheel). Sized once: no resize loop."""
    import re
    import tkinter.font as tkfont
    f = tkfont.Font(family="Segoe UI", size=size)
    t = tk.Text(parent, bg=bg, fg=fg, bd=0, highlightthickness=0, wrap="word", font=f, cursor="arrow",
                width=max(10, width_px // max(1, f.measure("0"))), height=1, padx=0, pady=0, takefocus=0)
    t.tag_configure("b", font=("Segoe UI", size, "bold"), foreground=bold_color or fg)
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", str(text or ""), flags=re.S)):
        if part:
            t.insert("end", part, ("b",) if i % 2 else ())
    t.configure(state="disabled")
    # first guess from the text itself, then one exact pass once Tk has laid it out
    est = sum(max(1, -(-f.measure(line) // max(1, width_px))) for line in str(text or "").replace("**", "").split("\n"))
    cap = max_lines or 10 ** 6
    t.configure(height=max(1, min(cap, est)))

    def fit():
        try:
            if not t.winfo_exists():
                return
            n = t.count("1.0", "end", "displaylines")
            n = n[0] if isinstance(n, tuple) else (n or 1)
            want = max(1, min(cap, n))
            if int(t.cget("height")) != want:
                t.configure(height=want)
        except tk.TclError:
            pass
    t.after(150, fit)
    t.bind("<MouseWheel>", lambda e: (t.yview_scroll(-1 if e.delta > 0 else 1, "units"), "break")[1])
    return t


def _fullscreen_all(win, colors: dict, messages: list, close) -> None:
    """All new messages on one screen: the text on the left, the posters in a box on the right."""
    for w in win.winfo_children():
        w.destroy()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    bg = "#0B1E3F"
    win.configure(bg=bg)
    posters = [m for m in messages if m.get("image")]
    if not posters:
        import notifystyles
        notifystyles.build_full(win, messages[0], close)
        bg = win.cget("bg")
        _close_button(win, bg, close)
        return
    texts = [m for m in messages if (m.get("title") or m.get("text")) or not m.get("image")]
    side = bool(posters) and bool(texts) and sw >= 1000           # side by side on normal screens
    card = tk.Frame(win, bg="white")
    card.place(relx=0.5, rely=0.5, anchor="center")
    head = tk.Frame(card, bg=colors["navy"])
    head.pack(fill="x")
    tk.Label(head, text="🔔  Message from BC Cloud", bg=colors["navy"], fg="white",
             font=("Segoe UI Semibold", 12)).pack(side="left", padx=20, pady=12)
    dates = sorted({m.get("date", "") for m in messages if m.get("date")})
    tk.Label(head, text=", ".join(dates[-2:]), bg=colors["navy"], fg="#BFD3F2",
             font=("Segoe UI", 9)).pack(side="right", padx=20)
    body = tk.Frame(card, bg="white")
    body.pack(fill="both", padx=28, pady=(18, 24))
    total_w = min(1240 if side else 900, int(sw * (0.86 if side else 0.62)))
    pw = int(total_w * 0.42) if side else total_w
    tw = total_w - pw - 28 if side else total_w
    max_h = int(sh * (0.66 if side else 0.5))
    if texts:
        left = tk.Frame(body, bg="white")
        left.pack(side="left" if side else "top", fill="both", anchor="n")
        for i, m in enumerate(texts):
            if i:
                tk.Frame(left, bg=colors.get("line", "#E3E9F2"), height=1).pack(fill="x", pady=14)
            tk.Label(left, text=(m.get("title") or "Message").replace("**", ""), bg="white", fg=colors["navy"],
                     font=("Segoe UI", 20 if len(texts) == 1 else 16, "bold"), wraplength=tw,
                     justify="left").pack(anchor="w")
            if m.get("text"):
                lines = max(6, (sh - 330) // 24)          # the card always fits on the screen; longer text scrolls
                rich_text(left, m["text"], "white", colors["text"], 12 if len(texts) == 1 else 11, tw,
                          colors["navy"], max_lines=lines).pack(anchor="w", fill="x", pady=(8, 0))
    if posters:
        box = tk.Frame(body, bg="#EEF3FA", highlightbackground="#C9D8EC", highlightthickness=1)
        box.pack(side="right" if side else "top", padx=(28, 0) if side else 0, pady=(0, 0) if side else (16, 0),
                 anchor="n")
        holder = tk.Label(box, text="Loading poster…", bg="#EEF3FA", fg=colors["muted"], font=("Segoe UI", 10),
                          width=pw // 8, height=max(6, max_h // 40))
        holder.pack(padx=8, pady=8)
        nav = tk.Frame(box, bg="#EEF3FA")
        state = {"i": 0, "imgs": {}}

        def show(i):
            state["i"] = i % len(posters)
            img = state["imgs"].get(state["i"])
            if img:
                holder.config(image=img, text="", width=0, height=0)
            elif state["imgs"].get(state["i"], 0) is None:
                holder.config(image="", text="Open BC Cloud to see the poster.")
            else:
                holder.config(image="", text="Loading poster…")
            if len(posters) > 1:
                count.config(text=f"Poster {state['i'] + 1} of {len(posters)}")
        if len(posters) > 1:
            nav.pack(fill="x", padx=8, pady=(0, 8))
            tk.Button(nav, text="◀", command=lambda: show(state["i"] - 1), bd=0, bg="#EEF3FA", cursor="hand2",
                      font=("Segoe UI", 12)).pack(side="left")
            tk.Button(nav, text="▶", command=lambda: show(state["i"] + 1), bd=0, bg="#EEF3FA", cursor="hand2",
                      font=("Segoe UI", 12)).pack(side="right")
            count = tk.Label(nav, bg="#EEF3FA", fg=colors["muted"], font=("Segoe UI", 9))
            count.pack()

        paths: dict = {}

        def work(i, m):
            try:
                paths[i] = fetch_poster(m)
            except Exception:  # noqa: BLE001
                paths[i] = None

        def poll():                                   # Tk only from the main thread: pick up finished downloads
            if not holder.winfo_exists():
                return
            for i in list(paths):
                if i not in state["imgs"]:
                    state["imgs"][i] = _fit_image(paths[i], pw - 16, max_h) if paths[i] else None
                    if state["i"] == i:
                        show(i)
            if len(state["imgs"]) < len(posters):
                win.after(200, poll)
        for i, m in enumerate(posters):
            threading.Thread(target=work, args=(i, m), daemon=True).start()
        win.after(100, poll)
        if len(posters) > 1:
            show(0)
    _close_button(win, bg, close)


def _close_button(win, bg: str, close) -> None:
    # big X (top right) + Esc: one close for everything on this screen
    xb = tk.Button(win, text="✕  15", command=close, bg=bg, fg="white", activebackground="#C62828",
                   activeforeground="white", bd=0, relief="flat", font=("Segoe UI", 28), cursor="hand2", width=3)
    xb.place(relx=1, x=-10, y=6, anchor="ne")
    xb.bind("<ButtonPress-1>", lambda e: close())     # close on press (not only on release)
    xb.configure(width=5, font=("Segoe UI", 22))
    tk.Label(win, text="Closes by itself · ✕ or Esc closes now · it stays under the 🔔 bell", bg=bg, fg="#9FB6DA",
             font=("Segoe UI", 9)).place(relx=1, x=-14, y=64, anchor="ne")
    xb.lift()
    win._xbtn = xb


def _fit_image(path: Path, width: int, height: int):
    try:
        from PIL import Image, ImageTk
        im = Image.open(path)
        im.thumbnail((width, height))
        return ImageTk.PhotoImage(im)
    except ImportError:
        return poster_image(path, width)
    except Exception as e:  # noqa: BLE001
        up.log.warning("poster unreadable %s: %s", path, e)
        return None


AUTO_CLOSE_S = 15                                  # the message screen closes by itself after this
FS_STATE = {"open_since": 0.0, "limit": AUTO_CLOSE_S, "how": None, "ticker": None}  # when a message opened (0 = none), its seconds; read by the watchdog


def closer(win, state: dict, on_done=None):
    """The one way a message window closes, whatever its style. Safe to call twice.
    A countdown sets state["auto"] first; FS_STATE["how"] then tells the report who closed it and after how long."""
    def close(_=None):
        if not state["open"]:
            return
        state["open"] = False
        FS_STATE["how"] = ("t" if state.get("auto") else "x", time.time() - (FS_STATE["open_since"] or time.time()))
        FS_STATE["open_since"] = 0.0
        for step in ("withdraw", "unbind", "destroy"):  # hide first: even if a later step fails the screen is free
            try:
                if step == "withdraw":
                    win.attributes("-topmost", False)
                    win.withdraw()
                elif step == "unbind":
                    win.unbind_all("<Escape>")
                else:
                    win.destroy()
            except Exception as e:  # noqa: BLE001
                up.log.warning("message close (%s): %s", step, e)
        if on_done:
            try:
                on_done()
            except Exception as e:  # noqa: BLE001
                up.log.warning("message close (after): %s", e)
    return close


def show_fullscreen(messages: list, colors: dict, master=None, on_done=None) -> None:
    """The newest admin message covers the screen (poster beside the text). ✕, Esc, or 15 seconds close it."""
    if not messages:
        return
    own = master is None
    win = tk.Tk() if own else tk.Toplevel(master)
    win.title("BC Cloud message")
    win.overrideredirect(True)
    win.geometry(f"{win.winfo_screenwidth()}x{win.winfo_screenheight()}+0+0")
    win.attributes("-topmost", True)
    win.protocol("WM_DELETE_WINDOW", lambda: None)       # Alt+F4 does nothing: use the ✕
    mark(messages, seen=True, popped=True)        # all of them count as shown; older ones stay under the bell
    newest = messages[:1]                         # only the newest message covers the screen (server sends newest first)
    state = {"open": True}
    FS_STATE.update(open_since=time.time(), limit=AUTO_CLOSE_S)

    close = closer(win, state, on_done)
    _fullscreen_all(win, colors, newest, close)
    win.bind_all("<Escape>", close)               # Esc works wherever the keyboard focus is
    win.focus_force()

    def keep_on_top():                            # stay in front and keep the keyboard, so ✕ and Esc always work
        if not state["open"]:
            return
        try:
            win.lift()
            win.attributes("-topmost", True)
            if win.focus_get() is None:
                win.focus_force()
        except (tk.TclError, KeyError):
            pass
        win.after(1500, keep_on_top)
    win.after(1500, keep_on_top)
    left = {"s": AUTO_CLOSE_S}

    def countdown():                              # 15, 14, 13 … shown in the ✕ button, then it closes
        if not state["open"]:
            return
        left["s"] -= 1
        if left["s"] <= 0:
            state["auto"] = True
            close()
            return
        try:
            win._xbtn.configure(text=f"✕  {left['s']}")
        except (tk.TclError, AttributeError):
            pass
        win.after(1000, countdown)
    win.after(1000, countdown)
    try:
        win.bell()
    except tk.TclError:
        pass
    if own:
        win.mainloop()


def _dots(master):
    """Big radio dots (empty, picked), easier to see and click than the small Windows ones. None without Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageTk
        out = []
        for on in (False, True):
            im = Image.new("RGBA", (112, 88), (0, 0, 0, 0))       # drawn 4x, with room between dot and text
            d = ImageDraw.Draw(im)
            d.ellipse([4, 4, 84, 84], fill="white", outline="#087BEF" if on else "#7C8DA5", width=9)
            if on:
                d.ellipse([24, 24, 64, 64], fill="#087BEF")
            out.append(ImageTk.PhotoImage(im.resize((28, 22), Image.LANCZOS), master=master))
        return out
    except Exception as e:  # noqa: BLE001
        up.log.warning("device dots: %s", e)
        return None


FINGERPRINT = "Fingerprint device"           # group name in the update list; nobody can work without one


def device_picture(group: str, size: int, master):
    """A small drawing of the device: fingerprint reader, passbook printer, iris scanner or Micro ATM. A device box
    without its own drawing gets a plain USB device. None without Pillow."""
    kind = next((k for k in ("Fingerprint", "Passbook", "Iris", "Micro ATM") if group.startswith(k)), "")
    try:
        from PIL import Image, ImageDraw, ImageTk
        im = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        dark, mid, light, blue = "#22344A", "#5B6F88", "#DCE6F0", "#087BEF"
        if kind == "Fingerprint":
            d.rounded_rectangle([48, 20, 208, 236], 40, fill=dark)
            d.rounded_rectangle([76, 48, 180, 178], 26, fill="#0B1622", outline=blue, width=6)
            for i, r in enumerate((14, 28, 42)):
                d.arc([128 - r, 113 - r * 1.25, 128 + r, 113 + r * 1.25], 150 - i * 8, 390 + i * 8, fill="#5CC8FF", width=6)
            d.line([128, 108, 128, 136], fill="#5CC8FF", width=6)
            d.ellipse([118, 196, 138, 216], fill="#2EE08A")
        elif kind == "Passbook":
            d.rectangle([70, 24, 186, 110], fill="white", outline=mid, width=5)
            for y in (46, 64, 82):
                d.line([86, y, 170, y], fill=light, width=6)
            d.rounded_rectangle([20, 92, 236, 196], 20, fill=dark)
            d.rectangle([44, 112, 212, 124], fill="#0B1622")
            d.ellipse([196, 146, 212, 162], fill="#2EE08A")
            d.rounded_rectangle([44, 146, 120, 162], 6, fill=mid)
            d.polygon([(52, 184), (204, 184), (224, 236), (32, 236)], fill="#C9DCF5", outline=blue)
            d.line([128, 184, 128, 236], fill=blue, width=4)
        elif kind == "Iris":
            d.rectangle([112, 180, 144, 222], fill=mid)
            d.rounded_rectangle([72, 214, 184, 238], 12, fill=dark)
            d.rounded_rectangle([12, 28, 244, 190], 40, fill=dark)
            d.rounded_rectangle([34, 50, 222, 160], 26, fill="#0B1622", outline=blue, width=6)
            # the eye: two arcs that meet at the corners
            d.arc([44, 68, 212, 236], 217, 323, fill="#5CC8FF", width=7)
            d.arc([44, -26, 212, 142], 37, 143, fill="#5CC8FF", width=7)
            d.ellipse([101, 78, 155, 132], fill=blue, outline="#5CC8FF", width=6)
            d.ellipse([117, 94, 139, 116], fill="#0B1622")
            d.ellipse([133, 90, 143, 100], fill="white")
            d.ellipse([120, 167, 136, 183], fill="#2EE08A")
        elif not kind:
            d.line([128, 20, 128, 90], fill=mid, width=14)
            d.rectangle([106, 8, 150, 44], fill="white", outline=mid, width=5)
            d.rounded_rectangle([44, 78, 212, 236], 30, fill=dark)
            d.rounded_rectangle([70, 104, 186, 178], 14, fill="#0B1622", outline=blue, width=6)
            d.ellipse([118, 196, 138, 216], fill="#2EE08A")
        else:
            d.rectangle([88, 8, 168, 60], fill="white", outline=mid, width=5)
            d.rounded_rectangle([58, 40, 198, 248], 22, fill=dark)
            d.rounded_rectangle([76, 60, 180, 122], 8, fill="#BFE3FF")
            for r in range(4):
                for c in range(3):
                    x, y = 80 + c * 34, 134 + r * 26
                    d.rounded_rectangle([x, y, x + 26, y + 18], 5,
                                        fill=("#E74C55", "#E99A16", "#18A66C")[c] if r == 3 else light)
        return ImageTk.PhotoImage(im.resize((size, size), Image.LANCZOS), master=master)
    except Exception as e:  # noqa: BLE001
        up.log.warning("device picture: %s", e)
        return None


def picked_device(choices: list, chosen: set) -> str:
    """Which of device_choices() fits the chosen package ids; "Not available" when none does."""
    return next((name for name, ids, _ in sorted(choices, key=lambda c: -len(c[1])) if ids and set(ids) <= chosen),
                "Not available")


def device_choices(items: list) -> list[tuple[str, list, bool]]:
    """The dots of one box: (name, package ids, coming soon). Ready ones first, "Not available" last
    (not for the fingerprint device: that one is required)."""
    brands: dict[str, list] = {}
    for p in items:
        if p.brand:
            brands.setdefault(p.brand, []).append(p.id)
    if len(brands) >= 2:                              # fingerprint: Morpho / Mantra / Both
        out = [(b, ids, False) for b, ids in brands.items()]
        out.append(("Both", [i for ids in brands.values() for i in ids], False))
    else:
        out = [(p.name, [p.id], not p.url) for p in sorted(items, key=lambda p: not p.url)]
    if any(getattr(p, "group", "") == FINGERPRINT for p in items):
        return out
    return out + [("Not available", [], False)]


def finger_dots(choices: list, plugged: set | None, saved: str = "", every: bool = False) -> tuple[list, str]:
    """(dots to show, the one that is picked) in the fingerprint box: only what is connected, "Both" only with both of them.
    plugged: devices.fingerprint(). saved: what the CSP saved before, kept while nothing is connected. every: the CSP said
    that the device is not shown."""
    if plugged is None:                               # Windows did not say: as it always was
        return choices, saved
    both = len(plugged) > 1
    if every:
        show = [c for c in choices if both or c[0] in (saved, "Morpho", "Mantra")]
    elif plugged:
        show = [c for c in choices if both or c[0] in plugged]
    else:
        show = [c for c in choices if c[0] == saved]
    names = [c[0] for c in show]
    return show, names[0] if len(names) == 1 else saved if saved in names else ""


def choose_devices(parent, colors: dict, options: list, chosen: set, first_time: bool = False):
    """The agent's devices: Fingerprint, Passbook printer, Iris and Micro ATM side by side, one dot in each.
    The fingerprint box shows the device that is connected, and looks again while the window is open.
    Returns the set of package ids, or None if closed without saving."""
    d = tk.Toplevel(parent)
    d.title(T("My devices"))
    d.configure(bg=colors["bg"])
    d.resizable(False, False)
    d.transient(parent)
    groups: dict[str, list] = {}
    for p in options:
        groups.setdefault(p.group, []).append(p)
    tk.Label(d, text=T("My devices"), bg=colors["bg"], fg=colors["navy"], font=("Segoe UI Semibold", 15)).pack(
        anchor="w", padx=22, pady=(16, 0))
    tk.Label(d, text=(T("Welcome! ") if first_time else "") + T("Click the device you have, in each box. A fingerprint device "
             "is required. If you do not have one of the others, click Not available."), bg=colors["bg"], fg=colors["text"], font=("Segoe UI", 10), wraplength=760,
             justify="left").pack(anchor="w", padx=22, pady=(2, 12))
    grid = tk.Frame(d, bg=colors["bg"])
    grid.pack(padx=22)
    dots = d._dots = _dots(d)
    flat = {"indicatoron": False, "image": dots[0], "selectimage": dots[1], "compound": "left", "relief": "flat",
            "offrelief": "flat", "overrelief": "flat", "padx": 6, "pady": 4} if dots else {}
    pics = d._pics = []
    n = len(groups) or 1                              # every box has room on the screen, also on a small one (1024 wide)
    wide = min(246, (d.winfo_screenwidth() - 64 - 10 * (n - 1)) // n)
    picks = {}                                        # group -> (StringVar, {choice: [ids]})

    def dot(box, name: str, soon: bool, var) -> None:
        tk.Radiobutton(box, text=T(name) + ("\n" + T("(Coming soon)") if soon else ""), value=name, variable=var,
                       tristatevalue="?", bg="white", activebackground="#F3F7FC", cursor="hand2",
                       selectcolor=colors["tint"] if dots else "white", **flat,
                       fg=colors["muted"] if soon else colors["text"], font=("Segoe UI", 10), bd=0,
                       highlightthickness=0, wraplength=min(195, wide - 62), justify="left", anchor="w").pack(
            fill="x", padx=6, pady=1)

    def finger_box(box, choices: list, var) -> None:
        """The dots of the fingerprint device. Drawn again when a device is plugged in or taken out."""
        area = tk.Frame(box, bg="white")
        area.pack(fill="x")
        saved = "" if first_time or up.my_devices() is None else var.get()
        now = {"plugged": devices.fingerprint(), "every": False}

        def draw() -> None:
            for w in area.winfo_children():
                w.destroy()
            show, pick = finger_dots(choices, now["plugged"], saved, now["every"])
            var.set(var.get() if now["every"] and var.get() in [c[0] for c in show] else pick)
            for name, _, soon in show:
                dot(area, name, soon, var)
            if now["plugged"] is None:
                return
            text = ("Connected" if len(now["plugged"]) == 1 else "Both are connected") if now["plugged"] else \
                "Not connected now" if show and not now["every"] else "Connect your fingerprint device to this PC. It is shown here by itself."
            if not now["every"]:
                tk.Label(area, text=T(text), bg="white", fg=colors["green_text"] if now["plugged"] else colors["muted"], font=("Segoe UI", 9),
                         wraplength=wide - 32, justify="left", anchor="w").pack(fill="x", padx=12, pady=(2, 0))
                if len(now["plugged"]) < 2:
                    tk.Button(area, text=T("My device is not shown"), command=show_every, bg="white", fg=colors["blue"], bd=0, relief="flat",
                              activebackground="white", font=("Segoe UI", 9, "underline"), cursor="hand2", padx=0, pady=0,
                              wraplength=wide - 32, justify="left").pack(anchor="w", padx=12, pady=(6, 0))

        def show_every() -> None:
            now["every"] = True
            redraw()

        def redraw() -> None:
            draw()
            d.update_idletasks()
            if d.winfo_reqheight() > d.winfo_height():
                d.geometry(f"{d.winfo_width()}x{d.winfo_reqheight()}")

        def again() -> None:
            if not d.winfo_exists():
                return
            plugged = devices.fingerprint()
            if plugged != now["plugged"]:
                now["plugged"] = plugged
                redraw()
            d.after(1500, again)
        draw()
        d.after(1500, again)

    for col, (g, items) in enumerate(groups.items()):
        choices = device_choices(items)
        # what is picked now; at the first start a box stays open until the agent clicks, so nobody skips it
        cur = picked_device(choices, chosen)
        if cur == "Not available" and (first_time or g == FINGERPRINT):
            cur = ""
        var = tk.StringVar(master=d, value=cur)
        picks[g] = (var, {name: ids for name, ids, _ in choices})
        box = tk.Frame(grid, bg="white", highlightbackground=colors["line"], highlightthickness=1)
        box.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 10, 0))
        grid.grid_columnconfigure(col, minsize=wide)
        tk.Label(box, text=T(g), bg="white", fg=colors["navy"], font=("Segoe UI Semibold", 11), anchor="w",
                 padx=4, pady=7).pack(fill="x", padx=10, pady=(4, 0))
        pic = device_picture(g, 76, d)
        if pic:
            pics.append(pic)
            tk.Label(box, image=pic, bg="white").pack(pady=(2, 6))
        if g == FINGERPRINT and {"Morpho", "Mantra"} <= {c[0] for c in choices}:
            finger_box(box, choices, var)
            choices = []
        for name, ids, soon in choices:
            if name == "Not available":
                tk.Frame(box, bg=colors["line"], height=1).pack(fill="x", padx=12, pady=4)
            dot(box, name, soon, var)
        tk.Frame(box, bg="white", height=6).pack()
    err = tk.Label(d, text="", bg=colors["bg"], fg=colors["red"], font=("Segoe UI Semibold", 9))
    out = {}

    def save():
        ids = set()
        for g, (var, by_name) in picks.items():
            if not var.get():
                err.config(text=T("Choose one in: {}").format(T(g)))
                return
            ids |= set(by_name[var.get()])
        out["v"] = ids
        d.destroy()
    btns = tk.Frame(d, bg=colors["bg"])
    btns.pack(fill="x", side="bottom", padx=22, pady=14)
    tk.Button(btns, text=T("Save"), command=save, bg=colors["blue"], fg="white", activebackground=colors["blue2"],
              activeforeground="white", bd=0, relief="flat", padx=26, pady=7, font=("Segoe UI Semibold", 10),
              cursor="hand2").pack(side="right")
    if not first_time:
        tk.Button(btns, text=T("Cancel"), command=d.destroy, bg=colors["bg"], fg=colors["blue"], bd=0, relief="flat",
                  padx=12, pady=6, font=("Segoe UI Semibold", 10), cursor="hand2").pack(side="right", padx=6)
    err.pack(in_=btns, side="left")
    parent.look.soften(d, colors["blue"])
    # first time: closing without Save asks again at the next start (and Dashboard has "My devices")
    d.update_idletasks()
    w, h = d.winfo_reqwidth(), d.winfo_reqheight()
    d.geometry(f"{w}x{h}+{max(0, parent.winfo_rootx() + (parent.winfo_width() - w) // 2)}"
               f"+{max(0, parent.winfo_rooty() + (parent.winfo_height() - h) // 2)}")
    d.grab_set()
    parent.wait_window(d)
    return out.get("v")
