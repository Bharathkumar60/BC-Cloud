"""Windows CI: a BC Cloud that has not updated itself yet (its updater.py is in the folder given) installs the package in
the current list too."""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, sys.argv[1])
import updater as up  # noqa: E402

up.setup_logging()
pkg = up.Package.from_dict(next(p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"] if p["id"] == "ch341"))
up.clean_driver("ch341ser.inf")
for again in (False, True):
    up._DRIVER_CACHE["t"] = 0.0
    r = up.update_package(pkg, reinstall=again)
    up._DRIVER_CACHE["t"] = 0.0
    ok = r.ok and up.package_status(pkg).state == "Up to date"
    print("RESULT", "PASS" if ok else "FAIL", "|", up.DISPLAY_VERSION, "reinstall" if again else "install", "|", r.message, flush=True)
    if not ok:
        sys.exit(1)
