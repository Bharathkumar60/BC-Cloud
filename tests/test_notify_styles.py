import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import notifystyles as ns

ROOT = Path(__file__).resolve().parents[1]


class Styles(unittest.TestCase):
    def test_mark_round_trip(self):
        for style, mark in ns.MARKS.items():
            self.assertEqual(ns.decode([{"id": "1", "title": "Holiday" + mark}]),
                             [{"id": "1", "title": "Holiday", "style": style}])
        self.assertEqual(ns.split_title("🚨 సెలవు"), ("🚨 సెలవు", "full"))
        self.assertEqual(ns.split_title(""), ("", "full"))

    def test_only_a_picture(self):
        self.assertTrue(ns.image_only({"title": "Holiday", "text": " ", "image": "https://x/y.jpg"}))
        self.assertFalse(ns.image_only({"text": "Closed today", "image": "https://x/y.jpg"}))
        self.assertFalse(ns.image_only({"text": "", "image": ""}))

    def test_repeat(self):
        r = {"every": 15, "until": 1798050600}
        self.assertEqual(ns.repeat_of({"style": "top", "repeat": r}), (900, 1798050600))
        for m in ({"style": "popup", "repeat": r}, {"style": "top"}, {"style": "top", "repeat": {"every": 0, "until": 1}},
                  {"style": "bottom", "repeat": "x"}, {"style": "top", "image": "https://x", "repeat": r}):
            self.assertEqual(ns.repeat_of(m), (0, 0))

    def test_own_time(self):
        for style, secs, want in (("top", 5, 5), ("bottom", "660", 660), ("top", None, 60), ("top", 2, 60), ("top", "x", 60),
                                  ("top", 3601, 60), ("popup", 5, 30)):
            self.assertEqual(ns.seconds_of({"secs": secs}, style), want)
        self.assertEqual((ns.clock(59), ns.clock(660)), ("59", "11:00"))

    def test_skip_lasts_until_the_admin_sets_a_new_repeat(self):
        end = int(time.time()) + 600
        m = {"id": "a", "style": "top", "repeat": {"every": 1, "until": end}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ns, "SKIPS", Path(d) / "s.json"):
            self.assertFalse(ns.skipped(m))
            ns.skip(m)
            self.assertTrue(ns.skipped(m))
            self.assertFalse(ns.skipped(dict(m, repeat={"every": 1, "until": end + 60})))
            self.assertFalse(ns.skipped(dict(m, id="b")))

    def play(self, hours, *spec):
        """[(repeat minutes, seconds on screen)], all sent at once -> how often each came, as BC Cloud plays them."""
        end = 10 ** 9 + hours * 3600
        ms = [{"id": str(n), "style": "top", "repeat": {"every": e, "until": end}} for n, (e, _) in enumerate(spec)]
        at, count, now, free = {}, [0] * len(spec), 10 ** 9, 0
        with mock.patch.object(ns, "skipped", lambda m: False):
            while now < end:
                m = ns.next_repeat(ms, at, now) if now >= free else None
                if m:
                    n = int(m["id"])
                    count[n] += 1
                    free = now + spec[n][1]
                    at[m["id"]] = free                     # the wait starts when it has gone
                now += 5
        return count

    def test_every_repeat_gets_its_turn(self):
        a, b, c = self.play(24, (30, 60), (40, 60), (60, 60))
        self.assertGreaterEqual((a, b, c), (44, 33, 22))
        self.assertGreaterEqual(min(self.play(24, (30, 3600), (40, 60), (60, 60))), 11)      # one stays for an hour each time
        self.assertGreaterEqual(min(self.play(24, (1, 60), (1, 60), (60, 60))), 22)          # two that are always due
        self.assertGreaterEqual(min(self.play(24, (1, 3600), (1, 3600), (30, 60))), 10)

    def test_old_messages(self):
        now = time.time()
        self.assertFalse(ns.is_old({"id": "1"}))
        self.assertTrue(ns.is_old({"id": "1", "old": True}))
        self.assertFalse(ns.is_old({"repeat": {"every": 5, "until": now + 60}}))
        self.assertTrue(ns.is_old({"repeat": {"every": 5, "until": now - 60}}))

    def test_marks_match_the_admin_page(self):
        js = re.search(r"const MARK=\{(.*?)\};", (ROOT / "docs/admin.html").read_text("utf-8")).group(1)
        page = {k: v.encode().decode("unicode_escape") for k, v in re.findall(r"(\w+):'([^']+)'", js)}
        self.assertEqual(page, ns.MARKS)


if __name__ == "__main__":
    unittest.main()
