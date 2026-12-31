"""Tests for the User ID + password + PC lock client (auth.py) and message bookkeeping (lockui.py)."""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import updater as up  # noqa: E402
import auth  # noqa: E402
try:
    import tkinter  # noqa: F401
except ImportError:                      # Linux test box without Tk: lockui's bookkeeping needs no window
    import types
    fake = types.ModuleType("tkinter")
    fake.Frame = fake.Toplevel = fake.Tk = object
    fake.TclError = Exception
    fake.ttk = types.ModuleType("tkinter.ttk")
    fake.messagebox = types.ModuleType("tkinter.messagebox")
    sys.modules["tkinter"] = fake
    sys.modules["tkinter.ttk"] = fake.ttk
    sys.modules["tkinter.messagebox"] = fake.messagebox
import lockui  # noqa: E402

URL = "https://script.google.com/macros/s/TEST/exec"


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def reply(d):
    return mock.patch("urllib.request.urlopen", return_value=FakeResp(json.dumps(d).encode()))


class AuthTests(unittest.TestCase):
    def test_logout_request(self):
        s = auth.Session("t", "C1")
        with reply({"ok": True, "state": "w"}) as m:
            self.assertEqual(auth.logout_request(URL, s, "ask"), "w")
            sent = json.loads(m.call_args[0][0].data)
        self.assertEqual((sent["action"], sent["op"], sent["user_id"], sent["token"]), ("logout", "ask", "C1", "t"))
        with reply({"ok": False, "message": "Unknown action"}):           # the server does not know it yet
            with self.assertRaises(auth.AuthError) as e:
                auth.logout_request(URL, s, "ask")
            self.assertFalse(e.exception.relogin)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [mock.patch.object(up, "ROOT", root),
                        mock.patch.object(auth, "AUTH_FILE", root / "auth.json"),
                        mock.patch.object(auth, "LOCK_FILE", root / "lock.url"),
                        mock.patch.object(auth, "MESSAGES_FILE", root / "messages.json"),
                        mock.patch.object(lockui, "SEEN_FILE", root / "seen.json"),
                        mock.patch.object(auth, "LOGIN_MODE_FILE", root / "login_mode.txt")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_machine_id_is_hex_and_stable(self):
        a, b = auth.machine_id(), auth.machine_id()
        self.assertEqual(a, b)
        self.assertRegex(a, r"^[a-f0-9]{64}$")

    def test_lock_url_is_remembered(self):
        self.assertEqual(auth.lock_url({}), auth.BUILTIN_AUTH_URL)       # locked even before the list says so
        self.assertEqual(auth.lock_url({"auth_url": URL}), URL)
        self.assertEqual(auth.lock_url({}), URL)                       # removed from the list: still locked
        self.assertEqual(auth.lock_url({"auth_url": "https://evil.example/x"}), URL)

    def test_login_mode_always_and_daily(self):
        with reply({"ok": True, "token": "t" * 64, "user_id": "BC1"}):
            auth.login(URL, "BC1", "pw")
        self.assertEqual(auth.login_mode({}), "once")
        with reply({"ok": True, "user_id": "BC1"}):
            self.assertIsNotNone(auth.resume(URL)[0])                  # once: saved login is used
        auth.login_mode({"login_mode": "daily"})
        with reply({"ok": True, "user_id": "BC1"}):
            self.assertIsNotNone(auth.resume(URL)[0])                  # logged in today
        s = auth.load(); s.login_at -= 2 * 86400; auth.save(s)
        self.assertIsNone(auth.resume(URL)[0])                         # yesterday: ask again
        auth.login_mode({"login_mode": "always"})
        self.assertEqual(auth.login_mode({}), "always")                # remembered
        self.assertIsNone(auth.resume(URL)[0])
        self.assertIsNotNone(auth.load())                              # pop-ups keep the saved login

    def test_login_saves_session_and_messages(self):
        msgs = [{"id": "m1", "title": "Hi", "text": "Hello", "image": "", "date": "21-12-2026"}]
        with reply({"ok": True, "token": "t" * 64, "user_id": "BC10001", "name": "Ravi", "bank": "SBI",
                    "messages": msgs}) as m:
            s = auth.login(URL, " bc10001 ", "pw")
        sent = json.loads(m.call_args[0][0].data)
        self.assertEqual(sent["action"], "login")
        self.assertEqual(sent["user_id"], "bc10001")
        self.assertEqual(sent["machine_id"], auth.machine_id())
        self.assertEqual(s.user_id, "BC10001")
        self.assertEqual(auth.load().token, "t" * 64)
        self.assertEqual(auth.cached_messages(), [dict(msgs[0], style="full")])

    def test_admin_only_while_the_server_says_so(self):
        with reply({"ok": True, "token": "a" * 64, "user_id": "BC1", "admin": True}):
            s = auth.login(URL, "BC1", "default")
        self.assertTrue(s.admin and auth.load().admin)
        for answer in ({"admin": False}, {"admin": "yes"}, {}):
            s.admin = True
            with reply({"ok": True, **answer}):
                auth.verify(URL, s)
            self.assertFalse(s.admin or auth.load().admin, answer)

    def test_default_password_must_change(self):
        with reply({"ok": True, "token": "a" * 64, "user_id": "BC1", "must_change": True}):
            s = auth.login(URL, "BC1", "default")
        self.assertTrue(s.must_change)
        self.assertTrue(auth.load().must_change)
        with reply({"ok": True, "token": "b" * 64, "user_id": "BC1"}) as m:
            s = auth.change_password(URL, s, "mine123")
        sent = json.loads(m.call_args[0][0].data)
        self.assertEqual((sent["action"], sent["new_password"], sent["token"]), ("changepass", "mine123", "a" * 64))
        self.assertNotIn("old_password", sent)
        self.assertFalse(auth.load().must_change)
        self.assertEqual(auth.load().token, "b" * 64)

    def test_wrong_password_raises(self):
        with reply({"ok": False, "relogin": True, "message": "Wrong User ID or password"}):
            with self.assertRaises(auth.AuthError) as e:
                auth.login(URL, "BC1", "x")
        self.assertIn("Wrong", str(e.exception))
        self.assertIsNone(auth.load())

    def test_resume_blocked_logs_out(self):
        auth.save(auth.Session("tok", "BC1", last_ok=0))
        with reply({"ok": False, "relogin": True, "message": "This User ID is blocked."}):
            s, msg = auth.resume(URL)
        self.assertIsNone(s)
        self.assertIn("blocked", msg)
        self.assertIsNone(auth.load())

    def test_resume_offline_grace(self):
        import time
        import urllib.error
        auth.save(auth.Session("tok", "BC1", last_ok=time.time() - 3600))
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("no net")):
            s, _ = auth.resume(URL)
        self.assertIsNotNone(s)
        auth.save(auth.Session("tok", "BC1", last_ok=time.time() - 30 * 86400))
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("no net")):
            s, msg = auth.resume(URL)
        self.assertIsNone(s)
        self.assertIn("internet", msg)

    def test_session_from_other_pc_ignored(self):
        auth.save(auth.Session("tok", "BC1"))
        d = json.loads(auth.AUTH_FILE.read_text())
        d["machine_id"] = "0" * 64
        auth.AUTH_FILE.write_text(json.dumps(d))
        self.assertIsNone(auth.load())

    def test_unread_and_popped(self):
        msgs = [{"id": "a"}, {"id": "b"}]
        self.assertEqual(len(lockui.unread(msgs)), 2)
        lockui.mark([msgs[0]], seen=False, popped=True)
        self.assertEqual([m["id"] for m in lockui.not_popped(msgs)], ["b"])
        self.assertEqual(len(lockui.unread(msgs)), 2)
        lockui.mark(msgs)
        self.assertEqual(lockui.unread(msgs), [])


if __name__ == "__main__":
    unittest.main()


def test_trial_packages_and_my_devices(tmp_path, monkeypatch):
    import updater as up
    monkeypatch.setattr(up, "MY_DEVICES_FILE", tmp_path / "my.json")
    data = {"packages": [
        {"id": "req", "name": "Req", "url": "https://x/req.exe"},
        {"id": "prn", "name": "Printer", "required": False, "group": "Passbook printer",
         "trial_url": "https://x/p.zip", "testers": ["1A6813"]}]}
    m = up.parse_manifest(data, "x")
    up.apply_testers(m, "other")
    assert m.packages[1].url == ""
    m = up.parse_manifest(data, "x")
    up.apply_testers(m, "1a6813")
    assert m.packages[1].url == "https://x/p.zip"
    assert up.my_devices() is None
    up.save_my_devices(["prn"])
    assert up.my_devices() == {"prn"}
    assert up.wanted(m.packages[0], None, set())
    assert not up.wanted(m.packages[1], None, set())
    assert up.wanted(m.packages[1], None, {"prn"})


def test_report_queue(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "REPORT_QUEUE", tmp_path / "q.json")
    sent = []
    monkeypatch.setattr(auth, "_call", lambda url, body: sent.append(body) or {"ok": True})
    auth.queue_event("open", "BC Cloud", "1.0")
    auth.queue_event("install", "TVS", "1.2", ok=False, detail="code 1")
    s = auth.Session("tok", "1A6813", "AP")
    auth.flush_events(URL, s)
    assert sent and sent[0]["action"] == "report" and len(sent[0]["events"]) == 2
    assert sent[0]["events"][1]["ok"] is False
    assert json.loads((tmp_path / "q.json").read_text()) == []
