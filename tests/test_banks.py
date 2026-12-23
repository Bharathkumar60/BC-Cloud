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
        self.assertEqual(bc.bank_links("sbi"), bc.QUICK_LINKS)
        for png, _, _ in bc.ALL_LINKS:
            self.assertTrue((ROOT / png).exists(), png)
            self.assertTrue((ROOT / png.replace(".png", ".ico")).exists(), png)
            self.assertEqual((ROOT / "BC_Cloud.spec").read_text("utf-8").count(f'"{png}"'), 1)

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


if __name__ == "__main__":
    unittest.main()
