"""cloudflared supervisors: Quick Tunnel, and a Cloudflare named tunnel from its config file (design-plan §12)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import secrets
import shutil
import socket
import sys
import time
from pathlib import Path
from typing import Callable

import httpx
import yaml

from . import connecthttp, sshproxy

STARTUP_ATTEMPTS = 5  # tunnels in all at startup: no address (e.g. Cloudflare's 429) and failed echoes share it
ECHO_RETRY_WAIT_S = 3.0  # after a Quick Tunnel failed its echo test: kill it, wait, start a new one


def progress(stage: str, attempt: int, tunnel: str = "quick", attempts: int = STARTUP_ATTEMPTS) -> None:
    """One machine-readable line on stdout for launchers while a Quick Tunnel or Pinggy tunnel starts
    (docs/for-ai-agents.md): tunnel_starting (cloudflared or ssh started), tunnel_address (the tunnel got an
    address), tunnel_testing (waiting for the echo test). Each new tunnel starts again at tunnel_starting with the
    next attempt number."""
    line = {"stage": stage, "tunnel": tunnel, "attempt": attempt, "attempts": attempts}
    print(f"PROGRESS_JSON {json.dumps(line)}", flush=True)
ECHO_TIMEOUT_S = 90.0  # a new name answered 530 at Cloudflare for ~31 s after it registered (2026-12-13)
REGISTER_TIMEOUT_S = 20.0  # wait this long for "Registered tunnel connection", then test anyway
EDGE_HOST = "api.trycloudflare.com"  # an old name; Cloudflare's edge routes by host name
URL_RE = re.compile(r"https://[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com")  # not api.trycloudflare.com
CONFIG_FILES = [Path.home() / ".cloudflared" / "config.yaml", Path.home() / ".cloudflared" / "config.yml"]
INSTALL_COMMANDS = {
    "darwin": "brew install cloudflared",
    "win32": "winget install --id Cloudflare.cloudflared   (then open a new terminal)",
}


def install_hint(platform: str = sys.platform) -> str:
    how = INSTALL_COMMANDS.get(platform, "see https://developers.cloudflare.com/tunnel/downloads/")
    return f"Install cloudflared: {how} — or use --public-url / --no-tunnel"
CONFIG_HINT = (
    "Quick Tunnels refuse to start while ~/.cloudflared/config.yaml exists.\n"
    "Rename that file while presenting, or run your own tunnel and use --public-url."
)


class TunnelSetupError(Exception):
    """A tunnel that can't start, with a fix the user can apply. `code` is the machine-readable tunnel status
    code for launchers (TUNNEL_JSON, docs/for-ai-agents.md), or None."""

    def __init__(self, message: str = "", code: str | None = None):
        super().__init__(message)
        self.code = code


def tunnel_json(code: str, tunnel: str, message: str) -> None:
    """One machine-readable tunnel status line on stdout for launchers: TUNNEL_JSON {"code", "tunnel", "message"}.
    The message is English; launchers translate by code. Never put a token or an account name in it."""
    line = {"code": code, "tunnel": tunnel, "message": message}
    print(f"TUNNEL_JSON {json.dumps(line)}", flush=True)


def preflight(quick: bool = True) -> str:
    """Return the cloudflared path, or raise TunnelSetupError with a fix the user can apply."""
    exe = shutil.which("cloudflared")
    if exe is None:
        raise TunnelSetupError(install_hint(), code="cloudflared_missing")
    for f in CONFIG_FILES if quick else []:  # only Quick Tunnels refuse to start with a config.yaml
        if f.exists():
            raise TunnelSetupError(f"Found {f}.\n{CONFIG_HINT}")
    return exe


def read_named_config(path: str | Path, port: int) -> str:
    """Check a Cloudflare named-tunnel config file and return its public URL (https://<first hostname>).

    Raises TunnelSetupError with a fix when the file can't be used. The config must route its hostname to
    this server's port, or phones would reach whatever else listens there.
    """
    f = Path(path).expanduser()
    try:
        data = yaml.safe_load(f.read_text(encoding="utf-8"))
    except OSError as e:
        raise TunnelSetupError(f"can't read {f}: {e.strerror or e}") from e
    except yaml.YAMLError as e:
        raise TunnelSetupError(f"{f} is not valid YAML: {e}") from e
    if not isinstance(data, dict) or not data.get("tunnel"):
        raise TunnelSetupError(f"{f} has no `tunnel:` line (the tunnel name or id). See docs/tunnel-setup.md §2.")
    creds = data.get("credentials-file")
    if creds and not Path(str(creds)).expanduser().exists():
        raise TunnelSetupError(f"{f}: credentials-file {creds} does not exist. Copy the tunnel's .json file there, "
                               "or fix the path.")
    rules = data.get("ingress")
    rule = next((r for r in rules or [] if isinstance(r, dict) and r.get("hostname")), None)
    if rule is None:
        raise TunnelSetupError(f"{f} has no ingress rule with a hostname, e.g.\n"
                               f"  ingress:\n    - hostname: vote.example.com\n      service: http://127.0.0.1:{port}\n"
                               "    - service: http_status:404")
    host = str(rule["hostname"]).strip()
    service = str(rule.get("service", "")).rstrip("/")
    if service not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
        raise TunnelSetupError(f"{f}: {host} goes to {service or 'nothing'}, but simple-ars listens on "
                               f"http://127.0.0.1:{port}. Change its `service:` line, or start with --port.")
    return f"https://{host}"


# The longest one request of a link check may wait. A request through an egress proxy and a tunnel can take over
# 10 s (an AI agent's VM with Pinggy: about 12 s), so this is not short; it never goes past the check's deadline.
CHECK_REQUEST_S = 20.0


def check_client(url: str, transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """An httpx client for a link check of `url`, with the system's proxy settings. httpx refuses some NO_PROXY
    values when it makes the client (a bracketed IPv6 entry such as `[::1]` raises InvalidURL); then the proxy
    is picked by our own reading of them (sshproxy.py), which skips what it doesn't understand."""
    try:
        return httpx.AsyncClient(transport=transport)
    except httpx.InvalidURL:
        parts = httpx.URL(url)
        env = os.environ
        if parts.scheme == "http":
            proxy = (env.get("http_proxy") or env.get("HTTP_PROXY") or "").strip() or None
            if proxy and sshproxy.no_proxy_matches(parts.host, env.get("no_proxy") or env.get("NO_PROXY") or ""):
                proxy = None
        else:
            proxy = sshproxy.proxy_for(parts.host)
        return httpx.AsyncClient(transport=transport, trust_env=False, proxy=proxy)


def _left(deadline: float) -> float:
    """The time one request may take: up to CHECK_REQUEST_S, never past the deadline."""
    return max(0.5, min(CHECK_REQUEST_S, deadline - time.monotonic()))


async def self_test(url: str, timeout: float = 30.0, transport: httpx.AsyncBaseTransport | None = None) -> str:
    """Check a public address from this laptop, retrying until `timeout` (decisions.md Q45).

    "ok": GET <url>/healthz says ok and POST <url>/api/echo sends our nonce back.
    "no_post": the GET works but the POST echo never came back, so votes may not get through.
    "none": no answer at all. New trycloudflare hostnames can take a while to resolve on the laptop.

    An http:// address that fails the normal way is tried again through a CONNECT tunnel via the https
    proxy (connecthttp.py), for CONNECT-only egress proxies that refuse to forward plain HTTP. Not with a
    `transport` given (the caller then controls the network).
    """
    deadline = time.monotonic() + timeout
    get_ok = False
    proxy = connecthttp.proxy_for_url(url) if transport is None else None
    async with check_client(url, transport) as client:
        while time.monotonic() < deadline:
            try:
                r = await client.get(f"{url}/healthz", timeout=_left(deadline))
                if r.status_code == 200 and r.text.strip() == "ok":
                    get_ok = True
                    nonce = secrets.token_hex(8)
                    r = await client.post(f"{url}/api/echo", json={"nonce": nonce}, timeout=_left(deadline))
                    if r.status_code == 200 and r.json().get("nonce") == nonce:
                        return "ok"
            except (httpx.HTTPError, ValueError, AttributeError):
                pass
            if proxy is not None:
                result = await asyncio.to_thread(_self_test_via_connect, url, proxy,
                                                 max(0.1, min(CHECK_REQUEST_S, deadline - time.monotonic())))
                if result == "ok":
                    return "ok"
                get_ok = get_ok or result == "no_post"
            await asyncio.sleep(1.0)
    return "no_post" if get_ok else "none"


def _self_test_via_connect(url: str, proxy: str, timeout: float) -> str:
    """One try of self_test's GET + POST echo through a CONNECT tunnel via `proxy`: "ok", "no_post" or "none"."""
    got = connecthttp.check_get(f"{url}/healthz", proxy, timeout)
    if got is None or got[0] != 200 or got[1].strip() != b"ok":
        return "none"
    nonce = secrets.token_hex(8)
    got = connecthttp.check_post_json(f"{url}/api/echo", {"nonce": nonce}, proxy, timeout)
    try:
        if got is not None and got[0] == 200 and json.loads(got[1]).get("nonce") == nonce:
            return "ok"
    except (ValueError, AttributeError):
        pass
    return "no_post"


NO_POST_WARNING = ("warning: {url} answers, but a POST through it did not come back unchanged — votes may not "
                   "get through. Check your tunnel or proxy.")


async def edge_ip(host: str) -> str | None:
    """An IP of Cloudflare's edge that serves `host`, without asking any DNS about `host` itself.

    Looking up a brand-new trycloudflare name too early gets "not found", and resolvers (macOS, and
    public ones like 1.1.1.1) then cache that for a while, even for phones. So we never look it up: we use
    the IP of an old name instead, since Cloudflare's edge routes by host name.
    """
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(EDGE_HOST, 443, family=socket.AF_INET,
                                                             type=socket.SOCK_STREAM)
        return str(infos[0][4][0]) if infos else None
    except OSError:
        return None


async def echo_test(url: str, timeout: float = ECHO_TIMEOUT_S,
                    transport: httpx.AsyncBaseTransport | None = None) -> bool:
    """POST a random nonce through the tunnel to our /api/echo and check the same nonce comes back.

    The request goes to an edge IP with the tunnel's name as Host and TLS server name (the certificate is
    still checked against that name). Retried until `timeout`.
    """
    host = httpx.URL(url).host
    word = secrets.token_hex(8)
    deadline = time.monotonic() + timeout
    ip: str | None = None
    async with check_client(url, transport) as client:
        while time.monotonic() < deadline:
            if ip is None:
                ip = await edge_ip(host)
            if ip is not None:
                try:
                    r = await client.post(f"https://{ip}/api/echo", json={"nonce": word}, headers={"Host": host},
                                          extensions={"sni_hostname": host}, timeout=_left(deadline))
                    if r.status_code == 200 and r.json().get("nonce") == word:
                        return True
                except (httpx.HTTPError, ValueError, AttributeError):
                    pass
            await asyncio.sleep(1.0)
    return False


class QuickTunnel:
    """Runs `cloudflared tunnel --url`, reads the public URL, restarts with back-off if it exits.

    on_status(status, url) is called with status in starting | ready | unverified | no_post | down.
    """

    def __init__(self, exe: str, port: int, on_status: Callable[[str, str | None], None]):
        self.exe = exe
        self.port = port
        self.on_status = on_status
        self.proc: asyncio.subprocess.Process | None = None
        self.url: str | None = None
        self._stopping = False
        self.fatal: str | None = None
        self.last_error: str | None = None
        self.first_url = asyncio.get_event_loop().create_future()
        self._test_failed: str | None = None  # why this run's tunnel failed its startup echo test
        self._tries = 0  # startup tunnels started so far: no-address failures and failed echoes share the count

    async def run(self) -> None:
        backoff = 2.0
        while not self._stopping:
            started = time.monotonic()
            self._test_failed = None
            if not self.first_url.done():
                self._tries += 1  # this tunnel's number, shown in every progress line
                progress("tunnel_starting", self._tries)
            found = await self._run_once()
            if self._stopping or self.fatal:
                return
            if not self.first_url.done():
                if self._test_failed:
                    reason = f" ({self._test_failed})"
                else:
                    reason = f" (cloudflared said: {self.last_error})" if self.last_error else ""
                tries = self._tries
                if tries >= STARTUP_ATTEMPTS:
                    self._fail_first(f"cloudflared could not create a working tunnel after {tries} tries.{reason}")
                    return
                if self._test_failed:
                    print(f"Tunnel failed its test; starting a new one in {ECHO_RETRY_WAIT_S:.0f} s "
                          f"(try {tries + 1} of {STARTUP_ATTEMPTS})", file=sys.stderr, flush=True)
                    self.on_status("down", self.url)
                    await asyncio.sleep(ECHO_RETRY_WAIT_S)
                    continue
                print(f"Tunnel attempt {tries} failed{reason}; retrying in {backoff:.0f}s…", file=sys.stderr, flush=True)
            self.on_status("down", self.url)
            if time.monotonic() - started > 60:
                backoff = 2.0  # it ran for a while; restart quickly
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)

    async def _run_once(self) -> bool:
        """Run cloudflared until it exits. Returns whether it printed a public URL.

        Before the first address passed its echo test, a new address is tested (and the tunnel killed if
        it fails); the address is used only after it passed. After that, new addresses are used at once.
        """
        self.on_status("starting", self.url)
        self.proc = await asyncio.create_subprocess_exec(
            self.exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.port}",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        if self._stopping:  # stop() ran while cloudflared was starting, before self.proc was set
            await self._kill(self.proc)
            return False
        assert self.proc.stderr is not None
        found = False
        registered = asyncio.Event()
        test: asyncio.Task | None = None
        while True:
            line_b = await self.proc.stderr.readline()
            if not line_b:
                break
            line = line_b.decode(errors="replace")
            if " ERR " in line or line.startswith("failed") or " failed " in line.lower():
                self.last_error = line.strip()[-300:]
            if "config.yaml" in line and "quick tunnel" in line.lower():
                self.fatal = CONFIG_HINT
                self._fail_first(CONFIG_HINT)
            if "Registered tunnel connection" in line:
                registered.set()
            if not found:
                m = URL_RE.search(line)
                if m:
                    found = True
                    if self.first_url.done():  # after the first pass: today's path
                        self.url = m.group(0)
                        self.on_status("starting", self.url)  # QR codes can use it while we verify
                        asyncio.create_task(self._verify(self.url))
                    else:
                        progress("tunnel_address", self._tries)
                        test = asyncio.create_task(self._test_first(m.group(0), self.proc, registered))
        await self.proc.wait()
        if test is not None:
            if not test.done():  # cloudflared exited during the test
                test.cancel()
                self._test_failed = "cloudflared stopped before the tunnel passed its test"
            with contextlib.suppress(asyncio.CancelledError):
                await test
        return found

    async def _test_first(self, url: str, proc: asyncio.subprocess.Process, registered: asyncio.Event) -> None:
        """Startup: prove `url` with an echo through the tunnel; use it if it passes, else kill cloudflared."""
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(registered.wait(), REGISTER_TIMEOUT_S)  # the echo test is the real proof
        print(f"Waiting for the tunnel to be ready (try {self._tries} of {STARTUP_ATTEMPTS}); a new tunnel usually needs about 30 s…",
              file=sys.stderr, flush=True)
        progress("tunnel_testing", self._tries)
        if await echo_test(url):
            if self._stopping or proc.returncode is not None:
                return
            self.url = url
            self.on_status("ready", url)  # the echo proved more than _verify would
            if not self.first_url.done():
                self.first_url.set_result(url)
            return
        self._test_failed = f"the tunnel at {url} did not pass its test within {ECHO_TIMEOUT_S:.0f} s"
        await self._kill(proc)

    def _fail_first(self, msg: str) -> None:
        if not self.first_url.done():
            self.first_url.set_exception(TunnelSetupError(msg))

    async def _verify(self, url: str) -> None:
        # Querying a brand-new hostname too early makes macOS cache "not found" for a while, so wait a bit.
        await asyncio.sleep(5)
        reported = None
        while url == self.url and self.proc and self.proc.returncode is None:
            result = await self_test(url, timeout=30)
            if url != self.url:
                return
            if result == "ok":
                self.on_status("ready", url)
                return
            status = "no_post" if result == "no_post" else "unverified"
            if status != reported:
                self.on_status(status, url)
                if status == "no_post":
                    print(NO_POST_WARNING.format(url=url), file=sys.stderr, flush=True)
                reported = status
            await asyncio.sleep(5)

    async def stop(self) -> None:
        self._stopping = True
        if self.proc:
            await self._kill(self.proc)

    @staticmethod
    async def _kill(p: asyncio.subprocess.Process) -> None:
        if p.returncode is None:
            p.terminate()
            try:
                await asyncio.wait_for(p.wait(), 5)
            except asyncio.TimeoutError:
                p.kill()


class NamedTunnel(QuickTunnel):
    """Runs `cloudflared tunnel --config FILE run` for a Cloudflare named tunnel. The URL is fixed (the
    config's hostname), so a restart never changes it. Same restart and back-off as the Quick Tunnel."""

    def __init__(self, exe: str, config: str | Path, url: str, on_status: Callable[[str, str | None], None]):
        super().__init__(exe, 0, on_status)
        self.config = str(Path(config).expanduser())
        self.url = url

    async def _run_once(self) -> bool:
        """Run cloudflared until it exits. Returns whether it connected to Cloudflare."""
        self.on_status("starting", self.url)
        self.proc = await asyncio.create_subprocess_exec(
            self.exe, "tunnel", "--no-autoupdate", "--config", self.config, "run",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        if self._stopping:  # stop() ran while cloudflared was starting, before self.proc was set
            await self._kill(self.proc)
            return False
        assert self.proc.stderr is not None
        found = False
        while True:
            line_b = await self.proc.stderr.readline()
            if not line_b:
                break
            line = line_b.decode(errors="replace")
            if " ERR " in line or " failed " in line.lower():
                self.last_error = line.strip()[-300:]
            if not found and "Registered tunnel connection" in line:
                found = True
                if not self.first_url.done():
                    self.first_url.set_result(self.url)
                asyncio.create_task(self._verify(self.url))
        await self.proc.wait()
        return found
