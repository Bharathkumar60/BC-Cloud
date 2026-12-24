import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import runtimes as rt  # noqa: E402
import updater as up  # noqa: E402

RAW = json.loads((ROOT / "config" / "manifest-v2.json").read_text("utf-8"))


class List(unittest.TestCase):
    def test_only_sbi_and_only_from_microsoft(self):
        self.assertEqual([r.id for r in rt.wanted(RAW, "sbi", "1A1")], ["vc14-x86", "vc10-x86", "vc9-x86"])
        self.assertEqual(rt.wanted(RAW, "bob", "1A1"), [])
        for r in rt.parse(RAW):
            self.assertRegex(r.url, r"^https://download\.(visualstudio\.)?microsoft\.com/")
            self.assertRegex(r.sha256, r"^[0-9a-f]{64}$")

    def test_trial_and_broken_lists(self):
        one = dict(RAW["runtimes"][0], testers=["1a681"])
        self.assertEqual(len(rt.wanted({"runtimes": [one]}, "sbi", "1A681")), 1)
        self.assertEqual(rt.wanted({"runtimes": [one]}, "sbi", "1A999"), [])
        for bad in ({}, {"runtimes": None}, {"runtimes": "x"}, {"runtimes": [None, {"id": "a"}, dict(one, url="http://x")]}):
            self.assertEqual(rt.parse(bad), [])


L1, MANTRA = "Idemia_L1RD_Service", "MantraMFS110AVDM"


class Keep(unittest.TestCase):
    def setUp(self):
        self.t, self.there, self.free, self.ok, self.calls, self.told = 0.0, set(), True, True, [], []
        self.running, self.bad_dll, self.asked = {MANTRA}, True, []

        def put(r):
            self.calls.append(r.id)
            if self.ok:
                self.there.add(r.id)
            return up.Result(self.ok, "x")
        self.k = rt.Keeper(lambda: rt.wanted(RAW, "sbi", ""), lambda: self.free, lambda s: s in self.running,
                           lambda r: r.id in self.there, lambda n: self.asked.append(n["dll"]) or self.bad_dll, put,
                           lambda r, res: self.told.append((r.id, res.ok)), lambda: self.t)

    def go(self, minutes):
        for _ in range(minutes):
            self.k.tick()
            self.t += 60

    def test_missing_but_working_installs_nothing(self):
        self.running = {L1, MANTRA}
        self.go(24 * 60)
        self.assertEqual((self.calls, self.asked), ([], []))

    def test_broken_software_gets_only_what_it_needs(self):
        self.go(30)
        self.assertEqual(self.calls, ["vc14-x86", "vc10-x86"])          # not 2008: Mantra works
        self.assertEqual(self.told, [("vc14-x86", True), ("vc10-x86", True)])

    def test_short_stop_is_not_a_failure(self):
        for _ in range(20):
            self.running = {MANTRA}
            self.go(1)
            self.running = {L1, MANTRA}
            self.go(1)
        self.assertEqual((self.calls, self.asked), ([], []))

    def test_stopped_for_another_reason(self):
        self.bad_dll = False
        self.go(180)
        self.assertEqual(self.calls, [])
        self.assertLessEqual(len(self.asked), 6)                        # asked about once an hour for each

    def test_no_known_software_means_never(self):
        r = rt.parse({"runtimes": [{k: v for k, v in RAW["runtimes"][0].items() if k != "needed_by"}]})
        self.k.wanted = lambda: r
        self.go(30)
        self.assertEqual(self.calls, [])

    def test_waits_for_other_installations(self):
        self.free = False
        self.go(30)
        self.assertEqual((self.calls, self.asked), ([], []))
        self.free = True
        self.go(1)
        self.assertEqual(len(self.calls), 2)

    def test_failure_is_not_looped(self):
        self.ok, self.there = False, {"vc9-x86", "vc10-x86"}
        self.go(48 * 60)                               # two days, a look every minute
        self.assertEqual(len(self.calls), 3)


class Install(unittest.TestCase):
    CACHE = r'"C:\ProgramData\Package Cache\{1}\VC_redist.x86.exe"  /uninstall /quiet'

    def go(self, codes, there, apps=()):
        r, runs, there = rt.parse(RAW)[0], [], iter(there)
        with mock.patch.object(up, "download", return_value=Path("v.exe")), \
                mock.patch.object(up, "list_installed_apps", return_value=list(apps)), \
                mock.patch.object(rt.os.path, "isfile", return_value=True), \
                mock.patch.object(up, "run_waiting", side_effect=lambda c, t: runs.append(c) or codes[len(runs) - 1]), \
                mock.patch.object(rt, "present", side_effect=lambda r: next(there)):
            return rt.install(r), runs

    def app(self, name, quiet=CACHE, key="{1}", msi=False):
        return up.InstalledApp(name, "14.52", key, "", quiet, msi)

    def test_install(self):
        res, runs = self.go([3010], [True], [self.app("Microsoft Visual C++ v14 Redistributable (x64) - 14.52")])
        self.assertTrue(res.ok and res.reboot)
        self.assertEqual(runs, [["v.exe", "/install", "/quiet", "/norestart"]])

    def test_files_gone_but_listed_is_repaired(self):
        res, runs = self.go([0], [True], [self.app("Microsoft Visual C++ v14 Redistributable (x86) - 14.52")])
        self.assertTrue(res.ok)
        self.assertEqual(runs, [[r"C:\ProgramData\Package Cache\{1}\VC_redist.x86.exe", "/repair", "/quiet", "/norestart"]])
        code = "{9BE518E6-ECC6-35A9-88E4-87755C07200F}"
        _, runs = self.go([1, 0], [False, True], [self.app("Microsoft Visual C++ 2015 x86", "", code, True)])
        self.assertEqual(runs[0], ["msiexec.exe", "/fa", code, "/qn", "/norestart"])
        self.assertEqual(runs[1][0], "v.exe")              # the repair did not help: a fresh copy

    def test_failed(self):
        self.assertFalse(self.go([1603], [False])[0].ok)
        self.assertFalse(self.go([0], [False])[0].ok)
        with mock.patch.object(up, "download", side_effect=RuntimeError("no internet")), \
                mock.patch.object(up, "list_installed_apps", return_value=[]):
            self.assertFalse(rt.install(rt.parse(RAW)[0]).ok)


if __name__ == "__main__":
    unittest.main()
