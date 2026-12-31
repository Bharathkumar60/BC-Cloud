"""The first page: "Welcome to BC Cloud" with one sentence that says if this PC is ready, the buttons that put things right, the
devices, and the software list with its buttons. When something does not work, the button that helps is golden.
Also the page Shortcuts, which looks the same.
Only what was really asked is shown: until the first answer a device says "Looking…"."""
from __future__ import annotations

import threading
import tkinter as tk
from dataclasses import dataclass

import devices
import howto
import kiosk
import look as lk
import rdstate
import tools
import updater as up
from lang import T

ASK_EVERY_MS = 60_000                        # Morpho and the services, only while this page is open
OK, BAD, WARN, WAIT = "ok", "bad", "warn", "wait"
LINK_TEXT = {"BC Cloud": "Our website", "SBI BC Portal": "VLE login"}
ROW = 27                                     # px of a line of the software list
PERI = ("periservices", "bob-periservices", "boi-periservices")


@dataclass
class Say:
    """The line under "Welcome to BC Cloud"."""
    title: str
    text: str = ""
    kind: str = OK
    helps: str = ""                          # the button of the first page that puts it right: it is golden


@dataclass
class Card:
    icon: str
    name: str
    state: str
    note: str
    kind: str


class Health:
    """Asks the Morpho RD service and Windows, in a thread of its own. It only reads. Not while the bank page is open."""

    def __init__(self, app, changed) -> None:
        self.app, self.changed = app, changed
        self.rd: "str | None" = None         # rdstate.state(); None = not asked yet
        self.peri: "bool | None" = None      # PeriServices runs; None = not asked, or not on this PC
        self.asking = False

    def ask(self, morpho: bool = True) -> None:
        """morpho=False: only the services. The RD service itself is asked when somebody looks, never again and again: it is
        not known whether that disturbs a finger that is being taken (other banks' pages cannot be seen from here)."""
        if self.asking or not self.app.statuses:
            return
        self.asking = True
        have = {i for i, s in self.app.statuses.items() if s.installed}
        mine = {p.id for p in self.app.my_packages()} & have

        def work():
            rd, peri = self.rd, self.peri
            try:
                if not kiosk.in_use():
                    if morpho or rd is None or "l1rd" not in mine:
                        rd = rdstate.state(5) if "l1rd" in mine else None
                    if mine & set(PERI):
                        found = tools.service_state("periservices")
                        peri = all(s == "Running" for _, s in found) if found else None
                    else:
                        peri = None
            except Exception as e:  # noqa: BLE001
                up.log.warning("dashboard: %s", e)
            self.app.events.put(("call", self._done, rd, peri))
        threading.Thread(target=work, daemon=True, name="dashboard").start()

    def _done(self, rd, peri) -> None:
        self.asking = False
        new = (rd, peri) != (self.rd, self.peri)
        self.rd, self.peri = rd, peri
        if new:
            self.changed()


def cards(app, health: Health) -> list[Card]:
    """The devices this CSP uses, with their state. At most four: what does not work comes first."""
    out = []
    mine = {p.id: p for p in app.my_packages()}

    def software(pid: str) -> "Card | None":
        """The card of a device whose software is not there (or not looked at yet)."""
        st = app.statuses.get(pid)
        if st is None:
            return Card("", "", "Looking…", "", WAIT)
        return None if st.installed else Card("", "", "Not Installed", "Install its software", BAD)

    def version(pid: str) -> str:
        v = app.installed_text(mine[pid])
        return T(f"Version {v}") if v[:1].isdigit() else T(v)

    def add(icon, name, card) -> None:
        card.icon, card.name = icon, name
        out.append(card)
    if "l1rd" in mine:
        c = software("l1rd")
        if c is None and health.rd is None:
            c = Card("", "", "Looking…", version("l1rd"), WAIT)
        elif c is None and health.rd in ("READY", "USED"):
            c = Card("", "", "Ready", version("l1rd"), OK)
        elif c is None:
            c = Card("", "", "Not ready", "Check the USB cable", BAD)
        add("finger", "Morpho", c)

    def plug(dev, icon, pids, bad) -> None:
        pid = next((i for i in pids if i in mine), None)
        if pid is None:
            return
        c = software(pid)
        if c is None and dev not in app.plugged:
            c = Card("", "", "Installed", version(pid), OK)
        elif c is None:
            c = Card("", "", "Connected", version(pid), OK) if app.plugged[dev] else \
                Card("", "", "Not connected", "Check the USB cable", bad)
        add(icon, T(devices.NAMES[dev]), c)
    of = {d: [i for i, x in devices.OF.items() if x == d] for d in devices.NAMES}
    plug("mantra", "finger", ["mantra-l1rd"], BAD)
    plug("gps", "pin", of["gps"], BAD)
    plug("printer", "print", of["printer"], WARN)
    peri = next((i for i in PERI if i in mine), None)
    if peri:
        c = software(peri)
        if c is None:
            c = Card("", "", "Stopped", "", BAD) if health.peri is False else \
                Card("", "", "Working" if health.peri else "Installed", version(peri), OK)
        add("gear", "PeriServices", c)
    plug("atm", "chip", of["atm"], WARN)
    plug("iris", "globe", of["iris"], WARN)
    if len(out) > 4:
        first = sorted(out, key=lambda c: (BAD, WARN, WAIT, OK).index(c.kind))[:4]
        out = [c for c in out if c in first]
    return out


def say(app, health: Health) -> Say:
    """The one sentence of the page. The first thing that is wrong counts: what is missing, then what does not run."""
    if not app.manifest or not app.statuses:
        return Say("Looking at this PC…", "This takes a few seconds.", WAIT)
    mine = app.my_packages()
    todo = [p for p in mine if app.statuses.get(p.id) and app.statuses[p.id].needs_action]
    new = [p for p in todo if app.statuses[p.id].state == "Not installed"]
    names = lambda pk: ", ".join(p.name for p in pk)  # noqa: E731
    if new:
        return Say(f"{len(new)} programs to install" if len(new) > 1 else "1 program to install", names(new), BAD, "install")
    by_hand = next((p for p in mine if not p.url and p.id in howto.STEPS and app.statuses.get(p.id)
                    and not app.statuses[p.id].installed), None)
    if by_hand:
        return Say(f"{by_hand.name}: not installed", "Press How to in the list. The steps are short.", BAD)
    state = {c.name: c for c in cards(app, health)}
    peri, morpho = state.get("PeriServices"), state.get("Morpho")
    if peri and peri.kind == BAD:
        return Say("PeriServices is not running", "Press Restart PeriServices.", BAD, "peri")
    if morpho and morpho.kind == BAD:
        fix = "finger" if any(b[0] == "finger" for b in app.repairs()) else "rd"
        if health.rd == rdstate.NO_ANSWER:
            return Say("Morpho gives no answer", "Press Fix fingerprint." if fix == "finger" else "Press Restart RD.", BAD, fix)
        return Say("Morpho is not ready", "Take its USB cable out and plug it in again.", BAD, fix)
    for dev in ("mantra", "gps"):
        if app.plugged.get(dev) is False and state.get(T(devices.NAMES[dev]), Card("", "", "", "", OK)).kind == BAD:
            return Say(f"{T(devices.NAMES[dev])}: not connected", "Take its USB cable out and plug it in again.", BAD)
    if todo:
        return Say(f"{len(todo)} updates are ready" if len(todo) > 1 else "1 update is ready", names(todo), WARN, "install")
    off = [c.name for c in state.values() if c.kind == WARN]
    if off:
        return Say("You can start your work", f"Not connected: {', '.join(off)}")
    if any(c.kind == WAIT for c in state.values()):
        return Say("Looking at this PC…", "This takes a few seconds.", WAIT)
    return Say("Everything is ready", "You can start your work.")


def shorten(canvas, item, width: int) -> None:
    """One line of text, ended with … when it is wider than this."""
    text = canvas.itemcget(item, "text")
    while len(text) > 3 and canvas.bbox(item)[2] - canvas.bbox(item)[0] > width:
        text = text[:-1].rstrip()
        canvas.itemconfig(item, text=text + "…")


def overlaps(canvas) -> list[str]:
    """For the tests: texts that leave the canvas or lie on each other."""
    W, H = canvas.winfo_width(), canvas.winfo_height()
    bad, boxes = [], [(canvas.itemcget(i, "text"), canvas.bbox(i)) for i in canvas.find_all() if canvas.type(i) == "text"]
    for t, b in boxes:
        if b[0] < 0 or b[2] > W or b[3] > H:
            bad.append(f"'{t}' leaves its place")
    for i, (t, b) in enumerate(boxes):
        for t2, b2 in boxes[i + 1:]:
            if min(b[2], b2[2]) - max(b[0], b2[0]) > 2 and min(b[3], b2[3]) - max(b[1], b2[1]) > 5:
                bad.append(f"'{t}' and '{t2}' lie on each other")
    return bad


class SoftList(tk.Canvas):
    """Every program of this PC in one box: version here, new version, state, and a button for each. On the first page and on
    the page Software. It is as high as its rows; when there is less room, the mouse wheel moves the rows."""
    TOP, HEAD = 38, 24

    def __init__(self, parent, app, look: lk.Look, C: dict) -> None:
        super().__init__(parent, bg=C["bg"], highlightthickness=0, width=200, height=100)
        self.app, self.look, self.C = app, look, C
        self.rows = app.software_rows()
        self.buttons: dict[str, str] = {}        # package id -> what its button does
        self.size = (0, 0)
        self.bind("<Configure>", self._sized)
        self.bind("<MouseWheel>", lambda e: self._move(-1 if e.delta > 0 else 1))

    def wants(self) -> int:
        return self.TOP + self.HEAD + max(1, len(self.rows)) * ROW + 6

    def _sized(self, e) -> None:
        if (e.width, e.height) != self.size:
            self.size = (e.width, e.height)
            self.draw()

    def _move(self, by: int) -> None:
        self.app.soft_top += by
        self.draw()

    def _toggle(self, ids: set) -> None:
        if ids <= self.app.selected:
            self.app.selected -= ids
        else:
            self.app.selected |= ids
        self.draw()

    def _tick(self, y: int, ids: set, tag: str) -> None:
        C, on = self.C, bool(ids) and ids <= self.app.selected
        self.create_image(24, y, image=self.look.box(14, 14, 4, C["blue"] if on else "#FFFFFF", "#FFFFFF" if tag != "all" else C["note"],
                                                     "" if on else "#8FA0BC"), tags=tag)
        if on:
            self.create_image(24, y, image=self.look.icon("check", 11, "#FFFFFF"), tags=tag)

    def draw(self) -> None:
        W, H = self.size
        if W < 300:
            return
        self.delete("all")
        self.config(cursor="")
        C, L, app = self.C, self.look, self.app
        room = max(1, (H - self.TOP - self.HEAD - 6) // ROW)
        app.soft_top = max(0, min(app.soft_top, len(self.rows) - room))
        rows = self.rows
        if len(rows) > room:                         # what needs a hand first, so that it is seen without the wheel
            rows = sorted(rows, key=lambda r: ("bad", "upd", "", "ok").index(r.kind))
        self.create_image(0, 0, image=L.box(W, H, 16, "#FFFFFF", C["bg"], C["line"]), anchor="nw")
        t = self.create_text(15, 20, anchor="w", text=T("Software"), fill=C["text"], font=("Segoe UI", 11, "bold"))
        t = self.create_text(self.bbox(t)[2] + 10, 20, anchor="w", text=T("Bank:"), fill=C["muted"], font=("Segoe UI", 9))
        bank = self.create_text(self.bbox(t)[2] + 4, 20, anchor="w", text=app.bank_title(), fill=C["navy"], font=("Segoe UI", 9, "bold"))
        x, font = W - 14, ("Segoe UI Semibold", 8)
        for tag, text, fn, main in (("devices", "My devices", app.choose_devices, False), ("away", "Uninstall selected", app.uninstall_selected, False),
                                    ("install", "Install selected", app.install_selected, True)):
            x -= lk.pill(self, L, x, 20, T(text), font, 21, C["blue"] if main else "#FFFFFF", "white" if main else C["navy"], "#FFFFFF",
                         "" if main else "#9DB3D3", C["blue2"] if main else C["tint"], fn, tag, "e") + 8
        shorten(self, bank, x - self.bbox(bank)[0])
        self.create_rectangle(1, self.TOP, W - 2, self.TOP + self.HEAD, fill=C["note"], outline="")
        w = W - 104                                  # the columns, from the right: button, state, new version, version here
        cols = (w - 138 - 94 - 112, w - 138 - 94, w - 138, w)
        y = self.TOP + self.HEAD // 2
        head = lambda x, t, a="w": self.create_text(x, y, text=T(t), anchor=a, fill=C["text"], font=("Segoe UI", 8, "bold"))  # noqa: E731
        head(40, "Software / Device")
        for x, t in zip(cols, ("Installed", "New version", "Status")):
            head(x, t)
        head(cols[3] + 45, "Action", "center")
        self._tick(y, {r.pkg.id for r in rows}, "all")
        lk.hot(self, "all", lambda: self._toggle({r.pkg.id for r in rows}))
        self.buttons, self.top = {}, app.soft_top
        look = {"ok": ("check", "green_text"), "upd": ("warn", "orange_text"), "bad": ("x", "red_text"), "": ("refresh", "muted")}
        fills = {"Install": (C["blue"], "white", "", C["blue2"]), "Update": (lk.GOLD, lk.GOLD_TEXT, "", "#D9AA45")}
        if not rows:
            self.create_text(40, self.TOP + self.HEAD + ROW // 2, anchor="w", text=T("Checking the software list…"), fill=C["muted"], font=("Segoe UI", 9))
        for i, row in enumerate(rows[self.top:self.top + room]):
            pid, y = row.pkg.id, self.TOP + self.HEAD + i * ROW + ROW // 2
            icon, col = look[row.kind]
            if i:
                self.create_line(1, y - ROW // 2, W - 1, y - ROW // 2, fill="#EDF2F8")
            self._tick(y, {pid}, f"row{pid}")
            t = self.create_text(40, y, anchor="w", text=row.pkg.name, fill=C["text"], font=("Segoe UI Semibold", 9), tags=f"row{pid}")
            shorten(self, t, cols[0] - 48)
            t = self.create_text(cols[0], y, anchor="w", text=T(row.here), fill=C["red_text"] if row.kind == "bad" else C["text"], font=("Segoe UI", 9))
            shorten(self, t, cols[1] - cols[0] - 6)
            t = self.create_text(cols[1], y, anchor="w", text=T(row.new), fill=C["orange_text"] if row.kind == "upd" else C["text"],
                                 font=("Segoe UI", 9, "bold") if row.kind == "upd" else ("Segoe UI", 9))
            shorten(self, t, cols[2] - cols[1] - 6)
            self.create_image(cols[2] + 7, y, image=L.icon(icon, 14, C[col]))
            t = self.create_text(cols[2] + 19, y, anchor="w", text=T(row.state), fill=C[col], font=("Segoe UI Semibold", 9))
            shorten(self, t, cols[3] - cols[2] - 24)
            lk.hot(self, f"row{pid}", lambda pid=pid: self._toggle({pid}))
            if row.action:
                fill, fg, line, over = fills.get(row.action, ("#FFFFFF", C["navy"], "#9DB3D3", C["tint"]))
                lk.pill(self, L, cols[3] + 45, y, T(row.action), font, 20, fill, fg, "#FFFFFF", line, over,
                        lambda r=row: app.software_action(r.pkg, r.action), f"act{pid}", "center", 74)
                self.buttons[pid] = row.action
        if len(rows) > room:                         # where the rows are now
            h = H - self.TOP - self.HEAD - 12
            top = self.TOP + self.HEAD + 3 + h * self.top // len(rows)
            self.create_line(W - 6, top + 2, W - 6, top + h * room // len(rows) - 2, fill="#B9C6DA", width=4, capstyle="round")

    cut = overlaps


class Dash(tk.Canvas):
    CARDS = 60                                   # height of the white box with the devices; 30 px of it lie on the navy one

    def __init__(self, app, look: lk.Look, C: dict, health: Health) -> None:
        super().__init__(app.content, bg=C["bg"], highlightthickness=0, width=200, height=200)
        self.app, self.look, self.C, self.health = app, look, C, health
        self.size = (0, 0)
        self.list = SoftList(self, app, look, C)
        self.bind("<Configure>", self._sized)

    def _sized(self, e) -> None:
        if (e.width, e.height) != self.size:
            self.size = (e.width, e.height)
            self.draw()

    def draw(self) -> None:
        W, H = self.size
        if W < 300:
            return
        self.delete("all")
        self.config(cursor="")
        C, L = self.C, self.look
        s, cs = say(self.app, self.health), cards(self.app, self.health)
        self.said, self.shown = s, cs
        want = self.list.wants()
        hero = 162 + max(0, min(24, H - (162 + 40 + want)))      # a short list: a little more air in the navy box
        self._hero(s, W, hero)
        y, w, h = hero - 30, W - 28, self.CARDS
        self.create_image(14, y, image=self._ground(w, h, 14, W), anchor="nw")
        n, gap = max(len(cs), 3), 8
        cw = (w - 14 - gap * (n - 1)) // n
        for i, c in enumerate(cs):
            self._card(14 + 7 + i * (cw + gap), y + 7, cw, h - 14, c)
        if not cs:
            self.create_text(34, y + h // 2, anchor="w", text=T("No device is chosen yet."), fill=C["muted"], font=("Segoe UI", 10))
        y += h + 10
        self.list.place(x=0, y=y, width=W, height=min(want, H - y))

    def _hero(self, s: Say, W: int, h: int) -> None:
        C, L, navy = self.C, self.look, self.C["navy"]
        self.create_image(0, 0, image=L.box(W, h, 22, navy, C["bg"]), anchor="nw")
        air = (h - 162) // 3
        pw = 98
        self.create_image(W - 12, 12 + air, image=L.picture("look_hero.png", pw, 90), anchor="ne", tags="picture")
        wide = W - 20 - pw - 24
        self.create_text(20, 27 + air, anchor="w", text=T("Welcome to BC Cloud"), fill="white", font=("Segoe UI", 17, "bold"))
        y = 52 + air * 3 // 2
        t = self.create_text(20, y, anchor="w", text=T(s.title) + (":" if s.text else ""), fill="#F0C766" if s.kind in (BAD, WARN) else "white",
                             font=("Segoe UI", 10, "bold"), tags="said")
        shorten(self, t, wide)
        x = self.bbox(t)[2] + 6
        if s.text and wide - x > 40:
            shorten(self, self.create_text(x, y, anchor="w", text=T(s.text), fill="#D5DFF0", font=("Segoe UI", 10), tags="said"), wide + 20 - x)
        y += 35 + air // 2
        todo = self.app.repairs()
        for size, pad in ((9, 11), (9, 8), (8, 9), (8, 6)):      # the longest language still has to fit beside the picture
            self.delete("tools")
            x = 20
            for key, icon, text, command in todo:
                gold = key == s.helps
                x += lk.pill(self, L, x, y, text, ("Segoe UI Semibold", size), 32, lk.GOLD if gold else C["nav_box"],
                             lk.GOLD_TEXT if gold else "white", navy, "" if gold else "#48659A", "#D9AA45" if gold else C["nav_on"],
                             command, f"do-{key}", "w", icon=icon, icon_fill=lk.GOLD_TEXT if gold else "#F0C766", pad=pad, extra="tools") + 6
            if x - 6 <= wide + 26:
                break
        else:
            self.delete("picture")

    def _ground(self, w, h, sh, W):
        C = self.C

        def make():
            from PIL import Image, ImageDraw, ImageFilter
            s, H = 4, h + 2 * sh
            im = Image.new("RGB", (w, H), C["bg"])
            m = Image.new("L", (w, H), 0)                        # the lower edge of the navy box (30 px reach down)
            big = Image.new("L", (W * 2, 200 * 2), 0)
            ImageDraw.Draw(big).rounded_rectangle([0, 0, W * 2 - 1, 400 - 1], 44, fill=255)
            m.paste(big.resize((W, 200), Image.LANCZOS).crop((14, 170, 14 + w, 200)), (0, 0))
            im.paste(Image.new("RGB", (w, H), C["navy"]), (0, 0), m)
            m = Image.new("L", (w, H), 0)
            ImageDraw.Draw(m).rounded_rectangle([4, 10, w - 5, h + 6], 18, fill=60)
            im.paste(Image.new("RGB", (w, H), "#12294F"), (0, 0), m.filter(ImageFilter.GaussianBlur(6)))
            m = Image.new("L", (w * s, h * s), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, w * s - 1, h * s - 1], 18 * s, fill=255)
            im.paste(Image.new("RGB", (w, h), "#FFFFFF"), (0, 0), m.resize((w, h), Image.LANCZOS))
            return im
        return self.look._keep(("ground", w, h, sh, W, C["navy"], C["bg"]), make)

    def _card(self, x, y, w, h, c: Card) -> None:
        C, L = self.C, self.look
        col, bg, mark, line = {OK: ("green_text", "white", "check", "line"), BAD: ("red_text", "red_bg", "x", "red_bg"),
                               WARN: ("orange_text", "orange_bg", "warn", "orange_bg"),
                               WAIT: ("muted", "white", "refresh", "line")}[c.kind]
        bg, tag, mid = C[bg], f"card{x}", y + h // 2
        self.create_image(x, y, image=L.box(w, h, 12, bg, "#FFFFFF", C[line]), anchor="nw", tags=tag)
        self.create_image(x + 22, mid, image=L.box(28, 28, 9, C["navy"], bg), tags=tag)
        self.create_image(x + 22, mid, image=L.icon(c.icon, 17, "#FFFFFF"), tags=tag)
        self.create_image(x + w - 16, mid, image=L.icon(mark, 15, C[col]), tags=tag)
        for dy, text, size, bold, fill in ((-8, c.name, 8, False, C["text"]), (8, T(c.state), 9, True, C[col])):
            t = self.create_text(x + 43, mid + dy, text=text, fill=fill, anchor="w", tags=tag, font=("Segoe UI", size, "bold") if bold else ("Segoe UI", size))
            shorten(self, t, w - 43 - 27)
        lk.hot(self, tag, lambda: self.app.route("Device Tools", clicked=True))

    def cut(self) -> list[str]:
        """For the tests: texts and buttons that do not fit."""
        bad = overlaps(self) + self.list.cut()
        edge = self.bbox("picture")[0] if self.find_withtag("picture") else self.size[0] - 10
        if self.find_withtag("tools") and self.bbox("tools")[2] > edge:
            bad.append("the buttons reach the picture")
        return bad


class Shortcuts(tk.Canvas):
    """The page Shortcuts: the bank's login pages and our website. The icons come to the desktop by themselves; one that got lost
    comes back with "Add to desktop"."""
    ROW = 76

    def __init__(self, app, look: lk.Look, C: dict, links, on_desktop, add) -> None:
        """links: (picture, name, address). on_desktop(name): True / False, None = this one never gets an icon."""
        super().__init__(app.content, bg=C["bg"], highlightthickness=0, width=200, height=70 + len(links) * self.ROW + 4)
        self.app, self.look, self.C, self.links, self.on_desktop, self.add = app, look, C, links, on_desktop, add
        self.bind("<Configure>", lambda e: self.draw(e.width))

    def draw(self, W: int) -> None:
        if W < 300:
            return
        self.delete("all")
        C, L = self.C, self.look
        self.create_image(0, 0, image=L.box(W, 62, 20, C["navy"], C["bg"]), anchor="nw")
        self.create_text(20, 22, anchor="w", text=T("Shortcuts"), fill="white", font=("Segoe UI", 15, "bold"))
        self.create_text(20, 45, anchor="w", text=T("Open a page here, or put its icon on the desktop."), fill="#D5DFF0", font=("Segoe UI", 9))
        self.create_image(0, 70, image=L.box(W, len(self.links) * self.ROW + 2, 16, "#FFFFFF", C["bg"], C["line"]), anchor="nw")
        font = ("Segoe UI Semibold", 9)
        for i, (pic, name, url) in enumerate(self.links):
            y = 71 + i * self.ROW + self.ROW // 2
            if i:
                self.create_line(1, y - self.ROW // 2, W - 1, y - self.ROW // 2, fill="#EDF2F8")
            self.create_image(18, y, image=L.picture(pic, 44), anchor="w")
            self.create_text(76, y - 10, anchor="w", text=name, fill=C["text"], font=("Segoe UI", 11, "bold"))
            self.create_text(76, y + 10, anchor="w", text=T(LINK_TEXT.get(name, "Bank login")), fill=C["muted"], font=("Segoe UI", 9))
            x = W - 18 - lk.pill(self, L, W - 18, y, T("Open"), font, 28, C["blue"], "white", "#FFFFFF", "", C["blue2"],
                                 lambda u=url: self.app.open_link(u), f"open{i}", "e", 84) - 14
            there = self.on_desktop(name)
            if there:
                t = self.create_text(x, y, anchor="e", text=T("On the desktop"), fill=C["green_text"], font=font, tags=f"there{i}")
                self.create_image(self.bbox(t)[0] - 12, y, image=L.icon("check", 15, C["green_text"]))
            elif there is not None:
                lk.pill(self, L, x, y, T("Add to desktop"), font, 28, "#FFFFFF", C["navy"], "#FFFFFF", "#9DB3D3", C["tint"],
                        self.add, f"add{i}", "e", icon="down", icon_fill=C["navy"])

    cut = overlaps
