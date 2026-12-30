"""The look of the BC Cloud window, like bccloud.in: round corners, line icons, soft cards. Tk draws no round shapes with
smooth edges, so they are pictures made by Pillow for the ground they stand on. Each picture is made once and kept."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path

ICONS = ("home", "down", "chip", "mail", "tool", "globe", "check", "user", "star", "gear", "info", "finger", "refresh",
         "print", "pin", "broom", "warn", "bell", "x", "arrow")          # the order in look_icons.png, 96 px each
GOLD, GOLD_TEXT = "#C9982E", "#221800"


class Look:
    def __init__(self, app, folder: Path) -> None:
        self.app, self.folder, self._made = app, Path(folder), {}

    def _keep(self, key, make):
        if key not in self._made:
            from PIL import ImageTk
            self._made[key] = ImageTk.PhotoImage(make(), master=self.app)
        return self._made[key]

    def _open(self, name: str):
        from PIL import Image
        key = ("file", name)
        if key not in self._made:
            im = Image.open(self.folder / name)
            im.load()
            self._made[key] = im
        return self._made[key]

    # ------------------------------------------------------------------ pictures
    def box(self, w: int, h: int, r: int, fill: str, ground: str, line: str = "", shadow: int = 0):
        """A box with round corners on this ground. shadow: free space of that many px on every side for a soft shadow."""
        def make():
            from PIL import Image, ImageDraw, ImageFilter
            s, W, H = 4, w + 2 * shadow, h + 2 * shadow
            im = Image.new("RGB", (W, H), ground)
            if shadow:
                m = Image.new("L", (W, H), 0)
                ImageDraw.Draw(m).rounded_rectangle([shadow, shadow + shadow // 3, W - shadow - 1, H - shadow * 2 // 3 - 1], r, fill=46)
                im.paste(Image.new("RGB", (W, H), "#12294F"), (0, 0), m.filter(ImageFilter.GaussianBlur(shadow / 2.6)))
            m = Image.new("L", (w * s, h * s), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, w * s - 1, h * s - 1], r * s, fill=255)
            im.paste(Image.new("RGB", (w, h), line or fill), (shadow, shadow), m.resize((w, h), Image.LANCZOS))
            if line:
                m = Image.new("L", (w * s, h * s), 0)
                ImageDraw.Draw(m).rounded_rectangle([s, s, w * s - s - 1, h * s - s - 1], (r - 1) * s, fill=255)
                im.paste(Image.new("RGB", (w, h), fill), (shadow, shadow), m.resize((w, h), Image.LANCZOS))
            return im
        return self._keep(("box", w, h, r, fill, ground, line, shadow), make)

    def icon(self, name: str, size: int, colour: str):
        def make():
            from PIL import Image
            i = ICONS.index(name) * 96
            a = self._open("look_icons.png").crop((i, 0, i + 96, 96)).convert("L").resize((size, size), Image.LANCZOS)
            im = Image.new("RGBA", (size, size), colour)
            im.putalpha(a)
            return im
        return self._keep(("icon", name, size, colour), make)

    def picture(self, name: str, width: int, height: int = 0):
        """A picture file, made smaller to this width."""
        def make():
            from PIL import Image
            im = self._open(name).convert("RGBA")
            return im.resize((width, height or round(width * im.height / im.width)), Image.LANCZOS)
        return self._keep(("file", name, width, height), make)

    def _corner(self, i: int, r: int, inside: str, outside: str, line: str):
        def make():
            from PIL import Image, ImageDraw
            s = 6
            im = Image.new("RGB", (2 * r * s, 2 * r * s), outside)
            d = ImageDraw.Draw(im)
            d.ellipse([0, 0, 2 * r * s - 1, 2 * r * s - 1], fill=line or inside)
            if line:
                d.ellipse([s, s, 2 * r * s - s - 1, 2 * r * s - s - 1], fill=inside)
            x, y = (i % 2) * r * s, (i // 2) * r * s
            return im.crop((x, y, x + r * s, y + r * s)).resize((r, r), Image.LANCZOS)
        return self._keep(("corner", i, r, inside, outside, line), make)

    # ------------------------------------------------------------------ round corners for what is on a page already
    def corners(self, w, r: int, inside: str, outside: str, line: str = "") -> None:
        """Lays four small pictures over the corners of a widget; they follow its size by themselves."""
        for old in getattr(w, "_corners", ()):
            old.destroy()
        w._corners = []
        for i in range(4):
            c = tk.Label(w, image=self._corner(i, r, inside, outside, line), bd=0, highlightthickness=0, bg=inside)
            c.place(relx=i % 2, rely=i // 2, anchor=("nw", "ne", "sw", "se")[i], bordermode="outside")
            w._corners.append(c)

    def button(self, b: tk.Button, ground: str, line: str = "", r: int = 9) -> None:
        """Makes a flat button round. Its box is a picture behind the text and not pictures over its corners: on Windows a
        button paints over what lies on it each time it is pressed or uncovered."""
        fill, w, h = str(b["bg"]), b.winfo_reqwidth(), b.winfo_reqheight()
        b._round = (w, h)

        def draw(w, h):
            b.config(image=self.box(w, h, min(r, h // 2), fill, ground, line), width=w - more[0], height=h - more[1])
        more = (0, 0)                                # what Tk adds around the picture: it must not grow by that each time
        b.config(compound="center", bg=ground, activebackground=ground, activeforeground=b["fg"], bd=0, padx=0, pady=0,
                 highlightthickness=0, relief="flat", overrelief="flat")
        draw(w, h)
        more = b.winfo_reqwidth() - w, b.winfo_reqheight() - h
        draw(w, h)

        def sized(e):
            """Its row gives it more room than it asked for: fill it. Less room (while a page is built) changes nothing."""
            if e.width > b.winfo_reqwidth() + 1 or e.height > b.winfo_reqheight() + 1:
                b._round = max(w, e.width), max(h, e.height)
                draw(*b._round)
        b.bind("<Configure>", sized, add="+")

    def soften(self, page, blue: str, boxes: bool = True) -> None:
        """Every box with a thin line around it on this page, and every button in this blue, gets round corners."""
        for w in page.winfo_children():
            if type(w) is tk.Frame:
                if boxes and int(w["highlightthickness"]) == 1 and not hasattr(w, "_corners"):
                    self.corners(w, 12, w["bg"], w.master["bg"], str(w["highlightbackground"]))
                self.soften(w, blue, boxes)
            elif type(w) is tk.Button and str(w["bg"]) == blue and not hasattr(w, "_round"):
                self.button(w, w.master["bg"])


class Pill(tk.Canvas):
    """A small text in a round box, as wide as its text."""

    def __init__(self, parent, look: Look, font, h: int = 26, pad: int = 12) -> None:
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, height=h, width=10)
        self.look, self.font, self.h, self.pad = look, font, h, pad

    def set(self, text: str, bg: str, fg: str) -> None:
        self.delete("all")
        t = self.create_text(0, self.h // 2, text=text, font=self.font, fill=fg, anchor="w")
        x0, _, x1, _ = self.bbox(t)
        w = x1 - x0 + 2 * self.pad
        self.config(width=w)
        self.create_image(0, 0, image=self.look.box(w, self.h, self.h // 2, bg, self["bg"]), anchor="nw")
        self.coords(t, self.pad, self.h // 2)
        self.tag_raise(t)


class Switch(tk.Canvas):
    """English | తెలుగు"""

    def __init__(self, parent, look: Look, items, now: str, C: dict, choose) -> None:
        h, font = 28, ("Segoe UI Semibold", 9)
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, height=h, cursor="hand2")
        x, texts = 3, []
        for code, name in items:
            t = self.create_text(0, h // 2, text=name, font=font, anchor="w", fill="white" if code == now else C["navy"])
            b = self.bbox(t)
            w = b[2] - b[0] + 20
            self.coords(t, x + 10, h // 2)
            texts.append((code, t, x, w))
            x += w
        self.config(width=x + 3)
        self.create_image(0, 0, image=look.box(x + 3, h, h // 2, C["tint"], self["bg"]), anchor="nw")
        for code, t, tx, w in texts:
            if code == now:
                self.create_image(tx, 3, image=look.box(w, h - 6, h // 2 - 3, C["navy"], C["tint"]), anchor="nw")
            self.tag_raise(t)
        self.bind("<Button-1>", lambda e: next((self.after_idle(choose, c) for c, _, tx, w in texts if tx <= e.x < tx + w), None))


class Side(tk.Canvas):
    """The menu on the left: one navy for every bank, with four quick repairs at its foot."""
    W, ROW = 190, 28

    def __init__(self, parent, look: Look, C: dict, foot: str) -> None:
        super().__init__(parent, width=self.W, bg=C["bg"], highlightthickness=0)
        self.look, self.C, self.foot = look, C, foot
        self.items: list[Item] = []
        self.repairs: list[tuple] = []           # (icon, text, command)
        self.title = ""
        self.bind("<Configure>", lambda e: self.draw(e.height))

    def add(self, icon: str, text: str, command) -> "Item":
        self.items.append(Item(self, icon, text, command))
        return self.items[-1]

    def draw(self, h: int = 0) -> None:
        h = h or self.winfo_height()
        if h < 100:
            return
        self.delete("all")
        C, navy = self.C, self.C["navy"]
        self.create_image(0, 0, image=self.look.box(self.W, h, 22, navy, C["bg"]), anchor="nw")
        for i, it in enumerate(self.items):
            it.y = 9 + i * self.ROW
            it.draw()
        y = h - 24
        self.create_text(self.W // 2, y + 8, text=self.foot, fill=C["nav_text"], font=("Segoe UI", 8))
        rows = (len(self.repairs) + 1) // 2
        y -= rows * 50
        self.create_text(14, y - 11, text=self.title, fill="white", font=("Segoe UI Semibold", 9), anchor="w")
        w = (self.W - 22 - 6) // 2
        for i, (icon, text, command) in enumerate(self.repairs):
            x0, y0, tag = 11 + (i % 2) * (w + 6), y + (i // 2) * 50, f"repair{i}"
            box = self.create_image(x0, y0, image=self.look.box(w, 45, 12, C["nav_box"], navy), anchor="nw", tags=tag)
            self.create_image(x0 + w // 2, y0 + 14, image=self.look.icon(icon, 17, "#F0C766"), tags=tag)
            self.create_text(x0 + w // 2, y0 + 32, text=text, fill="white", font=("Segoe UI Semibold", 8), tags=tag)
            self.tag_bind(tag, "<ButtonRelease-1>", lambda e, c=command: self.after_idle(c))
            for ev, col in (("<Enter>", C["nav_on"]), ("<Leave>", C["nav_box"])):
                self.tag_bind(tag, ev, lambda e, b=box, col=col, hand=ev == "<Enter>": (
                    self.itemconfig(b, image=self.look.box(w, 45, 12, col, navy)), self.config(cursor="hand2" if hand else "")))


class Item:
    """One page in the menu."""

    def __init__(self, side: Side, icon: str, text: str, command) -> None:
        self.side, self.icon, self.text, self.command = side, icon, text, command
        self.on, self.note, self.y, self.tag = False, "", 0, f"nav{len(side.items)}"

    def invoke(self) -> None:
        self.command()

    def set(self, on: "bool | None" = None, note: "str | None" = None) -> None:
        self.on = self.on if on is None else on
        self.note = self.note if note is None else note
        if self.y:
            self.draw()

    def draw(self) -> None:
        s, C = self.side, self.side.C
        s.delete(self.tag)
        w, h, navy = s.W - 16, s.ROW - 1, C["navy"]
        back = lambda col: s.look.box(w, h, h // 2, col, navy)  # noqa: E731
        box = s.create_image(8, self.y, image=back("#FFFFFF" if self.on else navy), anchor="nw", tags=self.tag)
        fg = navy if self.on else "#E6EDF8"
        s.create_image(26, self.y + h // 2, image=s.look.icon(self.icon, 17, fg), tags=self.tag)
        t = s.create_text(42, self.y + h // 2, text=self.text, fill=fg, anchor="w", tags=self.tag,
                          font=("Segoe UI Semibold" if self.on else "Segoe UI", 10))
        self.right = s.bbox(t)[2]
        if self.note:
            n = s.create_text(s.W - 18, self.y + h // 2, text=self.note, fill=GOLD_TEXT, anchor="e", tags=self.tag,
                              font=("Segoe UI Semibold", 8))
            x0, _, x1, _ = s.bbox(n)
            s.create_image(x0 - 6, self.y + 5, image=s.look.box(x1 - x0 + 12, h - 10, (h - 10) // 2, "#F0C766",
                                                                "#FFFFFF" if self.on else navy), anchor="nw", tags=self.tag)
            s.tag_raise(n)
        s.tag_bind(self.tag, "<Button-1>", lambda e: s.after_idle(self.command))
        for ev, col in (("<Enter>", C["nav_box"]), ("<Leave>", navy)):
            s.tag_bind(self.tag, ev, lambda e, col=col, hand=ev == "<Enter>": (
                s.config(cursor="hand2" if hand else ""), None if self.on else s.itemconfig(box, image=back(col))))
