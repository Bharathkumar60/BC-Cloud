"""Cut-off installations go on, damaged software is found (repair.py); clean start of SBI Kiosk (kiosk.py)."""
import dataclasses
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kiosk  # noqa: E402
import repair  # noqa: E402
import svcwatch as sw  # noqa: E402
import updater as up  # noqa: E402

PERI = up.Package.from_dict({"id": "periservices", "name": "Peri", "version": "2", "url": "https://h/p.msi"})
MORPHO = dataclasses.replace(PERI, id="l1rd", name="Morpho")
PRINTER = dataclasses.replace(PERI, id="epson-plq50", name="PLQ")
ALL = [PERI, MORPHO, PRINTER]


def st(pkg, state="Not installed"):
    return up.Status(pkg, "" if state == "Not installed" else "2", state)


def states(**kw):
    return {p.id: st(p, kw.get(p.id.replace("-", "_"), "Not installed")) for p in ALL}


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        for target, value in ((up, dict(ROOT=self.dir, DOWNLOADS=self.dir / "d")),
                              (repair, dict(FILE=self.dir / "run.json", REPAIRED=self.dir / "rep.json", _suspect=set())),
                              (kiosk, dict(DIR=self.dir / "k", PROFILE=self.dir / "k" / "profile", _launched=-999.0,
                                           _grant_users=lambda p: None))):
            p = mock.patch.multiple(target, **value)
            p.start()
            self.addCleanup(p.stop)

    def plan(self, **kw):
        todo, fresh, gave_up = repair.plan(ALL, states(**kw))
        return [p.id for p in todo], fresh, [p.id for p in gave_up]


class CutOff(Base):
    def test_nothing_was_going_on(self):
        self.assertEqual(self.plan(), ([], set(), []))

    def test_finished_well_or_not_is_not_started_again(self):
        repair.begin([PERI, MORPHO], ())
        repair.finished("periservices")
        repair.finished("l1rd", "failed")
        self.assertEqual(self.plan(), ([], set(), []))

    def test_cut_while_downloading_goes_on_without_removing_anything(self):
        repair.begin([PERI], ())
        self.assertEqual(self.plan(), (["periservices"], set(), []))

    def test_cut_while_installing_is_installed_fresh_even_if_windows_lists_it(self):
        repair.begin([PERI], ())
        repair.changing("periservices")
        self.assertEqual(self.plan(periservices="Up to date"), (["periservices"], {"periservices"}, []))

    def test_morpho_is_not_wiped(self):
        repair.begin([MORPHO, PRINTER], ())
        repair.changing("l1rd")
        repair.changing("epson-plq50")
        self.assertEqual(self.plan(), (["l1rd", "epson-plq50"], set(), []))
        self.assertEqual(self.plan(l1rd="Up to date", epson_plq50="Up to date"), ([], set(), []))
        self.assertEqual(repair.left(), {})

    def test_reinstall_the_csp_asked_for_stays_a_reinstall(self):
        repair.begin([MORPHO], {"l1rd"})
        repair.changing("l1rd")
        self.assertEqual(self.plan(l1rd="Up to date"), (["l1rd"], {"l1rd"}, []))

    def test_not_for_ever(self):
        runs = 0
        repair.begin([PERI], ())
        repair.changing("periservices")
        while self.plan()[0]:
            repair.begin([PERI], {"periservices"})
            runs += 1
            self.assertLess(runs, 9)
        self.assertEqual(runs, repair.MAX_CUT)
        self.assertEqual(repair.left(), {})

    def test_no_internet_is_tried_again_later(self):
        for n in range(1, repair.MAX_NET + 1):
            repair.begin([PERI], ())
            repair.finished("periservices", "download")
            self.assertEqual(bool(self.plan()[0]), n < repair.MAX_NET)

    def test_another_bank_or_a_broken_file(self):
        repair.begin([dataclasses.replace(PERI, id="other")], ())
        self.assertEqual(self.plan(), ([], set(), []))
        repair.FILE.write_text("{broken")
        self.assertEqual(self.plan(), ([], set(), []))


class Damaged(Base):
    def look(self, gone, **kw):
        return repair.look(mock.Mock(packages=ALL), states(**kw), None, mock.Mock(gone=lambda n: n in gone))

    def test_twice_in_a_row_and_once_a_week(self):
        ok = dict(periservices="Up to date")
        self.assertEqual(self.look({"PinpadService"}, **ok), [])
        self.assertEqual(self.look({"PinpadService"}, **ok), ["periservices"])
        repair.note_repair("periservices")
        self.assertEqual(self.look({"PinpadService"}, **ok), [])

    def test_working_or_not_installed_or_only_one_service_gone(self):
        for gone, kw in ((set(), dict(periservices="Up to date")), ({"PinpadService"}, {}),
                         ({"MSO_SpUsb_Service"}, dict(l1rd="Up to date")), ({"PinpadService"}, dict(periservices="Update available"))):
            self.look(gone, **kw)
            self.assertEqual(self.look(gone, **kw), [])

    def test_program_of_a_service(self):
        for cmd in ("", r"\SystemRoot\System32\x.exe", r"System32\drivers\x.sys", "svchost.exe -k x"):
            self.assertFalse(sw.program_missing(cmd), cmd)
        with mock.patch.object(sw.os.path, "exists", lambda p: p in ("C:\\", r"C:\A b\c.exe")):
            self.assertFalse(sw.program_missing(r'"C:\A b\c.exe" -x'))
            self.assertFalse(sw.program_missing(r"C:\A b\c.exe -x"))
            self.assertTrue(sw.program_missing(r'"C:\A b\d.exe" -x'))
            self.assertTrue(sw.program_missing(r"C:\A b\d.exe"))
            self.assertFalse(sw.program_missing(r"Z:\d.exe"))


class CleanStart(Base):
    def session(self):
        kiosk.PROFILE.mkdir(parents=True, exist_ok=True)
        (kiosk.PROFILE / "Default" / "Network").mkdir(parents=True, exist_ok=True)
        (kiosk.PROFILE / "Default" / "Network" / "Cookies").write_text("sbi")

    def open(self, cfg=None):
        seen = []
        with mock.patch.object(kiosk, "_make_sure"), mock.patch.object(kiosk, "restart_l1") as rd, mock.patch.object(kiosk, "restart_peri") as peri:
            kiosk.handle_open(cfg or {"restart_l1": True, "restart_peri": True}, lambda: seen.append(kiosk._used()) or True)
        return seen, rd.call_count, peri.call_count

    def test_cookies_are_gone_before_the_window_opens(self):
        self.session()
        self.assertEqual(self.open(), ([False], 1, 1))
        self.session()                                        # closed and opened again at once
        self.assertEqual(self.open(), ([False], 1, 1))

    def test_a_file_that_cannot_be_deleted_does_not_keep_the_cookies(self):
        self.session()
        with mock.patch.object(kiosk.shutil, "rmtree"), mock.patch.object(kiosk.time, "sleep"):
            self.assertEqual(self.open()[0], [False])

    def test_a_window_that_did_not_come_is_opened_once_more(self):
        held = [True, False]                                  # the ending browser holds the new profile for a moment
        for said, lock, want in (("none", lambda: False, 1), ("no window", lambda: False, 0), ("", lambda: False, 0),
                                 ("none", lambda: bool(held) and held.pop(0), 1), ("none", lambda: True, 0)):
            launch = mock.Mock()
            with mock.patch.multiple(kiosk, _browser=lambda end: said, OPEN_WITHIN_S=0.6, STAYS_S=0.6, in_use=lock, clean=mock.Mock()):
                kiosk._make_sure(launch)
            self.assertEqual(launch.call_count, want, said)

    def test_a_window_closed_and_opened_again_at_once_is_watched_too(self):
        with mock.patch.object(kiosk, "_make_sure") as sure, mock.patch.object(kiosk, "restart_services"):
            for n in (1, 2, 3):
                self.session()
                kiosk.handle_open({}, lambda: True)
                time.sleep(0.1)
                self.assertEqual(sure.call_count, n)

    def test_an_open_window_is_left_alone(self):
        self.session()
        with mock.patch.object(kiosk, "in_use", lambda: True), mock.patch.object(kiosk, "end_without_window") as end:
            self.assertEqual(self.open(), ([True], 0, 0))
            self.assertEqual(end.call_count, 1)
            kiosk._launched = time.monotonic()
            self.open()
            self.assertEqual(end.call_count, 1)                # it is only starting

    def test_the_half_minute_check_does_not_disturb_a_starting_browser(self):
        self.session()
        kiosk._launched = time.monotonic()
        self.assertFalse(kiosk.clean())
        self.assertTrue(kiosk._used())

    def test_restart_can_be_switched_off(self):
        self.assertEqual(self.open({"restart_l1": True, "restart_peri": False})[1:], (1, 0))
        m = mock.Mock(raw={"kiosk_window": {"restart_l1": True}})
        self.assertFalse(kiosk.settings(m, "x")["restart_peri"])           # as up to 1.0.36
        m.raw["kiosk_window"]["restart_peri"] = True
        self.assertTrue(kiosk.settings(m, "x")["restart_peri"])


if __name__ == "__main__":
    unittest.main()
