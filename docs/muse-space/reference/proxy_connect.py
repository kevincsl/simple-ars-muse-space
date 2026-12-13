#!/usr/bin/env python3
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
"""ssh ProxyCommand: CONNECT through the VM egress proxy (auth from env)."""
import base64
import os
import select
import socket
import sys
from urllib.parse import urlparse

host, port = sys.argv[1], int(sys.argv[2])
u = urlparse(os.environ.get("https_proxy") or os.environ["HTTPS_PROXY"])
sock = socket.create_connection((u.hostname, u.port), timeout=30)
auth = ""
if u.username:
    token = base64.b64encode(f"{u.username}:{u.password}".encode()).decode()
    auth = f"Proxy-Authorization: Basic {token}\r\n"
sock.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n{auth}\r\n".encode())
buf = b""
while b"\r\n\r\n" not in buf:
    chunk = sock.recv(4096)
    if not chunk:
        sys.exit(1)
    buf += chunk
if b" 200" not in buf.split(b"\r\n", 1)[0]:
    sys.stderr.write(buf.decode(errors="replace")[:500])
    sys.exit(1)
rest = buf.split(b"\r\n\r\n", 1)[1]
if rest:
    os.write(1, rest)
sock.setblocking(False)
while True:
    r, _, _ = select.select([0, sock], [], [])
    if 0 in r:
        data = os.read(0, 65536)
        if not data:
            break
        sock.sendall(data)
    if sock in r:
        data = sock.recv(65536)
        if not data:
            break
        os.write(1, data)
