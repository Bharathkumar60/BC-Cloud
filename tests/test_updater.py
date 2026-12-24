import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater as up  # noqa: E402

MANIFEST = Path(__file__).resolve().parent.parent / "config" / "manifest-v2.json"


def app(name, version, key="X", un="", quiet="", msi=False):
    return up.InstalledApp(name, version, key, un, quiet, msi)


class Versions(unittest.TestCase):
    def test_compare(self):
        self.assertEqual(up.compare_versions("1.1.82.0", "1.1.82"), 0)       # 4-part registry version
        self.assertEqual(up.compare_versions("V1.0.3", "1.0.3"), 0)           # 'V' prefix
        self.assertEqual(up.compare_versions("1.0.10", "1.0.9"), 1)           # not string compare
        self.assertEqual(up.compare_versions("5.0.0.9", "5.0.0.10"), -1)
        self.assertEqual(up.compare_versions("", "1.0"), -1)


class ManifestParsing(unittest.TestCase):
    def test_real_manifest(self):
        m = up.parse_manifest(json.loads(MANIFEST.read_text("utf-8")), "bundled")
        ids = [p.id for p in m.packages]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("morphoagent", ids)
        self.assertEqual({b["id"] for b in m.banks}, {"sbi", "bob", "boi", "pnb", "idbi"})
        for p in m.packages:
            if p.url:
                self.assertRegex(p.sha256, r"^[0-9a-f]{64}$", p.id)

    def test_schema1_keeps_both_lists(self):
        # Old app dropped the "software" list when "packages" existed.
        m = up.parse_manifest({"packages": [{"id": "a", "name": "A"}],
                               "software": [{"id": "b", "name": "B"}]}, "online")
        self.assertEqual([p.id for p in m.packages], ["a", "b"])

    def test_bank_filter(self):
        m = up.parse_manifest({"packages": [
            {"id": "c", "name": "C", "banks": ["common"]},
            {"id": "s", "name": "S", "banks": ["sbi"]},
            {"id": "p", "name": "P", "banks": ["pnb"]}]}, "online")
        self.assertEqual([p.id for p in m.for_bank("sbi")], ["c", "s"])
        self.assertEqual(len(m.for_bank("all")), 3)

    def test_bank_of_the_login(self):
        m = up.parse_manifest(json.loads(MANIFEST.read_text("utf-8")), "bundled")
        for name, want in (("", "sbi"), ("SBI", "sbi"), ("BOB", "bob"), ("Bank of Baroda", "bob"), ("PNB", "pnb"),
                           ("IDBI", "idbi"), ("BOI", "boi"), ("INDIAN BANK", "indianbank"),
                           ("State Bank of India", "sbi"), ("Punjab National Bank", "pnb"), ("IDBI Bank", "idbi"),
                           ("Bank of India", "boi"), ("Union Bank", "unionbank")):
            self.assertEqual(up.bank_id(m, name), want, name)
        for bank in ("bob", "boi", "pnb", "idbi", "indianbank", "unionbank"):
            self.assertNotIn("periservices", [p.id for p in m.for_bank(bank)], bank)
        peri = {b: [p.id for p in m.for_bank(b) if "periservices" in p.id] for b in ("sbi", "bob", "boi", "pnb", "idbi")}
        self.assertEqual(peri, {"sbi": ["periservices"], "bob": ["bob-periservices"], "boi": ["boi-periservices"],
                                "pnb": [], "idbi": []})

    def test_periservices_of_the_other_bank(self):
        m = up.parse_manifest(json.loads(MANIFEST.read_text("utf-8")), "bundled")
        by = {p.id: p for p in m.packages}
        bob, sbi = by["bob-periservices"], by["periservices"]
        self.assertEqual(up.package_status(bob, [app("PeriServiceSetup", "1.1.84")]).state, "Update available")
        boi = by["boi-periservices"]
        bob.url = boi.url = "x"
        for pkg, ver, want in ((boi, "1.0.60", "Update available"), (boi, "1.1.84", "Update available"),
                               (boi, "1.0.36", "Up to date"), (bob, "1.0.36", "Update available"),
                               (bob, "1.1.84", "Update available"), (bob, "1.0.59", "Update available"),
                               (bob, "1.0.60", "Up to date"), (sbi, "1.0.60", "Update available"),
                               (sbi, "1.1.84", "Up to date"), (sbi, "1.1.85", "Newer than server")):
            self.assertEqual(up.package_status(pkg, [app("PeriServiceSetup", ver)]).state, want, ver)

    def test_offline_fallback(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(up, "CACHED_MANIFEST", Path(d) / "cache.json"), \
                mock.patch.object(up, "ROOT", Path(d)):
            m = up.load_manifest(MANIFEST, url="http://127.0.0.1:9/none.json")
            self.assertEqual(m.source, "bundled")
            self.assertTrue(m.packages)


class Status(unittest.TestCase):
    pkg = up.Package.from_dict({"id": "ma", "name": "MorphoAgent", "version": "1.11.23.616",
                                "url": "x", "match": ["Morpho\\s*Agent"]})

    def test_states(self):
        self.assertEqual(up.package_status(self.pkg, []).state, "Not installed")
        self.assertEqual(up.package_status(self.pkg, [app("Morpho Agent Driver", "1.11.23.616")]).state, "Up to date")
        self.assertEqual(up.package_status(self.pkg, [app("MorphoAgent", "1.11.23.616.0")]).state, "Up to date")
        self.assertEqual(up.package_status(self.pkg, [app("MorphoAgent", "1.10.0")]).state, "Update available")
        self.assertEqual(up.package_status(self.pkg, [app("MorphoAgent", "2.0")]).state, "Newer than server")

    def test_unknown_version_uses_state_file(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(up, "ROOT", Path(d)), mock.patch.object(up, "STATE_FILE", Path(d) / "s.json"):
            self.assertEqual(up.package_status(self.pkg, [app("MorphoAgent", "")]).state, "Update available")
            up._save_state("ma", "1.11.23.616")
            self.assertEqual(up.package_status(self.pkg, [app("MorphoAgent", "")]).state, "Up to date")

    def test_install_if_missing(self):
        drv = up.Package.from_dict({"id": "d", "name": "CH341", "version": "", "url": "x"})
        self.assertEqual(up.package_status(drv, [app("CH341SER", "08/18/2023 3.8")]).state, "Up to date")
        self.assertEqual(up.package_status(drv, []).state, "Not installed")


class Commands(unittest.TestCase):
    pkg = up.Package.from_dict({"id": "x", "name": "X", "version": "1", "url": "https://h/x.exe"})

    def test_msi_uninstall_uses_x_not_i(self):
        # UninstallString for MSI is "MsiExec.exe /I{GUID}" which opens repair UI. Must be /x silent.
        a = app("Peri", "1", key="{12345678-1234-1234-1234-123456789ABC}",
                un="MsiExec.exe /I{12345678-1234-1234-1234-123456789ABC}", msi=True)
        self.assertEqual(up.uninstall_command(a, self.pkg),
                         ["msiexec.exe", "/x", "{12345678-1234-1234-1234-123456789ABC}", "/qn", "/norestart"])

    def test_inno_uninstall_silent(self):
        a = app("Morpho", "1", un='"C:\\Program Files (x86)\\Morpho Agent\\unins000.exe"')
        self.assertEqual(up.uninstall_command(a, self.pkg),
                         ["C:\\Program Files (x86)\\Morpho Agent\\unins000.exe",
                          "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"])

    def test_quiet_uninstall_preferred(self):
        a = app("Y", "1", un='"C:\\Y\\u.exe"', quiet='"C:\\Y\\u.exe" /SILENT')
        self.assertEqual(up.uninstall_command(a, self.pkg), ["C:\\Y\\u.exe", "/SILENT"])

    def test_unquoted_path_with_spaces(self):
        self.assertEqual(up.split_command("C:\\Program Files\\Z\\uninstall.exe /S"),
                         ["C:\\Program Files\\Z\\uninstall.exe", "/S"])

    def test_install_commands(self):
        msi = up.Package.from_dict({"id": "m", "name": "M", "version": "1", "url": "https://h/a.msi"})
        self.assertEqual(up.install_command(Path("C:/d/a.msi"), msi)[:5],
                         ["msiexec.exe", "/i", str(Path("C:/d/a.msi")), "/qn", "/norestart"])
        inno = up.Package.from_dict({"id": "i", "name": "I", "version": "1", "url": "https://h/a.exe",
                                     "installer_type": "inno"})
        self.assertIn("/VERYSILENT", up.install_command(Path("a.exe"), inno))


class Download(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        (root / "srv").mkdir()
        self.payload = os.urandom(5000)
        (root / "srv" / "setup.exe").write_bytes(self.payload)
        handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(root / "srv"), **k)
        http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/setup.exe"
        self.p1 = mock.patch.object(up, "DOWNLOADS", root / "dl")
        self.p1.start()

    def tearDown(self):
        self.p1.stop()
        self.srv.shutdown()
        self.dir.cleanup()

    def test_ok_and_bad_hash(self):
        good = hashlib.sha256(self.payload).hexdigest()
        pkg = up.Package.from_dict({"id": "s", "name": "S", "version": "1", "url": self.url, "sha256": good})
        path = up.download(pkg)
        self.assertEqual(path.read_bytes(), self.payload)
        bad = up.Package.from_dict({"id": "s", "name": "S", "version": "2", "url": self.url, "sha256": "0" * 64})
        with self.assertRaisesRegex(RuntimeError, "SHA-256"):
            up.download(bad)

    def test_missing_hash_refused(self):
        pkg = up.Package.from_dict({"id": "s", "name": "S", "version": "1", "url": self.url})
        with self.assertRaisesRegex(RuntimeError, "SHA-256"):
            up.download(pkg)


class UpdateFlow(unittest.TestCase):
    """Simulates Windows: registry list changes as uninstall/install commands run."""

    def test_uninstall_then_install_then_verify(self):
        pkg = up.Package.from_dict({"id": "ma", "name": "MorphoAgent", "version": "2.0", "url": "x",
                                    "installer_type": "inno", "match": ["Morpho\\s*Agent"]})
        registry = [app("MorphoAgent", "1.0", un='"C:\\M\\unins000.exe"')]
        ran = []

        def fake_run(cmd, timeout):
            ran.append(cmd)
            if "unins000.exe" in cmd[0]:
                registry.clear()
            elif cmd[0].endswith("setup.exe"):
                registry.append(app("MorphoAgent", "2.0.0.0"))
            return 0

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(up, "list_installed_apps", lambda: list(registry)), \
                mock.patch.object(up, "download", lambda *a, **k: Path("C:/dl/setup.exe")), \
                mock.patch.object(up, "run", fake_run), mock.patch.object(up, "time") as t, \
                mock.patch.object(up, "IS_WINDOWS", False), \
                mock.patch.object(up, "ROOT", Path(d)), mock.patch.object(up, "LOGS", Path(d)), \
                mock.patch.object(up, "STATE_FILE", Path(d) / "s.json"):
            t.sleep = lambda s: None
            r = up.update_package(pkg)
        self.assertTrue(r.ok, r.message)
        self.assertIn("unins000.exe", ran[0][0])
        self.assertIn("/VERYSILENT", ran[0])
        self.assertTrue(ran[1][0].endswith("setup.exe"))

    def reinstall(self, pid, registry, download=None, install=lambda reg: None, **kw):
        """update_package(reinstall=True) with a made-up Windows. Returns (result, commands, folders cleared)."""
        m = json.loads(MANIFEST.read_text("utf-8"))
        pkg = up.Package.from_dict({**next(p for p in m["packages"] if p["id"] == pid), "installer_type": "inno", **kw})
        ran, cleared = [], []

        def fake_run(cmd, timeout, **k):
            ran.append(" ".join(cmd))
            if "unins000.exe" in cmd[0]:
                registry.clear()
            elif cmd[0].endswith("setup.exe"):
                install(registry)
            return 0

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(up, "list_installed_apps", lambda: list(registry)), \
                mock.patch.object(up, "download", download or (lambda *a, **k: Path("C:/dl/setup.exe"))), \
                mock.patch.object(up, "run", fake_run), mock.patch.object(up, "time") as t, \
                mock.patch.object(up, "clear_folders", lambda c: cleared.extend(c.paths) or []), \
                mock.patch.object(up, "forget_app", registry.remove), \
                mock.patch.object(up, "ROOT", Path(d)), mock.patch.object(up, "LOGS", Path(d)), \
                mock.patch.object(up, "STATE_FILE", Path(d) / "s.json"):
            t.sleep = lambda s: None
            t.time = iter(range(0, 10 ** 6, 50)).__next__
            return up.update_package(pkg, reinstall=True), ran, cleared

    def test_reinstall_removes_nothing_without_the_new_file(self):
        def no_net(*a, **k):
            raise RuntimeError("Download failed: offline")
        old = app("IDEMIA_L1RDService_Installer version 5.0.0.10", "5.0.0.10", un='"C:\\I\\unins000.exe"')
        for kw in ({"download": no_net}, {"url": ""}):
            reg = [old]
            r, ran, cleared = self.reinstall("l1rd", reg, **kw)
            self.assertFalse(r.ok)
            self.assertIn("nothing was removed", r.message)
            self.assertEqual((reg, ran, cleared), ([old], [], []))

    def test_reinstall_when_up_to_date(self):
        name = "IDEMIA_L1RDService_Installer version 5.0.0.10"
        r, ran, cleared = self.reinstall("l1rd", [app(name, "5.0.0.10", un='"C:\\I\\unins000.exe"')],
                                         install=lambda reg: reg.append(app(name, "5.0.0.10")))
        self.assertTrue(r.ok, r.message)
        self.assertLess(next(i for i, c in enumerate(ran) if "unins000" in c), next(i for i, c in enumerate(ran) if "setup.exe" in c))
        self.assertIn("C:\\IdemiaL1RdService", cleared)

    def test_reinstall_with_a_broken_uninstaller(self):
        name = "IDEMIA_L1RDService_Installer version 5.0.0.10"
        reg = [app(name, "5.0.0.10", un='"C:\\I\\gone.exe"')]
        r, ran, cleared = self.reinstall("l1rd", reg, install=lambda reg: reg.append(app(name, "5.0.0.10")))
        self.assertTrue(r.ok, r.message)
        self.assertEqual(len(reg), 1)

    def test_reinstall_morphoagent_leaves_a_working_l1rd(self):
        agent, l1 = app("Morpho Agent Driver", "1.11.23.616"), app("IDEMIA_L1RDService_Installer version 5", "5.0.0.10")
        for reg, shared in (([agent, l1], False), ([agent], True)):
            _, _, cleared = self.reinstall("morphoagent", reg)
            self.assertEqual("C:\\Morpho\\MorphoSmart USB Driver" in cleared, shared)

    def test_clean_list_is_narrow(self):
        m = json.loads(MANIFEST.read_text("utf-8"))
        self.assertLessEqual(set(up.CLEAN), {p["id"] for p in m["packages"]})
        for pid, c in [*up.CLEAN.items(), ("usb", up.MORPHO_USB)]:
            for path in c.paths:
                self.assertRegex(path, r"^(C:\\|%Program(Files|Data)%\\)\w", pid)
                for other in ("Windows", "Users", "BC Cloud", "EPSON", "Integra", "FingerprintSensors", "MFS100", "MIS100"):
                    self.assertNotIn(other.lower(), path.lower(), pid)
                self.assertNotIn(path.rstrip("\\").lower(), ("c:", "%programfiles%", "%programdata%", "%programfiles%\\mantra",
                                                             "%programfiles%\\mantra\\rdservice", "c:\\morpho"), pid)

    def test_wrong_manifest_version_is_reported_not_looped(self):
        pkg = up.Package.from_dict({"id": "l1", "name": "L1 RD", "version": "1.0.2", "url": "x"})
        registry = []

        def fake_run(cmd, timeout):
            registry.append(app("IDEMIA L1 RD Service", "0.9"))
            return 0

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(up, "list_installed_apps", lambda: list(registry)), \
                mock.patch.object(up, "download", lambda *a, **k: Path("setup.exe")), \
                mock.patch.object(up, "run", fake_run), mock.patch.object(up, "LOGS", Path(d)):
            r = up.update_package(pkg)
        self.assertFalse(r.ok)
        self.assertIn("Windows reports 0.9", r.message)


if __name__ == "__main__":
    unittest.main()


class ZipPackages(unittest.TestCase):
    def test_kind_and_extract(self):
        import zipfile
        pkg = up.Package.from_dict({"id": "z", "name": "Z", "version": "1", "url": "https://h/a.zip"})
        self.assertEqual(pkg.kind(), "zip")
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / "good.zip"
            with zipfile.ZipFile(good, "w") as z:
                z.writestr("install.ps1", "exit 0")
                z.writestr("driver/a.inf", "x")
            out = up.extract_zip(good, Path(d) / "out")
            self.assertTrue((out / "driver" / "a.inf").exists())
            bad = Path(d) / "bad.zip"
            with zipfile.ZipFile(bad, "w") as z:
                z.writestr("../evil.txt", "x")
            with self.assertRaisesRegex(RuntimeError, "unsafe"):
                up.extract_zip(bad, Path(d) / "out2")


class DriverStore(unittest.TestCase):
    def test_parse_pnputil(self):
        out = ("Microsoft PnP Utility\n\nPublished Name:     oem12.inf\nOriginal Name:      ch341ser.inf\n"
               "Provider Name:      wch.cn\nClass Name:         Ports (COM & LPT)\n"
               "Driver Version:     01/30/2019 3.5.2019.1\n\nPublished Name:     oem40.inf\n"
               "Original Name:      ch341ser.inf\nDriver Version:     02/11/2023 3.8.2023.02\n")
        fake = mock.Mock(stdout=out)
        with mock.patch.object(up, "IS_WINDOWS", True), mock.patch.object(up.subprocess, "run", return_value=fake):
            up._DRIVER_CACHE["t"] = 0.0
            self.assertEqual(up.driver_store()["ch341ser.inf"], "3.8.2023.02")
            pkg = up.Package.from_dict({"id": "ch", "name": "CH341", "version": "3.8.2023.02", "url": "x",
                                        "detect_driver_inf": "CH341SER.INF"})
            self.assertEqual(up.package_status(pkg, []).state, "Up to date")
        up._DRIVER_CACHE["t"] = 0.0


class RangeDownload(unittest.TestCase):
    """Parallel range download with a server that supports Range, plus resume."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.payload = os.urandom(9 * 1024 * 1024 + 123)
        payload = self.payload
        self.fail_once = {"on": True}
        fail_once = self.fail_once

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                rng = self.headers.get("Range")
                if not rng:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                a, b = rng.split("=")[1].split("-")
                a, b = int(a), int(b) if b else len(payload) - 1
                body = payload[a:b + 1]
                cut = fail_once["on"] and a > 0 and len(body) > 100000
                if cut:
                    fail_once["on"] = False
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {a}-{b}/{len(payload)}")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[:len(body) // 2] if cut else body)

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/big.msi"
        self.p = mock.patch.object(up, "DOWNLOADS", Path(self.dir.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.srv.shutdown()
        self.dir.cleanup()

    def test_parallel_with_dropped_connection(self):
        pkg = up.Package.from_dict({"id": "big", "name": "Big", "version": "1", "url": self.url,
                                    "sha256": hashlib.sha256(self.payload).hexdigest()})
        seen = []
        with mock.patch.object(up.time, "sleep", lambda s: None):
            path = up.download(pkg, lambda d, t: seen.append((d, t)))
        self.assertEqual(path.read_bytes(), self.payload)
        self.assertEqual(seen[-1][0], len(self.payload))
        self.assertFalse(self.fail_once["on"])          # a connection really was cut and resumed


class ChildEnv(unittest.TestCase):
    def test_restart_does_not_reuse_old_unpack_folder(self):
        with mock.patch.dict(os.environ, {"_PYI_APPLICATION_HOME_DIR": r"C:\Temp\_MEI123",
                                          "_MEIPASS2": "x", "PATH": "p"}):
            env = up.child_env()
        self.assertEqual(env["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertNotIn("_PYI_APPLICATION_HOME_DIR", env)
        self.assertNotIn("_MEIPASS2", env)
        self.assertEqual(env["PATH"], "p")


class InstallerBusy(unittest.TestCase):
    def test_1618_waits_and_tries_again(self):
        codes = [1618, 1618, 0]
        with mock.patch.object(up, "run", lambda c, t, **k: codes.pop(0)), mock.patch.object(up.time, "sleep", lambda s: None):
            self.assertEqual(up.run_waiting(["msiexec.exe"], 5), 0)

    def test_1618_gives_up_after_the_wait(self):
        clock = [0.0]

        def tick():
            clock[0] += 120
            return clock[0]
        with mock.patch.object(up, "run", lambda c, t, **k: 1618), mock.patch.object(up.time, "sleep", lambda s: None), \
                mock.patch.object(up.time, "monotonic", tick):
            self.assertEqual(up.run_waiting(["msiexec.exe"], 5), 1618)
