"""Install now from the admin page (remoteinstall.py) and the question before SBI Kiosk opens (kioskask.py)."""
import dataclasses
import json
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_auth  # noqa: E402,F401 - a stand-in for tkinter where there is none
import auth  # noqa: E402
import installhelp  # noqa: E402
import kiosk  # noqa: E402
import kioskask  # noqa: E402
import remoteinstall as ri  # noqa: E402
import svcwatch as sw  # noqa: E402
import updater as up  # noqa: E402

PERI = up.Package.from_dict({"id": "periservices", "name": "Peri", "version": "1.1.84", "url": "https://h/p.msi"})
MORPHO = dataclasses.replace(PERI, id="l1rd", name="Morpho", required=False, default_on=True)
PRINTER = dataclasses.replace(PERI, id="epson-plq50", name="PLQ", required=False)
ALL = [PERI, MORPHO, PRINTER]


def states(**kw):
    out = {}
    for p in ALL:
        state = kw.get(p.id.replace("-", "_"), "Up to date")
        out[p.id] = up.Status(p, "" if state == "Not installed" else "1.1.80", state)
    return out


def ids(found):
    return [(p.id, k) for p, k in found]


class Needs(unittest.TestCase):
    def test_a_working_pc_needs_nothing(self):
        self.assertEqual(ri.needs(ALL, states(), {"l1rd"}), [])

    def test_missing_old_broken(self):
        st = states(periservices="Update available", l1rd="Not installed")
        self.assertEqual(ids(ri.needs(ALL, st, {"l1rd"})), [("periservices", "o"), ("l1rd", "m")])
        self.assertEqual(ri.for_server(ri.needs(ALL, st, {"l1rd"}), st), "periservices~o~1.1.80~1.1.84,l1rd~m~~1.1.84")
        self.assertEqual(ids(ri.needs(ALL, states(), set(), {"periservices", "l1rd"})),
                         [("periservices", "b")] if "periservices" in installhelp.FRESH else [])       # Morpho is never wiped

    def test_a_device_the_csp_does_not_have_is_not_needed(self):
        st = states(epson_plq50="Not installed", l1rd="Not installed")
        self.assertEqual(ri.needs(ALL, st, set()), [])
        self.assertEqual(ri.needs(ALL, st, None), [])            # never asked


class App:
    def __init__(self, st):
        self.statuses, self.busy, self.calls, self.said = st, False, [], []
        self.manifest = types.SimpleNamespace(source="online")
        self.gate = types.SimpleNamespace(lock=threading.Lock())
        self.bank, self.lock_on, self.update = "SBI", False, False

    def packages(self, bank=None): return ALL
    def bank_key(self): return "sbi"
    def bank_name(self): return self.bank
    def locked(self): return self.lock_on
    def updating(self): return self.update
    def flush_report(self): pass

    def run_install(self, pkgs, force, ask, quiet):
        self.busy = True
        self.calls.append(([p.id for p in pkgs], set(force), ask, quiet))


class Request(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.app = App(states(periservices="Update available"))
        self.events = []
        for p in (mock.patch.multiple(ri, FILE=Path(d.name) / "r.json", Note=mock.MagicMock()),
                  mock.patch.object(up, "ROOT", Path(d.name)),
                  mock.patch.object(up, "my_devices", lambda: {"l1rd"}),
                  mock.patch.object(auth, "install_request", "1"),
                  mock.patch.object(auth, "queue_event", lambda kind, item, ver, ok, note: self.events.append((item, ver, note))),
                  mock.patch.object(kiosk, "in_use", lambda: self.open), mock.patch.object(kiosk, "_launched", -999.0),
                  mock.patch.object(ri, "idle_seconds", lambda: self.idle)):
            p.start()
            self.addCleanup(p.stop)
        self.open, self.idle = False, ri.IDLE_S
        self.r = ri.Remote(self.app, {})

    def end(self, ok=True, reboot=False):
        self.app.busy = False
        if ok:
            self.app.statuses = states()
        self.r.finished([(PERI, installhelp.Outcome(up.Result(ok, "x", reboot=reboot), "" if ok else "blocked"))])

    def test_it_installs_only_what_is_needed_without_a_question(self):
        self.r.tick()
        self.assertEqual(self.app.calls, [(["periservices"], set(), False, True)])
        self.r.tick()                                            # still at it
        self.end()
        self.r.tick()
        self.assertEqual([e[1] for e in self.events], ["installing", "done"])
        self.assertEqual(len(self.app.calls), 1)

    def test_only_the_software_the_admin_chose(self):
        self.app.statuses = states(periservices="Update available", epson_plq50="Not installed")
        with mock.patch.object(auth, "install_only", ("epson-plq50",)):      # a printer the CSP never picked
            self.r.tick()
        self.assertEqual(self.app.calls, [(["epson-plq50"], set(), False, True)])

    def test_chosen_but_there_already_or_for_another_bank(self):
        with mock.patch.object(auth, "install_only", ("l1rd",)):
            self.r.tick()
        with mock.patch.object(auth, "install_only", ("pnb-iwinnac",)), mock.patch.object(auth, "install_request", "2"):
            self.r.tick()
        self.assertEqual(self.app.calls, [])
        self.assertEqual(self.events, [("1", "done", "It was installed already"), ("2", "failed", "This software is not for this bank")])

    def test_nothing_without_a_request(self):
        with mock.patch.object(auth, "install_request", ""):
            self.r.tick()
        self.assertEqual((self.app.calls, self.events), ([], []))

    def test_a_working_pc_is_left_alone(self):
        self.app.statuses = states()
        self.r.tick()
        self.assertEqual((self.app.calls, self.events), ([], [("1", "done", "")]))

    def test_it_waits_for_sbi_kiosk(self):
        self.open = True
        self.r.tick()
        self.r.tick()
        self.assertEqual((self.app.calls, self.events), ([], [("1", "waiting", "SBI Kiosk is open")]))
        self.open = False
        self.r.tick()
        self.assertEqual(len(self.app.calls), 1)

    def test_it_waits_while_sbi_kiosk_is_opening(self):
        with kiosk._opening:
            self.r.tick()
        self.assertEqual(self.app.calls, [])

    def test_it_waits_until_nobody_is_at_the_pc(self):          # SBI too: some work in the normal browser
        self.idle = 5
        self.r.tick()
        self.assertEqual(self.events, [("1", "waiting", "The CSP is using the PC")])
        self.idle = ri.IDLE_S
        self.r.tick()
        self.assertEqual(len(self.app.calls), 1)

    def test_not_now(self):
        for k, v in (("busy", True), ("lock_on", True), ("update", True), ("manifest", types.SimpleNamespace(source="cache"))):
            with mock.patch.object(self.app, k, v):
                self.r.tick()
        self.assertEqual((self.app.calls, self.events), ([], []))

    def test_a_failure_is_told_and_not_tried_for_ever(self):
        self.r.tick()
        self.end(ok=False)
        for _ in range(3):
            self.r.tick()
        self.assertEqual([e[1] for e in self.events], ["installing", "failed"])
        self.assertEqual(len(self.app.calls), 1)
        with mock.patch.object(auth, "install_request", "2"):    # asked again
            self.r.tick()
        self.assertEqual(len(self.app.calls), 2)

    def test_the_pc_was_switched_off_in_the_middle(self):
        for _ in range(ri.MAX_TRIES):
            self.r.tick()
            self.app.busy = False
            self.r = ri.Remote(self.app, {})                     # BC Cloud starts again
        self.assertEqual(len(self.app.calls), ri.MAX_TRIES)
        self.r.tick()
        self.assertEqual((len(self.app.calls), self.events[-1][1]), (ri.MAX_TRIES, "failed"))

    def test_another_installation_is_not_ours(self):
        self.end()
        self.assertEqual(self.events, [])


class Win:
    def __init__(self, s): self.s = s
    def state(self, name): return self.s


class Question(unittest.TestCase):
    """What the CSP is asked, and what is restarted."""
    def setUp(self):
        self.shown, self.restarts, self.morpho = [], [], "READY"
        self.win = Win(sw.RUNNING)
        self.reply = {}
        app = types.SimpleNamespace(statuses=states(), events=self)
        self.ask = kioskask.Ask(app, {}, self.win)
        for p in (mock.patch.object(up, "my_devices", lambda: self.chosen), mock.patch.object(kioskask.rdstate, "state", lambda t: self.morpho),
                  mock.patch.object(kiosk, "restart_services", self.restart),
                  mock.patch.multiple(kioskask, ASK_S=0.3, READY_S=0.5, UNPLUGGED_S=0.2, TICKS_S=0, STARTED_S=0.5)):
            p.start()
            self.addCleanup(p.stop)
        self.chosen, self.after = {"l1rd"}, "READY"

    def restart(self, cfg):
        self.restarts.append((cfg.get("restart_l1"), cfg.get("restart_peri")))
        self.morpho, self.win.s = self.after, sw.RUNNING

    def put(self, e):                                            # app.events
        fn, args = e[1], e[2:]
        if fn == self.ask.show:
            self.shown.append(args[0])
            if args[0] in self.reply:
                self.ask._press(self.reply[args[0]])

    def run_(self, started=(), **cfg):
        t = time.monotonic()
        self.ask.before(list(started))({"ask_restart": True, **cfg})
        self.assertLess(time.monotonic() - t, 6)

    def test_all_is_well_no_question_no_restart(self):
        for s in ("READY", "USED", ""):
            self.morpho = s
            self.run_(restart_l1=True, restart_peri=True)
        self.assertEqual((self.shown, self.restarts), ([], []))

    def test_not_ready_and_yes(self):
        self.morpho, self.reply = "NOTREADY", {"ask": "restart"}
        self.run_()
        self.assertEqual((self.shown, self.restarts), (["ask", "wait", "wait"], [(True, True)]))

    def test_after_the_restart_it_waits_until_the_service_answers(self):
        self.morpho, self.after, self.reply = "NOTREADY", "", {"ask": "restart"}
        threading.Timer(0.4, lambda: setattr(self, "morpho", "READY")).start()
        kioskask.READY_S = 3
        t = time.monotonic()
        self.run_()
        self.assertGreater(time.monotonic() - t, 0.4)

    def test_not_ready_and_no(self):
        self.morpho, self.reply = "NOTREADY", {"ask": "open"}
        self.run_()
        self.assertEqual((self.shown, self.restarts), (["ask"], []))

    def test_nobody_answers(self):
        self.morpho = "NOTREADY"
        self.run_()
        self.assertEqual((self.shown, self.restarts), (["ask"], []))

    def test_still_not_ready_it_opens_by_itself(self):
        for after in ("NOTREADY", ""):
            self.morpho, self.after, self.reply, self.restarts = "NOTREADY", after, {"ask": "restart"}, []
            self.run_()
            self.assertEqual(len(self.restarts), 1, after)

    def test_close_while_it_restarts(self):
        self.morpho, self.after, self.reply = "NOTREADY", "", {"ask": "restart", "wait": "open"}
        kioskask.READY_S = 30
        self.run_()

    def test_periservices_stopped(self):
        self.win.s, self.reply = sw.STOPPED, {"ask": "restart"}
        self.run_()
        self.assertEqual(self.restarts, [(True, True)])

    def test_mantra_or_no_morpho_is_not_asked_about(self):
        self.morpho = "NOTREADY"
        for self.chosen in ({"mantra-l1rd"}, {"l1rd", "mantra-l1rd"}, set()):
            self.run_()
        self.assertEqual(self.shown, [])

    def test_a_fault_does_not_keep_sbi_kiosk_closed(self):
        with mock.patch.object(kioskask, "look", side_effect=OSError):
            self.run_()

    def test_asked_at_every_opening(self):
        for s, answer, want in (("READY", "open", []), ("READY", "restart", [(True, True)]), ("", "restart", [(True, True)])):
            self.morpho, self.reply, self.shown, self.restarts = s, {"ask": answer}, [], []
            self.run_(ask_always=True, restart_l1=True, restart_peri=True)
            self.assertEqual((self.shown[0], self.restarts), ("ask", want), s)

    def test_asked_at_every_opening_nobody_answers(self):
        self.run_(ask_always=True, restart_l1=True)
        self.assertEqual((self.shown, self.restarts), (["ask"], []))

    def test_nothing_to_restart_is_not_asked_about(self):
        self.chosen, self.win.s = set(), None
        self.run_(ask_always=True)
        self.assertEqual(self.shown, [])

    def test_cookies_are_cleared_whatever_the_csp_answers(self):
        for answer in ("open", "restart"):
            self.reply, order = {"ask": answer}, []
            with mock.patch.multiple(kiosk, _launched=-999.0, _make_sure=mock.Mock(), in_use=lambda: False,
                                     clean=lambda opening=False: order.append("cookies")):
                kiosk.handle_open({"ask_restart": True, "ask_always": True}, lambda: order.append("open") or True, self.ask.before([]))
            self.assertEqual(order, ["cookies", "open"], answer)

    def test_the_live_list_never_restarts_without_asking(self):
        raw = json.loads((Path(__file__).resolve().parents[1] / "config/manifest-v2.json").read_text("utf-8"))
        k = kiosk.settings(mock.Mock(raw=raw), "x")
        self.assertEqual([k[i] for i in ("restart_l1", "restart_peri", "ask_restart", "ask_always")], [False, False, True, True])

    def test_switched_off_in_the_update_list(self):
        self.morpho = "NOTREADY"
        self.run_(ask_restart=False, restart_l1=True)
        self.assertEqual((self.shown, self.restarts), ([], [(True, None)]))
        self.assertFalse(kiosk.settings(mock.Mock(raw={"kiosk_window": {"restart_l1": True}}), "x")["ask_restart"])     # off by itself


if __name__ == "__main__":
    unittest.main()
