"""Makes the ✓ of iWinNAC come by itself on the login page of PNB and IDBI.

The login page asks https://localhost:12030/service/GetAppVersion. It shows ✓ only when the browser trusts that address,
the service runs and the page may ask this PC at all. iWinNAC's own setup leaves the first and the last to the CSP
("Advanced", "Proceed", "Allow"). BC Cloud does them:

- a certificate for "localhost" that is made on this PC: not a CA, only for a web server, its key cannot be exported.
  Windows trusts just that one. The localhost.pfx of the iWinNAC setup is never trusted: every PC has the same one,
  with its key, so anybody could use it.
- Chrome and Edge let the login site of this bank, and no other site, ask programs of this PC without a question.
- svcwatch.py starts the service again when it is stopped.

When iWinNAC is removed, everything of this file is taken back.
"""
from __future__ import annotations

import json
import os
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import svcwatch
import updater as up

IS_WINDOWS = os.name == "nt"
PORT = 12030
SERVICE = "Integra WinNAC"
SITES = {"pnb": "https://bcportal.pnbfikiosk.pnb.bank.in", "idbi": "https://kbs.idbi.bank.in"}
FRIENDLY = "BC Cloud iWinNAC localhost"
APPID = "{00000000-0000-0000-1111-AABBCCDDEEFF}"                 # the same as in iWinNAC's own Run.bat
STATE = up.ROOT / "iwinnac.json"                                 # what BC Cloud set on this PC, to take it back later
LOOK_EVERY_S = 30
RETRY_AFTER_S = (60, 10 * 60, 60 * 60)
# older browsers know the first name, newer ones also the second
POLICIES = tuple(rf"SOFTWARE\Policies\{b}\{p}" for b in (r"Google\Chrome", r"Microsoft\Edge")
                 for p in ("LocalNetworkAccessAllowedForUrls", "LoopbackNetworkAllowedForUrls"))

INF = f"""[Version]
Signature="$Windows NT$"
[NewRequest]
Subject="CN=localhost"
FriendlyName="{FRIENDLY}"
KeyLength=2048
KeySpec=AT_KEYEXCHANGE
KeyUsage=0xA0
HashAlgorithm=sha256
ProviderName="Microsoft RSA SChannel Cryptographic Provider"
ProviderType=12
MachineKeySet=TRUE
Exportable=FALSE
SMIME=FALSE
RequestType=Cert
ValidityPeriod=Years
ValidityPeriodUnits=5
[Extensions]
2.5.29.17="{{text}}dns=localhost"
2.5.29.19="{{text}}ca=0"
2.5.29.37="{{text}}1.3.6.1.5.5.7.3.1"
Critical=2.5.29.19
"""

_STORES = """$ErrorActionPreference='Stop'
function Store($n) { $s=New-Object Security.Cryptography.X509Certificates.X509Store($n,'LocalMachine'); $s.Open('ReadWrite'); $s }
function Drop($n,$t) { $s=Store $n; foreach ($c in @($s.Certificates)) { if ($c.Thumbprint -eq $t) { $s.Remove($c) } }; $s.Close() }
"""
# argument: folder with cert.inf, the thumbprint of the certificate made before (or none). Prints the thumbprint in use.
SET_PS = _STORES + f"""$d=$args[0]; $old=$args[1]; $t=''
$my=Store 'My'
foreach ($c in @($my.Certificates)) {{ if ($c.Thumbprint -eq $old -and $c.HasPrivateKey -and $c.NotAfter -gt (Get-Date).AddDays(30)) {{ $t=$old; $use=$c }} }}
if (-not $t) {{
  & certreq.exe -new -machine -q "$d\\cert.inf" "$d\\cert.cer" | Out-Null
  if ($LASTEXITCODE -ne 0) {{ "certreq $LASTEXITCODE"; exit 3 }}
  $use=New-Object Security.Cryptography.X509Certificates.X509Certificate2("$d\\cert.cer"); $t=$use.Thumbprint
  if ($old -ne 'none') {{ Drop 'Root' $old; Drop 'My' $old }}
}}
$my.Close()
$pub=New-Object Security.Cryptography.X509Certificates.X509Certificate2(,$use.RawData)
$r=Store 'Root'; $r.Add($pub); $r.Close()
foreach ($a in '0.0.0.0:{PORT}','[::]:{PORT}') {{
  & netsh.exe http delete sslcert ipport=$a | Out-Null
  & netsh.exe http add sslcert ipport=$a certhash=$t 'appid={APPID}' certstorename=MY | Out-Null
  if ($LASTEXITCODE -ne 0 -and $a[0] -eq '0') {{ "netsh $LASTEXITCODE"; exit 4 }}
}}
"THUMB $t"
"""
# argument: the thumbprint. Only what still belongs to BC Cloud is removed.
CLEAR_PS = _STORES + f"""$t=$args[0]
foreach ($a in '0.0.0.0:{PORT}','[::]:{PORT}') {{
  if ((& netsh.exe http show sslcert ipport=$a | Out-String) -match $t) {{ & netsh.exe http delete sslcert ipport=$a | Out-Null }}
}}
Drop 'Root' $t; Drop 'My' $t
"DONE"
"""


def program() -> Path:
    base = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles") or r"C:\Program Files (x86)"
    return Path(base) / "Integra" / "iWinNAC" / "iKCS.exe"


def load() -> dict:
    try:
        d = json.loads(STATE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(d: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d), encoding="utf-8")


def answers() -> str:
    """"ok" = trusted, "untrusted" = this PC answers with a certificate the browser refuses, "silent" = nothing answers."""
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=5) as s:
            with ssl.create_default_context().wrap_socket(s, server_hostname="localhost"):
                return "ok"
    except ssl.SSLError:
        return "untrusted"
    except ConnectionResetError:                 # the port has no certificate at all
        return "untrusted"
    except OSError:
        return "silent"


def _ps(script: str, *args: str) -> str:
    with tempfile.TemporaryDirectory(dir=up.RUN_DIR if up.RUN_DIR.is_dir() else None) as d:   # only administrators write there
        Path(d, "cert.inf").write_text(INF, encoding="ascii")
        f = Path(d, "run.ps1")
        f.write_text(script, encoding="utf-8-sig")
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(f),
                            *(a.replace("{dir}", d) for a in args)], capture_output=True, text=True, errors="replace",
                           timeout=120, creationflags=up.NO_WINDOW, env=up.child_env(), check=False)
    return (r.stdout + r.stderr).strip()


def set_certificate() -> None:
    d = load()
    out = _ps(SET_PS, "{dir}", d.get("thumb") or "none")
    t = next((x.split()[1] for x in out.splitlines() if x.startswith("THUMB ")), "")
    if not t:
        raise RuntimeError(f"the certificate was not set: {out[-300:]}")
    save({**load(), "thumb": t})
    up.log.info("iWinNAC: this PC's own localhost certificate is set for port %d", PORT)


# ---------------------------------------------------------------------- Chrome and Edge
def allow_site(url: str, reg=None) -> bool:
    """Let this one site ask programs of this PC. True if something was added."""
    reg = reg or _winreg()
    ours, added = load().get("policies") or [], False
    for path in POLICIES:
        with reg.CreateKeyEx(reg.HKEY_LOCAL_MACHINE, path, 0, reg.KEY_READ | reg.KEY_WRITE | reg.KEY_WOW64_64KEY) as k:
            have = _values(reg, k)
            if url in have.values():
                continue
            n = next(str(i) for i in range(1, 1000) if str(i) not in have)
            reg.SetValueEx(k, n, 0, reg.REG_SZ, url)
            ours, added = [*ours, [path, url]], True
    if added:
        save({**load(), "policies": ours})
        up.log.info("iWinNAC: Chrome and Edge let %s ask this PC", url)
    return added


def forget_sites(entries, reg=None) -> None:
    reg = reg or _winreg()
    for path, url in entries:
        try:
            with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, path, 0, reg.KEY_READ | reg.KEY_WRITE | reg.KEY_WOW64_64KEY) as k:
                for n, v in _values(reg, k).items():
                    if v == url:
                        reg.DeleteValue(k, n)
        except OSError:
            continue


def _winreg():
    import winreg
    return winreg


def _values(reg, k) -> dict:
    out, i = {}, 0
    while True:
        try:
            n, v, _ = reg.EnumValue(k, i)
        except OSError:
            return out
        out[n] = v
        i += 1


# ----------------------------------------------------------------------
def remove() -> None:
    """iWinNAC is not on this PC any more: take back what BC Cloud set for it."""
    d = load()
    if d.get("policies"):
        forget_sites(d["policies"])
        d.pop("policies")
        save(d)
    if d.get("thumb") and "DONE" not in _ps(CLEAR_PS, d["thumb"]):
        raise RuntimeError("the certificate could not be removed")
    STATE.unlink(missing_ok=True)
    up.log.info("iWinNAC was removed: its certificate and browser setting are gone too")


class Keeper:
    def __init__(self, bank, free, clock=time.monotonic) -> None:
        self.bank, self.free, self.clock = bank, free, clock      # () -> bank id; () -> True when nothing is being installed
        self.fails, self.next = 0, 0.0

    def tick(self) -> None:
        if not self.free() or self.clock() < self.next:
            return
        if not program().exists():
            if STATE.exists():
                self._result(self._try(remove))
            return
        site = SITES.get(self.bank())
        if not site:
            return
        ok = self._try(lambda: allow_site(site))
        if answers() == "untrusted":
            ok = self._try(set_certificate) and ok
            if answers() == "untrusted":
                up.log.warning("iWinNAC: port %d still answers with a certificate Windows does not trust", PORT)
                ok = False
        self._result(ok)

    def _try(self, fn) -> bool:
        try:
            fn()
            return True
        except Exception as e:  # noqa: BLE001 - must never stop looking
            up.log.warning("iWinNAC: %s", e)
            return False

    def _result(self, ok: bool) -> None:
        if ok:
            self.fails, self.next = 0, 0.0
        else:
            self.next = self.clock() + RETRY_AFTER_S[min(self.fails, len(RETRY_AFTER_S) - 1)]
            self.fails += 1

    def run(self) -> None:
        while True:
            self.tick()
            time.sleep(LOOK_EVERY_S)


def start(app) -> None:
    """Called once by the BC Cloud window (also when it only runs as the icon by the clock)."""
    if not IS_WINDOWS:
        return
    win = svcwatch.Windows()

    def bank():
        m, s = app.manifest, app.session
        return up.bank_id(m, s.bank) if m and s else ""

    keeper = Keeper(bank, lambda: not app.busy and not win.msi_running())
    threading.Thread(target=keeper.run, daemon=True, name="iwinnac").start()
