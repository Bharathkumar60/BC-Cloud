"""The passbook printer check asks the same question as BOB PeriServices and never hangs on a silent printer."""
import os
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import checks  # noqa: E402
import plqprinter as plq  # noqa: E402

EPSON = r"\\?\usb#vid_04b8&pid_0001#x"


class Port:
    def __init__(self, model="PLQ-35", answers=()):
        self.model, self.answers, self.sent, self.closed = model, list(answers), [], False

    def device_id(self):
        return f"\0\x20MFG:EPSON;CMD:ESCPL2;MDL:{self.model};CLS:PRINTER;".encode()

    def write(self, data):
        self.sent.append(data)

    def read(self, seconds):
        return self.answers.pop(0) if self.answers else b""

    def close(self):
        self.closed = True


def busy(code):
    def open_port(_path):
        e = OSError("busy")
        e.winerror = code
        raise e
    return open_port


class Printer(unittest.TestCase):
    def test_pr2(self):
        p = Port(answers=[b"", b"\x1b", b"r0"])                    # the answer can come in pieces
        self.assertEqual(plq.look([EPSON], lambda _: p), plq.READY)
        self.assertEqual((p.sent, p.closed), ([b"\x1bj"], True))

    def test_escp2(self):
        for answers in ([], [b"\x1bx0"]):
            p = Port(answers=answers)
            self.assertEqual(plq.ask(p, 0.2), plq.NOT_PR2)
            self.assertEqual(p.sent, [b"\x1bj", b"\0"])

    def test_not_connected(self):
        self.assertEqual(plq.look([]), plq.NOT_FOUND)
        other = Port("L3250 Series")
        self.assertEqual(plq.look([EPSON], lambda _: other), plq.NOT_FOUND)
        self.assertEqual((other.sent, other.closed), ([], True))   # nothing is sent to another printer

    def test_in_use(self):
        self.assertEqual(plq.look([EPSON], busy(5)), plq.IN_USE)
        self.assertEqual(plq.look([r"\\?\usb#vid_03f0&pid_1#x"], busy(5)), plq.NOT_FOUND)
        self.assertEqual(plq.look([EPSON], busy(2)), plq.NOT_FOUND)

    def test_rows(self):
        real = plq.look
        try:
            for got, state in ((plq.READY, "ok"), (plq.NOT_FOUND, "warn"), (plq.IN_USE, "warn"), (plq.NOT_PR2, "bad")):
                plq.look = lambda got=got: got
                self.assertEqual(checks.passbook_printer()["state"], state)
        finally:
            plq.look = real

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_windows_device_list(self):
        self.assertIsInstance(plq._usb_printers(), list)
        self.assertEqual(plq.look(), plq.NOT_FOUND)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_windows_read_and_write(self):
        """The real Windows calls, with a pipe in the place of the printer: one that answers and one that says nothing."""
        import _winapi
        for answer, want in ((b"\x1br0", plq.READY), (b"", plq.NOT_PR2)):
            path = rf"\\.\pipe\bc-cloud-plq-{os.getpid()}-{len(answer)}"
            server = _winapi.CreateNamedPipe(path, 3, 0, 1, 256, 256, 0, 0)
            got = []

            def printer(server=server, answer=answer, got=got):
                got.append(_winapi.ReadFile(server, 2)[0])
                if answer:
                    _winapi.WriteFile(server, answer)
            port = plq._Port(path)
            t = threading.Thread(target=printer, daemon=True)
            t.start()
            start = time.monotonic()
            self.assertEqual(plq.ask(port, 1), want)
            self.assertLess(time.monotonic() - start, 5)
            t.join(5)
            self.assertEqual(got, [b"\x1bj"])
            self.assertEqual(port.device_id(), b"")
            port.close()
            _winapi.CloseHandle(server)


if __name__ == "__main__":
    unittest.main()
