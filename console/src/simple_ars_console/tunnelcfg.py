"""Read the address and port out of a Cloudflare named tunnel's config file."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from simple_ars.tunnel import TunnelSetupError, read_named_config


class TunnelConfigError(Exception):
    """The config file can't be used; the message says why (English)."""


@dataclass
class NamedTunnel:
    path: str
    url: str
    port: int


_SERVICE = re.compile(r"^http://(?:127\.0\.0\.1|localhost):(\d+)/?$")


def named_tunnel_info(path: str | Path) -> NamedTunnel:
    f = Path(path).expanduser()
    try:
        data = yaml.safe_load(f.read_text(encoding="utf-8"))
    except OSError as e:
        raise TunnelConfigError(f"can't read {f}: {e.strerror or e}") from e
    except yaml.YAMLError as e:
        raise TunnelConfigError(f"{f} is not valid YAML: {e}") from e
    rules = data.get("ingress") if isinstance(data, dict) else None
    if not isinstance(rules, list):
        rules = None
    rule = next((r for r in rules or [] if isinstance(r, dict) and r.get("hostname")), None)
    if rule is None:
        raise TunnelConfigError(f"{f} has no ingress rule with a hostname, e.g. hostname: vote.example.com and "
                                "service: http://127.0.0.1:8000")
    service = str(rule.get("service", "")).strip()
    m = _SERVICE.match(service)
    port = int(m.group(1)) if m else 0
    if not 1 <= port <= 65535:
        raise TunnelConfigError(f"{f}: the service must be http://127.0.0.1:<port> (for example "
                                f"http://127.0.0.1:8000), not {service or 'nothing'}.")
    try:
        url = read_named_config(f, port)
    except TunnelSetupError as e:
        raise TunnelConfigError(str(e)) from e
    return NamedTunnel(str(path), url, port)
