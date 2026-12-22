"""CI: desktop Quick Link shortcuts (.lnk with own icon), rename of SBI Unify -> SBI Kiosk, always one of each (deleted ones come back)."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up
tmp = Path(tempfile.mkdtemp()); desk = tmp / "desk"; desk.mkdir()
up.ROOT = tmp / "root"; up.ROOT.mkdir()
import bc_cloud as bc
bc.PUBLIC_DESKTOP = desk; bc.QUICK_LINKS_DONE = up.ROOT / "done.json"
# state of a PC on 25.8.2: SBI Unify.url present, BC Cloud Website deleted by agent, SBI BC Portal.url present
(desk / "SBI Unify.url").write_text("[InternetShortcut]\r\nURL=https://fi.sbi.bank.in/unifyapp/login/\r\n")
(desk / "SBI BC Portal.url").write_text("[InternetShortcut]\r\nURL=http://sbibc.csccloud.in/vle/login.jsp\r\n")
bc.QUICK_LINKS_DONE.write_text(json.dumps(["BC Cloud Website", "SBI BC Portal", "SBI Unify"]))
bc.make_quick_link_shortcuts()
files = sorted(os.listdir(desk)); print("after upgrade:", files)
ok = files == ["BC Cloud Website.lnk", "SBI BC Portal.lnk", "SBI Kiosk.lnk"]   # always one of each, old SBI Unify gone
for f in files:
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{desk / f}'); $s.TargetPath; $s.Arguments; $s.IconLocation"],
        capture_output=True, text=True)
    print(f, "->", r.stdout.strip().replace("\n", " | "))
    ok = ok and "explorer.exe" in r.stdout.lower() and ".ico" in r.stdout
# fresh PC
desk2 = tmp / "desk2"; desk2.mkdir(); bc.PUBLIC_DESKTOP = desk2; bc.QUICK_LINKS_DONE.unlink()
bc.make_quick_link_shortcuts(); f2 = sorted(os.listdir(desk2)); print("fresh:", f2)
ok = ok and f2 == ["BC Cloud Website.lnk", "SBI BC Portal.lnk", "SBI Kiosk.lnk"]
(desk2 / "SBI Kiosk.lnk").unlink(); bc.make_quick_link_shortcuts(); f3 = sorted(os.listdir(desk2)); print("after delete:", f3)
ok = ok and "SBI Kiosk.lnk" in f3   # a deleted shortcut comes back
print("RESULT", "PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
