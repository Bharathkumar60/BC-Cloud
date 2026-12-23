import re
import unittest
from pathlib import Path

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

    def test_marks_match_the_admin_page(self):
        js = re.search(r"const MARK=\{(.*?)\};", (ROOT / "docs/admin.html").read_text("utf-8")).group(1)
        page = {k: v.encode().decode("unicode_escape") for k, v in re.findall(r"(\w+):'([^']+)'", js)}
        self.assertEqual(page, ns.MARKS)


if __name__ == "__main__":
    unittest.main()
