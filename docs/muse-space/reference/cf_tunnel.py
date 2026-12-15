#!/usr/bin/env python3
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
"""Cloudflare named-tunnel support for launch_tunnel.py (Muse VM edition).

Why the plumbing: plain cloudflared cannot start in the Muse VM.
1. The VM resolver refuses SRV lookups, so cloudflared's edge discovery
   (_v2-origintunneld._tcp.argotunnel.com) fails. UDP loopback is also
   blocked, so the shim below answers DNS over TCP (resolv.conf
   "options use-vc", bind-mounted into cloudflared's mount namespace
   with unshare -rm).
2. Direct TCP to the Cloudflare edge (region{1,2}.v2.argotunnel.com:7844)
   is intercepted and does not complete TLS. The egress proxy does accept
   HTTP CONNECT to the edge, so a local TCP forwarder on 127.0.0.1:7844
   tunnels each connection through the proxy; cloudflared's TLS to the
   edge runs end-to-end through it. The DNS shim points the region hosts
   at 127.0.0.1 so cloudflared dials the forwarder.
Verified live 2026-12-14: tunnel registered (http2), healthz+echo
through the public hostname ~0.5s.

Config: ~/.cloudflared/simple-ars.yml (tunnel, credentials-file,
ingress hostname -> http://127.0.0.1:<engine port>) plus the credentials
JSON it names (600). cloudflared binary in ~/.local/bin or the workdir.
Only the engine port is exposed, same as the Pinggy path.
"""
import base64, os, re, socket, struct, subprocess, threading, time
from pathlib import Path
from urllib.parse import urlparse

CF_DIR = Path.home() / ".cloudflared"
CF_CONFIG = CF_DIR / "simple-ars.yml"
EDGE_HOSTS = ("region1.v2.argotunnel.com", "region2.v2.argotunnel.com")
EDGE_PORT = 7844
DNS_PORT = 53


def cloudflare_diagnosis() -> str:
    """Why Cloudflare mode is or is not usable (for --check output)."""
    if not CF_CONFIG.exists():
        return f"no {CF_CONFIG} (optional later upgrade; free Pinggy is the default)"
    text = CF_CONFIG.read_text()
    if not re.search(r"hostname:\s*([A-Za-z0-9.-]+)", text):
        return f"{CF_CONFIG} has no ingress hostname"
    cred = re.search(r"credentials-file:\s*(\S+)", text)
    if not cred:
        return f"{CF_CONFIG} has no credentials-file line"
    if _credentials_path(cred.group(1)) is None:
        return (f"credentials file not found: {cred.group(1)} "
                f"(also looked in {CF_DIR}/) — copy the tunnel credentials "
                f"JSON to {CF_DIR}/ and point credentials-file there")
    if not _cloudflared_bin():
        return "cloudflared binary not found in ~/.local/bin or the workdir"
    return "configured"


def _credentials_path(named: str) -> Path | None:
    """Resolve the yml's credentials-file on this machine.

    Teachers copy a .yml written on their own computer, where the path
    looks like /Users/<name>/.cloudflared/<id>.json — that path does not
    exist in the Muse VM. Fall back to the same filename under
    ~/.cloudflared/ instead of silently giving up."""
    p = Path(named).expanduser()
    if p.exists():
        return p
    alt = CF_DIR / p.name
    return alt if alt.exists() else None


def cloudflare_config() -> tuple[Path, str] | None:
    """(config path, public hostname) if a usable named tunnel is set up.

    The returned config is a runtime copy whose credentials-file points
    at the file's actual location in this VM."""
    if cloudflare_diagnosis() != "configured":
        return None
    text = CF_CONFIG.read_text()
    hostname = re.search(r"hostname:\s*([A-Za-z0-9.-]+)", text).group(1)
    named = re.search(r"credentials-file:\s*(\S+)", text).group(1)
    resolved = _credentials_path(named)
    runtime = CF_DIR / "simple-ars.runtime.yml"
    runtime.write_text(re.sub(r"credentials-file:\s*\S+",
                              f"credentials-file: {resolved}", text))
    runtime.chmod(0o600)
    return runtime, hostname


def _cloudflared_bin() -> str | None:
    for cand in (Path.home() / ".local" / "bin" / "cloudflared",
                 Path(__file__).resolve().parent / "cloudflared"):
        if cand.exists() and os.access(cand, os.X_OK):
            return str(cand)
    return None


# --- DNS shim (TCP, answers only what cloudflared edge discovery needs) ---

def _encode_name(name: str) -> bytes:
    out = b""
    for part in name.rstrip(".").split("."):
        out += bytes([len(part)]) + part.encode()
    return out + b"\x00"


def _dns_response(data: bytes) -> bytes:
    labels, i = [], 12
    while data[i] != 0:
        ln = data[i]
        labels.append(data[i + 1:i + 1 + ln].decode())
        i += 1 + ln
    name = ".".join(labels)
    qtype = struct.unpack(">H", data[i + 1:i + 3])[0]
    qend = i + 5
    answers, count = b"", 0
    if qtype == 33 and name.endswith("argotunnel.com"):
        for pri, host in enumerate(EDGE_HOSTS, start=1):
            rdata = struct.pack(">HHH", pri, 1, EDGE_PORT) + _encode_name(host)
            answers += b"\xc0\x0c" + struct.pack(">HHIH", 33, 1, 60, len(rdata)) + rdata
            count += 1
    elif qtype == 1 and name in EDGE_HOSTS:
        # region1 -> 127.0.0.1, region2 -> 127.0.0.2, so each region has
        # its own forwarder and a region1 outage still falls back.
        local = "127.0.0.1" if name == EDGE_HOSTS[0] else "127.0.0.2"
        answers += b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 60, 4) + socket.inet_aton(local)
        count = 1
    header = data[:2] + struct.pack(">HHHHH", 0x8180, 1, count, 0, 0)
    return header + data[12:qend] + answers


def _dns_client(conn: socket.socket) -> None:
    try:
        while True:
            hdr = conn.recv(2)
            if len(hdr) < 2:
                return
            ln = struct.unpack(">H", hdr)[0]
            data = b""
            while len(data) < ln:
                chunk = conn.recv(ln - len(data))
                if not chunk:
                    return
                data += chunk
            resp = _dns_response(data)
            conn.sendall(struct.pack(">H", len(resp)) + resp)
    except Exception:
        pass
    finally:
        conn.close()


def _serve_dns() -> socket.socket:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", DNS_PORT))
    srv.listen(50)

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=_dns_client, args=(conn,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return srv


# --- edge forwarder (127.0.0.1:7844 -> egress proxy CONNECT -> edge) ---

def _pipe(src: socket.socket, dst: socket.socket) -> None:
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except Exception:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass


def _serve_forwarder(proxy_url: str, bind_ip: str, edge_host: str) -> socket.socket:
    p = urlparse(proxy_url)
    auth = base64.b64encode(f"{p.username}:{p.password}".encode()).decode()
    target = f"{edge_host}:{EDGE_PORT}"

    def handle(client: socket.socket) -> None:
        try:
            upstream = socket.create_connection((p.hostname, p.port), timeout=15)
            upstream.sendall(
                f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n"
                f"Proxy-Authorization: Basic {auth}\r\n\r\n".encode())
            resp = b""
            while b"\r\n\r\n" not in resp:
                chunk = upstream.recv(4096)
                if not chunk:
                    raise ConnectionError("proxy closed")
                resp += chunk
            if b" 200 " not in resp.split(b"\r\n")[0]:
                raise ConnectionError("proxy CONNECT refused")
            threading.Thread(target=_pipe, args=(client, upstream), daemon=True).start()
            _pipe(upstream, client)
        except Exception:
            client.close()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((bind_ip, EDGE_PORT))
    srv.listen(50)

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=handle, args=(conn,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return srv


class CloudflareTunnel:
    """cloudflared subprocess + shim/forwarder sockets; stop() cleans all."""

    def __init__(self, proc: subprocess.Popen, servers: list[socket.socket]):
        self.proc = proc
        self.servers = servers

    def poll(self):
        return self.proc.poll()

    def terminate(self):
        if self.proc.poll() is None:
            self.proc.terminate()

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()

    def wait(self, timeout=None):
        try:
            return self.proc.wait(timeout=timeout)
        finally:
            for s in self.servers:
                # shutdown first: close() alone does not wake a thread
                # blocked in accept(), so the port stays bound and a
                # tunnel rebuild dies with "Address already in use".
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass
                try:
                    s.close()
                except Exception:
                    pass


def start_cloudflare(env: dict) -> tuple[CloudflareTunnel, str]:
    """Start shim + forwarder + cloudflared; return (tunnel, public URL).

    Raises RuntimeError if not configured or cloudflared dies immediately.
    Registration itself is proven by the caller's link gate.
    """
    cfg = cloudflare_config()
    if not cfg:
        raise RuntimeError("no Cloudflare named tunnel configured "
                           f"({CF_CONFIG} + credentials + cloudflared binary)")
    config_path, hostname = cfg
    proxy = env.get("https_proxy") or env.get("HTTPS_PROXY") or ""
    if not proxy:
        raise RuntimeError("no egress proxy env; Cloudflare edge unreachable")
    servers = [_serve_dns(),
               _serve_forwarder(proxy, "127.0.0.1", EDGE_HOSTS[0]),
               _serve_forwarder(proxy, "127.0.0.2", EDGE_HOSTS[1])]
    resolv = Path("/tmp/ars-resolv.cf")
    resolv.write_text("nameserver 127.0.0.1\noptions use-vc\n")
    cmd = ["unshare", "-rm", "bash", "-c",
           f"mount --bind {resolv} /etc/resolv.conf && "
           f"exec env NO_AUTOUPDATE=true {_cloudflared_bin()} tunnel --config {config_path} "
           f"run --protocol http2"]
    log_path = Path(__file__).resolve().parent / "tunnel" / "cloudflared.log"
    log_path.parent.mkdir(exist_ok=True)
    log = open(log_path, "wb")
    proc = subprocess.Popen(cmd, stdout=log, stderr=log, env=env)
    # Wait for edge registration so the link gate does not burn its
    # tries on a tunnel that is still connecting (502s).
    deadline = time.time() + 25
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        try:
            if b"Registered tunnel connection" in log_path.read_bytes()[-65536:]:
                break
        except Exception:
            pass
        time.sleep(0.5)
    return CloudflareTunnel(proc, servers), f"https://{hostname}"
