import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import svcwatch as sw  # noqa: E402
import updater as up  # noqa: E402

M = up.parse_manifest({"packages": [
    {"id": "periservices", "name": "SBI PeriServices"},
    {"id": "l1rd", "name": "Morpho", "required": False, "group": "Fingerprint device", "brand": "Morpho"},
    {"id": "mantra-l1rd", "name": "Mantra", "required": False, "group": "Fingerprint device", "brand": "Mantra"},
    {"id": "prn", "name": "Printer", "required": False, "group": "Passbook printer"}]}, "x")


def have(*ids):
    return {p.id: up.Status(p, "1.0" if p.id in ids else "", "Up to date") for p in M.packages}


class FakeWindows:
    def __init__(self, **states):
        self.lost = set()
        self.states, self.off, self.msi, self.code, self.comes_up, self.calls = states, set(), False, 0, True, []

    def state(self, name):
        return self.states.get(name, 0)

    def disabled(self, name):
        return name in self.off

    def gone(self, name):
        return name in self.lost

    def msi_running(self):
        return self.msi

    def start(self, name):
        self.calls.append(name)
        if self.code == 0 and self.comes_up:
            self.states[name] = sw.RUNNING
        return self.code


class Wanted(unittest.TestCase):
    def ids(self, statuses, chosen):
        return {pid for pid, _ in sw.wanted_services(M, statuses, chosen)}

    def test_only_installed_and_chosen(self):
        both = have("periservices", "l1rd", "mantra-l1rd")
        self.assertEqual(self.ids(both, {"mantra-l1rd"}), {"periservices", "mantra-l1rd"})
        self.assertEqual(self.ids(both, {"l1rd", "prn"}), {"periservices", "l1rd"})
        self.assertEqual(self.ids(both, None), {"periservices", "l1rd", "mantra-l1rd"})
        self.assertEqual(self.ids(both, {"prn"}), {"periservices", "l1rd", "mantra-l1rd"})
        self.assertEqual(self.ids(have("l1rd"), {"l1rd"}), {"l1rd"})
        self.assertEqual(self.ids(have(), None), set())
        self.assertEqual(sw.wanted_services(None, {}, None), [])


AGENT = "MORPHO_Agent_Service"


class Leftover(unittest.TestCase):
    """The service an uninstall of MorphoAgent left behind without its key file."""

    def drop(self, installed="", lost=True, msi=False, **states):
        pkg = up.Package.from_dict({"id": "morphoagent", "name": "MorphoAgent", "kill_processes": ["MorphoAgent.exe"]})
        win = FakeWindows(**states)
        win.lost, win.msi = {AGENT} if lost else set(), msi
        with mock.patch.object(up, "delete_service") as delete, mock.patch.object(up, "run") as run:
            out = sw.drop_leftovers({"morphoagent": up.Status(pkg, installed, "")}, win)
        self.assertEqual([c.args[0] for c in delete.call_args_list], out)
        self.assertEqual(run.called, bool(out))
        return out

    def test_removed(self):
        self.assertEqual(self.drop(**{AGENT: sw.RUNNING}), [AGENT])
        self.assertEqual(self.drop(**{AGENT: sw.STOPPED}), [AGENT])

    def test_left_alone(self):
        self.assertEqual(self.drop(), [])                                                # no such service
        self.assertEqual(self.drop(lost=False, **{AGENT: sw.RUNNING}), [])               # it is complete
        self.assertEqual(self.drop(installed="1.11.23.616", **{AGENT: sw.RUNNING}), [])  # installed: Reinstall, not this
        self.assertEqual(self.drop(msi=True, **{AGENT: sw.RUNNING}), [])                 # something is being installed

    def test_key_file(self):
        have = {"C:\\", r"C:\M\s.exe", r"C:\M\MorphoAgent.exe"}
        with mock.patch.object(sw.os.path, "exists", have.__contains__):
            self.assertFalse(sw.program_missing(r"C:\M\s.exe"))
            self.assertTrue(sw.program_missing(r"C:\M\s.exe", sw.PARTS[AGENT]))
            have.add(r"C:\M\MorphoAgentserver.key")
            self.assertFalse(sw.program_missing(r'"C:\M\s.exe"', sw.PARTS[AGENT]))


class Watch(unittest.TestCase):
    def setUp(self):
        self.t, self.busy = 1000.0, False
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.flag = Path(self.dir.name) / "off.flag"
        p = mock.patch.object(sw.tools, "MORPHO_USB_OFF", self.flag)
        p.start()
        self.addCleanup(p.stop)

    def watcher(self, win, pid="periservices", name="S"):
        self.w = sw.Watcher(win, lambda: [(pid, name)], lambda: self.busy, clock=lambda: self.t)
        return self.w

    def go(self, seconds):
        for _ in range(int(seconds // sw.CHECK_EVERY_S)):
            self.w.tick()
            self.t += sw.CHECK_EVERY_S

    def test_stopped_service_is_started_within_seconds(self):
        win = FakeWindows(S=sw.STOPPED)
        self.watcher(win)
        self.go(15)
        self.assertEqual(win.calls, ["S"])
        self.go(120)
        self.assertEqual(win.calls, ["S"])

    def test_running_starting_and_missing_are_left_alone(self):
        for state in (sw.RUNNING, sw.START_PENDING, 3, 0):
            win = FakeWindows(S=state)
            self.watcher(win)
            self.go(120)
            self.assertEqual(win.calls, [])

    def test_failing_service_is_not_looped(self):
        win = FakeWindows(S=sw.STOPPED)
        win.comes_up = False
        self.watcher(win)
        self.go(3600)
        self.assertLessEqual(len(win.calls), 5)
        self.assertGreaterEqual(len(win.calls), 3)
        self.go(24 * 3600)
        self.assertLessEqual(len(win.calls), 55)

    def test_waits_start_over_after_a_healthy_time(self):
        win = FakeWindows(S=sw.STOPPED)
        self.watcher(win)
        self.go(15)
        self.go(sw.STABLE_AFTER_S + 30)
        win.states["S"] = sw.STOPPED
        self.go(15)
        self.assertEqual(win.calls, ["S", "S"])

    def test_nothing_while_installing(self):
        win = FakeWindows(S=sw.STOPPED)
        self.watcher(win)
        self.busy = True
        self.go(600)
        self.assertEqual(win.calls, [])
        self.busy = False
        self.w.tick()
        self.assertEqual(win.calls, [])            # not in the very moment the work ends
        self.go(20)
        self.assertEqual(win.calls, ["S"])

    def test_nothing_during_msi_or_when_disabled(self):
        win = FakeWindows(S=sw.STOPPED)
        win.msi = True
        self.watcher(win)
        self.go(60)
        win.msi, win.off = False, {"S"}
        self.go(60)
        self.assertEqual(win.calls, [])

    def test_morpho_left_alone_after_usb_disabled(self):
        self.flag.write_text("1")
        win = FakeWindows(S=sw.STOPPED)
        self.watcher(win, "l1rd")
        with mock.patch.object(sw.tools, "morpho_usb_enabled", return_value=False):
            self.go(60)
            self.assertEqual(win.calls, [])
            self.t += sw.USB_RECHECK_S
        with mock.patch.object(sw.tools, "morpho_usb_enabled", return_value=True):
            self.go(20)
        self.assertEqual(win.calls, ["S"])
        self.assertFalse(self.flag.exists())


if __name__ == "__main__":
    unittest.main()
