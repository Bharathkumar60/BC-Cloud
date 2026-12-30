"""Is the Morpho L1 RD service ready for a finger? It is asked the way a bank page asks it: RDSERVICE on 127.0.0.1, port
11100 to 11120. The answer is READY, USED (a capture is running) or NOTREADY (no device). Only this one word is read; the
request that gives the device's serial number is never made."""
from __future__ import annotations

import http.client
import re
import socket
import ssl

PORTS = range(11100, 11121)
NAME = "IDEMIA"                              # another maker's RD service can sit on the first port
NO_ANSWER = ""
_known: tuple[str, int] | None = None        # where it answered the last time


def _ask(scheme: str, port: int, timeout: float) -> tuple[str, str]:
    """(status, name) as the service on this port gives them; ("", "") when it gives none."""
    if scheme == "https":
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE       # its own certificate, on this PC only
        try:
            ctx.set_ciphers("DEFAULT:@SECLEVEL=0")                       # it has an old, short key
        except ssl.SSLError:
            pass
        c = http.client.HTTPSConnection("127.0.0.1", port, timeout=timeout, context=ctx)
    else:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.request("RDSERVICE", "/")
        text = c.getresponse().read(20000).decode("utf-8", "replace")
    except (OSError, http.client.HTTPException, ValueError):
        return "", ""
    finally:
        c.close()
    tag = re.search(r"<RDService\b[^>]*>", text)
    found = dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', tag.group(0))) if tag else {}
    return found.get("status", "").strip().upper(), found.get("info", "")


def _open(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), 0.5).close()
        return True
    except OSError:
        return False


def state(timeout: float = 8) -> str:
    """"READY" | "USED" | "NOTREADY" | NO_ANSWER"""
    global _known
    if _known:
        status, name = _ask(*_known, timeout)
        if status and NAME in name.upper():
            return status
    for port in PORTS:
        if not _open(port):
            continue
        for scheme in ("https", "http"):
            if (scheme, port) == _known:
                continue
            status, name = _ask(scheme, port, timeout)
            if status:
                if NAME in name.upper():
                    _known = (scheme, port)
                    return status
                break                        # another maker's service: next port
    return NO_ANSWER
