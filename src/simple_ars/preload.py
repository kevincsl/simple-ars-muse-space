"""Which phones have already fetched the next question's pictures.

Phones send `X-ARS-Ready: <next_key>` once the pictures are in their cache. The server only remembers
the latest value per device for a short window; nothing here is saved or counted into `engine.v`.
"""
import hashlib
import re
import time

WINDOW_S = 30.0
PRUNE_EVERY_S = 1.0  # old entries are dropped at most this often, so made-up device ids can't slow every request
_KEY = re.compile(r"^[0-9a-f]{10}$")


def next_key(urls: list[str]) -> str:
    """Short name of a set of picture URLs; phones echo it back when they have all of them."""
    if not urls:
        return ""
    return hashlib.sha256("\n".join(urls).encode()).hexdigest()[:10]


class PreloadTracker:
    def __init__(self) -> None:
        self._seen: dict[str, tuple[float, str | None]] = {}
        self._last_prune: float | None = None

    def _prune(self, now: float) -> None:
        if self._last_prune is not None and 0 <= now - self._last_prune < PRUNE_EVERY_S:
            return
        self._last_prune = now
        for d in [d for d, (t, _) in self._seen.items() if now - t > WINDOW_S]:
            del self._seen[d]

    def seen(self, device: str | None, ready: str | None, now: float | None = None) -> None:
        if not device:
            return
        now = time.monotonic() if now is None else now
        self._prune(now)
        self._seen[device] = (now, ready if ready and _KEY.match(ready) else None)

    def counts(self, key: str, guests: set[str] | None, now: float | None = None) -> tuple[int, int | None]:
        now = time.monotonic() if now is None else now
        self._prune(now)
        live = {d: r for d, (t, r) in self._seen.items()
                if now - t <= WINDOW_S and (guests is None or d in guests)}  # also between prunes
        ready = sum(1 for r in live.values() if key and r == key)
        return ready, (len(live) if guests is not None else None)
