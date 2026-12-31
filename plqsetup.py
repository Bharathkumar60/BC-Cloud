"""Bank of Baroda, Epson PLQ-35: the PR2 setting is made by hand with the printer's own buttons. This asks for it.

The printer itself is asked (plqprinter.py), so an agent whose printer is right never sees the question, and "I did it"
is checked instead of believed. Once the printer answered correctly it is never asked again on this PC, until the
printer's software is installed again. The question comes at most once a day and MAX_ASKS times by itself; System Check
always tells it."""
from __future__ import annotations

import json
import time
import tkinter as tk

import howto
import kiosk
import plqprinter
import tools
import updater as up
from lang import T

PACKAGE = "epson-plq35"
FILE = up.ROOT / "plq35_setup.json"          # {"ok": the printer answered in PR2, "asks": how often asked, "t": when last}
ASK_AGAIN = 86400
MAX_ASKS = 3
STEPS = howto.STEPS[PACKAGE][3:6]            # the button steps, the same as in How to
SAY = {plqprinter.READY: "✓ The printer is set correctly. Print one test passbook from BOB Kiosk.",
       plqprinter.NOT_PR2: "The printer is not on PR2 yet. Do the steps again: Single, USB, PR2. Then switch the printer off and on.",
       plqprinter.NOT_FOUND: "Printer is not seen. Switch it on and connect the USB cable.",
       plqprinter.IN_USE: "Another program is using the printer. Close the bank page and check again."}
_memory: dict = {}                           # also right when the disk cannot be written


def _load() -> dict:
    try:
        d = json.loads(FILE.read_text("utf-8"))
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    return {**d, **_memory}


def _save(**new) -> None:
    _memory.update(new)
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(_load()), encoding="utf-8")
    except OSError as e:
        up.log.warning("printer setup: %s", e)


def done() -> bool:
    return bool(_load().get("ok"))


def set_done() -> None:
    _save(ok=True)


def installed_again() -> None:
    """The printer's software was just installed: a new printer or a new start, so look once more."""
    _save(ok=False, asks=0, t=0)


def due(now: float | None = None) -> bool:
    now = time.time() if now is None else now
    d = _load()
    try:
        return not d.get("ok") and int(d.get("asks", 0)) < MAX_ASKS and not 0 <= now - float(d.get("t", 0)) < ASK_AGAIN
    except (TypeError, ValueError):
        return True


def asked(now: float | None = None) -> None:
    try:
        n = int(_load().get("asks", 0))
    except (TypeError, ValueError):
        n = 0
    _save(asks=n + 1, t=time.time() if now is None else now)


def look(pause: float = 2) -> str:
    """For the question that comes by itself: "not PR2" only when the printer says so twice (it may be warming up)."""
    if kiosk.in_use():                       # the bank page may be printing
        return plqprinter.IN_USE
    got = plqprinter.look()
    if got == plqprinter.NOT_PR2:
        time.sleep(pause)
        got = plqprinter.look()
    return got


def check() -> str:
    """After "I did it". PeriServices keeps the printer open after a failed try, so its service is started again once
    (never while the bank page is open)."""
    got = plqprinter.look()
    if got == plqprinter.IN_USE and not kiosk.in_use():
        tools.restart_services("periservices")
        got = plqprinter.look()
    return got


class Question(tk.Frame):
    """The steps over the BC Cloud window, like the star rating: the bank page and the desktop are not covered.
    did_it() and need_help() are the two buttons, later() closes it. tell() shows the result of the check."""

    def __init__(self, app, colors: dict, did_it, need_help, later, switch):
        super().__init__(app, bg=colors["bg"])
        self.C = colors
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        switch(self).place(relx=1, x=-18, y=16, anchor="ne")
        box = self.box = tk.Frame(self, bg="white", highlightbackground=colors["line"], highlightthickness=1)
        box.place(relx=0.5, rely=0.52, anchor="center", width=660)
        tk.Label(box, text=T("Set the passbook printer once"), bg="white", fg=colors["navy"],
                 font=("Segoe UI Semibold", 17)).pack(anchor="w", padx=28, pady=(18, 0))
        tk.Label(box, text=T("BC Cloud cannot do this setting. Please do it with the buttons of the Epson PLQ-35 printer. "
                             "Without it, passbooks do not print."), bg="white", fg=colors["muted"], font=("Segoe UI", 10),
                 wraplength=600, justify="left").pack(anchor="w", padx=28, pady=(0, 8))
        for i, line in enumerate(STEPS, 1):
            row = tk.Frame(box, bg="white")
            row.pack(fill="x", padx=28, pady=3)
            tk.Label(row, text=str(i), bg=colors["tint"], fg=colors["blue"], width=3, font=("Segoe UI", 10, "bold")).pack(
                side="left", anchor="n", padx=(0, 10))
            tk.Label(row, text=T(line), bg="white", fg=colors["text"], font=("Segoe UI", 10), wraplength=545,
                     justify="left").pack(side="left", anchor="w")
        keys = tk.Frame(box, bg=colors["soft"])
        keys.pack(fill="x", padx=28, pady=(8, 4))
        for name, value in (("I/F mode", "Single"), ("Interface", "USB"), ("Software", "PR2")):     # as the printer prints them
            f = tk.Frame(keys, bg=colors["soft"])
            f.pack(side="left", expand=True, pady=6)
            tk.Label(f, text=name, bg=colors["soft"], fg=colors["muted"], font=("Segoe UI", 9)).pack()
            tk.Label(f, text=value, bg=colors["soft"], fg=colors["navy"], font=("Segoe UI", 14, "bold")).pack()
        self.say = tk.Label(box, text="", bg="white", font=("Segoe UI Semibold", 10), wraplength=600, justify="left")
        self.say.pack(anchor="w", padx=28, pady=(4, 0))
        btns = tk.Frame(box, bg="white")
        btns.pack(fill="x", padx=28, pady=(8, 18))
        self.yes = tk.Button(btns, text=T("I did it"), command=did_it, bg=colors["blue"], fg="white", bd=0, relief="flat",
                             activebackground=colors["blue2"], activeforeground="white", padx=30, pady=8,
                             font=("Segoe UI Semibold", 11), cursor="hand2")
        self.yes.pack(side="right")
        self.help = tk.Button(btns, text=T("I need help"), command=need_help, bg="white", fg=colors["blue"], bd=0,
                              relief="flat", padx=16, pady=7, font=("Segoe UI Semibold", 10), cursor="hand2")
        self.help.pack(side="right", padx=8)
        self.close = tk.Button(btns, text=T("Not now"), command=later, bg="white", fg=colors["muted"], bd=0, relief="flat",
                               padx=10, pady=8, font=("Segoe UI", 10), cursor="hand2")
        self.close.pack(side="left")
        look = getattr(app, "look", None)
        if look:
            look.button(self.help, "white", colors["blue"])
            look.corners(box, 16, "white", colors["bg"], colors["line"])

    def tell(self, text: str, color: str, busy: bool = False) -> None:
        self.say.config(text=T(text), fg=self.C[color])
        self.yes.config(state="disabled" if busy else "normal")

    def finished(self) -> None:
        """The printer is right: only Close is left."""
        self.tell(SAY[plqprinter.READY], "green")
        self.yes.pack_forget()
        self.help.pack_forget()
        self.close.config(text=T("Close"))
