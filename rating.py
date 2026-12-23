"""BC Cloud: the star rating and the Feedback page.

When BC Cloud asks (due()): after a successful installation when this user has not rated yet, and then every ASK_AGAIN
days until the user gives 5 stars. Under 5 stars it asks for the reason. Everything goes to the admin page (Reports).
"""
from __future__ import annotations

import json
import time
import tkinter as tk

import updater as up
from lang import T

FILE = up.ROOT / "rating.json"                 # {user id: {"stars": 1-5, "t": time}}
OLD_FILE = up.ROOT / "last_rating.txt"         # up to 1.0.22: only when the card was last shown
ASK_AGAIN = 5                                  # days
MAX_TEXT = 500
GOLD, GREY = "#F5A623", "#C9D3E0"
# what the agent taps -> sent to the admin in English, whatever the language on the screen
REASONS = ("Software did not install", "Fingerprint device does not work", "Bank page does not open",
           "Printer does not work", "BC Cloud is slow", "Hard to understand", "Something else")
_memory: dict = {}                             # also right when the disk cannot be written


def _load() -> dict:
    try:
        d = json.loads(FILE.read_text("utf-8"))
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    return {**d, **_memory}


def save(user: str, stars: int, now: float | None = None) -> None:
    _memory[user] = {"stars": int(stars), "t": time.time() if now is None else now}
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(_load()), encoding="utf-8")
    except OSError as e:
        up.log.warning("rating: %s", e)


def due(user: str, installed: bool = False, now: float | None = None) -> bool:
    """Is it time to ask this user? installed: a bank software was just installed."""
    now = time.time() if now is None else now
    try:
        r = _load().get(user)
        if r:
            stars, t = int(r["stars"]), float(r["t"])
        else:                                  # before 1.0.23 the stars were not kept on the PC
            stars, t = 0, float(OLD_FILE.read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return installed
    return stars < 5 and not 0 <= now - t < ASK_AGAIN * 86400      # a clock that was wrong does not stop it


def detail(reasons, text: str) -> str:
    """The reasons and the agent's own words in one line for the admin."""
    return ": ".join(p for p in (", ".join(reasons), " ".join(text.split())) if p)[:MAX_TEXT]


class Form(tk.Frame):
    """Stars, the reasons when there are fewer than 5, a text box and Send.
    page=False: the question over the window. 5 stars are sent at once; for 1-4 one reason or some text is needed.
    page=True: the Feedback page. Stars are the agent's choice, the text or a reason is not.
    draft: a dict kept by the caller, so that nothing typed is lost when the screen is drawn again.
    done(stars, detail) is called once."""

    def __init__(self, parent, colors: dict, draft: dict, done, page: bool = False):
        super().__init__(parent, bg="white")
        self.C, self.draft, self.done, self.page = colors, draft, done, page
        draft.setdefault("stars", 0)
        draft.setdefault("reasons", [])
        draft.setdefault("text", "")
        row = tk.Frame(self, bg="white")
        row.pack(anchor="w" if page else "center")
        if page:
            tk.Label(row, text=T("Stars for BC Cloud (if you want)"), bg="white", fg=colors["text"],
                     font=("Segoe UI Semibold", 11)).pack(side="left", padx=(0, 10))
        self.stars = []
        for n in range(1, 6):
            b = tk.Label(row, text="★", bg="white", font=("Segoe UI Symbol", 22 if page else 32), cursor="hand2")
            b.pack(side="left", padx=2 if page else 5)
            b.bind("<Enter>", lambda e, n=n: self._paint(n))
            b.bind("<Button-1>", lambda e, n=n: self.pick(n))
            self.stars.append(b)
        row.bind("<Leave>", lambda e: self._paint(draft["stars"]))
        self._paint(draft["stars"])
        self.more = tk.Frame(self, bg="white")
        self._more()

    def _paint(self, n: int) -> None:
        for i, b in enumerate(self.stars):
            b.config(fg=GOLD if i < n else GREY)

    def pick(self, n: int) -> None:
        self.draft["stars"] = n
        self._paint(n)
        if n == 5 and not self.page:
            self.done(5, "")
            return
        self._more()

    def _more(self) -> None:
        for w in self.more.winfo_children():
            w.destroy()
        C, stars = self.C, self.draft["stars"]
        if not self.page and not stars:
            return
        self.more.pack(fill="x", pady=(10, 0))
        self.chips = {}
        if 0 < stars < 5:
            tk.Label(self.more, text=T("What was the problem? Tap all that apply."), bg="white", fg=C["text"],
                     font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, 4))
            grid = tk.Frame(self.more, bg="white")
            grid.pack(fill="x")
            for i, r in enumerate(REASONS):
                b = tk.Button(grid, text=T(r), command=lambda r=r: self._toggle(r), bd=0, relief="flat", padx=8, pady=3,
                              font=("Segoe UI", 10), cursor="hand2", highlightthickness=0)
                b.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0, 6) if i % 2 == 0 else 0, pady=2)
                self.chips[r] = b
            for c in (0, 1):
                grid.grid_columnconfigure(c, weight=1, uniform="r")
            self._chips()
        tk.Label(self.more, text=T("Write what you want to tell us (Telugu or English)"), bg="white", fg=C["muted"],
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(8, 3))
        self.box = tk.Text(self.more, height=4 if self.page and not self.chips else 3 if not self.page else 2, width=20, wrap="word", font=("Segoe UI", 11), bd=0,
                           padx=8, pady=6, bg=C["soft"], fg=C["text"], highlightthickness=1,
                           highlightbackground=C["frame"], highlightcolor=C["blue"])
        self.box.insert("1.0", self.draft["text"])
        self.box.bind("<KeyRelease>", lambda e: self._keep())
        self.box.pack(fill="x")
        foot = tk.Frame(self.more, bg="white")
        foot.pack(fill="x", pady=(10, 0))
        self.err = tk.Label(foot, text="", bg="white", fg=C["red"], font=("Segoe UI Semibold", 10), justify="left",
                            wraplength=360)
        self.err.pack(side="left")
        self.send_btn = tk.Button(foot, text=T("Send"), command=self.send, bg=C["blue"], fg="white", bd=0, relief="flat",
                                  activebackground=C["blue2"], activeforeground="white", padx=30, pady=7,
                                  font=("Segoe UI Semibold", 11), cursor="hand2")
        self.send_btn.pack(side="right")

    def _keep(self) -> None:
        self.draft["text"] = self.box.get("1.0", "end-1c")

    def _toggle(self, reason: str) -> None:
        r = self.draft["reasons"]
        r.remove(reason) if reason in r else r.append(reason)
        self._chips()

    def _chips(self) -> None:
        for r, b in self.chips.items():
            on = r in self.draft["reasons"]
            b.config(bg=self.C["blue"] if on else self.C["tint"], fg="white" if on else self.C["text"],
                     activebackground=self.C["blue2"] if on else self.C["tint2"],
                     activeforeground="white" if on else self.C["text"])

    def send(self) -> None:
        self._keep()                               # also text that was pasted with the mouse
        stars = self.draft["stars"]
        text = detail([r for r in REASONS if r in self.draft["reasons"]] if 0 < stars < 5 else [], self.draft["text"])
        if not text:
            self.err.config(text=T("Tap one reason or write a few words.") if 0 < stars < 5 else T("Please write a few words."))
            return
        self.draft.clear()
        self.done(stars, text)


class Question(tk.Frame):
    """The rating over the BC Cloud window. It has no Close: it goes when a star is given. It covers only this window,
    so the bank page, the desktop icons, messages and installations go on, and the window itself can be closed."""

    def __init__(self, app, colors: dict, draft: dict, done, switch):
        super().__init__(app, bg=colors["bg"])
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        switch(self).place(relx=1, x=-18, y=16, anchor="ne")
        box = tk.Frame(self, bg="white", highlightbackground=colors["line"], highlightthickness=1)
        box.place(relx=0.5, rely=0.5, anchor="center", width=600)
        tk.Label(box, text=T("How is BC Cloud?"), bg="white", fg=colors["navy"], font=("Segoe UI Semibold", 17)).pack(
            pady=(20, 0))
        tk.Label(box, text=T("Tap a star. It helps us improve."), bg="white", fg=colors["muted"],
                 font=("Segoe UI", 10)).pack(pady=(0, 6))
        self.form = Form(box, colors, draft, done)
        self.form.pack(fill="x", padx=28, pady=(0, 22))
