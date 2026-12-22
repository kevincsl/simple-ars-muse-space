"""Pause for wrong presenter keys (decisions.md Q66).

A 4-digit key could be guessed through a tunnel, so wrong keys are counted: 8 from one visitor, or 40 in total,
within 10 minutes pause that visitor (or every visitor not known to have the right key) for 60 seconds. In memory
only; not a password manager."""

from __future__ import annotations

import hmac
import re
import time
from collections import deque
from typing import Callable

PER_VISITOR = 8
IN_TOTAL = 40
WINDOW = 600.0
PAUSE = 60.0
LOOPBACK = ("127.0.0.1", "::1")


VISITOR_COOKIE = "ars_vid"
VISITOR_ID = re.compile(r"[A-Za-z0-9_-]{16,64}")


def visitor_of(request) -> str:
    """The visitor's address, plus its browser's random id when it sends one.

    The address: the Cloudflare address header counts only when the request comes from this computer
    (cloudflared); from anyone else it could be made up. Many people can share one address: behind a Pinggy
    tunnel every request comes from this computer with no address header, and a classroom often shares one
    Wi-Fi address. So the presenter page sends its own random id (X-ARS-Visitor, or the ars_vid cookie): wrong
    keys from others then never pause it. Someone who keeps changing the id escapes the per-visitor limit but
    not the total one, whose pause spares visitors that gave the right key (decisions.md Q66)."""
    host = request.client.host if request.client else ""
    if host in LOOPBACK:
        header = (request.headers.get("cf-connecting-ip") or "").strip()
        if header:
            host = header
    vid = (request.headers.get("x-ars-visitor") or "").strip() or (request.cookies.get(VISITOR_COOKIE) or "")
    return f"{host} {vid}" if VISITOR_ID.fullmatch(vid) else host


class KeyGuard:
    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self.now = now
        self.tries: dict[str, deque[float]] = {}
        self.paused_until: dict[str, float] = {}
        self.total: deque[float] = deque()
        self.total_paused_until = 0.0
        self.known_good: set[str] = set()

    def _prune(self, t: float) -> None:
        for v in [v for v, d in self.tries.items() if not d or d[-1] < t - WINDOW]:
            del self.tries[v]
        for v in [v for v, u in self.paused_until.items() if u <= t]:
            del self.paused_until[v]

    def check(self, visitor: str, given: str, right: str, count: bool = True) -> str:
        """"ok", "wrong" or "paused". A paused answer never says whether the key was right.
        count=False: a wrong key is not a try (a stale cookie is not someone guessing)."""
        t = self.now()
        self._prune(t)
        if self.paused_until.get(visitor, 0.0) > t:
            return "paused"
        if self.total_paused_until > t and visitor not in self.known_good:
            return "paused"
        if hmac.compare_digest(given.encode(), right.encode()):
            self.known_good.add(visitor)  # its count stays: others may share this address
            return "ok"
        if not given or not count:
            return "wrong"  # no key given, or not typed by anyone, is not a try
        own = self.tries.setdefault(visitor, deque())
        own.append(t)
        self.total.append(t)
        while own and own[0] < t - WINDOW:
            own.popleft()
        while self.total and self.total[0] < t - WINDOW:
            self.total.popleft()
        if len(own) >= PER_VISITOR:
            self.paused_until[visitor] = t + PAUSE
            own.clear()
        if len(self.total) >= IN_TOTAL:
            self.total_paused_until = t + PAUSE
            self.total.clear()
        return "wrong"
