import tempfile
import unittest
from pathlib import Path
from unittest import mock

import msgviews as v


class Views(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        for p in (mock.patch.object(v, "FILE", d / "views.json"), mock.patch.object(v.up, "ROOT", d)):
            p.start()
            self.addCleanup(p.stop)

    def test_codes(self):
        self.assertEqual(v.for_server([], []), "")
        v.record(["aaaaaa"], "s")
        v.record(["bbbbbb"], "b")
        v.record(["aaaaaa"], "x", 2.4, only_over="s")
        v.record(["aaaaaa", "bbbbbb"], "l", only_over="bsto")          # the bell: a skipped one stays skipped
        got = {x.split("~")[0]: x.split("~")[1:3] for x in v.for_server([], []).split(",")}
        self.assertEqual(got, {"aaaaaa": ["x", "2"], "bbbbbb": ["l", "0"]})

    def test_shown_before_reports_existed(self):
        s = v.for_server(["oldone"], [{"id": "oldone"}, {"id": "newone"}])
        self.assertRegex(s, r"^oldone~o~0~\d{10}$")
        v.record(["newone"], "s")
        self.assertEqual(len(v.for_server(["oldone", "newone"], [{"id": "oldone"}, {"id": "newone"}]).split(",")), 2)

    def test_a_repeat_counts_once(self):
        v.record(["aaaaaa"], "s")
        v.record(["aaaaaa"], "x", 1, only_over="s")
        for how, s, want in (("t", 60, ["x", "1"]), ("x", 20, ["x", "20"]), ("x", 1, ["x", "20"]), ("t", 60, ["x", "20"])):
            v.record_repeat("aaaaaa", how, s)
            self.assertEqual(v.for_server([], []).split("~")[1:3], want)

    def test_only_the_newest_are_kept(self):
        with mock.patch.object(v.time, "time", side_effect=range(1700000000, 1700000060)):
            for i in range(60):
                v.record([f"msg{i:04}"], "x", 9)
        self.assertEqual(len(v._load()), v.KEEP)
        rows = v.for_server([], []).split(",")
        self.assertEqual((len(rows), rows[-1][:7]), (v.SEND, "msg0059"))


if __name__ == "__main__":
    unittest.main()
