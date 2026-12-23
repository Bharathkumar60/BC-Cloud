import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import device_serial  # noqa: E402
import kiosk  # noqa: E402
import kioskgate as kg  # noqa: E402
import svcwatch as sw  # noqa: E402
import updater as up  # noqa: E402

FP = {"required": False, "group": "Fingerprint device"}
PKGS = up.parse_manifest({"packages": [
    {"id": "periservices", "name": "SBI PeriServices", "url": "https://x/p.msi"},
    {"id": "l1rd", "name": "Morpho", "brand": "Morpho", "url": "https://x/m.exe", **FP},
    {"id": "mantra-l1rd", "name": "Mantra", "brand": "Mantra", "url": "https://x/a.exe", **FP}]}, "x").packages
PERI, MORPHO, MANTRA = "PinpadService", "Idemia_L1RD_Service", "MantraMFS110AVDM"


class Win:
    def __init__(self, **states):
        self.states = states

    def state(self, name):
        return self.states.get(name, 0)


def look(chosen=None, asked=True, installed=(), rd=None, pkgs=PKGS, **states):
    rd = [n for n in states if n != PERI] if rd is None else rd
    return [(n.state, [p.id for p in n.pkgs], n.services) for n in
            kg.needs(pkgs, chosen, asked, lambda p: p.id in installed, Win(**states), rd)]


class Needs(unittest.TestCase):
    def test_nothing_installed(self):
        self.assertEqual(look({"l1rd"}), [("missing", ["periservices"], []), ("missing", ["l1rd"], [])])

    def test_all_running(self):
        self.assertEqual(look({"l1rd"}, **{PERI: sw.RUNNING, MORPHO: sw.RUNNING}), [])

    def test_stopped(self):
        self.assertEqual(look({"l1rd"}, **{PERI: sw.STOPPED, MORPHO: sw.STOPPED}),
                         [("stopped", [], [PERI]), ("stopped", [], [MORPHO])])

    def test_no_fingerprint_device(self):
        self.assertEqual(look(set(), **{PERI: sw.RUNNING}), [])

    def test_never_asked_about_the_fingerprint_device(self):
        self.assertEqual(look({"tvs-speed40plus"}, asked=False, **{PERI: sw.RUNNING}), [("ask", [], [])])

    def test_another_makers_rd_service_is_enough(self):
        self.assertEqual(look(None, asked=False, **{PERI: sw.RUNNING, "ACPL_L1_RDSERVICE": sw.RUNNING}), [])
        self.assertEqual(look({"l1rd"}, **{PERI: sw.RUNNING, "ACPL_L1_RDSERVICE": sw.STOPPED}),
                         [("stopped", [], ["ACPL_L1_RDSERVICE"])])

    def test_software_without_a_download_never_blocks(self):
        import copy
        pkgs = copy.deepcopy(PKGS)
        for p in pkgs:
            p.url = ""
        self.assertEqual(look({"l1rd"}, pkgs=pkgs), [])

    def test_only_the_chosen_ones_service_is_started(self):
        self.assertEqual(look({"mantra-l1rd"}, **{PERI: sw.RUNNING, MORPHO: sw.STOPPED, MANTRA: sw.STOPPED}),
                         [("stopped", [], [MANTRA])])

    def test_names_of_rd_services(self):
        for n in (MORPHO, MANTRA, "Morpholm_RDSrv", "ACPL_L1_RDSERVICE", "MantraRDService"):
            self.assertTrue(kg.RD_NAME.search(n), n)
        for t in ("Keyboard Service", "Windows Card Service", "Touch Keyboard and Handwriting Panel Service"):
            self.assertFalse(kg.RD_TITLE.search(t), t)


class Settings(unittest.TestCase):
    def test_switch_in_the_update_list(self):
        for raw, want in (({}, True), ({"need_services": True}, True), ({"need_services": False}, False)):
            m = up.Manifest({"kiosk_window": {"url": "https://x/", **raw}}, [], [], {}, "x")
            self.assertIs(kiosk.settings(m, "A")["need_services"], want)

    def test_answered_boxes_are_remembered(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(up, "MY_DEVICES_FILE", Path(d) / "m.json"), \
                mock.patch.object(up, "ROOT", Path(d)):
            self.assertFalse(up.device_asked("Fingerprint device"))
            up.save_my_devices(["prn"])
            self.assertFalse(up.device_asked("Fingerprint device"))
            up.save_my_devices([], {"Fingerprint device"})
            self.assertTrue(up.device_asked("Fingerprint device"))
            self.assertEqual(up.my_devices(), set())


class Serial(unittest.TestCase):
    def test_morpho(self):
        f = device_serial.find
        self.assertEqual(f([r"USB\ROOT_HUB30\4&1a", r"USB\VID_079B&PID_0047\293715913-2325I007910"]), "2325I007910")
        self.assertEqual(f([r"USB\VID_225D&PID_0009\2325I007910"]), "2325I007910")

    def test_never_a_doubtful_number(self):
        f = device_serial.find
        self.assertEqual(f([r"USB\VID_079B&PID_0047\5&2C0F&0&1", r"USB\VID_2C0F&PID_1205\2325I007910",
                            r"USB\VID_079B&PID_0047&MI_00\6&1&0&0000", r"USB\VID_1A86&PID_7523\123"]), "")
        self.assertEqual(device_serial.current(), "")


if __name__ == "__main__":
    unittest.main()
