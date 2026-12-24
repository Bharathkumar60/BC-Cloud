"""Own bank for a CSP, any bank for the admin; what the login of each bank needs; its Quick Links."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import auth  # noqa: E402
import bc_cloud as bc  # noqa: E402
import checks  # noqa: E402
import updater as up  # noqa: E402


def session(bank, admin=False):
    return auth.Session("t", "BC1", "Ravi", bank, admin=admin)


class Banks(unittest.TestCase):
    def setUp(self):
        self.m = up.parse_manifest(json.loads((ROOT / "config" / "manifest-v2.json").read_text("utf-8")), "bundled")
        self.file = Path(tempfile.mkdtemp()) / "admin_bank.json"
        p = mock.patch.object(bc, "ADMIN_BANK_FILE", self.file)
        p.start()
        self.addCleanup(p.stop)

    def test_only_the_admin_picks_a_bank(self):
        self.assertEqual(bc.admin_bank(session("SBI", True)), "")
        self.file.write_text('{"bank": "bob"}')
        self.assertEqual(bc.admin_bank(session("SBI", True)), "BOB")
        self.assertEqual(bc.admin_bank(session("PNB")), "")          # a CSP on a PC where the admin logged in before
        self.assertEqual(bc.admin_bank(None), "")
        self.file.write_text("broken")
        self.assertEqual(bc.admin_bank(session("SBI", True)), "")

    def test_every_bank_is_known_everywhere(self):
        ids = {b["id"] for b in self.m.banks}
        self.assertEqual(ids, {"sbi", "bob", "boi", "pnb", "idbi"})
        self.assertEqual(ids, set(bc.LOGIN_NEEDS))
        self.assertEqual(ids - {"sbi"}, set(bc.BANK_LINKS))
        packages = {p.id: p for p in self.m.packages}
        for bank, needs in bc.LOGIN_NEEDS.items():
            for n in needs:
                if n != "rd":
                    self.assertTrue({bank, "common"} & set(packages[n].banks), n)

    def test_links_of_another_bank_are_not_shown(self):
        for bank, links in bc.BANK_LINKS.items():
            self.assertFalse([u for _, _, u in links if "sbi" in u.lower()], bank)
        for bank in ("indianbank", "unionbank"):             # not one of our banks
            self.assertEqual([label for _, label, _ in bc.bank_links(bank)], ["BC Cloud"])
        self.assertEqual([label for _, label, _ in bc.bank_links("idbi")], ["IDBI Kiosk", "BC Cloud"])
        self.assertEqual([label for _, label, _ in bc.bank_links("boi")], ["BOI Kiosk", "BC Cloud"])
        self.assertNotIn("login.do", bc.bank_links("boi")[0][2])
        self.assertEqual(bc.bank_links("sbi"), bc.QUICK_LINKS)
        for png, _, _ in bc.ALL_LINKS:
            self.assertTrue((ROOT / png).exists(), png)
            self.assertTrue((ROOT / png.replace(".png", ".ico")).exists(), png)
            self.assertEqual((ROOT / "BC_Cloud.spec").read_text("utf-8").count(f'"{png}"'), 1)

    def test_phone_apps_are_never_software_of_the_pc(self):
        self.assertEqual(set(bc.PHONE_APPS), {"idbi"})
        links = {u for _, _, u in bc.ALL_LINKS} | {p.url for p in self.m.packages}
        for name, url in bc.PHONE_APPS["idbi"]:
            self.assertTrue(url.startswith("https://"))
            self.assertNotIn(url, links)
            self.assertNotIn(name, [p.name for p in self.m.packages])

    def test_what_the_login_needs(self):
        def have(**installed):
            st = {p.id: mock.Mock(installed=installed.get(p.id.replace("-", "_"), "")) for p in self.m.packages}
            with mock.patch.object(bc.kioskgate, "rd_services", return_value=["Idemia_L1RD_Service"]), \
                    mock.patch.object(bc.kioskgate, "gps_ready", return_value=False):
                return bc.login_have(self.m, st)
        h = have(periservices="1.1.84", bob_periservices="1.1.84", boi_periservices="1.1.84")
        self.assertTrue(h["periservices"] and h["rd"])
        self.assertFalse(h["bob-periservices"] or h["boi-periservices"] or h["ch341"] or h["pnb-iwinnac"])
        h = have(periservices="1.0.60", bob_periservices="1.0.60", boi_periservices="1.0.60", pnb_iwinnac="0.0.3.7")
        self.assertTrue(h["bob-periservices"] and h["pnb-iwinnac"])
        self.assertFalse(h["periservices"] or h["boi-periservices"])

    def test_steps_for_what_has_no_download(self):
        import howto
        import lang
        for p in self.m.packages:
            if not p.url and "sbi" not in p.banks:
                self.assertIn(p.id, howto.STEPS)
        for line in {x for s in howto.STEPS.values() for x in s} | {"How to", "How to install"}:
            self.assertIn(line, lang.TELUGU)

    def test_system_check_row(self):
        self.assertEqual(checks.login_ready("PNB", []), [])
        self.assertEqual(checks.login_ready("PNB", [("A", True), ("B", True)])[0]["state"], "ok")
        r = checks.login_ready("PNB", [("A", True), ("B", False)])[0]
        self.assertEqual((r["state"], r["detail"]), ("bad", "Not installed: B"))

    PER_BANK = ("ch341", "l1rd", "morphoagent", "mantra-l1rd")

    def test_nothing_changes_for_a_pc_today(self):
        """The same software, version and file for every bank, and one row of each (also for an older BC Cloud)."""
        before = {p.id: p for p in self.m.packages}
        for bank in ("sbi", "bob", "boi", "pnb", "idbi", "unionbank"):
            self.assertFalse(up.apply_bank(self.m, bank), bank)
        self.assertEqual({p.id: p for p in self.m.packages}, before)
        for pid in self.PER_BANK:
            p = before[pid]
            self.assertEqual(sorted(p.by_bank), ["bob", "boi", "idbi", "pnb", "sbi"])
            self.assertTrue(p.url and p.sha256 and p.version)

    def test_an_update_for_one_bank_stays_there(self):
        raw = json.loads(json.dumps(self.m.raw))
        rd = next(p for p in raw["packages"] if p["id"] == "l1rd")
        rd["by_bank"]["bob"] = {"version": "5.0.0.11", "url": "https://x/new.exe", "sha256": "a" * 64}
        m = up.parse_manifest(raw, "online")

        def l1():
            return next(p for p in m.packages if p.id == "l1rd")
        old, app = l1(), up.InstalledApp("x", "5.0.0.10", "k", "", "", False)
        with mock.patch.object(up, "find_installed", return_value=[app]), mock.patch.object(up, "file_version", return_value=""):
            for bank, state in (("sbi", "Up to date"), ("bob", "Update available"), ("pnb", "Up to date"),
                                ("bob", "Update available"), ("unionbank", "Up to date")):
                up.apply_bank(m, bank)
                self.assertEqual(up.package_status(l1(), []).state, state, bank)
        self.assertEqual(l1(), old)
        up.apply_bank(m, "bob")
        self.assertEqual((l1().url, l1().sha256, l1().name, l1().match), ("https://x/new.exe", "a" * 64, old.name, old.match))
        self.assertEqual(len([p for p in m.for_bank("all") if p.id == "l1rd"]), 1)

    def test_admin_publish(self):
        import shutil
        import subprocess

        def publish(bank, pkg="l1rd"):
            d = Path(tempfile.mkdtemp())
            (d / "config").mkdir()
            shutil.copy(ROOT / "config" / "manifest-v2.json", d / "config")
            (d / "u.json").write_text(json.dumps({"pkg": pkg, "url": "https://x/n", "sha256": "b" * 64, "type": "exe", "file": "n"}))
            r = subprocess.run([sys.executable, str(ROOT / "ci" / "apply_upload.py"), "u.json", "9.9", "", bank, ""], cwd=d, capture_output=True)
            m = json.loads((d / "config" / "manifest-v2.json").read_text("utf-8"))
            p = next(p for p in m["packages"] if p["id"] == pkg)
            return r.returncode, p["version"], [b for b, v in p.get("by_bank", {}).items() if v["version"] == "9.9"]
        now = next(p for p in self.m.packages if p.id == "l1rd").version
        self.assertEqual(publish("bob"), (0, now, ["bob"]))
        self.assertEqual(publish("common"), (0, "9.9", ["sbi", "bob", "boi", "pnb", "idbi"]))
        self.assertEqual(publish("common", "bob-periservices"), (0, "9.9", []))
        self.assertEqual(publish("bob", "bob-periservices"), (0, "9.9", []))
        self.assertEqual(publish("pnb", "bob-periservices")[:2], (1, "1.0.60"))


if __name__ == "__main__":
    unittest.main()
