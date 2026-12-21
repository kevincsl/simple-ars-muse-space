"""The ssh ProxyCommand helper (sshproxy.py): HTTP CONNECT through an egress proxy, tested against a tiny local
fake proxy and a local echo server. No network."""

import base64
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from simple_ars import sshproxy

HELPER = Path(sshproxy.__file__)


def _echo_server():
    """A TCP server that sends back whatever it gets. Returns (port, close)."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()

    def serve():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            def one(c=conn):
                with c:
                    while data := c.recv(65536):
                        c.sendall(data)
            threading.Thread(target=one, daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1], srv.close


def _fake_proxy(status=200, seen=None):
    """A minimal HTTP CONNECT proxy. Records each request head in `seen`; answers `status`; relays on 200."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    seen = [] if seen is None else seen

    def relay(a, b):
        try:
            while data := a.recv(65536):
                b.sendall(data)
        except OSError:
            pass
        try:
            b.shutdown(socket.SHUT_WR)  # pass the half-close on
        except OSError:
            pass

    def serve():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            head = b""
            while b"\r\n\r\n" not in head:
                chunk = conn.recv(1)
                if not chunk:
                    break
                head += chunk
            seen.append(head.decode())
            if status != 200:
                conn.sendall(f"HTTP/1.1 {status} No\r\nContent-Length: 0\r\n\r\n".encode())
                conn.close()
                continue
            target = head.split(b" ")[1].decode()
            host, port = target.rsplit(":", 1)
            up = socket.create_connection((host, int(port)))
            conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            threading.Thread(target=relay, args=(conn, up), daemon=True).start()
            threading.Thread(target=relay, args=(up, conn), daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1], seen, srv.close


def _run_helper(args, env, data=b""):
    clean = {k: v for k, v in os.environ.items() if k.lower() not in ("https_proxy", "no_proxy", "http_proxy")}
    return subprocess.run([sys.executable, "-I", str(HELPER), *args], input=data, capture_output=True,
                          env={**clean, **env}, timeout=20)


def test_parse_proxy_url():
    assert sshproxy.parse_proxy("http://proxy.local:3128") == ("http", "proxy.local", 3128, None)
    assert sshproxy.parse_proxy("proxy.local:8080") == ("http", "proxy.local", 8080, None)
    assert sshproxy.parse_proxy("http://proxy.local") == ("http", "proxy.local", 80, None)
    scheme, host, port, auth = sshproxy.parse_proxy("http://us%40er:p%3Ass@proxy.local:3128/")
    assert (scheme, host, port) == ("http", "proxy.local", 3128)
    assert auth == "Basic " + base64.b64encode(b"us@er:p:ss").decode()
    assert sshproxy.parse_proxy("https://proxy.local")[2] == 443


def test_proxy_from_environment_and_no_proxy():
    env = {"https_proxy": "http://p:1", "HTTPS_PROXY": "http://q:2"}
    assert sshproxy.proxy_for("a.pinggy.io", env) == "http://p:1"  # lower case first, as curl does
    assert sshproxy.proxy_for("a.pinggy.io", {"HTTPS_PROXY": "http://q:2"}) == "http://q:2"
    assert sshproxy.proxy_for("a.pinggy.io", {}) is None
    for no in ("*", "pinggy.io", ".pinggy.io", "example.com, a.pinggy.io", "A.PINGGY.IO"):
        assert sshproxy.proxy_for("a.pinggy.io", {**env, "NO_PROXY": no}) is None, no
    assert sshproxy.proxy_for("a.pinggy.io", {**env, "no_proxy": "example.com,ggy.io"}) == "http://p:1"


def test_connect_through_proxy_with_basic_auth_copies_bytes_both_ways():
    echo_port, close_echo = _echo_server()
    proxy_port, seen, close_proxy = _fake_proxy()
    try:
        payload = bytes(range(256)) * 400  # binary, larger than one read
        r = _run_helper(["127.0.0.1", str(echo_port)],
                        {"https_proxy": f"http://user:se%23cret@127.0.0.1:{proxy_port}"}, payload)
        assert r.returncode == 0, r.stderr
        assert r.stdout == payload
        head = seen[0]
        assert head.startswith(f"CONNECT 127.0.0.1:{echo_port} HTTP/1.1\r\n")
        assert "Proxy-Authorization: Basic " + base64.b64encode(b"user:se#cret").decode() in head
    finally:
        close_echo()
        close_proxy()


def test_no_proxy_connects_directly():
    echo_port, close_echo = _echo_server()
    proxy_port, seen, close_proxy = _fake_proxy()
    try:
        r = _run_helper(["127.0.0.1", str(echo_port)],
                        {"https_proxy": f"http://127.0.0.1:{proxy_port}", "NO_PROXY": "127.0.0.1"}, b"hello")
        assert r.returncode == 0 and r.stdout == b"hello"
        assert seen == []
    finally:
        close_echo()
        close_proxy()


def test_refused_connect_fails_without_showing_credentials():
    proxy_port, _, close_proxy = _fake_proxy(status=407)
    try:
        r = _run_helper(["a.pinggy.io", "443"], {"https_proxy": f"http://user:topsecret@127.0.0.1:{proxy_port}"})
        assert r.returncode != 0
        err = r.stderr.decode()
        assert "407" in err and "topsecret" not in err and "user" not in err
    finally:
        close_proxy()


def test_unreachable_proxy_fails():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]  # closed again: nothing listens there
    r = _run_helper(["a.pinggy.io", "443"], {"https_proxy": f"http://127.0.0.1:{port}"})
    assert r.returncode != 0 and b"sshproxy" in r.stderr


def test_helper_needs_host_and_port():
    r = _run_helper([], {})
    assert r.returncode == 2


def test_helper_is_stdlib_only():
    """It runs with `python -I` from its own file, so it must not import simple_ars or third-party packages."""
    text = HELPER.read_text(encoding="utf-8")
    code = text.split('"""', 2)[-1]
    assert "simple_ars" not in code and "httpx" not in code


# A password with an unencoded "/", "#" or "?" ends the URL's host part early, so part of the password would
# land in the host or port. None of it may show: not in an error, not in a traceback.
UNREADABLE = [
    "http://alice:se/cret@proxy.example:3128",
    "http://alice:se#cret@proxy.example:3128",
    "http://alice:se?cret@proxy.example:3128",
    "http://alice:123/cret@proxy.example:3128",  # digits: urlsplit would read "alice" as the host, 123 as the port
    "alice:se/cret@proxy.example:3128",
    "http://[alice:se/cret@proxy.example:3128",
]


def _secret_free(text: str) -> bool:
    return not any(s in text for s in ("alice", "se/", "cret", "123"))


@pytest.mark.parametrize("url", UNREADABLE)
def test_unreadable_proxy_url_gives_a_fixed_message(url):
    with pytest.raises(sshproxy.ProxyError) as ei:
        sshproxy.parse_proxy(url)
    assert str(ei.value) == sshproxy.UNREADABLE_PROXY
    assert ei.value.__cause__ is None and ei.value.__suppress_context__


@pytest.mark.parametrize("url", UNREADABLE)
def test_helper_never_prints_any_part_of_an_unreadable_proxy_url(url):
    r = _run_helper(["a.pinggy.io", "443"], {"https_proxy": url})
    err = r.stderr.decode()
    assert r.returncode == 1
    assert err.strip() == f"sshproxy: {sshproxy.UNREADABLE_PROXY}"
    assert "Traceback" not in err and _secret_free(err)
