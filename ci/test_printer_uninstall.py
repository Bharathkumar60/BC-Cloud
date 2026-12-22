"""Windows CI: install TVS and Epson PLQ50 with BC Cloud's own code, then uninstall them the same way."""
import json, os, sys, logging
sys.path.insert(0, os.getcwd())
import updater as up
up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
m = json.load(open("config/manifest-v2.json", encoding="utf-8"))
for pid in sys.argv[1:]:
    d = next(p for p in m["packages"] if p["id"] == pid)
    d["url"] = d.get("url") or d.get("trial_url")
    pkg = up.Package.from_dict(d)
    r = up.update_package(pkg)
    print(pid, "install:", r)
    st = up.package_status(pkg); print(pid, "status after install:", st.installed, st.state)
    assert st.installed, "not detected after install"
    r = up.uninstall_package(pkg); print(pid, "uninstall:", r)
    st = up.package_status(pkg); print(pid, "status after uninstall:", st.installed, st.state)
    for f in up.LOGS.glob(pid + "*"):
        print("----", f); print(f.read_text(errors="replace")[-3000:])
    assert r.ok and not st.installed, "uninstall failed"
    print("PASS", pid)
