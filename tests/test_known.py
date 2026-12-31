"""Known problems (known.py), the black Morpho windows (consoles.py) and the question to the RD service (rdstate.py)."""
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import consoles  # noqa: E402
import known  # noqa: E402
import rdstate  # noqa: E402

WT, OLD = consoles.CLASSES


class Windows(unittest.TestCase):
    def test_only_the_two_morpho_programs(self):
        for t in (r"C:\IdemiaL1RdService\RDService\RDServiceL1.exe", r"C:\MorphoAgent\MorphoAgent.exe"):
            self.assertTrue(consoles.is_ours(t, WT) and consoles.is_ours(t, OLD))
            self.assertFalse(consoles.is_ours(t, "Notepad"))
        for t in ("", "Windows PowerShell", r"C:\MorphoAgent\MorphoAgent.exe - my work", r"C:\Windows\System32\cmd.exe",
                  r"Administrator: C:\MorphoAgent\MorphoAgent.exe"):
            self.assertFalse(consoles.is_ours(t, WT), t)


class Switch(unittest.TestCase):
    def test_update_list(self):
        on = known.allowed
        self.assertTrue(on({}, "a", "X") and on(None, "a", "X") and on({"known_problems": {"a": "rm -rf"}}, "a", "X"))
        self.assertFalse(on({"known_problems": {"a": {"on": False}}}, "a", "X"))
        for raw, want in ({}, False), ({"known_problems": {"black-windows": {}}}, False), ({"known_problems": {"black-windows": {"on": True}}}, True):
            self.assertEqual(on(raw, "black-windows", "X"), want)          # only when the list says so
        only = {"known_problems": {"a": {"only": ["1a68z559"]}}}
        self.assertTrue(on(only, "a", "1A68Z559") and on(only, "b", "X"))
        self.assertFalse(on(only, "a", "X"))


class Keeper(unittest.TestCase):
    def setUp(self):
        self.t, self.there, self.helps, self.busy, self.told, self.repairs = 0.0, True, True, False, [], 0

        def repair():
            self.repairs += 1
            self.there = not self.helps
            return self.helps
        self.p = known.Problem("a", "A", lambda: self.there, repair)
        self.k = known.Keeper([self.p], lambda pid: True, lambda: not self.busy, lambda p, ok: self.told.append(ok), lambda: self.t)

    def run_for(self, s):
        for _ in range(int(s / 5)):
            self.t += 5
            self.k.tick()

    def test_repaired_at_the_second_look(self):
        self.k.tick()
        self.assertEqual(self.repairs, 0)
        self.run_for(600)
        self.assertEqual((self.repairs, self.told), (1, [True]))

    def test_nothing_on_a_healthy_pc_or_while_busy(self):
        self.there = False
        self.run_for(600)
        self.there = self.busy = True
        self.run_for(600)
        self.assertEqual(self.repairs, 0)

    def test_stops_when_it_does_not_help(self):
        self.helps = False
        self.run_for(20 * 3600)
        self.assertEqual((self.repairs, self.told), (known.MAX_FAILS, [False]))

    def test_an_error_does_not_stop_the_others(self):
        other = known.Problem("b", "B", mock.Mock(side_effect=OSError), lambda: True)
        self.k.problems.insert(0, other)
        self.run_for(60)
        self.assertEqual(self.repairs, 1)


class Once(unittest.TestCase):
    """The RD service is restarted one time after the update, and only when nobody works."""

    def go(self, idle=(100,), says=("READY",), opened=(False,), used=True, there="", log="", cert=True, bank=True, source="online"):
        f = Path(tempfile.mkdtemp()) / "once"
        if there:
            f.write_text(there)
        app = mock.Mock(busy=False)
        app.manifest.source = source
        (f.parent / "bc_cloud.log").write_text(log, "utf-8")
        old = f.parent / "certdata"
        if cert:
            old.write_text("x")
        win = mock.Mock()
        win.state.return_value, win.msi_running.return_value = known.sw.RUNNING, False
        seq = lambda v: mock.Mock(side_effect=list(v) + [v[-1]] * 20)  # noqa: E731
        waits = mock.Mock(side_effect=[None] * 10 + [SystemExit])
        with mock.patch.object(known, "ONCE_FILE", f), mock.patch.object(known.rdstate, "state", seq(says)), \
                mock.patch.object(known.kiosk, "in_use", seq(opened)), mock.patch.object(known.auth, "queue_event"), \
                mock.patch.object(known.up, "my_devices", return_value=set()), mock.patch.object(known.up, "ROOT", f.parent), \
                mock.patch.object(known.sw, "wanted_services", return_value=[("l1rd", known.morphocert.SERVICE)] if used else []), \
                mock.patch.object(known.up, "LOGS", f.parent), mock.patch.object(known.morphocert, "FILES", (old,)), \
                mock.patch.object(known.morphocert, "for_this_bank", lambda: bank), mock.patch.object(known, "restart_rd", return_value="READY") as r:
            try:
                known.once(app, win, seq(idle), waits)
            except SystemExit:
                pass
            self.renewed = r.call_args and r.call_args.kwargs.get("how") is known.morphocert.renew
            return r.call_count, waits.call_count, f.exists()

    def test_once(self):
        self.assertEqual(self.go(), (1, 1, True))
        self.assertEqual(self.go(there=json.dumps({"version": known.up.APP_VERSION})), (0, 0, True))
        for old in ('{"version": "1.2"}', "[]", "x"):                # the next update, or a damaged file
            self.assertEqual(self.go(there=old), (1, 1, True))

    def test_waits_for_a_quiet_moment(self):
        self.assertEqual(self.go(idle=(0, 5, 59, 60)), (1, 4, True))
        self.assertEqual(self.go(says=("USED", "USED", "READY")), (1, 3, True))
        self.assertEqual(self.go(opened=(True, False)), (1, 2, True))
        self.assertEqual(self.go(idle=(0,)), (0, 11, False))

    def test_new_certdata_only_where_25_9_46_was(self):
        had = "INFO self-update: 25.9.46 -> C:\\x, starting it"
        for kw, want in (({"log": had}, True), ({"log": "self-update: 25.9.48 works"}, True), ({}, False), ({"log": "self-update: 25.9.49 works"}, False),
                         ({"log": "self-update: 25.9.41 -> x\nself-update: 25.9.48 -> x"}, False), ({"log": had, "bank": False}, False),
                         ({"log": had, "cert": False}, False), ({"log": had, "there": '{"version": "25.9.48.0"}'}, False)):
            self.assertEqual(self.go(**kw), (1, 1, True), kw)
            self.assertEqual(self.renewed, want, kw)
        self.assertEqual(self.go(log=had, source="cache"), (0, 11, False))       # no internet: later

    def test_not_without_a_morpho(self):
        self.assertEqual(self.go(used=False), (0, 11, False))


class FingerHelp(unittest.TestCase):
    def help(self, before, after, there=True):
        with mock.patch.object(known, "IS_WINDOWS", True), mock.patch.object(known.up, "service_exists", lambda n: there), \
                mock.patch.object(known.rdstate, "state", lambda *a: before), mock.patch.object(known.auth, "queue_event"), \
                mock.patch.object(known, "restart_rd", return_value=after) as r:
            return known.finger_help()[0], r.called

    def test_steps(self):
        known._restarted = -1e9
        self.assertEqual(self.help("", "", False), ("missing", False))
        self.assertEqual(self.help("NOTREADY", "NOTREADY"), ("cable", True))
        self.assertEqual(self.help("USED", "READY"), ("done", True))
        self.assertEqual(self.help("READY", "READY"), ("ready", False))      # restarted just now: the certificate is next
        known._restarted = -1e9
        self.assertEqual(self.help("READY", "READY"), ("done", True))


class Ask(unittest.TestCase):
    def serve(self, body):
        class H(BaseHTTPRequestHandler):
            def do_RDSERVICE(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        s = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s.server_port

    def test_answers(self):
        mantra = self.serve(b'<RDService status="READY" info="Mantra Authentication"></RDService>')
        morpho = self.serve(b'<?xml version="1.0"?>\n<RDService status="NOTREADY" info="IDEMIA_L1_RDSERVICE">\n <Interface id="CAPTURE"/></RDService>')
        for ports, want in (((mantra,), ""), ((mantra, morpho), "NOTREADY"), ((1,), "")):
            with mock.patch.object(rdstate, "PORTS", ports), mock.patch.object(rdstate, "_known", None):
                self.assertEqual(rdstate.state(2), want)


if __name__ == "__main__":
    unittest.main()
