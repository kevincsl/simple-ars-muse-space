"""cloudflared supervisors: Quick Tunnel, and a Cloudflare named tunnel from its config file (design-plan §12)."""

from __future__ import annotations

import asyncio
import contextlib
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

STARTUP_ATTEMPTS = 5  # tunnels in all at startup: no address (e.g. Cloudflare's 429) and failed echoes share it
ECHO_RETRY_WAIT_S = 3.0  # after a Quick Tunnel failed its echo test: kill it, wait, start a new one
ECHO_TIMEOUT_S = 30.0  # new names can take a few seconds to work at Cloudflare
REGISTER_TIMEOUT_S = 20.0  # wait this long for "Registered tunnel connection", then test anyway
DOH_URL = "https://1.1.1.1/dns-query"  # an IP: reaching it needs no lookup
EDGE_FALLBACK_HOST = "api.trycloudflare.com"  # an old name; Cloudflare's edge routes by host name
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
    pass


def preflight(quick: bool = True) -> str:
    """Return the cloudflared path, or raise TunnelSetupError with a fix the user can apply."""
    exe = shutil.which("cloudflared")
    if exe is None:
        raise TunnelSetupError(install_hint())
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


async def wait_healthy(url: str, timeout: float = 30.0) -> bool:
    """Poll <url>/healthz until it says ok. New trycloudflare hostnames can take a few seconds to resolve."""
    deadline = time.monotonic() + timeout
    async with httpx.AsyncClient(timeout=5.0) as client:
        while time.monotonic() < deadline:
            try:
                r = await client.get(f"{url}/healthz")
                if r.status_code == 200 and r.text.strip() == "ok":
                    return True
            except httpx.HTTPError:
                pass
            await asyncio.sleep(1.0)
    return False


async def edge_ip(host: str, transport: httpx.AsyncBaseTransport | None = None) -> str | None:
    """An IP of Cloudflare's edge for `host`, without asking the laptop's DNS about `host` itself.

    On macOS, looking up a brand-new trycloudflare name too early can fail and cache "not found" for a
    working tunnel. So: Cloudflare's DNS over HTTPS first; if that is blocked, the IP of an old name.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0, transport=transport) as client:
            r = await client.get(DOH_URL, params={"name": host, "type": "A"},
                                 headers={"accept": "application/dns-json"})
            for answer in r.json().get("Answer") or []:
                if answer.get("type") == 1 and answer.get("data"):
                    return str(answer["data"])
    except (httpx.HTTPError, ValueError, AttributeError):
        pass
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(EDGE_FALLBACK_HOST, 443, family=socket.AF_INET,
                                                             type=socket.SOCK_STREAM)
        return str(infos[0][4][0]) if infos else None
    except OSError:
        return None


async def echo_test(url: str, timeout: float = ECHO_TIMEOUT_S,
                    transport: httpx.AsyncBaseTransport | None = None) -> bool:
    """Send a random word through the tunnel to our /healthz and check the same word comes back.

    The request goes to an edge IP with the tunnel's name as Host and TLS server name (the certificate is
    still checked against that name). Retried until `timeout`.
    """
    host = httpx.URL(url).host
    word = secrets.token_hex(8)
    deadline = time.monotonic() + timeout
    ip: str | None = None
    async with httpx.AsyncClient(timeout=5.0, transport=transport) as client:
        while time.monotonic() < deadline:
            if ip is None:
                ip = await edge_ip(host, transport=transport)
            if ip is not None:
                try:
                    r = await client.get(f"https://{ip}/healthz", params={"echo": word}, headers={"Host": host},
                                         extensions={"sni_hostname": host})
                    if r.status_code == 200 and r.text.strip() == word:
                        return True
                except httpx.HTTPError:
                    pass
            await asyncio.sleep(1.0)
    return False


class QuickTunnel:
    """Runs `cloudflared tunnel --url`, reads the public URL, restarts with back-off if it exits.

    on_status(status, url) is called with status in starting | ready | unverified | down.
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
        self._tries = 0  # startup tunnels started so far (for the progress line)

    async def run(self) -> None:
        backoff = 2.0
        tries = 0  # startup only: tunnels that gave no address or failed the echo test
        while not self._stopping:
            started = time.monotonic()
            self._test_failed = None
            found = await self._run_once()
            if self._stopping or self.fatal:
                return
            if not self.first_url.done():
                tries += 1
                if self._test_failed:
                    reason = f" ({self._test_failed})"
                else:
                    reason = f" (cloudflared said: {self.last_error})" if self.last_error else ""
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
        self._tries += 1
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(registered.wait(), REGISTER_TIMEOUT_S)  # the echo test is the real proof
        print(f"Testing the tunnel (try {self._tries} of {STARTUP_ATTEMPTS})…", file=sys.stderr, flush=True)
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
        first = True
        while url == self.url and self.proc and self.proc.returncode is None:
            ok = await wait_healthy(url, timeout=30)
            if url != self.url:
                return
            if ok:
                self.on_status("ready", url)
                return
            if first:
                self.on_status("unverified", url)
                first = False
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
