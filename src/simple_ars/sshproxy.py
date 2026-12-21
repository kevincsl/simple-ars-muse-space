"""ssh ProxyCommand helper: reach HOST:PORT through the HTTP(S) proxy in https_proxy / HTTPS_PROXY.

Run by ssh as `ProxyCommand "<python>" -I "<this file>" %h %p` (pinggy.py). It opens an HTTP CONNECT tunnel
(Basic auth from the proxy URL when it has a user name), then copies bytes between stdin/stdout and the
socket, both ways, with two threads: that works on Windows pipes too, where select() can't wait on a pipe.
A host listed in NO_PROXY / no_proxy is reached directly. Standard library only, because it runs with
`python -I` (no script folder on sys.path), and it never prints the proxy's user name or password.
"""

from __future__ import annotations

import base64
import contextlib
import os
import socket
import ssl
import sys
import threading
from urllib.parse import unquote, urlsplit

CONNECT_TIMEOUT_S = 20.0
UNREADABLE_PROXY = "the proxy address in https_proxy can't be read"


class ProxyError(Exception):
    pass


def parse_proxy(url: str) -> tuple[str, str, int, str | None]:
    """(scheme, host, port, Proxy-Authorization value or None) of a proxy URL; no scheme means http.
    A URL that can't be read raises ProxyError(UNREADABLE_PROXY), which holds no part of the URL: an unencoded
    "/", "#" or "?" in the password ends the host part early, and the rest of the password would otherwise show
    up as the host or port, or in an error message."""
    try:
        if "://" not in url:
            url = "http://" + url
        parts = urlsplit(url)
        if "@" in url.split("://", 1)[1] and "@" not in parts.netloc:
            raise ValueError  # user name and password cut off at a "/", "#" or "?"
        scheme = (parts.scheme or "http").lower()
        port = parts.port or (443 if scheme == "https" else 80)
        if not parts.hostname:
            raise ValueError
        auth = None
        if parts.username is not None:
            pair = f"{unquote(parts.username)}:{unquote(parts.password or '')}".encode()
            auth = "Basic " + base64.b64encode(pair).decode()
        return scheme, parts.hostname, port, auth
    except ValueError:
        raise ProxyError(UNREADABLE_PROXY) from None


def no_proxy_matches(host: str, no_proxy: str) -> bool:
    """True when `host` is listed in a NO_PROXY value (`*`, a name, or a domain with or without a leading dot)."""
    host = host.lower().rstrip(".")
    for item in no_proxy.split(","):
        item = item.strip().lower().rstrip(".")
        if not item:
            continue
        if item == "*":
            return True
        item = item.split(":")[0] if item.count(":") == 1 else item  # "name:port" → name
        domain = item.lstrip(".")
        if host == domain or host.endswith("." + domain):
            return True
    return False


def proxy_for(host: str, environ=None) -> str | None:
    """The proxy URL to use for `host`, or None for a direct connection."""
    environ = os.environ if environ is None else environ
    proxy = (environ.get("https_proxy") or environ.get("HTTPS_PROXY") or "").strip()
    if not proxy:
        return None
    no_proxy = environ.get("no_proxy") or environ.get("NO_PROXY") or ""
    return None if no_proxy_matches(host, no_proxy) else proxy


def open_tunnel(host: str, port: int, proxy: str | None,
                timeout: float = CONNECT_TIMEOUT_S) -> tuple[socket.socket, bytes]:
    """A socket connected to host:port (through `proxy` if given), plus any bytes that came after the
    proxy's answer and belong to the tunnelled stream. `timeout` bounds each connect, send and read."""
    if proxy is None:
        return socket.create_connection((host, port), timeout=timeout), b""
    scheme, phost, pport, auth = parse_proxy(proxy)
    try:
        sock = socket.create_connection((phost, pport), timeout=timeout)
    except OSError as e:
        raise ProxyError(f"can't reach the proxy {phost}:{pport}: {e.strerror or e}") from e
    try:
        if scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=phost)
        target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
        head = f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n"
        if auth:
            head += f"Proxy-Authorization: {auth}\r\n"
        sock.sendall((head + "\r\n").encode())
        answer = b""
        while b"\r\n\r\n" not in answer:
            chunk = sock.recv(4096)
            if not chunk:
                raise ProxyError(f"the proxy {phost}:{pport} closed the connection")
            answer += chunk
            if len(answer) > 65536:
                raise ProxyError(f"the proxy {phost}:{pport} sent a header that is too long")
        head_b, rest = answer.split(b"\r\n\r\n", 1)
        status_line = head_b.split(b"\r\n", 1)[0].decode("latin-1")
        fields = status_line.split()
        if len(fields) < 2 or not fields[1].startswith("2"):
            raise ProxyError(f"the proxy {phost}:{pport} refused the connection to {target}: {status_line[:200]}")
    except BaseException:
        sock.close()  # a check that gives up must not leave the connection open
        raise
    return sock, rest


def pump(sock: socket.socket, first: bytes) -> None:
    """Copy stdin → socket in a thread and socket → stdout here, until the server closes. Buffered reads
    with read1 and a flush after each write: tested on Windows pipes as well as on macOS and Linux."""
    sock.settimeout(None)
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer

    def up() -> None:
        try:
            while data := stdin.read1(65536):
                sock.sendall(data)
        except (OSError, ValueError):
            pass
        try:
            sock.shutdown(socket.SHUT_WR)  # ssh closed its side: tell the server
        except OSError:
            pass

    threading.Thread(target=up, daemon=True).start()
    try:
        if first:
            stdout.write(first)
            stdout.flush()
        while data := sock.recv(65536):
            stdout.write(data)
            stdout.flush()
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or not argv[1].isdigit():
        print("usage: sshproxy.py HOST PORT", file=sys.stderr)
        return 2
    host, port = argv[0], int(argv[1])
    try:
        sock, first = open_tunnel(host, port, proxy_for(host))
    except (ProxyError, OSError) as e:
        print(f"sshproxy: {e}", file=sys.stderr, flush=True)
        return 1
    except ValueError:  # never show the error itself: it may hold part of the proxy URL
        print(f"sshproxy: {UNREADABLE_PROXY}", file=sys.stderr, flush=True)
        return 1
    pump(sock, first)
    return 0


if __name__ == "__main__":
    code = main()
    with contextlib.suppress(OSError, ValueError):
        sys.stdout.flush()
    os._exit(code)  # don't wait for the stdin thread, which may still be blocked in a read
