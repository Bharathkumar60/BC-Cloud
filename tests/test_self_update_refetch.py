"""self-update reads the update list again so an old list never meets a newer file."""
import updater as up


def _m(ver, sha, src="online"):
    return up.Manifest({}, [], [], {"version": ver, "url": f"https://x/BC.Cloud-{ver}.exe", "sha256": sha}, src)


def test_uses_fresh_list_and_retries_on_mismatch(monkeypatch):
    lists = iter([_m("99.0.1", "a" * 64), _m("99.0.2", "b" * 64)])
    monkeypatch.setattr(up, "load_manifest", lambda *a, **k: next(lists))
    monkeypatch.setattr(up.time, "sleep", lambda s: None)
    tried = []

    def dl(pkg, *a, **k):
        tried.append(pkg.version)
        if pkg.version == "99.0.1":
            raise RuntimeError("Download failed: SHA-256 mismatch (got 1, expected 2)")
        return "new.exe"
    monkeypatch.setattr(up, "download", dl)
    a, exe = up._download_app(_m("98.0.0", "c" * 64, "cache"))
    assert tried == ["99.0.1", "99.0.2"] and a["version"] == "99.0.2" and exe == "new.exe"


def test_fresh_list_says_current(monkeypatch):
    monkeypatch.setattr(up, "load_manifest", lambda *a, **k: _m(up.APP_VERSION, "a" * 64))
    monkeypatch.setattr(up, "download", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no download")))
    assert up._download_app(_m("99.0.0", "c" * 64)) == (None, None)


def test_offline_uses_held_list(monkeypatch):
    monkeypatch.setattr(up, "load_manifest", lambda *a, **k: _m("99.0.0", "a" * 64, "cache"))
    monkeypatch.setattr(up, "download", lambda pkg, *a, **k: pkg.version)
    a, exe = up._download_app(_m("98.5.0", "c" * 64))
    assert exe == "98.5.0"


def test_fresh_list_used_when_cache_save_fails(monkeypatch, tmp_path):
    import json
    monkeypatch.setattr(up, "CACHED_MANIFEST", tmp_path / "manifest.cache.json")
    (tmp_path / "manifest.cache.json").write_text(json.dumps({"app": {"version": "1.0.0"}}))
    monkeypatch.setattr(up, "_http_get", lambda *a, **k: json.dumps({"app": {"version": "99.0.0"}}).encode())

    def boom(*a, **k):
        raise PermissionError("in use")
    monkeypatch.setattr(up.os, "replace", boom)
    m = up.load_manifest()
    assert m.source == "online" and m.app["version"] == "99.0.0"
