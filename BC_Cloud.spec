# PyInstaller spec for BC Cloud.  Build on Windows:  pyinstaller --noconfirm BC_Cloud.spec
a = Analysis(
    ["bc_cloud.py"],
    datas=[("config/manifest-v2.json", "."), ("BC_Cloud.ico", ".")],
    hiddenimports=["updater"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas,
    name="BC Cloud",
    console=False,
    icon="BC_Cloud.ico",
    uac_admin=True,          # installers and msiexec need administrator rights
)
