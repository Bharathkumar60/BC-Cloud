"""When BC Cloud asks for stars, and what it sends."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rating  # noqa: E402

DAY = 86400
T0 = 1_800_000_000


class Due(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.keep = rating.FILE, rating.OLD_FILE, rating.up.ROOT
        rating.FILE, rating.OLD_FILE, rating.up.ROOT = d / "rating.json", d / "last_rating.txt", d
        rating._memory.clear()

    def tearDown(self):
        rating.FILE, rating.OLD_FILE, rating.up.ROOT = self.keep
        rating._memory.clear()

    def test_first_time_after_an_installation(self):
        self.assertFalse(rating.due("A", now=T0))
        self.assertTrue(rating.due("A", True, now=T0))

    def test_no_stars_once_a_day_until_given(self):
        self.assertFalse(rating.due("A", now=T0 + DAY / 2, since=T0))     # a new PC: not in the first day
        self.assertTrue(rating.due("A", now=T0 + DAY, since=T0))
        for day in range(1, 30):
            t = T0 + day * DAY
            self.assertTrue(rating.due("A", now=t, since=T0))
            rating.asked("A", t)
            rating._memory.clear()
            self.assertTrue(rating.no_stars("A"))
            self.assertFalse(rating.due("A", True, t + DAY - 60, since=T0))
        rating.save("A", 3, T0 + 30 * DAY)
        rating.asked("A", T0 + 36 * DAY)                                  # asked again after 1-4 stars: they stay
        self.assertFalse(rating.no_stars("A"))
        self.assertFalse(rating.due("A", now=T0 + 31 * DAY, since=T0))
        self.assertTrue(rating.due("A", now=T0 + 35 * DAY, since=T0))

    def test_low_stars_every_5_days_until_5(self):
        for stars in (1, 2, 3, 4):
            rating.save("A", stars, T0)
            self.assertFalse(rating.due("A", True, T0 + 4 * DAY))
            self.assertTrue(rating.due("A", False, T0 + 5 * DAY))
        rating.save("A", 5, T0)
        self.assertFalse(rating.due("A", True, T0 + 500 * DAY))

    def test_kept_on_disk_for_each_user(self):
        rating.save("A", 5, T0)
        rating.save("B", 1, T0)
        rating._memory.clear()
        self.assertFalse(rating.due("A", False, T0 + 9 * DAY))
        self.assertTrue(rating.due("B", False, T0 + 9 * DAY))

    def test_card_of_an_older_version(self):
        rating.OLD_FILE.write_text(str(T0))
        self.assertFalse(rating.due("A", True, T0 + DAY))
        self.assertTrue(rating.due("A", False, T0 + 6 * DAY))

    def test_wrong_clock_and_broken_file(self):
        rating.save("A", 2, T0 + 900 * DAY)
        self.assertTrue(rating.due("A", False, T0))
        rating._memory.clear()
        for bad in ("[]", "{", json.dumps({"A": 3}), json.dumps({"A": {"stars": None, "t": 1}})):
            rating.FILE.write_text(bad)
            self.assertFalse(rating.due("A", False, T0), bad)

    def test_disk_that_cannot_be_written(self):
        rating.FILE = rating.up.ROOT                      # a folder: writing fails
        rating.save("A", 2, T0)
        self.assertFalse(rating.due("A", True, T0 + DAY))


class Detail(unittest.TestCase):
    def test_one_line(self):
        self.assertEqual(rating.detail(["BC Cloud is slow", "Hard to understand"], " a\n b "), "BC Cloud is slow, Hard to understand: a b")
        self.assertEqual(rating.detail([], "x"), "x")
        self.assertEqual(rating.detail(["Something else"], " \n"), "Something else")
        self.assertEqual(len(rating.detail([], "y" * 900)), rating.MAX_TEXT)


if __name__ == "__main__":
    unittest.main()
