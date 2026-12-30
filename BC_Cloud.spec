# PyInstaller spec for BC Cloud.  Build on Windows:  pyinstaller --noconfirm BC_Cloud.spec
a = Analysis(
    ["bc_cloud.py"],
    datas=[("config/manifest-v2.json", "."), ("BC_Cloud.ico", "."), ("bc_cloud_logo.png", "."), ("look_icons.png", "."), ("look_hero.png", "."), ("look_logo.png", "."), ("look_bai.png", "."), ("netfx_machine.config", "."),
           ("link_bc.png", "."), ("link_b.png", "."), ("link_sbikiosk.png", "."), ("link_bobkiosk.png", "."), ("link_pnbkiosk.png", "."), ("link_idbikiosk.png", "."), ("link_boikiosk.png", "."),
           ("link_bc.ico", "."), ("link_b.ico", "."), ("link_sbikiosk.ico", "."),
           ("link_bobkiosk.ico", "."), ("link_pnbkiosk.ico", "."), ("link_idbikiosk.ico", "."), ("link_boikiosk.ico", ".")],
    hiddenimports=["updater", "tools", "auth", "lockui", "kiosk", "desklinks", "installguard", "installhelp", "repair", "consoles", "rdstate", "known", "videomsg", "notifystyles", "svcwatch", "runtimes", "iwinnac", "morphocert", "kioskgate", "kioskask", "remoteinstall", "howto", "plqprinter", "plqsetup", "device_serial", "devices", "msgviews", "checks", "lang", "palette", "look", "dashboard", "bai", "rating", "whatsnew", "PIL.Image", "PIL.ImageTk", "certifi", "pystray", "pystray._win32"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas,
    name="BC Cloud",
    console=False,
    icon="BC_Cloud.ico",
    # Unpack here and not in TEMP: when a cleaner empties TEMP while BC Cloud starts, Windows shows "Failed to start
    # embedded python interpreter!". Same folder as RUN_DIR in updater.py, which also clears old copies.
    runtime_tmpdir=r"%PROGRAMDATA%\BC Cloud\run",
    uac_admin=True,          # installers and msiexec need administrator rights
)
