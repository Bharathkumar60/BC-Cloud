"""What happened to each admin notification on this PC, for the "Notification report" on the admin page.

One small file remembers the last 40 notifications: {id: [code, seconds on screen, when]}. Every quick poll sends the
newest 15 of them again as one short text, so nothing is lost when a poll fails, and the server needs no extra request:

  x  closed by the CSP (✕, OK or Esc)     s  came on the screen, not closed yet
  t  closed by itself                     b  only under the bell: a newer one was shown
  l  read from the bell                   o  shown before BC Cloud could report
"""
from __future__ import annotations

import json
import re
import threading
import time

import updater as up

FILE = up.ROOT / "message_views.json"
KEEP, SEND = 40, 15
_lock = threading.Lock()


def _load() -> dict:
    try:
        d = json.loads(FILE.read_text("utf-8"))
        return {k: v for k, v in d.items() if isinstance(v, list) and len(v) == 3} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    newest = sorted(d.items(), key=lambda kv: kv[1][2])[-KEEP:]
    try:
        up.ROOT.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(dict(newest)), encoding="utf-8")
    except OSError:
        pass


def record(ids: list, code: str, seconds: float = 0, only_over: str | None = None) -> None:
    """only_over: change a notification that already has a code only if it is one of these."""
    with _lock:
        d = _load()
        for i in ids:
            if i and (only_over is None or i not in d or d[i][0] in only_over):
                d[i] = [code, max(0, min(9999, round(seconds))), int(time.time())]
        _save(d)


def _strength(v: list) -> int:
    """How sure we are that the CSP read it (the same order as viewRank_ in Code.gs)."""
    return {"l": 5, "x": 5 if v[1] > 3 else 4, "t": 3, "s": 2, "b": 1}.get(v[0], 0)


def record_repeat(i: str, code: str, seconds: float) -> None:
    """A repeat never counts twice: it only replaces a weaker answer (skipped the first time, read the second)."""
    with _lock:
        d = _load()
        new = [code, max(0, min(9999, round(seconds))), int(time.time())]
        if i and (i not in d or _strength(new) > _strength(d[i])):
            d[i] = new
            _save(d)


def for_server(popped: list, messages: list) -> str:
    """ "id~code~seconds~time,…", newest last. Empty text = this PC reports, but had nothing yet."""
    d = _load()
    old = [m.get("id") for m in messages if m.get("id") in set(popped) and m.get("id") not in d]
    if old:
        record(old, "o", only_over="")
        d = _load()
    rows = sorted(d.items(), key=lambda kv: kv[1][2])[-SEND:]
    return ",".join(f"{i}~{c}~{s}~{t}" for i, (c, s, t) in rows if re.fullmatch(r"[\w-]{6,24}", i))
