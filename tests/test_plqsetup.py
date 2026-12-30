"""The question about the PR2 setting of the Epson PLQ-35: when it comes and what "I did it" does."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plqprinter as p  # noqa: E402
import plqsetup as s  # noqa: E402

DAY = 86400
T0 = 1_800_000_000


class Setup(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        for m in (mock.patch.object(s, "FILE", d / "plq35.json"), mock.patch.object(s.up, "ROOT", d),
                  mock.patch.object(s, "_memory", {})):
            m.start()
            self.addCleanup(m.stop)

    def test_once_a_day_and_three_times(self):
        for n in range(3):
            self.assertTrue(s.due(T0 + n * DAY))
            s.asked(T0 + n * DAY)
            self.assertFalse(s.due(T0 + n * DAY + 60))
        self.assertFalse(s.due(T0 + 30 * DAY))

    def test_never_again_when_right_also_after_a_restart(self):
        s.set_done()
        s._memory.clear()
        self.assertFalse(s.due(T0))
        s.installed_again()
        self.assertTrue(s.due(T0))

    def test_broken_file(self):
        for text in ("[]", "{", '{"asks": "x"}', '{"t": null}'):
            s.FILE.write_text(text, "utf-8")
            self.assertTrue(s.due(T0))
            s._memory.clear()

    def run_look(self, fn, answers, page=False):
        with mock.patch.object(p, "look", side_effect=answers) as look, mock.patch.object(s.kiosk, "in_use", return_value=page), \
                mock.patch.object(s.tools, "restart_services") as restart:
            return fn(), look.call_count, restart.call_count

    def test_not_pr2_only_when_said_twice(self):
        look = lambda: s.look(0)  # noqa: E731
        self.assertEqual(self.run_look(look, [p.NOT_PR2, p.READY]), (p.READY, 2, 0))
        self.assertEqual(self.run_look(look, [p.NOT_PR2, p.NOT_PR2]), (p.NOT_PR2, 2, 0))
        self.assertEqual(self.run_look(look, [p.READY]), (p.READY, 1, 0))

    def test_bank_page_open_is_left_alone(self):
        self.assertEqual(self.run_look(lambda: s.look(0), [], page=True), (p.IN_USE, 0, 0))
        self.assertEqual(self.run_look(s.check, [p.IN_USE], page=True), (p.IN_USE, 1, 0))

    def test_i_did_it_frees_the_printer_once(self):
        self.assertEqual(self.run_look(s.check, [p.IN_USE, p.READY]), (p.READY, 2, 1))
        self.assertEqual(self.run_look(s.check, [p.IN_USE, p.IN_USE]), (p.IN_USE, 2, 1))
        self.assertEqual(self.run_look(s.check, [p.NOT_PR2]), (p.NOT_PR2, 1, 0))

    def test_a_text_for_every_answer(self):
        self.assertEqual(set(s.SAY), {p.READY, p.NOT_FOUND, p.IN_USE, p.NOT_PR2})
        self.assertIn("PR2", s.STEPS[2])
        self.assertEqual(len(s.STEPS), 3)


if __name__ == "__main__":
    unittest.main()
