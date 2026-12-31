"""Every bank's colours: all there, readable, and really different from each other."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import palette  # noqa: E402


def light(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Palette(unittest.TestCase):
    def test_same_names(self):
        for bank, colours in palette.BANKS.items():
            self.assertEqual(set(colours), set(palette.SBI), bank)

    def test_readable(self):
        for bank, c in palette.BANKS.items():
            for text, back in (("white", "navy"), ("white", "nav_on"), ("white", "blue"), ("white", "blue2"),
                               ("blue", "white"), ("blue", "tint"), ("navy", "tint"), ("hero_text", "hero"),
                               ("text", "hero"), ("text", "note"), ("nav_text", "navy"),
                               ("white", "nav_box"), ("green_text", "white"), ("red_text", "red_bg"),
                               ("orange_text", "orange_bg"), ("muted", "white"), ("muted", "red_bg")):
                need = 3 if text == "nav_text" else 4.2 if back == "tint" else 4.5
                self.assertGreaterEqual(contrast(c[text], c[back]), need, f"{bank}: {text} on {back}")

    def test_every_bank_looks_different(self):
        looks = [c["blue"] for c in palette.BANKS.values()]
        self.assertEqual(len(set(looks)), len(looks))

    def test_one_menu_for_every_bank(self):
        self.assertEqual({(c["navy"], c["nav_on"], c["nav_box"]) for c in palette.BANKS.values()}, {("#0B2A55", "#18549C", "#1F3D6B")})

    def test_unknown_bank(self):
        self.assertIs(palette.of("other"), palette.SBI)


if __name__ == "__main__":
    unittest.main()
