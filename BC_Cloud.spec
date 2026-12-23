# PyInstaller spec for BC Cloud.  Build on Windows:  pyinstaller --noconfirm BC_Cloud.spec
a = Analysis(
    ["bc_cloud.py"],
    datas=[("config/manifest-v2.json", "."), ("BC_Cloud.ico", "."), ("bc_cloud_logo.png", "."), ("netfx_machine.config", "."),
           ("link_bc.png", "."), ("link_b.png", "."), ("link_sbikiosk.png", "."), ("link_bobkiosk.png", "."), ("link_pnbkiosk.png", "."),
           ("link_bc.ico", "."), ("link_b.ico", "."), ("link_sbikiosk.ico", "."),
           ("link_bobkiosk.ico", "."), ("link_pnbkiosk.ico", ".")],
    hiddenimports=["updater", "tools", "auth", "lockui", "kiosk", "desklinks", "installguard", "videomsg", "notifystyles", "svcwatch", "kioskgate", "howto", "device_serial", "msgviews", "checks", "lang", "palette", "rating", "whatsnew", "PIL.Image", "PIL.ImageTk", "certifi", "pystray", "pystray._win32"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas,
    name="BC Cloud",
    console=False,
    icon="BC_Cloud.ico",
    uac_admin=True,          # installers and msiexec need administrator rights
)
