"""
Publish a new version of a bank software package to all BC Cloud users.

Steps (on your PC, inside the BC-Cloud repo folder):

 1. Upload the new installer to a GitHub Release of the repo
    (github.com/<you>/BC-Cloud -> Releases -> Draft new release -> attach the .exe/.msi).
    Copy the download link of the file.
 2. Run, for example:

      python tools/publish.py morphoagent 1.11.24.100 C:\\Downloads\\MorphoAgentSetup.exe ^
             --url https://github.com/<you>/BC-Cloud/releases/download/morpho-1.11.24.100/MorphoAgentSetup.exe

    A new package id adds a new row:

      python tools/publish.py sbi-kiosk 2.0.1 SbiKioskSetup.msi --url <link> --name "SBI Kiosk Client" --bank sbi

 3. git add config/manifest-v2.json && git commit -m "morphoagent 1.11.24.100" && git push

Every BC Cloud PC sees "Update available" at its next check (startup, every 6 hours,
or "Check again") and installs it with one click.

To publish a new BC Cloud.exe itself:   python tools/publish.py app 25.0.1 "dist\\BC Cloud.exe" --url <link>
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import urllib.request
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent.parent / "config" / "manifest-v2.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("id", help="package id from manifest (e.g. morphoagent), or 'app' for BC Cloud itself")
    ap.add_argument("version", help="version exactly as Windows 'Apps' list shows it after install")
    ap.add_argument("file", type=Path, help="the installer file you uploaded")
    ap.add_argument("--url", required=True, help="public download link of that same file")
    ap.add_argument("--name", help="display name (new packages)")
    ap.add_argument("--bank", action="append", help="bank id: sbi, bob, boi, pnb, idbi or common (repeatable)")
    ap.add_argument("--silent", help="silent install arguments (default: /qn for MSI, /VERYSILENT for Inno)")
    ap.add_argument("--match", action="append", help="regex matching the name in Windows Apps list")
    ap.add_argument("--mandatory", action="store_true", help="install automatically without the user clicking")
    ap.add_argument("--skip-url-check", action="store_true")
    a = ap.parse_args()

    if not a.file.is_file():
        raise SystemExit(f"File not found: {a.file}")
    digest = sha256(a.file)
    size = a.file.stat().st_size

    if not a.skip_url_check:
        print("Checking the link downloads the same file...")
        req = urllib.request.Request(a.url, headers={"User-Agent": "BC-Cloud-publish"})
        h = hashlib.sha256()
        with urllib.request.urlopen(req, timeout=120) as r:
            for chunk in iter(lambda: r.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != digest:
            raise SystemExit("The file at --url is different from the local file. Upload it again.")

    m = json.loads(MANIFEST.read_text("utf-8"))
    m["updated"] = dt.date.today().isoformat()

    if a.id == "app":
        m["app"] = {"version": a.version, "url": a.url, "sha256": digest}
    else:
        pkgs = m.setdefault("packages", [])
        p = next((x for x in pkgs if x.get("id") == a.id), None)
        if p is None:
            if not a.name:
                raise SystemExit(f"'{a.id}' is a new package: add --name and --bank")
            p = {"id": a.id, "name": a.name, "category": "Software", "banks": a.bank or ["common"],
                 "match": a.match or [re.escape(a.name)]}
            pkgs.append(p)
        old = p.get("version")
        p.update(version=a.version, url=a.url, sha256=digest)
        is_msi = a.file.suffix.lower() == ".msi"
        p.setdefault("installer_type", "msi" if is_msi else "exe")
        if a.silent is not None:
            p["silent_args"] = a.silent
        elif not p.get("silent_args"):
            p["silent_args"] = "/qn /norestart" if is_msi else ""
        if a.bank:
            p["banks"] = a.bank
        if a.match:
            p["match"] = a.match
        if a.mandatory:
            p["mandatory"] = True
        print(f"{p['name']}: {old} -> {a.version}")
        if not is_msi and not p.get("silent_args"):
            print("WARNING: no silent_args for this EXE. Users will see the installer wizard. "
                  "Inno Setup: /VERYSILENT /SUPPRESSMSGBOXES /NORESTART   NSIS: /S")

    MANIFEST.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Updated {MANIFEST}  (sha256 {digest[:16]}..., {size / 1e6:.1f} MB)")
    print("Now: git add config/manifest-v2.json && git commit -m \"update\" && git push")


if __name__ == "__main__":
    main()
