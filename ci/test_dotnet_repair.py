"""On a Windows CI runner: break PowerShell like on the agent PC (no machine.config),
then check that updater.repair_dotnet_config() makes it start again."""
import os, shutil, subprocess, sys, logging
sys.path.insert(0, os.getcwd())
import updater as up
logging.basicConfig(level=logging.INFO)
up.log.addHandler(logging.StreamHandler(sys.stdout))

def ps():
    p = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "Write-Output PS-OK; [Net.ServicePointManager]::SecurityProtocol"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    print("exit", p.returncode & 0xFFFFFFFF, (p.stdout + p.stderr).strip()[:300])
    return p.returncode == 0

mode = sys.argv[1]
for d, _ in up._netfx_config_dirs():
    print(d, sorted(os.listdir(d)))
for arch in ("amd64", "x86"):
    print("winsxs", arch, up._winsxs_machine_config(arch))
assert ps(), "PowerShell broken before test"
for d, _ in up._netfx_config_dirs():
    for f in ("machine.config", "machine.config.default") if mode != "keepdefault" else ("machine.config",):
        p = d / f
        if p.exists():
            os.remove(p)
    if mode == "minimal":   # hide WinSxS by making it look like other Framework copies are gone too
        up._winsxs_machine_config = lambda arch: None
print("broken:"); ok = ps(); assert not ok, "expected PowerShell to fail with machine.config gone"
print("fixed:", up.repair_dotnet_config())
assert ps(), "PowerShell still broken after repair"
print("PASS", mode)
