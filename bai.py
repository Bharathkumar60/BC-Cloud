"""The B with the moving orange dot at the lower right of the window. A press slides it open to BAI and shows a small panel: what works on this
PC and what does not (the System Check, really asked), and Fix fingerprint. It never opens by itself.
Pictures: look_bai.png, 8 x 8 frames of 166x120 px: 0-51 the dot moves, 52-63 open. The orange light around it is cut
away: RD does not want it."""
from __future__ import annotations

import tkinter as tk

from lang import T

CELL, IDLE, OPEN = (166, 120), range(0, 52, 2), range(52, 64)
GLOW = 12                                    # px of free ground around the button
EDGE = 18                                    # from the button to the edge of the window
ROOM = 84                                    # the free corner it needs


class Button(tk.Canvas):
    def __init__(self, app, look, C: dict, can_fix) -> None:
        super().__init__(app, bg=C["bg"], highlightthickness=0, width=ROOM, height=ROOM, cursor="hand2")
        self.app, self.look, self.C, self.can_fix = app, look, C, can_fix
        self.n, self.panel, self.busy, self.small = 0, None, False, False
        self.top: tk.Button | None = None
        self.item = self.create_image(ROOM, 0, anchor="ne")
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self.timer = app.after(100, self._glow)

    def destroy(self) -> None:
        self.app.after_cancel(self.timer)
        self.close(at_once=True)
        super().destroy()

    def _frame(self, n: int):
        def make():
            from PIL import Image, ImageChops, ImageDraw
            w, h = CELL
            x, y = (n % 8) * w, (n // 8) * h
            left = 166 - 30 - (60 if n < 52 else 106) - GLOW
            im = self.look._open("look_bai.png").convert("RGBA").crop((x + left, y + 30 - GLOW, x + 166 - 30 + GLOW, y + 90 + GLOW))
            row = im.getchannel("A").crop((0, im.height // 2, im.width, im.height // 2 + 1)).tobytes()
            solid = next(i for i, a in enumerate(row) if a > 250)          # where the button itself begins in this picture
            big = Image.new("L", (im.width * 4, im.height * 4), 0)
            ImageDraw.Draw(big).rounded_rectangle([solid * 4 + 2, GLOW * 4 + 2, (im.width - GLOW) * 4 - 3, (im.height - GLOW) * 4 - 3],
                                                  118, fill=255)
            im.putalpha(ImageChops.multiply(im.getchannel("A"), big.resize(im.size, Image.LANCZOS)))
            back = Image.new("RGBA", im.size, self.C["bg"])
            back.alpha_composite(im)
            return back.convert("RGB")
        return self.look._keep(("bai", n, self.C["bg"]), make)

    def place_for(self, free: bool) -> None:
        """free: the lower right corner of this page has room for it. Else (a very small screen) it stands in the top bar."""
        self.small = not free
        self.itemconfig(self.item, image=self._frame(0))
        d = EDGE - GLOW
        if free:
            self.place(relx=1, rely=1, x=-d, y=-d, anchor="se")
            tk.Misc.lift(self, self.app.body)            # over the page, under the login, the notices and the questions
        else:
            self.place_forget()
        if self.small != bool(self.top):
            if self.top:
                self.top.destroy()
            self.top = self._in_top_bar() if self.small else None

    def _in_top_bar(self) -> tk.Button:
        def make():
            from PIL import Image
            im = self.look._open("look_bai.png").convert("RGBA").crop((76, 30, 136, 90)).resize((36, 36), Image.LANCZOS)
            back = Image.new("RGBA", im.size, "#FFFFFF")
            back.alpha_composite(im)
            return back
        head = self.app.header
        b = tk.Button(head, image=self.look._keep(("bai", "top"), make), command=self.toggle, bg="white", activebackground="white",
                      bd=0, relief="flat", highlightthickness=0, cursor="hand2")
        b.pack(side="right", padx=(6, 14), before=next(w for w in head.pack_slaves() if w.pack_info()["side"] == "right"))
        self.app._header_room()
        return b

    # ------------------------------------------------------------------ moving
    def _glow(self) -> None:
        """Ten pictures a second, and only while the window can be seen."""
        if not self.busy and not self.panel and self.winfo_viewable() and not self.app.overlay:
            self.n = (self.n + 1) % len(IDLE)
            self.itemconfig(self.item, image=self._frame(IDLE[self.n]))
        self.timer = self.app.after(100, self._glow)

    def _slide(self, frames: list[int], then) -> None:
        if not self.winfo_exists():
            return
        if not frames:
            self.busy = False
            then()
            return
        self.config(width=106 + 2 * GLOW)
        self.coords(self.item, 106 + 2 * GLOW, 0)
        self.itemconfig(self.item, image=self._frame(frames[0]))
        self.app.after(45, self._slide, frames[1:], then)

    def toggle(self) -> None:
        if self.busy or self.app.locked():
            return
        self.close() if self.panel else self.open()

    def open(self) -> None:
        self.busy = True
        if self.small:
            self.busy = False
            self._show()
        else:
            self._slide(list(OPEN), self._show)

    def close(self, at_once: bool = False) -> None:
        if self.panel:
            self.panel.destroy()
            self.panel = None
            if not at_once and not self.small:
                self.busy = True
                self._slide(list(reversed(OPEN)), self._closed)

    def _closed(self) -> None:
        self.config(width=ROOM)
        self.coords(self.item, ROOM, 0)

    # ------------------------------------------------------------------ the panel
    def _show(self) -> None:
        self.app.run_checks(fresh=True)
        self.refresh()

    def refresh(self, short: bool = False) -> None:
        """Draws the panel with what is known now (called again when the answers are there).
        short: in a low window what works is one line."""
        if self.panel:
            self.panel.destroy()
        C, app, L = self.C, self.app, self.look
        p = self.panel = tk.Frame(app, bg="white", highlightbackground=C["navy"], highlightthickness=1)
        head = tk.Frame(p, bg=C["navy"])
        head.pack(fill="x")
        tk.Label(head, text="BAI", bg=C["navy"], fg="white", font=("Segoe UI", 13, "bold")).pack(side="left", padx=(14, 6), pady=7)
        tk.Label(head, text=T("What works on this PC"), bg=C["navy"], fg=C["nav_text"], font=("Segoe UI", 9)).pack(side="left")
        x = tk.Button(head, image=L.icon("x", 16, "#FFFFFF"), command=self.close, bg=C["navy"], activebackground=C["nav_box"],
                      bd=0, relief="flat", highlightthickness=0, cursor="hand2")
        x.pack(side="right", padx=12)
        rows = None if app.checking else app.check_rows
        body = tk.Frame(p, bg="white")
        body.pack(fill="x", padx=14, pady=(8, 2))
        if rows is None:
            tk.Label(body, text=T("Checking this PC…"), bg="white", fg=C["muted"], font=("Segoe UI", 10)).pack(anchor="w", pady=8)
        fine = [r for r in rows or [] if r["state"] == "ok"]
        if short:
            rows = [r for r in rows if r not in fine] + [{"name": f"{len(fine)} things work", "state": "ok", "detail": ""}]
        for r in sorted(rows or [], key=lambda r: r["state"] == "ok"):
            good = r["state"] == "ok"
            col = {"ok": "green_text", "warn": "orange_text", "bad": "red_text"}[r["state"]]
            f = tk.Frame(body, bg="white")
            f.pack(fill="x", pady=1)
            tk.Label(f, image=L.icon("check" if good else "warn", 15, C[col]), bg="white").pack(side="left", anchor="n", pady=3)
            tx = tk.Frame(f, bg="white")
            tx.pack(side="left", fill="x", padx=(8, 0))
            tk.Label(tx, text=T(r["name"]), bg="white", fg=C["text"], font=("Segoe UI" if good else "Segoe UI Semibold", 9)).pack(anchor="w")
            if not good:
                tk.Label(tx, text=T(r["detail"]), bg="white", fg=C[col], font=("Segoe UI", 8), wraplength=236,
                         justify="left").pack(anchor="w")
        foot = tk.Frame(p, bg="white")
        foot.pack(fill="x", padx=14, pady=(6, 14))
        if self.can_fix():
            app.button(foot, "Finger not working?", self._finger, True).pack(side="left")
        if rows and any(r["state"] != "ok" for r in rows):
            app.button(foot, "Repair", self._system, not self.can_fix()).pack(side="right")
        p.update_idletasks()
        if rows and not short and p.winfo_reqheight() > app.winfo_height() - EDGE - 60 - 20:
            self.refresh(short=True)
            return
        p.place(relx=1, rely=0 if self.small else 1, x=-EDGE, y=74 if self.small else -(EDGE + 60 + 10),
                anchor="ne" if self.small else "se", width=312)
        app.bind("<Escape>", lambda e: self.panel and self.close())

    def _finger(self) -> None:
        self.close()
        self.app.fix_fingerprint()

    def _system(self) -> None:
        self.close()
        self.app.route("System Check", clicked=True)
