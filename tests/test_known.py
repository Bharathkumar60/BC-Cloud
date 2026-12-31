"""Known problems (known.py), the black Morpho windows (consoles.py) and the question to the RD service (rdstate.py)."""
import sys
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
        for raw, want in ({}, False), ({"known_problems": {"rd-silent": {}}}, False), ({"known_problems": {"rd-silent": {"on": True}}}, True):
            self.assertEqual(on(raw, "rd-silent", "X"), want)              # it asks the RD service: only when the list says so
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


class SilentService(unittest.TestCase):
    def setUp(self):
        self.t, self.says, self.runs = 0.0, "READY", True
        self.s = known.Silent(lambda: self.runs, lambda: self.says, lambda: self.t)

    def found(self, says, secs):
        self.says, out = says, False
        for _ in range(int(secs / 30)):
            self.t += 30
            out = self.s.found()
        return out

    def test_silent(self):
        self.assertFalse(self.found("", 3600))                  # it never answered here: left alone
        self.assertFalse(self.found("READY", 60) or self.found("USED", 600) or self.found("NOTREADY", 600))
        self.assertFalse(self.found("", 90))                    # one capture is never cut off
        self.assertTrue(self.found("", 90))
        self.runs = False
        self.assertFalse(self.found("", 600))                   # stopped: that is svcwatch's work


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
