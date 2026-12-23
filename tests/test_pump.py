"""One event that fails must not stop BC Cloud from handling the later ones."""
import queue
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bc_cloud  # noqa: E402


class Pump(unittest.TestCase):
    def test_a_bad_event_does_not_stop_the_rest(self):
        app = mock.Mock(events=queue.Queue(), _alive_t=float("inf"))
        app._on_call.side_effect = lambda fn: fn()
        done = []
        app.events.put(("call", lambda: 1 / 0))
        app.events.put(("call", lambda: done.append(1)))
        with self.assertLogs(bc_cloud.up.log, "ERROR"):
            bc_cloud.App._pump(app)
        self.assertEqual(done, [1])
        app.after.assert_called_once()


if __name__ == "__main__":
    unittest.main()
