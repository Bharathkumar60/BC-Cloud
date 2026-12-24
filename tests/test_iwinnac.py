import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import iwinnac as iw  # noqa: E402
import svcwatch  # noqa: E402


class Reg:
    """The few winreg calls that are used, over a dict."""
    HKEY_LOCAL_MACHINE, KEY_READ, KEY_WRITE, KEY_WOW64_64KEY, REG_SZ = 0, 1, 2, 4, 1

    def __init__(self):
        self.keys = {}

    def CreateKeyEx(self, _root, path, _r, _a):
        self.keys.setdefault(path, {})
        return self.OpenKey(_root, path, _r, _a)

    def OpenKey(self, _root, path, _r, _a):
        if path not in self.keys:
            raise OSError
        m = mock.MagicMock()
        m.__enter__.return_value = path
        return m

    def EnumValue(self, k, i):
        try:
            return (*list(self.keys[k].items())[i], 1)
        except IndexError:
            raise OSError from None

    def SetValueEx(self, k, n, _r, _t, v):
        self.keys[k][n] = v

    def DeleteValue(self, k, n):
        del self.keys[k][n]


class IWinNAC(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.exe = Path(d.name) / "iKCS.exe"
        self.exe.write_text("x")
        self.now = 0.0
        for name, value in (("STATE", Path(d.name) / "iwinnac.json"), ("program", lambda: self.exe)):
            p = mock.patch.object(iw, name, value)
            p.start()
            self.addCleanup(p.stop)

    def keeper(self, bank="pnb", free=True):
        return iw.Keeper(lambda: bank, lambda: free, clock=lambda: self.now)

    def test_only_the_site_of_the_bank_is_allowed_and_only_ours_is_taken_back(self):
        reg = Reg()
        other = iw.POLICIES[0]
        reg.keys[other] = {"1": "https://a.example"}                       # set by somebody else
        self.assertTrue(iw.allow_site(iw.SITES["idbi"], reg))
        self.assertEqual(reg.keys[other], {"1": "https://a.example", "2": "https://kbs.idbi.bank.in"})
        self.assertEqual(set(reg.keys), set(iw.POLICIES))
        self.assertFalse(iw.allow_site(iw.SITES["idbi"], reg))             # nothing twice
        iw.forget_sites(iw.load()["policies"], reg)
        self.assertEqual(reg.keys[other], {"1": "https://a.example"})

    def test_the_sites_are_those_of_the_kiosk_icons(self):
        import bc_cloud as bc
        for bank, site in iw.SITES.items():
            self.assertTrue(bc.BANK_LINKS[bank][0][2].startswith(site + "/"), bank)
            self.assertIn(iw.SERVICE, svcwatch.SERVICES[f"{bank}-iwinnac"])

    def test_the_certificate_is_no_ca_and_its_key_stays(self):
        self.assertIn('2.5.29.19="{text}ca=0"', iw.INF)
        self.assertIn("Exportable=FALSE", iw.INF)
        self.assertIn("dns=localhost", iw.INF)

    def test_a_new_certificate_only_when_the_browser_would_refuse(self):
        with mock.patch.object(iw, "allow_site"), mock.patch.object(iw, "set_certificate") as cert:
            for says in ("ok", "silent"):
                with mock.patch.object(iw, "answers", return_value=says):
                    self.keeper().tick()
            cert.assert_not_called()
            with mock.patch.object(iw, "answers", side_effect=["untrusted", "ok"]):
                self.keeper().tick()
            cert.assert_called_once()

    def test_failures_are_not_tried_in_a_loop(self):
        k = self.keeper()
        with mock.patch.object(iw, "allow_site"), mock.patch.object(iw, "answers", return_value="untrusted"), \
                mock.patch.object(iw, "set_certificate", side_effect=RuntimeError("no")) as cert:
            for t in (0, 30, 59, 61, 90, 600, 700):
                self.now = float(t)
                k.tick()
        self.assertEqual(cert.call_count, 3)

    def test_nothing_for_other_banks_or_while_installing(self):
        with mock.patch.object(iw, "allow_site") as allow, mock.patch.object(iw, "answers") as ans:
            self.keeper("sbi").tick()
            self.keeper("").tick()
            self.keeper("pnb", free=False).tick()
        allow.assert_not_called()
        ans.assert_not_called()

    def test_taken_back_when_iwinnac_is_removed(self):
        iw.save({"thumb": "AB12", "policies": [["p", "https://kbs.idbi.bank.in"]]})
        self.exe.unlink()
        with mock.patch.object(iw, "forget_sites") as sites, mock.patch.object(iw, "_ps", return_value="DONE") as ps:
            self.keeper("sbi").tick()
            self.keeper("sbi").tick()                                      # the second time there is nothing left to do
        sites.assert_called_once()
        self.assertEqual(ps.call_args.args[1], "AB12")
        self.assertFalse(iw.STATE.exists())

    def test_a_failed_removal_is_remembered(self):
        iw.save({"thumb": "AB12"})
        self.exe.unlink()
        with mock.patch.object(iw, "_ps", return_value="Access denied"):
            self.keeper().tick()
        self.assertEqual(json.loads(iw.STATE.read_text())["thumb"], "AB12")


if __name__ == "__main__":
    unittest.main()
