"""How to install the bank software that BC Cloud cannot install itself yet: short steps, shown from the Dashboard.
lang.py has the Telugu of every line. Where the steps come from: TCS's own installer script and manual (PeriServices),
the banks' login pages and the iWinNAC package (iWinNAC), Epson's setup program (PLQ-35)."""
from __future__ import annotations

import tkinter as tk

from lang import T

SAFE = "Take the software only from your bank or your BC company, never from a link under a video."
DONE = "Then press CHECK UPDATES in BC Cloud. The software must show ✓ at the top."
_IWINNAC = (
    "Extract the downloaded ZIP and copy its version folder to D:, not to C:.",
    "Search for cmd in Windows, right-click it and choose Run as administrator.",
    "Type D: and press Enter. Type cd, a space and the folder name, and press Enter. Type run and press Enter.",
    "When it says Press any key, press Enter. Wait until it is finished.",
    "Open Services in Windows and restart Integra WinNAC. Then open the login page again: iWinNAC must show ✓.",
)
STEPS = {
    "bob-periservices": (
        SAFE,
        "Right-click the ZIP and choose Extract All. Open the Release folder.",
        "Right-click PeriServiceInstallerScript and choose Run as administrator.",
        "It removes the old version, installs the new one and starts the service. Wait until its window closes.",
        DONE,
    ),
    "boi-periservices": (
        SAFE,
        "Right-click the ZIP and choose Extract All. Open the Release folder.",
        "Uninstall the old PeriServiceSetup first, if there is one.",
        "Right-click setup, choose Install, press Next until it is finished, then Close.",
        "Restart the PC once, so that the service starts.",
        DONE,
    ),
    "pnb-iwinnac": (
        "Open PNB Kiosk between 8 AM and 8 PM. Click the red ✕ next to iWinNAC on the login page: the download starts.",
        *_IWINNAC,
    ),
    "idbi-iwinnac": (
        "Open the IDBI login page your bank gave you. Click the red ✕ next to iWinNAC: the download starts.",
        *_IWINNAC,
    ),
    "indian-iwinnac": (
        "The Indian Bank login page opens only on the bank's own network.",
        "Take iWinNAC only from that login page. Another version does not fit.",
        "If the page does not open, ask your bank or your BC company to check the connection.",
    ),
    "epson-plq35": (
        SAFE,
        "Connect the printer with the USB cable and switch it on.",
        "Right-click PLQ35_x64, choose Run as administrator, accept the licence and wait until setup is complete.",
        "In the printer's own menu: Interface USB, Emulation PR2.",
        "Print one test passbook from BOB Kiosk.",
    ),
}


def show(app, colors: dict, pkg) -> tk.Toplevel:
    C = colors
    w = tk.Toplevel(app)
    w.title("BC Cloud")
    w.configure(bg="white")
    w.resizable(False, False)
    w.transient(app)
    tk.Label(w, text=pkg.name, bg="white", fg=C["navy"], font=("Segoe UI Semibold", 14)).pack(
        anchor="w", padx=22, pady=(18, 0))
    tk.Label(w, text=T("How to install"), bg="white", fg=C["muted"], font=("Segoe UI", 10)).pack(anchor="w", padx=22, pady=(0, 8))
    for i, line in enumerate(STEPS[pkg.id], 1):
        f = tk.Frame(w, bg="white")
        f.pack(fill="x", padx=22, pady=3)
        tk.Label(f, text=str(i), bg="#E8F3FF", fg=C["blue"], width=3, font=("Segoe UI", 10, "bold")).pack(
            side="left", anchor="n", padx=(0, 10))
        tk.Label(f, text=T(line), bg="white", fg=C["text"], font=("Segoe UI", 10), wraplength=470, justify="left").pack(
            side="left", anchor="w")
    app.button(w, "Close", w.destroy, True).pack(anchor="e", padx=22, pady=(10, 16))
    w.update_idletasks()
    w.geometry(f"+{max(0, (w.winfo_screenwidth() - w.winfo_reqwidth()) // 2)}"
               f"+{max(0, (w.winfo_screenheight() - w.winfo_reqheight()) // 3)}")
    w.lift()
    return w
