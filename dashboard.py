"""The first page: one sentence that says if this PC is ready, the devices right under it, then the Quick Links and the
software: what is installed and what is not. When something does not work, the same place says what to do, with the button for it.
Only what was really asked is shown: until the first answer a device says "Looking…"."""
from __future__ import annotations

import threading
import tkinter as tk
from dataclasses import dataclass, field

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
LINK_H, COLUMNS, ROW = 72, 3, 36              # px of a Quick Link; the software list
CORNER = 78                                  # px at the right that stay free for the B
PERI = ("periservices", "bob-periservices", "boi-periservices")


@dataclass
class Say:
    """What the large box at the top says."""
    title: str
    lines: list[str]
    kind: str = OK
    icon: str = "warn"
    buttons: list[tuple] = field(default_factory=list)       # (text, command)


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

    def ask(self) -> None:
        if self.asking or not self.app.statuses:
            return
        self.asking = True
        have = {i for i, s in self.app.statuses.items() if s.installed}
        mine = {p.id for p in self.app.my_packages()} & have

        def work():
            rd, peri = self.rd, self.peri
            try:
                if not kiosk.in_use():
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
        return Say("Looking at this PC…", ["This takes a few seconds."], WAIT)
    mine = app.my_packages()
    todo = [p for p in mine if app.statuses.get(p.id) and app.statuses[p.id].needs_action]
    new = [p for p in todo if app.statuses[p.id].state == "Not installed"]
    names = lambda pk: ", ".join(p.name for p in pk[:3]) + ("…" if len(pk) > 3 else "")  # noqa: E731
    see = ("See the list", lambda: app.route("Software", clicked=True))
    if new:
        return Say(f"{len(new)} programs to install", [names(new), "BC Cloud installs everything by itself."], BAD, "down",
                   [("Install now", app.install_all), see])
    by_hand = next((p for p in mine if not p.url and p.id in howto.STEPS and app.statuses.get(p.id)
                    and not app.statuses[p.id].installed), None)
    if by_hand:
        return Say(f"{by_hand.name}: not installed", ["It has to be installed by hand. The steps are short."], BAD, "down",
                   [("How to", lambda: howto.show(app, app.colours, by_hand)), see])
    help_ = ("I need help", lambda: app.route("Feedback", clicked=True))
    again = ("Look again", app.look_again)
    state = {c.name: c for c in cards(app, health)}
    peri, morpho = state.get("PeriServices"), state.get("Morpho")
    if peri and peri.kind == BAD:
        return Say("PeriServices is not running", ["SBI Kiosk needs it." if app.bank_key() == "sbi" else "The bank page needs it.",
                                                   "One press starts it again."], BAD, "gear",
                   [("Restart service", lambda: app.run_tool(tools.restart_services, "periservices", then=app.look_again)), help_])
    if morpho and morpho.kind == BAD:
        if health.rd == rdstate.NO_ANSWER:
            return Say("Morpho gives no answer", ["Its software is there but does not answer.", "Fix fingerprint starts it again."],
                       BAD, "finger", [("Fix fingerprint", app.fix_fingerprint), again])
        return Say("Morpho is not ready", ["1. Take its USB cable out and plug it in again.", "2. If that does not help, use another USB port."],
                   BAD, "finger", [again, ("Fix fingerprint", app.fix_fingerprint)])
    for dev in ("mantra", "gps"):
        if app.plugged.get(dev) is False and state.get(T(devices.NAMES[dev]), Card("", "", "", "", OK)).kind == BAD:
            return Say(f"{T(devices.NAMES[dev])}: not connected", ["1. Take its USB cable out and plug it in again.",
                                                                  "2. If that does not help, use another USB port."],
                       BAD, "pin" if dev == "gps" else "finger", [again, help_])
    if todo:
        return Say(f"{len(todo)} updates are ready", [names(todo), "You can go on with your work."], WARN, "down",
                   [("Update", app.install_all), see])
    off = [c.name for c in state.values() if c.kind == WARN]
    if off:
        return Say("You can start your work", [f"Not connected: {', '.join(off)}"])
    if any(c.kind == WAIT for c in state.values()):
        return Say("Looking at this PC…", ["This takes a few seconds."], WAIT)
    return Say("Everything is ready", ["Devices and software are all fine.", "You can start your work."])


class Dash(tk.Canvas):
    def __init__(self, app, look: lk.Look, C: dict, health: Health, links) -> None:
        super().__init__(app.content, bg=C["bg"], highlightthickness=0, width=200, height=200)
        self.app, self.look, self.C, self.health, self.links = app, look, C, health, links
        self.after_id = None
        self.size = (0, 0)
        self.bind("<Configure>", self._sized)

    def _sized(self, e) -> None:
        if (e.width, e.height) != self.size:
            self.size = (e.width, e.height)
            self.draw()

    # ------------------------------------------------------------------ drawing
    def _text(self, x, y, text, size, colour, bold=False, width=0, **kw) -> int:
        """Text from its top left corner. Returns the y of its lower edge."""
        t = self.create_text(x, y, text=text, fill=colour, anchor="nw", width=width,
                             font=("Segoe UI", size, "bold") if bold else ("Segoe UI", size), **kw)
        return self.bbox(t)[3]

    def _hot(self, tag, command, on=None, off=None) -> None:
        self.tag_bind(tag, "<ButtonRelease-1>", lambda e: self.after_idle(command))
        self.tag_bind(tag, "<Enter>", lambda e: (self.config(cursor="hand2"), on and on()))
        self.tag_bind(tag, "<Leave>", lambda e: (self.config(cursor=""), off and off()))

    def draw(self) -> None:
        W, H = self.size
        if W < 300:
            return
        self.delete("all")
        self.config(cursor="")
        C, L = self.C, self.look
        s, cs = say(self.app, self.health), cards(self.app, self.health)
        self.said, self.shown, self.buttons = s, cs, {}
        mine = [p for p in self.app.my_packages() if p.id in self.app.statuses]
        rows = min(-(-len(mine) // COLUMNS), 3)
        hero = max(188, min(232, H - (218 + rows * ROW)))
        self._hero(s, W, hero)
        y = hero - 50                                # the devices lie over the lower edge of the navy box
        w, h, n, gap = W - 28, 124, len(cs), 8
        self.create_image(14, y, image=self._ground(w, h, 14, W), anchor="nw")
        cw = (w - 16 - gap * (max(n, 3) - 1)) // max(n, 3)
        for i, c in enumerate(cs):
            self._card(22 + i * (cw + gap), y + 8, cw, 108, c)
        if not cs:
            self._text(34, y + 50, T("No device is chosen yet."), 10, C["muted"])
        y += h + 14
        self._links(W, y)
        y += LINK_H + 8
        if mine:
            y = self._software(mine, W, H, y)
        self.low = y

    def _software(self, mine, W: int, H: int, y: int) -> int:
        """Every program of this CSP: installed or not. What is missing comes first."""
        C, L, st = self.C, self.look, self.app.statuses
        good = sum(bool(st[p.id].installed) and not st[p.id].needs_action for p in mine)
        t = self.create_text(4, y + 12, anchor="w", fill=C["text"], font=("Segoe UI", 11, "bold"),
                             text=T(f"Software: {good} of {len(mine)} up to date"))
        self.create_text(self.bbox(t)[2] + 14, y + 12, anchor="w", fill=C["navy"], font=("Segoe UI", 10, "bold underline"),
                         text=T("See the list"), tags="list")
        self._hot("list", lambda: self.app.route("Software", clicked=True))
        y += 26

        def look(p):
            s = st[p.id]
            if s.installed and s.needs_action:
                return 1, "warn", "orange_text", T("Update Available")
            if s.installed:
                return 3, "check", "green_text", T("Installed") + ("" if s.installed == "?" else f" {s.installed}")
            return (0, "x", "red_text", T("Not Installed")) if p.url else (2, "x", "muted", T("Not Installed"))
        rows = max(1, min((H - y) // ROW, 3))
        room = rows * COLUMNS
        order = sorted(mine, key=lambda p: look(p)[0])
        more = len(order) - room + 1 if len(order) > room else 0
        cw = (W - CORNER) // COLUMNS                     # the lower right corner belongs to the B
        self.software = {}
        for i, p in enumerate(order[:room - 1] if more else order):
            x, top = 2 + i % COLUMNS * cw, y + i // COLUMNS * ROW
            _, icon, col, text = look(p)
            self.software[p.id] = icon
            self.create_image(x + 10, top + 11, image=L.icon(icon, 17, C[col]), tags="soft")
            self._fit(x + 24, top + 9, p.name, cw - 30, ("Segoe UI Semibold", 9), C["text"])
            self._fit(x + 24, top + 24, text, cw - 30, ("Segoe UI", 8), C[col])
        if more:
            x, top = 2 + (room - 1) % COLUMNS * cw, y + (rows - 1) * ROW
            self.create_text(x + 24, top + 15, anchor="w", text=T(f"{more} more"), fill=C["navy"], tags="soft",
                             font=("Segoe UI", 9, "bold underline"))
        self._hot("soft", lambda: self.app.route("Software", clicked=True))
        return y + rows * ROW

    def _fit(self, x, y, text, width, font, colour) -> None:
        """One line of the software list, shortened with … when it is too long."""
        t = self.create_text(x, y, text=text, anchor="w", font=font, fill=colour, tags="soft")
        while self.bbox(t)[2] - x > width and len(text) > 3:
            text = text[:-1].rstrip()
            self.itemconfig(t, text=text + "…")

    def _hero(self, s: Say, W: int, h: int) -> None:
        C, L, navy = self.C, self.look, self.C["navy"]
        self.create_image(0, 0, image=L.box(W, h, 24, navy, C["bg"]), anchor="nw")
        room = h - 58                                # the devices lie over the lower edge
        x, wide = 24, W - 48
        if s.buttons:
            self.create_image(22, 20, image=L.box(48, 48, 15, "#FFFFFF", navy), anchor="nw")
            self.create_image(46, 44, image=L.icon(s.icon, 28, C["red_text"] if s.kind == BAD else C["orange_text"]))
            x, wide = 84, W - 108
        elif W > 560:
            ph = min(room + 6, 172)
            self.create_image(W - 20, 6, image=L.picture("look_hero.png", round(ph * 1.089), ph), anchor="ne")
            wide -= round(ph * 1.089)
        y = 14 if s.buttons else 22
        y = self._text(x, y, T(s.title), 17 if s.buttons else 21, "white", True, wide) + 1
        for t in s.lines:
            y = self._text(x, y, T(t), 9 if h < 200 else 10 if s.buttons else 12, "#D5DFF0", width=wide)
        y = min(y + 7, room - 36)
        for i, (text, command) in enumerate(s.buttons):
            t = self.create_text(0, 0, text=T(text), font=("Segoe UI Semibold", 10), fill=lk.GOLD_TEXT if not i else "white",
                                 anchor="w", tags=f"b{i}")
            x0, _, x1, _ = self.bbox(t)
            w = x1 - x0 + 40
            look = (lk.GOLD, "#D9AA45", "") if not i else (navy, C["nav_box"], "#8FA5CB")
            pics = [L.box(w, 34, 17, col, navy, look[2]) for col in look[:2]]
            b = self.create_image(x, y, image=pics[0], anchor="nw", tags=f"b{i}")
            self.coords(t, x + 20, y + 17)
            self.tag_raise(t)
            self._hot(f"b{i}", command, lambda b=b, p=pics: self.itemconfig(b, image=p[1]),
                      lambda b=b, p=pics: self.itemconfig(b, image=p[0]))
            self.buttons[text] = command
            x += w + 10

    def _links(self, W: int, y: int) -> None:
        C, L = self.C, self.look
        n, gap = len(self.links), 10
        tw = min((W - gap * (n - 1)) // max(n, 1), 330)
        for i, (pic, label, url) in enumerate(self.links):
            x, tag = i * (tw + gap), f"link{i}"
            base, hot = (C["tint"], C["tint2"]) if not i else ("#FFFFFF", C["soft"])
            pics = [L.box(tw, LINK_H, 16, col, C["bg"], C["line"]) for col in (base, hot)]
            b = self.create_image(x, y, image=pics[0], anchor="nw", tags=tag)
            self.create_image(x + 12, y + 12, image=L.picture(pic, 48), anchor="nw", tags=tag)
            self.create_text(x + 70, y + 27, text=label, fill=C["text"], anchor="w", tags=tag,
                             font=("Segoe UI", 13 if not i else 11, "bold"))
            self.create_text(x + 70, y + 48, text=T(LINK_TEXT.get(label, "Bank login")), fill=C["muted"], anchor="w", tags=tag,
                             font=("Segoe UI", 9))
            self.create_image(x + tw - 18, y + 36, image=L.icon("arrow", 16, C["navy"]), tags=tag)
            self._hot(tag, lambda u=url: self.app.open_link(u), lambda b=b, p=pics: self.itemconfig(b, image=p[1]),
                      lambda b=b, p=pics: self.itemconfig(b, image=p[0]))

    def _ground(self, w, h, sh, W):
        C = self.C

        def make():
            from PIL import Image, ImageDraw, ImageFilter
            s, H = 4, h + 2 * sh
            im = Image.new("RGB", (w, H), C["bg"])
            m = Image.new("L", (w, H), 0)                        # the lower edge of the navy box (50 px reach down)
            big = Image.new("L", (W * 2, 200 * 2), 0)
            ImageDraw.Draw(big).rounded_rectangle([0, 0, W * 2 - 1, 400 - 1], 48, fill=255)
            m.paste(big.resize((W, 200), Image.LANCZOS).crop((14, 150, 14 + w, 200)), (0, 0))
            im.paste(Image.new("RGB", (w, H), C["navy"]), (0, 0), m)
            m = Image.new("L", (w, H), 0)
            ImageDraw.Draw(m).rounded_rectangle([6, 16, w - 7, h + 6], 22, fill=60)
            im.paste(Image.new("RGB", (w, H), "#12294F"), (0, 0), m.filter(ImageFilter.GaussianBlur(6)))
            m = Image.new("L", (w * s, h * s), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, w * s - 1, h * s - 1], 22 * s, fill=255)
            im.paste(Image.new("RGB", (w, h), "#FFFFFF"), (0, 0), m.resize((w, h), Image.LANCZOS))
            return im
        return self.look._keep(("ground", w, h, sh, W, C["navy"], C["bg"]), make)

    def _card(self, x, y, w, h, c: Card) -> None:
        C, L = self.C, self.look
        col, bg, mark, line = {OK: ("green_text", "white", "check", "line"), BAD: ("red_text", "red_bg", "x", "red_bg"),
                               WARN: ("orange_text", "orange_bg", "warn", "orange_bg"),
                               WAIT: ("muted", "white", "refresh", "line")}[c.kind]
        bg, tag = C[bg], f"card{x}"
        self.create_image(x, y, image=L.box(w, h, 16, bg, "#FFFFFF", C[line]), anchor="nw", tags=tag)
        self.create_image(x + 12, y + 11, image=L.box(34, 34, 11, C["navy"], bg), anchor="nw", tags=tag)
        self.create_image(x + 29, y + 28, image=L.icon(c.icon, 20, "#FFFFFF"), tags=tag)
        self.create_image(x + w - 20, y + 27, image=L.icon(mark, 18, C[col]), tags=tag)
        self.create_text(x + 13, y + 57, text=c.name, fill=C["text"], anchor="w", font=("Segoe UI", 9), tags=tag)
        self.create_text(x + 13, y + 76, text=T(c.state), fill=C[col], anchor="w", font=("Segoe UI", 11, "bold"), tags=tag)
        self.create_text(x + 13, y + 95, text=T(c.note), fill=C["muted"], anchor="w", font=("Segoe UI", 8), tags=tag)
        self._hot(tag, lambda: self.app.route("Device Tools", clicked=True))

    def cut(self) -> list[str]:
        """For the tests: texts that leave their box, or run into the next one."""
        W, H = self.size
        bad, boxes = [], [(self.itemcget(i, "text"), self.bbox(i)) for i in self.find_all() if self.type(i) == "text"]
        for t, b in boxes:
            if b[2] > W or b[3] > H:
                bad.append(f"'{t}' leaves the page")
        for i, (t, b) in enumerate(boxes):
            for t2, b2 in boxes[i + 1:]:
                if min(b[2], b2[2]) - max(b[0], b2[0]) > 2 and min(b[3], b2[3]) - max(b[1], b2[1]) > 5:
                    bad.append(f"'{t}' and '{t2}' lie on each other")
        for tag in [f"link{i}" for i in range(len(self.links))]:
            texts = [self.bbox(i)[2] for i in self.find_withtag(tag) if self.type(i) == "text"]
            arrow = self.bbox(self.find_withtag(tag)[-1])[0]
            if max(texts) > arrow:
                bad.append(f"{tag}: the text reaches the arrow")
        for c in (i for i in self.find_all() if self.type(i) == "image" and self.gettags(i) and self.gettags(i)[0].startswith("card")):
            tag, b = self.gettags(c)[0], self.bbox(c)
            if b[2] - b[0] > 100 and any(self.bbox(i)[2] > b[2] - 4 for i in self.find_withtag(tag) if self.type(i) == "text"):
                bad.append(f"{tag}: a text is wider than its card")
        return bad
