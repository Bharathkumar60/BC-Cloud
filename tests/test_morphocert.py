import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kiosk  # noqa: E402
import morphocert as mc  # noqa: E402
import tools  # noqa: E402
import updater as up  # noqa: E402

START = ["sc.exe", "start", mc.SERVICE]


class Certdata(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file = Path(d.name) / "IdemiaL1RdService" / "certdata"
        self.file.parent.mkdir()
        self.file.write_text("old")
        self.backup = Path(d.name) / "backup"
        self.cmds = []
        self.kiosk_open, self.sbi = False, True
        import hashlib
        for target, name, value in (
                (mc, "FILES", (self.file,)), (mc, "BACKUP", self.backup), (mc, "IS_WINDOWS", True),
                (mc, "for_this_bank", lambda: self.sbi),
                (mc, "SETUP_COPY", hashlib.sha256(b"old").hexdigest()), (mc.time, "sleep", lambda s: None),
                (mc, "is_setup_copy", lambda f=self.file, real=mc.is_setup_copy: real(f)),
                (up, "run", lambda cmd, timeout, **k: self.cmds.append(cmd) or 0), (up, "service_exists", lambda n: True),
                (kiosk, "in_use", lambda: self.kiosk_open)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def app(self, raw, source="online", busy=False):
        return mock.Mock(manifest=up.Manifest(raw, [], [], {}, source), busy=busy)

    def test_fix_moves_the_file_and_starts_the_service_again(self):
        self.assertTrue(mc.fix()[0])
        self.assertFalse(self.file.exists())
        self.assertEqual([f.read_text() for f in self.backup.iterdir()], ["old"])
        self.assertEqual(self.cmds[-1], START)
        self.assertFalse(mc.working.is_set())

    def test_not_while_a_kiosk_window_is_open(self):
        self.kiosk_open = True
        self.assertFalse(mc.fix()[0])
        self.assertFalse(mc.auto_tick(self.app({"morpho_certdata_auto": True})))
        self.assertTrue(self.file.exists())
        self.assertEqual(self.cmds, [])

    def test_service_starts_again_when_the_file_cannot_be_moved(self):
        with mock.patch.object(mc.shutil, "move", side_effect=PermissionError("in use")):
            self.assertFalse(mc.fix()[0])
        self.assertEqual(self.cmds[-1], START)
        self.assertFalse(mc.working.is_set())

    def test_by_itself_only_when_switched_on(self):
        for app in (self.app({}), self.app({"morpho_certdata_auto": False}), self.app({"morpho_certdata_auto": "yes"}),
                    self.app({"morpho_certdata_auto": True}, "cache"), self.app({"morpho_certdata_auto": True}, busy=True)):
            self.assertFalse(mc.auto_tick(app))
        self.assertEqual(self.cmds, [])
        self.assertTrue(mc.auto_tick(self.app({"morpho_certdata_auto": True})))
        self.assertFalse(self.file.exists())

    def test_a_file_the_rd_service_wrote_is_left_alone(self):
        self.file.write_text("new")
        self.assertFalse(mc.auto_tick(self.app({"morpho_certdata_auto": True})))
        mc.after_install()
        self.assertTrue(self.file.exists())
        self.assertEqual(self.cmds, [])

    def test_other_banks_are_left_alone(self):
        self.sbi = False
        mc.after_install()
        self.assertFalse(mc.auto_tick(self.app({"morpho_certdata_auto": True})))
        self.assertEqual(mc.set_aside(), [])
        self.assertTrue(self.file.exists())
        self.assertEqual(self.cmds, [])

    def test_after_an_installation(self):
        mc.after_install()
        self.assertFalse(self.file.exists())

    def test_deep_cleanup_removes_the_file_too(self):
        """certdata is a file; it was treated as a folder and stayed, while the message said it was removed."""
        done = subprocess.CompletedProcess([], 0, "SERVICE_NAME: x", "")
        with mock.patch.object(tools, "IS_WINDOWS", True), mock.patch.object(tools, "_run", return_value=done), \
                mock.patch.object(tools, "_ps", return_value=done):
            ok, msg = tools.morpho_deep_cleanup()
        self.assertTrue(ok)
        self.assertFalse(self.file.exists())
        self.assertIn(str(self.file), msg)


if __name__ == "__main__":
    unittest.main()
