"""CI on Windows: the new icon is in the built exe and on the desktop shortcut, also on a PC that had the old shortcut.
python ci/test_icon.py "dist/BC Cloud.exe" """
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bc_cloud as b  # noqa: E402

tmp = Path(tempfile.mkdtemp())
b.INSTALLED_EXE = Path(sys.argv[1]).resolve()
b.INSTALL_DIR, b.SHORTCUT = b.INSTALLED_EXE.parent, tmp / "BC Cloud.lnk"
bad = []


def check(what, ok, more=""):
    print("PASS" if ok else "FAIL", what, more)
    if not ok:
        bad.append(what)


def ps(text, **env):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", text], capture_output=True, text=True, env={**os.environ, **env})
    print(r.stderr[-500:])
    return r.stdout.strip()


def near(a, c):
    """The mean difference of two pictures on white (0 = the same)."""
    flat = [Image.alpha_composite(Image.new("RGBA", i.size, "white"), i.convert("RGBA")).convert("L") for i in (a, c)]
    d = ImageChops.difference(*flat)
    return sum(k * n for k, n in enumerate(d.histogram())) / (d.width * d.height)


ico = Image.open(b.resource_path("BC_Cloud.ico"))
check("sizes in the icon", {16, 24, 32, 48, 256} <= {w for w, _ in ico.info["sizes"]}, str(sorted(ico.info["sizes"])))
ico.size = (32, 32)
want = ico.convert("RGBA")
# the shortcut of the version before: it took its picture from the exe
ps("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:L);$s.TargetPath=$env:E;$s.IconLocation=$env:E+',0';$s.Save()",
   L=str(b.SHORTCUT), E=str(b.INSTALLED_EXE))
b.make_shortcut()
where = "(New-Object -ComObject WScript.Shell).CreateShortcut($env:L).IconLocation"
check("a shortcut that is there is left alone", "BC Cloud.exe" in ps(where, L=str(b.SHORTCUT)))
b.make_shortcut(force=True)                                  # what install_self does after an update
loc = ps(where, L=str(b.SHORTCUT))
check("the shortcut has the new picture", Path(loc.rsplit(",", 1)[0]) == Path(b.shortcut_icon()) and "BC_Cloud-" in loc, loc)
check("that picture is the app's", Path(b.shortcut_icon()).read_bytes() == b.resource_path("BC_Cloud.ico").read_bytes())
ps("Add-Type -AssemblyName System.Drawing;[Drawing.Icon]::ExtractAssociatedIcon($env:E).ToBitmap().Save($env:P)",
   E=str(b.INSTALLED_EXE), P=str(tmp / "exe.png"))
d = near(Image.open(tmp / "exe.png"), want)
check("the exe has the new picture", d < 12, f"difference {d:.1f}")
sys.exit(1 if bad else 0)
