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
        "Open IDBI Kiosk. Click the red ✕ next to iWinNAC: the download starts.",
        *_IWINNAC,
    ),
    "epson-plq35": (
        "Press Install next to Epson PLQ-35 in BC Cloud. No other window opens.",
        "Connect the printer with the USB cable and switch it on. Windows adds the printer by itself.",
        "Important: the printer must speak PR2 on USB. If not, the passbook page shows PERI_INIT_FAILED.",
        "Printer off, wait 5 seconds. Hold F1/Eject and F2 together and switch it on. Insert an A4 paper.",
        "Language: F2. Print the current settings: F1. Main Menu: F2 until Target Printer Mode Settings, then F1. Olivetti Mode: F1.",
        "I/F mode: F2 until Single, then F1. Interface: F2 until USB, then F1. Software: F2 until PR2, then F1. Switch the printer off and on.",
        "Open System Check in BC Cloud: Passbook printer must show ✓.",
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
        tk.Label(f, text=str(i), bg=C["tint"], fg=C["blue"], width=3, font=("Segoe UI", 10, "bold")).pack(
            side="left", anchor="n", padx=(0, 10))
        tk.Label(f, text=T(line), bg="white", fg=C["text"], font=("Segoe UI", 10), wraplength=470, justify="left").pack(
            side="left", anchor="w")
    app.button(w, "Close", w.destroy, True).pack(anchor="e", padx=22, pady=(10, 16))
    w.update_idletasks()
    w.geometry(f"+{max(0, (w.winfo_screenwidth() - w.winfo_reqwidth()) // 2)}"
               f"+{max(0, (w.winfo_screenheight() - w.winfo_reqheight()) // 3)}")
    w.lift()
    return w
