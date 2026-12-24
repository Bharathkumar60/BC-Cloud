"""Leftover unpacked copies are cleared; copies in use or just starting are not. The update waits for a BC Cloud that is starting."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import updater as up


class RunDir(unittest.TestCase):
    def test_only_old_unused_copies_go(self):
        with tempfile.TemporaryDirectory() as t:
            run = Path(t)
            for name, age in (("_MEIold", 3600), ("_MEInew", 5), ("_MEIused", 3600), ("_MEIown", 3600)):
                d = run / name
                d.mkdir()
                (d / "python312.dll").write_text("x")
                (d / "base_library.zip").write_text("x")
                os.utime(d, (time.time() - age,) * 2)
            real = Path.unlink

            def unlink(p, *a, **k):
                if p.parent.name == "_MEIused":
                    raise PermissionError("in use")
                return real(p, *a, **k)
            with mock.patch.object(up, "RUN_DIR", run), mock.patch.object(Path, "unlink", unlink), \
                    mock.patch.object(up.sys, "_MEIPASS", str(run / "_MEIown"), create=True):
                up.clean_run_dir()
            self.assertEqual(sorted(p.name for p in run.iterdir()), ["_MEInew", "_MEIown", "_MEIused"])
            self.assertTrue((run / "_MEIused" / "base_library.zip").exists())

    def test_no_folder_yet(self):
        with mock.patch.object(up, "RUN_DIR", Path("/no/such/folder")):
            up.clean_run_dir()

    def test_spec_uses_the_same_folder(self):
        spec = (Path(up.__file__).parent / "BC_Cloud.spec").read_text("utf-8")
        self.assertIn("%PROGRAMDATA%\\BC Cloud\\" + up.RUN_DIR.name, spec)


class Wait(unittest.TestCase):
    def test_waits_until_alone(self):
        with mock.patch.object(up, "_other_pids", side_effect=[{5}, {5}, set()]) as o, mock.patch.object(up.time, "sleep"):
            self.assertTrue(up.wait_for_other_starts("BC Cloud.exe"))
        self.assertEqual(o.call_count, 3)

    def test_gives_up(self):
        with mock.patch.object(up, "_other_pids", return_value={5}), mock.patch.object(up.time, "sleep"):
            self.assertFalse(up.wait_for_other_starts("BC Cloud.exe", limit=-1))

    def test_own_processes_do_not_count(self):
        out = f'"BC Cloud.exe","{os.getpid()}","Console","1","9 K"\n"BC Cloud.exe","{os.getppid()}","Console","1","9 K"\n"BC Cloud.exe","999999","Console","1","9 K"\n'
        with mock.patch.object(up.subprocess, "run", return_value=mock.Mock(stdout=out)):
            self.assertEqual(up._other_pids("BC Cloud.exe"), {999999})


if __name__ == "__main__":
    unittest.main()
