"""
BC Cloud - Software & Device Management for SBI BC (and other bank) kiosks.
Same look as V24.1, with the fixed V25 update engine (updater.py) and repair tools (tools.py).

Build:  pyinstaller --noconfirm BC_Cloud.spec   (see build.bat / GitHub Actions)
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import NamedTuple
import tkinter as tk
from tkinter import ttk, messagebox

import updater as up
import palette
import look
import dashboard
import rating
import remoteinstall
import repair
import tools
import auth
import lockui
import msgviews
import notifystyles
import kiosk
import desklinks
import installguard
import installhelp
import videomsg
import checks
import lang
from lang import T
import svcwatch
import runtimes
import iwinnac
import morphocert
import kioskask
import kioskgate
import known
import howto
import devices
import plqprinter
import plqsetup

DEVELOPER = "Bharath Kumar"
FULL_H = 604                                 # height of the window; on a lower screen the bar at the foot is left out
CHECK_EVERY_MS = 10 * 60 * 1000              # re-check the update list (new BC Cloud, drivers) every 10 minutes
VERIFY_EVERY_S = 60 * 60                     # full login re-check with the server at most once an hour
RESUME_AGAIN_S = 20                           # no internet at the start: try the saved login again this often
MESSAGES_EVERY_MS = 3 * 60 * 1000            # look for new admin messages every 3 minutes
CLOSE_AFTER_MS = 5000                        # the window of an installation that went well closes by itself
PLUG_CHECK_MS = 15000                        # was a device plugged in or out?
REPEAT_CHECK_MS = 5000                       # is a repeating message due again?

KIOSK_URLS = {
    "SBI Kiosk (NEW)": "https://fi.sbi.bank.in/unifyapp/login/",
    "SBI Kiosk (OLD)": "https://kiosk.sbi.bank.in/",
    "DIGIPAY (Web Portal)": "https://digipayweb.csccloud.in/",
    "DIGIPAY (Agent Portal)": "https://agent.paycsc.in/",
    "DIGIPAY (Agent2 Portal)": "https://agent2.paycsc.in/",
    "PNB Bank Kiosk": "https://bcportal.pnbfikiosk.pnb.bank.in/kiosk/bclogin#page-top",
    "Bank of Baroda Kiosk": "https://fig.bankofbaroda.in/start.do?usertype=agent&language=E&stChannelId=1",
    "Bank of India Kiosk": "https://fi.bankofindia.bank.in/start.do?usertype=agent&language=E&stChannelId=1",
    "IDBI Bank Kiosk": "https://kbs.idbi.bank.in/kiosk3/bclogin#page-top",
    "Union Bank Kiosk": "https://fiservices2.unionbankofindia.co.in:9511/kiosk/bclogin#page-top",
    "HDFC Bank Kiosk": "https://agentapp.ddp.hdfcbank.com/ddp-agent-portal/ddp/login",
    "Axis Bank Kiosk": "https://cscaxiskbs.in/",
}
SBI_KIOSKS = (KIOSK_URLS["SBI Kiosk (NEW)"], KIOSK_URLS["SBI Kiosk (OLD)"])    # these need PeriServices and the RD service
QUICK_LINKS = (
    ("link_sbikiosk.png", "SBI Kiosk", "https://fi.sbi.bank.in/unifyapp/login/"),
    ("link_bc.png", "BC Cloud", "https://www.bccloud.in/"),
    ("link_b.png", "SBI BC Portal", "http://sbibc.csccloud.in/vle/login.jsp"),
)
# Quick Links and desktop icons of the other banks. BOI: /login.do is its logged-out page, which closes the window.
BANK_LINKS = {
    "bob": (("link_bobkiosk.png", "BOB Kiosk", KIOSK_URLS["Bank of Baroda Kiosk"]), QUICK_LINKS[1]),
    "pnb": (("link_pnbkiosk.png", "PNB Kiosk", KIOSK_URLS["PNB Bank Kiosk"]), QUICK_LINKS[1]),
    "idbi": (("link_idbikiosk.png", "IDBI Kiosk", KIOSK_URLS["IDBI Bank Kiosk"]), QUICK_LINKS[1]),
    "boi": (("link_boikiosk.png", "BOI Kiosk", KIOSK_URLS["Bank of India Kiosk"]), QUICK_LINKS[1]),
}
# Apps for the agent's Android phone, from the software page of bccloud.in. Only a link: never counted as software of
# this PC, and never opened by BC Cloud itself.
PHONE_APPS = {
    "idbi": (("i-locator", "https://drive.google.com/uc?export=download&id=1kAid_H7yymWnArqseJWAy1D65Dq2O8fh"),),
}
ALL_LINKS = tuple(dict.fromkeys(QUICK_LINKS + tuple(x for links in BANK_LINKS.values() for x in links)))
# What a bank's login page asks for on the PC. "rd" = the RD service of any fingerprint device.
LOGIN_NEEDS = {
    "sbi": ("ch341", "periservices", "rd"),
    "bob": ("bob-periservices", "rd"),
    "boi": ("ch341", "boi-periservices", "rd"),       # its login page: only with a GPS device since 1 December 2026
    "pnb": ("pnb-iwinnac", "rd"),
    "idbi": ("idbi-iwinnac", "rd"),
}
ADMIN_BANK_FILE = up.ROOT / "admin_bank.json"      # the bank RD looks at (only with the admin's User ID)
# The website is a Quick Link inside BC Cloud only: on the desktop its icon was mixed up with the app's own icon.
NO_DESKTOP_ICON = ("link_bc.png",)

C = dict(palette.SBI)                              # changed in place to the colours of the bank (App._follow_bank)
NAV = (("home", "Dashboard"), ("down", "Software"), ("chip", "Drivers"), ("mail", "Notifications"), ("tool", "Device Tools"),
       ("globe", "Browser & Cookies"), ("check", "System Check"), ("user", "Profile"), ("link", "Shortcuts"), ("star", "Feedback"),
       ("gear", "Settings"), ("info", "About"))          # icon (look.py), page
# About page, when the update list has no "about" of its own (the list can change these without a new BC Cloud)
# "started" is empty until the maker confirms the date: its box is then left out
ABOUT = {"started": "", "users": "460+", "updates": 58}
GROUP_ICONS = {"GPS device": "pin", "Passbook printer": "print", "Iris device": "globe", "Micro ATM": "chip", "Fingerprint device": "finger"}
# Morpho RD service: is this serial number whitelisted and until when, and paying for the next period
VERSIONS_URL = "https://bharathkumar60.github.io/BC-Cloud/admin.html#versions"      # opens after the admin login
RD_VALIDITY_URL = "https://rdserviceonline.com/pages/172iserialvalidatenumber"
RD_RENEW_URL = "https://rdserviceonline.com/products/rd-service-device-whitelisting"
DEVICE_PAGES = {"GPS Device": ("ch341", "gps"), "Morpho RD": ("l1rd", "l1rd"),
                "MorphoAgent": ("morphoagent", "morphoagent"), "PeriServices": ("periservices", "periservices"),
                "Mantra RD": ("mantra-l1rd", "mantra-l1rd")}
STATUS_TEXT = {"Up to date": "Up to date", "Newer than server": "Up to date", "Update available": "Update Available",
               "Not installed": "Not Installed", "No download link yet": "Coming soon"}


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def set_app_id() -> None:
    """Own taskbar identity, so Windows shows the BC Cloud logo and not the Tk feather."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BharathKumar.BCCloud")
    except Exception:
        pass


def set_window_icon(win) -> None:
    """Window + taskbar icon from BC_Cloud.ico (small and big sizes set straight on the Windows handle)."""
    ico = str(resource_path("BC_Cloud.ico"))
    try:
        win.iconbitmap(default=ico)
    except Exception:
        pass
    if os.name != "nt":
        return
    try:
        import ctypes
        u32 = ctypes.windll.user32
        u32.LoadImageW.restype = ctypes.c_void_p
        u32.GetParent.restype = ctypes.c_void_p
        u32.SendMessageW.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p)
        win.update_idletasks()
        hwnd = u32.GetParent(ctypes.c_void_p(win.winfo_id())) or win.winfo_id()
        sizes = ((0, u32.GetSystemMetrics(49) or 16), (1, u32.GetSystemMetrics(11) or 32))
        for kind, size in sizes:                             # ICON_SMALL, ICON_BIG at this PC's DPI
            h = u32.LoadImageW(None, ico, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            if h:
                u32.SendMessageW(hwnd, 0x80, ctypes.c_void_p(kind), ctypes.c_void_p(h))  # WM_SETICON
    except Exception:
        pass


def load_image(name: str, shrink: int = 1):
    try:
        img = tk.PhotoImage(file=str(resource_path(name)))
        return img.subsample(shrink, shrink) if shrink > 1 else img
    except Exception:
        return None


class SoftRow(NamedTuple):
    """One line of the software list (dashboard.SoftList)."""
    pkg: up.Package
    here: str
    new: str
    state: str
    kind: str                                # ok / upd / bad, "" = not known yet
    action: str


class App(tk.Tk):
    def __init__(self, hidden: bool = False) -> None:
        super().__init__()
        self.hidden = hidden                       # True = running only as the icon by the clock
        self.tray = None
        if hidden:
            self.withdraw()
        self.title("BC Cloud")
        self.icon = load_image("link_bc.png")
        set_window_icon(self)
        self.update_idletasks()
        w, h = 960, min(FULL_H, max(560, self.winfo_screenheight() - 90))
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        y = max(0, min((self.winfo_screenheight() - h) // 2, self.winfo_screenheight() - h - 80))   # above the taskbar
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.resizable(False, False)                  # one size, no maximise: every page is made for it
        self.configure(bg=C["bg"])
        self.logo = load_image("bc_cloud_logo.png", 2)
        self.colours = C
        self.look = look.Look(self, resource_path("look_icons.png").parent)
        self.health = dashboard.Health(self, self._health_changed)
        self.dash: dashboard.Dash | None = None

        self.log_path = up.setup_logging()
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.busy = False
        self.manifest: up.Manifest | None = None
        self.statuses: dict[str, up.Status] = {}
        self.damaged: list[str] = []                 # ids of software that is installed but cannot work (repair.py)
        self.login_have: dict[str, bool] = {}        # LOGIN_NEEDS id -> is it on this PC
        self.page = "Dashboard"
        self.selected: set[str] = set()              # package ids ticked in the software list
        self.soft_top = 0                            # its first row on the screen
        self.bank = tk.StringVar(value="sbi")
        self._bank_for = "sbi"                       # the bank self.bank was last set for
        self.install_win: tk.Toplevel | None = None
        self.session: auth.Session | None = None
        self._login_checked = False                # the saved login was checked (or refused) at start-up
        self.lock_url = auth.lock_url({})          # remembered from an earlier start, "" = lock not switched on yet
        self.messages: list = auth.cached_messages()
        self._repeat_at: dict[str, float] = {}       # when each message was last on the screen
        self.after(REPEAT_CHECK_MS, self._repeat_messages)
        self.overlay: lockui.LoginOverlay | None = None
        self.notice: lockui.NoticeOverlay | None = None    # "I agree", once on every PC
        self.rate: rating.Question | None = None     # the star rating over the window
        self.plq: plqsetup.Question | None = None    # BOB: set the PLQ-35 printer by hand
        self._plq_busy, self._plq_next = False, 0.0
        self._rate_draft: dict = {}
        self._fb_draft: dict = {}                    # the Feedback page: what is typed and not sent yet
        self._fb_form: rating.Form | None = None
        self._fb_thanks = False
        self._just_installed = False
        self.msg_win: tk.Toplevel | None = None

        self.check_rows: list | None = None          # System Check results, None = not checked yet
        self.checking = False
        self._status = ("Ready", "green")
        self.update_card: tk.Frame | None = None

        self.gate = kioskgate.Gate(self, C, lambda: kioskgate.for_bank(self.bank_name()) and not self.is_admin() and
                                   (load_kiosk_cfg() or {}).get("need_services") is not False)
        self.ask_kiosk = kioskask.Ask(self, C)       # restart PeriServices and Morpho? only when one is not ready
        self.remote = remoteinstall.Remote(self, C)  # "Install now" of the admin page
        self.plugged: dict[str, bool] = {}           # devices.look()
        self._follow_bank()                          # the colours of the saved login, before anything is drawn
        self._styles()
        self._shell()
        self.after(3000, self._plug_tick)
        self.after(4000, self._health_tick)
        self.refresh_bell()
        if self.lock_url:
            self.show_login(checking=True)
            threading.Thread(target=self._resume_login, daemon=True).start()
        threading.Thread(target=register_background_check, daemon=True).start()
        self.route("Dashboard")
        self.after(100, self._pump)
        self.after(400, self._periodic_check)
        self.after(MESSAGES_EVERY_MS, self._periodic_messages)
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        self._start_tray()
        if os.name == "nt":
            kiosk.start_proxy(load_kiosk_cfg)        # blocked sites in the SBI Kiosk window are refused here
            threading.Thread(target=desklinks.watch, args=(self._icon_allowed, self._icon_denied, self._open_icon),
                             daemon=True, name="desktop-icons").start()
            self.after(5000, self._kiosk_tick)
        svcwatch.start(self)                         # starts stopped PeriServices / RD services again
        morphocert.start(self)                       # Morpho: old certdata, only if the update list says so
        known.start(self)                            # known problems: found and cleared by themselves
        failed = up.take_failed_update()             # the last update did not start and this one was put back
        if failed:
            auth.queue_event("repair", "BC Cloud update", str(failed.get("version", "")), False, f"Old BC Cloud put back: {failed.get('why', '')}")
        runtimes.start(self)                         # Microsoft Visual C++, where bank software fails without it
        iwinnac.start(self)                          # PNB, IDBI: the ✓ of iWinNAC on the login page
        self.remote.start()
        self.after(1000, self._watch_show_flag)
        self.after(60000, self._rate_from_tray)
        self.after(45000, self._plq_tick)
        self._beat = time.time()
        threading.Thread(target=self._message_watchdog, daemon=True, name="message-watchdog").start()
        self.after(5000, self._sweep_message_screen)

    # ------------------------------------------------------------------ icon by the clock (tray)
    def _start_tray(self) -> None:
        """BC Cloud icon near the clock. Closing the window only hides it there, so updates and
        admin messages keep coming. Clicking the icon opens the window again."""
        if os.name != "nt":
            return
        try:
            import pystray
            from PIL import Image
            img = Image.open(resource_path("link_bc.png"))
            menu = pystray.Menu(pystray.MenuItem("Open BC Cloud", lambda: self.events.put(("call", self.show_window)),
                                                 default=True))
            self.tray = pystray.Icon("BC Cloud", img, "BC Cloud is running", menu)
            self.tray.run_detached()
        except Exception as e:  # noqa: BLE001
            up.log.warning("tray icon: %s", e)
            self.tray = None

    def hide_to_tray(self) -> None:
        if self.tray is None:
            self.iconify()                         # no tray icon: minimise instead of closing
            return
        self.withdraw()
        self.hidden = True
        if not getattr(self, "_told_tray", False):
            self._told_tray = True
            try:
                self.tray.notify(T("BC Cloud keeps running here and will tell you about updates. "
                                   "Click this icon to open it."), "BC Cloud")
            except Exception:  # noqa: BLE001
                pass

    def show_window(self, _=None) -> None:
        self.hidden = False
        self.deiconify()
        self.state("normal")
        self.lift()
        self.attributes("-topmost", True)
        self.after(300, lambda: self.attributes("-topmost", False))
        self.focus_force()
        self.after(900, self.first_questions)

    def _sweep_message_screen(self) -> None:
        """Every 5 s: a message screen still there well after its countdown is removed (it must never trap the CSP)."""
        try:
            since = lockui.FS_STATE["open_since"]
            late = since and time.time() - since > lockui.FS_STATE["limit"] + 10
            for w in self.winfo_children():
                if isinstance(w, tk.Toplevel) and w.title() == "BC Cloud message" and (late or not since):
                    up.log.warning("message screen still open after its time: removing it")
                    try:
                        w.withdraw()
                    finally:
                        w.destroy()
            if late or (not since and getattr(self, "fs_open", False)):
                lockui.FS_STATE["open_since"] = 0.0
                self.fs_open = False
        except Exception as e:  # noqa: BLE001
            up.log.warning("message sweep: %s", e)
        self.after(5000, self._sweep_message_screen)

    def _message_watchdog(self) -> None:
        """Thread: if BC Cloud stops responding while a message covers the screen, the CSP could not close it.
        Then start a fresh BC Cloud (the message counts as shown, so it does not come back) and end this one."""
        while True:
            time.sleep(2)
            since = lockui.FS_STATE["open_since"]
            if not since or time.time() - since < lockui.FS_STATE["limit"] + 5:
                continue
            if time.time() - self._beat < 20:
                continue
            up.log.warning("BC Cloud stopped responding with a message on screen: restarting it")
            try:
                if getattr(sys, "frozen", False):
                    subprocess.Popen([sys.executable, "--tray", "--after-update"], close_fds=True,
                                     env=up.child_env(), cwd=str(Path(sys.executable).parent))
            except OSError as e:
                up.log.warning("restart: %s", e)
            os._exit(3)

    def _watch_show_flag(self) -> None:
        """Someone double-clicked the desktop icon while BC Cloud was already running: show this window."""
        try:
            if SHOW_FLAG.exists():
                SHOW_FLAG.unlink()
                self.show_window()
        except OSError:
            pass
        self.after(700, self._watch_show_flag)

    def destroy(self) -> None:
        self._stop_tray()                          # the tray icon thread would keep the process alive
        super().destroy()

    def _stop_tray(self) -> None:
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:  # noqa: BLE001
                pass
            self.tray = None

    # ------------------------------------------------------------------ shell
    def _styles(self) -> None:
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Horizontal.TProgressbar", troughcolor=C["tint2"], background=C["blue"], borderwidth=0, thickness=8,
                    bordercolor=C["tint2"], lightcolor=C["blue"], darkcolor=C["blue"])
        s.configure("Treeview", rowheight=26, font=("Segoe UI", 9), background="white", fieldbackground="white",
                    foreground=C["text"], borderwidth=0, bordercolor="white", lightcolor="white", darkcolor="white")
        s.configure("Treeview.Heading", font=("Segoe UI Semibold", 9), background=C["note"],
                    foreground=C["text"], relief="flat")
        s.map("Treeview", background=[("selected", C["tint2"])], foreground=[("selected", C["text"])])

    def _shell(self) -> None:
        self.configure(bg=C["bg"])
        self.header = header = tk.Frame(self, bg="white", height=54)
        header.pack(fill="x", padx=10, pady=(10, 0))
        header.pack_propagate(False)
        tk.Label(header, image=self.look.picture("look_logo.png", 164), bg="white").pack(side="left", padx=(18, 14))
        self.bank_btn = tk.Menubutton(header, bg=C["blue"], fg="white", activebackground=C["blue2"], activeforeground="white",
                                      font=("Segoe UI Semibold", 11), padx=12, pady=5, cursor="hand2", relief="flat", bd=0)
        self.bank_btn["menu"] = tk.Menu(self.bank_btn, tearoff=0, font=("Segoe UI", 11), bg="white", fg=C["text"],
                                        activebackground=C["blue"], activeforeground="white")
        self.look.corners(self.bank_btn, 9, C["blue"], "white")
        header.bind("<Configure>", lambda e: self._header_room())

        def small(icon, command, **kw):
            return tk.Button(header, image=self.look.icon(icon, 20, C["navy"]), command=command, bg="white", fg=C["red_text"], bd=0,
                             activebackground="white", relief="flat", highlightthickness=0, cursor="hand2", **kw)
        small("refresh", self.check_now).pack(side="right", padx=(6, 18))
        self.bell_btn = small("bell", lambda: (self.open_messages(), self.poll_messages()), compound="left",
                              font=("Segoe UI Semibold", 9))
        self.bell_btn.pack(side="right", padx=6)
        self.lang_sw = look.Switch(header, self.look, lang.LANGS, lang.current(), C, self.set_language)
        self.lang_sw.pack(side="right", padx=(0, 6))
        self.user_btn = small("user", lambda: self.route("Profile", clicked=True), compound="left", font=("Segoe UI Semibold", 9))
        self.user_btn.config(fg=C["navy"], image=self.look.icon("user", 16, C["navy"]))
        self.top_status = look.Pill(header, self.look, ("Segoe UI Semibold", 9))
        self.top_status.pack(side="right", padx=(8, 10))
        self.look.corners(header, 18, "white", C["bg"])

        self.foot = look.Foot(self, self.look, C, f"{T('Developed by')} {DEVELOPER}", T(f"Version {up.DISPLAY_VERSION}"))
        self.body = body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)
        self.side = side = look.Side(body, self.look, C)
        side.pack(side="left", fill="y", padx=(10, 0), pady=10)
        self.nav: dict[str, look.Item] = {
            name: side.add(icon, T(name), lambda n=name: self.route(n, clicked=True)) for icon, name in NAV}
        self.content = tk.Frame(body, bg=C["bg"])
        self.content.pack(side="right", fill="both", expand=True, padx=(12, 10), pady=10)
        self._bank_labels()
        body.bind("<Configure>", lambda e: self._foot_room())
        self._foot_room()

    def _foot_room(self) -> None:
        """The bar at the foot, where the window is high enough for it."""
        h = self.winfo_height()
        there = bool(self.foot.winfo_manager())
        if h > 100 and (h >= FULL_H) != there:
            if there:
                self.foot.pack_forget()
            else:
                self.foot.pack(side="bottom", fill="x", padx=10, pady=(0, 10), before=self.body)

    def repairs(self) -> list[tuple]:
        """The buttons at the top of the first page: what this bank's PC really has. (key, icon, text, command)"""
        ids = up_ids(self.my_packages())
        rd = next((i for i in ("l1rd", "mantra-l1rd") if i in ids), "")
        out = [("cookies", "broom", T("Clear cookies"), self.clear_cookies)]
        if rd == "l1rd" and morphocert.for_this_bank():
            out.append(("finger", "finger", T("Fix fingerprint"), self.fix_fingerprint))
        if any(i.endswith("periservices") for i in ids):
            out.append(("peri", "gear", T("Restart PeriServices"),
                        lambda: self.run_tool(tools.restart_services, "periservices", then=self.look_again)))
        if rd:
            out.append(("rd", "refresh", T("Restart RD"), lambda: self.run_tool(tools.restart_services, rd, then=self.look_again)))
        return out + [("install", "down", T("Install all"), self.install_all)]

    # ------------------------------------------------------------------ is everything ready? (dashboard.py)
    def _health_tick(self) -> None:
        if self.page == "Dashboard" and not self.locked() and not self.busy and self.winfo_viewable():
            self.health.ask()
        self.after(dashboard.ASK_EVERY_MS, self._health_tick)

    def _health_changed(self) -> None:
        if self.page == "Dashboard":
            self.route("Dashboard")

    def look_again(self) -> None:
        """The button "Look again": the devices and services once more, now."""
        self.health.rd = self.health.peri = None
        self.plugged = devices.look(up_ids(self.my_packages()))
        self.health.ask()
        self._health_changed()

    def bank_name(self) -> str:
        """The bank of the logged-in KO code, as the login server gives it (SBI until someone logs in).
        While BC Cloud is still starting, the saved login tells it: a desktop icon can be clicked before that."""
        s = self.session or auth.load()
        return admin_bank(s) or (s.bank if s else "").strip().upper() or "SBI"

    def is_admin(self) -> bool:
        """RD's own User ID, as the login server says (the saved login while BC Cloud is still starting)."""
        s = self.session or auth.load()
        return bool(s and s.admin)

    def bank_key(self) -> str:
        return up.bank_id(self.manifest, self.bank_name())

    def device_package(self, pid: str) -> up.Package | None:
        """The package of a Device Tools card. PeriServices: each bank has its own; None = this bank has none."""
        return next((p for p in self.packages(self.bank_key()) if p.id == pid
                     or (pid == "periservices" and p.id.endswith("-periservices"))), None)

    def bank_title(self) -> str:
        return next((b.get("name", b["id"]) for b in (self.manifest.banks if self.manifest else [])
                     if b["id"] == self.bank_key()), self.bank_name())

    def pick_bank(self, bank: str) -> None:
        """Only for the admin's User ID: look at BC Cloud as a CSP of this bank sees it."""
        if not self.is_admin() or bank == self.bank_key():
            return
        try:
            ADMIN_BANK_FILE.write_text(json.dumps({"bank": bank}), encoding="utf-8")
        except OSError as e:
            up.log.warning("admin bank: %s", e)
        self.selected.clear()
        self.check_rows = None
        self._bank_labels()
        self.route(self.page)
        threading.Thread(target=make_quick_link_shortcuts, daemon=True).start()

    def login_needs(self) -> list[tuple[str, bool]]:
        """What the login page of this bank asks for, and whether it is on this PC. Empty: not known yet."""
        if not self.login_have or not self.manifest:
            return []
        names = {p.id: p.name for p in self.manifest.packages} | {"rd": "Fingerprint RD Service"}
        return [(names[i], self.login_have.get(i, False)) for i in LOGIN_NEEDS.get(self.bank_key(), ()) if i in names]

    def _follow_bank(self) -> None:
        """The software list is always the one of the logged-in KO code's own bank."""
        key = self.bank_key()
        if key != self._bank_for:
            self._bank_for = key
            self.bank.set(key)
            if C != palette.of(key):
                C.update(palette.of(key))
                if hasattr(self, "nav"):             # not at the start: the window is drawn after this
                    self._styles()
                    self._draw_again()
            if self.manifest and self._bank_versions(key) and not self.busy:
                self.after_idle(self.check_now)          # compare this PC with the versions of that bank
            if self.statuses and not self.busy:
                self._show_pending()

    def _bank_versions(self, bank: str) -> bool:
        s = self.session or auth.load()
        if not up.apply_bank(self.manifest, bank):
            return False
        up.apply_testers(self.manifest, s.user_id if s else "")
        return True

    def _bank_labels(self) -> None:
        self._follow_bank()
        self._bank_picker()

    def _bank_picker(self) -> None:
        """Only for the admin: the bank to look at, in the top bar next to the logo, on every page."""
        if not (self.is_admin() and self.session and self.manifest):
            self.bank_btn.pack_forget()
            return
        menu = self.nametowidget(self.bank_btn["menu"])
        menu.delete(0, "end")
        for b in self.manifest.banks:
            menu.add_command(label=("✓  " if b["id"] == self.bank_key() else "     ") + b.get("name", b["id"]),
                             command=lambda i=b["id"]: self.after_idle(self.pick_bank, i))
        self.bank_btn.config(text=f"{T('Bank:')} {self.bank_title()}  ▾")
        self.bank_btn.pack(side="left", padx=(0, 8))

    def _header_room(self) -> None:
        """A long status and the admin's bank list: then the KO code leaves the top bar (it is also in Profile)."""
        def need():
            total = 0
            for w in self.header.winfo_children():
                if w.winfo_manager() == "pack":
                    pad = w.pack_info()["padx"]
                    total += w.winfo_reqwidth() + (sum(pad) if isinstance(pad, tuple) else 2 * int(pad))
            return total + 4
        width = self.header.winfo_width()
        if width < 100:                                # not on the screen yet
            return
        if self.session and not self.user_btn.winfo_manager():
            self.user_btn.pack(side="right", padx=(0, 10), after=self.lang_sw)
        if self.session:
            self._user_text()
            if need() > width:                         # first the name goes, then the whole button
                self._user_text(False)
        if need() > width:
            self.user_btn.pack_forget()

    def _rd_links(self, parent, port: bool = False) -> None:
        """Small, at the Morpho device: is its RD service still valid, and paying for the next period."""
        links = tk.Frame(parent, bg="white")
        links.pack(anchor="w", padx=(10, 0))
        todo = [("Check validity", lambda: webbrowser.open(RD_VALIDITY_URL)), ("Renew", lambda: webbrowser.open(RD_RENEW_URL))]
        if port:                                             # its place in the row of buttons went to Fix fingerprint
            todo.append(("Allow port 11100", lambda: self.run_tool(tools.allow_morpho_port)))
        for text, fn in todo:
            tk.Button(links, text=T(text), command=fn, bg="white", fg=C["blue"], bd=0,
                      font=("Segoe UI", 8, "underline"), cursor="hand2", padx=4, pady=0,
                      activebackground="white").pack(side="left")

    def _plug_line(self, parent, items: list[up.Package], wrap: int = 200, **pack) -> None:
        """● Connected / ● Not connected, for the devices of these packages that this CSP uses."""
        mine = {p.id for p in self.my_packages()}
        both = [d for d in dict.fromkeys(devices.OF.get(p.id) for p in items if p.id in mine) if d in self.plugged]
        if not both:
            return
        box = tk.Frame(parent, bg=parent["bg"])
        box.pack(**pack)
        for d in both:
            on = self.plugged[d]
            t = self.mark(box, ("Connected" if on else "Not connected") if len(both) == 1 else devices.NAMES[d], "ok" if on else "bad", 9)
            t.config(wraplength=wrap, justify="left")
            t.pack(anchor="w")

    def _plug_tick(self) -> None:
        plugged = devices.look(up_ids(self.my_packages()))
        auth.device_report = devices.for_server(plugged)
        if plugged != self.plugged:
            self.plugged = plugged
            if self.page in ("Dashboard", "Profile", "Drivers"):
                self.route(self.page)
        self.after(PLUG_CHECK_MS, self._plug_tick)

    def set_language(self, code: str) -> None:
        """English / Telugu: draw everything again in that language, on the page the agent is on."""
        if code == lang.current():
            return
        lang.choose(code)
        self._draw_again()

    def _draw_again(self) -> None:
        """The whole window once more, after another language or another bank's colours."""
        for w in (self.header, self.body, self.foot):
            w.destroy()
        self._shell()
        self.set_status(*self._status)
        self._show_user()
        self.refresh_bell()
        self.route(self.page)
        if self.overlay:
            keep = self.overlay.keep()
            self.overlay.destroy()
            self.overlay = lockui.LoginOverlay(self, dict(palette.SBI), self.logo, resource_path("bc_cloud_logo.png"))
            self.overlay.restore(keep)
        if self.notice:
            self._show_notice()
        if self.rate:
            self.ask_rating()
        if self.plq:
            self._plq_ask()
        if self.update_card is not None:
            self.show_update_card(*self._upd_args)

    def clear(self) -> None:
        for w in self.content.winfo_children():
            w.destroy()
        self.dash = None
        self.after_idle(self._finish_page)

    def _finish_page(self) -> None:
        """After a page is drawn: round corners."""
        if not self.content.winfo_exists():
            return
        self.look.soften(self.content, C["blue"])
        for w in (self.overlay, self.notice, self.rate, self.plq):
            if w:
                self.look.soften(w, palette.SBI["blue"] if w is self.overlay else C["blue"], boxes=False)

    def route(self, name: str, clicked: bool = False) -> None:
        """clicked: the agent opened the page (not a refresh by BC Cloud itself)."""
        self.page = name
        self._clicked = clicked
        for n, b in self.nav.items():
            if b.on != (n == name):
                b.set(on=n == name)
        pages = {"Dashboard": self.show_dashboard, "Device Tools": self.show_device_tools, "Software": self.show_software,
                 "Drivers": self.show_drivers, "Kiosk Portals": self.show_kiosk_portals,
                 "Community": self.show_community, "Browser & Cookies": self.show_browser_tools, "Shortcuts": self.show_shortcuts,
                 "System Check": self.show_system, "Updates": self.show_updates, "Settings": self.show_settings,
                 "Notifications": self.show_notifications, "Profile": self.show_profile, "Feedback": self.show_feedback, "About": self.show_about}
        if name in DEVICE_PAGES:
            self.show_device(name)
        else:
            pages.get(name, self.show_dashboard)()

    def heading(self, title: str, sub: str, *buttons) -> None:
        """The navy box at the top of every page. buttons: (text, command, golden), from the right."""
        c = tk.Canvas(self.content, bg=C["bg"], highlightthickness=0, height=62, width=200)
        c.pack(fill="x", pady=(0, 8))

        def draw(e):
            c.delete("all")
            c.create_image(0, 0, image=self.look.box(e.width, 62, 20, C["navy"], C["bg"]), anchor="nw")
            x = e.width - 16
            for i, (text, command, gold) in enumerate(buttons):
                x -= look.pill(c, self.look, x, 31, text, ("Segoe UI Semibold", 9), 30, look.GOLD if gold else C["nav_box"],
                               look.GOLD_TEXT if gold else "white", C["navy"], "" if gold else "#48659A", "#D9AA45" if gold else C["nav_on"],
                               command, f"b{i}", "e") + 8
            c.create_text(20, 22, anchor="w", text=T(title), fill="white", font=("Segoe UI", 15, "bold"))
            t = c.create_text(20, 45, anchor="w", text=T(sub), fill="#D5DFF0", font=("Segoe UI", 9))
            dashboard.shorten(c, t, x - 24)
        c.bind("<Configure>", draw)
        self.head = c

    def badge(self, parent, icon: str, size: int = 28) -> tk.Label:
        """A line icon in a small navy square, as on the first page."""
        f = tk.Label(parent, image=self.look.tile(icon, size, C["navy"], parent["bg"]), bg=parent["bg"], bd=0)
        return f

    def mark(self, parent, text: str, kind: str, size: int = 8) -> tk.Label:
        """A state in words with its little icon. kind: ok / upd / bad / "" """
        icon, col = {"ok": ("check", "green_text"), "upd": ("warn", "orange_text"), "bad": ("x", "red_text")}.get(kind, ("refresh", "muted"))
        return tk.Label(parent, text=" " + T(text), image=self.look.icon(icon, size + 5, C[col]), compound="left", bg=parent["bg"],
                        fg=C[col], font=("Segoe UI Semibold", size))

    def button(self, parent, text, command, primary=True, width=None, pad=10):
        b = tk.Button(parent, text=T(text), command=command, bg=C["blue"] if primary else "white",
                         fg="white" if primary else C["blue"], activebackground=C["blue2"], activeforeground="white",
                         highlightbackground=C["blue"], highlightthickness=0 if primary else 1, bd=0,
                         relief="flat", padx=pad, pady=5, font=("Segoe UI Semibold", 9), cursor="hand2", width=width)
        self.look.button(b, parent["bg"], "" if primary else C["blue"])
        return b

    def card(self, parent=None, **pack):
        f = tk.Frame(parent or self.content, bg="white", highlightbackground=C["line"], highlightthickness=1)
        f.pack(**({"fill": "x", "pady": 4} | pack))
        return f

    def set_status(self, text: str, kind: str = "green") -> None:
        kind = kind if kind in ("green", "red") else "orange"
        self._status = (text, kind)
        self.top_status.set(" · ".join(T(t) for t in text.split(" · ")), C[kind + "_bg"], C[kind + "_text"])
        self._header_room()

    # ------------------------------------------------------------------ data helpers
    def packages(self, bank: str | None = None) -> list[up.Package]:
        if not self.manifest:
            return []
        return self.manifest.for_bank(bank if bank is not None else self.bank.get())

    def my_packages(self) -> list[up.Package]:
        """What this PC needs: required software + the devices the agent picked (or already has)."""
        chosen, login = up.my_devices(), LOGIN_NEEDS.get(self.bank_key(), ())
        return [p for p in self.packages() if up.wanted(p, self.statuses.get(p.id), chosen)
                or (p.id in login and p.id in howto.STEPS)       # needed, even if BC Cloud cannot install it yet
                or (p.default_on and p.group == "Passbook printer" and self.is_admin())]    # the bank's usual printer

    def choose_devices(self, first_time: bool = False) -> None:
        if not self.manifest:
            return
        opts = [p for p in self.packages(self.bank_key()) if not p.required and p.group]
        if not opts:
            return
        chosen = up.my_devices()
        if chosen is None:
            chosen = {p.id for p in opts if self.statuses.get(p.id) and self.statuses[p.id].installed}
            if not any(p.brand and p.id in chosen for p in opts):
                chosen |= {p.id for p in opts if p.default_on}
        res = lockui.choose_devices(self, C, opts, chosen, first_time)
        if res is not None:
            up.save_my_devices(res, {p.group for p in opts})
            self.route(self.page)

    def status_text(self, pkg: up.Package) -> str:
        st = self.statuses.get(pkg.id)
        return STATUS_TEXT.get(st.state, st.state) if st else "Checking..."

    def installed_text(self, pkg: up.Package) -> str:
        st = self.statuses.get(pkg.id)
        if not st or not st.installed:
            return "Not detected"
        return "Installed" if st.installed == "?" else st.installed

    # ------------------------------------------------------------------ dashboard
    def show_dashboard(self) -> None:
        self.clear()
        self.dash = dashboard.Dash(self, self.look, C, self.health)
        self.dash.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ other pages
    def software_rows(self) -> list["SoftRow"]:
        """What this PC needs, the version here and the new one, and what the button of each line does."""
        out = []
        for p in self.my_packages():
            st = self.status_text(p)
            action = {"Up to date": "Uninstall", "Update Available": "Update", "Not Installed": "Install"}.get(st, "")
            if not p.url and p.id in howto.STEPS:
                action = "How to"
            kind = {"Up to date": "ok", "Update Available": "upd", "Not Installed": "bad"}.get(st, "")
            out.append(SoftRow(p, self.installed_text(p), p.version or "Any", st, kind, action))
        return out

    def software_action(self, p: up.Package, action: str) -> None:
        if action in ("Install", "Update"):
            self.run_install([p])
        elif action == "Uninstall":
            self.run_uninstall(p)
        elif action == "How to":
            howto.show(self, C, p)

    def show_shortcuts(self) -> None:
        """The bank's login pages and our website. The icons come to the desktop by themselves (desklinks.py)."""
        self.clear()
        links = bank_links(self.bank_key())
        self.shortcuts = dashboard.Shortcuts(
            self, self.look, C, [x for x in links if x[0] not in NO_DESKTOP_ICON] + [x for x in links if x[0] in NO_DESKTOP_ICON],
            lambda name: None if name in {x[1] for x in links if x[0] in NO_DESKTOP_ICON} else desklinks.on_desktop(name), self.add_icons)
        self.shortcuts.pack(fill="x")

    def add_icons(self) -> None:
        """The button "Add to desktop": the icons that are missing are made again now."""
        def work():
            make_quick_link_shortcuts()
            self.events.put(("call", self._icons_added))
        threading.Thread(target=work, daemon=True).start()

    def _icons_added(self) -> None:
        if self.page == "Shortcuts":
            self.route("Shortcuts")
        if not all(desklinks.on_desktop(name) for png, name, _ in bank_links(self.bank_key()) if png not in NO_DESKTOP_ICON):
            messagebox.showwarning("BC Cloud", T("The icon could not be put on the desktop. Try again in a minute."))

    def show_software(self) -> None:
        """What this PC needs, the version here and the latest one; install, update and uninstall."""
        self.clear()
        self.heading("Software", "Every software for this PC and its version", (T("Install all"), self.install_all, True))
        box = self.soft = dashboard.SoftList(self.content, self, self.look, C)
        phone = 72 if PHONE_APPS.get(self.bank_key()) else 0
        box.config(height=min(box.wants(), max(200, self.content.winfo_height() - 70 - phone)))
        box.pack(fill="x")
        for name, url in PHONE_APPS.get(self.bank_key(), ()):
            f = self.card(pady=(8, 0))
            self.button(f, "Download", lambda u=url: self.open_link(u), False).pack(side="right", padx=10, pady=8)
            tk.Label(f, text=f"{name} · {T('phone app')}", bg="white", fg=C["text"],
                     font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=10, pady=(8, 0))
            tk.Label(f, text=T("For your Android phone, not for this PC. Remove the old i-locator from the phone first."),
                     bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(anchor="w", padx=10, pady=(0, 8))

    def show_drivers(self) -> None:
        """One column for each kind of device, with a card for each model."""
        self.clear()
        self.heading("Drivers", "Drivers for the devices at your BC point")
        groups: dict[str, list[up.Package]] = {}
        for p in self.packages(self.bank_key()):
            if p.category == "Driver":
                groups.setdefault(p.group or ("GPS device" if p.id == "ch341" else "Other"), []).append(p)
        if not groups:
            tk.Label(self.content, text=T("Checking the software list…"), bg=C["bg"], fg=C["muted"],
                     font=("Segoe UI", 9)).pack(anchor="w")
        grid = tk.Frame(self.content, bg=C["bg"])
        grid.pack(fill="x")
        for i, (g, items) in enumerate(groups.items()):
            grid.grid_columnconfigure(i, weight=1, uniform="drv")
            col = tk.Frame(grid, bg="white", highlightbackground=C["line"], highlightthickness=1)
            col.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            head = tk.Frame(col, bg="white")
            head.pack(fill="x", padx=12, pady=(10, 2))
            self.badge(head, GROUP_ICONS.get(g, "chip")).pack(side="left", padx=(0, 8))
            tk.Label(head, text=T(g), bg="white", fg=C["text"], font=("Segoe UI", 10, "bold")).pack(side="left")
            self._plug_line(col, items, anchor="w", padx=12, pady=(6, 0))
            for n, p in enumerate(sorted(items, key=lambda p: not p.url)):
                if n:
                    tk.Frame(col, bg=C["line"], height=1).pack(fill="x", padx=12)
                self._driver(col, p)

    def _driver(self, parent, p: up.Package) -> None:
        f = tk.Frame(parent, bg="white")
        f.pack(fill="x", padx=12, pady=10)
        tk.Label(f, text=p.name, bg="white", fg=C["text"], font=("Segoe UI Semibold", 9), wraplength=190,
                 justify="left").pack(anchor="w")
        st = self.status_text(p)
        if not p.url and not (self.statuses.get(p.id) and self.statuses[p.id].installed):
            soon = look.Pill(f, self.look, ("Segoe UI Semibold", 8), 22, 10)
            soon.set(T("Coming soon"), C["tint"], C["muted"])
            soon.pack(anchor="w", pady=(6, 0))
            return
        if p.version:
            tk.Label(f, text=T(f"Version {p.version}"), bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(anchor="w")
        self.mark(f, st, {"Up to date": "ok", "Update Available": "upd", "Not Installed": "bad"}.get(st, "")).pack(anchor="w", pady=(2, 0))
        if p.url and st in ("Not Installed", "Update Available"):
            self.button(f, "Install" if st == "Not Installed" else "Update", lambda: self.run_install([p]), True).pack(
                anchor="w", pady=(8, 0))
        if p.url and p.id in howto.STEPS:
            self.button(f, "How to", lambda: howto.show(self, C, p), False).pack(anchor="w", pady=(6, 0))

    def show_notifications(self) -> None:
        self.clear()
        self.heading("Notifications", "Messages from BC Cloud")
        lockui.MessageList(self.content, self, C, self.messages, 640, read=self._clicked).pack(fill="both", expand=True)

    def show_device(self, name: str) -> None:
        pid, svc_key = DEVICE_PAGES[name]
        self.clear()
        self.heading(name, f"Kiosk-Solution compatible {name} tools")
        f = self.card()
        pkg = self.device_package(pid)
        st = self.statuses.get(pkg.id if pkg else pid)
        detected = bool(st and st.installed)
        ver = self.installed_text(pkg) if pkg else "Not detected"
        tk.Label(f, text="Installed / Detected" if detected else "Not detected", bg="white",
                 fg=C["green"] if detected else C["red"], font=("Segoe UI Semibold", 12)).pack(
            anchor="w", padx=16, pady=(14, 4))
        tk.Label(f, text=f"Detected: {ver}" if detected else "The component was not detected on this Windows PC.",
                 bg="white", fg=C["muted"], font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(0, 4))
        svc = tools.service_state(svc_key)
        if svc:
            tk.Label(f, text="Services: " + ", ".join(f"{n} ({s})" for n, s in svc), bg="white", fg=C["muted"],
                     font=("Segoe UI", 9)).pack(anchor="w", padx=16)
        row = tk.Frame(f, bg="white")
        row.pack(anchor="w", padx=16, pady=(10, 14))
        self.button(row, "Refresh Status", self.check_now, False).pack(side="left", padx=(0, 8))
        if pkg and pkg.url:
            label = "Install / Update" if (st and st.needs_action) or not detected else "Reinstall"
            self.button(row, label, lambda: self.run_install([pkg], force=True), True).pack(side="left", padx=(0, 8))
        if svc_key in ("l1rd", "periservices", "morphoagent"):
            self.button(row, "Restart Service", lambda: self.run_tool(tools.restart_services, svc_key),
                        True).pack(side="left", padx=(0, 8))
        if pid == "l1rd":
            self.button(row, "Allow Port 11100", lambda: self.run_tool(tools.allow_morpho_port), False).pack(side="left")
        if name == "GPS Device":
            tk.Label(self.content, text="CH341/GPS detection checks installed drivers and connected USB devices "
                     "(VID_1A86/PID_7523).", bg=C["bg"], fg=C["muted"], font=("Segoe UI", 8)).pack(anchor="w", pady=4)
        if name == "Morpho RD":
            tk.Label(self.content, text="Compatible with Morpho L1 RD service names used by the Kiosk Solution.",
                     bg=C["bg"], fg=C["muted"], font=("Segoe UI", 8)).pack(anchor="w", pady=4)
            adv = tk.Frame(self.content, bg=C["orange_bg"], highlightbackground=C["orange"], highlightthickness=1)
            adv.pack(fill="x", pady=(8, 4))
            tk.Label(adv, text="Advanced Repair", bg=C["orange_bg"], fg=C["text"], font=("Segoe UI Semibold", 10)).pack(
                anchor="w", padx=12, pady=(10, 2))
            tk.Label(adv, text="These actions are manual. They do the deep Morpho cleanup / device controls from "
                     "Kiosk-Solution and are NOT run during normal installation.", bg=C["orange_bg"], fg=C["muted"],
                     font=("Segoe UI", 8), wraplength=650, justify="left").pack(anchor="w", padx=12, pady=(0, 8))
            rr = tk.Frame(adv, bg=C["orange_bg"])
            rr.pack(anchor="w", padx=12, pady=(0, 12))
            for text, fn in (("Morpho Deep Cleanup", tools.morpho_deep_cleanup),
                             ("Disable Morpho USB", tools.disable_morpho_usb),
                             ("Re-enable Morpho USB", tools.enable_morpho_usb)):
                self.button(rr, text, lambda fn=fn: self.run_tool(fn, confirm=True), False).pack(side="left", padx=(0, 8))
        if name == "MorphoAgent":
            foot = tk.Frame(self.content, bg=C["note"], highlightbackground=C["note_line"], highlightthickness=1)
            foot.pack(fill="x", side="bottom", pady=(18, 0))
            tk.Label(foot, text=f"BC Cloud • Developed by {DEVELOPER} • Automatic updates", bg=C["note"],
                     fg=C["muted"], font=("Segoe UI", 8)).pack(pady=6)

    def show_device_tools(self) -> None:
        """One page for GPS, Morpho RD, MorphoAgent and PeriServices: status, restart, reinstall."""
        self.clear()
        self.heading("Device Tools", "Status, service restart and repair for each device")
        grid = tk.Frame(self.content, bg=C["bg"])
        grid.pack(fill="x")
        pages = [(n, v) for n, v in DEVICE_PAGES.items() if not self.manifest or self.device_package(v[0])]
        mine = {p.id for p in self.my_packages()}
        pages = [(n, v) for n, v in pages if v[0] != "mantra-l1rd" or v[0] in mine]      # only where Mantra is used
        sbi = morphocert.for_this_bank()
        tight = len(pages) > 4                               # a third row must fit in the smallest window
        for i, (name, (pid, svc_key)) in enumerate(pages):
            pkg = self.device_package(pid)
            st = self.statuses.get(pkg.id if pkg else pid)
            detected = bool(st and st.installed)
            f = tk.Frame(grid, bg="white", highlightbackground=C["line"], highlightthickness=1)
            f.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0, 8) if i % 2 == 0 else 0, pady=2 if tight else 4)
            grid.grid_columnconfigure(i % 2, weight=1, uniform="dev")
            head = tk.Frame(f, bg="white")
            head.pack(fill="x", padx=12, pady=(4 if tight else 10, 2))
            self.badge(head, {"ch341": "pin", "periservices": "gear"}.get(pid, "finger"), 22 if tight else 28).pack(side="left", padx=(0, 8))
            tk.Label(head, text=T(name), bg="white", fg=C["text"], font=("Segoe UI", 10, "bold")).pack(side="left")
            self.mark(head, "Installed" if detected else "Not detected", "ok" if detected else "bad").pack(side="right")
            ver = self.installed_text(pkg) if pkg and detected else "—"
            svc = tools.service_state(svc_key)
            info = T(f"Version {ver}") + ("   ·   " + ", ".join(f"{n}: {T(s_)}" for n, s_ in svc) if svc else "")
            tk.Label(f, text=info, bg="white", fg=C["muted"], font=("Segoe UI", 8), wraplength=330,
                     justify="left").pack(anchor="w", padx=12)
            if pid == "l1rd" and detected:
                self._rd_links(f, port=sbi)
            row = tk.Frame(f, bg="white")
            row.pack(anchor="w", padx=12, pady=(3, 5) if tight else (8, 10))
            if pkg and pkg.url:
                self.button(row, "Reinstall" if detected else "Install",
                            lambda p=pkg, again=detected: self.run_reinstall([p]) if again else self.run_install([p]),
                            True).pack(side="left", padx=(0, 6))
            if svc_key in ("l1rd", "periservices", "morphoagent", "mantra-l1rd"):
                self.button(row, "Restart service", lambda k=svc_key: self.run_tool(tools.restart_services, k),
                            False).pack(side="left", padx=(0, 6))
            if pid == "l1rd":
                if sbi:
                    self.button(row, "Fix fingerprint", self.fix_fingerprint, True, pad=3).pack(side="left")    # three just fit in Telugu
                else:
                    self.button(row, "Allow port 11100", lambda: self.run_tool(tools.allow_morpho_port),
                                False).pack(side="left")
        again = [p for p in (self.device_package(v[0]) for _, v in pages)
                 if p and p.url and self.statuses.get(p.id) and self.statuses[p.id].installed]
        if again:
            odd = len(pages) % 2                          # the free place next to the last card, else a line of its own
            f = tk.Frame(grid if odd else self.content, bg=C["note"], highlightbackground=C["note_line"], highlightthickness=1)
            if odd:
                f.grid(row=len(pages) // 2, column=1, sticky="nsew", pady=2)
            else:
                f.pack(fill="x", pady=(4, 0))
            self.button(f, "Reinstall all", lambda: self.run_reinstall(again), True).pack(
                side="bottom" if odd else "right", anchor="w" if odd else "e", padx=12, pady=6)
            tk.Label(f, text=T("Not working? Reinstall removes the old software with its folders on C: and installs it fresh."),
                     bg=C["note"], fg=C["text"], font=("Segoe UI", 8 if odd else 9), wraplength=330 if odd else 430,
                     justify="left").pack(side="top" if odd else "left", anchor="w", padx=12, pady=4)
        if not mine & {"l1rd", "morphoagent"}:
            return
        adv = tk.Frame(self.content, bg="white", highlightbackground=C["line"], highlightthickness=1)
        adv.pack(fill="x", pady=(6, 0))
        rr = tk.Frame(adv, bg="white")
        rr.pack(fill="x", padx=12, pady=(5, 5 if tight else 0))
        tk.Label(rr, text=T("Morpho advanced repair"), bg="white", fg=C["text"], font=("Segoe UI Semibold", 10)).pack(side="left")
        for text, fn in (("Re-enable Morpho USB", tools.enable_morpho_usb), ("Disable Morpho USB", tools.disable_morpho_usb),
                         ("Deep cleanup", tools.morpho_deep_cleanup)):
            self.button(rr, text, lambda fn=fn: self.run_tool(fn, confirm=True), False).pack(side="right", padx=(6, 0))
        if tight:                                            # the question before each of the three says it too
            return
        tk.Label(adv, text=T("Only when Morpho L1 RD is being repaired. Not run during normal installation."),
                 bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(anchor="w", padx=12, pady=(0, 5))

    def show_kiosk_portals(self) -> None:
        self.clear()
        self.heading("Kiosk Portals", "Kiosk-Solution compatible banking and CSC portal shortcuts")
        wrap = tk.Frame(self.content, bg=C["bg"])
        wrap.pack(fill="both", expand=True)
        for i, (name, url) in enumerate(KIOSK_URLS.items()):
            f = tk.Frame(wrap, bg="white", highlightbackground=C["line"], highlightthickness=1)
            f.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0, 8) if i % 2 == 0 else 0, pady=4)
            wrap.grid_columnconfigure(i % 2, weight=1)
            tk.Label(f, text=name, bg="white", fg=C["text"], font=("Segoe UI Semibold", 9)).pack(side="left", padx=12, pady=8)
            self.button(f, "Open", lambda u=url: self.open_link(u), False).pack(side="right", padx=10, pady=6)

    def show_community(self) -> None:
        self.clear()
        self.heading("Community", "Optional devices and utilities • not included in Install All")
        items = [p for p in self.packages(self.bank_key()) if not p.required]
        for p in items:
            f = self.card()
            if p.url:
                self.button(f, "Install / Update", lambda p=p: self.run_install([p]), True).pack(side="right", padx=12)
            else:
                tk.Label(f, text="Coming soon", bg=C["line"], fg=C["muted"], padx=10, pady=5,
                         font=("Segoe UI Semibold", 9)).pack(side="right", padx=12)
            left = tk.Frame(f, bg="white")
            left.pack(side="left", fill="x", expand=True)
            tk.Label(left, text=p.name, bg="white", fg=C["text"], font=("Segoe UI Semibold", 10)).pack(
                anchor="w", padx=12, pady=(10, 2))
            tk.Label(left, text=p.notes or f"Version {p.version}", bg="white", fg=C["muted"], wraplength=470,
                     justify="left", font=("Segoe UI", 8)).pack(anchor="w", padx=12)
            st = self.status_text(p)
            tk.Label(left, text=st, bg="white", fg=C["green"] if st == "Up to date" else C["orange"],
                     font=("Segoe UI Semibold", 8)).pack(anchor="w", padx=12, pady=(2, 10))
        f = self.card()
        tk.Label(f, text="EMKTM", bg="white", fg=C["text"], font=("Segoe UI Semibold", 10)).pack(
            anchor="w", padx=12, pady=(10, 2))
        tk.Label(f, text="EMKTM package will be added here.", bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(
            anchor="w", padx=12)
        tk.Label(f, text="Pending link", bg="white", fg=C["orange"], font=("Segoe UI Semibold", 8)).pack(
            anchor="w", padx=12, pady=(2, 10))

    def show_browser_tools(self) -> None:
        self.clear()
        self.heading("Browser & Cookies", "BC Cloud browser cleanup and Kiosk shortcuts")
        def box(icon, title, text):
            f = self.card(pady=(0, 8))
            self.badge(f, icon, 40).pack(side="left", anchor="n", padx=(16, 14), pady=16)
            body = tk.Frame(f, bg="white")
            body.pack(side="left", fill="x", expand=True, pady=(12, 14))
            tk.Label(body, text=T(title), bg="white", fg=C["text"], font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(body, text=T(text), bg="white", fg=C["muted"], justify="left", font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 8))
            row = tk.Frame(body, bg="white")
            row.pack(anchor="w")
            return row
        row = box("broom", "Clear Cookies & Cache", "Clears Windows TEMP and the cookies & cache of Google Chrome and Microsoft Edge.\n"
                  "Chrome and Edge will be closed first.")
        self.button(row, "Clear cookies", self.clear_cookies, True).pack(anchor="w")
        row = box("globe", "Bank pages", "Open the page of your bank.")
        if self.bank_key() != "sbi":
            for _, label, url in bank_links(self.bank_key()):
                self.button(row, label, lambda u=url: self.open_link(u), False).pack(side="left", padx=(0, 8))
            return
        self.button(row, "Open SBI Kiosk (NEW)", lambda: self.open_link(KIOSK_URLS["SBI Kiosk (NEW)"]),
                    False).pack(side="left", padx=(0, 8))
        self.button(row, "SBI Kiosk in normal browser", lambda: self.open_link(KIOSK_URLS["SBI Kiosk (NEW)"], True),
                    False).pack(side="left", padx=(0, 8))
        self.button(row, "Open SBI Kiosk (OLD)", lambda: self.open_link(KIOSK_URLS["SBI Kiosk (OLD)"]),
                    False).pack(side="left")

    def show_system(self) -> None:
        """A real check of this PC (checks.py): internet, clock, disk, services, GPS."""
        self.clear()
        self.heading("System Check", "One click tells you what works on this PC and what does not",
                     *([] if self.checking else [(T("Check again"), self.run_checks, True)]))
        rows = self.check_rows
        top = tk.Frame(self.content, bg=C["bg"])
        top.pack(fill="x", pady=(0, 6))
        if self.checking or rows is None:
            text, bg, fg = "Checking this PC…", C["orange_bg"], C["orange_text"]
        else:
            n = sum(r["state"] != "ok" for r in rows)
            text = "Everything is working" if not n else f"{n} thing needs attention" if n == 1 else \
                f"{n} things need attention"
            bg, fg = (C["orange_bg"], C["orange_text"]) if n else (C["green_bg"], C["green_text"])
        said = look.Pill(top, self.look, ("Segoe UI Semibold", 10), 30, 16)
        said.set(T(text), bg, fg)
        said.pack(side="left")
        box = self.card(pady=0)
        marks = {"ok": ("check", "green"), "warn": ("warn", "orange"), "bad": ("x", "red")}
        for i, r in enumerate(rows or []):
            if i:
                tk.Frame(box, bg=C["line"], height=1).pack(fill="x", padx=12)
            f = tk.Frame(box, bg="white")
            f.pack(fill="x", padx=12, pady=5)
            mark, col = marks[r["state"]]
            tk.Label(f, image=self.look.tile(mark, 22, C[col + "_bg"], "white", C[col + "_text"]), bg="white", bd=0).pack(side="left", padx=(0, 10))
            tk.Label(f, text=T(r["name"]), bg="white", fg=C["text"], font=("Segoe UI Semibold", 9), anchor="w",
                     width=34).pack(side="left")
            tk.Label(f, text=T(r["detail"]), bg="white", fg=C["muted"] if r["state"] == "ok" else C[col + "_text"],
                     font=("Segoe UI", 9), wraplength=250, justify="left").pack(side="left")
            if r["state"] != "ok" and r["fix"] == "dashboard":
                self.button(f, "Install", lambda: self.route("Software"), False).pack(side="right")
            elif r["state"] != "ok" and r["fix"].startswith("service:"):
                self.button(f, "Start service", lambda k=r["fix"][8:]: self.run_tool(
                    tools.restart_services, k, then=self.run_checks), False).pack(side="right")
            elif r["state"] != "ok" and r["fix"].startswith("howto:"):
                pkg = next((p for p in self.manifest.packages if p.id == r["fix"][6:]), None) if self.manifest else None
                if pkg:
                    self.button(f, "How to", lambda p=pkg: howto.show(self, C, p), False).pack(side="right")
        if rows is None and self.manifest:
            self.run_checks()

    def run_checks(self, fresh: bool = False) -> None:
        if fresh and not self.checking:
            self.check_rows = None
        if self.checking or not self.manifest:
            return
        self.checking = True
        mine = self.my_packages()
        needed = {p.id for p in mine}
        pending = sum(1 for p in mine if self.statuses.get(p.id) and self.statuses[p.id].needs_action)

        bank, needs = self.bank_title(), self.login_needs()

        def work():
            self.events.put(("call", self._checks_done, checks.run(needed, pending, bank, needs)))
        threading.Thread(target=work, daemon=True).start()
        if self.page == "System Check":
            self.after_idle(self.route, "System Check")

    def _checks_done(self, rows: list) -> None:
        self.checking = False
        self.check_rows = rows
        if self.page == "System Check":
            self.route("System Check")

    def show_updates(self) -> None:
        self.clear()
        self.heading("Updates", "BC Cloud updates itself")
        self.button(self.content, "↻ CHECK FOR UPDATES", self.check_now, True).pack(anchor="w")
        src = {"online": "Online", "cache": "Offline - last saved list", "bundled": "Offline - built-in list"}
        info = [("Package list", src.get(self.manifest.source, "-") if self.manifest else "Checking..."),
                ("Last updated", (self.manifest.raw.get("updated", "-") if self.manifest else "-")),
                ("BC Cloud version", up.DISPLAY_VERSION),
                ("Build version", up.APP_VERSION),
                ("Latest BC Cloud", (up.display_version(self.manifest.app) if self.manifest else "-"))]
        for a, b in info:
            f = self.card(pady=3)
            tk.Label(f, text=a, bg="white", fg=C["text"], font=("Segoe UI Semibold", 10)).pack(side="left", padx=12, pady=8)
            tk.Label(f, text=b, bg="white", fg=C["muted"]).pack(side="right", padx=12)

    def show_settings(self) -> None:
        self.clear()
        self.heading("Settings", "BC Cloud preferences", (T("Check for updates"), self.check_now, True), (T("Open Logs"), self.open_log, False))
        latest = up.display_version(self.manifest.app) if self.manifest and self.manifest.app else "-"
        box = self.card(pady=0)
        rows = [("globe", "Language", None), ("info", "BC Cloud version", f"{up.DISPLAY_VERSION}  (latest {latest})"),
                ("chip", "Build version", up.APP_VERSION), ("down", "Automatic updates", "On · BC Cloud updates itself"),
                ("refresh", "Update check", "Every 10 minutes, also when closed (icon by the clock)"), ("tool", "Logs folder", str(up.LOGS))]
        for i, (icon, a, b) in enumerate(rows):
            if i:
                tk.Frame(box, bg=C["line"], height=1).pack(fill="x", padx=14)
            f = tk.Frame(box, bg="white")
            f.pack(fill="x", padx=14, pady=9)
            self.badge(f, icon).pack(side="left", padx=(0, 12))
            tk.Label(f, text=T(a), bg="white", fg=C["text"], font=("Segoe UI Semibold", 10)).pack(side="left")
            if b is None:
                look.Switch(f, self.look, lang.LANGS, lang.current(), C, self.set_language).pack(side="right")
            else:
                tk.Label(f, text=T(b), bg="white", fg=C["muted"], font=("Segoe UI", 9)).pack(side="right")

    def show_profile(self) -> None:
        """Who is logged in, and the devices of this BC point (changed here when a new one is bought)."""
        self.clear()
        s = self.session
        self.heading("Profile", "Your details and your devices",
                     *([(T("Log out"), self.logout, False), (T("Change password"), self.change_password, False)] if s else []))
        top = self.card(pady=0)
        face = tk.Label(top, image=self.look.box(52, 52, 16, C["navy"], "white"), text=((s.name or s.user_id) if s else "?")[:1].upper(),
                        compound="center", bg="white", fg="white", font=("Segoe UI", 19, "bold"), bd=0)
        face.pack(side="left", padx=(16, 14), pady=10)
        who = tk.Frame(top, bg="white")
        who.pack(side="left", fill="x", expand=True)
        tk.Label(who, text=(s.name or s.user_id) if s else T("Not logged in"), bg="white", fg=C["text"], anchor="w",
                 font=("Segoe UI Semibold", 15)).pack(fill="x")
        tk.Label(who, text=f"{T('KO code')} {s.user_id}  ·  {self.bank_name()}" if s else "", bg="white", fg=C["muted"], anchor="w",
                 font=("Segoe UI", 10)).pack(fill="x")
        facts = [("Phone number", s.mobile), ("District", s.district),
                 ("Region", s.region), ("This PC", auth.pc_name())] if s else []
        info = self.card(pady=6)
        for i, (label, value) in enumerate(f for f in facts if f[1]):
            box = tk.Frame(info, bg="white")
            box.grid(row=0, column=i, sticky="nsew", padx=16, pady=5)
            info.grid_columnconfigure(i, weight=1, uniform="fact")
            tk.Label(box, text=T(label), bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(anchor="w")
            tk.Label(box, text=value, bg="white", fg=C["text"], font=("Segoe UI Semibold", 11)).pack(anchor="w")
        tk.Label(self.content, text=T("My devices"), bg=C["bg"], fg=C["text"], font=("Segoe UI", 11, "bold")).pack(
            anchor="w", padx=4, pady=(2, 4))
        row = tk.Frame(self.content, bg=C["bg"])
        row.pack(fill="x")
        self._device_pics = []
        chosen = up.my_devices()
        groups: dict[str, list] = {}
        for p in self.packages(self.bank_key()):
            if not p.required and p.group:
                groups.setdefault(p.group, []).append(p)
        for i, (group, items) in enumerate(groups.items()):
            f = tk.Frame(row, bg="white", highlightbackground=C["line"], highlightthickness=1)
            f.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            row.grid_columnconfigure(i, weight=1, uniform="device")
            pic = lockui.device_picture(group, 52, self)
            if pic:
                self._device_pics.append(pic)
                top = tk.Frame(f, bg="white")                # connected or not stands next to the picture: no room below
                top.pack(anchor="w", fill="x", padx=(12, 8), pady=(10, 0))
                tk.Label(top, image=pic, bg="white").pack(side="left")
                self._plug_line(top, items, 70 if len(groups) > 3 else 120, side="left", padx=(2, 0))
            tk.Label(f, text=T(group), bg="white", fg=C["muted"], font=("Segoe UI", 9)).pack(anchor="w", padx=14, pady=(4, 0))
            now = lockui.picked_device(lockui.device_choices(items), chosen) if chosen is not None else ""
            if group == lockui.FINGERPRINT and now == "Not available":
                now = ""
            tk.Label(f, text=T(now or "Not chosen yet"), bg="white", fg=C["text"], font=("Segoe UI Semibold", 11),
                     wraplength=180 if len(groups) < 4 else 124, justify="left").pack(anchor="w", padx=14)
            if not pic:
                self._plug_line(f, items, anchor="w", padx=14)
            self.button(f, "Change", self.choose_devices, True).pack(anchor="w", side="bottom", padx=14, pady=(6, 12))

    def show_about(self) -> None:
        self.clear()
        facts = dict(ABOUT)
        extra = self.manifest.raw.get("about") if self.manifest else None
        if isinstance(extra, dict):
            facts.update({k: v for k, v in extra.items() if k in facts and v})
        self.heading("About", f"BC Cloud Version {up.DISPLAY_VERSION} · build {up.APP_VERSION}")
        cards = tk.Frame(self.content, bg=C["bg"])
        cards.pack(fill="x", pady=(0, 8))
        boxes = [("Made by", DEVELOPER), ("Started", str(facts["started"])), ("Users", f"{facts['users']} CSPs"),
                 ("Updates so far", str(facts["updates"]))]
        for i, (label, value) in enumerate(b for b in boxes if b[1]):
            f = tk.Frame(cards, bg="white", highlightbackground=C["line"], highlightthickness=1)
            f.grid(row=0, column=i, padx=(0 if i == 0 else 8, 0), sticky="nsew")
            cards.grid_columnconfigure(i, weight=1, uniform="fact")
            tk.Label(f, text=T(label), bg="white", fg=C["muted"], font=("Segoe UI", 8)).pack(anchor="w", padx=12, pady=(10, 0))
            tk.Label(f, text=T(value), bg="white", fg=C["navy"], font=("Segoe UI", 12, "bold")).pack(
                anchor="w", padx=12, pady=(0, 10))
        if self.is_admin():                                  # what came with each version is for RD only: the Admin page has the list
            row = tk.Frame(self.content, bg=C["bg"])
            row.pack(fill="x", pady=(0, 8))
            self.button(row, "What changed in each version", lambda: webbrowser.open(VERSIONS_URL), True, pad=16).pack(side="left")
        story = self.card(pady=0, expand=True, fill="both")
        tk.Label(story, text=T("The story of BC Cloud"), bg="white", fg=C["navy"], font=("Segoe UI Semibold", 12)).pack(
            anchor="w", padx=18, pady=(12, 0))
        tk.Frame(story, bg="white", height=8).pack()
        for text in (T(f"BC Cloud was made by {DEVELOPER} for the people who run SBI BC points."),
                     T("Every new version of the fingerprint, PeriServices and printer software meant removing the old one "
                       "and installing the new one by hand, on every PC. BC Cloud was built to end that work."),
                     T("Now one app finds what your PC needs, installs it, keeps it up to date and brings you every "
                       "message, so you can give your time to your customers.")):
            tk.Label(story, text=text, bg="white", fg=C["text"], font=("Segoe UI", 10), wraplength=620,
                     justify="left").pack(anchor="w", padx=18, pady=5)

    # ------------------------------------------------------------------ worker plumbing
    def _pump(self) -> None:
        now = time.time()
        self._beat = now                                     # for the message watchdog (every 0.1 s when healthy)
        if now - getattr(self, "_alive_t", 0) > 30:          # "I am not frozen" mark for the watchdog
            self._alive_t = now
            mark_alive()
        try:
            while True:
                kind, *args = self.events.get_nowait()
                try:
                    getattr(self, f"_on_{kind}")(*args)
                except Exception:  # noqa: BLE001 - one bad event must not stop all later ones
                    up.log.exception("event %s", kind)
        except queue.Empty:
            pass
        self.after(100, self._pump)

    def _worker(self, fn, *args) -> bool:
        if self.busy:
            messagebox.showinfo("BC Cloud", T("Please wait, BC Cloud is still working."))
            return False
        self.busy = True

        def wrap():
            try:
                fn(*args)
            finally:
                self.events.put(("idle",))
        threading.Thread(target=wrap, daemon=True).start()
        return True

    def _on_idle(self) -> None:
        self.busy = False
        if getattr(self, "refresh_after", False):
            self.refresh_after = False
            self.check_now()

    def _on_status(self, text: str, kind: str = "orange") -> None:
        self.set_status(text, kind)

    def _on_call(self, fn, *args) -> None:
        fn(*args)

    def _kiosk_tick(self) -> None:
        """Every 30 s: once the SBI Kiosk window is closed, delete its cookies and history."""
        if load_kiosk_cfg() or kiosk.PROFILE.exists():
            threading.Thread(target=kiosk.clean, daemon=True).start()
        if getattr(sys, "frozen", False):            # a deleted icon comes back within half a minute
            threading.Thread(target=lambda: (make_shortcut(), make_quick_link_shortcuts()), daemon=True).start()
        self.after(30000, self._kiosk_tick)

    def open_link(self, url: str, normal: bool = False) -> None:
        """Quick links. SBI Kiosk opens only when this PC has all it must have (kioskgate.py), and in the locked
        kiosk window when this agent has it (not with normal=True)."""
        if url.startswith(SBI_KIOSKS):
            self.gate.open(lambda started: self.events.put(("call", self._open_page, url, normal, started)))
        else:
            webbrowser.open(url)

    def _open_page(self, url: str, normal: bool, started: list[str]) -> None:
        if normal:
            webbrowser.open(url)
            return
        if os.name == "nt" and load_kiosk_cfg() and url.rstrip("/") == load_kiosk_cfg()["url"].rstrip("/"):
            if desklinks.saved("sbikiosk"):
                self.set_status("Opening SBI Kiosk…", "orange")
                threading.Thread(target=desklinks.open_key, args=("sbikiosk", self._kiosk_cfg(started), self.ask_kiosk.before(started)),
                                 daemon=True).start()
                return
        webbrowser.open(url)

    def _kiosk_cfg(self, started: list[str]) -> dict | None:
        """The kiosk settings; a service that was started a moment ago is not restarted again."""
        cfg = load_kiosk_cfg()
        if not cfg:
            return cfg
        return dict(cfg, restart_l1=bool(cfg.get("restart_l1")) and not set(started) - {kiosk.PERI},
                    restart_peri=cfg.get("restart_peri") is True and kiosk.PERI not in started)

    # ------------------------------------------------------------------ desktop icons (desklinks.py)
    def _open_icon(self, key: str) -> None:
        """Worker thread: a desktop icon was clicked and a CSP is logged in."""
        if key == "sbikiosk":
            self.gate.open(lambda started: desklinks.open_key(key, self._kiosk_cfg(started),
                                                                      self.ask_kiosk.before(started)))
        else:
            desklinks.open_key(key, load_kiosk_cfg())

    def _icon_allowed(self) -> bool:
        """Worker thread. BC Cloud may have been started by this very click: wait for its login check."""
        end = time.time() + 45
        while not auth.may_open(self.session) and not self._login_checked and time.time() < end:
            time.sleep(0.5)
        return auth.may_open(self.session)

    def _icon_denied(self, key: str) -> None:
        name = next((label for png, label, _ in ALL_LINKS
                     if desklinks.key_of(png) == key), "this")
        self.events.put(("call", self._ask_login_for, name))

    def _ask_login_for(self, name: str) -> None:
        self.show_window()
        if self.overlay and self.overlay.form.winfo_manager():      # not while a new password is being chosen
            self.overlay.ask(f"Log in to BC Cloud to open {name}.")

    # ------------------------------------------------------------------ check
    def _periodic_check(self) -> None:
        if not self.busy:
            self.check_now()
        self.after(CHECK_EVERY_MS, self._periodic_check)

    def check_now(self) -> None:
        self._worker(self._check)

    def _check(self) -> None:
        self.events.put(("status", "Checking...", "orange"))
        m = up.load_manifest(resource_path("manifest-v2.json"))
        self._check_login(m)
        s_ = self.session or auth.load()
        up.apply_bank(m, up.bank_id(m, self.bank_name()))
        up.apply_testers(m, s_.user_id if s_ else "")
        if m.source in ("online", "cache"):
            save_kiosk_cfg(kiosk.settings(m, s_.user_id if s_ else ""))
        apps = up.list_installed_apps()
        if getattr(sys, "frozen", False):
            try:
                make_shortcut()
                make_quick_link_shortcuts()
            except Exception as e:  # noqa: BLE001
                up.log.warning("desktop icons: %s", e)
        statuses = {p.id: up.package_status(p, apps) for p in m.packages}
        self.login_have = login_have(m, statuses)
        self.damaged = repair.look(m, statuses, up.my_devices())
        repair.tidy()
        self.events.put(("checked", m, statuses))

    # ------------------------------------------------------------------ login (User ID + password + PC lock)
    def _check_login(self, m: up.Manifest) -> None:
        """Worker thread: switch the lock on when the update list has auth_url, and re-check this PC."""
        url = auth.lock_url(m.raw)
        auth.login_mode(m.raw)
        if not url:
            return
        self.lock_url = url
        if not self.session:
            if not self.overlay:
                self.events.put(("auth", None, ""))
            return
        import time as _tm
        if _tm.time() - self.session.last_ok < VERIFY_EVERY_S and getattr(self, "_verified_once", False):
            return
        self._verified_once = True
        self._verify_session()

    def _periodic_messages(self) -> None:
        self.poll_messages()
        self.after(MESSAGES_EVERY_MS, self._periodic_messages)

    def poll_messages(self) -> None:
        """Quick check for new admin notices; new ones pop up at once."""
        if not (self.lock_url and self.session):
            return
        url = self.lock_url

        def work():
            try:
                self.remote.look()
            except Exception as e:  # noqa: BLE001 - the messages must come anyway
                up.log.warning("install now: %s", e)
            try:
                auth.fetch_messages(url)
            except (auth.Offline, auth.AuthError):
                return
            self.events.put(("call", self._messages_arrived, None))
        threading.Thread(target=work, daemon=True).start()

    def _messages_arrived(self, _=None) -> None:
        self.messages = auth.cached_messages()
        self.refresh_bell()
        self._end_ticker()
        self.show_new_messages()
        if self.page == "Notifications" and not self.locked():
            self.route("Notifications")

    def _end_ticker(self) -> None:
        """A scrolling line can stay for up to an hour. It goes at once when the admin hides or deletes it, and after a
        minute when a newer message waits."""
        i, end = lockui.FS_STATE.get("ticker") or (None, None)
        if not end:
            return
        waiting = any(m.get("id") not in getattr(self, "_shown_ids", set()) for m in lockui.not_popped(self.messages))
        if i not in {m.get("id") for m in self.messages} or \
                waiting and time.time() - lockui.FS_STATE["open_since"] > notifystyles.SECONDS["top"]:
            end()

    def show_new_messages(self) -> None:
        """The newest admin message comes up in the style the admin picked (notifystyles.py)."""
        if self.locked() or getattr(self, "fs_open", False):
            return
        shown = getattr(self, "_shown_ids", set())       # also kept in memory: a message never pops twice
        fresh = [m for m in lockui.not_popped(self.messages) if m.get("id") not in shown]
        old = [m for m in fresh if notifystyles.is_old(m)]
        if old:                                          # this PC was off when it was news: only under the bell, unread
            lockui.mark(old, seen=False, popped=True)
            msgviews.record([m.get("id") for m in old], "b")
            up.log.info("old messages, only under the bell: %s", ", ".join(str(m.get("id")) for m in old))
            fresh = [m for m in fresh if m not in old]
            self.refresh_bell()
        if not fresh:
            return
        self._shown_ids = shown | {m.get("id") for m in fresh}
        self._repeat_at.update({m.get("id"): time.time() for m in fresh})
        self.fs_open = True
        up.log.info("message on screen: %s", ", ".join(str(m.get("id")) for m in fresh))

        newest, t0 = [fresh[0].get("id")], time.time()
        lockui.FS_STATE["how"] = None
        msgviews.record(newest, "s", only_over="bo")
        msgviews.record([m.get("id") for m in fresh[1:]], "b")

        def done():
            self.fs_open = False
            how, seconds = lockui.FS_STATE.get("how") or ("x", time.time() - t0)       # a video has its own window
            msgviews.record(newest, how, seconds, only_over="s")
            up.log.info("message closed (%s, %d s)", how, seconds)
            self.refresh_bell()
        if os.name == "nt" and videomsg.video_of(fresh[0]):
            lockui.mark(fresh, seen=True, popped=True)
            if videomsg.show(fresh[0], on_done=lambda: self.events.put(("call", done))):
                return
        notifystyles.show(fresh, C, self, on_done=done)

    def _repeat_messages(self) -> None:
        """Every 5 s: a scrolling message the admin set to repeat comes again when its minutes are over. It stops at its
        end time, and when the admin hides or deletes it (it is then gone from self.messages at the next poll).
        One at a time: when several are due, the one that waits longest comes first (notifystyles.next_repeat)."""
        try:
            now = time.time()
            m = notifystyles.next_repeat(self.messages, self._repeat_at, now)
            if m and not (self.locked() or getattr(self, "fs_open", False) or lockui.not_popped([m])):
                i = m.get("id")
                self._repeat_at[i] = now
                self.fs_open = True
                lockui.FS_STATE["how"] = None
                up.log.info("message again (repeat): %s", i)

                def done(i=i):
                    self.fs_open = False
                    self._repeat_at[i] = time.time()             # the wait starts when it has gone
                    how, seconds = lockui.FS_STATE.get("how") or ("t", 0)
                    msgviews.record_repeat(i, how, seconds)
                notifystyles.show([m], C, self, on_done=done)
        except Exception as e:  # noqa: BLE001
            up.log.warning("message repeat: %s", e)
        self.after(REPEAT_CHECK_MS, self._repeat_messages)

    def _verify_session(self) -> None:
        """Worker thread: re-check the login; the answer also brings the latest admin messages."""
        url, s = self.lock_url, self.session
        if not url or not s:
            return
        try:
            checked = auth.verify(url, s)
            if self.session is None:                 # logged out while the server was asked: verify() saved the login again
                auth.logout()
                return
            self.events.put(("auth", checked, ""))
        except auth.AuthError as e:
            if e.relogin:
                auth.logout()
                self.events.put(("auth", None, str(e)))
        except auth.Offline:
            pass

    def _resume_login(self) -> None:
        s, msg = auth.resume(self.lock_url)
        self.events.put(("auth", s, msg))
        # Windows starts BC Cloud before the internet is there: a PC that was off for some days asked for the password
        # although nobody had logged out. The saved login is tried again until the server has answered.
        while s is None and msg == auth.NO_INTERNET:
            time.sleep(RESUME_AGAIN_S)
            if self.session or not auth.load():
                return
            s, msg = auth.resume(self.lock_url)
            if not self.session and (s or msg != auth.NO_INTERNET):
                self.events.put(("auth", s, msg))

    def show_login(self, message: str = "", checking: bool = False) -> None:
        if not self.overlay:
            self._compact(True)
            self.overlay = lockui.LoginOverlay(self, dict(palette.SBI), self.logo, resource_path("bc_cloud_logo.png"))
            if self.update_card is not None:
                self.show_update_card(*self._upd_args)           # thin line on the login page
        self.overlay.lift()
        if self.update_card is not None:
            self.update_card.lift()
        self.after_idle(self._finish_page)
        if checking:
            self.overlay.checking()
        else:
            self.overlay.ask(message)

    def _compact(self, on: bool) -> None:
        """The login page is a small window in the middle of the screen; after the login the full window comes back."""
        if on:
            self.update_idletasks()
            self._full_geo = self.geometry()
            w, h = lockui.LoginOverlay.SIZE
            self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}+{(self.winfo_screenheight() - h) // 2}")
            self.title("BC Cloud · Login")
        else:
            self.geometry(self._full_geo)
            self.title("BC Cloud")

    def _on_auth(self, session, message: str) -> None:
        self._set_auth(session, message)
        self._login_checked = True
        threading.Thread(target=make_quick_link_shortcuts, daemon=True).start()    # icons only while logged in

    def _set_auth(self, session, message: str) -> None:
        if session is None:
            self.session = None
            self.show_login(message)
            return
        if getattr(session, "must_change", False):     # default password: choose an own one before using BC Cloud
            self.session = None
            self.show_login()
            self.overlay.ask_new(session)
            return
        self.session = session
        if not getattr(self, "_open_sent", False):
            self._open_sent = True
            auth.queue_event("open", "BC Cloud", up.APP_VERSION)
        self.flush_report()
        self.after(2000, self.poll_messages)         # check in at once ("online now" on the admin page)
        self._show_user()
        if self.overlay:
            self.overlay.destroy()
            self.overlay = None
            self._compact(False)
            self.after(300, self.health.ask)
            self.route(self.page)
            if self.update_card is not None:
                self.show_update_card(*self._upd_args)           # back to the full card
        self.after(900, self.first_questions)
        self.messages = auth.cached_messages()
        self.refresh_bell()
        self.after(800, self.show_new_messages)

    def first_questions(self) -> None:
        """After the login, with the window open: "I agree" once on every PC, then the devices if none are chosen yet."""
        if self.locked() or self.overlay or self.hidden or self.notice:
            return
        if not lockui.agreed() and not getattr(self, "_later", False):
            self._show_notice()
            return
        if up.my_devices() is None and self.manifest and not getattr(self, "_asked_devices", False):
            self._asked_devices = True
            self.choose_devices(first_time=True)
        self._rate_if_due()

    def _show_notice(self) -> None:
        if self.notice:
            self.notice.destroy()

        def done(yes: bool) -> None:
            self._later = not yes                      # "Not now": asked again at the next start
            self.notice.destroy()
            self.notice = None
            self.after(200, self.first_questions)
        self.notice = lockui.NoticeOverlay(self, C, done)
        self._finish_page()

    def _show_user(self) -> None:
        self._bank_labels()
        if self.session:
            self._user_text()                                                # opens Profile
            self.user_btn.pack(side="right", padx=(0, 10), after=self.lang_sw)
        self._header_room()

    def _user_text(self, name: bool = True) -> None:
        """The KO code and the name of the BC, the name cut short so that everything else in the bar keeps its place."""
        s = self.session
        who = " ".join((s.name or "").split()) if name else ""
        if who.upper() == s.user_id.upper():
            who = ""
        self.user_btn.config(text=f" {s.user_id}" + (f" · {who if len(who) <= 18 else who[:17].rstrip() + '…'}" if who else ""))

    def flush_report(self) -> None:
        url, s_ = self.lock_url, self.session
        if url and s_:
            threading.Thread(target=auth.flush_events, args=(url, s_), daemon=True).start()

    def _rate_if_due(self) -> None:
        """The star rating when it is time for it, but never over an installation or another question."""
        if self.locked() or self.overlay or self.hidden or self.notice or self.rate or self.plq or \
                self.is_admin() or not self.session:
            return
        if not rating.due(self.session.user_id, self._just_installed, since=lockui.agreed_at()):
            return
        if self.busy or (self.install_win and self.install_win.winfo_exists()) or self.tk.call("grab", "current") or \
                (self.page == "Feedback" and self._fb_draft.get("text")):
            self._rate_soon()
            return
        self._ask_now()

    def _ask_now(self) -> None:
        rating.asked(self.session.user_id)
        self.ask_rating()

    def _rate_from_tray(self) -> None:
        """Most agents leave BC Cloud as the icon by the clock. Without stars its window opens with the question once a
        day, only when the desktop is in front: never over the bank's page, an installation or a message."""
        self.after(60000, self._rate_from_tray)
        s = self.session
        if not self.hidden or not s or self.locked() or self.overlay or self.notice or self.plq or self.is_admin() or self.busy or \
                up.my_devices() is None or not lockui.agreed() or not rating.no_stars(s.user_id) or \
                not rating.due(s.user_id, self._just_installed, since=lockui.agreed_at()) or \
                (self.install_win and self.install_win.winfo_exists()) or self.tk.call("grab", "current") or \
                not rating.desk_free():
            return
        self.show_window()
        self._ask_now()

    # ------------------------------------------------------------- BOB: the PR2 setting of the PLQ-35 (plqsetup.py)
    def _plq_free(self) -> bool:
        """A BOB agent with this printer's software, nothing else on the screen, and nobody working on the bank's page:
        asking the printer takes it for a moment."""
        st = self.statuses.get(plqsetup.PACKAGE)
        return bool(self.session and self.manifest and not self.is_admin() and self.bank_key() == "bob" and st and st.installed
                    and not (self.locked() or self.overlay or self.notice or self.rate or self.plq or self.busy or self._plq_busy)
                    and not (self.install_win and self.install_win.winfo_exists()) and not self.tk.call("grab", "current")
                    and up.my_devices() is not None and lockui.agreed()
                    and ((not self.hidden and self.focus_displayof() is not None) or rating.desk_free()))

    def _plq_tick(self) -> None:
        self.after(60000, self._plq_tick)
        if time.monotonic() < self._plq_next or not plqsetup.due() or not self._plq_free():
            return
        self._plq_busy, self._plq_next = True, time.monotonic() + 600    # printer off or in use: again in 10 minutes

        def work():
            got = ""
            try:
                got = plqsetup.look()
            except Exception as e:  # noqa: BLE001
                up.log.warning("printer setup: %s", e)
            self.events.put(("call", self._plq_looked, got))
        threading.Thread(target=work, daemon=True).start()

    def _plq_looked(self, got: str) -> None:
        self._plq_busy = False
        if got == plqprinter.READY:
            plqsetup.set_done()
            self._plq_report(got)
        elif got == plqprinter.NOT_PR2 and self._plq_free():
            plqsetup.asked()
            self._plq_report(got)
            if self.hidden:
                self.show_window()
            self._plq_ask()

    def _plq_ask(self) -> None:
        if self.plq:
            self.plq.destroy()
        self.plq = plqsetup.Question(self, C, self._plq_did, self._plq_help, self._plq_close, lambda parent:
                                     lockui.language_switch(parent, C["bg"], C["muted"], C["blue"], self.set_language))
        self._finish_page()

    def _plq_close(self) -> None:
        if self.plq:
            self.plq.destroy()
            self.plq = None

    def _plq_did(self) -> None:
        """ "I did it": the printer is asked, the answer decides."""
        if not self.plq or self._plq_busy:
            return
        self._plq_busy = True
        self.plq.tell("Checking the printer…", "orange", busy=True)

        def work():
            got = plqprinter.NOT_FOUND
            try:
                got = plqsetup.check()
            except Exception as e:  # noqa: BLE001
                up.log.warning("printer setup: %s", e)
            self.events.put(("call", self._plq_checked, got))
        threading.Thread(target=work, daemon=True).start()

    def _plq_checked(self, got: str) -> None:
        self._plq_busy = False
        if got == plqprinter.READY:
            plqsetup.set_done()
        self._plq_report(got, "CSP pressed I did it. ")
        if self.plq:
            if got == plqprinter.READY:
                self.plq.finished()
            else:
                self.plq.tell(plqsetup.SAY[got], "red")

    def _plq_help(self) -> None:
        auth.queue_event("feedback", "BC Cloud", up.APP_VERSION, detail="Needs help: Epson PLQ-35 printer setting "
                         "(I/F mode Single, Interface USB, Software PR2)")
        self.flush_report()
        if self.plq:
            self.plq.help.config(state="disabled")
            self.plq.tell("Your request for help is sent to the BC Cloud admin.", "green")

    def _plq_report(self, got: str, how: str = "") -> None:
        """Admin page, Reports: is the printer of this agent set right?"""
        auth.queue_event("printer", "Epson PLQ-35 setting", "PR2", got == plqprinter.READY, f"{how}Printer: {got}")
        self.flush_report()

    def _rate_soon(self) -> None:
        """Look again in a moment (one timer at a time)."""
        if getattr(self, "_rate_timer", None):
            self.after_cancel(self._rate_timer)

        def again():
            self._rate_timer = None
            self._rate_if_due()
        self._rate_timer = self.after(2000, again)

    def ask_rating(self) -> None:
        if self.rate:
            self.rate.destroy()
        self.rate = rating.Question(self, C, self._rate_draft, self._rated, lambda parent: lockui.language_switch(
            parent, C["bg"], C["muted"], C["blue"], self.set_language))
        self._finish_page()

    def close_rating(self) -> None:
        if self.rate:
            self.rate.destroy()
            self.rate = None
        self._rate_draft.clear()

    def _rated(self, stars: int, detail: str) -> None:
        self.close_rating()
        self._send_feedback(stars, detail)
        self.set_status("Thank you for your rating.")

    def _send_feedback(self, stars: int, detail: str) -> None:
        """To the admin page. Kept on the PC and sent later when there is no internet."""
        if stars and self.session:
            rating.save(self.session.user_id, stars)
            self._just_installed = False
        auth.queue_event("rating" if stars else "feedback", "BC Cloud", up.APP_VERSION, detail=detail, rating=stars)
        self.flush_report()

    def show_feedback(self) -> None:
        """At any time: stars if the agent wants, and what they want to tell the admin."""
        if not self._clicked and self._fb_form and self._fb_form.winfo_exists():
            return                                   # a refresh by BC Cloud itself: leave the agent typing
        if self._clicked:
            self._fb_thanks = False
        self.clear()
        self.heading("Feedback", "Tell us about a problem, or what you want in BC Cloud.")
        f = self.card()
        if self._fb_thanks:
            self._fb_form = None
            tk.Label(f, text="✓ " + T("Thank you. Your feedback goes to the BC Cloud admin."), bg="white", fg=C["green_text"],
                     font=("Segoe UI Semibold", 12), wraplength=640, justify="left").pack(anchor="w", padx=18, pady=(18, 10))
            self.button(f, "Write again", lambda: self.route("Feedback", clicked=True), False).pack(
                anchor="w", padx=18, pady=(0, 18))
            return

        def done(stars, detail):
            self._send_feedback(stars, detail)
            self._fb_thanks = True
            self._fb_form = None
            self.route("Feedback")
        self._fb_form = rating.Form(f, C, self._fb_draft, done, page=True)
        self._fb_form.pack(fill="x", padx=18, pady=(8, 14))

    def locked(self) -> bool:
        return bool(self.lock_url) and self.session is None

    def logout(self) -> None:
        """A CSP logs out only with the admin's permission; the admin's own User IDs log out at once."""
        if not self.session:
            return
        if self.session.admin or not self.lock_url:
            if messagebox.askyesno("BC Cloud", T("Log out of BC Cloud on this PC?")):
                self.logged_out()
            return
        lockui.logout_dialog(self, C, self.lock_url, self.session, self.logged_out)

    def logged_out(self, _=None) -> None:
        auth.logout()
        self.session = None
        self.user_btn.pack_forget()
        if self.notice:
            self.notice.destroy()
            self.notice = None
        self.close_rating()
        self._plq_close()
        self._fb_draft.clear()
        self._just_installed = False
        self.show_login("")
        threading.Thread(target=make_quick_link_shortcuts, daemon=True).start()    # takes the icons away

    def change_password(self) -> None:
        if self.session and self.lock_url:
            lockui.change_password_dialog(self, C, self.lock_url, self.session,
                                          lambda s2: setattr(self, "session", s2))

    # ------------------------------------------------------------------ bell / messages
    def refresh_bell(self) -> None:
        n = len(lockui.unread(self.messages))
        self.bell_btn.config(text=f" {n}" if n else "")
        self.nav["Notifications"].set(note=str(n) if n else "")

    def open_messages(self) -> None:
        if self.locked():
            return
        if self.msg_win and self.msg_win.winfo_exists():
            self.msg_win.lift()
            return
        self.msg_win = lockui.MessagesWindow(self, C, self.messages)

    def _show_pending(self) -> list[up.Package]:
        """What this PC still needs for its bank; the line at the top says how much."""
        m, statuses, chosen = self.manifest, self.statuses, up.my_devices()
        pending = [p for p in self.packages() if statuses.get(p.id) and statuses[p.id].needs_action
                   and up.wanted(p, statuses[p.id], chosen)]
        if m.source != "online":
            self.set_status("Offline", "orange")
        elif pending:
            upd = sum(1 for p in pending if statuses[p.id].state != "Not installed")
            new = len(pending) - upd
            parts = ([f"{upd} update{'s' if upd > 1 else ''}"] if upd else []) + ([f"{new} to install"] if new else [])
            self.set_status(" · ".join(parts), "orange")
        else:
            self.set_status("Up to date", "green")
        return pending

    def _on_checked(self, m: up.Manifest, statuses: dict) -> None:
        self.manifest, self.statuses = m, statuses
        self._bank_labels()
        self._header_room()
        pending = self._show_pending()
        self.after(200, self.health.ask)
        if up.app_update_available(m):
            auto = getattr(sys, "frozen", False) and auto_update_allowed(m.app["version"])
            self.show_update_card(up.display_version(m.app), auto)
            if auto:
                self.after(5000, lambda: self.update_self(auto=True))
                return                                   # the new version installs the rest
        else:
            self.hide_update_card()
        self.route(self.page)
        self._rate_soon()                                # also in a window that stays open for days
        if up.my_devices() is None and not self.locked() and not self.hidden and not getattr(self, "_asked_devices", False):
            self.after(700, self.first_questions)
            return
        if self._put_right():
            return
        if getattr(self, "auto_install_all", False) and pending:
            self.auto_install_all = False
            self.after(600, lambda: self.run_install(pending, ask=False))
            return
        if self.hidden and pending:
            key = sorted(f"{p.id}={p.version}" for p in pending)
            try:
                last = json.loads(NOTIFY_FILE.read_text())
            except Exception:  # noqa: BLE001
                last = {}
            import time as _t
            if last.get("key") != key or _t.time() - last.get("t", 0) > 12 * 3600:
                try:
                    NOTIFY_FILE.write_text(json.dumps({"key": key, "t": _t.time()}))
                except OSError:
                    pass
                self.show_window()                 # updates waiting: open the window from the clock icon
        mandatory = [p for p in pending if p.mandatory]
        if mandatory:
            if self.hidden:
                self.show_window()
            self.after(600, lambda: self.run_install(mandatory, ask=False))

    def _put_right(self) -> bool:
        """Installations that were cut off go on, damaged software is installed fresh (repair.py). True = it starts now.
        Not without internet, and not while an SBI Kiosk window is open: that comes at a later check."""
        if self.locked() or self.manifest.source != "online" or kiosk.in_use():
            return False
        own = self.packages(self.bank_key())
        todo, fresh, gave_up = repair.plan(own, self.statuses)
        for p in gave_up:
            up.log.error("%s: cut off again and again, not started by itself any more", p.id)
            auth.queue_event("install", p.name, p.version, False, "Cut off again and again (PC off or BC Cloud ended)")
        for p in own:
            if p.id not in self.damaged or p in todo or not p.url:
                continue
            repair.note_repair(p.id)
            again = p.id in installhelp.FRESH
            up.log.warning("%s is installed, but its service or program is gone%s", p.id, ": installing it fresh" if again else "")
            auth.queue_event("install", p.name, p.version, False, "Installed, but its service or program is gone" +
                             (" · BC Cloud installs it fresh now" if again else " · press Reinstall on Device Tools"))
            if again:
                todo.append(p)
                fresh.add(p.id)
        self.damaged = []
        self.flush_report()
        if not todo:
            return False
        up.log.info("putting right: %s", ", ".join(p.id + (" (fresh)" if p.id in fresh else "") for p in todo))
        if self.hidden:
            self.show_window()
        self.after(600, lambda: self.run_install(todo, force=fresh, ask=False))
        return True

    # ------------------------------------------------------------------ install / uninstall
    def install_all(self) -> None:
        pkgs = [p for p in self.my_packages() if self.statuses.get(p.id) and self.statuses[p.id].needs_action]
        if not pkgs:
            messagebox.showinfo("BC Cloud", T("All managed software is already up to date."))
            return
        self.run_install(pkgs)

    def run_install(self, pkgs: list[up.Package], force: "bool | set[str]" = False, ask: bool = True,
                    quiet: bool = False) -> None:
        """quiet: asked for by the admin (remoteinstall.py): a small note in the corner in place of the window."""
        if self.locked():
            self.show_login("Log in first.")
            return
        if self.busy:
            messagebox.showinfo("BC Cloud", T("Please wait, BC Cloud is still working."))
            return
        own = {p.id for p in self.packages(self.bank_key())}
        pkgs = [p for p in pkgs if p.id in own]            # never another bank's software
        if not pkgs:
            return
        if ask:
            names = "\n".join(f"  • {p.name}  →  {p.version or 'latest'}" for p in pkgs)
            if not messagebox.askyesno(T("BC Cloud — Prepare System"),
                                       T(f"The following components will be installed / updated:\n\n{names}\n\n"
                                       "Older versions are removed automatically first.\n"
                                       "Please close the bank kiosk and browser windows.\n\nContinue?")):
                return
        if quiet:
            self.install_win = None
        else:
            self._open_install_window(pkgs)
        self._worker(self._install, pkgs, force)

    def updating(self) -> bool:
        """A new BC Cloud is about to install itself."""
        return bool(getattr(sys, "frozen", False) and self.manifest and up.app_update_available(self.manifest)
                    and auto_update_allowed(self.manifest.app["version"]))

    def run_reinstall(self, pkgs: list[up.Package]) -> None:
        """Device Tools: take the old software off completely, with its folders on C:, and install it fresh."""
        if self.busy:
            messagebox.showinfo("BC Cloud", T("Please wait, BC Cloud is still working."))
            return
        names = "\n".join(f"  • {p.name}" for p in pkgs)
        if messagebox.askyesno(T("BC Cloud — Reinstall"),
                               T(f"These will be removed completely and installed fresh:\n\n{names}\n\n"
                                 "Their old folders on C: are deleted too. The new files are downloaded first.\n"
                                 "Please close the bank kiosk and browser windows.\n\nContinue?"), icon="warning"):
            self.run_install(pkgs, force=True, ask=False)

    def _open_install_window(self, pkgs) -> None:
        w = tk.Toplevel(self)
        w.title(T("BC Cloud — Installing"))
        w.configure(bg="white")
        w.geometry(f"560x{226 + 34 * len(pkgs)}+{self.winfo_x() + 170}+{self.winfo_y() + 90}")
        w.transient(self)
        w.resizable(False, False)
        tk.Label(w, image=self.look.picture("look_logo.png", 130), bg="white").pack(anchor="w", padx=16, pady=(14, 8))
        self.iw_title = tk.Label(w, text=T("Preparing..."), bg="white", fg=C["text"], font=("Segoe UI Semibold", 11))
        self.iw_title.pack(anchor="w", padx=16)
        self.iw_detail = tk.Label(w, text="", bg="white", fg=C["muted"], font=("Segoe UI", 9), wraplength=520,
                                  justify="left")
        self.iw_detail.pack(anchor="w", padx=16, pady=(2, 6))
        self.iw_bar = ttk.Progressbar(w, mode="determinate", maximum=100)
        self.iw_bar.pack(fill="x", padx=16)
        line = tk.Frame(w, bg="white")
        line.pack(fill="x", padx=16, pady=(2, 8))
        self.iw_pct = tk.Label(line, text="", bg="white", fg=C["text"], font=("Segoe UI Semibold", 10))
        self.iw_pct.pack(side="left")
        self.iw_time = tk.Label(line, text="", bg="white", fg=C["muted"], font=("Segoe UI", 9))
        self.iw_time.pack(side="right")
        self.iw_since = None
        self.iw_rows = {}
        for p in pkgs:
            r = tk.Frame(w, bg=C["soft"], highlightbackground=C["line"], highlightthickness=1)
            r.pack(fill="x", padx=16, pady=2)
            tk.Label(r, text=p.name, bg=C["soft"], fg=C["text"], font=("Segoe UI Semibold", 9)).pack(
                side="left", padx=10, pady=5)
            s = tk.Label(r, text=T("Waiting"), bg=C["soft"], fg=C["muted"], font=("Segoe UI Semibold", 9))
            s.pack(side="right", padx=10)
            self.iw_rows[p.id] = s
        self.iw_btns = tk.Frame(w, bg="white")
        self.iw_btns.pack(fill="x", padx=16, pady=10, side="bottom")
        self.install_win = w
        self._iw_clock(w)

    def _iw_clock(self, w) -> None:
        """The time the software takes so far: it moves also while a silent setup says nothing."""
        if self.install_win is not w or not w.winfo_exists():
            return
        if self.iw_since is not None:
            s = int(time.monotonic() - self.iw_since)
            self.iw_time.config(text=f"{s // 60}:{s % 60:02d}")
        self.after(1000, self._iw_clock, w)

    def _iw(self, what: str, *args) -> None:
        w = self.install_win
        if not w or not w.winfo_exists():
            return
        if what == "title":
            self.iw_title.config(text=T(args[0]))
        elif what == "detail":
            self.iw_detail.config(text=T(args[0]))
        elif what == "start":                            # the next software
            self.iw_since = time.monotonic()
            self.iw_bar.config(value=0)
            self.iw_pct.config(text="")
        elif what == "percent":                          # row, "Downloading" or "Installing", percent, what comes after it
            pid, word, pct, more = args
            self.iw_bar.config(value=pct)
            text = T(f"{word} {pct:.0f}%")
            self.iw_pct.config(text=text + (" · " + T(more) if more else ""))
            self.iw_rows[pid].config(text=text, fg=C["blue"])
        elif what == "end":                              # of one software
            self.iw_since = None
            self.iw_bar.config(value=100 if args[0] else 0)
            self.iw_pct.config(text="100%" if args[0] else "")
        elif what == "row":
            pid, text, kind = args
            self.iw_rows[pid].config(text=T(text), fg=C.get(kind, C["blue"]))
        elif what == "fit":                              # a long text must not push the buttons out
            w.update_idletasks()
            if w.winfo_reqheight() > w.winfo_height():
                w.geometry(f"560x{w.winfo_reqheight()}")

    def _iw_ask(self, restart: bool, missing: list[str], go: threading.Event) -> None:
        """Before the installation: what can make it fail. It goes on by itself after a minute (nobody may be there)."""
        w = self.install_win
        if not w or not w.winfo_exists():
            go.set()
            return
        lines = [f"{name} is not plugged in. Connect its USB cable now." for name in missing]
        if restart:
            lines.append("Windows is waiting for a restart. Restart the PC first, then install.")
        self._iw("title", "Before installing")
        self.iw_detail.config(text="\n".join(map(T, [*lines, "It goes on by itself in 1 minute."])))

        def start():
            go.set()
            for b in buttons:
                if b.winfo_exists():
                    b.destroy()
        buttons = [self.button(self.iw_btns, "Install now", start, not restart)]
        buttons[0].pack(side="right")
        if restart:
            b = self.button(self.iw_btns, "Restart Windows",
                            lambda: subprocess.run(["shutdown", "/r", "/t", "5"], check=False), True)
            b.pack(side="right", padx=8)
            buttons.append(b)
        self._iw("fit")
        self.after(60000, lambda: None if go.is_set() else start())

    def _look_first(self, pkgs: list[up.Package]) -> None:
        self.events.put(("call", self._iw, "title", "Checking this PC"))
        restart, missing = installhelp.restart_pending(), installhelp.missing_devices(pkgs)
        if restart or missing:
            go = threading.Event()
            self.events.put(("call", self._iw_ask, restart, missing, go))
            go.wait(65)

    def _install(self, pkgs: list[up.Package], force) -> None:
        """force: True = all of them fresh; a set of package ids = only those (repair.py)."""
        results = []
        self.events.put(("status", "Installing...", "orange"))
        cut = {k for k, v in repair.left().items() if v.get("phase") == "changing"}
        ended = bool(cut) and repair.settle(lambda msg: self.events.put(("call", self._iw, "detail", msg + "…")))
        fresh = {p.id for p in pkgs} if force is True else set(force or ())
        repair.begin(pkgs, fresh)
        self._look_first(pkgs)
        for i, p in enumerate(pkgs):
            self.events.put(("call", self._iw, "title", f"Installing {i + 1} of {len(pkgs)}: {p.name}"))
            self.events.put(("call", self._iw, "start"))
            self.events.put(("call", self._iw, "row", p.id, "Working…", "blue"))
            self.events.put(("call", self.remote.note.step, p.name))

            def report(msg, p=p):
                self.events.put(("call", self._iw, "detail", msg + "…"))
                n = installhelp.steps_done(msg)
                if n is not None:
                    pct = n * 100 / installhelp.STEPS
                    self.events.put(("call", self._iw, "percent", p.id, "Installing", pct, f"Step {n + 1} of {installhelp.STEPS}"))
                    self.events.put(("call", self.remote.note.progress, "Installing", pct))

            def progress(done, total, p=p):
                if total:
                    pct = done * 100 / total
                    self.events.put(("call", self._iw, "percent", p.id, "Downloading", pct, ""))
                    self.events.put(("call", self.remote.note.progress, "Downloading", pct))
                    self.events.put(("call", self._iw, "detail",
                                     f"Downloading… {done / 1e6:.1f} / {total / 1e6:.1f} MB"))

            if ended and force is not True and p.id in cut and not up.package_status(p).needs_action:
                o = installhelp.Outcome(up.Result(True, "Installed"))      # the setup of before came to its end by itself
            else:
                o = installhelp.install(p, report, progress, reinstall=p.id in fresh,
                                        changing=lambda p=p: repair.changing(p.id))
            repair.finished(p.id, o.reason)
            r = o.result
            results.append((p, o))
            auth.queue_event("install", p.name, p.version, r.ok, o.detail)
            self.events.put(("call", self.flush_report))     # the admin sees a failure while the others still install
            self.events.put(("call", self._refresh_one, p.id, up.package_status(p)))
            self.events.put(("call", self._iw, "row", p.id, "✓ Verified" if r.ok else "✗ Failed",
                             "green" if r.ok else "red"))
            self.events.put(("call", self._iw, "end", r.ok))
        self.refresh_after = True
        self.events.put(("call", self._install_done, results, force))

    def _refresh_one(self, pid: str, status: up.Status) -> None:
        """Update one row behind the install window as soon as that package finishes."""
        self.statuses[pid] = status
        self.route(self.page)
        if self.install_win and self.install_win.winfo_exists():
            self.install_win.lift()

    def _install_done(self, results, force: bool = False) -> None:
        failed = [(p, o) for p, o in results if not o.result.ok]
        self.gate.installed()
        quiet = self.remote.running                      # asked for by the admin: no stars for the CSP after it
        self.remote.finished(results)
        if any(o.result.ok and p.id == plqsetup.PACKAGE for p, o in results):
            plqsetup.installed_again()
        if not quiet and any(o.result.ok for _, o in results):
            self._just_installed = True
            self._rate_soon()                            # when the window of the installation is closed
        reboot = any(o.result.reboot or "Restart the PC" in o.advice for _, o in results)
        if self.install_win and self.install_win.winfo_exists():
            if failed:
                self._iw("title", "Installation completed with errors.")
                self.iw_detail.config(text="\n".join(f"{p.name}: {T(o.advice)}" for p, o in failed))
            else:
                self._iw("title", "Installation completed successfully.")
                self._iw("detail", "Restart required to finish one or more changes." if reboot
                         else f"{len(results)} component(s) installed and verified.")
            self.button(self.iw_btns, "Close", self.install_win.destroy, False).pack(side="right")
            if failed:
                def again(pkgs=[p for p, _ in failed]):
                    if not self.busy:
                        self.install_win.destroy()
                    self.run_install(pkgs, force, ask=False)
                self.button(self.iw_btns, "Try again", again, not reboot).pack(side="right", padx=8)
            if reboot:
                self.button(self.iw_btns, "Restart Windows",
                            lambda: subprocess.run(["shutdown", "/r", "/t", "5"], check=False), True).pack(
                    side="right", padx=8)
            self._iw("fit")
            if not failed and not reboot:                # everything is there: nobody has to press Close
                self.after(CLOSE_AFTER_MS, lambda w=self.install_win: w.winfo_exists() and w.destroy())

    def _ticked(self) -> list[up.Package]:
        return [p for p in self.my_packages() if p.id in self.selected]

    def install_selected(self) -> None:
        pk = [p for p in self._ticked() if self.status_text(p) in ("Not Installed", "Update Available")]
        if not pk:
            messagebox.showinfo("BC Cloud", T("Tick the software to install (☐ in the first column). "
                                "Only items that are not installed or have an update are installed."))
            return
        self.run_install(pk)

    def uninstall_selected(self) -> None:
        pk = [p for p in self._ticked() if self.statuses.get(p.id) and self.statuses[p.id].installed]
        if not pk:
            messagebox.showinfo("BC Cloud", T("Tick the installed software to uninstall (☐ in the first column)."))
            return
        names = "\n".join("• " + p.name for p in pk)
        if not messagebox.askyesno("BC Cloud", T(f"Uninstall these from this PC?\n\n{names}")):
            return

        def work():
            failed = []
            for i, p in enumerate(pk):
                self.events.put(("status", f"Removing {i + 1}/{len(pk)}: {p.name}...", "orange"))
                r = up.uninstall_package(p)
                repair.finished(p.id)
                auth.queue_event("uninstall", p.name, p.version, r.ok, "" if r.ok else r.message)
                self.events.put(("call", self._refresh_one, p.id, up.package_status(p)))
                if not r.ok:
                    failed.append(f"{p.name}: {r.message}")
            self.refresh_after = True
            self.selected -= {p.id for p in pk}
            msg = ("Not removed:\n" + "\n".join(failed)) if failed else f"{len(pk)} item(s) uninstalled."
            self.events.put(("call", lambda: (messagebox.showwarning if failed else messagebox.showinfo)(
                "BC Cloud", T(msg))))
        self._worker(work)

    def run_uninstall(self, p: up.Package) -> None:
        if not messagebox.askyesno("BC Cloud", T(f"Uninstall {p.name} from this PC?")):
            return

        def work():
            self.events.put(("status", f"Removing {p.name}...", "orange"))
            r = up.uninstall_package(p)
            repair.finished(p.id)
            auth.queue_event("uninstall", p.name, p.version, r.ok, "" if r.ok else r.message)
            self.flush_report()
            self.events.put(("call", self._refresh_one, p.id, up.package_status(p)))
            self.refresh_after = True
            self.events.put(("call", lambda: messagebox.showinfo("BC Cloud", T(f"{p.name} was uninstalled."))
                             if r.ok else messagebox.showerror("BC Cloud", T(r.message))))
        self._worker(work)

    # ------------------------------------------------------------------ tools
    def run_tool(self, fn, *args, confirm: bool = False, then=None) -> None:
        if confirm and not messagebox.askyesno(
                T("BC Cloud — Advanced Repair"),
                T("This is an advanced Windows repair action.\n\nIt can remove Morpho configuration data or change "
                "the USB device state.\nContinue only if Morpho L1 RD is being repaired."), icon="warning"):
            return

        def work():
            self.events.put(("status", "Working...", "orange"))
            ok, msg = fn(*args)
            self.refresh_after = True
            self.events.put(("call", lambda: (messagebox.showinfo if ok else messagebox.showwarning)("BC Cloud", T(msg))))
            if then:
                self.events.put(("call", then))
        self._worker(work)

    def fix_fingerprint(self) -> None:
        """First what is safe while the bank page is open; the certificate only when that did not help."""
        def work():
            self.events.put(("status", "Checking Morpho...", "orange"))
            what, msg = known.finger_help()
            self.refresh_after = True
            self.events.put(("call", (lambda: self.after(400, self._renew_certificate)) if what == "ready" else
                             lambda: (messagebox.showinfo if what == "done" else messagebox.showwarning)("BC Cloud", T(msg))))
            self.events.put(("call", self.flush_report))
        self._worker(work)

    def _renew_certificate(self) -> None:
        if messagebox.askyesno("BC Cloud", T("Only when the Morpho device is connected but the finger is not captured.\n\n"
                                             "The internet must be on. The device is registered again.\n\nContinue?")):
            self.run_tool(morphocert.fix)

    def clear_cookies(self) -> None:
        if not messagebox.askyesno("BC Cloud", T("Chrome and Edge will be closed, then cookies, cache and Windows "
                                   "TEMP files will be cleared.\n\nContinue?")):
            return

        def work():
            self.events.put(("status", "Clearing...", "orange"))
            ok, msg = tools.clear_browser_cookies()
            self.events.put(("status", "Cookies & Temp Cleared", "green"))
            self.events.put(("call", lambda: messagebox.showinfo(T("BC Cloud — Clear Complete"), T(msg))))
        self._worker(work)

    # ------------------------------------------------------------------ self update / misc
    def update_self(self, auto: bool = False) -> None:
        if not self.manifest or (self.locked() and not auto):
            return
        if auto:
            if self.busy:                                # an install is running: update right after it
                self.after(5000, lambda: self.update_self(auto=True))
                return
            note_auto_update(self.manifest.app["version"])

        def work():
            try:
                r = up.self_update(self.manifest, lambda s: self.events.put(("status", s, "orange")),
                                   relaunch_args="--tray" if self.hidden else "")
            except Exception as e:  # noqa: BLE001
                r = up.Result(False, f"BC Cloud update failed: {e}")
            self.events.put(("call", self._self_updated, r))
        self._worker(work)

    def show_update_card(self, version: str, auto: bool) -> None:
        """Phone-style update notice at the bottom-right of the window. On the login page it is one
        thin line at the very bottom, so it never covers the User ID and Password boxes."""
        self.hide_update_card()
        self._upd_args = (version, auto)
        if self.overlay:
            bar = tk.Frame(self, bg=C["blue"])
            bar.place(relx=0, rely=1, anchor="sw", relwidth=1, height=26)
            self.update_msg = tk.Label(bar, text=T(f"⬆  Updating BC Cloud to {version}…" if auto
                                                   else f"⬆  BC Cloud {version} is ready"), bg=C["blue"], fg="white",
                                       font=("Segoe UI", 8))
            self.update_msg.pack(side="left", padx=(10, 0), fill="y")
            if not auto:
                tk.Button(bar, text=T("Update now"), command=lambda: self.update_self(auto=True), bg="white",
                          fg=C["blue"], bd=0, relief="flat", font=("Segoe UI Semibold", 8), cursor="hand2",
                          padx=8).pack(side="right", padx=6, pady=3)
            bar.lift()
            self.update_card = bar
            return
        card = tk.Frame(self, bg="white", highlightbackground=C["frame"], highlightthickness=1)
        card.place(relx=1, rely=1, x=-18, y=-18, anchor="se", width=330)
        row = tk.Frame(card, bg="white")
        row.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(row, text="⬆", bg=C["blue"], fg="white", font=("Segoe UI", 14, "bold"), width=2).pack(side="left")
        tx = tk.Frame(row, bg="white")
        tx.pack(side="left", padx=10)
        tk.Label(tx, text=T("BC Cloud update"), bg="white", fg=C["text"], font=("Segoe UI Semibold", 10)).pack(anchor="w")
        tk.Label(tx, text=T(f"Version {version} is ready"), bg="white", fg=C["muted"], font=("Segoe UI", 9)).pack(anchor="w")
        self.update_msg = tk.Label(card, text=T("Installing in a few seconds… BC Cloud will reopen by itself."
                                          if auto else "Tap Update now to install."), bg="white", fg=C["muted"],
                                   font=("Segoe UI", 8), wraplength=300, justify="left")
        self.update_msg.pack(anchor="w", padx=14)
        btns = tk.Frame(card, bg="white")
        btns.pack(fill="x", padx=14, pady=(6, 12))
        self.button(btns, "Update now", lambda: self.update_self(auto=True), True).pack(side="right")
        card.lift()
        self.update_card = card

    def hide_update_card(self) -> None:
        if self.update_card is not None:
            self.update_card.destroy()
            self.update_card = None

    def _self_updated(self, r: up.Result) -> None:
        if r.ok:
            self._stop_tray()
            self.destroy()
            return
        if not r.message:                              # a fresh update list says this is the newest BC Cloud
            self.hide_update_card()
            self.set_status("Up to date", "green")
            return
        # no pop-up over the agent's work: say it on the card, the 10-minute check tries again by itself
        up.log.warning("self-update failed: %s", r.message)
        self.set_status("Update will retry", "orange")
        if self.update_card is not None and getattr(self, "update_msg", None) is not None:
            try:
                self.update_msg.config(text=T("Update did not finish. BC Cloud will try again by itself in a few minutes."),
                                       fg=C["orange"])
            except tk.TclError:
                pass

    def open_log(self) -> None:
        if hasattr(os, "startfile"):
            os.startfile(str(up.LOGS))
        else:
            messagebox.showinfo("Logs", str(self.log_path))


# ---------------------------------------------------------------------- background check
TASK_LOGON = r"BC Cloud\Update check at login"
TASK_TIMER = r"BC Cloud\Check every 10 minutes"
OLD_TASKS = (r"BC Cloud\Update check every 3 hours", r"BC Cloud\Check every 30 minutes")
INSTALL_DIR = installguard.INSTALL_DIR
INSTALLED_EXE = INSTALL_DIR / "BC Cloud.exe"
PUBLIC_DESKTOP = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop"
SHORTCUT = PUBLIC_DESKTOP / "BC Cloud.lnk"
MAIN_MUTEX = "Local\\BCCloudMainWindow"
NOTIFY_FILE = up.ROOT / "notified.json"
SHOW_FLAG = up.ROOT / "show_window.flag"
ALIVE_FILE = up.ROOT / "alive.txt"           # written every 30 s by a working BC Cloud window
FROZEN_AFTER_S = 20 * 60                     # longer than any normal wait (dialogs, installs)
STUCK_AFTER_S = 120                          # the CSP clicks the icon, no window comes, and no mark for so long: stuck


def _mutex(create: bool) -> bool:
    """create=True: become the one BC Cloud of this Windows user; False = there is one already. create=False: is there one?"""
    if os.name != "nt":
        return create
    import ctypes
    k32 = ctypes.windll.kernel32
    if create:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        h = k32.CreateMutexW(None, False, MAIN_MUTEX)
        if h and ctypes.get_last_error() == 183:         # ERROR_ALREADY_EXISTS: another start was a moment faster
            k32.CloseHandle(ctypes.c_void_p(h))
            return False
        App._mutex_handle = h
        return True
    h = k32.OpenMutexW(0x00100000, False, MAIN_MUTEX)    # SYNCHRONIZE
    if h:
        k32.CloseHandle(h)
        return True
    return False


def _same_file(a: Path, b: Path) -> bool:
    try:
        if a.stat().st_size != b.stat().st_size:
            return False
        import hashlib
        return hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(b.read_bytes()).digest()
    except OSError:
        return False


def make_shortcut(force: bool = False) -> None:
    """'BC Cloud' icon on every user's desktop, pointing at the copy in Program Files.
    Put back automatically if someone deletes it."""
    if os.name != "nt" or not INSTALLED_EXE.exists() or (SHORTCUT.exists() and not force):
        return
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:BCC_LNK);"
          "$s.TargetPath=$env:BCC_EXE;$s.WorkingDirectory=$env:BCC_DIR;$s.IconLocation=$env:BCC_EXE+',0';"
          "$s.Description='BC Cloud - software and device management';$s.Save()")
    env = up.child_env()
    env.update(BCC_LNK=str(SHORTCUT), BCC_EXE=str(INSTALLED_EXE), BCC_DIR=str(INSTALL_DIR))
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=60, env=env, check=False,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # noqa: BLE001
        up.log.warning("shortcut: %s", e)


KIOSK_CFG_FILE = up.ROOT / "kiosk_window.json"


def load_kiosk_cfg() -> dict | None:
    """SBI Kiosk window settings for this PC's agent (from the update list), None = normal browser."""
    try:
        d = json.loads(KIOSK_CFG_FILE.read_text("utf-8"))
        return d if isinstance(d, dict) and d.get("url") else None
    except (OSError, ValueError):
        return None


def save_kiosk_cfg(cfg: dict | None) -> None:
    if cfg == load_kiosk_cfg():
        return
    try:
        if cfg:
            up.ROOT.mkdir(parents=True, exist_ok=True)
            KIOSK_CFG_FILE.write_text(json.dumps(cfg), encoding="utf-8")
        else:
            KIOSK_CFG_FILE.unlink(missing_ok=True)
        up.log.info("SBI Kiosk window: %s", "on" if cfg else "off")
    except OSError as e:
        up.log.warning("kiosk settings: %s", e)


def admin_bank(s: auth.Session | None) -> str:
    """The bank the admin picked at the top. A CSP has no such choice: the KO code's bank counts."""
    if not (s and s.admin):
        return ""
    try:
        return str(json.loads(ADMIN_BANK_FILE.read_text(encoding="utf-8")).get("bank") or "").upper()
    except (OSError, ValueError, AttributeError):
        return ""


def bank_links(bank: str) -> tuple:
    """The Quick Links of a bank. One that BC Cloud does not know gets only the BC Cloud website, never SBI's links."""
    return QUICK_LINKS if bank == "sbi" else BANK_LINKS.get(bank, (QUICK_LINKS[1],))


def login_have(m: up.Manifest, statuses: dict) -> dict[str, bool]:
    """Worker thread. Is each thing of LOGIN_NEEDS on this PC? The other bank's PeriServices does not count."""
    out = {}
    for p in m.packages:
        st = statuses.get(p.id)
        out[p.id] = bool(st and st.installed and (not p.own_versions or re.search(p.own_versions, st.installed)))
        if p.id == "ch341" and not out[p.id]:
            out[p.id] = kioskgate.gps_ready(p, st)
    out["rd"] = bool(kioskgate.rd_services())
    return out


def up_ids(pkgs: list[up.Package]) -> set[str]:
    return {p.id for p in pkgs}


def make_quick_link_shortcuts() -> None:
    """Dashboard Quick Links as desktop icons with their own logos: there while a CSP is logged in, removed otherwise."""
    if os.name != "nt":
        return
    s = auth.load()
    links = bank_links(up.bank_id(None, admin_bank(s) or (s.bank if s else "")))
    desklinks.sync([x for x in links if x[0] not in NO_DESKTOP_ICON],
                   resource_path, load_kiosk_cfg())


def install_self() -> Path:
    """Keep BC Cloud in C:\\Program Files\\BC Cloud (protected by installguard; there is no
    uninstaller) and put the desktop icon there. Returns the exe the scheduled checks should run."""
    cur = Path(sys.executable)
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return cur
    try:
        INSTALL_DIR.mkdir(parents=True, exist_ok=True)
        with installguard.unlocked():                    # locked again (or for the first time) at the end
            copied = cur.resolve() != INSTALLED_EXE.resolve() and not _same_file(cur, INSTALLED_EXE)
            if copied:
                tmp = INSTALLED_EXE.with_suffix(".new")
                shutil.copy2(cur, tmp)
                try:
                    os.replace(tmp, INSTALLED_EXE)
                except PermissionError:
                    # that copy is running (e.g. a background check): move it aside, Windows allows this
                    old = INSTALLED_EXE.with_name(f"{INSTALLED_EXE.stem}.{int(time.time())}.old")
                    os.replace(INSTALLED_EXE, old)
                    os.replace(tmp, INSTALLED_EXE)
            for f in INSTALL_DIR.glob("*.old"):           # left by earlier swaps, free once they exited
                try:
                    f.unlink()
                except OSError:
                    pass
        if copied:
            make_shortcut(force=True)
    except OSError as e:
        up.log.warning("install to Program Files: %s", e)    # e.g. that copy is running right now
    make_shortcut()
    make_quick_link_shortcuts()
    return INSTALLED_EXE if INSTALLED_EXE.exists() else cur


AUTO_UPDATE_FILE = up.ROOT / "auto_update.json"


def auto_update_allowed(version: str) -> bool:
    """Update by itself, but not over and over: 3 tries for one version 20 minutes apart, then one every 6 hours (with a
    slow internet the download goes on where it stopped)."""
    try:
        d = json.loads(AUTO_UPDATE_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return True
    if d.get("version") != version:
        return True
    return abs(time.time() - d.get("at", 0)) > (20 * 60 if d.get("tries", 0) < 3 else 6 * 3600)


def note_auto_update(version: str) -> None:
    try:
        d = json.loads(AUTO_UPDATE_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        d = {}
    tries = d.get("tries", 0) + 1 if d.get("version") == version else 1
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        AUTO_UPDATE_FILE.write_text(json.dumps({"version": version, "tries": tries, "at": time.time()}), "utf-8")
    except OSError:
        pass


def run_installed_copy() -> bool:
    """Started from Downloads or a pen drive: copy into Program Files and run that copy instead,
    so every update lands in the one BC Cloud the desktop icon and the scheduled checks use."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False
    cur = Path(sys.executable)
    try:
        if cur.resolve() == INSTALLED_EXE.resolve():
            return False
    except OSError:
        return False
    install_self()
    if not (INSTALLED_EXE.exists() and _same_file(cur, INSTALLED_EXE)):
        return False                                  # copy failed (e.g. that copy is running): stay here
    try:
        subprocess.Popen([str(INSTALLED_EXE), *sys.argv[1:]], close_fds=True, env=up.child_env(),
                         cwd=str(INSTALL_DIR))
        return True
    except OSError as e:
        up.log.warning("start installed copy: %s", e)
        return False


def register_background_check() -> None:
    """Windows Task Scheduler: run 'BC Cloud.exe --background' at login and every 10 minutes
    (updates + admin messages pop up even when BC Cloud is closed)."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return
    exe = install_self()
    tr = f'"{exe}" --background'
    tr_logon = f'"{exe}" --tray'
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for name in OLD_TASKS:
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", name], capture_output=True, timeout=30,
                       creationflags=no_window, check=False)
    for name, cmd, extra in ((TASK_LOGON, tr_logon, ["/SC", "ONLOGON", "/DELAY", "0000:20"]),
                             (TASK_TIMER, tr, ["/SC", "MINUTE", "/MO", "10"])):
        try:
            subprocess.run(["schtasks", "/Create", "/F", "/TN", name, "/TR", cmd, "/RL", "HIGHEST", *extra],
                           capture_output=True, timeout=30, creationflags=no_window, check=False)
        except Exception as e:  # noqa: BLE001
            up.log.warning("schtasks %s: %s", name, e)


def mark_alive() -> None:
    try:
        ALIVE_FILE.write_text(f"{time.time():.0f} {os.getpid()}")
    except OSError:
        pass


def kill_if_frozen(limit: float = FROZEN_AFTER_S, tree: bool = True) -> bool:
    """Watchdog, run by the 10-minute task: a BC Cloud that has not marked itself alive for 20 minutes
    is frozen. End it, so this start can take over. True if one was ended."""
    if os.name != "nt":
        return False
    try:
        t, pid = ALIVE_FILE.read_text().split()[:2]
        age = time.time() - float(t)
        if age <= limit or int(pid) not in up._other_pids(Path(sys.executable).name):     # an old mark: that number may be
            return False                                                                  # another program by now
        up.log.warning("BC Cloud (pid %s) frozen for %.0f s: restarting it", pid, age)
        subprocess.run(["taskkill", "/F", *(["/T"] if tree else []), "/PID", pid], capture_output=True, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
        time.sleep(3)
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def ask_running_one(wait_s: float = 15) -> bool:
    """The icon was clicked while BC Cloud runs: ask that one for its window. False = it was stuck and has been ended.
    A working BC Cloud looks for the flag every 0.7 s; an installation does not stop it, that runs beside the window."""
    try:
        SHOW_FLAG.write_text("1")
    except OSError:
        return True
    end = time.time() + wait_s
    while time.time() < end:
        if not SHOW_FLAG.exists():
            return True
        time.sleep(0.3)
    if not kill_if_frozen(STUCK_AFTER_S):
        return True
    SHOW_FLAG.unlink(missing_ok=True)
    return False


def take_over() -> bool:
    """After an update: wait until the old BC Cloud has ended, so that there are never two. False = another one, started
    by a click in the meantime, is already running."""
    end = time.time() + 60
    while not _mutex(True):
        if time.time() > end:
            if not kill_if_frozen(45, tree=False):       # this new one was started by it: not the whole tree
                return False
            end = time.time() + 20
        time.sleep(0.5)
    return True


if __name__ == "__main__":
    if up.GUARD_ARG in sys.argv:                  # the old copy after an update: is the new one working?
        up.setup_logging()
        up.guard_update(sys.argv[sys.argv.index(up.GUARD_ARG) + 1:], ALIVE_FILE)
        sys.exit(0)
    after_update = "--after-update" in sys.argv
    in_background = "--background" in sys.argv or "--tray" in sys.argv   # started by Windows, not by the agent
    if after_update:
        threading.Thread(target=up.cleanup_after_update, daemon=True).start()
    up.setup_logging()
    if not in_background:
        if os.name == "nt" and getattr(sys, "frozen", False) and not INSTALLED_EXE.exists():
            auth.logout()           # BC Cloud is new on this PC (or was removed): ask for the login again
        if run_installed_copy():
            sys.exit(0)
    if not after_update and _mutex(False) and in_background:
        kill_if_frozen()
    if after_update:
        if not take_over():
            sys.exit(0)
    else:
        for _ in range(5):                         # a stuck one that was ended needs a moment to be gone
            if _mutex(True):
                break
            # BC Cloud is already running (maybe only as the clock icon)
            if in_background or ask_running_one():
                sys.exit(0)
            time.sleep(1)
        else:
            sys.exit(0)
    if in_background:
        up.log.info("started in the background (icon by the clock)")
    mark_alive()                                   # before the window is built: a second click must not take it for stuck
    set_app_id()
    threading.Thread(target=up.clean_run_dir, daemon=True).start()
    app = App(hidden=in_background)
    if "--install-all" in sys.argv:
        app.auto_install_all = True
    app.mainloop()
