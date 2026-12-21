"""Tunnel status codes (the core's TUNNEL_JSON codes, plus the console's own) and their messages.

The messages are the page's own text (`tunnel.<code>` in `static/i18n/<language>.json`), so the state can give
an agent the message in the console's language and the page shows the same words.
"""

import json
from functools import lru_cache
from pathlib import Path

I18N = Path(__file__).parent / "static" / "i18n"

CODES = ("token_missing", "token_invalid", "connection_blocked", "gate_failed_no_post", "gate_failed_none",
         "session_expired", "ssh_missing", "cloudflared_missing", "tunnel_not_allowed")
# A start that reported one of these will not work by trying again.
FATAL = ("token_missing", "token_invalid", "ssh_missing", "cloudflared_missing")


@lru_cache(maxsize=4)
def _table(lang: str) -> dict:
    try:
        return json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def message(code: str, lang: str | None) -> str:
    """The message for a code in the console's language (English when not set); the code itself if unknown."""
    lang = lang if lang in ("en", "zh-TW") else "en"
    return _table(lang).get(f"tunnel.{code}") or _table("en").get(f"tunnel.{code}") or code


def status(code: str | None, lang: str | None) -> dict | None:
    return {"code": code, "message": message(code, lang)} if code else None
