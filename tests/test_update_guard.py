import tempfile
import unittest
from pathlib import Path

import updater as up


class Watch(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.exe, self.alive = self.d / "BC Cloud.exe", self.d / "alive.txt"
        self.exe.write_text("x")
        self.t = 1000.0

    def run_(self, step=lambda t: None, pids=lambda n: {5}):
        def sleep(s):
            self.t += s
            step(self.t)
        return up.watch_new_exe(self.exe, 1000, self.alive, pids=pids, clock=lambda: self.t, sleep=sleep)

    def test_works(self):
        self.assertEqual(self.run_(lambda t: self.alive.write_text(f"{t:.0f} 5")), "")

    def test_slow_pc_is_left_alone(self):
        self.assertEqual(self.run_(lambda t: t > 1200 and self.alive.write_text(f"{t:.0f} 5")), "")

    def test_mark_of_the_old_one_does_not_count(self):
        self.alive.write_text("999 4")
        self.assertIn("ready", self.run_())
        self.assertGreaterEqual(self.t, 1300)

    def test_file_removed(self):
        self.assertIn("removed", self.run_(lambda t: self.exe.unlink(missing_ok=True)))
        self.assertLess(self.t, 1020)

    def test_ended(self):
        self.assertIn("stay open", self.run_(pids=lambda n: set()))

    def test_no_answer_from_windows_is_not_ended(self):
        self.assertIn("ready", self.run_(pids=lambda n: None))
