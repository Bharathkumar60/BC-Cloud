"""Windows CI: does the ✓ of iWinNAC come on the login page of the bank, in Chrome and Edge, without a click?
test_iwinnac_tick.py <package id>. The bank's page itself is not opened: a page with the bank's address, served by this PC
and shown to the browser as a public site, asks the same question in the same way (synchronous GET of GetAppVersion)."""
import http.server, json, logging, os, re, ssl, subprocess, sys, tempfile, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import iwinnac, svcwatch, updater as up

up.log.addHandler(logging.StreamHandler(sys.stdout)); up.log.setLevel(logging.INFO)
PID = sys.argv[1]; BANK = PID.split("-")[0]; HOST = iwinnac.SITES[BANK].split("//")[1]
raw = json.load(open("config/manifest-v2.json", encoding="utf-8"))
pkg = up.Package.from_dict(next(p for p in raw["packages"] if p["id"] == PID))
bad = []


def check(what, ok, more=""):
    print("RESULT", "PASS" if ok else "FAIL", "|", what, "|", more, flush=True)
    if not ok:
        bad.append(what)


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


# the pretended bank site, with a certificate this test PC trusts
tmp = Path(tempfile.mkdtemp()); os.environ.pop("PSModulePath", None)
print(ps(f"$c=New-SelfSignedCertificate -DnsName {HOST} -CertStoreLocation Cert:\\LocalMachine\\My -KeyExportPolicy Exportable; "
         f"$p=ConvertTo-SecureString x -AsPlainText -Force; Export-PfxCertificate -Cert $c -FilePath {tmp}\\s.pfx -Password $p | Out-Null; "
         f"Export-Certificate -Cert $c -FilePath {tmp}\\s.cer | Out-Null; Import-Certificate -FilePath {tmp}\\s.cer -CertStoreLocation Cert:\\LocalMachine\\Root | Out-Null"))
ossl = next(p for p in (r"C:\Program Files\Git\usr\bin\openssl.exe", r"C:\Program Files\Git\mingw64\bin\openssl.exe") if os.path.exists(p))
subprocess.run([ossl, "pkcs12", "-in", str(tmp / "s.pfx"), "-out", str(tmp / "s.pem"), "-nodes", "-passin", "pass:x"], check=True, capture_output=True)
PAGE = b"""<body><p id=o>nothing</p><script>
function ask(m,u){try{var x=new XMLHttpRequest();x.open(m,u,false);x.send();return x.status+' '+x.responseText.slice(0,200)}catch(e){return 'ERR '+e.name}}
document.getElementById('o').textContent='VERSION['+ask('GET','https://localhost:12030/service/GetAppVersion')+']';
</script></body>"""


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(PAGE)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8443), Site)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(tmp / "s.pem")
srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BROWSERS = {"Chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "Edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"}


def page_sees(browser):
    r = subprocess.run([BROWSERS[browser], "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tempfile.mkdtemp()}",
                        f"--host-resolver-rules=MAP {HOST}:443 127.0.0.1:8443", "--ip-address-space-overrides=127.0.0.1:8443=public",
                        "--timeout=20000", "--dump-dom", f"https://{HOST}/kiosk/bclogin"], capture_output=True, text=True, errors="replace", timeout=90)
    m = re.search(r"VERSION\[(.*?)\]", r.stdout)
    return m.group(1) if m else "no page: " + r.stdout[-200:] + r.stderr[-300:]


def look(when, want):
    for b in BROWSERS:
        got = page_sees(b)
        ok = got.startswith("200") and pkg.version in got
        check(f"{when}: {b} {'gets the version, so ✓' if want else 'does not get it'}", ok == want, got)


for b, p in BROWSERS.items():
    print("BROWSER", b, ps(f"(Get-Item '{p}').VersionInfo.ProductVersion"))
before_root = set(ps("(Get-ChildItem Cert:\\LocalMachine\\Root).Thumbprint").split())
r = up.update_package(pkg); check("iWinNAC installed", r.ok, r.message); time.sleep(20)
print("PORT answers:", iwinnac.answers())
look("before BC Cloud's help", False)
k = iwinnac.Keeper(lambda: BANK, lambda: True)
k.tick()
check("Windows trusts the port", iwinnac.answers() == "ok", iwinnac.answers())
look("after", True)
t = iwinnac.load().get("thumb", "")
info = ps(f"$c=Get-ChildItem Cert:\\LocalMachine\\Root | ? Thumbprint -eq '{t}'; \"$($c.Subject) CA=$(($c.Extensions | ? {{ $_.Oid.Value -eq '2.5.29.19' }}).CertificateAuthority) key=$($c.HasPrivateKey) until=$($c.NotAfter)\"; "
          f"$m=Get-ChildItem Cert:\\LocalMachine\\My | ? Thumbprint -eq '{t}'; try {{ [void]$m.Export('Pfx','x'); 'KEY LEFT THE PC' }} catch {{ 'key cannot be exported' }}")
check("trusted certificate: localhost only, not a CA, key stays", "CN=localhost CA=False" in info and "cannot be exported" in info, info.replace("\n", " "))
added = set(ps("(Get-ChildItem Cert:\\LocalMachine\\Root).Thumbprint").split()) - before_root
check("only that one certificate became trusted", added == {t}, str(added))
k.tick(); check("a second look changes nothing", iwinnac.load().get("thumb") == t)

ps("Stop-Service 'Integra WinNAC' -Force"); win = svcwatch.Windows()
w = svcwatch.Watcher(win, lambda: [(PID, iwinnac.SERVICE)], lambda: False)
end = time.time() + 60
while time.time() < end and win.state(iwinnac.SERVICE) != svcwatch.RUNNING:
    w.tick(); time.sleep(1)
check("a stopped service is started again", win.state(iwinnac.SERVICE) == svcwatch.RUNNING); time.sleep(8)
look("service started again", True)
up.uninstall_package(pkg); r = up.update_package(pkg)            # its setup puts its own certificate on the port again
print("installed again:", r.ok, r.message, iwinnac.answers()); time.sleep(15); k.tick(); look("installed again", True)

# the RD service of the same login pages: https://127.0.0.1:11100 (only shown, no fingerprint device here)
l1 = up.Package.from_dict(next(p for p in raw["packages"] if p["id"] == "l1rd"))
print("L1 RD:", up.update_package(l1).message); time.sleep(20)
for h in ("127.0.0.1", "localhost"):
    c = subprocess.run(["curl.exe", "-sv", "-m", "15", "-X", "RDSERVICE", f"https://{h}:11100"], capture_output=True, text=True, errors="replace")
    print("RDINFO", h, c.returncode, c.stdout[:300].replace("\n", " "), "|", " ".join(x for x in c.stderr.splitlines() if "error" in x.lower() or "schannel" in x.lower())[:400])

r = up.uninstall_package(pkg); time.sleep(5); k.tick()
left = set(ps("(Get-ChildItem Cert:\\LocalMachine\\Root).Thumbprint").split()) - before_root
pol = ps("Get-ChildItem HKLM:\\SOFTWARE\\Policies\\Google\\Chrome,HKLM:\\SOFTWARE\\Policies\\Microsoft\\Edge -EA 0 | % { $_.GetValueNames() | % { $_ } }")
check("removing iWinNAC takes everything back", r.ok and t not in left and not pol and not iwinnac.STATE.exists(), f"{left} {pol}")
print("RESULT", "FAIL" if bad else "PASS", "| all |", bad); sys.stdout.flush(); os._exit(1 if bad else 0)
