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

KIOSK_URLS = {
    "SBI Kiosk (NEW)": "https://fi.sbi.bank.in/unifyapp/login/",
    "SBI Kiosk (OLD)": "https://kiosk.sbi.bank.in/",
    "PNB Bank Kiosk": "https://bcportal.pnbfikiosk.pnb.bank.in/kiosk/bclogin#page-top",
    "Bank of Baroda Kiosk": "https://fig.bankofbaroda.in/start.do?usertype=agent&language=E&stChannelId=1",
    "Union Bank Kiosk": "https://fiservices2.unionbankofindia.co.in:9511/kiosk/bclogin#page-top",
    "DIGIPAY (Web Portal)": "https://digipayweb.csccloud.in/",
}

C = {"bg": "#F4F7FB", "card": "#FFFFFF", "blue": "#1565C0", "green": "#2E7D32",
     "orange": "#EF6C00", "red": "#C62828", "grey": "#607D8B"}


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{up.APP_NAME} V{up.APP_VERSION}")
        self.geometry("980x620")
        self.minsize(860, 520)
        self.configure(bg=C["bg"])
        try:
            self.iconbitmap(str(resource_path("BC_Cloud.ico")))
        except Exception:
            pass
        self.log_path = up.setup_logging()
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.busy = False
        self.manifest: up.Manifest | None = None
        self.statuses: dict[str, up.Status] = {}
        self.bank = tk.StringVar(value="all")
        self._build()
        self.after(100, self._pump)
        self.after(300, self._periodic_check)

    # ---------------- UI ----------------
    def _build(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=30, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 10))

        top = tk.Frame(self, bg=C["blue"])
        top.pack(fill="x")
        tk.Label(top, text=f"{up.APP_NAME}", fg="white", bg=C["blue"],
                 font=("Segoe UI Semibold", 16)).pack(side="left", padx=14, pady=10)
        self.top_status = tk.Label(top, text="Starting...", fg="white", bg=C["blue"], font=("Segoe UI", 10))
        self.top_status.pack(side="right", padx=14)

        self.app_banner = tk.Frame(self, bg="#FFF3E0")
        self.app_banner_lbl = tk.Label(self.app_banner, bg="#FFF3E0", fg=C["orange"], font=("Segoe UI Semibold", 10))
        self.app_banner_lbl.pack(side="left", padx=12, pady=6)
        tk.Button(self.app_banner, text="Update BC Cloud", command=self.update_self, bg=C["orange"], fg="white",
                  bd=0, padx=12, pady=4).pack(side="right", padx=12, pady=4)

        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=12, pady=10)

        side = tk.Frame(body, bg=C["card"], width=200)
        side.pack(side="left", fill="y", padx=(0, 10))
        tk.Label(side, text="Bank", bg=C["card"], font=("Segoe UI Semibold", 11)).pack(anchor="w", padx=12, pady=(12, 4))
        self.bank_box = tk.Frame(side, bg=C["card"])
        self.bank_box.pack(fill="x", padx=8)
        tk.Label(side, text="Kiosk portals", bg=C["card"], font=("Segoe UI Semibold", 11)).pack(anchor="w", padx=12, pady=(18, 4))
        for name, url in KIOSK_URLS.items():
            tk.Button(side, text=name, anchor="w", relief="flat", bg=C["card"], fg=C["blue"], cursor="hand2",
                      command=lambda u=url: webbrowser.open(u)).pack(fill="x", padx=8)

        main = tk.Frame(body, bg=C["card"])
        main.pack(side="left", fill="both", expand=True)
        cols = ("name", "bank", "installed", "latest", "status")
        self.tree = ttk.Treeview(main, columns=cols, show="headings", selectmode="extended")
        for c, w, t in (("name", 230, "Software"), ("bank", 90, "Bank"), ("installed", 110, "Installed"),
                        ("latest", 110, "Latest"), ("status", 200, "Status")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.tag_configure("update", foreground=C["orange"])
        self.tree.tag_configure("missing", foreground=C["red"])
        self.tree.tag_configure("ok", foreground=C["green"])
        self.tree.tag_configure("work", foreground=C["blue"])
        self.tree.pack(fill="both", expand=True, padx=10, pady=(10, 4))

        self.progress = ttk.Progressbar(main, mode="determinate")
        self.progress.pack(fill="x", padx=10)
        self.detail = tk.Label(main, text="", bg=C["card"], fg=C["grey"], anchor="w")
        self.detail.pack(fill="x", padx=10, pady=2)

        btns = tk.Frame(main, bg=C["card"])
        btns.pack(fill="x", padx=10, pady=10)
        self.btn_all = tk.Button(btns, text="Update now (all)", command=self.update_all, bg=C["green"], fg="white",
                                 bd=0, padx=16, pady=8, font=("Segoe UI Semibold", 10))
        self.btn_all.pack(side="right")
        self.btn_sel = tk.Button(btns, text="Update selected", command=self.update_selected, bg=C["blue"],
                                 fg="white", bd=0, padx=14, pady=8)
        self.btn_sel.pack(side="right", padx=8)
        tk.Button(btns, text="Check again", command=self.check_now, bd=0, padx=12, pady=8).pack(side="left")
        tk.Button(btns, text="Open log", command=self.open_log, bd=0, padx=12, pady=8).pack(side="left", padx=8)

    def _render_banks(self) -> None:
        for w in self.bank_box.winfo_children():
            w.destroy()
        banks = [{"id": "all", "name": "All banks"}] + list(self.manifest.banks if self.manifest else [])
        for b in banks:
            tk.Radiobutton(self.bank_box, text=b.get("name", b.get("id")), value=b.get("id"), variable=self.bank,
                           bg=C["card"], anchor="w", command=self._render_rows).pack(fill="x")

    def _bank_label(self, pkg: up.Package) -> str:
        names = {b.get("id"): b.get("name", b.get("id")) for b in (self.manifest.banks if self.manifest else [])}
        return ", ".join("All" if b == "common" else names.get(b, b.upper()) for b in pkg.banks)

    def _render_rows(self) -> None:
        self.tree.delete(*self.tree.get_children())
        if not self.manifest:
            return
        for pkg in self.manifest.for_bank(self.bank.get()):
            st = self.statuses.get(pkg.id)
            installed = (st.installed if st else "") or "-"
            state = st.state if st else "Checking..."
            tag = {"Update available": "update", "Not installed": "missing",
                   "No download link yet": "missing"}.get(state, "ok")
            self.tree.insert("", "end", iid=pkg.id, values=(pkg.name, self._bank_label(pkg), installed,
                                                            pkg.version or "Any", state), tags=(tag,))

    def _set_row(self, pkg_id: str, status: str, tag: str = "work") -> None:
        if self.tree.exists(pkg_id):
            vals = list(self.tree.item(pkg_id, "values"))
            vals[4] = status
            self.tree.item(pkg_id, values=vals, tags=(tag,))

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
        self.btn_all.config(state="disabled")
        self.btn_sel.config(state="disabled")

        def wrap():
            try:
                fn(*args)
            finally:
                self.events.put(("idle",))
        threading.Thread(target=wrap, daemon=True).start()

    def _on_idle(self) -> None:
        self.busy = False
        self.btn_all.config(state="normal")
        self.btn_sel.config(state="normal")

    def _on_top(self, text: str) -> None:
        self.top_status.config(text=text)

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
        if first or len(self.bank_box.winfo_children()) != len(m.banks) + 1:
            self._render_banks()
        self._render_rows()
        pending = [s for s in statuses.values() if s.needs_action]
        src = {"online": "", "cache": " (offline - last saved list)", "bundled": " (offline)"}.get(m.source, "")
        self.top_status.config(text=(f"{len(pending)} update(s) available" if pending else "Everything up to date") + src)
        if up.app_update_available(m):
            self.app_banner_lbl.config(text=f"New BC Cloud version {m.app['version']} is available.")
            self.app_banner.pack(fill="x", after=self.winfo_children()[0])
        else:
            self.app_banner.pack_forget()
        mandatory = [s.pkg for s in pending if s.pkg.mandatory]
        if mandatory and not self.busy:
            self.after(500, lambda: self._worker(self._update, mandatory))

    # ---------------- update ----------------
    def update_all(self) -> None:
        if not self.manifest:
            return
        pkgs = [p for p in self.manifest.for_bank(self.bank.get())
                if self.statuses.get(p.id) and self.statuses[p.id].needs_action]
        self._confirm_and_run(pkgs)

    def update_selected(self) -> None:
        if not self.manifest:
            return
        sel = set(self.tree.selection())
        pkgs = [p for p in self.manifest.packages if p.id in sel]
        if not pkgs:
            messagebox.showinfo(up.APP_NAME, "Select one or more rows first.")
            return
        self._confirm_and_run(pkgs)

    def _confirm_and_run(self, pkgs: list[up.Package]) -> None:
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
                self.events.put(("row", pid, msg + "...", "work"))
                self.events.put(("detail", f"{pkg.name}: {msg}"))

            def progress(done, total):
                if total:
                    self.events.put(("progress", done * 100 / total))
                    self.events.put(("detail", f"{pkg.name}: downloading {done / 1e6:.1f} / {total / 1e6:.1f} MB"))

            r = up.update_package(pkg, report, progress)
            results.append((pkg, r))
            self.events.put(("row", pkg.id, ("Done: " if r.ok else "Failed: ") + r.message,
                             "ok" if r.ok else "missing"))
            self.events.put(("progress", 0))
        self.events.put(("finished", results))

    def _on_finished(self, results) -> None:
        failed = [(p, r) for p, r in results if not r.ok]
        reboot = any(r.reboot for _, r in results)
        self.detail.config(text="")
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
