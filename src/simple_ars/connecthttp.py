"""Plain-HTTP requests through an HTTP CONNECT tunnel, for link checks behind a CONNECT-only egress proxy.

For an http:// address, httpx sends an absolute-form `GET http://host:port/...` to the proxy in http_proxy /
https_proxy. Many egress proxies (for example on AI agents' VMs) only do CONNECT and refuse that, so the check
of a plain-http public address (Pinggy Free's `http://<name>.run.pinggy-free.link:<port>`) fails although
phones on the internet reach it fine. Here the same request goes through a CONNECT tunnel to host:port via the
proxy that sshproxy.py uses (https_proxy / HTTPS_PROXY, NO_PROXY rules), with plain HTTP/1.1 inside.
Standard library only; every step is bounded by one deadline.
"""

from __future__ import annotations

import json
import socket
import time
from urllib.parse import urlsplit

from . import sshproxy

MAX_BODY = 1 << 20  # our check answers are a few bytes


def proxy_for_url(url: str, environ=None) -> str | None:
    """The proxy to CONNECT through for `url`, or None: only plain-http addresses with a proxy that applies
    (https addresses already go through CONNECT in httpx)."""
    parts = urlsplit(url)
    if parts.scheme.lower() != "http" or not parts.hostname:
        return None
    return sshproxy.proxy_for(parts.hostname, environ)


def request(url: str, method: str = "GET", json_body=None, proxy: str | None = None,
            timeout: float = 5.0) -> tuple[int, bytes]:
    """Send one HTTP/1.1 request for an http:// `url` through a CONNECT tunnel via `proxy`.
    Returns (status, body). Raises OSError, sshproxy.ProxyError or ValueError; never takes longer than
    about `timeout` seconds."""
    parts = urlsplit(url)
    if parts.scheme.lower() != "http" or not parts.hostname:
        raise ValueError("only http:// addresses")
    if proxy is None:
        raise ValueError("no proxy")
    host, port = parts.hostname, parts.port or 80
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    deadline = time.monotonic() + timeout

    def left() -> float:
        rest = deadline - time.monotonic()
        if rest <= 0:
            raise TimeoutError("timed out")
        return rest

    sock, first = sshproxy.open_tunnel(host, port, proxy, timeout=left())
    with sock:
        body = b"" if json_body is None else json.dumps(json_body).encode()
        hostport = f"[{host}]" if ":" in host else host
        if parts.port:
            hostport += f":{port}"
        head = (f"{method} {path} HTTP/1.1\r\nHost: {hostport}\r\nUser-Agent: simple-ars-check\r\n"
                "Accept: */*\r\nConnection: close\r\n")
        if json_body is not None:
            head += "Content-Type: application/json\r\n"
        if json_body is not None or method != "GET":
            head += f"Content-Length: {len(body)}\r\n"
        sock.settimeout(left())
        sock.sendall((head + "\r\n").encode() + body)
        data = bytearray(first)
        while True:
            if _complete(bytes(data)):
                break
            sock.settimeout(left())
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
            if len(data) > MAX_BODY:
                raise ValueError("answer too long")
    return _parse(bytes(data))


def _split(data: bytes) -> tuple[int, dict[str, str], bytes] | None:
    if b"\r\n\r\n" not in data:
        return None
    head, rest = data.split(b"\r\n\r\n", 1)
    lines = head.decode("latin-1").split("\r\n")
    fields = lines[0].split()
    if len(fields) < 2 or not fields[0].startswith("HTTP/") or not fields[1].isdigit():
        raise ValueError("not an HTTP answer")
    headers = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        headers[name.strip().lower()] = value.strip()
    return int(fields[1]), headers, rest


def _complete(data: bytes) -> bool:
    """Whether the whole answer is here (Content-Length or the last chunk); otherwise read until EOF."""
    got = _split(data)
    if got is None:
        return False
    _, headers, rest = got
    if "chunked" in headers.get("transfer-encoding", "").lower():
        return rest.endswith(b"0\r\n\r\n")
    if "content-length" in headers:
        return len(rest) >= int(headers["content-length"])
    return False


def _parse(data: bytes) -> tuple[int, bytes]:
    got = _split(data)
    if got is None:
        raise ValueError("no complete answer")
    status, headers, rest = got
    if "chunked" in headers.get("transfer-encoding", "").lower():
        out = bytearray()
        while True:
            size_line, sep, rest = rest.partition(b"\r\n")
            if not sep:
                raise ValueError("bad chunked answer")
            size = int(size_line.split(b";")[0].strip() or b"0", 16)
            if size == 0:
                break
            if len(rest) < size + 2:
                raise ValueError("bad chunked answer")
            out += rest[:size]
            rest = rest[size + 2:]
        return status, bytes(out)
    if "content-length" in headers:
        n = int(headers["content-length"])
        if len(rest) < n:
            raise ValueError("answer cut short")
        return status, rest[:n]
    return status, rest


def check_get(url: str, proxy: str, timeout: float = 5.0) -> tuple[int, bytes] | None:
    """GET through the tunnel; None on any failure."""
    try:
        return request(url, "GET", proxy=proxy, timeout=timeout)
    except (OSError, sshproxy.ProxyError, ValueError):
        return None


def check_post_json(url: str, payload, proxy: str, timeout: float = 5.0) -> tuple[int, bytes] | None:
    """POST a JSON body through the tunnel; None on any failure."""
    try:
        return request(url, "POST", json_body=payload, proxy=proxy, timeout=timeout)
    except (OSError, sshproxy.ProxyError, ValueError):
        return None
