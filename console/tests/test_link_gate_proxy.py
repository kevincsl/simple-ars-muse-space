"""link_gate of a plain-http link (Pinggy Free) behind a CONNECT-only egress proxy.

A tiny local fake proxy that only does CONNECT (absolute-form `GET http://...` gets 403) and maps every host
name to 127.0.0.1, and a local server with /api/healthz and /api/echo. The link uses a name that doesn't
resolve (`check.invalid`), so only the proxy can reach it. No network."""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from simple_ars_console.classrun import link_gate


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/healthz":
            self._json({"ok": True, "version": "test"})
        else:
            self.send_error(404)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        self._json({"nonce": "wrong" if self.server.break_post else data.get("nonce")})


@pytest.fixture
def site():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.break_post = False
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def proxy():
    seen: list[str] = []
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
        up = socket.create_connection(("127.0.0.1", int(target.rsplit(":", 1)[1])))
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
    yield f"http://127.0.0.1:{srv.getsockname()[1]}", seen
    srv.close()


@pytest.fixture
def env(monkeypatch):
    for name in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY",
                 "no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)

    def use(url):
        monkeypatch.setenv("http_proxy", url)
        monkeypatch.setenv("https_proxy", url)
    return use


def test_gate_passes_through_a_connect_only_proxy(site, proxy, env):
    url, seen = proxy
    env(url)
    assert link_gate(f"http://check.invalid:{site.server_address[1]}", budget_s=5, interval_s=0.1) == "ok"
    assert any(s.startswith("GET http://check.invalid") for s in seen)  # the normal way went first
    assert any(s.startswith("CONNECT check.invalid:") for s in seen)


def test_gate_through_connect_reports_a_broken_post(site, proxy, env):
    site.break_post = True
    env(proxy[0])
    assert link_gate(f"http://check.invalid:{site.server_address[1]}", budget_s=0.5, interval_s=0.1) == "no_post"


def test_gate_respects_no_proxy(site, proxy, env, monkeypatch):
    url, seen = proxy
    env(url)
    monkeypatch.setenv("NO_PROXY", ".invalid")
    assert link_gate(f"http://check.invalid:{site.server_address[1]}", budget_s=0.5, interval_s=0.1) == "none"
    assert not any(s.startswith("CONNECT") for s in seen)


def test_gate_can_be_told_not_to_use_connect(site, proxy, env):
    url, seen = proxy
    env(url)
    assert link_gate(f"http://check.invalid:{site.server_address[1]}", budget_s=0.5, interval_s=0.1,
                     via_connect=False) == "none"
    assert not any(s.startswith("CONNECT") for s in seen)


def test_gate_with_a_proxy_that_is_down_gives_none_quickly(env):
    dead = socket.socket()
    dead.bind(("127.0.0.1", 0))
    port = dead.getsockname()[1]
    dead.close()
    env(f"http://127.0.0.1:{port}")
    start = time.monotonic()
    assert link_gate("http://check.invalid:41234", budget_s=1, interval_s=0.1) == "none"
    assert time.monotonic() - start < 5
