"""Every text on the screens must have a Telugu translation."""
import ast
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import lang  # noqa: E402

# methods and functions whose text is translated inside them -> which arguments
INSIDE = {"T": (0,), "heading": (0, 1), "button": (1,), "set_status": (0,), "ask": (0,), "_row": (0, 2), "_field": (1,)}
# pages that are no longer in the menu
OLD = {"show_updates", "show_kiosk_portals", "show_community", "show_device"}


def texts(node):
    """The texts an expression can give; a changing part becomes {}."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return ["".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)]
    if isinstance(node, ast.IfExp):
        return texts(node.body) + texts(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [t for v in node.values for t in texts(v)]
    return []


def used():
    for name in ("bc_cloud.py", "lockui.py", "checks.py", "kioskgate.py", "kioskask.py", "rating.py", "plqsetup.py", "dashboard.py"):
        tree = ast.parse((ROOT / name).read_text("utf-8"))
        skip = {id(n) for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name in OLD for n in ast.walk(f)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and id(n) not in skip:
                f = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                if f in ("heading", "button") and getattr(getattr(n.func, "value", None), "id", "") != "self":
                    continue                             # a Treeview heading, not ours
                for i in INSIDE.get(f, ()):
                    if i < len(n.args):
                        for t in texts(n.args[i]):
                            yield name, n.lineno, t


def dashboard_texts():
    """Every text given to Say(...), Card(...) and the buttons of the first page."""
    tree = ast.parse((ROOT / "dashboard.py").read_text("utf-8"))
    out = ["Our website", "VLE login", "Bank login"]
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("Say", "Card"):
            for a in ast.walk(n):
                if isinstance(a, (ast.Constant, ast.JoinedStr)):
                    out += [t for t in texts(a) if any(c.isupper() for c in t) and not t.endswith(": ") and t not in ("Morpho", "PeriServices", "Software", "Feedback")]
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("see", "again", "help_"):
            out += texts(n.value.elts[0])
    return out


class Telugu(unittest.TestCase):
    def tearDown(self):
        lang._now["lang"] = "en"
        lang._cache.clear()

    def test_nothing_is_missing(self):
        import bc_cloud
        import devices
        import installhelp
        import lockui
        import plqsetup
        import rating
        missing = []
        lang._now["lang"] = "te"
        every = list(used()) + [("NAV", 0, n) for _, n in bc_cloud.NAV] + [("status", 0, s) for s in bc_cloud.STATUS_TEXT.values()] + \
            [("notice", 0, t) for t in lockui.NoticeOverlay.LINES] + \
            [("reason", 0, t) for t in rating.REASONS] + [("installhelp", 0, r[1]) for r in installhelp.REASONS.values()] + \
            [("printer setup", 0, t) for t in (*plqsetup.SAY.values(), *plqsetup.STEPS, "Checking the printer…", "Your request for help is sent to the BC Cloud admin.")] + \
            [("devices", 0, n) for n in devices.NAMES.values() if n not in ("Morpho", "Mantra")] + \
            [("dashboard", 0, t) for t in dashboard_texts()] + \
            [("remoteinstall", 0, t) for t in ("Installing X", "You need not press anything. Do not switch off the PC until it ends.", "Installed",
             "Restart the PC once when your work is finished.", "You can go on with your work.", "Did not install",
             "BC Cloud support was told. You need not do anything.")] + \
            [("kioskask", 0, t) for t in ("Restart PeriServices and Morpho?", "Restart PeriServices?", "Restarting…", "Morpho is still not ready",
             "PeriServices is still not ready", "What is shown in red is not ready. The restart takes up to half a minute.",
             "SBI Kiosk opens by itself when everything is ready.", "Restart the PC when your work is finished. If it stays like this, tell BC Cloud support.",
             "Pull out the USB cable of the Morpho and plug it in again. SBI Kiosk opens when it is ready.", "Ready", "Not ready", "Looking…",
             "Yes, restart", "Look again", "No, open now", "Open now")] + \
            [("before installing", 0, t) for t in ("Checking this PC", "Before installing", "Did not install. Trying once more…", "Did not install. Removing what is left of it, then installing fresh…", "Waiting for another installation to finish…", "Connected",
             "Not connected", "Connected:", "Not connected:", "It goes on by itself in 1 minute.", "Windows is waiting for a restart. Restart the PC first, then install.",
             "Morpho is not plugged in. Connect its USB cable now.")]
        for file, line, text in every:
            sample = text.replace("{}", "7")
            for part in sample.split("\n"):
                if any(c.isalpha() for c in part) and lang.T(sample) == sample and lang.T(part) == part and \
                        lang.TELUGU.get(part) != part:
                    missing.append(f"{file}:{line}: {part}")
        self.assertEqual(missing, [])

    def test_placeholders_match(self):
        for en, te in lang.TELUGU.items():
            self.assertEqual(en.count("{}"), te.count("{}"), en)

    def test_changing_parts(self):
        lang._now["lang"] = "te"
        self.assertIn("1.2.3", lang.T("Removing old version 1.2.3…"))
        self.assertNotIn("Removing", lang.T("Removing old version 1.2.3…"))
        self.assertIn("Morpho", lang.T("Uninstall Morpho Agent from this PC?"))
        self.assertEqual(lang.T("something the server says"), "something the server says")
        self.assertNotIn("Continue", lang.T("Uninstall these from this PC?\n\n• A\n\nContinue?"))

    def test_english_is_unchanged(self):
        lang._now["lang"] = "en"
        self.assertEqual(lang.T("Settings"), "Settings")


class Versions(unittest.TestCase):
    """What came with each version is for the admin only: config/versions.json, shown on the Admin page, never in the app."""
    ROOT = Path(__file__).resolve().parents[1]
    LIST = json.loads((ROOT / "config/versions.json").read_text("utf-8"))["versions"]

    def test_this_version_is_on_top(self):
        import updater
        self.assertEqual(self.LIST[0]["version"], updater.DISPLAY_VERSION)

    def test_every_line_has_telugu(self):
        for v in self.LIST:
            self.assertTrue(v["en"] and all(v["en"]) and all(v["te"]), v["version"])
            self.assertEqual(len(v["en"]), len(v["te"]), v["version"])

    def test_the_app_does_not_carry_the_list(self):
        self.assertNotIn("versions.json", (self.ROOT / "BC_Cloud.spec").read_text("utf-8"))
        app = "".join(f.read_text("utf-8") for f in self.ROOT.glob("*.py"))
        self.assertEqual([t for v in self.LIST for t in v["en"] + v["te"] if t in app], [])


class DeviceDots(unittest.TestCase):
    def test_order(self):
        from types import SimpleNamespace as P
        import lockui
        soon, ready = P(id="a", name="A", brand="", url=""), P(id="b", name="B", brand="", url="x")
        self.assertEqual([c[0] for c in lockui.device_choices([soon, ready])], ["B", "A", "Not available"])
        m, n = P(id="m", name="M", brand="Morpho", url="x"), P(id="n", name="N", brand="Mantra", url="x")
        self.assertEqual([c[0] for c in lockui.device_choices([m, n])], ["Morpho", "Mantra", "Both", "Not available"])
        m.group = n.group = lockui.FINGERPRINT          # required: no way to say "I have none"
        self.assertEqual([c[0] for c in lockui.device_choices([m, n])], ["Morpho", "Mantra", "Both"])

    def test_only_the_connected_fingerprint_device(self):
        import lockui
        every = [("Morpho", ["m"], False), ("Mantra", ["n"], False), ("Both", ["m", "n"], False)]

        def dots(*a, **k):
            show, pick = lockui.finger_dots(every, *a, **k)
            return [c[0] for c in show], pick
        self.assertEqual(dots({"Morpho"}), (["Morpho"], "Morpho"))
        self.assertEqual(dots({"Morpho"}, "Both"), (["Morpho"], "Morpho"))          # both were clicked, one is there
        self.assertEqual(dots({"Mantra"}, "Morpho"), (["Mantra"], "Mantra"))
        self.assertEqual(dots({"Morpho", "Mantra"}), (["Morpho", "Mantra", "Both"], ""))
        self.assertEqual(dots({"Morpho", "Mantra"}, "Both"), (["Morpho", "Mantra", "Both"], "Both"))
        self.assertEqual(dots(set()), ([], ""))                                     # the CSP is asked to connect it
        self.assertEqual(dots(set(), "Both"), (["Both"], "Both"))                   # taken out: what was saved stays
        self.assertEqual(dots(set(), every=True), (["Morpho", "Mantra"], ""))       # "My device is not shown"
        self.assertEqual(dots({"Mantra"}, "Mantra", every=True), (["Morpho", "Mantra"], "Mantra"))
        self.assertEqual(dots(None, "Morpho"), (["Morpho", "Mantra", "Both"], "Morpho"))    # Windows did not say


if __name__ == "__main__":
    unittest.main()
