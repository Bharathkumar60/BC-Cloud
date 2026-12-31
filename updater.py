"""
BC Cloud update engine.

No UI code lives here, so it can be tested on its own and reused by the
Tkinter app (bc_cloud.py).  Everything that touches Windows (registry,
services, msiexec) is guarded so the module still imports on Linux/macOS
for testing.

Flow for one package ("Update now"):
    1. fetch manifest (GitHub raw, cache-busted)  -> latest version + URL + SHA-256
    2. detect installed version from the Windows "Apps" registry keys
    3. if installed < latest:
         download -> verify SHA-256 -> stop services / kill processes
         -> silent uninstall of old version -> silent install of new version
         -> re-detect and verify the new version is present
"""

from __future__ import annotations

import hashlib
import json
import logging
import ntpath
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

import installguard

# ---------------------------------------------------------------------------
# Paths and constants
# ---------------------------------------------------------------------------

APP_NAME = "BC Cloud"
APP_VERSION = "25.9.47"        # build version: the number updates compare (always goes up)
DISPLAY_VERSION = "1.0.37"    # version shown to agents (restarted at 1.0.0 after the trials)

# Change these two lines if the repository moves.
GITHUB_REPO = "Bharathkumar60/BC-Cloud"
MANIFEST_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/config/manifest-v2.json"

ROOT = Path(os.environ.get("PROGRAMDATA", str(Path.home()))) / APP_NAME
DOWNLOADS = ROOT / "downloads"
LOGS = ROOT / "logs"
RUN_DIR = ROOT / "run"                   # BC Cloud.exe unpacks itself here (runtime_tmpdir in BC_Cloud.spec), not in TEMP
CACHED_MANIFEST = ROOT / "manifest.cache.json"
STATE_FILE = ROOT / "installed.json"     # versions BC Cloud itself installed

OK_EXIT_CODES = {0, 3010, 1641}          # 3010/1641 = success, reboot needed
REBOOT_EXIT_CODES = {3010, 1641}
INSTALL_TIMEOUT = 20 * 60                # seconds
UNINSTALL_TIMEOUT = 10 * 60
USER_AGENT = f"BC-Cloud/{APP_VERSION}"

IS_WINDOWS = sys.platform.startswith("win")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def child_env() -> dict:
    """Environment for every program BC Cloud starts.

    A PyInstaller onefile exe tells its children where its unpacked files live
    (_MEI folder). When BC Cloud restarts itself, the new copy would reuse the
    OLD copy's _MEI folder, which Windows deletes as soon as the old copy exits.
    The new copy then fails with "No such file ... base_library.zip".
    PYINSTALLER_RESET_ENVIRONMENT makes each started exe unpack its own files."""
    env = {k: v for k, v in os.environ.items()
           if not (k.upper().startswith("_PYI_") or k.upper() == "_MEIPASS2")}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env

log = logging.getLogger("bc_cloud")


def setup_logging() -> Path:
    LOGS.mkdir(parents=True, exist_ok=True)
    path = LOGS / "bc_cloud.log"
    if not log.handlers:
        h = logging.FileHandler(path, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
    return path


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------

_VERSION_PART = re.compile(r"\d+")


def parse_version(v: object) -> tuple[int, ...]:
    """'V1.1.82' -> (1, 1, 82); '1.1.82.0' -> (1, 1, 82); '' -> ()."""
    nums = [int(n) for n in _VERSION_PART.findall(str(v or ""))]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    return tuple(nums)


def compare_versions(a: object, b: object) -> int:
    """-1 if a < b, 0 if equal, 1 if a > b.  Missing parts count as 0."""
    pa, pb = parse_version(a), parse_version(b)
    n = max(len(pa), len(pb))
    pa += (0,) * (n - len(pa))
    pb += (0,) * (n - len(pb))
    return (pa > pb) - (pa < pb)


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------

@dataclass
class Package:
    id: str
    name: str
    version: str
    url: str
    sha256: str = ""
    banks: list[str] = field(default_factory=lambda: ["common"])
    category: str = "Software"
    required: bool = True
    installer_type: str = "auto"          # auto | msi | exe | inno | nsis
    silent_args: str = ""
    uninstall_first: bool = True
    uninstall_args: str = ""              # extra args for EXE uninstallers
    match: list[str] = field(default_factory=list)   # regexes on DisplayName
    exclude: list[str] = field(default_factory=list)
    detect_file: str = ""                 # optional: exe whose file version is the installed version
    stop_services: list[str] = field(default_factory=list)
    start_services: list[str] = field(default_factory=list)
    kill_processes: list[str] = field(default_factory=list)
    remove_paths: list[str] = field(default_factory=list)   # folders/files deleted after the old version is removed
    install_cmd: list[str] = field(default_factory=list)    # for installer_type "zip": command run inside the extracted folder
    detect_driver_inf: str = ""           # driver package, e.g. ch341ser.inf: version read from the Windows driver store
    delete_services: list[str] = field(default_factory=list)  # leftover services removed before install
    detect_registry: str = ""             # e.g. HKLM\SYSTEM\...\Drivers\Version-3\<printer driver>; exists = installed
    detect_paths: list[str] = field(default_factory=list)   # files/folders that ALL exist = installed (%VARS% allowed)
    uninstall_ps: str = ""                # for packages with no Apps-list entry: PowerShell that removes them
    uninstall_infs: list[str] = field(default_factory=list)  # driver packages (original inf names) to delete after it
    mandatory: bool = False               # True = install automatically without a click
    strip_selfreg: bool = False           # MSI: drop the SelfReg table (TCS PeriServices: IEShims.dll fails
                                          # to register -> error 1904 -> 1603 when installed silently)
    testers: list[str] = field(default_factory=list)  # trial: only these User IDs get trial_url
    trial_url: str = ""
    brand: str = ""                       # inside a group: Morpho / Mantra -> one, the other or both
    default_on: bool = False              # optional, but counted as picked until the agent chooses
    own_versions: str = ""                # regex. SBI and BOB both call their software "PeriServiceSetup": a version that
                                          # does not match is the other bank's build and is replaced, even when higher
    group: str = ""                       # optional device type, e.g. "Passbook printer": the agent picks theirs
    notes: str = ""
    by_bank: dict = field(default_factory=dict)   # {"bob": {"version", "url", "sha256"}}: software every bank uses, but each
                                          # bank gets its own version. The fields outside are for BC Cloud before 1.0.23

    @classmethod
    def from_dict(cls, d: dict) -> "Package":
        known = {f for f in cls.__dataclass_fields__}
        clean = {k: v for k, v in d.items() if k in known}
        clean.setdefault("name", d.get("id", ""))
        clean.setdefault("version", "")
        clean.setdefault("url", "")
        if not clean.get("match"):
            clean["match"] = [re.escape(clean["name"])]
        return cls(**clean)

    def kind(self) -> str:
        if self.installer_type != "auto":
            return self.installer_type
        path = self.url.lower().split("?")[0]
        return "msi" if path.endswith(".msi") else ("zip" if path.endswith(".zip") else "exe")


@dataclass
class Manifest:
    raw: dict
    packages: list[Package]
    banks: list[dict]
    app: dict
    source: str                               # "online" | "cache" | "bundled"

    def for_bank(self, bank_id: str) -> list[Package]:
        if bank_id in ("", "all"):
            return list(self.packages)
        return [p for p in self.packages if bank_id in p.banks or "common" in p.banks]


# full names, as they may stand next to a KO code in the sheet
BANK_NAMES = {"statebankofindia": "sbi", "bankofbaroda": "bob", "bankofindia": "boi", "punjabnationalbank": "pnb",
              "idbibank": "idbi"}


def bank_id(m: "Manifest | None", name: str) -> str:
    """Update-list id of the bank the login server names ("BOB", "Bank of Baroda"). No name = SBI, as always.
    A bank that is not in the list gets its own (unknown) id: only the common software, never SBI's."""
    key = re.sub(r"[^a-z]", "", (name or "").lower())
    if not key:
        return "sbi"
    for b in (m.banks if m else []):
        if key in (b["id"], re.sub(r"[^a-z]", "", b.get("name", "").lower())):
            return b["id"]
    return BANK_NAMES.get(key, key)


MY_DEVICES_FILE = ROOT / "my_devices.json"


def my_devices() -> set[str] | None:
    """Optional packages (printers, Micro ATM, ...) the agent said they have. None = not chosen yet."""
    try:
        d = json.loads(MY_DEVICES_FILE.read_text("utf-8"))
        return {str(x) for x in d.get("ids", [])}
    except (OSError, ValueError, AttributeError):
        return None


def device_asked(group: str) -> bool:
    """Did the agent answer this box of the device question? (Answers saved before 1.0.19 do not say.)"""
    try:
        return group in json.loads(MY_DEVICES_FILE.read_text("utf-8")).get("asked", [])
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def save_my_devices(ids: Iterable[str], asked: Iterable[str] = ()) -> None:
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        MY_DEVICES_FILE.write_text(json.dumps({"ids": sorted(set(ids)), "asked": sorted(set(asked))}), encoding="utf-8")
    except OSError as e:
        log.warning("my devices: %s", e)


def apply_bank(m: "Manifest", bank: str) -> bool:
    """Take the bank's own version of the software that is kept separately for each bank (by_bank). The id stays the
    same, so what is installed and what the CSP picked still counts. True = something is different now."""
    changed = False
    raw: dict[str, dict] = {}
    for key in ("packages", "software", "drivers"):
        for d in m.raw.get(key, []):
            if isinstance(d, dict) and d.get("id"):
                raw.setdefault(d["id"], d)
    for i, p in enumerate(m.packages):
        if not p.by_bank:
            continue
        own = p.by_bank.get(bank)
        new = Package.from_dict({**raw[p.id], **(own if isinstance(own, dict) else {}), "id": p.id})
        if new != p:
            m.packages[i] = new
            changed = True
    return changed


_tester = ""                                 # the User ID on this PC: self-update reads the list again and needs it


def apply_app_test(m: "Manifest", uid: str) -> bool:
    """A new BC Cloud for a few User IDs only, before everyone gets it. In the update list, next to "app":
    "app_test": {"testers": ["ID"], "version", "display", "url", "sha256"}. Everyone else, and a list with a mistake in it, stays
    with "app". (BC Cloud before 25.9.45 does not know this entry.)"""
    t = (m.raw or {}).get("app_test")
    if not uid or not isinstance(t, dict) or not isinstance(t.get("testers"), list):
        return False
    if uid not in {str(x).strip().upper() for x in t["testers"]}:
        return False
    url, sha, version = (str(t.get(k) or "") for k in ("url", "sha256", "version"))
    if not url.startswith("https://") or not re.fullmatch(r"[0-9a-fA-F]{64}", sha) or not re.fullmatch(r"\d+(\.\d+)+", version):
        return False
    if compare_versions(version, str((m.app or {}).get("version") or "0")) <= 0:
        return False                         # everyone has that one or a newer one already
    m.app = {k: v for k, v in t.items() if k != "testers"}
    return True


def apply_testers(m: "Manifest", user_id: str) -> None:
    """A package on trial (testers list) shows as 'coming soon' for everyone else."""
    global _tester
    uid = _tester = (user_id or "").strip().upper()
    apply_app_test(m, uid)
    for p in m.packages:
        if not p.testers:
            continue
        if uid in {t.strip().upper() for t in p.testers}:
            p.url = p.url or p.trial_url          # url stays empty in the list, so older versions show "coming soon"
        else:
            p.url = ""


def wanted(pkg: Package, status: "Status | None", chosen: set[str] | None) -> bool:
    """Does this PC need this package? Required ones always; optional ones when the agent picked
    them or they are already installed."""
    picked = pkg.default_on if chosen is None else pkg.id in chosen
    return pkg.required or picked or bool(status and status.installed)


def parse_manifest(data: dict, source: str) -> Manifest:
    if not isinstance(data, dict):
        raise ValueError("manifest is not a JSON object")
    items: list[dict] = []
    # schema 2 uses "packages"; schema 1 split items into "packages" + "software".
    for key in ("packages", "software", "drivers"):
        items.extend(x for x in data.get(key, []) if isinstance(x, dict))
    seen: set[str] = set()
    packages = []
    for d in items:
        if not d.get("id") or d["id"] in seen:
            continue
        seen.add(d["id"])
        packages.append(Package.from_dict(d))
    return Manifest(data, packages, data.get("banks", []), data.get("app", {}), source)


def _hdrs(url: str, **extra: str) -> dict:
    return {"User-Agent": USER_AGENT, **extra}


def _ssl_context():
    """Windows certificate store + the certifi list bundled in the exe. Some PCs miss the root
    certificate GitHub's download servers use (Windows only fetches it when a browser asks), which
    gave 'CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate'."""
    import ssl
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception as e:  # noqa: BLE001
        log.warning("certifi not loaded: %s", e)
    return ctx


# every urlopen in BC Cloud (updates, login, messages, posters) uses this context
urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPSHandler(context=_ssl_context())))


def _http_get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers=_hdrs(url, **{"Cache-Control": "no-cache"}))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def load_manifest(bundled_path: Optional[Path] = None, url: Optional[str] = None) -> Manifest:
    """Online first (with cache-buster so a fresh upload shows up within a minute),
    then the last good online copy, then the copy bundled inside the exe."""
    url = url or MANIFEST_URL
    try:
        sep = "&" if "?" in url else "?"
        data = json.loads(_http_get(f"{url}{sep}t={int(time.time())}").decode("utf-8-sig"))
        m = parse_manifest(data, "online")
    except Exception as e:  # noqa: BLE001 - fall back to offline copies
        log.warning("online manifest failed: %s", e)
    else:
        # keep a copy for offline use; if saving it fails (file in use by a second BC Cloud, antivirus,
        # rights) the fresh online list is still used. Falling back to the old copy here made a PC keep
        # offering an old build whose SHA-256 no longer matched the file online.
        try:
            ROOT.mkdir(parents=True, exist_ok=True)
            tmp = CACHED_MANIFEST.with_name(f"{CACHED_MANIFEST.stem}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(tmp, CACHED_MANIFEST)
        except OSError as e:
            log.warning("could not save the update list copy: %s", e)
        return m
    for path, src in ((CACHED_MANIFEST, "cache"), (bundled_path, "bundled")):
        try:
            if path and Path(path).exists():
                return parse_manifest(json.loads(Path(path).read_text("utf-8-sig")), src)
        except Exception as e:  # noqa: BLE001
            log.warning("manifest %s unreadable: %s", path, e)
    return Manifest({}, [], [], {}, "none")


# ---------------------------------------------------------------------------
# Detection (Windows "Apps & features" registry)
# ---------------------------------------------------------------------------

@dataclass
class InstalledApp:
    name: str
    version: str
    key: str                     # registry sub-key name (MSI product code for MSI installs)
    uninstall: str
    quiet_uninstall: str
    windows_installer: bool
    location: str = ""

    @property
    def msi_product_code(self) -> str:
        m = re.fullmatch(r"\{[0-9A-Fa-f\-]{36}\}", self.key)
        if m and self.windows_installer:
            return self.key
        m = re.search(r"\{[0-9A-Fa-f\-]{36}\}", self.uninstall or "")
        if m and "msiexec" in (self.uninstall or "").lower():
            return m.group(0)
        return ""


def list_installed_apps() -> list[InstalledApp]:
    if not IS_WINDOWS:
        return []
    import winreg

    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", 0),
    ]
    out: list[InstalledApp] = []
    seen: set[tuple[str, str]] = set()

    def val(k, name, default=""):
        try:
            return winreg.QueryValueEx(k, name)[0]
        except OSError:
            return default

    for hive, path, view in roots:
        try:
            root = winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    sub = winreg.EnumKey(root, i)
                    with winreg.OpenKey(root, sub) as k:
                        name = str(val(k, "DisplayName")).strip()
                        if not name or val(k, "SystemComponent", 0) == 1:
                            continue
                        app = InstalledApp(
                            name=name,
                            version=str(val(k, "DisplayVersion")).strip(),
                            key=sub,
                            uninstall=str(val(k, "UninstallString")).strip(),
                            quiet_uninstall=str(val(k, "QuietUninstallString")).strip(),
                            windows_installer=val(k, "WindowsInstaller", 0) == 1,
                            location=str(val(k, "InstallLocation")).strip(),
                        )
                except OSError:
                    continue
                if (app.key, app.name) in seen:
                    continue
                seen.add((app.key, app.name))
                out.append(app)
    return out


def file_version(path: str) -> str:
    """Windows file version of an exe/dll, '' if unavailable."""
    if not IS_WINDOWS or not path:
        return ""
    path = os.path.expandvars(path)
    if not os.path.exists(path):
        return ""
    import ctypes
    from ctypes import wintypes

    ver = ctypes.windll.version
    size = ver.GetFileVersionInfoSizeW(path, None)
    if not size:
        return ""
    buf = ctypes.create_string_buffer(size)
    if not ver.GetFileVersionInfoW(path, 0, size, buf):
        return ""
    p = ctypes.c_void_p()
    n = wintypes.UINT()
    if not ver.VerQueryValueW(buf, "\\", ctypes.byref(p), ctypes.byref(n)):
        return ""

    class VS_FIXEDFILEINFO(ctypes.Structure):
        _fields_ = [(f, wintypes.DWORD) for f in (
            "sig", "struc", "ms", "ls", "pms", "pls", "mask", "flags", "os", "type", "sub", "dms", "dls")]

    fi = ctypes.cast(p, ctypes.POINTER(VS_FIXEDFILEINFO)).contents
    return f"{fi.ms >> 16}.{fi.ms & 0xFFFF}.{fi.ls >> 16}.{fi.ls & 0xFFFF}"


def paths_exist(paths: list[str]) -> bool:
    return bool(paths) and all(os.path.exists(os.path.expandvars(p)) for p in paths)


def registry_key_exists(path: str) -> bool:
    if not IS_WINDOWS or not path:
        return False
    import winreg

    hive_name, _, sub = path.partition("\\")
    hive = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKEY_LOCAL_MACHINE": winreg.HKEY_LOCAL_MACHINE,
            "HKCU": winreg.HKEY_CURRENT_USER, "HKEY_CURRENT_USER": winreg.HKEY_CURRENT_USER}.get(hive_name.upper())
    if hive is None:
        return False
    try:
        winreg.CloseKey(winreg.OpenKey(hive, sub, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY))
        return True
    except OSError:
        return False


_DRIVER_CACHE: dict = {"t": 0.0, "data": {}}


def _driver_folders() -> list[tuple[str, str, str]]:
    """(oemNN.inf, original inf name, version) of every added driver, read from the Windows folders. For Windows 10
    before version 1607: its pnputil has no /enum-drivers, and its older list leaves the original name out."""
    windir = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    oem = {f.read_bytes(): f.name for f in (windir / "INF").glob("oem*.inf")}
    out = []
    for folder in (windir / "System32" / "DriverStore" / "FileRepository").glob("*.inf_*"):
        inf = folder / (folder.name.lower().split(".inf_")[0] + ".inf")
        try:
            raw = inf.read_bytes()
        except OSError:
            continue
        if raw in oem:
            text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "latin-1", "replace")
            ver = re.search(r"^\s*DriverVer\s*=[^,\r\n]*,\s*([\d.]+)", text, re.I | re.M)
            out.append((oem[raw], inf.name.lower(), ver.group(1) if ver else ""))
    return out


def driver_store() -> dict[str, str]:
    """{original inf name (lower): newest driver version} from `pnputil /enum-drivers`."""
    if not IS_WINDOWS:
        return {}
    if time.time() - _DRIVER_CACHE["t"] < 30:
        return _DRIVER_CACHE["data"]
    out: dict[str, str] = {}
    try:
        r = subprocess.run(["pnputil.exe", "/enum-drivers"], capture_output=True, text=True, timeout=60,
                           creationflags=NO_WINDOW, check=False)
        name = ""
        for line in (r.stdout or "").splitlines():
            key, _, value = line.partition(":")
            key, value = key.strip().lower(), value.strip()
            if key == "original name":
                name = value.lower()
            elif key == "driver version" and name:
                ver = value.split()[-1] if value else ""
                if compare_versions(ver, out.get(name, "")) > 0:
                    out[name] = ver
                name = ""
    except Exception as e:  # noqa: BLE001
        log.warning("pnputil failed: %s", e)
    _DRIVER_CACHE.update(t=time.time(), data=out)
    return out


def driver_version(inf: str) -> str:
    """Version of an added driver, "" = not there. Also where pnputil gives no list (driver_store() stays empty there:
    the SBI Kiosk check then lets the CSP through)."""
    drivers = driver_store()
    if drivers or not IS_WINDOWS:
        return drivers.get(inf.lower(), "")
    try:
        found = [ver for _, name, ver in _driver_folders() if name == inf.lower()]
    except OSError as e:
        log.warning("driver folders: %s", e)
        return ""
    return max(found, key=parse_version, default="")


def driver_published_names(inf: str) -> list[str]:
    """oemNN.inf names Windows gave to every copy of a driver package (original name inf)."""
    if not IS_WINDOWS or not inf:
        return []
    out, pub = [], ""
    try:
        r = subprocess.run(["pnputil.exe", "/enum-drivers"], capture_output=True, text=True, timeout=60,
                           creationflags=NO_WINDOW, check=False)
        for line in (r.stdout or "").splitlines():
            key, _, value = line.partition(":")
            key, value = key.strip().lower(), value.strip()
            if key == "published name":
                pub = value
            elif key == "original name":
                if pub and value.lower() == inf.lower():
                    out.append(pub)
                pub = ""
        if r.returncode and not out:
            out = [oem for oem, name, _ in _driver_folders() if name == inf.lower()]
    except Exception as e:  # noqa: BLE001
        log.warning("pnputil failed: %s", e)
    return out


def delete_driver(oem: str) -> int:
    rc = run(["pnputil.exe", "/delete-driver", oem, "/uninstall", "/force"], UNINSTALL_TIMEOUT)
    if rc not in (0, 3010):                  # Windows 10 before 1607 (or 1703 for /uninstall): the older command
        rc = run(["pnputil.exe", "-f", "-d", oem], UNINSTALL_TIMEOUT)
    return rc


def uninstall_driver(pkg: Package) -> Result:
    """Remove a driver package from the driver store and from the devices using it."""
    names = driver_published_names(pkg.detect_driver_inf)
    if not names:
        return Result(True, "Not installed")
    reboot = False
    for oem in names:
        rc = delete_driver(oem)
        if rc == 3010:
            reboot = True
        elif rc != 0:
            return Result(False, f"Driver {oem} could not be removed (code {rc}). Unplug the device and try again.")
    _DRIVER_CACHE["t"] = 0.0
    if driver_published_names(pkg.detect_driver_inf):
        return Result(False, "Driver is still in Windows after uninstall. Restart and try again.", reboot)
    _save_state(pkg.id, "")
    return Result(True, "Uninstalled", reboot)


def find_installed(pkg: Package, apps: Iterable[InstalledApp]) -> list[InstalledApp]:
    inc = [re.compile(r, re.I) for r in pkg.match]
    exc = [re.compile(r, re.I) for r in pkg.exclude]
    hits = [a for a in apps
            if any(r.search(a.name) for r in inc) and not any(r.search(a.name) for r in exc)]
    # newest first
    hits.sort(key=lambda a: parse_version(a.version), reverse=True)
    return hits


def _load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save_state(pkg_id: str, version: str) -> None:
    st = _load_state()
    st[pkg_id] = version
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_FILE)


@dataclass
class Status:
    pkg: Package
    installed: str          # "" = not installed, "?" = installed but version unknown
    state: str              # "Not installed" | "Update available" | "Up to date" | "Newer than server"
    entries: list[InstalledApp] = field(default_factory=list)

    @property
    def needs_action(self) -> bool:
        return self.state in ("Not installed", "Update available")


def package_status(pkg: Package, apps: Optional[list[InstalledApp]] = None) -> Status:
    st = _package_status(pkg, list_installed_apps() if apps is None else apps)
    if st.needs_action and not pkg.url:
        st.state = "No download link yet"
    return st


def _package_status(pkg: Package, apps: list[InstalledApp]) -> Status:
    entries = find_installed(pkg, apps)
    installed = ""
    if pkg.detect_file:
        installed = file_version(pkg.detect_file)
    if not installed and pkg.detect_driver_inf:
        installed = driver_version(pkg.detect_driver_inf)
    if not installed and entries:
        installed = entries[0].version or "?"
    if not installed and pkg.detect_registry and registry_key_exists(pkg.detect_registry):
        installed = "?"
    if not installed and paths_exist(pkg.detect_paths):
        installed = "?"
    if not installed:
        return Status(pkg, "", "Not installed", entries)
    if not pkg.version:
        # No version in manifest = "install if missing" (used for drivers whose
        # Apps-list version is a date string that can't be compared).
        return Status(pkg, installed, "Up to date", entries)
    if installed == "?":
        # The installer did not register a version. Use the version BC Cloud last
        # installed; if BC Cloud never installed it, reinstall once to get in sync.
        installed = _load_state().get(pkg.id, "")
        if not installed:
            return Status(pkg, "?", "Update available", entries)
    if pkg.own_versions and not re.search(pkg.own_versions, installed):
        return Status(pkg, installed, "Update available", entries)
    c = compare_versions(installed, pkg.version)
    state = "Update available" if c < 0 else ("Up to date" if c == 0 else "Newer than server")
    return Status(pkg, installed, state, entries)


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_filename(pkg: Package) -> str:
    name = Path(pkg.url.split("?")[0]).name or f"{pkg.id}.exe"
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return f"{pkg.id}-{pkg.version}-{name}"


DOWNLOAD_SEGMENTS = 4                    # parallel connections for big files
SEGMENT_MIN = 8 * 1024 * 1024            # files smaller than this use one connection


def _probe(url: str) -> tuple[int, bool]:
    """(size, supports_ranges) using a 1-byte range request."""
    req = urllib.request.Request(url, headers=_hdrs(url, Range="bytes=0-0"))
    with urllib.request.urlopen(req, timeout=30) as r:
        cr = r.headers.get("Content-Range", "")
        if r.status == 206 and "/" in cr:
            return int(cr.rsplit("/", 1)[1]), True
        return int(r.headers.get("Content-Length") or 0), False


def _download_ranges(url: str, part: Path, total: int, progress: Callable[[int, int], None]) -> None:
    """Download in DOWNLOAD_SEGMENTS parallel ranges into a pre-sized file. Progress of each
    range is saved next to the file, so a broken download continues where it stopped."""
    import threading

    state_file = part.with_name(part.name + ".state")
    n = DOWNLOAD_SEGMENTS
    size = -(-total // n)
    ranges = [[i * size, min(total, (i + 1) * size) - 1] for i in range(n)]
    pos = [r[0] for r in ranges]
    try:
        saved = json.loads(state_file.read_text())
        if saved.get("total") == total and part.exists() and part.stat().st_size == total:
            pos = [max(a, min(int(p), b + 1)) for p, (a, b) in zip(saved["pos"], ranges)]
    except Exception:  # noqa: BLE001
        pass
    if not (part.exists() and part.stat().st_size == total):
        with open(part, "wb") as f:
            f.truncate(total)
        pos = [r[0] for r in ranges]
    lock = threading.Lock()
    done = [sum(p - a for p, (a, _) in zip(pos, ranges))]
    errors: list[Exception] = []

    def save_state() -> None:
        state_file.write_text(json.dumps({"total": total, "pos": pos}))

    def worker(i: int) -> None:
        a, b = ranges[i]
        for attempt in range(6):
            if pos[i] > b:
                return
            try:
                req = urllib.request.Request(url, headers=_hdrs(url, Range=f"bytes={pos[i]}-{b}"))
                with urllib.request.urlopen(req, timeout=60) as r, open(part, "r+b") as f:
                    if r.status != 206:
                        raise RuntimeError("server ignored range request")
                    f.seek(pos[i])
                    since_save = 0
                    while pos[i] <= b:
                        chunk = r.read(min(256 * 1024, b - pos[i] + 1))
                        if not chunk:
                            break
                        f.write(chunk)
                        with lock:
                            pos[i] += len(chunk)
                            done[0] += len(chunk)
                            since_save += len(chunk)
                            if since_save >= 2 * 1024 * 1024:
                                f.flush()
                                save_state()
                                since_save = 0
                        progress(done[0], total)
                if pos[i] > b:
                    return
            except Exception as e:  # noqa: BLE001
                log.warning("segment %d attempt %d: %s", i, attempt + 1, e)
                time.sleep(2 * (attempt + 1))
        errors.append(RuntimeError(f"segment {i} did not finish"))

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    with lock:
        save_state()
    if errors:
        raise errors[0]
    state_file.unlink(missing_ok=True)


def _download_single(url: str, part: Path, progress: Callable[[int, int], None]) -> None:
    req = urllib.request.Request(url, headers=_hdrs(url))
    with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            done += len(b)
            progress(done, total)
    if total and part.stat().st_size != total:
        raise RuntimeError("download incomplete")


def download(pkg: Package, progress: Callable[[int, int], None] = lambda a, b: None,
             require_hash: bool = True) -> Path:
    if not pkg.url:
        raise RuntimeError("No download URL in manifest")
    expected = pkg.sha256.strip().lower()
    if require_hash and not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise RuntimeError("Manifest has no SHA-256 for this package (run tools/publish.py)")
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    dest = DOWNLOADS / _safe_filename(pkg)
    if dest.exists() and expected and sha256_file(dest) == expected:
        return dest                              # already downloaded and verified
    part = dest.with_name(dest.name + ".part")
    last_err: Exception | None = None
    for attempt in range(3):
        went_on = part.exists()                  # a half download from before
        try:
            try:
                total, ranges = _probe(pkg.url)
            except Exception:  # noqa: BLE001
                total, ranges = 0, False
            if ranges and total >= SEGMENT_MIN:
                _download_ranges(pkg.url, part, total, progress)
            else:
                _download_single(pkg.url, part, progress)
            if part.stat().st_size < 1024:
                raise RuntimeError("downloaded file is empty")
            got = sha256_file(part)
            if expected and got != expected:
                part.unlink(missing_ok=True)
                part.with_name(part.name + ".state").unlink(missing_ok=True)
                raise RuntimeError(f"SHA-256 mismatch (got {got[:12]}..., expected {expected[:12]}...)")
            os.replace(part, dest)
            return dest
        except Exception as e:  # noqa: BLE001
            last_err = e
            log.warning("download %s attempt %d failed: %s", pkg.id, attempt + 1, e)
            if "SHA-256" in str(e) and not went_on:
                break                            # (the PC went off while it was written: once more from the start)
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Download failed: {last_err}")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

INNO_SILENT = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-"
NSIS_SILENT = "/S"


def split_command(cmdline: str) -> list[str]:
    """Split an UninstallString such as
       "C:\\Program Files\\X\\unins000.exe" /SILENT   or   C:\\Program Files\\X\\uninst.exe
    into [exe, args...] without needing a shell."""
    s = cmdline.strip()
    if not s:
        return []
    if s.startswith('"'):
        end = s.find('"', 1)
        exe, rest = s[1:end], s[end + 1:]
    else:
        m = re.match(r"(.+?\.exe)(\s|$)(.*)", s, re.I)
        exe, rest = (m.group(1), m.group(3)) if m else (s, "")
    args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in shlex.split(rest, posix=False)]
    return [exe] + args


def _packed_guid(code: str) -> str:
    """{12345678-ABCD-EF01-2345-6789ABCDEF01} -> the 'packed' form Windows Installer uses in the registry."""
    h = code.strip("{}").replace("-", "").upper()
    rev = lambda t: t[::-1]
    swap = "".join(h[i + 1] + h[i] for i in range(16, 32, 2))
    return rev(h[0:8]) + rev(h[8:12]) + rev(h[12:16]) + swap


def msi_local_package(code: str) -> Optional[Path]:
    """The copy of an installed MSI that Windows keeps in C:\\Windows\\Installer (used for uninstall)."""
    if not IS_WINDOWS or not code:
        return None
    import winreg
    sub = ("SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Installer\\UserData\\S-1-5-18\\Products\\"
           + _packed_guid(code) + "\\InstallProperties")
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub, 0, winreg.KEY_READ | view) as k:
                v = winreg.QueryValueEx(k, "LocalPackage")[0]
                if v and Path(v).exists():
                    return Path(v)
        except OSError:
            continue
    return None


def msi_strip_selfreg(msi: Path) -> bool:
    """Delete every row of the MSI's SelfReg table in place (Windows Installer COM through PowerShell)."""
    if not IS_WINDOWS:
        return False
    ps = ("$ErrorActionPreference='Stop';$i=New-Object -ComObject WindowsInstaller.Installer;"
          "$db=$i.GetType().InvokeMember('OpenDatabase','InvokeMethod',$null,$i,@($env:BCC_MSI,1));"
          "try{$v=$db.GetType().InvokeMember('OpenView','InvokeMethod',$null,$db,@('DELETE FROM `SelfReg`'));"
          "$v.GetType().InvokeMember('Execute','InvokeMethod',$null,$v,$null)|Out-Null;"
          "$v.GetType().InvokeMember('Close','InvokeMethod',$null,$v,$null)|Out-Null}catch{exit 3};"
          "$db.GetType().InvokeMember('Commit','InvokeMethod',$null,$db,$null)|Out-Null;exit 0")
    env = child_env()
    env["BCC_MSI"] = str(msi)
    try:
        p = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-Command", ps], capture_output=True, text=True, timeout=120, env=env, stdin=subprocess.DEVNULL,
                           creationflags=NO_WINDOW, check=False)
        log.info("strip SelfReg %s: exit %s %s", msi, p.returncode, (p.stderr or "").strip()[:300])
        return p.returncode == 0
    except Exception as e:  # noqa: BLE001
        log.warning("strip SelfReg %s: %s", msi, e)
        return False


def put_service_back(pkg: Package) -> None:
    """The uninstall of PeriServices stops with 1603 when its service is gone from Windows, and then it can be neither
    removed nor installed. An empty service with that name lets it finish; the uninstall or remove_leftovers() deletes it."""
    for svc in pkg.delete_services:
        if IS_WINDOWS and not service_exists(svc):
            log.info("%s is gone: putting an empty one there for the uninstall", svc)
            run(["sc.exe", "create", svc, "binPath=", r"C:\Windows\System32\cmd.exe", "start=", "demand"], 30)


def remove_app(app: "InstalledApp", pkg: Package) -> int:
    """Run one uninstall (MSI with a log). For strip_selfreg packages the cached MSI is fixed first,
    so its uninstall does not stop at the same self-registration error."""
    cmd = uninstall_command(app, pkg)
    if not cmd:
        return -2
    code = app.msi_product_code
    if code:
        LOGS.mkdir(parents=True, exist_ok=True)
        cmd = cmd + ["/l*v", str(LOGS / f"{pkg.id}-uninstall.log")]
        if pkg.strip_selfreg:
            cached = msi_local_package(code)
            if cached:
                backup = LOGS.parent / "msi-backup" / cached.name
                try:
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    if not backup.exists():
                        shutil.copy2(cached, backup)
                except OSError as e:
                    log.warning("backup %s: %s", cached, e)
                msi_strip_selfreg(cached)
        put_service_back(pkg)
    rc = run_waiting(cmd, UNINSTALL_TIMEOUT)
    if rc == 1603 and code:
        time.sleep(5)
        rc = run(["msiexec.exe", "/x", code, "/passive", "/norestart",
                  "/l*v", str(LOGS / f"{pkg.id}-uninstall-retry.log")], UNINSTALL_TIMEOUT)
    return rc


def remove_leftovers(pkg: Package) -> Optional[str]:
    """Services and folders the old version leaves behind. Returns an error text or None."""
    for svc in pkg.delete_services:
        if service_exists(svc):
            run(["sc.exe", "stop", svc], 60)
            run(["taskkill.exe", "/F", "/IM", "WindowsServiceHost.exe"], 30)
            run(["sc.exe", "delete", svc], 60)
            # A service stays "marked for deletion" while the Services window (mmc.exe)
            # is open, and the new installer then fails with 1603. Close it and wait.
            for i in range(30):
                if not service_exists(svc):
                    break
                if i == 3:
                    run(["taskkill.exe", "/F", "/IM", "mmc.exe"], 30)
                time.sleep(1)
            else:
                return f"Old {svc} service could not be removed. Restart Windows and try again."
    for path in pkg.remove_paths:
        target = Path(os.path.expandvars(path))
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink(missing_ok=True)
    return None


# ---------------------------------------------------------------------------
# Clean reinstall: what the normal uninstall of each software leaves on the PC
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Clean:
    """Only this software's own things (found with ci/probe_leftovers.py on a clean Windows). The list is written here
    and never read from the update list or the registry, so nothing from outside can make BC Cloud delete a folder."""
    paths: tuple[str, ...] = ()
    parents: tuple[str, ...] = ()         # deleted only when empty
    services: tuple[str, ...] = ()
    infs: tuple[str, ...] = ()            # driver packages, by their original inf name
    registry: tuple[str, ...] = ()        # keys below HKLM\\SOFTWARE, 64 and 32 bit


# The Morpho USB driver comes with the L1 RD Service and with MorphoAgent, and each of them puts it back.
MORPHO_USB = Clean(paths=(r"C:\Morpho\MorphoSmart USB Driver",), parents=(r"C:\Morpho",), services=("MSO_SpUsb_Service",),
                   infs=("usbbiodriver.inf",))
MORPHO_USB_APP = r"^MorphoSmart USB"
PERISERVICES = Clean(paths=(r"C:\TCSKioskPinpad",), services=("PinpadService",))
# Left alone on purpose, other makers' devices use them: C:\FingerprintSensors, the Cogent (3M) and Mantra MFS100 drivers
# that MorphoAgent also installs, Mantra's Iris RD Service, SOFTWARE\Mantra.
CLEAN: dict[str, Clean] = {
    "ch341": Clean(paths=(r"C:\WCH.CN\CH341SER",), parents=(r"C:\WCH.CN",), infs=("ch341ser.inf",)),
    "l1rd": Clean(paths=(r"C:\IdemiaL1RdService", r"C:\Morpho\certdata", r"C:\MorphoL1\certdata"),
                  parents=(r"C:\MorphoL1", r"C:\Morpho"), services=("Idemia_L1RD_Service", "Morpholm_RDSrv"),
                  registry=("Morpho",)),
    "morphoagent": Clean(paths=(r"C:\MorphoAgent", r"C:\MORPHORDLOG"), services=("MORPHO_Agent_Service",)),
    "mantra-l1rd": Clean(paths=(r"%ProgramFiles%\Mantra\RDService\L1Device", r"%ProgramData%\MantraMFS110"),
                         parents=(r"%ProgramFiles%\Mantra\RDService", r"%ProgramFiles%\Mantra"),
                         services=("MantraMFS110AVDM", "MFS110SecureWorker")),
    "periservices": PERISERVICES,
    "bob-periservices": PERISERVICES,
    "boi-periservices": PERISERVICES,
}


def delete_service(name: str) -> None:
    if not service_exists(name):
        return
    run(["sc.exe", "stop", name], 60)
    time.sleep(2)
    run(["sc.exe", "delete", name], 60)


def programs_in(folder: Path) -> list[str]:
    """Names of the programs that run from inside this folder."""
    if not IS_WINDOWS or not folder.is_dir():
        return []
    env = child_env()
    env["BCC_DIR"] = str(folder).rstrip("\\") + "\\"
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                            "Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($env:BCC_DIR,'OrdinalIgnoreCase') } | "
                            "ForEach-Object { $_.Name }"], capture_output=True, text=True, errors="replace",
                           stdin=subprocess.DEVNULL, timeout=60, env=env, creationflags=NO_WINDOW, check=False)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("programs in %s: %s", folder, e)
        return []
    return r.stdout.split("\n")[:-1] if r.stdout.strip() else []


def close_programs_in(folder: Path) -> None:
    """End programs that run from inside this folder; Windows does not delete an exe that is running."""
    if not IS_WINDOWS or not folder.is_dir():
        return
    env_path = str(folder).rstrip("\\").replace("'", "''") + "\\"
    run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
         f"$d='{env_path}'; Get-Process | Where-Object {{ $_.Path -and $_.Path.StartsWith($d,'OrdinalIgnoreCase') }} | "
         "Stop-Process -Force -ErrorAction SilentlyContinue"], 60)


def clear_folders(c: Clean) -> list[str]:
    """Delete the folders of the list. Returns the ones Windows did not let go."""
    stuck = []
    for text in c.paths:
        path = Path(os.path.expandvars(text))
        if not path.is_dir():
            continue
        close_programs_in(path)
        for _ in range(5):
            shutil.rmtree(path, ignore_errors=True)       # does not follow links out of the folder
            if not path.exists():
                break
            time.sleep(2)
        else:
            stuck.append(str(path))
        log.info("clean: %s %s", path, "still there" if path.exists() else "deleted")
    for text in c.parents:
        try:
            Path(os.path.expandvars(text)).rmdir()        # works only on an empty folder
        except OSError:
            pass
    return stuck


def delete_software_key(name: str) -> None:
    """HKLM\\SOFTWARE\\<name> with everything below it, 64 and 32 bit."""
    if not IS_WINDOWS or not re.fullmatch(r"\w+", name):
        return
    for view in ("/reg:64", "/reg:32"):
        run(["reg.exe", "delete", f"HKLM\\SOFTWARE\\{name}", "/f", view], 30)


def forget_app(app: InstalledApp) -> None:
    """Take a dead entry (its uninstaller is gone or broken) out of the Windows Apps list."""
    if not IS_WINDOWS or not app.key or "\\" in app.key:
        return
    import winreg
    sub = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + app.key
    for hive, view in ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
                       (winreg.HKEY_CURRENT_USER, 0)):
        try:
            with winreg.OpenKey(hive, sub, 0, winreg.KEY_READ | view) as k:
                if str(winreg.QueryValueEx(k, "DisplayName")[0]).strip() != app.name:
                    continue
            winreg.DeleteKeyEx(hive, sub, view, 0)
            log.info("clean: Apps entry %s removed", app.name)
        except OSError:
            continue


def clean_driver(inf: str) -> bool:
    """True = Windows wants a restart."""
    reboot = False
    for oem in driver_published_names(inf):
        reboot |= delete_driver(oem) == 3010
    _DRIVER_CACHE["t"] = 0.0
    return reboot


def clean_morpho_usb() -> bool:
    """The Morpho USB driver that L1 RD and MorphoAgent share, with its own entry in the Apps list."""
    entries = [a for a in list_installed_apps() if re.search(MORPHO_USB_APP, a.name, re.I)]
    for app in entries:
        cmd = uninstall_command(app, Package.from_dict({"id": "morpho-usb", "name": app.name}))
        if cmd and (app.msi_product_code or os.path.exists(cmd[0])):
            run_waiting(cmd, 3 * 60)
    for svc in MORPHO_USB.services:
        delete_service(svc)
    reboot = any([clean_driver(i) for i in MORPHO_USB.infs])
    clear_folders(MORPHO_USB)
    for app in entries:
        if not app.msi_product_code:
            forget_app(app)
    return reboot


def clean_leftovers(pkg: Package) -> tuple[bool, list[str]]:
    """After the uninstall: everything of CLEAN. Returns (restart needed, folders that could not be deleted)."""
    c = CLEAN.get(pkg.id)
    if not c:
        return False, []
    reboot = False
    for svc in c.services:
        delete_service(svc)
    for inf in c.infs:
        reboot |= clean_driver(inf)
    if pkg.id == "l1rd" or (pkg.id == "morphoagent" and not any(
            re.search(r"IDEMIA.*RD|Morpho.*RD\s*Serv", a.name, re.I) for a in list_installed_apps())):
        reboot |= clean_morpho_usb()              # MorphoAgent alone must not break an L1 RD Service that works
    stuck = clear_folders(c)
    for name in c.registry:
        delete_software_key(name)
    return reboot, stuck


# The PLQ-50 printer package puts these two files into the folder of PeriServices. A new PeriServices has other ones.
PLQ50_APP = r"EPSON PLQ-50CSK"
PLQ50_FILES = ("PLQ20W32.dll", "settings.ini")
PINPAD_BIN = Path(r"C:\TCSKioskPinpad\bin")
KEPT = ROOT / "plq50-files"


def _has_plq50() -> bool:
    return any(re.search(PLQ50_APP, a.name, re.I) for a in list_installed_apps())


def keep_printer_files(pkg: Package) -> None:
    if CLEAN.get(pkg.id) is not PERISERVICES or not _has_plq50():
        return
    if all((PINPAD_BIN / f).is_file() for f in PLQ50_FILES):
        KEPT.mkdir(parents=True, exist_ok=True)
        for f in PLQ50_FILES:
            shutil.copy2(PINPAD_BIN / f, KEPT / f)


def put_back_printer_files(pkg: Package) -> None:
    if CLEAN.get(pkg.id) is not PERISERVICES or not all((KEPT / f).is_file() for f in PLQ50_FILES):
        return
    try:
        if _has_plq50() and PINPAD_BIN.is_dir():
            stop_things(pkg)
            for f in PLQ50_FILES:
                shutil.copy2(KEPT / f, PINPAD_BIN / f)
        shutil.rmtree(KEPT, ignore_errors=True)
    except OSError as e:
        log.warning("PLQ-50 files: %s", e)


def uninstall_command(app: InstalledApp, pkg: Package) -> list[str]:
    code = app.msi_product_code
    if code:
        return ["msiexec.exe", "/x", code, "/qn", "/norestart"]
    cmd = split_command(app.quiet_uninstall or app.uninstall)
    if cmd and re.match(r"unins\d{3}\.exe", ntpath.basename(cmd[0]).lower()):
        return [cmd[0]] + INNO_SILENT.split()           # Inno Setup: fully silent, no prompts
    if app.quiet_uninstall:
        return cmd
    if not cmd:
        return []
    extra = pkg.uninstall_args.strip()
    exe = ntpath.basename(cmd[0]).lower()
    if not extra:
        if re.match(r"unins\d{3}\.exe", exe):
            extra = INNO_SILENT
        elif exe in ("uninst.exe", "uninstall.exe") or "nsis" in exe:
            extra = NSIS_SILENT
    return cmd + (extra.split() if extra else [])


def install_command(installer: Path, pkg: Package, log_path: Optional[Path] = None) -> list[str]:
    kind = pkg.kind()
    args = pkg.silent_args.split()
    if kind == "msi":
        cmd = ["msiexec.exe", "/i", str(installer)]
        cmd += args or ["/qn", "/norestart"]
        if log_path:
            cmd += ["/l*v", str(log_path)]
        return cmd
    if not args:
        args = {"inno": INNO_SILENT.split(), "nsis": [NSIS_SILENT]}.get(kind, [])
    if kind == "inno" and log_path:
        args = [*args, f"/LOG={log_path}"]       # says why, when it fails
    return [str(installer)] + args


def extract_zip(archive: Path, dest: Path) -> Path:
    """Extract a package zip, refusing entries that would land outside dest."""
    import zipfile

    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    root = dest.resolve()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            target = (dest / info.filename).resolve()
            if root not in target.parents and target != root:
                raise RuntimeError(f"unsafe path in zip: {info.filename}")
        z.extractall(dest)
    return dest


PS_HOST_FAILED = (-65536, 4294901760)            # 0xFFFF0000: powershell.exe could not start its host


def run(cmd: list[str], timeout: int, cwd: Optional[Path] = None, output: Optional[Path] = None) -> int:
    """Run a program hidden. stdin is an empty pipe (powershell.exe fails with 0xFFFF0000 when it gets
    no usable stdin from a windowless parent); stdout/stderr go to `output` when given."""
    cmd = list(cmd)
    if cmd and Path(cmd[0]).name.lower() in ("powershell.exe", "powershell"):
        extra = [a for a in ("-NonInteractive", "-InputFormat", "None") if a not in cmd]
        cmd = cmd[:1] + extra + cmd[1:]
    log.info("run: %s", subprocess.list2cmdline(cmd))
    out = None
    try:
        if output:
            output.parent.mkdir(parents=True, exist_ok=True)
            out = open(output, "ab")
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out or subprocess.DEVNULL,
                             stderr=subprocess.STDOUT if out else subprocess.DEVNULL, cwd=cwd,
                             creationflags=NO_WINDOW, env=child_env())
        try:
            p.wait(timeout)
        except subprocess.TimeoutExpired:
            log.error("timed out after %ss", timeout)
            if IS_WINDOWS:                       # with what it started: a setup's second half would go on alone
                subprocess.run(["taskkill.exe", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=30,
                               creationflags=NO_WINDOW, check=False)
            p.kill()
            return -1
        log.info("exit %s", p.returncode)
        return p.returncode
    finally:
        if out:
            out.close()


MSI_BUSY = 1618                                   # another Windows Installer run is in progress
MSI_BUSY_WAIT = 10 * 60


def run_waiting(cmd: list[str], timeout: int, report: Callable[[str], None] = lambda s: None,
                cwd: Optional[Path] = None, output: Optional[Path] = None) -> int:
    """run(), but when Windows Installer is busy with something else (1618), wait and try again
    for up to 10 minutes instead of failing the package."""
    kw = {k: v for k, v in (("cwd", cwd), ("output", output)) if v is not None}
    rc = run(cmd, timeout, **kw)
    end = time.monotonic() + MSI_BUSY_WAIT
    while rc == MSI_BUSY and time.monotonic() < end:
        log.info("Windows Installer is busy (1618), waiting")
        report("Waiting for another installation to finish")
        time.sleep(30)
        rc = run(cmd, timeout, **kw)
    return rc


def _bundled_machine_config() -> Path:
    """Clean machine.config.default (.NET 4.8, from a fresh Windows image) shipped inside the exe."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "netfx_machine.config"


def _good_config(p: Path) -> bool:
    try:
        if p.stat().st_size < 20000:      # newer WinSxS folders hold only a small delta file
            return False
        with open(p, "rb") as f:
            return f.read(64).lstrip(b"\xef\xbb\xbf").startswith(b"<?xml")
    except OSError:
        return False


def _netfx_config_dirs() -> list[tuple[Path, str]]:
    win = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    return [(win / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "Config", "amd64"),
            (win / "Microsoft.NET" / "Framework" / "v4.0.30319" / "Config", "x86")]


def _winsxs_machine_config(arch: str) -> Optional[Path]:
    """Find the full Windows-shipped machine.config.default in the component store."""
    sxs = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "WinSxS"
    found = []
    try:
        for d in os.scandir(sxs):
            n = d.name.lower()
            if not (n.startswith(arch + "_netfx4-machine_config_") and d.is_dir()):
                continue
            for f in ("machine.config.default", "machine.config"):
                p = Path(d.path) / f
                if _good_config(p):
                    found.append(p)
    except OSError as e:
        log.warning("WinSxS scan: %s", e)
    return found[0] if found else None


def repair_dotnet_config() -> list[str]:
    """PowerShell 5.1 cannot start ("type initializer for System.Net.ServicePointManager",
    exit 0xFFFF0000) when .NET's machine.config is missing. Put it back from
    machine.config.default, the other Framework folder, or the Windows component store."""
    fixed = []
    if not IS_WINDOWS:
        return fixed
    dirs = _netfx_config_dirs()
    for cfg_dir, arch in dirs:
        target = cfg_dir / "machine.config"
        if not cfg_dir.is_dir() or target.is_file():
            continue
        sources = [cfg_dir / "machine.config.default"]
        sources += [d / "machine.config" for d, _ in dirs if d != cfg_dir]
        sxs = _winsxs_machine_config(arch)
        if sxs:
            sources.append(sxs)
        sources.append(_bundled_machine_config())
        try:
            for src in sources:
                if _good_config(src):
                    shutil.copy2(src, target)
                    if not (cfg_dir / "machine.config.default").exists():
                        shutil.copy2(src, cfg_dir / "machine.config.default")
                    log.warning("restored %s from %s", target, src)
                    break
            else:
                log.error("no good machine.config source for %s", target)
                continue
            fixed.append(str(target))
        except OSError as e:
            log.error("cannot restore %s: %s", target, e)
    return fixed


def stop_things(pkg: Package) -> None:
    for svc in pkg.stop_services:
        run(["sc.exe", "stop", svc], 60)
    for proc in pkg.kill_processes:
        run(["taskkill.exe", "/F", "/T", "/IM", proc], 30)
    if pkg.stop_services or pkg.kill_processes:
        time.sleep(3)


def service_exists(name: str) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        q = subprocess.run(["sc.exe", "query", name], capture_output=True, text=True, timeout=15,
                           creationflags=NO_WINDOW, check=False)
        return q.returncode != 1060          # 1060 = service does not exist
    except Exception:  # noqa: BLE001
        return False


def start_things(pkg: Package) -> None:
    for svc in pkg.start_services:
        run(["sc.exe", "config", svc, "start=", "auto"], 30)
        run(["sc.exe", "start", svc], 60)


# ---------------------------------------------------------------------------
# Update one package
# ---------------------------------------------------------------------------

@dataclass
class Result:
    ok: bool
    message: str
    reboot: bool = False
    code: int | None = None                  # exit code or Windows error of what failed, for installhelp.py


REMOVED_NOT_INSTALLED = "The old one was removed, but the new one did not install. Restart the PC and press Install."


def update_package(pkg: Package, report: Callable[[str], None] = lambda s: None,
                   progress: Callable[[int, int], None] = lambda a, b: None,
                   require_hash: bool = True, reinstall: bool = False,
                   changing: Callable[[], None] = lambda: None) -> Result:
    """Download, verify, uninstall old, install new, verify.  Never raises.
    reinstall: also when it is up to date, and everything the old one leaves behind (CLEAN) goes too. Nothing is
    removed before the new file is on the PC and verified.
    changing: called when the file is there and the first change to the PC comes next (repair.py)."""
    removed = False
    try:
        report("Checking installed version")
        before = package_status(pkg)
        if not before.needs_action and not reinstall:
            return Result(True, f"Already {before.state.lower()} ({before.installed})")

        if reinstall and (not pkg.url or (pkg.kind() == "zip" and not pkg.install_cmd)):
            return Result(False, "There is no file to install now, so nothing was removed.")
        report("Downloading")
        try:
            installer = download(pkg, progress, require_hash=require_hash)
        except Exception as e:  # noqa: BLE001
            if not reinstall:
                raise
            log.warning("reinstall %s: %s", pkg.id, e)
            return Result(False, "The new file could not be downloaded, so nothing was removed. Check the internet "
                                 "and try again.")

        changing()
        report("Stopping related services")
        stop_things(pkg)
        keep_printer_files(pkg)

        reboot = False
        if (pkg.uninstall_first or reinstall) and before.entries:
            for app in before.entries:
                report(f"Removing old version {app.version or ''}".strip())
                if reinstall and pkg.id in CLEAN and not app.msi_product_code:
                    # A damaged uninstaller is a usual reason to reinstall: its folder and entry are removed by hand.
                    removed = True
                    try:
                        rc = remove_app(app, pkg)
                        gone = rc in OK_EXIT_CODES and wait_until_removed(pkg, app, 120)
                    except OSError as e:
                        log.warning("uninstaller of %s: %s", app.name, e)
                        rc, gone = -2, False
                    reboot |= rc in REBOOT_EXIT_CODES
                    if not gone:
                        clear_folders(CLEAN[pkg.id])
                        forget_app(app)
                    continue
                rc = remove_app(app, pkg)
                if rc == -2:
                    log.warning("no uninstall command for %s", app.name)
                    continue
                if rc == 1605:          # MSI: product already gone
                    continue
                if rc not in OK_EXIT_CODES:
                    return Result(False, f"Old version uninstall failed (code {rc})", code=rc)
                reboot |= rc in REBOOT_EXIT_CODES
                if IS_WINDOWS and not wait_until_removed(pkg, app):
                    return Result(False, "Old version is still installed after uninstall")
                removed = True
            time.sleep(2)

        if reinstall:
            report("Removing old files and services")
            removed = removed or bool(before.installed)
            restart, stuck = clean_leftovers(pkg)
            reboot |= restart or bool(stuck)

        if pkg.delete_services or pkg.remove_paths:
            report("Removing old files and services")
            err = remove_leftovers(pkg)
            if err:
                return Result(False, err)

        report("Installing new version")
        LOGS.mkdir(parents=True, exist_ok=True)
        if pkg.kind() == "zip":
            if not pkg.install_cmd:
                return Result(False, "Manifest has no install_cmd for this zip package", reboot)
            folder = extract_zip(installer, DOWNLOADS / f"{pkg.id}-{pkg.version}")
            out_log = LOGS / f"{pkg.id}-install.log"
            if any("powershell" in a.lower() for a in pkg.install_cmd[:1]):
                repair_dotnet_config()
            rc = run_waiting(list(pkg.install_cmd), INSTALL_TIMEOUT, report, cwd=folder, output=out_log)
            if rc in PS_HOST_FAILED:                 # give it a real console via cmd.exe and try once more
                if repair_dotnet_config():
                    rc = run(list(pkg.install_cmd), INSTALL_TIMEOUT, cwd=folder, output=out_log)
                else:
                    rc = run(["cmd.exe", "/c", *pkg.install_cmd], INSTALL_TIMEOUT, cwd=folder, output=out_log)
        else:
            if pkg.kind() == "msi" and pkg.strip_selfreg:
                fixed = installer.with_name(installer.stem + "-fixed.msi")
                try:
                    shutil.copy2(installer, fixed)
                    if msi_strip_selfreg(fixed):
                        installer = fixed
                except OSError as e:
                    log.warning("copy %s: %s", installer, e)
            rc = run_waiting(install_command(installer, pkg, LOGS / f"{pkg.id}-install.log"), INSTALL_TIMEOUT, report)
            if rc == 1603 and pkg.kind() == "msi":
                # Some older installers only work with their progress window shown: retry once.
                report("Retrying installation")
                time.sleep(10)
                cmd = ["msiexec.exe", "/i", str(installer), "/passive", "/norestart",
                       "/l*v", str(LOGS / f"{pkg.id}-install-retry.log")]
                rc = run(cmd, INSTALL_TIMEOUT)
        if rc not in OK_EXIT_CODES:
            hint = " (installer did not finish in time; is silent_args set?)" if rc == -1 else ""
            if rc == 1603 and pkg.kind() == "msi":
                hint = f". Log: {LOGS / (pkg.id + '-install.log')}"
            if pkg.kind() == "zip":
                hint = f". Log: {LOGS / (pkg.id + '-install.log')}"
            if reinstall and removed:
                return Result(False, REMOVED_NOT_INSTALLED, reboot, rc)
            return Result(False, f"Installer returned code {rc}{hint}", reboot, rc)
        reboot |= rc in REBOOT_EXIT_CODES

        put_back_printer_files(pkg)
        if pkg.id == "l1rd":
            import morphocert                                # it needs this module, so not at the top
            morphocert.after_install()
        start_things(pkg)

        report("Verifying")
        _DRIVER_CACHE["t"] = 0.0
        entries = find_installed(pkg, list_installed_apps())
        reg_version = file_version(pkg.detect_file) if pkg.detect_file else ""
        if not reg_version and pkg.detect_driver_inf:
            reg_version = driver_version(pkg.detect_driver_inf)
        reg_version = reg_version or (entries[0].version if entries else "")
        if not entries and not reg_version and (
                (pkg.detect_registry and registry_key_exists(pkg.detect_registry)) or paths_exist(pkg.detect_paths)):
            _save_state(pkg.id, pkg.version)
            return Result(True, "Installed", reboot)
        if entries and not reg_version:
            _save_state(pkg.id, pkg.version)
            return Result(True, "Installed (installer does not report a version)", reboot)
        if reg_version and compare_versions(reg_version, pkg.version) >= 0:
            _save_state(pkg.id, pkg.version)
            return Result(True, f"Installed {reg_version}", reboot)
        if reg_version:
            return Result(False, f"Installed, but Windows reports {reg_version} while the server says "
                                 f"{pkg.version}. Fix 'version' or 'match' in the manifest.", reboot)
        return Result(False, "Installer finished but the software was not found in the Apps list "
                             "(check 'match' in the manifest)", reboot)
    except Exception as e:  # noqa: BLE001
        log.exception("update %s failed", pkg.id)
        return Result(False, REMOVED_NOT_INSTALLED if reinstall and removed else str(e), code=getattr(e, "winerror", None))


# ---------------------------------------------------------------------------
# Self-update of BC Cloud.exe
# ---------------------------------------------------------------------------

def display_version(app: dict | None) -> str:
    """Version name of a BC Cloud in the update list, as agents see it."""
    app = app or {}
    return app.get("display") or app.get("version", "-")


def app_update_available(m: Manifest) -> bool:
    v = (m.app or {}).get("version", "")
    return bool(v) and bool((m.app or {}).get("url")) and compare_versions(APP_VERSION, v) < 0


def _app_pkg(a: dict) -> Package:
    return Package(id="bc-cloud", name=APP_NAME, version=a["version"], url=a["url"], sha256=a.get("sha256", ""))


def _download_app(m: Manifest) -> tuple[Optional[dict], Optional[Path]]:
    """Download the newest BC Cloud.exe. The update list held in memory can be hours old while a newer
    build was released, so read the list again first, and once more if the file does not match it.
    The SHA-256 check itself always stays."""
    a = m.app
    last: Exception | None = None
    for attempt in range(2):
        fresh = load_manifest()
        apply_app_test(fresh, _tester)
        if fresh.source == "online" and fresh.app.get("version"):
            a = fresh.app
            if compare_versions(APP_VERSION, a["version"]) >= 0:
                return None, None                  # a newer list says this BC Cloud is current
        try:
            return a, download(_app_pkg(a))
        except RuntimeError as e:
            last = e
            log.warning("self-update download (try %d) failed: %s", attempt + 1, e)
            if "SHA-256" not in str(e):
                break
            time.sleep(20)                         # a release that is just being published: wait and read again
    raise RuntimeError(str(last))


def _remove(p: Path) -> None:
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass


def _replace_retry(src: Path, dst: Path) -> None:
    """os.replace, tried for 10 seconds: an antivirus may still be reading a file that was just written."""
    for n in range(20):
        try:
            os.replace(src, dst)
            return
        except OSError:
            if n == 19:
                raise
            time.sleep(0.5)


def _other_pids(exe_name: str) -> set[int]:
    """Running programs with this exe name, without this BC Cloud (a onefile exe is two processes: its starter and itself)."""
    try:
        r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe_name}", "/FO", "CSV", "/NH"], capture_output=True,
                           text=True, errors="replace", timeout=20, creationflags=NO_WINDOW, check=False)
    except (OSError, subprocess.SubprocessError):
        return set()
    return {int(x) for x in re.findall(r'^"[^"]*","(\d+)"', r.stdout or "", re.M)} - {os.getpid(), os.getppid()}


def wait_for_other_starts(exe_name: str, limit: float = 30) -> bool:
    """A BC Cloud that is starting (the 10-minute check, a click on the icon) reads its own exe for a few seconds. If the
    exe is swapped in that time it reads the new file as if it were the old one and stops with an error box. Such a start
    ends by itself, because this BC Cloud is running: wait for it. False if something was still there after the limit."""
    begin = time.time()
    end = begin + limit
    while _other_pids(exe_name):
        if time.time() > end:
            log.warning("self-update: another BC Cloud is still running; going on")
            return False
        time.sleep(0.5)
    if time.time() - begin > 0.5:
        log.info("self-update: waited %.1f s for another BC Cloud that was starting", time.time() - begin)
    return True


def clean_run_dir() -> None:
    """Delete unpacked copies left in RUN_DIR by a BC Cloud that was ended by force or by a power cut. A copy in use keeps
    its python dll locked, so try that file first and leave the whole folder alone if it cannot be deleted."""
    if IS_WINDOWS and RUN_DIR.is_dir():            # only Windows and administrators may put files here (BC Cloud runs as one)
        installguard._icacls(str(RUN_DIR), "/inheritance:r", "/grant:r", f"{installguard.SYSTEM}:(OI)(CI)F",
                             f"{installguard.ADMINS}:(OI)(CI)F", "/Q")
    own = Path(getattr(sys, "_MEIPASS", RUN_DIR)).name
    for d in RUN_DIR.glob("_MEI*"):
        try:
            if d.name == own or time.time() - d.stat().st_mtime < 10 * 60:       # this one, or one that is just starting
                continue
            for dll in d.glob("python3*.dll"):
                dll.unlink()
        except OSError:
            continue
        shutil.rmtree(d, ignore_errors=True)


def self_update(m: Manifest, report: Callable[[str], None] = lambda s: None,
                relaunch_args: str = "") -> Result:
    """Download the new BC Cloud.exe and swap it in. Windows lets a running exe be renamed, so the
    running copy is moved aside to 'BC Cloud.old', the new one is put in its place and started.
    The caller then closes this window."""
    if not getattr(sys, "frozen", False):
        return Result(False, "Self-update only works in the built .exe")
    report("Downloading new BC Cloud")
    a, new_exe = _download_app(m)
    if a is None:
        return Result(False, "")                   # nothing to do: already the newest
    cur = Path(sys.executable)
    old = cur.with_name(cur.stem + ".old")
    report("Installing new BC Cloud")
    ready = cur.with_name(cur.stem + ".update")
    with installguard.unlocked(cur.parent):
        try:
            if old.exists():
                old.unlink()
        except OSError:
            old = cur.with_name(f"{cur.stem}.{int(time.time())}.old")
        try:
            shutil.copy2(new_exe, ready)               # the slow part, while the old exe is still in its place
        except OSError as e:
            log.warning("self-update: copy failed: %s", e)
            _remove(ready)
            return Result(False, f"Could not copy the new BC Cloud ({e})")
        wait_for_other_starts(cur.name)
        try:
            os.replace(cur, old)                       # works while this exe is running
        except OSError as e:
            log.warning("self-update: cannot move %s aside: %s", cur, e)
            _remove(ready)
            return Result(False, f"Could not replace {cur} ({e}). Close every BC Cloud window and try again.")
        try:
            _replace_retry(ready, cur)
        except OSError as e:
            log.warning("self-update: cannot put the new one in place: %s", e)
            try:
                _replace_retry(old, cur)               # put the old one back
            except OSError as e2:
                log.warning("self-update: cannot put the old one back: %s", e2)
            _remove(ready)
            return Result(False, f"Could not copy the new BC Cloud ({e})")
    log.info("self-update: %s -> %s, starting it", a["version"], cur)
    begin = time.time()
    try:
        subprocess.Popen([str(cur), *relaunch_args.split(), "--after-update"], close_fds=True, env=child_env(),
                         cwd=str(cur.parent))
    except OSError as e:                               # the guard below puts the old one back
        log.warning("self-update: start failed: %s", e)
    try:                                               # the old copy stays a few minutes and watches the new one
        subprocess.Popen([str(old), GUARD_ARG, str(cur), a["version"], f"{begin:.0f}"], close_fds=True, env=child_env(),
                         cwd=str(cur.parent))
    except OSError as e:
        log.warning("self-update: guard not started: %s", e)
    return Result(True, "Restarting into the new version")


GUARD_ARG = "--guard-update"
UPDATE_FAILED = ROOT / "update-failed.json"


def _pids_of(exe_name: str) -> Optional[set[int]]:
    """Running programs with this exe name. None = Windows gave no answer."""
    try:
        r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe_name}", "/FO", "CSV", "/NH"], capture_output=True,
                           text=True, errors="replace", timeout=20, creationflags=NO_WINDOW, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return None if r.returncode else {int(x) for x in re.findall(r'^"[^"]*","(\d+)"', r.stdout or "", re.M)}


def watch_new_exe(cur: Path, begin: float, alive_file: Path, limit: float = 300, pids=_pids_of, clock=time.time,
                  sleep=time.sleep) -> str:
    """After an update: does the new BC Cloud really work? "" = its window runs (it marks itself alive once when it starts
    and again when the window is there). Else why not: the file is gone (an antivirus), it ended, or it never got ready."""
    marks: set[str] = set()
    gone = ended = 0
    end = clock() + limit
    while clock() < end:
        try:
            mark = alive_file.read_text()
            if float(mark.split()[0]) >= begin:
                marks.add(mark)
        except (OSError, ValueError, IndexError):
            pass
        if len(marks) >= 2:
            return ""
        gone = 0 if cur.exists() else gone + 1
        running = pids(cur.name)
        ended = ended + 1 if running is not None and not running else 0
        if gone >= 3:
            return "the new file was removed"
        if ended >= 3:
            return "the new BC Cloud did not stay open"
        sleep(3)
    return "the new BC Cloud did not get ready"


def guard_update(args: list[str], alive_file: Path) -> bool:
    """Runs in the old copy ('BC Cloud.old') after an update. True = the old BC Cloud had to be put back."""
    cur, version, begin = Path(args[0]), args[1], float(args[2])
    me = Path(sys.executable)
    why = watch_new_exe(cur, begin, alive_file)
    if not why:
        log.info("self-update: %s works", version)
        return False
    log.warning("self-update: %s: %s. Putting the old BC Cloud back", version, why)
    for pid in _pids_of(cur.name) or ():
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=30, creationflags=NO_WINDOW,
                       check=False)
    try:
        UPDATE_FAILED.write_text(json.dumps({"version": version, "why": why}), "utf-8")
    except OSError:
        pass
    with installguard.unlocked(cur.parent):
        try:
            _replace_retry(me, cur)                    # works while this copy is running
        except OSError as e:
            log.warning("self-update: cannot put the old one back: %s", e)
            return False
    try:
        subprocess.Popen([str(cur), "--tray", "--after-update"], close_fds=True, env=child_env(), cwd=str(cur.parent))
    except OSError as e:
        log.warning("self-update: the old one does not start: %s", e)
    return True


def take_failed_update() -> dict:
    """What the guard wrote, once: BC Cloud tells it to the Admin page."""
    try:
        d = json.loads(UPDATE_FAILED.read_text("utf-8"))
        UPDATE_FAILED.unlink()
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def cleanup_after_update() -> None:
    """Delete the 'BC Cloud*.old' copies left by self_update (they are free once the old one exited)."""
    if not getattr(sys, "frozen", False):
        return
    cur = Path(sys.executable)
    for _ in range(30):                                # the old copy runs a few minutes more, as the guard of the update
        left = list(cur.parent.glob(cur.stem + "*.old"))
        if not left:
            return
        with installguard.unlocked(cur.parent):
            for f in left:
                _remove(f)
        time.sleep(15)


def wait_until_removed(pkg: Package, app: InstalledApp, timeout: int = 300) -> bool:
    """Inno / NSIS uninstallers copy themselves to TEMP and return at once, so the
    old version is still being removed when they exit. Wait until it is really gone."""
    end = time.time() + timeout
    while time.time() < end:
        if not any(a.key == app.key for a in find_installed(pkg, list_installed_apps())):
            return True
        time.sleep(2)
    return False


def uninstall_scripted(pkg: Package) -> Result:
    """Packages our own script installed (e.g. a printer + its drivers): run the manifest's removal
    PowerShell, then delete the listed driver packages from the Windows driver store."""
    out_log = LOGS / f"{pkg.id}-uninstall.log"
    repair_dotnet_config()
    rc = run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", pkg.uninstall_ps],
             UNINSTALL_TIMEOUT, output=out_log)
    if rc != 0:
        return Result(False, f"Uninstall returned code {rc}. Log: {out_log}")
    reboot = False
    for inf in pkg.uninstall_infs:
        for oem in driver_published_names(inf):
            r = run(["pnputil.exe", "/delete-driver", oem, "/uninstall", "/force"], UNINSTALL_TIMEOUT, output=out_log)
            reboot |= r == 3010
            if r not in (0, 3010):
                log.warning("pnputil delete %s (%s) -> %s", oem, inf, r)
    _DRIVER_CACHE["t"] = 0.0
    if package_status(pkg).installed:
        return Result(False, f"{pkg.name} is still installed after uninstall. Log: {out_log}", reboot)
    _save_state(pkg.id, "")
    return Result(True, "Uninstalled", reboot)


def uninstall_package(pkg: Package) -> Result:
    """Silently remove every installed copy of a package."""
    try:
        if pkg.uninstall_ps:
            stop_things(pkg)
            return uninstall_scripted(pkg)
        entries = find_installed(pkg, list_installed_apps())
        if not entries and pkg.detect_driver_inf:
            stop_things(pkg)
            return uninstall_driver(pkg)
        if not entries:
            return Result(True, "Not installed")
        stop_things(pkg)
        reboot = False
        for app in entries:
            rc = remove_app(app, pkg)
            if rc == -2:
                return Result(False, f"No uninstall command for {app.name}")
            if rc not in OK_EXIT_CODES | {1605, 1614}:
                return Result(False, f"Uninstall returned code {rc}. Log: {LOGS / (pkg.id + '-uninstall.log')}", reboot)
            reboot |= rc in REBOOT_EXIT_CODES
            if IS_WINDOWS and not wait_until_removed(pkg, app):
                return Result(False, f"{app.name} is still installed after uninstall", reboot)
        remove_leftovers(pkg)
        _DRIVER_CACHE["t"] = 0.0
        return Result(True, "Uninstalled", reboot)
    except Exception as e:  # noqa: BLE001
        log.exception("uninstall %s failed", pkg.id)
        return Result(False, str(e))
