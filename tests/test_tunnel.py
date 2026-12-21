import asyncio
import contextlib
import gc
import json
import socket
import sys

import httpx
import pytest

from simple_ars import tunnel
from simple_ars.tunnel import QuickTunnel, TunnelSetupError

# The fake cloudflared is a Python script, run with this Python (see `run_py_fakes`), so it starts on every
# system. Start n (counted in a file): 429 for n <= fails; otherwise a new address per start, the registered
# line, then a sleep (a terminate ends the process and its stderr): 0.3 s for n <= short, else 30 s.
FAKE = """import sys, time
from pathlib import Path
count = Path({count!r})
n = int(count.read_text() if count.exists() else 0) + 1
count.write_text(str(n))
if n <= {fails}:
    print("2026-12-02T07:19:47Z ERR quick tunnel provisioning failed with status 429", file=sys.stderr)
    sys.exit(1)
print(f"INF |  https://reviewed-advance-lewis-{{n}}.trycloudflare.com  |", file=sys.stderr)
print("2026-12-02T07:19:50Z INF Registered tunnel connection connIndex=0 location=tpe01 protocol=quic",
      file=sys.stderr, flush=True)
time.sleep(0.3 if n <= {short} else 30)
"""


@pytest.fixture(autouse=True)
def run_py_fakes(monkeypatch):
    """Start a fake cloudflared (a .py file) with this Python: Windows can't run a script by its path."""
    real_exec = asyncio.create_subprocess_exec

    async def exec_py(program, *args, **kwargs):
        if str(program).endswith(".py"):
            return await real_exec(sys.executable, str(program), *args, **kwargs)
        return await real_exec(program, *args, **kwargs)
    monkeypatch.setattr(tunnel.asyncio, "create_subprocess_exec", exec_py)


def url_n(n):
    return f"https://reviewed-advance-lewis-{n}.trycloudflare.com"


def fake_cloudflared(tmp_path, fails, short=0):
    exe = tmp_path / "cloudflared.py"
    exe.write_text(FAKE.format(count=str(tmp_path / "count"), fails=fails, short=short), encoding="utf-8")
    return str(exe)


def starts(tmp_path):
    return int((tmp_path / "count").read_text().strip())


def patch_echo(monkeypatch, *answers):
    """echo_test answers these in turn (the last one repeats); returns the list of tested URLs."""
    tested = []

    async def fake_echo(url, timeout=tunnel.ECHO_TIMEOUT_S):
        tested.append(url)
        return answers[min(len(tested), len(answers)) - 1]
    monkeypatch.setattr(tunnel, "echo_test", fake_echo)
    return tested


def run_tunnel(exe, monkeypatch, statuses=None, after=None):
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)

    async def go():
        t = QuickTunnel(exe, 8000, lambda st, url: (statuses if statuses is not None else []).append((st, url)))
        task = asyncio.create_task(t.run())
        try:
            url = await asyncio.wait_for(asyncio.shield(t.first_url), 10)
            if after:
                await after(t)
            return url
        finally:
            await t.stop()
            task.cancel()
    return asyncio.run(go())


_real_sleep = asyncio.sleep
SLEEPS = []


async def _fast_sleep(s):  # back-off and health-check waits, shortened
    SLEEPS.append(s)
    await _real_sleep(min(s, 0.01))


def test_startup_retries_after_429(tmp_path, monkeypatch):
    patch_echo(monkeypatch, True)
    url = run_tunnel(fake_cloudflared(tmp_path, fails=2), monkeypatch)
    assert url == url_n(3)
    assert starts(tmp_path) == 3


def test_startup_gives_up_with_cloudflared_message(tmp_path, monkeypatch):
    patch_echo(monkeypatch, True)
    with pytest.raises(TunnelSetupError) as ei:
        run_tunnel(fake_cloudflared(tmp_path, fails=99), monkeypatch)
    assert "429" in str(ei.value) and "5 tries" in str(ei.value)


def progress_lines(out: str) -> list[tuple[str, int]]:
    """The PROGRESS_JSON lines on stdout as (stage, attempt); every line names the Quick Tunnel and 5 attempts."""
    found = []
    for line in out.splitlines():
        if line.startswith("PROGRESS_JSON "):
            info = json.loads(line[len("PROGRESS_JSON "):])
            assert info["tunnel"] == "quick" and info["attempts"] == 5, info
            found.append((info["stage"], info["attempt"]))
    return found


def test_echo_pass_resolves_first_url(tmp_path, monkeypatch, capsys):
    tested = patch_echo(monkeypatch, True)
    statuses = []
    url = run_tunnel(fake_cloudflared(tmp_path, fails=0), monkeypatch, statuses)
    assert url == url_n(1) and tested == [url_n(1)]
    assert statuses[-1] == ("ready", url_n(1))
    assert all(u is None for st, u in statuses[:-1])  # no address before it passed: no QR codes, no prints
    assert starts(tmp_path) == 1
    out = capsys.readouterr()
    assert "Waiting for the tunnel to be ready (try 1 of 5); a new tunnel usually needs about 30 s" in out.err
    assert progress_lines(out.out) == [("tunnel_starting", 1), ("tunnel_address", 1), ("tunnel_testing", 1)]


def test_failed_echo_restarts_after_3s(tmp_path, monkeypatch, capsys):
    tested = patch_echo(monkeypatch, False, True)
    SLEEPS.clear()
    url = run_tunnel(fake_cloudflared(tmp_path, fails=0), monkeypatch)
    assert url == url_n(2) and tested == [url_n(1), url_n(2)]
    assert starts(tmp_path) == 2
    assert tunnel.ECHO_RETRY_WAIT_S == 3.0 and 3.0 in SLEEPS
    out = capsys.readouterr()
    err = out.err
    assert progress_lines(out.out) == [("tunnel_starting", 1), ("tunnel_address", 1), ("tunnel_testing", 1),
                                       ("tunnel_starting", 2), ("tunnel_address", 2), ("tunnel_testing", 2)]
    assert "Tunnel failed its test; starting a new one in 3 s (try 2 of 5)" in err
    assert "Waiting for the tunnel to be ready (try 2 of 5)" in err


def test_five_failures_shared_count(tmp_path, monkeypatch, capsys):
    patch_echo(monkeypatch, False)
    with pytest.raises(TunnelSetupError) as ei:
        run_tunnel(fake_cloudflared(tmp_path, fails=2), monkeypatch)
    assert "5 tries" in str(ei.value) and "test" in str(ei.value)
    assert starts(tmp_path) == 5
    lines = [ln for ln in capsys.readouterr().err.splitlines() if "try" in ln]  # one count in every line
    assert lines[0].startswith("Tunnel attempt 1 failed") and lines[1].startswith("Tunnel attempt 2 failed")
    assert lines[2].startswith("Waiting for the tunnel to be ready (try 3 of 5)")
    assert lines[3] == "Tunnel failed its test; starting a new one in 3 s (try 4 of 5)"
    assert lines[4].startswith("Waiting for the tunnel to be ready (try 4 of 5)")
    assert lines[-1].startswith("Waiting for the tunnel to be ready (try 5 of 5)")


def test_no_retest_after_pass(tmp_path, monkeypatch):
    tested = patch_echo(monkeypatch, True)
    verified = []

    async def fake_verify(self, url):
        verified.append(url)
    monkeypatch.setattr(QuickTunnel, "_verify", fake_verify)

    async def after(t):
        for _ in range(500):  # the first cloudflared exits after 0.3 s; the restart prints a new address
            if verified:
                break
            await _real_sleep(0.01)

    url = run_tunnel(fake_cloudflared(tmp_path, fails=0, short=1), monkeypatch, after=after)
    assert url == url_n(1)
    assert verified == [url_n(2)] and tested == [url_n(1)]


def test_edge_ip_never_resolves_new_name(monkeypatch):
    asked = []

    def fake_getaddrinfo(host, *a, **kw):
        asked.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("104.16.230.132", 443))]
    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    ip = asyncio.run(tunnel.edge_ip("reviewed-advance-lewis-1.trycloudflare.com"))
    assert ip == "104.16.230.132" and asked == ["api.trycloudflare.com"]


def test_edge_ip_none_when_lookup_fails(monkeypatch):
    def fail(*a, **kw):
        raise socket.gaierror("no network")
    monkeypatch.setattr(socket, "getaddrinfo", fail)
    assert asyncio.run(tunnel.edge_ip("reviewed-advance-lewis-1.trycloudflare.com")) is None


def test_echo_test_requires_same_word(monkeypatch):
    async def fake_ip(host):
        return "203.0.113.5"
    monkeypatch.setattr(tunnel, "edge_ip", fake_ip)
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)
    host = "reviewed-advance-lewis-1.trycloudflare.com"
    seen = []

    def wrong(request):
        seen.append(request)
        return httpx.Response(200, text="ok")  # a page that isn't our echo, e.g. an error page as HTML
    assert asyncio.run(tunnel.echo_test(f"https://{host}", timeout=0.2, transport=httpx.MockTransport(wrong))) is False
    r = seen[0]
    assert r.method == "POST" and r.url.host == "203.0.113.5" and r.url.path == "/api/echo"
    assert r.headers["host"] == host and r.extensions["sni_hostname"] == host

    def other_nonce(request):
        return httpx.Response(200, json={"nonce": "somethingelse"})
    assert asyncio.run(tunnel.echo_test(f"https://{host}", timeout=0.2, transport=httpx.MockTransport(other_nonce))) is False

    def echo(request):
        return httpx.Response(200, json={"nonce": json.loads(request.content)["nonce"]})
    assert asyncio.run(tunnel.echo_test(f"https://{host}", timeout=5, transport=httpx.MockTransport(echo))) is True


def test_install_hint_per_platform():
    from simple_ars.tunnel import install_hint

    assert "brew install cloudflared" in install_hint("darwin")
    assert "winget install --id Cloudflare.cloudflared" in install_hint("win32")
    assert "developers.cloudflare.com" in install_hint("linux")


# ---- Cloudflare named tunnel (--cloudflare-tunnel-config) ----

from simple_ars.tunnel import NamedTunnel, read_named_config  # noqa: E402


def write_config(tmp_path, service="http://127.0.0.1:8000", hostname="vote.example.site", creds=True, tunnel_line=True):
    cred = tmp_path / "abc.json"
    if creds:
        cred.write_text("{}")
    lines = []
    if tunnel_line:
        lines.append("tunnel: abc")
    lines.append(f"credentials-file: {cred}")
    lines.append("ingress:")
    if hostname:
        lines += [f"  - hostname: {hostname}", f"    service: {service}"]
    lines.append("  - service: http_status:404")
    f = tmp_path / "simple-ars.yml"
    f.write_text("\n".join(lines) + "\n")
    return f


def test_named_config_gives_https_url(tmp_path):
    assert read_named_config(write_config(tmp_path), 8000) == "https://vote.example.site"
    assert read_named_config(write_config(tmp_path, service="http://localhost:8000/"), 8000) == "https://vote.example.site"


@pytest.mark.parametrize("kwargs, port, words", [
    ({"service": "http://127.0.0.1:9000"}, 8000, "--port"),
    ({"hostname": None}, 8000, "hostname"),
    ({"creds": False}, 8000, "credentials-file"),
    ({"tunnel_line": False}, 8000, "tunnel:"),
])
def test_named_config_errors_say_what_to_fix(tmp_path, kwargs, port, words):
    with pytest.raises(TunnelSetupError) as ei:
        read_named_config(write_config(tmp_path, **kwargs), port)
    assert words in str(ei.value)


def test_named_config_missing_file(tmp_path):
    with pytest.raises(TunnelSetupError, match="can't read"):
        read_named_config(tmp_path / "nope.yml", 8000)


def test_preflight_ignores_config_yaml_for_named_tunnel(tmp_path, monkeypatch):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("x")
    monkeypatch.setattr(tunnel, "CONFIG_FILES", [cfg])
    monkeypatch.setattr(tunnel.shutil, "which", lambda _: "/bin/cloudflared")
    with pytest.raises(TunnelSetupError):
        tunnel.preflight()
    assert tunnel.preflight(quick=False) == "/bin/cloudflared"


NAMED_FAKE = """import json, sys, time
from pathlib import Path
Path({args!r}).write_text(json.dumps(sys.argv[1:]))
count = Path({count!r})
n = int(count.read_text() if count.exists() else 0) + 1
count.write_text(str(n))
if n <= {fails}:
    print('2026-12-03T07:12:58Z ERR Couldn\\'t start tunnel error="failed to dial"', file=sys.stderr)
    sys.exit(1)
print("2026-12-03T07:12:58Z INF Registered tunnel connection connIndex=0 location=tpe03 protocol=quic",
      file=sys.stderr, flush=True)
time.sleep(30)
"""


def test_named_tunnel_runs_config_and_keeps_url(tmp_path, monkeypatch):
    exe = tmp_path / "cloudflared.py"
    exe.write_text(NAMED_FAKE.format(args=str(tmp_path / "args"), count=str(tmp_path / "count"), fails=1),
                   encoding="utf-8")
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)


    async def go():
        statuses = []
        t = NamedTunnel(str(exe), tmp_path / "simple-ars.yml", "https://vote.example.site",
                        lambda st, url: statuses.append((st, url)))
        task = asyncio.create_task(t.run())
        try:
            return await asyncio.wait_for(asyncio.shield(t.first_url), 10), statuses
        finally:
            await t.stop()
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            gc.collect()  # close the finished cloudflared's pipes while the loop still runs, not after

    url, statuses = asyncio.run(go())
    assert url == "https://vote.example.site"
    assert {u for _, u in statuses} == {"https://vote.example.site"}  # a restart never changes the address
    assert (tmp_path / "count").read_text().strip() == "2"            # retried after the first failure
    assert json.loads((tmp_path / "args").read_text()) == [
        "tunnel", "--no-autoupdate", "--config", str(tmp_path / "simple-ars.yml"), "run"]


def test_stop_during_startup_kills_cloudflared(tmp_path, monkeypatch):
    """stop() that runs while cloudflared is being started (self.proc still None) must not leave it running."""
    exe = fake_cloudflared(tmp_path, fails=0)
    real_exec = asyncio.create_subprocess_exec
    procs = []

    async def go():
        t = QuickTunnel(exe, 8000, lambda st, url: None)

        async def exec_then_stop(*args, **kwargs):
            await t.stop()  # nothing to kill yet
            p = await real_exec(*args, **kwargs)
            procs.append(p)
            return p
        monkeypatch.setattr(tunnel.asyncio, "create_subprocess_exec", exec_then_stop)
        await asyncio.wait_for(t.run(), 10)

    asyncio.run(go())
    assert len(procs) == 1 and procs[0].returncode is not None


# ---- waiting for the first tunnel in __main__ (Ctrl-C must still work) ----

def test_wait_first_url_ends_when_server_stops():
    from types import SimpleNamespace

    from simple_ars.__main__ import wait_first_url

    async def go(set_url=None, set_error=None, stop_server=False, timeout=5):
        t = SimpleNamespace(first_url=asyncio.get_running_loop().create_future())
        server = asyncio.create_task(asyncio.sleep(0 if stop_server else 30))
        if set_url:
            t.first_url.set_result(set_url)
        if set_error:
            t.first_url.set_exception(set_error)
        try:
            return await wait_first_url(t, server, timeout)
        finally:
            server.cancel()

    assert asyncio.run(go(stop_server=True)) is False  # Ctrl-C: the server task ended first
    assert asyncio.run(go(set_url="https://a-b.trycloudflare.com")) is True
    with pytest.raises(TunnelSetupError):
        asyncio.run(go(set_error=TunnelSetupError("5 tries")))
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(go(timeout=0.05))


# ---- self_test: --public-url, named tunnels, and Quick Tunnel restarts (decisions.md Q45) ----

def _site(get_ok=True, post="echo"):
    def handler(request):
        if request.method == "GET" and request.url.path == "/healthz":
            return httpx.Response(200, text="ok") if get_ok else httpx.Response(502, text="bad gateway")
        if request.method == "POST" and request.url.path == "/api/echo":
            if post == "echo":
                return httpx.Response(200, json={"nonce": json.loads(request.content)["nonce"]})
            if post == "mangled":
                return httpx.Response(200, json={"nonce": "changedbytheproxy"})
            return httpx.Response(405, text="method not allowed")
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_self_test_passes_when_get_and_post_echo_work(monkeypatch):
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)
    assert asyncio.run(tunnel.self_test("https://vote.example.site", timeout=5, transport=_site())) == "ok"


def test_self_test_reports_a_tunnel_that_breaks_posts(monkeypatch):
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)
    for post in ("mangled", "blocked"):
        result = asyncio.run(tunnel.self_test("https://vote.example.site", timeout=0.2, transport=_site(post=post)))
        assert result == "no_post"


def test_self_test_gives_slow_proxies_time(monkeypatch):
    """A request through an agent VM's egress proxy and Pinggy took about 12 s; 5 s per request failed every time."""
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)
    waits = []

    def handler(request):
        waits.append(request.extensions["timeout"]["read"])
        return _site().handler(request)
    assert asyncio.run(tunnel.self_test("https://vote.example.site", timeout=30,
                                        transport=httpx.MockTransport(handler))) == "ok"
    assert len(waits) == 2 and all(15 < w <= tunnel.CHECK_REQUEST_S for w in waits), waits
    waits.clear()
    asyncio.run(tunnel.self_test("https://vote.example.site", timeout=3, transport=httpx.MockTransport(handler)))
    assert waits and all(w <= 3 for w in waits), waits  # never past the check's own deadline


def test_link_checks_survive_a_no_proxy_value_httpx_refuses(monkeypatch):
    """An AI agent's VM had bracketed IPv6 entries in NO_PROXY: httpx raised InvalidURL while making the client,
    and the class stayed at "testing" for good."""
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "127.0.0.1,localhost,[::1],[fd00::1]:8080")
    monkeypatch.setenv("https_proxy", "http://proxy.example:3128")
    monkeypatch.setenv("http_proxy", "http://proxy.example:3128")
    with pytest.raises(httpx.InvalidURL):
        httpx.AsyncClient()  # what the checks used to do
    assert asyncio.run(tunnel.self_test("https://vote.example.site", timeout=5, transport=_site())) == "ok"
    for url in ("https://vote.example.site", "http://a.run.pinggy-free.link:41234"):
        client = tunnel.check_client(url)
        asyncio.run(client.aclose())


def test_self_test_reports_no_answer(monkeypatch):
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)
    result = asyncio.run(tunnel.self_test("https://vote.example.site", timeout=0.2, transport=_site(get_ok=False)))
    assert result == "none"
