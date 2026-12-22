"""Windows CI: a printer named like ours (generic driver) stands in for TVS; BC Cloud's uninstall must remove it."""
import json, os, subprocess, sys, logging
sys.path.insert(0, os.getcwd())
import updater as up
up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
ps = lambda c: subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True)
r = ps("Add-PrinterPort -Name 'COM1:' -ErrorAction SilentlyContinue; Add-Printer -Name 'Compuprint SP40PlusT' -DriverName 'Microsoft Print To PDF' -PortName 'COM1:'; "
       "Add-Printer -Name 'Other Printer' -DriverName 'Microsoft Print To PDF' -PortName 'COM1:'; Get-Printer | Select Name,DriverName | Format-Table | Out-String")
print(r.stdout, r.stderr)
d = next(p for p in json.load(open("config/manifest-v2.json", encoding="utf-8"))["packages"] if p["id"] == "tvs-speed40plus")
pkg = up.Package.from_dict(d)
st = up.package_status(pkg); print("before:", st.installed, st.state); assert st.installed
res = up.uninstall_package(pkg); print("uninstall:", res)
st = up.package_status(pkg); print("after:", st.installed, st.state)
print((up.LOGS / "tvs-speed40plus-uninstall.log").read_text(errors="replace"))
left = ps("(Get-Printer).Name -join ', '").stdout.strip(); print("printers left:", left)
assert res.ok and not st.installed and "Other Printer" in left
print("PASS")
