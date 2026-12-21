"""
BC Cloud - one-click install / update of bank kiosk software for BC / CSC agents.

Build:  pyinstaller --noconfirm BC_Cloud.spec   (see build.bat / GitHub Actions)
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

import updater as up

CHECK_EVERY_MS = 6 * 60 * 60 * 1000          # re-check the server every 6 hours

KIOSK_URLS = [
    ("SBI Kiosk (NEW)", "https://fi.sbi.bank.in/unifyapp/login/", "link_sbi.png"),
    ("SBI Kiosk (OLD)", "https://kiosk.sbi.bank.in/", "link_sbi.png"),
    ("PNB Bank Kiosk", "https://bcportal.pnbfikiosk.pnb.bank.in/kiosk/bclogin#page-top", "link_b.png"),
    ("Bank of Baroda Kiosk", "https://fig.bankofbaroda.in/start.do?usertype=agent&language=E&stChannelId=1", "link_b.png"),
    ("Union Bank Kiosk", "https://fiservices2.unionbankofindia.co.in:9511/kiosk/bclogin#page-top", "link_b.png"),
    ("DIGIPAY (Web Portal)", "https://digipayweb.csccloud.in/", "link_b.png"),
]

C = {
    "bg": "#EEF3F9", "card": "#FFFFFF", "line": "#DCE5F0", "text": "#132A4A", "muted": "#6B7C93",
    "blue": "#0B5ED7", "blue_dark": "#0A3D91", "blue_soft": "#E6F0FD", "sky": "#1EA7F2",
    "green": "#1E8E4E", "green_soft": "#E3F5EA", "orange": "#D9730D", "orange_soft": "#FDF0E1",
    "red": "#C93636", "red_soft": "#FBE7E7", "grey_soft": "#F1F4F8",
}
STATE_STYLE = {  # status -> (text colour, pill background, label)
    "Up to date": ("green", "green_soft", "Up to date"),
    "Newer than server": ("green", "green_soft", "Up to date"),
    "Update available": ("orange", "orange_soft", "Update available"),
    "Not installed": ("red", "red_soft", "Not installed"),
    "No download link yet": ("muted", "grey_soft", "Coming soon"),
}
FONT = "Segoe UI"


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def load_image(name: str, shrink: int = 1):
    try:
        img = tk.PhotoImage(file=str(resource_path(name)))
        return img.subsample(shrink, shrink) if shrink > 1 else img
    except Exception:
        return None


class HoverButton(tk.Label):
    """Flat button with hover colour (tk.Button looks dated on Windows)."""

    def __init__(self, master, text, command, bg, fg="white", hover=None, font=(FONT, 10, "bold"),
                 padx=16, pady=8, **kw):
        super().__init__(master, text=text, bg=bg, fg=fg, font=font, padx=padx, pady=pady, cursor="hand2", **kw)
        self._bg, self._hover, self._cmd, self._enabled = bg, hover or bg, command, True
        self.bind("<Enter>", lambda e: self._enabled and self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg if self._enabled else "#B8C2CE"))
        self.bind("<Button-1>", lambda e: self._enabled and self._cmd())

    def set_enabled(self, on: bool) -> None:
        self._enabled = on
        self.config(bg=self._bg if on else "#B8C2CE", cursor="hand2" if on else "arrow")


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{up.APP_NAME}  V{up.APP_VERSION}")
        self.geometry("1100x700")
        self.minsize(940, 600)
        self.configure(bg=C["bg"])
        try:
            self.iconbitmap(str(resource_path("BC_Cloud.ico")))
        except Exception:
            pass
        self.images = {
            "logo": load_image("bc_cloud_logo.png", 2),
            "icon": load_image("link_bc.png"),
            "link_sbi.png": load_image("link_sbi.png", 3),
            "link_b.png": load_image("link_b.png", 3),
        }
        if self.images["icon"]:
            try:
                self.iconphoto(True, self.images["icon"])
            except Exception:
                pass
        self.log_path = up.setup_logging()
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.busy = False
        self.manifest: up.Manifest | None = None
        self.statuses: dict[str, up.Status] = {}
        self.row_widgets: dict[str, dict] = {}
        self.row_override: dict[str, tuple[str, str]] = {}
        self.bank = tk.StringVar(value="all")
        self._build()
        self.after(100, self._pump)
        self.after(300, self._periodic_check)

    # ---------------- UI ----------------
    def _build(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("BC.Horizontal.TProgressbar", troughcolor=C["blue_soft"], background=C["blue"],
                        bordercolor=C["blue_soft"], lightcolor=C["blue"], darkcolor=C["blue"], thickness=8)
        style.configure("BC.Vertical.TScrollbar", troughcolor=C["card"], background=C["line"], bordercolor=C["card"],
                        arrowcolor=C["muted"])

        # Header
        header = tk.Frame(self, bg=C["card"], highlightthickness=0)
        header.pack(fill="x")
        if self.images["logo"]:
            tk.Label(header, image=self.images["logo"], bg=C["card"]).pack(side="left", padx=(18, 8), pady=8)
        else:
            tk.Label(header, text="BC Cloud", bg=C["card"], fg=C["blue"], font=(FONT, 20, "bold")).pack(
                side="left", padx=18, pady=14)
        titles = tk.Frame(header, bg=C["card"])
        titles.pack(side="left", padx=6)
        tk.Label(titles, text="Bank Kiosk Software Manager", bg=C["card"], fg=C["text"],
                 font=(FONT, 13, "bold")).pack(anchor="w")
        tk.Label(titles, text=f"Version {up.APP_VERSION}  •  One-click install & update", bg=C["card"],
                 fg=C["muted"], font=(FONT, 9)).pack(anchor="w")
        self.top_status = tk.Label(header, text="●  Starting...", bg=C["blue_soft"], fg=C["blue"],
                                   font=(FONT, 10, "bold"), padx=14, pady=6)
        self.top_status.pack(side="right", padx=18)
        tk.Frame(self, bg=C["line"], height=1).pack(fill="x")
        tk.Frame(self, bg=C["sky"], height=3).pack(fill="x")

        # BC Cloud self-update banner (hidden until needed)
        self.app_banner = tk.Frame(self, bg=C["orange_soft"])
        self.app_banner_lbl = tk.Label(self.app_banner, bg=C["orange_soft"], fg=C["orange"], font=(FONT, 10, "bold"))
        self.app_banner_lbl.pack(side="left", padx=18, pady=8)
        HoverButton(self.app_banner, "Update BC Cloud", self.update_self, C["orange"], hover="#B85F08",
                    pady=5).pack(side="right", padx=18, pady=6)

        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=14)
        self.body = body

        # Sidebar
        side = tk.Frame(body, bg=C["card"], width=230, highlightbackground=C["line"], highlightthickness=1)
        side.pack(side="left", fill="y", padx=(0, 14))
        side.pack_propagate(False)
        tk.Label(side, text="BANK", bg=C["card"], fg=C["muted"], font=(FONT, 9, "bold")).pack(
            anchor="w", padx=16, pady=(16, 6))
        self.bank_box = tk.Frame(side, bg=C["card"])
        self.bank_box.pack(fill="x", padx=10)
        tk.Frame(side, bg=C["line"], height=1).pack(fill="x", padx=14, pady=14)
        tk.Label(side, text="KIOSK PORTALS", bg=C["card"], fg=C["muted"], font=(FONT, 9, "bold")).pack(
            anchor="w", padx=16, pady=(0, 6))
        for name, url, icon in KIOSK_URLS:
            b = tk.Label(side, text="  " + name, image=self.images.get(icon), compound="left", anchor="w",
                         bg=C["card"], fg=C["text"], font=(FONT, 10), padx=8, pady=5, cursor="hand2")
            b.pack(fill="x", padx=8, pady=1)
            b.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))
            b.bind("<Enter>", lambda e, w=b: w.config(bg=C["blue_soft"], fg=C["blue"]))
            b.bind("<Leave>", lambda e, w=b: w.config(bg=C["card"], fg=C["text"]))
        tk.Label(side, text="Developed by Bharath Kumar", bg=C["card"], fg=C["muted"], font=(FONT, 8)).pack(
            side="bottom", pady=12)

        # Main column
        main = tk.Frame(body, bg=C["bg"])
        main.pack(side="left", fill="both", expand=True)

        stats = tk.Frame(main, bg=C["bg"])
        stats.pack(fill="x", pady=(0, 12))
        self.stat_labels = {}
        for key, title, colour in (("ok", "Up to date", "green"), ("update", "Updates available", "orange"),
                                   ("missing", "Not installed", "red")):
            card = tk.Frame(stats, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
            card.pack(side="left", fill="x", expand=True, padx=(0 if key == "ok" else 12, 0))
            tk.Frame(card, bg=C[colour], width=5).pack(side="left", fill="y")
            inner = tk.Frame(card, bg=C["card"])
            inner.pack(side="left", padx=14, pady=10)
            num = tk.Label(inner, text="–", bg=C["card"], fg=C[colour], font=(FONT, 22, "bold"))
            num.pack(anchor="w")
            tk.Label(inner, text=title, bg=C["card"], fg=C["muted"], font=(FONT, 9)).pack(anchor="w")
            self.stat_labels[key] = num

        listcard = tk.Frame(main, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        listcard.pack(fill="both", expand=True)
        head = tk.Frame(listcard, bg=C["card"])
        head.pack(fill="x", padx=18, pady=(14, 6))
        self.list_title = tk.Label(head, text="Software", bg=C["card"], fg=C["text"], font=(FONT, 12, "bold"))
        self.list_title.pack(side="left")
        refresh = tk.Label(head, text="⟳  Check again", bg=C["card"], fg=C["blue"], font=(FONT, 9, "bold"),
                           cursor="hand2")
        refresh.pack(side="right")
        refresh.bind("<Button-1>", lambda e: self.check_now())
        logl = tk.Label(head, text="Open log", bg=C["card"], fg=C["muted"], font=(FONT, 9), cursor="hand2")
        logl.pack(side="right", padx=14)
        logl.bind("<Button-1>", lambda e: self.open_log())
        tk.Frame(listcard, bg=C["line"], height=1).pack(fill="x", padx=18)

        wrap = tk.Frame(listcard, bg=C["card"])
        wrap.pack(fill="both", expand=True, padx=(18, 4), pady=4)
        self.canvas = tk.Canvas(wrap, bg=C["card"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview, style="BC.Vertical.TScrollbar")
        self.rows = tk.Frame(self.canvas, bg=C["card"])
        self.rows.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._rows_win = self.canvas.create_window((0, 0), window=self.rows, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._rows_win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))

        foot = tk.Frame(listcard, bg=C["card"])
        foot.pack(fill="x", padx=18, pady=(6, 14))
        self.btn_all = HoverButton(foot, "⬇  Update all", self.update_all, C["green"], hover="#16703C",
                                   font=(FONT, 11, "bold"), padx=22, pady=10)
        self.btn_all.pack(side="right")
        prog = tk.Frame(foot, bg=C["card"])
        prog.pack(side="left", fill="x", expand=True, padx=(0, 18))
        self.detail = tk.Label(prog, text="Ready", bg=C["card"], fg=C["muted"], anchor="w", font=(FONT, 9))
        self.detail.pack(fill="x")
        self.progress = ttk.Progressbar(prog, mode="determinate", style="BC.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(4, 0))

    def _render_banks(self) -> None:
        for w in self.bank_box.winfo_children():
            w.destroy()
        banks = [{"id": "all", "name": "All banks"}] + list(self.manifest.banks if self.manifest else [])
        self.bank_buttons = {}
        for b in banks:
            bid = b.get("id")
            lbl = tk.Label(self.bank_box, text=b.get("name", bid), anchor="w", font=(FONT, 10), padx=12, pady=7,
                           cursor="hand2")
            lbl.pack(fill="x", pady=1)
            lbl.bind("<Button-1>", lambda e, i=bid: self._select_bank(i))
            self.bank_buttons[bid] = lbl
        self._paint_banks()

    def _paint_banks(self) -> None:
        for bid, lbl in getattr(self, "bank_buttons", {}).items():
            on = bid == self.bank.get()
            lbl.config(bg=C["blue"] if on else C["card"], fg="white" if on else C["text"],
                       font=(FONT, 10, "bold" if on else "normal"))

    def _select_bank(self, bid: str) -> None:
        self.bank.set(bid)
        self._paint_banks()
        self._render_rows()

    def _bank_label(self, pkg: up.Package) -> str:
        names = {b.get("id"): b.get("name", b.get("id")) for b in (self.manifest.banks if self.manifest else [])}
        return ", ".join("All banks" if b == "common" else names.get(b, b.upper()) for b in pkg.banks)

    def _render_rows(self) -> None:
        for w in self.rows.winfo_children():
            w.destroy()
        self.row_widgets = {}
        if not self.manifest:
            return
        pkgs = self.manifest.for_bank(self.bank.get())
        bank_name = {b.get("id"): b.get("name") for b in self.manifest.banks}.get(self.bank.get(), "All banks")
        self.list_title.config(text=f"Software  •  {bank_name}  ({len(pkgs)})")
        for pkg in pkgs:
            st = self.statuses.get(pkg.id)
            row = tk.Frame(self.rows, bg=C["card"])
            row.pack(fill="x", pady=(10, 0))
            letter = (pkg.name[:1] or "?").upper()
            tk.Label(row, text=letter, bg=C["blue_soft"], fg=C["blue"], font=(FONT, 13, "bold"), width=3,
                     pady=6).pack(side="left")
            info = tk.Frame(row, bg=C["card"])
            info.pack(side="left", fill="x", expand=True, padx=12)
            tk.Label(info, text=pkg.name, bg=C["card"], fg=C["text"], font=(FONT, 11, "bold"), anchor="w").pack(
                fill="x")
            installed = (st.installed if st else "") or "—"
            if installed == "?":
                installed = "installed"
            sub = f"{pkg.category}  •  {self._bank_label(pkg)}  •  Installed: {installed}  •  Latest: {pkg.version or 'Any'}"
            tk.Label(info, text=sub, bg=C["card"], fg=C["muted"], font=(FONT, 9), anchor="w").pack(fill="x")

            btn = HoverButton(row, "Update now", lambda p=pkg: self._confirm_and_run([p]), C["blue"],
                              hover=C["blue_dark"], font=(FONT, 9, "bold"), padx=14, pady=6, width=11)
            pill = tk.Label(row, font=(FONT, 9, "bold"), padx=12, pady=4)
            btn.pack(side="right", padx=(10, 6))
            pill.pack(side="right")
            tk.Frame(self.rows, bg=C["line"], height=1).pack(fill="x", pady=(10, 0))
            self.row_widgets[pkg.id] = {"pill": pill, "btn": btn}
            self._paint_row(pkg.id)
        self._update_stats()

    def _paint_row(self, pkg_id: str) -> None:
        w = self.row_widgets.get(pkg_id)
        if not w:
            return
        st = self.statuses.get(pkg_id)
        if pkg_id in self.row_override:
            text, kind = self.row_override[pkg_id]
            fg, bg = {"work": ("blue", "blue_soft"), "ok": ("green", "green_soft"),
                      "missing": ("red", "red_soft")}[kind]
        else:
            fg, bg, text = STATE_STYLE.get(st.state if st else "", ("muted", "grey_soft", "Checking..."))
        w["pill"].config(text=text, fg=C[fg], bg=C[bg])
        need = bool(st and st.needs_action)
        if need and not self.busy:
            w["btn"].config(text="Install now" if st.state == "Not installed" else "Update now")
            w["btn"].pack(side="right", padx=(10, 6), before=w["pill"])
            w["btn"].set_enabled(True)
        elif need:
            w["btn"].set_enabled(False)
        else:
            w["btn"].pack_forget()

    def _update_stats(self) -> None:
        if not self.manifest:
            return
        pkgs = self.manifest.for_bank(self.bank.get())
        states = [self.statuses[p.id].state for p in pkgs if p.id in self.statuses]
        self.stat_labels["ok"].config(text=str(sum(s in ("Up to date", "Newer than server") for s in states)))
        self.stat_labels["update"].config(text=str(states.count("Update available")))
        self.stat_labels["missing"].config(text=str(states.count("Not installed")))

    def _set_row(self, pkg_id: str, status: str, tag: str = "work") -> None:
        self.row_override[pkg_id] = (status, tag)
        self._paint_row(pkg_id)

    # ---------------- worker plumbing ----------------
    def _pump(self) -> None:
        try:
            while True:
                kind, *args = self.events.get_nowait()
                getattr(self, f"_on_{kind}")(*args)
        except queue.Empty:
            pass
        self.after(100, self._pump)

    def _worker(self, fn, *args) -> None:
        if self.busy:
            return
        self.busy = True
        self.btn_all.set_enabled(False)
        for pid in self.row_widgets:
            self._paint_row(pid)

        def wrap():
            try:
                fn(*args)
            finally:
                self.events.put(("idle",))
        threading.Thread(target=wrap, daemon=True).start()

    def _on_idle(self) -> None:
        self.busy = False
        self.btn_all.set_enabled(True)
        for pid in self.row_widgets:
            self._paint_row(pid)

    def _on_top(self, text: str, kind: str = "work") -> None:
        fg, bg = {"work": ("blue", "blue_soft"), "ok": ("green", "green_soft"),
                  "update": ("orange", "orange_soft")}[kind]
        self.top_status.config(text="●  " + text, fg=C[fg], bg=C[bg])

    def _on_detail(self, text: str) -> None:
        self.detail.config(text=text)

    def _on_row(self, pkg_id: str, text: str, tag: str) -> None:
        self._set_row(pkg_id, text, tag)

    def _on_progress(self, value: float) -> None:
        self.progress.config(value=value)

    # ---------------- check ----------------
    def _periodic_check(self) -> None:
        self.check_now()
        self.after(CHECK_EVERY_MS, self._periodic_check)

    def check_now(self) -> None:
        self._worker(self._check)

    def _check(self) -> None:
        self.events.put(("top", "Checking for updates..."))
        m = up.load_manifest(resource_path("manifest-v2.json"))
        apps = up.list_installed_apps()
        statuses = {p.id: up.package_status(p, apps) for p in m.packages}
        self.events.put(("checked", m, statuses))

    def _on_checked(self, m: up.Manifest, statuses: dict) -> None:
        first = self.manifest is None
        self.manifest, self.statuses = m, statuses
        self.row_override.clear()
        if first or len(self.bank_box.winfo_children()) != len(m.banks) + 1:
            self._render_banks()
        self._render_rows()
        pending = [s for s in statuses.values() if s.needs_action]
        src = {"online": "", "cache": " (offline - last saved list)", "bundled": " (offline)"}.get(m.source, "")
        self._on_top((f"{len(pending)} update(s) available" if pending else "Everything up to date") + src,
                     "update" if pending else "ok")
        self.detail.config(text="Ready" if m.source == "online" else "Offline: showing the last saved software list")
        if up.app_update_available(m):
            self.app_banner_lbl.config(text=f"New BC Cloud version {m.app['version']} is available.")
            self.app_banner.pack(fill="x", before=self.body)
        else:
            self.app_banner.pack_forget()
        mandatory = [s.pkg for s in pending if s.pkg.mandatory and (s.pkg.required or s.state != "Not installed")]
        if mandatory and not self.busy:
            self.after(500, lambda: self._worker(self._update, mandatory))

    # ---------------- update ----------------
    def update_all(self) -> None:
        if not self.manifest:
            return
        # Optional packages (e.g. Mantra for agents with a Mantra device) are only
        # updated by "Update all" when already installed; use the row button to install.
        pkgs = [p for p in self.manifest.for_bank(self.bank.get())
                if self.statuses.get(p.id) and self.statuses[p.id].needs_action
                and (p.required or self.statuses[p.id].state != "Not installed")]
        self._confirm_and_run(pkgs)

    def _confirm_and_run(self, pkgs: list[up.Package]) -> None:
        if self.busy:
            return
        if not pkgs:
            messagebox.showinfo(up.APP_NAME, "All software is already up to date.")
            return
        names = "\n".join(f"  • {p.name}  →  {p.version}" for p in pkgs)
        if messagebox.askyesno(up.APP_NAME, f"These will be updated:\n\n{names}\n\n"
                               "Old versions are removed automatically, then the new version is installed.\n"
                               "Please close bank kiosk / browser windows first.\n\nContinue?"):
            self._worker(self._update, pkgs)

    def _update(self, pkgs: list[up.Package]) -> None:
        results: list[tuple[up.Package, up.Result]] = []
        for i, pkg in enumerate(pkgs):
            self.events.put(("top", f"Updating {i + 1} of {len(pkgs)}: {pkg.name}"))

            def report(msg, pid=pkg.id):
                self.events.put(("row", pid, msg + "…", "work"))
                self.events.put(("detail", f"{pkg.name}: {msg}"))

            def progress(done, total):
                if total:
                    self.events.put(("progress", done * 100 / total))
                    self.events.put(("detail", f"{pkg.name}: downloading {done / 1e6:.1f} / {total / 1e6:.1f} MB"))

            r = up.update_package(pkg, report, progress)
            results.append((pkg, r))
            self.events.put(("row", pkg.id, "✓ Updated" if r.ok else "✗ Failed", "ok" if r.ok else "missing"))
            self.events.put(("detail", f"{pkg.name}: {r.message}"))
            self.events.put(("progress", 0))
        self.events.put(("finished", results))

    def _on_finished(self, results) -> None:
        failed = [(p, r) for p, r in results if not r.ok]
        reboot = any(r.reboot for _, r in results)
        if failed:
            msg = "\n".join(f"  • {p.name}: {r.message}" for p, r in failed)
            messagebox.showwarning(up.APP_NAME, f"Some updates failed:\n\n{msg}\n\nDetails: {self.log_path}")
        else:
            messagebox.showinfo(up.APP_NAME, "All updates installed successfully.")
        if reboot and messagebox.askyesno(up.APP_NAME, "Restart Windows now to finish the update?"):
            subprocess.run(["shutdown", "/r", "/t", "5"], check=False)
        self.after(200, lambda: self._worker(self._check))

    # ---------------- self update / misc ----------------
    def update_self(self) -> None:
        if not self.manifest:
            return

        def work():
            try:
                r = up.self_update(self.manifest, lambda s: self.events.put(("top", s)))
            except Exception as e:  # noqa: BLE001
                r = up.Result(False, f"BC Cloud update failed: {e}")
            self.events.put(("self_updated", r))
        self._worker(work)

    def _on_self_updated(self, r: up.Result) -> None:
        if r.ok:
            self.destroy()
        else:
            messagebox.showwarning(up.APP_NAME, r.message)

    def open_log(self) -> None:
        if self.log_path.exists():
            os.startfile(str(self.log_path)) if hasattr(os, "startfile") else webbrowser.open(self.log_path.as_uri())


if __name__ == "__main__":
    App().mainloop()
