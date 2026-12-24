"""Give one bank's PeriServices to named CSPs only:  python3 tools/trial_on.py bob 1A1234 [more User IDs]
Everyone else keeps seeing "Coming soon". For every CSP of the bank (only after RD says so):  python3 tools/trial_on.py bob --all
 Changes config/manifest-v2.json; commit and push main to make it live."""
import json
import re
import sys
from pathlib import Path

BASE = "https://github.com/Bharathkumar60/BC-Cloud/releases/download/bank-periservices-trial-2/"
FILES = {
    "bob": ("BOB-PeriServices-1.0.60.msi", "e7291a47858e4bf1996e4eef9cf86f4a1c58d711fc9eca7043ac7779d5e5998c"),
    "boi": ("BOI-PeriServices-1.0.36.msi", "aea72a9651ceac4d0ec1cb22d17d9b307dd2a4f94e3024aaa513cd4fa6386555"),
}


def turn_on(manifest: dict, bank: str, ids: list[str]) -> dict:
    ids = [i.strip().upper() for i in ids if i.strip()]
    everyone = ids == ["--ALL"]
    if not everyone and (not ids or not all(re.fullmatch(r"[A-Z0-9]{4,}", i) for i in ids)):
        raise ValueError("give at least one User ID, letters and digits only")
    name, sha = FILES[bank]
    p = next(p for p in manifest["packages"] if p["id"] == f"{bank}-periservices")
    if p.get("url"):
        raise ValueError(f"{p['name']} is already on for everyone")
    if everyone:
        for k in ("testers", "trial_url"):
            p.pop(k, None)
        p.update(url=BASE + name, sha256=sha)
        return p
    p.update(trial_url=BASE + name, sha256=sha, testers=sorted(set(p.get("testers", [])) | set(ids)))
    return p


if __name__ == "__main__":
    path = Path(__file__).resolve().parent.parent / "config" / "manifest-v2.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    pkg = turn_on(data, sys.argv[1].lower(), sys.argv[2:])
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{pkg['name']} is on for {pkg.get('testers') or 'every CSP of the bank'}")
