"""Link checks of a plain-http address behind a CONNECT-only egress proxy (connecthttp.py, tunnel.self_test).

A tiny local fake proxy that only does CONNECT (it refuses absolute-form `GET http://...` with 403, as many
agent VMs' egress proxies do) and maps every host name to 127.0.0.1, plus a local HTTP server. The address
uses a name that doesn't resolve (`check.invalid`), so only the proxy can reach it. No network."""

import asyncio
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from simple_ars import connecthttp, tunnel


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body: bytes, ctype="text/plain"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            self._send(b"ok")
        elif self.path == "/api/healthz":
            self._send(b'{"ok": true, "version": "test"}', "application/json")
        else:
            self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/api/echo" and not self.server.break_post:
            self._send(json.dumps({"nonce": data.get("nonce")}).encode(), "application/json")
        else:
            self._send(b'{"nonce": "wrong"}', "application/json")


@pytest.fixture
def site():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.break_post = False
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _connect_only_proxy(seen):
    """Answers CONNECT (to 127.0.0.1, whatever the name) and relays; refuses anything else with 403."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()

    def relay(a, b):
        try:
            while data := a.recv(65536):
                b.sendall(data)
        except OSError:
            pass
        try:
            b.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    def one(conn):
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = conn.recv(1)
            if not chunk:
                conn.close()
                return
            head += chunk
        line = head.split(b"\r\n", 1)[0].decode()
        seen.append(line)
        method, target = line.split(" ")[:2]
        if method != "CONNECT":
            conn.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            conn.close()
            return
        port = int(target.rsplit(":", 1)[1])
        up = socket.create_connection(("127.0.0.1", port))
        conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        threading.Thread(target=relay, args=(conn, up), daemon=True).start()
        threading.Thread(target=relay, args=(up, conn), daemon=True).start()

    def serve():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=one, args=(conn,), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    return srv


@pytest.fixture
def proxy_env(monkeypatch):
    """Sets the proxy variables to the given proxy URL (both kinds, as agent VMs do), no NO_PROXY."""
    for name in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY",
                 "no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)

    def use(url):
        monkeypatch.setenv("http_proxy", url)
        monkeypatch.setenv("https_proxy", url)
    return use


def test_self_test_passes_through_a_connect_only_proxy(site, proxy_env):
    seen = []
    proxy = _connect_only_proxy(seen)
    try:
        proxy_env(f"http://127.0.0.1:{proxy.getsockname()[1]}")
        url = f"http://check.invalid:{site.server_address[1]}"
        assert asyncio.run(tunnel.self_test(url, timeout=10)) == "ok"
    finally:
        proxy.close()
    assert any(s.startswith("GET http://check.invalid") for s in seen)  # the normal way went first, refused
    assert any(s.startswith(f"CONNECT check.invalid:{site.server_address[1]}") for s in seen)


def test_self_test_through_connect_reports_a_broken_post(site, proxy_env):
    site.break_post = True
    proxy = _connect_only_proxy([])
    try:
        proxy_env(f"http://127.0.0.1:{proxy.getsockname()[1]}")
        url = f"http://check.invalid:{site.server_address[1]}"
        assert asyncio.run(tunnel.self_test(url, timeout=1.5)) == "no_post"
    finally:
        proxy.close()


def test_no_proxy_skips_the_connect_way(site, proxy_env, monkeypatch):
    seen = []
    proxy = _connect_only_proxy(seen)
    try:
        proxy_env(f"http://127.0.0.1:{proxy.getsockname()[1]}")
        monkeypatch.setenv("NO_PROXY", "localhost,.invalid")
        url = f"http://check.invalid:{site.server_address[1]}"
        assert connecthttp.proxy_for_url(url) is None
        assert asyncio.run(tunnel.self_test(url, timeout=1)) == "none"
    finally:
        proxy.close()
    assert not any(s.startswith("CONNECT") for s in seen)


def test_https_addresses_are_left_to_httpx(proxy_env):
    proxy_env("http://127.0.0.1:9")
    assert connecthttp.proxy_for_url("https://vote.example.site") is None
    assert connecthttp.proxy_for_url("http://vote.example.site:41234") == "http://127.0.0.1:9"


def test_a_proxy_that_is_down_gives_none_quickly(proxy_env):
    dead = socket.socket()
    dead.bind(("127.0.0.1", 0))
    port = dead.getsockname()[1]
    dead.close()  # nothing listens there now
    proxy_env(f"http://127.0.0.1:{port}")
    start = time.monotonic()
    assert asyncio.run(tunnel.self_test("http://check.invalid:41234", timeout=1)) == "none"
    assert time.monotonic() - start < 5


def test_a_proxy_that_never_answers_is_bounded_by_the_timeout():
    silent = socket.socket()
    silent.bind(("127.0.0.1", 0))
    silent.listen()  # accepts, then says nothing
    try:
        start = time.monotonic()
        got = connecthttp.check_get("http://check.invalid:41234/healthz",
                                    f"http://127.0.0.1:{silent.getsockname()[1]}", timeout=0.5)
        assert got is None
        assert time.monotonic() - start < 3
    finally:
        silent.close()


def test_request_through_the_proxy_returns_status_and_body(site):
    proxy = _connect_only_proxy([])
    try:
        via = f"http://127.0.0.1:{proxy.getsockname()[1]}"
        base = f"http://check.invalid:{site.server_address[1]}"
        assert connecthttp.request(f"{base}/healthz", proxy=via) == (200, b"ok")
        status, body = connecthttp.request(f"{base}/api/echo", "POST", json_body={"nonce": "n1"}, proxy=via)
        assert status == 200 and json.loads(body) == {"nonce": "n1"}
    finally:
        proxy.close()


def test_chunked_answers_are_decoded():
    raw = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n2\r\nok\r\n3\r\n!!!\r\n0\r\n\r\n"
    assert connecthttp._complete(raw)
    assert connecthttp._parse(raw) == (200, b"ok!!!")


def test_an_unreadable_proxy_url_fails_without_showing_the_password():
    url = "http://check.invalid:8000/healthz"
    for proxy in ("http://alice:se/cret@proxy.example:3128", "http://alice:123/cret@proxy.example:3128"):
        with pytest.raises(connecthttp.sshproxy.ProxyError) as ei:
            connecthttp.request(url, proxy=proxy, timeout=1)
        assert "cret" not in str(ei.value) and "alice" not in str(ei.value) and "123" not in str(ei.value)
        assert connecthttp.check_get(url, proxy, timeout=1) is None
