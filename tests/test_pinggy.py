"""Pinggy tunnels over the system ssh (pinggy.py, decisions.md Q69). A fake ssh (a Python script) plays Pinggy;
no network, no real ssh. Tokens here are made up."""

import asyncio
import contextlib
import gc
import json
import os
import stat
import sys
from pathlib import Path

import pytest

from simple_ars import pinggy, tunnel
from simple_ars.apirunners import load_env_file
from simple_ars.pinggy import PinggySetup, PinggyTunnel
from simple_ars.tunnel import TunnelSetupError

FAKE_TOKEN = "Zx9fakeTok3n"  # not a real token

# The fake ssh: start n (counted in a file) plays scenario n (the last one repeats). It writes its argv and a
# copy of the -F file (text and permission bits) so tests can check what ssh got.
FAKE_SSH = """import json, sys, time, os, stat
from pathlib import Path
d = Path({folder!r})
count = d / "count"
n = int(count.read_text() if count.exists() else 0) + 1
count.write_text(str(n))
args = sys.argv[1:]
(d / f"argv{{n}}.json").write_text(json.dumps(args))
cfg = Path(args[args.index("-F") + 1])
(d / f"config{{n}}.txt").write_text(cfg.read_text())
(d / f"mode{{n}}").write_text(oct(stat.S_IMODE(os.stat(cfg).st_mode)))
(d / f"env{{n}}.json").write_text(json.dumps({{k: os.environ.get(k) for k in ("SHELL", "SIMPLE_ARS_PINGGY_TOKEN")}}))
scenarios = json.loads({scenarios!r})
s = scenarios[min(n, len(scenarios)) - 1]
for line in s.get("err", []):
    print(line.replace("N", str(n)), file=sys.stderr, flush=True)
for line in s.get("out", []):
    print(line.replace("N", str(n)), flush=True)
time.sleep(s.get("sleep", 30))
sys.exit(255)
"""

FREE_OUT = ["You are not authenticated.",
            "Your tunnel will expire in 60 minutes. Upgrade to Pinggy Pro to get unrestricted tunnels. "
            "https://dashboard.pinggy.io",
            "tcp://pqkvw-2001-b011-7c04-9539-269c-310-c35-4b9-N.run.pinggy-free.link:3884N",
            "RB: 0, SB: 0, TC: 0, AC: 0               RB: 356, SB: 1024, TC: 1, AC: 1" + " " * 70000]
PRO_OUT = ["You are authenticated as someone@example.com", "https://dmksmrwbfg.a.pinggy.link",
           "RB: 0, SB: 0, TC: 0, AC: 0" + "\r" + "RB: 12, SB: 40, TC: 1, AC: 1"]
PRO_BAD_TOKEN_OUT = ["You are not authenticated.",
                     "Your tunnel will expire in 60 minutes. Upgrade to Pinggy Pro to get unrestricted tunnels. "
                     "https://dashboard.pinggy.io",
                     "https://pnpms-1-2-3-4.free.pinggy.net", "https://shmfs-1-2-3-4.run.pinggy-free.link"]


def free_url(n):
    return f"http://pqkvw-2001-b011-7c04-9539-269c-310-c35-4b9-{n}.run.pinggy-free.link:3884{n}"


@pytest.fixture(autouse=True)
def run_py_fakes(monkeypatch):
    real_exec = asyncio.create_subprocess_exec

    async def exec_py(program, *args, **kwargs):
        if str(program).endswith(".py"):
            return await real_exec(sys.executable, str(program), *args, **kwargs)
        return await real_exec(program, *args, **kwargs)
    monkeypatch.setattr(tunnel.asyncio, "create_subprocess_exec", exec_py)


_real_sleep = asyncio.sleep


async def _fast_sleep(s):
    await _real_sleep(min(s, 0.01))


def fake_ssh(tmp_path, *scenarios):
    d = tmp_path / "fake"
    d.mkdir(exist_ok=True)
    exe = d / "ssh.py"
    exe.write_text(FAKE_SSH.format(folder=str(d), scenarios=json.dumps(list(scenarios))), encoding="utf-8")
    return str(exe)


def starts(tmp_path):
    f = tmp_path / "fake" / "count"
    return int(f.read_text()) if f.exists() else 0


def patch_gate(monkeypatch, *answers):
    """self_test answers these in turn (the last one repeats); returns the tested URLs."""
    tested = []

    async def fake_self_test(url, timeout=30.0, transport=None):
        tested.append(url)
        return answers[min(len(tested), len(answers)) - 1]
    monkeypatch.setattr(pinggy, "self_test", fake_self_test)
    monkeypatch.setattr(tunnel, "self_test", fake_self_test)
    return tested


def setup_for(tmp_path, mode, exe, token=None):
    folder = tmp_path / "runs" / ".pinggy"
    return PinggySetup(mode=mode, ssh=exe, folder=folder, key=folder / "pinggy_key", token=token)


def run_pinggy(setup, monkeypatch, statuses=None, after=None, port=8765):
    monkeypatch.setattr(tunnel.asyncio, "sleep", _fast_sleep)
    statuses = [] if statuses is None else statuses

    async def go():
        t = PinggyTunnel(setup, port, lambda st, url: statuses.append((st, url)))
        task = asyncio.create_task(t.run())
        try:
            url = await asyncio.wait_for(asyncio.shield(t.first_url), 20)
            if after:
                await after(t)
            return url, t
        finally:
            await t.stop()
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            gc.collect()
    return asyncio.run(go())


def tunnel_lines(out):
    return [json.loads(ln[len("TUNNEL_JSON "):]) for ln in out.splitlines() if ln.startswith("TUNNEL_JSON ")]


# ---- the token ----

@pytest.mark.parametrize("raw", [
    FAKE_TOKEN,
    f"  {FAKE_TOKEN}\n",
    f"{FAKE_TOKEN}@pro.pinggy.io",
    f"ssh -p 443 -R0:localhost:3000 -o StrictHostKeyChecking=no -o ServerAliveInterval=30 {FAKE_TOKEN}@pro.pinggy.io",
    f"ssh -p 443 -R0:localhost:8000 -L4300:localhost:4300 {FAKE_TOKEN}@pro.pinggy.io  ",
])
def test_parse_token_takes_the_token_only(raw):
    assert pinggy.parse_token(raw) == FAKE_TOKEN


def test_parse_token_keeps_every_typable_character_but_the_unsafe_ones():
    odd = "a-b_c.d+e~f!g#h&i*j(k)l=m[n]o{p}q|r;s:t<u>v?w,x/y^z"
    assert pinggy.parse_token(odd) == odd
    assert pinggy.parse_token(f"{FAKE_TOKEN}+force@pro.pinggy.io") == f"{FAKE_TOKEN}+force"


def test_parse_token_drops_a_tunnel_type_keyword():
    """Pro runs in HTTP mode: a pasted `<token>+tcp@pro.pinggy.io` would make Pinggy open a TCP tunnel instead."""
    for kw in ("tcp", "tls", "tlstcp", "udp", "TCP"):
        assert pinggy.parse_token(f"{FAKE_TOKEN}+{kw}@pro.pinggy.io") == FAKE_TOKEN
    assert pinggy.parse_token(f"{FAKE_TOKEN}+force+tcp") == f"{FAKE_TOKEN}+force"


@pytest.mark.parametrize("raw", [
    "", "   ", "-oProxyCommand=sh", "-F", "tok en", "tok\ten", "tok@evil.example", "a\"b", "a'b", "a\\b",
    "a%b", "a$b", "a`b", "tok\x00", "tok\x7f", "токен", "x" * 201,
    "ssh -o ProxyCommand=evil @pro.pinggy.io",
])
def test_parse_token_rejects_commands_and_unsafe_input(raw):
    with pytest.raises(TunnelSetupError) as ei:
        pinggy.parse_token(raw)
    assert ei.value.code == "token_invalid"
    if raw.strip() and len(raw) < 100:
        assert raw.strip() not in str(ei.value)  # the message gives the rule, never the input


def test_token_from_environment_and_env_file(tmp_path):
    assert pinggy.token_from_env({"SIMPLE_ARS_PINGGY_TOKEN": f"{FAKE_TOKEN}@pro.pinggy.io"}) == FAKE_TOKEN
    with pytest.raises(TunnelSetupError) as ei:
        pinggy.token_from_env({})
    assert ei.value.code == "token_missing"
    with pytest.raises(TunnelSetupError) as ei:
        pinggy.token_from_env({"SIMPLE_ARS_PINGGY_TOKEN": "  "})
    assert ei.value.code == "token_missing"
    with pytest.raises(TunnelSetupError) as ei:
        pinggy.token_from_env({"SIMPLE_ARS_PINGGY_TOKEN": "-oProxyCommand=x"})
    assert ei.value.code == "token_invalid"
    env_file = tmp_path / ".env"
    env_file.write_text(f"SIMPLE_ARS_PINGGY_TOKEN=\"ssh -p 443 -R0:localhost:8000 {FAKE_TOKEN}@pro.pinggy.io\"\n")
    environ = {}
    assert load_env_file(env_file, environ) == ["SIMPLE_ARS_PINGGY_TOKEN"]
    assert pinggy.token_from_env(environ) == FAKE_TOKEN
    env_file.write_text("SIMPLE_ARS_PINGGY_TOKEN=bad$token\n")
    environ = {}
    load_env_file(env_file, environ)
    with pytest.raises(TunnelSetupError) as ei:
        pinggy.token_from_env(environ)
    assert ei.value.code == "token_invalid"


def test_env_example_has_the_token_placeholder_only():
    text = (Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf-8")
    assert "# SIMPLE_ARS_PINGGY_TOKEN=<your-token>" in text


# ---- ssh, its config file and command ----

def test_ssh_missing(monkeypatch):
    with pytest.raises(TunnelSetupError) as ei:
        pinggy.find_ssh(which=lambda name: None, platform="linux")  # Windows would find its built-in OpenSSH
    assert ei.value.code == "ssh_missing"
    assert pinggy.find_ssh(which=lambda name: "/usr/bin/ssh") == "/usr/bin/ssh"


def test_windows_finds_built_in_openssh_when_path_lacks_it(tmp_path):
    """Some launchers start simple-ars with a PATH without System32\\OpenSSH; Windows 10+ ships ssh there."""
    folder = tmp_path / "System32" / "OpenSSH"
    folder.mkdir(parents=True)
    (folder / "ssh.exe").write_text("")
    (folder / "ssh-keygen.exe").write_text("")
    env = {"SystemRoot": str(tmp_path)}
    none = lambda name: None
    assert pinggy.find_tool("ssh", none, "win32", env) == str(folder / "ssh.exe")
    assert pinggy.find_tool("ssh-keygen", none, "win32", env) == str(folder / "ssh-keygen.exe")
    assert pinggy.find_tool("ssh", none, "linux", env) is None  # only on Windows
    assert pinggy.find_tool("ssh", none, "win32", {"SystemRoot": str(tmp_path / "nowhere")}) is None
    assert pinggy.find_tool("ssh", lambda n: "C:/x/ssh.exe", "win32", env) == "C:/x/ssh.exe"  # PATH first


class FakeRun:
    """Stands in for subprocess.run: records calls; `ssh-keygen -f K` writes K and K.pub; `-y` checks K exists."""

    def __init__(self, bad_key=False):
        self.calls = []
        self.bad_key = bad_key

    def __call__(self, cmd, **kw):
        import subprocess
        self.calls.append(list(cmd))
        key = Path(cmd[cmd.index("-f") + 1]) if "-f" in cmd else None
        if "-y" in cmd:
            ok = key.exists() and not self.bad_key
            return subprocess.CompletedProcess(cmd, 0 if ok else 1, "", "")
        if key is not None:
            key.write_text("PRIVATE")
            key.with_suffix(".pub").write_text("ssh-ed25519 AAAA simple-ars-pinggy")
        return subprocess.CompletedProcess(cmd, 0, "", "")


def _which(found=("ssh", "ssh-keygen")):
    return lambda name: f"/usr/bin/{name}" if name in found else None


def test_prepare_checks_ssh_and_token(tmp_path):
    run = FakeRun()
    with pytest.raises(TunnelSetupError) as ei:
        pinggy.prepare("pro", tmp_path, environ={}, which=_which(), run=run)
    assert ei.value.code == "token_missing"
    for found in ((), ("ssh",), ("ssh-keygen",)):
        with pytest.raises(TunnelSetupError) as ei:
            pinggy.prepare("free", tmp_path, environ={}, which=_which(found), run=run, platform="linux")
        assert ei.value.code == "ssh_missing"
    env = {"SIMPLE_ARS_PINGGY_TOKEN": FAKE_TOKEN}
    s = pinggy.prepare("free", tmp_path, environ=env, which=_which(), run=run, platform="linux")
    assert s.token is None and s.folder == tmp_path / ".pinggy"  # Free never uses the token
    assert s.key == tmp_path / ".pinggy" / "pinggy_key" and s.key.exists()
    s = pinggy.prepare("pro", tmp_path, environ=env, which=_which(), run=run, platform="linux")
    assert s.token == FAKE_TOKEN and FAKE_TOKEN not in repr(s)


def test_forget_token_takes_it_out_of_the_environment():
    env = {"SIMPLE_ARS_PINGGY_TOKEN": FAKE_TOKEN, "PATH": "/bin"}
    pinggy.forget_token(env)
    assert env == {"PATH": "/bin"}
    pinggy.forget_token(env)  # no token: nothing happens
    assert env == {"PATH": "/bin"}


def test_pro_reconnect_needs_no_token_in_the_environment(tmp_path, monkeypatch):
    """After prepare() the token lives only in PinggySetup and the config file; every ssh start rewrites it."""
    monkeypatch.delenv("SIMPLE_ARS_PINGGY_TOKEN", raising=False)
    patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"out": PRO_OUT, "sleep": 0.3}, {"out": PRO_OUT})
    setup = setup_for(tmp_path, "pro", exe, token=FAKE_TOKEN)
    env2 = tmp_path / "fake" / "env2.json"  # the fake's last file of its second start
    run_pinggy(setup, monkeypatch, after=_wait_for(lambda t: env2.exists() and env2.stat().st_size > 0))
    for n in (1, 2):
        assert f'User "{FAKE_TOKEN}"' in (tmp_path / "fake" / f"config{n}.txt").read_text()
        assert json.loads((tmp_path / "fake" / f"env{n}.json").read_text())["SIMPLE_ARS_PINGGY_TOKEN"] is None


def test_key_made_once_and_kept(tmp_path):
    run = FakeRun()
    key = tmp_path / ".pinggy" / "pinggy_key"
    pinggy.ensure_key(key, "/usr/bin/ssh-keygen", run=run, platform="linux")
    gen = [c for c in run.calls if "-y" not in c]
    assert gen == [["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key), "-C",
                    "simple-ars-pinggy"]]
    if sys.platform != "win32":
        assert stat.S_IMODE(key.stat().st_mode) == 0o600
        assert stat.S_IMODE(key.parent.stat().st_mode) == 0o700
    run.calls.clear()
    pinggy.ensure_key(key, "/usr/bin/ssh-keygen", run=run, platform="linux")
    assert [c for c in run.calls if "-y" not in c] == []  # kept between runs


def test_unusable_key_is_made_again(tmp_path):
    key = tmp_path / ".pinggy" / "pinggy_key"
    key.parent.mkdir()
    key.write_text("garbage")
    run = FakeRun(bad_key=True)
    pinggy.ensure_key(key, "/usr/bin/ssh-keygen", run=run, platform="linux")
    assert any("ed25519" in c for c in run.calls) and key.read_text() == "PRIVATE"


def test_windows_restricts_key_and_config_with_icacls(tmp_path, monkeypatch):
    monkeypatch.setenv("USERNAME", "teacher")
    monkeypatch.delenv("USERDOMAIN", raising=False)
    run = FakeRun()
    key = tmp_path / ".pinggy" / "pinggy_key"
    pinggy.ensure_key(key, "ssh-keygen.exe", run=run, platform="win32")
    assert ["icacls", str(key), "/inheritance:r", "/grant:r", "teacher:F", "/remove:g", "*S-1-5-32-544", "*S-1-5-18"] in run.calls
    run.calls.clear()
    cfg = tmp_path / ".pinggy" / "ssh_config"
    pinggy.write_config(cfg, "Host x\n", run=run, platform="win32")
    assert run.calls == [["icacls", str(cfg), "/inheritance:r", "/grant:r", "teacher:F", "/remove:g", "*S-1-5-32-544", "*S-1-5-18"]]
    run.calls.clear()
    pinggy.write_config(cfg, "Host x\n", run=run, platform="linux")
    assert run.calls == []


def test_windows_grants_the_domain_user(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", "teacher")
    monkeypatch.setenv("USERDOMAIN", "SCHOOL")
    run = FakeRun()
    f = tmp_path / "pinggy_key"
    pinggy.owner_only(f, run=run, platform="win32")
    assert run.calls == [["icacls", str(f), "/inheritance:r", "/grant:r", "SCHOOL\\teacher:F", "/remove:g", "*S-1-5-32-544", "*S-1-5-18"]]
    assert capsys.readouterr().err == ""


class _FailingIcacls:
    def __init__(self, how):
        self.how = how

    def __call__(self, cmd, **kw):
        import subprocess
        if self.how == "missing":
            raise FileNotFoundError("icacls")
        if self.how == "timeout":
            raise subprocess.TimeoutExpired(cmd, 30)
        return subprocess.CompletedProcess(cmd, 1332, "", "No mapping between account names and security IDs")


@pytest.mark.parametrize("how", ["exit", "missing", "timeout", "no_user"])
def test_windows_icacls_failure_gives_one_warning_line(tmp_path, monkeypatch, capsys, how):
    if how == "no_user":
        monkeypatch.delenv("USERNAME", raising=False)
    else:
        monkeypatch.setenv("USERNAME", "teacher")
    folder = tmp_path / "secret-folder-name"
    folder.mkdir()
    pinggy.owner_only(folder / "pinggy_key", run=_FailingIcacls(how), platform="win32")
    err = capsys.readouterr().err
    assert len(err.splitlines()) == 1 and "pinggy_key" in err and "secret-folder-name" not in err


def test_free_config_is_tcp_mode_with_own_known_hosts(tmp_path):
    kh = tmp_path / "my runs" / ".pinggy" / "pinggy_known_hosts"
    key = tmp_path / "my runs" / ".pinggy" / "pinggy_key"
    text = pinggy.config_text("free", kh, key, token=None, proxy_command=None)
    lines = [ln.strip() for ln in text.splitlines()]
    assert "Host a.pinggy.io" in lines and "User tcp" in lines and "Port 443" in lines
    assert f'UserKnownHostsFile "{kh.as_posix()}"' in lines
    assert "StrictHostKeyChecking accept-new" in lines
    for opt in ("BatchMode yes", "IdentitiesOnly yes", "IdentityAgent none", "ExitOnForwardFailure yes",
                "ServerAliveInterval 30", "ServerAliveCountMax 3", "RequestTTY no"):
        assert opt in lines, opt
    assert f'IdentityFile "{key.as_posix()}"' in lines  # our throwaway key; the user's keys are never offered
    assert "PubkeyAuthentication no" not in lines  # without a key ssh falls back to a password and fails
    assert "known_hosts\"" not in text.replace("pinggy_known_hosts", "")  # never the user's own file
    assert "ProxyCommand" not in text


def test_pro_config_holds_the_token_and_http_mode(tmp_path):
    text = pinggy.config_text("pro", tmp_path / "kh", tmp_path / "k", token=FAKE_TOKEN, proxy_command=None)
    lines = [ln.strip() for ln in text.splitlines()]
    assert "Host pro.pinggy.io" in lines and f'User "{FAKE_TOKEN}"' in lines
    assert "User tcp" not in lines


def test_percent_in_paths_is_escaped(tmp_path):
    text = pinggy.config_text("free", Path("/tmp/100%/kh"), Path("/tmp/k"), token=None, proxy_command=None)
    assert '"/tmp/100%%/kh"' in text


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths: Windows file names can't hold \" and read \\ as a separator")
def test_quotes_and_backslashes_in_paths_are_escaped():
    text = pinggy.config_text("free", Path('/tmp/my "runs"\\x/kh'), Path('/tmp/my "runs"\\x/k'), token=None,
                              proxy_command=None)
    lines = [ln.strip() for ln in text.splitlines()]
    assert 'UserKnownHostsFile "/tmp/my \\"runs\\"\\\\x/kh"' in lines
    assert 'IdentityFile "/tmp/my \\"runs\\"\\\\x/k"' in lines


def _ssh_g(config: Path, host: str) -> dict[str, str]:
    import shutil
    import subprocess
    ssh = shutil.which("ssh")
    if ssh is None:
        pytest.skip("no ssh client")
    r = subprocess.run([ssh, "-G", "-F", str(config), host], capture_output=True, text=True, timeout=30,
                       stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    return {k: v for k, _, v in (ln.partition(" ") for ln in r.stdout.splitlines())}


@pytest.mark.skipif(sys.platform == "win32", reason="these characters can't be in a Windows path")
@pytest.mark.parametrize("name", ['my "runs"', "back\\slash", "50% $HOME it's"])
def test_ssh_reads_our_paths_exactly(tmp_path, name):
    folder = tmp_path / name / ".pinggy"
    kh, key = folder / "pinggy_known_hosts", folder / "pinggy_key"
    cfg = tmp_path / "ssh_config"
    proxy = pinggy.proxy_command(python=str(tmp_path / name / "python"), platform="linux")
    pinggy.write_config(cfg, pinggy.config_text("pro", kh, key, token=FAKE_TOKEN, proxy_command=proxy))
    seen = _ssh_g(cfg, "pro.pinggy.io")
    assert seen["proxycommand"] == proxy  # the rest of the line, as written (then run by /bin/sh)
    assert seen["userknownhostsfile"] == kh.as_posix()
    # ssh -G shows IdentityFile before %-expansion (ssh expands it when it loads the key)
    assert seen["identityfile"] == key.as_posix().replace("%", "%%")
    assert seen["user"] == FAKE_TOKEN


def test_runs_folder_with_dollar_brace_is_refused_before_anything_starts(tmp_path):
    run = FakeRun()
    runs = tmp_path / "talk ${HOME}"
    with pytest.raises(TunnelSetupError) as ei:
        pinggy.prepare("free", runs, environ={}, which=_which(), run=run, platform="linux")
    assert "${" in str(ei.value) and run.calls == [] and not runs.exists()


def test_config_with_proxy_runs_the_helper(tmp_path):
    cmd = pinggy.proxy_command(python="/opt/py 3/bin/python", platform="linux")
    assert cmd == "'/opt/py 3/bin/python' -I " + pinggy.shlex.quote(str(Path(pinggy.sshproxy.__file__))) + " %h %p"
    win = pinggy.proxy_command(python=r"C:\Program Files\Python\python.exe", platform="win32")
    assert win.startswith('"C:\\Program Files\\Python\\python.exe" -I "') and win.endswith('" %h %p')
    pct = pinggy.proxy_command(python="/x/50%/python", platform="linux")
    assert "/x/50%%/python" in pct
    text = pinggy.config_text("free", tmp_path / "kh", tmp_path / "k", token=None, proxy_command=cmd)
    assert f"ProxyCommand {cmd}" in [ln.strip() for ln in text.splitlines()]


def test_proxy_only_when_set_and_not_excluded():
    assert pinggy.wanted_proxy("free", {}) is None
    assert pinggy.wanted_proxy("free", {"https_proxy": "http://p:3128"}) == "http://p:3128"
    assert pinggy.wanted_proxy("pro", {"HTTPS_PROXY": "http://p:3128"}) == "http://p:3128"
    assert pinggy.wanted_proxy("pro", {"HTTPS_PROXY": "http://p:3128", "NO_PROXY": ".pinggy.io"}) is None


def test_ssh_command_has_no_token_and_no_user_config(tmp_path):
    cfg = tmp_path / "ssh_config"
    for mode, host in (("free", "a.pinggy.io"), ("pro", "pro.pinggy.io")):
        cmd = pinggy.ssh_command("/usr/bin/ssh", cfg, 8765, mode)
        assert cmd == ["/usr/bin/ssh", "-F", str(cfg), "-T", "-R0:127.0.0.1:8765", host]
        assert "localhost" not in " ".join(cmd)  # Windows tried ::1 first and the tunnel got no answer


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_config_file_is_private(tmp_path):
    path = tmp_path / ".pinggy" / "ssh_config"
    pinggy.write_config(path, "Host x\n")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    path.chmod(0o644)
    pinggy.write_config(path, "Host y\n")  # rewritten: private again
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and path.read_text() == "Host y\n"


# ---- reading Pinggy's output ----

def test_parse_url():
    p = pinggy.parse_url
    assert p("tcp://cszvm-114-34-197-225.run.pinggy-free.link:34651", "free") == \
        "http://cszvm-114-34-197-225.run.pinggy-free.link:34651"
    assert p("tcp://pqkvw-2001-b011-7c04-9539-269c-310-c35-4b9.run.pinggy-free.link:38843\r", "free") == \
        "http://pqkvw-2001-b011-7c04-9539-269c-310-c35-4b9.run.pinggy-free.link:38843"
    assert p("\x1b[32mtcp://ab.run.pinggy-free.link:1234\x1b[0m", "free") == "http://ab.run.pinggy-free.link:1234"
    assert p("Your tunnel will expire in 60 minutes. https://dashboard.pinggy.io", "free") is None
    assert p("https://ab.run.pinggy-free.link", "free") is None  # Free is TCP: an http(s) line is not ours
    assert p("https://dmksmrwbfg.a.pinggy.link", "pro") == "https://dmksmrwbfg.a.pinggy.link"
    assert p("http://dmksmrwbfg.a.pinggy.link", "pro") is None
    assert p("Upgrade to Pinggy Pro https://dashboard.pinggy.io", "pro") is None
    assert p("You are authenticated as someone@example.com", "pro") is None
    assert p("RB: 0, SB: 0, TC: 0, AC: 0               RB: 356, SB: 1024, TC: 1, AC: 1", "free") is None
    assert p("RB: 0, SB: 0, TC: 0, AC: 0               RB: 356, SB: 1024, TC: 1, AC: 1", "pro") is None
    assert pinggy.is_free_host("https://pnpms-1-2.free.pinggy.net")
    assert pinggy.is_free_host("https://shmfs-1-2.run.pinggy-free.link")
    assert not pinggy.is_free_host("https://dmksmrwbfg.a.pinggy.link")
    assert not pinggy.is_free_host("https://freedom.example.org")


# ---- the tunnel ----

def test_free_tunnel_gives_http_url_and_removes_its_config(tmp_path, monkeypatch):
    tested = patch_gate(monkeypatch, "ok")
    statuses = []
    exe = fake_ssh(tmp_path, {"out": FREE_OUT, "err": ["Pseudo-terminal will not be allocated because stdin is "
                                                       "not a terminal."]})
    setup = setup_for(tmp_path, "free", exe)
    url, t = run_pinggy(setup, monkeypatch, statuses)
    assert url == free_url(1) and tested == [free_url(1)]
    assert statuses[-1] == ("ready", free_url(1))
    argv = json.loads((tmp_path / "fake" / "argv1.json").read_text())
    cfg = setup.folder / f"ssh_config.{os.getpid()}"  # one per process: two engines may share a runs folder
    assert argv == ["-F", str(cfg), "-T", "-R0:127.0.0.1:8765", "a.pinggy.io"]
    assert "User tcp" in (tmp_path / "fake" / "config1.txt").read_text()
    if sys.platform != "win32":
        assert (tmp_path / "fake" / "mode1").read_text() == "0o600"
    assert not cfg.exists()  # deleted when the tunnel stopped


@pytest.mark.skipif(sys.platform == "win32", reason="ssh starts ProxyCommand directly on Windows")
def test_ssh_runs_the_proxy_command_with_bin_sh_whatever_the_login_shell(tmp_path, monkeypatch):
    """ssh runs ProxyCommand with $SHELL; our line is quoted for /bin/sh, which fish, nushell or pwsh may not
    read the same way."""
    monkeypatch.setenv("SHELL", "/usr/local/bin/fish")
    patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"out": FREE_OUT})
    run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch)
    assert json.loads((tmp_path / "fake" / "env1.json").read_text())["SHELL"] == "/bin/sh"
    assert os.environ["SHELL"] == "/usr/local/bin/fish"  # only ssh's own environment changes


def test_stopping_leaves_another_engines_config_alone(tmp_path, monkeypatch):
    """Two engines with the same runs folder: each has its own config file and removes only its own."""
    patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"out": FREE_OUT})
    setup = setup_for(tmp_path, "free", exe)
    setup.folder.mkdir(parents=True)
    other = setup.folder / f"ssh_config.{os.getpid() + 1}"
    other.write_text("Host other\n")
    url, t = run_pinggy(setup, monkeypatch)
    assert t.config_path.name == f"ssh_config.{os.getpid()}"
    assert not t.config_path.exists()
    assert other.read_text() == "Host other\n"


@pytest.mark.skipif(sys.platform == "win32", reason="process check is POSIX only")
def test_prepare_removes_configs_left_by_processes_that_are_gone(tmp_path):
    folder = tmp_path / ".pinggy"
    folder.mkdir()
    gone, alive, mine = (folder / f"ssh_config.{n}" for n in (4000001, 4000002, os.getpid()))
    for f in (gone, alive, mine):
        f.write_text("x")
    (folder / "ssh_config.notes").write_text("x")
    pinggy.remove_stale_configs(folder, alive=lambda pid: pid == 4000002, platform="linux")
    assert not gone.exists() and alive.exists() and mine.exists() and (folder / "ssh_config.notes").exists()
    pinggy.remove_stale_configs(folder, alive=lambda pid: False, platform="win32")
    assert alive.exists()  # Windows: never checked, left alone


def test_pro_token_only_in_the_config_file_never_in_argv_or_output(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"out": PRO_OUT})
    setup = setup_for(tmp_path, "pro", exe, token=FAKE_TOKEN)
    url, t = run_pinggy(setup, monkeypatch)
    assert url == "https://dmksmrwbfg.a.pinggy.link"
    argv = (tmp_path / "fake" / "argv1.json").read_text()
    assert FAKE_TOKEN not in argv and "pro.pinggy.io" in argv
    assert f'User "{FAKE_TOKEN}"' in (tmp_path / "fake" / "config1.txt").read_text()
    assert not (setup.folder / f"ssh_config.{os.getpid()}").exists()
    out = capsys.readouterr()
    for text in (out.out, out.err):
        assert FAKE_TOKEN not in text and "someone@example.com" not in text


def test_pro_wrong_token_is_token_invalid_and_not_retried(tmp_path, monkeypatch, capsys):
    tested = patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"out": PRO_BAD_TOKEN_OUT})
    with pytest.raises(TunnelSetupError) as ei:
        run_pinggy(setup_for(tmp_path, "pro", exe, token=FAKE_TOKEN), monkeypatch)
    assert ei.value.code == "token_invalid"
    assert starts(tmp_path) == 1 and tested == []  # a free tunnel opened instead: never used
    lines = tunnel_lines(capsys.readouterr().out)
    assert [ln["code"] for ln in lines] == ["token_invalid"] and lines[0]["tunnel"] == "pinggy-pro"
    assert not (tmp_path / "runs" / ".pinggy" / f"ssh_config.{os.getpid()}").exists()


def test_ssh_errors_never_show_the_token(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"err": [f"{FAKE_TOKEN}@pro.pinggy.io: Permission denied (publickey)."], "sleep": 0})
    with pytest.raises(TunnelSetupError) as ei:
        run_pinggy(setup_for(tmp_path, "pro", exe, token=FAKE_TOKEN), monkeypatch)
    assert ei.value.code == "connection_blocked"
    out = capsys.readouterr()
    assert "Permission denied" in str(ei.value)
    for text in (str(ei.value), out.out, out.err):
        assert FAKE_TOKEN not in text


def test_no_url_after_three_tries_is_connection_blocked(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"err": ["ssh: connect to host a.pinggy.io port 443: Connection timed out"],
                              "sleep": 0})
    with pytest.raises(TunnelSetupError) as ei:
        run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch)
    assert ei.value.code == "connection_blocked"
    assert starts(tmp_path) == pinggy.STARTUP_ATTEMPTS == 3
    msg = str(ei.value)
    assert "Connection timed out" in msg and "network permission" in msg
    lines = tunnel_lines(capsys.readouterr().out)
    assert [ln["code"] for ln in lines] == ["connection_blocked"] and lines[0]["tunnel"] == "pinggy"


@pytest.mark.parametrize("result", ["no_post", "none"])
def test_failed_gate_after_three_tries(tmp_path, monkeypatch, capsys, result):
    tested = patch_gate(monkeypatch, result)
    exe = fake_ssh(tmp_path, {"out": FREE_OUT})
    with pytest.raises(TunnelSetupError) as ei:
        run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch)
    assert ei.value.code == f"gate_failed_{result}"
    assert tested == [free_url(1), free_url(2), free_url(3)]
    assert [ln["code"] for ln in tunnel_lines(capsys.readouterr().out)] == [f"gate_failed_{result}"]


def test_gate_retry_then_pass(tmp_path, monkeypatch):
    patch_gate(monkeypatch, "none", "ok")
    exe = fake_ssh(tmp_path, {"out": FREE_OUT})
    url, _ = run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch)
    assert url == free_url(2) and starts(tmp_path) == 2


def progress_lines(out):
    return [json.loads(ln[len("PROGRESS_JSON "):]) for ln in out.splitlines() if ln.startswith("PROGRESS_JSON ")]


def test_start_progress_lines_name_the_pinggy_tunnel(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "none", "ok")
    exe = fake_ssh(tmp_path, {"out": FREE_OUT})
    run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch)
    lines = progress_lines(capsys.readouterr().out)
    assert [(ln["stage"], ln["attempt"]) for ln in lines] == [
        ("tunnel_starting", 1), ("tunnel_address", 1), ("tunnel_testing", 1),
        ("tunnel_starting", 2), ("tunnel_address", 2), ("tunnel_testing", 2)]
    assert {(ln["tunnel"], ln["attempts"]) for ln in lines} == {("pinggy", pinggy.STARTUP_ATTEMPTS)}


def test_no_progress_lines_after_the_start(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "ok")
    statuses = []
    exe = fake_ssh(tmp_path, {"out": FREE_OUT, "sleep": 0.3}, {"out": FREE_OUT, "sleep": 5})
    run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch, statuses,
               after=_wait_for(lambda t: ("ready", free_url(2)) in statuses))
    lines = progress_lines(capsys.readouterr().out)
    assert [(ln["stage"], ln["attempt"]) for ln in lines] == [
        ("tunnel_starting", 1), ("tunnel_address", 1), ("tunnel_testing", 1)]


def _wait_for(cond):
    async def waiter(t):
        for _ in range(1000):
            if cond(t):
                return
            await _real_sleep(0.01)
    return waiter


def test_free_session_expired_reconnects_with_new_url(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "ok")
    monkeypatch.setattr(pinggy, "EXPIRED_AFTER_S", 0.0)  # every Free session that had an address "lasted" long enough
    statuses = []
    exe = fake_ssh(tmp_path, {"out": FREE_OUT, "sleep": 0.3}, {"out": FREE_OUT})
    url, t = run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch, statuses,
                        after=_wait_for(lambda t: t.url == free_url(2)))
    assert url == free_url(1)
    assert t.url == free_url(2)
    assert ("starting", free_url(2)) in statuses
    lines = tunnel_lines(capsys.readouterr().out)
    assert [ln["code"] for ln in lines][:1] == ["session_expired"] and lines[0]["tunnel"] == "pinggy"
    assert [ln["code"] for ln in lines][1:] in ([], ["ok"])  # "ok" once the new address passed its check


def test_pinggy_time_exceeded_text_is_session_expired(tmp_path, monkeypatch, capsys):
    """What Pinggy really prints at the 60-minute limit (Linux, 2026-12-21), even if the session seemed shorter."""
    patch_gate(monkeypatch, "ok")
    ended = FREE_OUT[:3] + ["\r", "===========================\r", "Time exceeded\r", "===========================\r"]
    exe = fake_ssh(tmp_path, {"out": ended, "sleep": 0.3,
                              "err": ["Connection to a.pinggy.io closed by remote host."]}, {"out": FREE_OUT})
    run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch, after=_wait_for(lambda t: t.url == free_url(2)))
    assert [ln["code"] for ln in tunnel_lines(capsys.readouterr().out)][:1] == ["session_expired"]


def test_short_free_session_is_not_session_expired(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"out": FREE_OUT, "sleep": 0.3}, {"out": FREE_OUT})
    run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch, after=_wait_for(lambda t: t.url == free_url(2)))
    assert tunnel_lines(capsys.readouterr().out) == []


def test_reconnect_leaves_a_line_in_the_log(tmp_path, monkeypatch, capsys):
    """A Pro reconnect on the same address prints no READY_JSON; one plain line on stderr records it."""
    patch_gate(monkeypatch, "ok")
    statuses = []
    exe = fake_ssh(tmp_path, {"out": PRO_OUT, "sleep": 0.3}, {"out": PRO_OUT, "sleep": 5})
    run_pinggy(setup_for(tmp_path, "pro", exe, token=FAKE_TOKEN), monkeypatch, statuses,
               after=_wait_for(lambda t: statuses.count(("ready", "https://dmksmrwbfg.a.pinggy.link")) >= 2))
    err = capsys.readouterr().err
    assert err.count("Pinggy tunnel reconnected: https://dmksmrwbfg.a.pinggy.link (same address)") == 1


def test_pro_reconnect_keeps_the_same_url(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "ok")
    statuses = []
    exe = fake_ssh(tmp_path, {"out": PRO_OUT, "sleep": 0.3}, {"out": PRO_OUT})
    run_pinggy(setup_for(tmp_path, "pro", exe, token=FAKE_TOKEN), monkeypatch, statuses,
               after=_wait_for(lambda t: statuses.count(("starting", "https://dmksmrwbfg.a.pinggy.link")) >= 2))
    assert starts(tmp_path) >= 2
    assert {u for _, u in statuses if u} == {"https://dmksmrwbfg.a.pinggy.link"}
    assert tunnel_lines(capsys.readouterr().out) == []


def test_lost_connection_after_start_is_reported_once(tmp_path, monkeypatch, capsys):
    patch_gate(monkeypatch, "ok")
    exe = fake_ssh(tmp_path, {"out": FREE_OUT, "sleep": 0.3},
                   {"err": ["client_loop: send disconnect: Broken pipe"], "sleep": 0})
    run_pinggy(setup_for(tmp_path, "free", exe), monkeypatch, after=_wait_for(lambda t: starts(tmp_path) >= 5))
    lines = tunnel_lines(capsys.readouterr().out)
    assert [ln["code"] for ln in lines] == ["connection_blocked"]


def test_working_again_after_a_problem_says_ok(tmp_path, monkeypatch, capsys):
    """After connection_blocked, a Pro reconnect on the same address prints TUNNEL_JSON "ok", so a launcher can
    clear the problem it shows; without a problem before, a working tunnel prints nothing."""
    patch_gate(monkeypatch, "ok")
    statuses = []
    exe = fake_ssh(tmp_path, {"out": PRO_OUT, "sleep": 0.3},
                   {"err": ["client_loop: send disconnect: Broken pipe"], "sleep": 0},
                   {"err": ["client_loop: send disconnect: Broken pipe"], "sleep": 0},
                   {"err": ["client_loop: send disconnect: Broken pipe"], "sleep": 0},
                   {"out": PRO_OUT, "sleep": 5})
    run_pinggy(setup_for(tmp_path, "pro", exe, token=FAKE_TOKEN), monkeypatch, statuses,
               after=_wait_for(lambda t: statuses.count(("ready", "https://dmksmrwbfg.a.pinggy.link")) >= 2))
    lines = tunnel_lines(capsys.readouterr().out)
    assert [ln["code"] for ln in lines] == ["connection_blocked", "ok"]
    assert lines[1]["tunnel"] == "pinggy-pro"


def test_tunnel_json_line(capsys):
    tunnel.tunnel_json("ssh_missing", "pinggy", "No ssh.")
    out = capsys.readouterr().out
    assert out == 'TUNNEL_JSON {"code": "ssh_missing", "tunnel": "pinggy", "message": "No ssh."}\n'


def test_every_code_has_a_message():
    for code in ("token_missing", "token_invalid", "connection_blocked", "gate_failed_no_post", "gate_failed_none",
                 "session_expired", "ssh_missing"):
        assert pinggy.MESSAGES[code]


def test_ssh_env_sets_bin_sh_except_on_windows():
    assert pinggy.ssh_env("linux", {"SHELL": "/usr/bin/nu", "PATH": "/bin"}) == {"SHELL": "/bin/sh", "PATH": "/bin"}
    assert pinggy.ssh_env("darwin", {})["SHELL"] == "/bin/sh"
    assert pinggy.ssh_env("win32", {"SHELL": "x"}) is None
