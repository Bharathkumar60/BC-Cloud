import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import runtimes as rt  # noqa: E402
import updater as up  # noqa: E402

RAW = {"runtimes": json.loads((ROOT / "ci" / "runtimes_sbi.json").read_text("utf-8"))}


class List(unittest.TestCase):
    def test_only_sbi_and_only_from_microsoft(self):
        self.assertEqual([r.id for r in rt.wanted(RAW, "sbi", "1A1")], ["vc14-x86", "vc9-x86"])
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


class Keep(unittest.TestCase):
    def setUp(self):
        self.t, self.there, self.free, self.ok, self.calls, self.told = 0.0, set(), True, True, [], []

        def put(r):
            self.calls.append(r.id)
            if self.ok:
                self.there.add(r.id)
            return up.Result(self.ok, "x")
        self.k = rt.Keeper(lambda: rt.wanted(RAW, "sbi", ""), lambda: self.free, lambda r: r.id in self.there, put,
                           lambda r, res: self.told.append((r.id, res.ok)), lambda: self.t)

    def test_only_what_is_missing_and_once(self):
        self.there = {"vc9-x86"}
        self.assertEqual(self.k.tick(), ["vc14-x86"])
        self.assertEqual(self.k.tick(), [])
        self.assertEqual(self.told, [("vc14-x86", True)])

    def test_waits_for_other_installations(self):
        self.free = False
        self.assertEqual(self.k.tick(), [])
        self.assertEqual(self.calls, [])
        self.free = True
        self.assertEqual(len(self.k.tick()), 2)

    def test_failure_is_not_looped(self):
        self.ok, self.there = False, {"vc9-x86"}
        for _ in range(48 * 60):                       # two days, a look every minute
            self.k.tick()
            self.t += 60
        self.assertEqual(len(self.calls), 3)


class Install(unittest.TestCase):
    def go(self, codes, there):
        r, runs, there = rt.parse(RAW)[0], [], iter(there)
        with mock.patch.object(up, "download", return_value=Path("v.exe")), \
                mock.patch.object(up, "run_waiting", side_effect=lambda c, t: runs.append(c) or codes[len(runs) - 1]), \
                mock.patch.object(rt, "present", side_effect=lambda r: next(there)):
            return rt.install(r), runs

    def test_ok_restart_and_repair(self):
        res, runs = self.go([3010], [True, True])
        self.assertTrue(res.ok and res.reboot)
        self.assertEqual(runs, [["v.exe", "/install", "/quiet", "/norestart"]])
        res, runs = self.go([0, 0], [False, True])
        self.assertTrue(res.ok)
        self.assertIn("/repair", runs[1])

    def test_failed(self):
        self.assertFalse(self.go([1603], [False, False])[0].ok)
        self.assertFalse(self.go([0, 0], [False, False])[0].ok)
        with mock.patch.object(up, "download", side_effect=RuntimeError("no internet")):
            self.assertFalse(rt.install(rt.parse(RAW)[0]).ok)


if __name__ == "__main__":
    unittest.main()
