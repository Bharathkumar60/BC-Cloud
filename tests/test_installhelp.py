"""Why an installation failed, the second try, and what is sent to the admin (installhelp.py, devices.py)."""
import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import devices  # noqa: E402
import installhelp as ih  # noqa: E402
import updater as up  # noqa: E402

ZIP = up.Package.from_dict({"id": "ch341", "name": "GPS", "version": "1", "url": "https://h/a.zip", "install_cmd": ["x"]})
MSI = dataclasses.replace(ZIP, id="peri", url="https://h/a.msi")
INNO = dataclasses.replace(ZIP, id="l1rd", url="https://h/a.exe", installer_type="inno")
BAD, GOOD = up.Result(False, "Installer returned code 1", code=1), up.Result(True, "Installed 1")


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        for target, value in ((up, dict(LOGS=self.dir, DOWNLOADS=self.dir)),
                              (ih, dict(RESTART_FILE=self.dir / "r.json", _online=lambda url: True, _boot_time=lambda: 1000.0,
                                        free_bytes=lambda: 50 * 10 ** 9, missing_devices=lambda p: []))):
            p = mock.patch.multiple(target, **value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(ih.time, "sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)

    def go(self, pkg, *results, log="", there=""):
        self.calls, self.fresh = 0, []
        p = mock.patch.object(up, "package_status", lambda p, apps=None: up.Status(p, there, "x"))
        p.start()
        self.addCleanup(p.stop)

        def update(pkg, *a, **k):
            self.calls += 1
            self.fresh.append(bool(k["reinstall"]))
            if log:
                with open(self.dir / f"{pkg.id}-install.log", "a", encoding="utf-8") as f:
                    f.write(log)
            return results[min(self.calls, len(results)) - 1]
        with mock.patch.object(up, "update_package", update):
            return ih.install(pkg)


class Install(Base):
    def test_good_the_first_time(self):
        o = self.go(ZIP, GOOD)
        self.assertEqual((o.result.ok, o.detail, self.calls), (True, "", 1))

    def test_second_try_helps_and_the_admin_hears_why(self):
        o = self.go(ZIP, BAD, GOOD)
        self.assertTrue(o.result.ok)
        self.assertIn("second try", o.detail)
        self.assertIn("code 1", o.detail)

    def test_two_tries_and_no_more(self):
        o = self.go(ZIP, BAD, log="pnputil /add-driver: 1\nThe driver is not in Windows\n")
        self.assertEqual((o.reason, self.calls), ("failed", 2))
        for part in ("Setup failed", "code 1", "2 tries", "The driver is not in Windows"):
            self.assertIn(part, o.detail)
        self.assertEqual(o.detail.count("not in Windows"), 1)            # only the lines of the last try

    def test_no_second_try_where_it_cannot_help(self):
        for pkg, r, reason in ((MSI, up.Result(False, "x", code=1603), "failed"), (MSI, up.Result(False, "x", code=1618), "busy"),
                               (MSI, up.Result(False, "x", code=-1), "timeout"), (MSI, up.Result(False, "x", code=1625), "blocked"),
                               (INNO, up.Result(False, "x", code=8), "restart"), (ZIP, up.Result(False, "[WinError 225]", code=225), "blocked"),
                               (ZIP, up.Result(False, "x", True, 1), "restart"),
                               (ZIP, up.Result(False, "Download failed: timed out"), "download")):
            o = self.go(pkg, r)
            self.assertEqual((o.reason, self.calls), (reason, 1), r)
            self.assertEqual(o.advice, ih.REASONS[reason][1])

    def test_second_try_is_a_clean_one(self):
        peri = dataclasses.replace(MSI, id="periservices")
        for pkg, r in ((ZIP, BAD), (ZIP, up.Result(False, "x", code=-1)), (peri, up.Result(False, "x", code=1603))):
            self.assertTrue(self.go(pkg, r, GOOD).result.ok)
            self.assertEqual(self.fresh, [False, True])

    def test_an_old_version_that_may_work_is_not_wiped(self):
        self.go(ZIP, BAD, GOOD, there="1.0")
        self.assertEqual(self.fresh, [False, False])
        self.go(ZIP, up.Result(False, "Old version is still installed after uninstall"), GOOD, there="1.0")
        self.assertEqual(self.fresh, [False, True])

    def test_fingerprint_software_is_never_wiped_by_itself(self):
        self.assertFalse({"l1rd", "morphoagent", "mantra-l1rd"} & ih.FRESH)
        self.assertTrue({"ch341", "periservices"} <= ih.FRESH)

    def test_fingerprint_software_is_not_tried_again_by_itself(self):
        self.assertEqual((self.go(INNO, BAD, GOOD).reason, self.calls), ("failed", 1))

    def test_inno_5_is_not_access_denied(self):
        self.assertEqual(ih.why(INNO, up.Result(False, "x", code=5)), "failed")
        self.assertEqual(ih.why(ZIP, up.Result(False, "x", code=5)), "blocked")

    def test_powershell_scripts_blocked_by_policy(self):
        o = self.go(ZIP, BAD, log="File install.ps1 cannot be loaded because running scripts is disabled on this system.\n")
        self.assertEqual((o.reason, self.calls), ("blocked", 1))

    def test_no_internet_and_full_disk_do_not_start(self):
        with mock.patch.object(ih, "_online", lambda url: False):
            o = self.go(ZIP, GOOD)
            self.assertEqual((o.reason, self.calls), ("offline", 0))
            (self.dir / up._safe_filename(ZIP)).write_text("x")          # already downloaded: no internet needed
            self.assertTrue(self.go(ZIP, GOOD).result.ok)
        with mock.patch.object(ih, "free_bytes", lambda: 10 ** 8):
            self.assertEqual((self.go(ZIP, GOOD).reason, self.calls), ("disk", 0))

    def test_restart_is_remembered_until_windows_starts_again(self):
        self.go(ZIP, up.Result(True, "Installed", True))
        self.assertTrue(ih.restart_pending())
        with mock.patch.object(ih, "_boot_time", lambda: 9000.0):
            self.assertFalse(ih.restart_pending())

    def test_never_raises(self):
        with mock.patch.object(ih, "before", side_effect=ValueError("odd")):
            self.assertEqual(ih.install(ZIP).reason, "failed")


class Log(Base):
    def test_nothing_private(self):
        for line, gone in (("Error in C:\\Users\\Ravi Kumar\\AppData\\x.dll", "Ravi"), ("error 9876543210 x", "9876543210"),
                           ("failed 1234 5678 9012", "5678"), ("failed for ravi@gmail.com", "ravi")):
            self.assertNotIn(gone, ih.clean(line))
        self.assertIn("0x80070005", ih.clean("failed 0x80070005"))
        (self.dir / "ch341-install.log").write_text("error password=abc\nUser Name: x failed\nreal error here\n")
        self.assertEqual(ih.log_lines(ZIP, 0), ["real error here"])

    def test_msi_log(self):
        text = "Property(S): MOBILE = Error 1234\r\nAction start\r\nError 1714. The older version cannot be removed.\r\n" \
               "Action ended 10:00:00: RemoveExistingProducts. Return value 3.\r\n" \
               "MSI (s) (58:E0) [10:50:27:356]: Product: Peri -- Error 1714. The older version cannot be removed.\r\n"
        (self.dir / "peri-install.log").write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
        self.assertEqual(ih.log_lines(MSI, 0), ["Error 1714. The older version cannot be removed.",
                                                "Action ended 10:00:00: RemoveExistingProducts. Return value 3."])

    def test_old_log_is_not_taken(self):
        (self.dir / "ch341-install.log").write_text("error of yesterday\n")
        self.assertEqual(ih.log_lines(ZIP, 9e12), [])


class Devices(unittest.TestCase):
    HUB = r"USB\ROOT_HUB30\4&1"

    def look(self, ids, *usb, printers=()):
        return devices.look(set(ids), [self.HUB, *usb], list(printers))

    def test_morpho_is_left_alone(self):
        self.assertEqual(self.look({"l1rd", "morphoagent"}, r"USB\VID_225D&PID_0009\1"), {})
        self.assertEqual(self.look({"l1rd", "ch341"}), {"gps": False})

    @mock.patch.object(devices, "OFF", set())
    def test_each_device(self):
        ids = {"l1rd", "mantra-l1rd", "mantra-iris", "ch341", "tvs-speed40plus", "ingenico-move2500"}
        self.assertEqual(set(self.look(ids).values()), {False})
        for usb, d in ((r"USB\VID_079B&PID_0047\1", "morpho"), (r"USB\VID_225D&PID_0009\1", "morpho"), (r"USB\VID_2C0F&PID_1205\1", "mantra"),
                       (r"USB\VID_2C0F&PID_2100\1", "iris"), (r"USB\VID_1A86&PID_7523\5&1", "gps"), (r"USB\VID_1546&PID_01A7\1", "gps"),
                       (r"USB\VID_3509&PID_C170\1", "printer"), (r"USB\VID_0B00&PID_0060\1", "atm"), (r"USB\VID_079B&PID_0028\1", "atm")):
            self.assertEqual([k for k, on in self.look(ids, usb).items() if on], [d], usb)

    def test_epson(self):
        plq, inkjet = r"USB\VID_04B8&PID_0202\A", r"USB\VID_04B8&PID_1100\B"
        self.assertTrue(self.look({"epson-plq20"}, plq)["printer"])
        self.assertFalse(self.look({"epson-plq20"}, inkjet, printers=[r"USBPRINT\EPSONL3210_Series\7"])["printer"])
        self.assertTrue(self.look({"epson-plq35"}, inkjet, plq, printers=[r"USBPRINT\EPSONL3210_Series\7", r"USBPRINT\EPSONPLQ-35\7"])["printer"])

    def test_unknown_is_not_reported_as_unplugged(self):
        self.assertEqual(devices.look({"ch341"}, [], []), {})
        self.assertEqual(devices.for_server({"morpho": True, "gps": False}), "morpho:1,gps:0")

    def test_every_device_package_has_a_name(self):
        known = {p["id"] for p in json.loads((ROOT / "config/manifest-v2.json").read_text("utf-8"))["packages"]}
        self.assertLessEqual(set(devices.OF), known)


class Steps(unittest.TestCase):
    def test_the_installation_counts_its_steps(self):
        said = ["Checking installed version", "Downloading", "Stopping related services", "Removing old version 1.2",
                "Removing old files and services", "Installing new version", "Retrying installation", "Verifying"]
        self.assertEqual([ih.steps_done(m) for m in said], [None, None, 0, 1, 1, 2, 2, 3])
        source = Path(up.__file__).read_text("utf-8")
        for m in said:                                   # the words of update_package()
            self.assertIn(f'"{m.replace("1.2", "")}', source)


if __name__ == "__main__":
    unittest.main()
