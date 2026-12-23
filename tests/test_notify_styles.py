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

    def test_pieces(self):
        for t in ("short", "a  b ", "ప్రియమైన CSP లకు ఈ రోజు " * 9, "x" * 90):
            self.assertEqual("".join(ns._pieces(t)), t)
        self.assertLess(max(map(len, ns._pieces("word " * 50))), 32)

    def test_marks_match_the_admin_page(self):
        js = re.search(r"const MARK=\{(.*?)\};", (ROOT / "docs/admin.html").read_text("utf-8")).group(1)
        page = {k: v.encode().decode("unicode_escape") for k, v in re.findall(r"(\w+):'([^']+)'", js)}
        self.assertEqual(page, ns.MARKS)


if __name__ == "__main__":
    unittest.main()
