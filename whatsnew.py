"""The versions of BC Cloud and what came with each one. Shown on the About page, newest first, as
"BC Cloud Version 1.0.21": the number only, no other names. A new release adds its lines on top; lang.py needs the
Telugu of every line."""
VERSIONS = (
    ("1.0.39", (
        "When BC Cloud support installs a software on your PC, it waits until you are not using the PC.",
    )),
    ("1.0.38", (
        "Log out needs the admin's permission. Press Log out, and BC Cloud asks the admin. You do not need to log out every day.",
        "If the internet comes late after the PC starts, BC Cloud logs in by itself and does not ask for the password.",
    )),
    ("1.0.37", (
        "BC Cloud has a new look on every page. The first page shows your devices, your software with its buttons, and the repair buttons at the top.",
        "New page Shortcuts: open your bank page there, or put a lost icon back on the desktop.",
        "Fix fingerprint also repairs the USB connection when the Morpho is plugged in but Windows does not connect it.",
        "The installation window closes by itself when everything is installed.",
        "If an installation stops in the middle (PC off, slow internet), BC Cloud goes on by itself when it opens again. It removes what is left and installs fresh.",
        "If you click the BC Cloud icon many times, only one BC Cloud opens. If it is stuck, it starts again.",
        "Fix fingerprint also works while the bank page is open.",
        "After each update BC Cloud restarts the Morpho service once by itself, when nobody is using the PC.",
        "New bank Kiosk icons on the desktop, in one style for all banks.",
        "Bank of Baroda: if the Epson PLQ-35 passbook printer is not set correctly, BC Cloud shows the steps and checks the printer.",
        "The BC Cloud window has one size now, without the maximise button.",
        "If a software is missing or old, BC Cloud support can install it on your PC. You need not press anything.",
        "If a new BC Cloud does not open after its update, the one before it comes back by itself.",
    )),
    ("1.0.36", (
        "The BC Cloud Website icon is no longer on the desktop. Open BC Cloud with its own icon.",
    )),
    ("1.0.35", (
        "If you have not given stars yet, BC Cloud asks you once a day until you do.",
    )),
    ("1.0.34", (
        "SBI: Device Tools has Fix fingerprint, for when the Morpho device is connected but the finger is not captured.",
        "SBI: installing the Morpho software no longer leaves the old certificate file that stopped the finger capture.",
    )),
    ("1.0.33", (
        "BC Cloud shows if your GPS, passbook printer and Micro ATM are connected or not.",
        "Before installing, BC Cloud checks the internet, C: drive, restart and USB device. If it fails, it tries once more, tells you what to do and tells support why.",
    )),
    ("1.0.32", (
        "The GPS driver installs on PCs with an old Windows 10 too, and where PowerShell scripts are blocked.",
    )),
    ("1.0.31", (
        "BC Cloud no longer reads the serial number of the Morpho device.",
    )),
    ("1.0.30", (
        "BOB: How to shows the exact button steps to set the Epson PLQ-35 printer to PR2 on USB.",
    )),
    ("1.0.29", (
        "Device Tools: Reinstall removes GPS, Morpho, Mantra or PeriServices completely, with the old folders on C:, and installs it fresh.",
    )),
    ("1.0.28", (
        "BOB: System Check tells if the passbook printer is ready, and How to shows the right printer setting (PR2).",
    )),
    ("1.0.27", (
        "SBI: if the fingerprint software does not work because Microsoft Visual C++ (Visual Basic) is missing, BC Cloud installs it by itself.",
    )),
    ("1.0.26", (
        "IDBI Kiosk and BOI Kiosk icons on the desktop, like SBI Kiosk.",
        "PNB, IDBI: the ✓ of iWinNAC on the login page comes by itself. No more Advanced and Proceed.",
    )),
    ("1.0.25", (
        "BC Cloud starts safely even when a cleaner empties the TEMP folder of the PC.",
    )),
    ("1.0.24", (
        "IDBI: the Software page has the i-locator phone app.",
    )),
    ("1.0.23", (
        "Each bank has its own version of the fingerprint and GPS software. An update for one bank does not touch the others.",
        "Iris device has its own picture, and My devices fits on small screens.",
    )),
    ("1.0.22", (
        "BC Cloud has the colours of your own bank.",
        "Give stars to BC Cloud and tell us what is wrong. The new Feedback page is always in the menu.",
        "Old notifications no longer pop up when the PC was off for days; they are under the bell.",
    )),
    ("1.0.21", (
        "BOB, BOI, PNB and IDBI are here too. You see only the software of your own bank.",
        "The Dashboard shows if everything needed for login is ready on this PC.",
        "BOB Kiosk and PNB Kiosk icons on the desktop, like SBI Kiosk.",
        "How to install: the steps for BOB, BOI, PNB and IDBI software and the Epson PLQ-35 printer.",
    )),
    ("1.0.20", (
        "The login page is a small window again, with the same new look.",
        "If another installation is still running, BC Cloud waits and tries again instead of failing.",
    )),
    ("1.0.19", (
        "Telugu / English button at the top, next to the bell. Change it at any time.",
        "Profile page: your details, and your devices. Change a device there when you buy a new one.",
        "SBI Kiosk opens only when the GPS driver, PeriServices and the fingerprint device are ready. BC Cloud helps you.",
        "Profile shows the serial number of your Morpho device, with a Copy button.",
        "Scrolling messages now have a Skip button after the text has run 2 times.",
        "BC Cloud cannot be deleted by mistake, and a deleted desktop icon comes back by itself.",
        "This page tells you what is new in every version.",
    )),
    ("1.0.18", (
        "New screens in Telugu and English, and the first login page again.",
        "Fingerprint, passbook printer and Micro ATM side by side: one click each.",
        "System Check really tests internet, services, fingerprint connection and GPS.",
    )),
    ("1.0.17", (
        "Desktop shortcuts are there only while you are logged in.",
    )),
    ("1.0.15", (
        "PeriServices and the fingerprint service start again by themselves when they stop.",
    )),
)
