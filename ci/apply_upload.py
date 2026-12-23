"""Put a checked admin upload (staging/<job>.json) into the software list. Used by package-publish.yml.
Existing package: new version, link and checksum; its silent settings and detection stay as they are.
New package: added on trial (only the tester User IDs get it) until the admin turns it on for everyone."""
import datetime as dt, json, re, sys
from pathlib import Path

MANIFEST = Path("config/manifest-v2.json")
info = json.load(open(sys.argv[1]))
version, name, bank, testers = sys.argv[2].strip(), sys.argv[3].strip(), sys.argv[4].strip().lower(), sys.argv[5]
if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z.\-_ ]{0,40}", version):
    sys.exit("bad version")
m = json.loads(MANIFEST.read_text("utf-8"))
pkgs = m["packages"]
p = next((x for x in pkgs if x["id"] == info["pkg"]), None)
if p is not None:
    old = p.get("version")
    p.update(version=version, sha256=info["sha256"])
    if p.get("testers"):
        p["trial_url"] = info["url"]
    else:
        p["url"] = info["url"]
    print(f"{p['name']}: {old} -> {version}")
else:
    if not name:
        sys.exit("a new software needs a name")
    pid = info["pkg"] if info["pkg"] != "new" else re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    if any(x["id"] == pid for x in pkgs):
        sys.exit(f"package id {pid} already exists")
    if info["type"] == "zip":
        sys.exit("a new zip package needs its own install steps: ask Claude to add it")
    t = info["type"] if info["type"] in ("msi", "inno", "nsis") else "exe"
    p = {"id": pid, "name": name, "category": "Software", "banks": [bank or "common"], "version": version,
         "url": "", "trial_url": info["url"], "sha256": info["sha256"], "installer_type": t,
         "silent_args": info.get("silent_args", ""), "match": [re.escape(info.get("name") or name)],
         "testers": [x.strip().upper() for x in testers.split(",") if x.strip()],
         "notes": f"Added from the admin page ({info['file']})."}
    pkgs.append(p)
    print(f"new on trial for {p['testers']}: {name} {version}")
m["updated"] = dt.date.today().isoformat()
MANIFEST.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
