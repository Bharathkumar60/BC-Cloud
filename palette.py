"""The colours of BC Cloud for each bank. SBI has BC Cloud's own blue; the others start from the bank's own logo colours,
made a little darker where white text stands on them (tests/test_palette.py checks that it can be read)."""

SBI = {
    "navy": "#073B82", "blue": "#087BEF", "blue2": "#075CCB", "cyan": "#19B8E8",
    "bg": "#F3F7FC", "white": "#FFFFFF", "text": "#142F4B", "muted": "#718096", "line": "#DCE6F0",
    "green": "#18A66C", "green_bg": "#E9F8F1", "orange": "#E99A16", "orange_bg": "#FFF4DD",
    "red": "#E74C55", "red_bg": "#FFECEE",
    # the menu on the left: the page that is open, small text, the line at the bottom
    "nav_on": "#1462B6", "nav_text": "#A9C9F2", "nav_line": "#4773A9",
    # light boxes, from the lightest to the strongest
    "soft": "#F7FAFE", "note": "#EEF6FE", "note_line": "#D7E7F7", "tint": "#EAF3FF", "tint2": "#D8E8FB",
    "hero": "#DDF1FF", "hero_line": "#B9DFF9", "hero_text": "#092F72", "frame": "#C9D8EC",
}


def mix(colour: str, other: str, part: float) -> str:
    """colour with this part (0..1) of the other one."""
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (colour, other))
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * part) for x, y in zip(a, b))


def _bank(menu: str, nav_on: str, button: str, hero: str) -> dict:
    """menu: the left side and headings; nav_on: the open page; button: buttons and links; hero: the welcome box."""
    def light(part: float) -> str:
        return mix(button, "#FFFFFF", part)
    return {**SBI, "navy": menu, "nav_on": nav_on, "blue": button, "blue2": mix(button, "#000000", 0.18),
            "nav_text": mix(menu, "#FFFFFF", 0.8), "nav_line": mix(menu, "#FFFFFF", 0.35),
            "bg": light(0.965), "soft": light(0.975), "note": light(0.94), "note_line": light(0.8), "tint": light(0.91),
            "tint2": light(0.83), "hero": mix(hero, "#FFFFFF", 0.82), "hero_line": mix(hero, "#FFFFFF", 0.55),
            "hero_text": mix(menu, "#000000", 0.25), "line": mix(light(0.85), "#DCE6F0", 0.5), "frame": light(0.7)}


BANKS = {
    "sbi": SBI,
    "bob": _bank("#C8430F", "#8F2C06", "#CB420C", "#F15A22"),     # vermilion of the Baroda Sun
    "pnb": _bank("#8C0C2F", "#BC2450", "#A20E37", "#FBBC09"),     # burgundy and yellow
    "boi": _bank("#0A5F99", "#BD500B", "#0170B2", "#FA7F22"),     # blue and orange
    "idbi": _bank("#00705F", "#004A3F", "#007F6C", "#19B39B"),    # teal green
}


def of(bank: str) -> dict:
    """The colours for a bank id of the update list; a bank without its own gets BC Cloud's blue."""
    return BANKS.get(bank, SBI)
