"""Read what an uploaded installer is: name, version, installer type and its silent switches.
Used by .github/workflows/package-stage.yml. Prints JSON."""
import hashlib, json, re, subprocess, sys, zipfile
from pathlib import Path

SILENT = {"msi": "/qn /norestart", "inno": "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-", "nsis": "/S",
          "installshield": "/s /v\"/qn /norestart\"", "wix-burn": "/quiet /norestart"}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def msi(p: Path) -> dict:
    out = subprocess.run(["msiinfo", "export", str(p), "Property"], capture_output=True, text=True).stdout
    props = dict(l.split("\t", 1) for l in out.splitlines() if "\t" in l)
    return {"type": "msi", "name": props.get("ProductName", "").strip(), "version": props.get("ProductVersion", "").strip()}


def exe(p: Path) -> dict:
    import pefile
    info = {"type": "exe", "name": "", "version": ""}
    try:
        pe = pefile.PE(str(p), fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        for fi in getattr(pe, "FileInfo", []) or []:
            for e in fi:
                for st in getattr(e, "StringTable", []) or []:
                    s = {k.decode(errors="ignore"): v.decode(errors="ignore") for k, v in st.entries.items()}
                    info["name"] = info["name"] or s.get("ProductName", "") or s.get("FileDescription", "")
                    info["version"] = info["version"] or s.get("ProductVersion", "") or s.get("FileVersion", "")
        if not info["version"] and hasattr(pe, "VS_FIXEDFILEINFO"):
            f = pe.VS_FIXEDFILEINFO[0]
            info["version"] = f"{f.ProductVersionMS >> 16}.{f.ProductVersionMS & 0xFFFF}.{f.ProductVersionLS >> 16}.{f.ProductVersionLS & 0xFFFF}"
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)[:200]
    head = p.read_bytes()[: 8 * 1024 * 1024]
    if b"Inno Setup" in head or b"InnoSetupLdrWindow" in head:
        info["type"] = "inno"
    elif b"Nullsoft" in head or b"NullsoftInst" in head:
        info["type"] = "nsis"
    elif b"WixBundle" in head or b"WixBurn" in head or b".wixburn" in head:
        info["type"] = "wix-burn"
    elif b"InstallShield" in head:
        info["type"] = "installshield"
    info["name"] = re.sub(r"\s+(Setup|Installer)$", "", info["name"].strip(), flags=re.I)
    info["version"] = info["version"].replace(",", ".").replace(" ", "")
    return info


def main() -> None:
    p = Path(sys.argv[1])
    ext = p.suffix.lower()
    if ext == ".msi":
        info = msi(p)
    elif ext == ".exe":
        info = exe(p)
    elif ext == ".zip":
        with zipfile.ZipFile(p) as z:
            info = {"type": "zip", "name": "", "version": "", "files": z.namelist()[:30]}
    else:
        info = {"type": "unknown", "name": "", "version": ""}
    info["silent_args"] = SILENT.get(info["type"], "")
    info["silent_known"] = info["type"] in SILENT
    info.update(file=p.name, size=p.stat().st_size, sha256=sha256(p))
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
