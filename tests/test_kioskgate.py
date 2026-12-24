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
    {"id": "ch341", "name": "GPS Driver", "url": "https://x/g.zip", "detect_driver_inf": "ch341ser.inf"},
    {"id": "periservices", "name": "SBI PeriServices", "url": "https://x/p.msi"},
    {"id": "l1rd", "name": "Morpho", "brand": "Morpho", "url": "https://x/m.exe", **FP},
    {"id": "morphoagent", "name": "MorphoAgent", "brand": "Morpho", "url": "https://x/b.exe", **FP},
    {"id": "mantra-l1rd", "name": "Mantra", "brand": "Mantra", "url": "https://x/a.exe", **FP}]}, "x").packages
PERI, MORPHO, MANTRA, AGENT = "PinpadService", "Idemia_L1RD_Service", "MantraMFS110AVDM", "MORPHO_Agent_Service"
MORPHO_IDS = {"l1rd", "morphoagent"}


class Win:
    def __init__(self, **states):
        self.states = states

    def state(self, name):
        return self.states.get(name, 0)


def look(chosen=None, installed=("ch341",), pkgs=PKGS, **states):
    rd = [n for n in states if n not in (PERI, AGENT)]
    return [(n.state, [p.id for p in n.pkgs], n.services) for n in
            kg.needs(pkgs, chosen, lambda p: p.id in installed, Win(**states), rd)]


ASK = ("ask", [], [])


class Needs(unittest.TestCase):
    def test_nothing_installed(self):
        self.assertEqual(look(MORPHO_IDS, installed=()), [("missing", [i], []) for i in
                                                          ("ch341", "periservices", "l1rd", "morphoagent")])

    def test_all_running(self):
        self.assertEqual(look(MORPHO_IDS, **{PERI: sw.RUNNING, MORPHO: sw.RUNNING, AGENT: sw.RUNNING}), [])
        self.assertEqual(look({"mantra-l1rd"}, **{PERI: sw.RUNNING, MANTRA: sw.RUNNING}), [])

    def test_gps_driver_is_a_must(self):
        self.assertEqual(look({"mantra-l1rd"}, installed=(), **{PERI: sw.RUNNING, MANTRA: sw.RUNNING}),
                         [("missing", ["ch341"], [])])

    def test_stopped(self):
        self.assertEqual(look(MORPHO_IDS, **{PERI: sw.STOPPED, MORPHO: sw.STOPPED, AGENT: sw.STOPPED}),
                         [("stopped", ["periservices"], [PERI]), ("stopped", ["l1rd"], [MORPHO]),
                          ("stopped", ["morphoagent"], [AGENT])])

    def test_no_fingerprint_device_does_not_open(self):
        for chosen in (None, set(), {"tvs-speed40plus"}):
            self.assertEqual(look(chosen, **{PERI: sw.RUNNING}), [ASK])

    def test_another_makers_rd_service_is_enough(self):
        for chosen in (None, set(), MORPHO_IDS):
            self.assertEqual(look(chosen, **{PERI: sw.RUNNING, "ACPL_L1_RDSERVICE": sw.RUNNING}), [])
        self.assertEqual(look(MORPHO_IDS, **{PERI: sw.RUNNING, "ACPL_L1_RDSERVICE": sw.STOPPED}),
                         [("stopped", [], ["ACPL_L1_RDSERVICE"])])

    def test_software_without_a_download_never_blocks(self):
        import copy
        pkgs = copy.deepcopy(PKGS)
        for p in pkgs:
            p.url = ""
        self.assertEqual(look(MORPHO_IDS, installed=(), pkgs=pkgs), [])

    def test_only_the_chosen_ones_service_is_started(self):
        self.assertEqual(look({"mantra-l1rd"}, **{PERI: sw.RUNNING, MORPHO: sw.STOPPED, MANTRA: sw.STOPPED}),
                         [("stopped", ["mantra-l1rd"], [MANTRA])])

    def test_gps(self):
        gps, no = PKGS[0], up.Status(PKGS[0], "", "Not installed")
        for drivers, usb, want in (({"ch341ser.inf": "3.8"}, [], True), ({"hp.inf": "1"}, [], False),
                                   ({"hp.inf": "1", "ser2pl64.inf": "3"}, [], True), ({}, [], True),
                                   ({"hp.inf": "1"}, ["USB\\VID_1546&PID_01A7\\5&1"], True),
                                   ({"hp.inf": "1"}, ["USB\\VID_079B&PID_0047\\1"], False)):
            with mock.patch.object(up, "driver_store", return_value=drivers), \
                    mock.patch.object(device_serial, "usb_ids", return_value=usb):
                self.assertIs(kg.gps_ready(gps, no), want, (drivers, usb))
        self.assertTrue(kg.gps_ready(gps, up.Status(gps, "3.8", "Up to date")))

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

    def test_kiosk_opens_without_morphoagent_when_switched_off(self):
        win = Win(**{PERI: sw.RUNNING, MORPHO: sw.RUNNING, AGENT: sw.STOPPED})
        for raw, want in (({}, ["MorphoAgent"]), ({"morphoagent_auto": True}, ["MorphoAgent"]),
                          ({"morphoagent_auto": False}, [])):
            app = mock.Mock(manifest=up.Manifest(raw, PKGS, [], {}, "x"), statuses={"ch341": mock.Mock(installed="1")})
            gate = kg.Gate(app, {}, lambda: True, win)
            with mock.patch.object(up, "list_installed_apps", return_value=[]), \
                    mock.patch.object(up, "my_devices", return_value=MORPHO_IDS), \
                    mock.patch.object(kg, "rd_services", return_value=[MORPHO]):
                self.assertEqual([n.name for n in gate._look()], want, raw)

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
    def test_the_fingerprint_device_is_not_read(self):
        """RD, 24 Dec 2026: BC Cloud must not read the Morpho serial number."""
        self.assertFalse(hasattr(device_serial, "current") or hasattr(device_serial, "find"))
        source = (Path(kg.__file__).parent / "bc_cloud.py").read_text("utf-8")
        self.assertNotIn("device_serial", source)


class Bank(unittest.TestCase):
    def test_only_sbi_ko_codes(self):
        self.assertTrue(kg.for_bank("SBI") and kg.for_bank("sbi ") and kg.for_bank(""))
        self.assertFalse(any(kg.for_bank(b) for b in ("BOB", "PNB", "IDBI", "BOI", "INDIAN BANK")))


if __name__ == "__main__":
    unittest.main()
