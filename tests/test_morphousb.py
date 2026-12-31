"""The Morpho is plugged in but not connected (morphousb.py), and a BC Cloud for a few User IDs only (updater.apply_app_test)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import morphousb as mu  # noqa: E402
import updater as up  # noqa: E402


class Lost(unittest.TestCase):
    def setUp(self):
        self.t, self.now, self.says, self.uses, self.restarts = 0.0, [0], "READY", True, 0

        def restart():
            self.restarts += 1
            return "READY"
        self.l = mu.Lost(lambda: self.uses, restart, lambda: self.now, lambda: self.says, lambda: self.t)
        p = mock.patch.object(mu.tools, "MORPHO_USB_OFF", Path(tempfile.mkdtemp()) / "off")
        p.start()
        self.addCleanup(p.stop)

    def look(self, secs=0):
        self.t += secs
        return self.l.found()

    def test_what_works_or_is_not_there_is_left_alone(self):
        self.assertFalse(self.look() or self.look(600))
        self.now, self.says = None, "NOTREADY"                   # no Morpho is plugged in
        self.assertFalse(self.look() or self.look(600))
        self.now, self.uses = [28], False                        # this PC does not work with a Morpho
        self.assertFalse(self.look())

    def test_error_in_windows(self):
        self.now = [28]
        self.assertTrue(self.look())
        with mock.patch.object(mu, "connect", return_value=True):
            self.assertTrue(self.l.repair())
        self.assertEqual(self.restarts, 0)                       # READY at once: the service is not restarted
        with mock.patch.object(mu, "connect", return_value=False):
            self.look()
            self.assertFalse(self.l.repair())

    def test_not_ready_needs_time(self):
        self.says = "NOTREADY"
        self.assertFalse(self.look() or self.look(60))
        self.says = "USED"
        self.assertFalse(self.look(30))                          # the time starts again
        self.says = "NOTREADY"
        self.assertFalse(self.look(30) or self.look(100))
        self.assertTrue(self.look(30))
        with mock.patch.object(mu, "reset") as r:
            self.assertTrue(self.l.repair())
        self.assertTrue(r.called and self.restarts == 1)

    def test_switched_off_by_hand(self):
        self.now = [mu.DISABLED]
        self.assertFalse(self.look() or mu.broken(self.now))
        self.now = [28]
        mu.tools.MORPHO_USB_OFF.write_text("1")
        self.assertFalse(self.look())


class Steps(unittest.TestCase):
    def go(self, helps):
        """helps: the step after which Windows shows no error."""
        done, state = [], [[43]]

        def step(name):
            def run():
                done.append(name)
                if name == helps:
                    state[0] = [0]
            return run
        with mock.patch.multiple(mu, errors=lambda: state[0], _look_for_devices=step("look"), _off_and_on=step("off"), _driver_again=step("driver")):
            return mu.connect(0), done

    def test_stops_when_it_helped(self):
        self.assertEqual(self.go("look"), (True, ["look"]))
        self.assertEqual(self.go("off"), (True, ["look", "off"]))
        self.assertEqual(self.go("driver"), (True, ["look", "off", "driver"]))
        self.assertEqual(self.go("nothing"), (False, ["look", "off", "driver", "off"]))

    def test_the_serial_number_is_never_logged(self):
        src = Path(mu.__file__).read_text("utf-8")
        for line in src.splitlines():
            if "log." in line:
                self.assertNotIn("name", line)


class OnlyForTesters(unittest.TestCase):
    T = {"testers": ["1a6813"], "version": "25.9.46", "display": "1.0.37", "url": "https://x/a.exe", "sha256": "a" * 64}

    def app(self, uid, **change):
        m = up.parse_manifest({"app": {"version": "25.9.41", "url": "https://x/old.exe", "sha256": "b" * 64}, "app_test": {**self.T, **change}}, "online")
        up.apply_testers(m, uid)
        return m.app["version"]

    def tearDown(self):
        up._tester = ""

    def test_only_this_id(self):
        self.assertEqual(self.app(" 1A6813 "), "25.9.46")
        for uid in ("1A68131", "1A681", "BC10001", "", None):
            self.assertEqual(self.app(uid), "25.9.41", uid)

    def test_a_mistake_or_an_old_one_changes_nothing(self):
        for change in ({"testers": "1A6813"}, {"testers": []}, {"testers": ["*"]}, {"url": "http://x/a.exe"}, {"sha256": "abc"}, {"version": ""},
                       {"version": "25.9.41"}, {"version": "25.9.40"}):
            self.assertEqual(self.app("1A6813", **change), "25.9.41", change)

    def test_the_download_reads_the_list_again_for_the_same_id(self):
        raw = {"app": {"version": "25.9.41", "url": "https://x/old.exe", "sha256": "b" * 64}, "app_test": dict(self.T, version="99.0.1")}
        got = []
        with mock.patch.object(up, "load_manifest", lambda *a: up.parse_manifest(raw, "online")), \
                mock.patch.object(up, "download", lambda p, *a: got.append((p.version, p.url)) or Path("x")):
            m = up.parse_manifest(raw, "online")
            up.apply_testers(m, "1A6813")
            up._download_app(m)
            up.apply_testers(m, "OTHER")
            self.assertEqual(up._download_app(up.parse_manifest(raw, "online")), (None, None))
        self.assertEqual(got, [("99.0.1", "https://x/a.exe")])


if __name__ == "__main__":
    unittest.main()
