"""The colours of BC Cloud. The menu, the headings and the large box are the same navy for every bank (RD, 30 Dec 2026).
Buttons, links and light boxes have the bank's own colour, a little darker where white text stands on it
(tests/test_palette.py checks that it can be read)."""

SBI = {
    "navy": "#0B2A55", "blue": "#0F55B3", "blue2": "#0B4391", "cyan": "#19B8E8",
    "bg": "#F4F7FB", "white": "#FFFFFF", "text": "#14203A", "muted": "#5B667D", "line": "#DCE4EF",
    "green": "#18A66C", "green_bg": "#E9F8F1", "orange": "#E99A16", "orange_bg": "#FFF4DD",
    "red": "#E74C55", "red_bg": "#FFECEE",
    "green_text": "#0E7A4D", "orange_text": "#8A5200", "red_text": "#B8232E",      # the same three, for words
    # the menu on the left: the page that is open, small text, the line at the bottom
    "nav_on": "#18549C", "nav_box": "#1F3D6B", "nav_text": "#C5D3EA", "nav_line": "#3E5C8A",
    # light boxes, from the lightest to the strongest
    "soft": "#F7FAFE", "note": "#EEF6FE", "note_line": "#D7E7F7", "tint": "#E8EEF8", "tint2": "#D9E4F5",
    "hero": "#DDF1FF", "hero_line": "#B9DFF9", "hero_text": "#0B2A55", "frame": "#C9D8EC",
}


def mix(colour: str, other: str, part: float) -> str:
    """colour with this part (0..1) of the other one."""
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (colour, other))
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * part) for x, y in zip(a, b))


def _bank(button: str) -> dict:
    """button: buttons and links; the light boxes are made from it."""
    def light(part: float) -> str:
        return mix(button, "#FFFFFF", part)
    return {**SBI, "blue": button, "blue2": mix(button, "#000000", 0.18), "soft": light(0.975), "note": light(0.94),
            "note_line": light(0.8), "tint": light(0.91), "tint2": light(0.83), "hero": light(0.86), "hero_line": light(0.6),
            "line": mix(light(0.85), "#DCE4EF", 0.5), "frame": light(0.7)}


BANKS = {
    "sbi": SBI,
    "bob": _bank("#CB420C"),                 # vermilion of the Baroda Sun
    "pnb": _bank("#A20E37"),                 # burgundy
    "boi": _bank("#0170B2"),                 # blue
    "idbi": _bank("#007F6C"),                # teal green
}


def of(bank: str) -> dict:
    """The colours for a bank id of the update list; a bank without its own gets BC Cloud's blue."""
    return BANKS.get(bank, SBI)
