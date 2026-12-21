"""Pinggy tunnels over the system ssh client (decisions.md Q69): `--pinggy free` (TCP mode, a plain-http
address) and `--pinggy pro` (HTTP mode, https, needs SIMPLE_ARS_PINGGY_TOKEN).

ssh runs as `ssh -F <our config> -T -R0:127.0.0.1:<port> <host>`. All its options are in that config file
(`ssh_config.<process id>`, one per engine), which is private (0600, or owner-only by icacls on Windows),
rewritten before each start and deleted when the tunnel stops; with -F the user's own ~/.ssh/config is never read. The Pro token is the ssh user name, so it is
only in that file, never on the command line (where other programs could see it in the process list) and
never printed. Pinggy needs no key, but without one ssh falls back to asking for a password, so we offer a
throwaway key of our own (made once with ssh-keygen and kept in the same folder) and never the user's keys.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import sshproxy
from .tunnel import NO_POST_WARNING, QuickTunnel, TunnelSetupError, progress, self_test, tunnel_json

TOKEN_ENV = "SIMPLE_ARS_PINGGY_TOKEN"
HOSTS = {"free": "a.pinggy.io", "pro": "pro.pinggy.io"}
TUNNEL_NAMES = {"free": "pinggy", "pro": "pinggy-pro"}  # the `tunnel` value in TUNNEL_JSON lines
FOLDER_NAME = ".pinggy"  # under the runs folder
CONFIG_NAME = "ssh_config"  # + ".<process id>": engines sharing a runs folder each write and delete their own
KNOWN_HOSTS_NAME = "pinggy_known_hosts"
KEY_NAME = "pinggy_key"
KEY_COMMENT = "simple-ars-pinggy"
STARTUP_ATTEMPTS = 3  # ssh starts before giving up at startup: no address and failed checks share the count
GATE_TIMEOUT_S = 30.0  # the startup check (GET /healthz + POST /api/echo through the public address)
EXPIRED_AFTER_S = 55 * 60  # a Free session ends after 60 minutes (Pinggy says so at start); 55+ counts as that
MAX_LINE = 4096  # Pinggy's stats line grows without a newline; longer pieces are cut, never buffered whole
TOKEN_MAX = 200
TOKEN_FORBIDDEN = set("@\"'\\%$`")
# Keywords after "+" that change Pinggy's tunnel type. Pro must stay in HTTP mode, so they are dropped.
TYPE_KEYWORDS = {"tcp", "tls", "tlstcp", "udp"}

TOKEN_RULE = ("A Pinggy access token is 1 to 200 letters, digits and keyboard symbols, with no spaces, does not "
              "start with '-', and has none of @ \" ' \\ % $ `. Paste only the token (the code before "
              "@pro.pinggy.io in your Pinggy dashboard command), or the whole command.")

MESSAGES = {
    "token_missing": f"Pinggy Pro needs an access token: set {TOKEN_ENV} in the environment or in .env.",
    "token_invalid": "Pinggy did not accept the access token (it opened a free tunnel instead). Check the token in "
                     "your Pinggy dashboard; if you made a new one, set the new one.",
    "connection_blocked": "Could not connect to Pinggy with ssh on port 443{via}. Check the network. In an AI "
                          "agent's VM, check that the host agent allows this network connection (a network "
                          "permission may be waiting for approval).",
    "gate_failed_no_post": "The tunnel at {url} answers, but a POST through it did not come back unchanged, so "
                           "votes may not get through.",
    "gate_failed_none": "The tunnel at {url} did not answer through Pinggy.",
    "session_expired": "The free Pinggy session reached its 60-minute limit. Reconnecting: the audience address "
                       "changes, so phones must scan the new QR code.",
    "ssh_missing": "No ssh client found (ssh and ssh-keygen). Pinggy tunnels use the system ssh. Windows 10 and "
                   "11: turn on the OpenSSH Client optional feature. Linux: install openssh-client. macOS has ssh.",
}

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
TCP_RE = re.compile(r"tcp://([A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?):(\d{1,5})\b")
HTTPS_RE = re.compile(r"https://([A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)(:\d{1,5})?(?![A-Za-z0-9.-])")
NOT_TUNNELS = {"pinggy.io", "www.pinggy.io", "dashboard.pinggy.io"}
PASTED_RE = re.compile(r"@[A-Za-z0-9.-]*pinggy\.io\b")


# ---- the token ----

def parse_token(raw: str) -> str:
    """The token from what the user gave: the token alone, `<token>@pro.pinggy.io`, or the whole dashboard
    command (the part before the `@` and after the last space). Never runs or keeps anything else.
    Raises TunnelSetupError(code="token_invalid") with the rule, never with the input."""
    s = (raw or "").strip()
    m = PASTED_RE.search(s)
    if m:
        s = re.split(r"\s", s[:m.start()])[-1]
    if "+" in s:  # "<token>+tcp": keep the token, drop keywords that would leave HTTP mode
        head, *keywords = s.split("+")
        s = "+".join([head, *(k for k in keywords if k.lower() not in TYPE_KEYWORDS)])
    if (not 1 <= len(s) <= TOKEN_MAX or s.startswith("-")
            or any(not 33 <= ord(c) <= 126 or c in TOKEN_FORBIDDEN for c in s)):
        raise TunnelSetupError(TOKEN_RULE, code="token_invalid")
    return s


def token_from_env(environ=None) -> str:
    """The Pro token from SIMPLE_ARS_PINGGY_TOKEN (the environment, which .env was read into at start)."""
    environ = os.environ if environ is None else environ
    raw = environ.get(TOKEN_ENV, "")
    if not raw.strip():
        raise TunnelSetupError(MESSAGES["token_missing"], code="token_missing")
    return parse_token(raw)


def forget_token(environ=None) -> None:
    """Take the token out of the environment once prepare() has read it, so the programs simple-ars starts
    (claude -p, agy, codex, the PDF browser, ssh and its proxy helper) never get it. From then on it lives only
    in PinggySetup and the ssh config file."""
    (os.environ if environ is None else environ).pop(TOKEN_ENV, None)


# ---- ssh, its key and config ----

def find_tool(name: str, which: Callable[[str], str | None], platform: str = sys.platform,
              environ=None) -> str | None:
    """`ssh` or `ssh-keygen` on PATH; on Windows also the built-in OpenSSH (Windows 10 and later) in
    %SystemRoot%\\System32\\OpenSSH, since some launchers start programs with a PATH that lacks it."""
    exe = which(name)
    if exe is None and platform == "win32":
        root = (os.environ if environ is None else environ).get("SystemRoot") or r"C:\Windows"
        built_in = Path(root) / "System32" / "OpenSSH" / f"{name}.exe"
        if built_in.is_file():
            exe = str(built_in)
    return exe


def find_ssh(which: Callable[[str], str | None] | None = None, platform: str = sys.platform,
             environ=None) -> str:
    exe = find_tool("ssh", which or shutil.which, platform, environ)
    if exe is None:
        raise TunnelSetupError(MESSAGES["ssh_missing"], code="ssh_missing")
    return exe


def owner_only(path: Path, run=subprocess.run, platform: str = sys.platform) -> None:
    """Make a file readable by its owner only. Windows ssh refuses a private key others can read, and POSIX
    permission bits mean nothing there, so on Windows the inherited rights are replaced with icacls, granted to
    DOMAIN\\user (a bare user name can match another account of the same name). A failure leaves one warning
    line on stderr, naming only the file."""
    if platform == "win32":
        user = os.environ.get("USERNAME", "")
        domain = os.environ.get("USERDOMAIN", "")
        ok = False
        if user:
            who = f"{domain}\\{user}" if domain else user
            try:
                # ssh-keygen writes Administrators (S-1-5-32-544) and SYSTEM (S-1-5-18) as explicit entries,
                # which /inheritance:r keeps: remove them too, so only the user is left (tested on Windows 11)
                ok = run(["icacls", str(path), "/inheritance:r", "/grant:r", f"{who}:F",
                          "/remove:g", "*S-1-5-32-544", "*S-1-5-18"],
                         capture_output=True, check=False, timeout=30).returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
        if not ok:
            print(f"Warning: could not make {path.name} readable only by you (icacls failed).",
                  file=sys.stderr, flush=True)
        return
    with contextlib.suppress(OSError):
        os.chmod(path, 0o600)


def private_folder(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        with contextlib.suppress(OSError):
            os.chmod(folder, 0o700)


def ensure_key(key: Path, keygen: str, run=subprocess.run, platform: str = sys.platform) -> None:
    """Our throwaway ed25519 key for Pinggy: made once with ssh-keygen and kept between runs; made again when
    it is missing or ssh-keygen can't read it."""
    private_folder(key.parent)
    if key.exists():
        ok = run([keygen, "-y", "-P", "", "-f", str(key)], capture_output=True, check=False, timeout=30)
        if ok.returncode == 0:
            owner_only(key, run, platform)
            return
        for f in (key, key.with_suffix(".pub")):
            with contextlib.suppress(OSError):
                f.unlink()
    made = run([keygen, "-q", "-t", "ed25519", "-N", "", "-f", str(key), "-C", KEY_COMMENT],
               capture_output=True, check=False, timeout=60)
    if made.returncode != 0 or not key.exists():
        raise TunnelSetupError(f"ssh-keygen could not make the Pinggy key {key}: "
                               f"{(made.stderr or '').strip()[-200:] or 'no reason given'}", code="ssh_missing")
    owner_only(key, run, platform)


def wanted_proxy(mode: str, environ=None) -> str | None:
    """The egress proxy ssh must go through (https_proxy / HTTPS_PROXY, unless NO_PROXY lists the host)."""
    return sshproxy.proxy_for(HOSTS[mode], environ)


def _pct(s: str) -> str:
    return s.replace("%", "%%")  # ssh expands %-tokens in these options


def _quoted(path: Path) -> str:
    """A path as one double-quoted ssh config value: backslashes and double quotes escaped with a backslash
    (ssh reads them back as they were), % doubled. ssh would also expand ${...}; prepare() refuses such folders."""
    s = path.as_posix().replace("\\", "\\\\").replace('"', '\\"')
    return f'"{_pct(s)}"'


def proxy_command(python: str = sys.executable, platform: str = sys.platform) -> str:
    """The ProxyCommand value: our stdlib-only helper (sshproxy.py), run with `python -I` so nothing from its
    folder or the PYTHON* variables is loaded. On macOS and Linux ssh runs the value with $SHELL, so we start ssh
    with SHELL=/bin/sh (ssh_env) and quote for /bin/sh; Windows ssh starts it directly (hence double quotes)."""
    script = str(Path(sshproxy.__file__).resolve())
    if platform == "win32":
        q = lambda s: f'"{s}"'  # noqa: E731
    else:
        q = shlex.quote
    return f"{_pct(q(python))} -I {_pct(q(script))} %h %p"


def config_text(mode: str, known_hosts: Path, key: Path, token: str | None, proxy_command: str | None) -> str:
    """The ssh config for one tunnel, built here in Python (never through a shell). Each option and why an
    unattended tunnel needs it is noted below."""
    user = "tcp" if mode == "free" else f'"{token}"'
    lines = [
        "# simple-ars: ssh settings for one Pinggy tunnel. Written at each start, deleted when it stops.",
        f"Host {HOSTS[mode]}",
        # Free: the user name `tcp` asks for a TCP tunnel (Free HTTP shows a screening page to every phone).
        # Pro: the access token is the user name; Pinggy then opens an HTTP(S) tunnel on its fixed address.
        f"  User {user}",
        "  Port 443",  # Pinggy listens on 443, which most networks let out
        # The first connection stores Pinggy's key in our own file (it has been the same key every time, direct
        # and through a proxy); later a changed key is refused. The user's ~/.ssh/known_hosts is never touched.
        "  StrictHostKeyChecking accept-new",
        f"  UserKnownHostsFile {_quoted(known_hosts)}",
        # Only our throwaway key is offered: without any key ssh falls back to a password prompt.
        f"  IdentityFile {_quoted(key)}",
        "  IdentitiesOnly yes",  # never the user's own keys
        "  IdentityAgent none",  # nor keys from a running ssh-agent
        "  BatchMode yes",  # never wait for a password or a question in the terminal
        "  ServerAliveInterval 30",  # notice a dead connection within about 90 s, then reconnect
        "  ServerAliveCountMax 3",
        "  ExitOnForwardFailure yes",  # no forward means no tunnel: exit, so we restart
        "  RequestTTY no",  # no terminal: Pinggy prints its addresses as plain lines
        "  LogLevel ERROR",  # only real errors on stderr
        "  ConnectTimeout 20",
    ]
    if proxy_command:
        lines.append(f"  ProxyCommand {proxy_command}")  # through the egress proxy (sshproxy.py)
    return "\n".join(lines) + "\n"


def config_path(folder: Path, pid: int | None = None) -> Path:
    """This process's ssh config file. The key and known_hosts are shared by every engine on the runs folder."""
    return folder / f"{CONFIG_NAME}.{os.getpid() if pid is None else pid}"


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # e.g. another user's process
    return True


def remove_stale_configs(folder: Path, alive: Callable[[int], bool] = _pid_alive,
                         platform: str = sys.platform) -> None:
    """Delete config files (which may hold the token) left by engines that ended without cleaning up. Not on
    Windows, where os.kill would end the process instead of checking it."""
    if platform == "win32":
        return
    for f in folder.glob(f"{CONFIG_NAME}.*"):
        pid = f.name[len(CONFIG_NAME) + 1:]
        if pid.isdigit() and int(pid) != os.getpid() and not alive(int(pid)):
            with contextlib.suppress(OSError):
                f.unlink()


def write_config(path: Path, text: str, run=subprocess.run, platform: str = sys.platform) -> None:
    """Write the config readable by its owner only (0600 in a 0700 folder; icacls on Windows)."""
    private_folder(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    owner_only(path, run, platform)  # also for a file that already existed with other bits


def ssh_env(platform: str = sys.platform, environ=None) -> dict[str, str] | None:
    """ssh's environment: ours, but with SHELL=/bin/sh on macOS and Linux, since ssh runs ProxyCommand with
    $SHELL and a login shell like fish, nushell or pwsh may not read our /bin/sh quoting. None on Windows."""
    if platform == "win32":
        return None
    environ = os.environ if environ is None else environ
    return {**environ, "SHELL": "/bin/sh"}


def ssh_command(ssh: str, config: Path, port: int, mode: str) -> list[str]:
    # -T: no terminal. -R0:…: Pinggy picks the public side; ours is 127.0.0.1, never `localhost` (Windows tried
    # ::1 first, where nothing listens). No user name here: it is in the config.
    return [ssh, "-F", str(config), "-T", f"-R0:127.0.0.1:{port}", HOSTS[mode]]


# ---- Pinggy's output ----

def parse_url(line: str, mode: str) -> str | None:
    """The public address in one line of Pinggy's output, or None. Free (TCP) prints `tcp://host:port`, which
    phones reach as `http://host:port`; Pro prints its https address. Stats lines (`RB: …`) have neither."""
    line = ANSI_RE.sub("", line)
    if mode == "free":
        m = TCP_RE.search(line)
        return f"http://{m.group(1).lower()}:{m.group(2)}" if m else None
    for m in HTTPS_RE.finditer(line):
        if m.group(1).lower() not in NOT_TUNNELS:
            return f"https://{m.group(1).lower()}{m.group(2) or ''}"
    return None


def is_free_host(url: str) -> bool:
    """A Pinggy free-tier address (e.g. *.free.pinggy.net, *.run.pinggy-free.link)."""
    host = re.sub(r"^\w+://", "", url).split("/")[0].split(":")[0].lower()
    return bool(re.search(r"(^|\.)free\.|pinggy-free\.", host))


async def read_lines(stream: asyncio.StreamReader):
    """Lines split at \\n or \\r, read in chunks: a line that grows without a newline (Pinggy's stats) never
    overruns a buffer; pieces longer than MAX_LINE are handed on cut."""
    buf = ""
    while chunk := await stream.read(4096):
        buf += chunk.decode(errors="replace")
        parts = re.split(r"[\r\n]", buf)
        buf = parts.pop()
        for part in parts:
            yield part
        while len(buf) > MAX_LINE:
            yield buf[:MAX_LINE]
            buf = buf[MAX_LINE:]
    if buf:
        yield buf


@dataclass
class PinggySetup:
    """What a Pinggy tunnel needs, checked before the server starts. The token never shows in its repr."""
    mode: str
    ssh: str
    folder: Path
    key: Path
    token: str | None = field(default=None, repr=False)
    proxy: str | None = field(default=None, repr=False)


def prepare(mode: str, runs_dir: Path, environ=None, which=None, run=subprocess.run,
            platform: str = sys.platform) -> PinggySetup:
    """Check ssh, ssh-keygen and (for Pro) the token, and make our key, before anything starts.
    Raises TunnelSetupError with a code."""
    if "${" in str(runs_dir) or "${" in str(Path(runs_dir).absolute()):
        raise TunnelSetupError(f"The runs folder {runs_dir} has \"${{\" in its path, which ssh would read as an "
                               "environment variable. Use a runs folder without \"${\" for Pinggy.")
    which = which or shutil.which
    ssh = find_ssh(which, platform, environ)
    keygen = find_tool("ssh-keygen", which, platform, environ)
    if keygen is None:
        raise TunnelSetupError(MESSAGES["ssh_missing"], code="ssh_missing")
    token = token_from_env(environ) if mode == "pro" else None
    folder = Path(runs_dir) / FOLDER_NAME
    key = folder / KEY_NAME
    ensure_key(key, keygen, run=run, platform=platform)
    remove_stale_configs(folder, platform=platform)
    return PinggySetup(mode=mode, ssh=ssh, folder=folder, key=key, token=token, proxy=wanted_proxy(mode, environ))


# ---- the tunnel ----

class PinggyTunnel(QuickTunnel):
    """Runs ssh to Pinggy and restarts it with back-off when it exits (the Quick Tunnel's supervisor).

    Startup: each address must pass `self_test` before it is used; up to STARTUP_ATTEMPTS ssh starts.
    Later: a new address is used at once and checked in the background. Every failure is reported as a
    TUNNEL_JSON line with its code. Exit codes say nothing (ssh exits 255 for every disconnect), so failures
    are told apart by what Pinggy printed and how long the session lasted.
    """

    def __init__(self, setup: PinggySetup, port: int, on_status: Callable[[str, str | None], None]):
        super().__init__(setup.ssh, port, self._status)
        self._on_status = on_status
        self._problem = False  # a TUNNEL_JSON problem code was printed since the tunnel last worked
        self._ready_url: str | None = None  # the address that last passed its check
        self.setup = setup
        self.mode = setup.mode
        self.name = TUNNEL_NAMES[setup.mode]
        self.config_path = config_path(setup.folder)
        self.known_hosts = setup.folder / KNOWN_HOSTS_NAME
        self._gate: str | None = None  # "no_post" / "none" when this start's address failed the startup check
        self._blocked = False  # connection_blocked already reported since the last working address
        self._expired_line = False

    def _scrub(self, text: str) -> str:
        if self.setup.token:
            text = text.replace(self.setup.token, "<token>")
        return text

    def report(self, code: str, message: str | None = None) -> None:
        tunnel_json(code, self.name, self._scrub(message or MESSAGES[code]))
        self._problem = code != "ok"

    def _status(self, status: str, url: str | None) -> None:
        """Pass the status on; when the tunnel works again after a reported problem, say so with code "ok", so a
        launcher can clear the problem it shows (a Pro reconnect on the same address prints no READY_JSON)."""
        if status == "ready" and self._problem:
            self.report("ok", f"The Pinggy tunnel works again at {url}.")
        if status == "ready" and url:
            if self._ready_url is not None:  # a reconnect: leave a trace in the log
                same = "same address" if url == self._ready_url else "new address"
                print(f"Pinggy tunnel reconnected: {url} ({same})", file=sys.stderr, flush=True)
            self._ready_url = url
        self._on_status(status, url)

    def _blocked_message(self) -> str:
        via = " through the proxy" if self.setup.proxy else ""
        msg = MESSAGES["connection_blocked"].format(via=via)
        if self.last_error:
            msg += f" (ssh said: {self.last_error})"
        return self._scrub(msg)

    def _fail_first(self, msg: str, code: str | None = None) -> None:
        if not self.first_url.done():
            self.first_url.set_exception(TunnelSetupError(self._scrub(msg), code=code))

    def _progress(self, stage: str) -> None:
        progress(stage, self._tries, self.name, STARTUP_ATTEMPTS)

    def write_config(self) -> None:
        proxy = proxy_command() if self.setup.proxy else None
        write_config(self.config_path,
                     config_text(self.mode, self.known_hosts, self.setup.key, self.setup.token, proxy))

    def remove_config(self) -> None:
        with contextlib.suppress(OSError):
            self.config_path.unlink()

    async def run(self) -> None:
        backoff = 2.0
        try:
            while not self._stopping:
                started = time.monotonic()
                self._test_failed = self._gate = None
                self._expired_line = False
                if not self.first_url.done():
                    self._tries += 1
                    self._progress("tunnel_starting")
                self.write_config()
                found = await self._run_once()
                if self._stopping or self.fatal:
                    return
                lasted = time.monotonic() - started
                if not self.first_url.done():
                    if self._tries >= STARTUP_ATTEMPTS:
                        if self._gate:
                            code = f"gate_failed_{self._gate}"
                            msg = MESSAGES[code].format(url=self.url or "the Pinggy address")
                        else:
                            code, msg = "connection_blocked", self._blocked_message()
                        self.report(code, msg)
                        self._fail_first(msg, code)
                        return
                    why = self._test_failed or self._blocked_message()
                    print(f"Pinggy tunnel try {self._tries} failed ({self._scrub(why)}); trying again in "
                          f"{backoff:.0f} s (try {self._tries + 1} of {STARTUP_ATTEMPTS})", file=sys.stderr, flush=True)
                else:
                    self.on_status("down", self.url)
                    if self.mode == "free" and found and (lasted >= EXPIRED_AFTER_S or self._expired_line):
                        self.report("session_expired")
                        print(MESSAGES["session_expired"], file=sys.stderr, flush=True)
                        backoff = 2.0
                        await asyncio.sleep(1.0)
                        continue
                    if not found and not self._blocked:
                        self._blocked = True
                        msg = self._blocked_message()
                        self.report("connection_blocked", msg)
                        print(f"Pinggy tunnel lost: {msg}", file=sys.stderr, flush=True)
                if lasted > 60:
                    backoff = 2.0  # it ran for a while; reconnect quickly
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)
        finally:
            self.remove_config()

    async def _run_once(self) -> bool:
        """Run ssh until it exits. Returns whether Pinggy gave an address."""
        self.on_status("starting", self.url)
        self.last_error = None
        self.proc = await asyncio.create_subprocess_exec(
            *ssh_command(self.exe, self.config_path, self.port, self.mode),
            stdin=asyncio.subprocess.PIPE,  # kept open: an end of input could end the session
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=ssh_env(),
        )
        proc = self.proc
        if self._stopping:  # stop() ran while ssh was starting
            await self._kill(proc)
            return False
        assert proc.stdout is not None and proc.stderr is not None
        found = False
        test: asyncio.Task | None = None

        async def read_err() -> None:
            async for line in read_lines(proc.stderr):
                line = ANSI_RE.sub("", line).strip()
                if line and "Pseudo-terminal will not be allocated" not in line:
                    self.last_error = self._scrub(line)[-300:]

        async def read_out() -> None:
            nonlocal found, test
            # Pinggy's own lines. The "You are authenticated as <email>" line is never printed or kept.
            async for line in read_lines(proc.stdout):
                low = line.lower()
                if self.mode == "pro" and "not authenticated" in low:
                    self._token_rejected(proc)
                    continue  # keep reading until ssh ends, so its pipe never fills
                if "expired" in low or "time exceeded" in low:  # Pinggy prints "Time exceeded" at 60 minutes
                    self._expired_line = True
                if found or self.fatal:
                    continue
                url = parse_url(line, self.mode)
                if not url:
                    continue
                if self.mode == "pro" and is_free_host(url):
                    self._token_rejected(proc)
                    continue
                found = True
                self._blocked = False
                self.url = url
                if self.first_url.done():  # a reconnect: use it now, check it in the background
                    self.on_status("starting", url)
                    asyncio.create_task(self._verify(url))
                else:
                    self._progress("tunnel_address")
                    test = asyncio.create_task(self._test_first(url, proc))

        await asyncio.gather(read_out(), read_err())
        await proc.wait()
        if test is not None:
            if not test.done():
                test.cancel()
                self._test_failed = "ssh stopped before the tunnel passed its check"
            with contextlib.suppress(asyncio.CancelledError):
                await test
        return found

    def _token_rejected(self, proc: asyncio.subprocess.Process) -> None:
        if self.fatal:
            return
        self.fatal = MESSAGES["token_invalid"]
        self.report("token_invalid")
        self._fail_first(MESSAGES["token_invalid"], "token_invalid")
        if proc.returncode is None:
            proc.terminate()

    async def _test_first(self, url: str, proc: asyncio.subprocess.Process) -> None:
        """Startup: prove `url` with GET /healthz and POST /api/echo through Pinggy; else end this ssh."""
        self._progress("tunnel_testing")
        print(f"Checking the Pinggy tunnel at {url} (try {self._tries} of {STARTUP_ATTEMPTS})…",
              file=sys.stderr, flush=True)
        result = await self_test(url, timeout=GATE_TIMEOUT_S)
        if self._stopping or proc.returncode is not None:
            return
        if result == "ok":
            self.on_status("ready", url)
            if not self.first_url.done():
                self.first_url.set_result(url)
            return
        self._gate = result
        self._test_failed = f"the tunnel at {url} did not pass its check" + \
            (": a POST did not come back unchanged" if result == "no_post" else "")
        await self._kill(proc)

    async def stop(self) -> None:
        await super().stop()
        self.remove_config()
