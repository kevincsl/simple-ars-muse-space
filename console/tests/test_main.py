import os
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

from simple_ars_console import __main__ as cli

cli_port_free = cli.port_free


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start(port, data, *extra):
    env = {**os.environ, "SIMPLE_ARS_CONSOLE_NO_UPDATE_CHECK": "1"}
    return subprocess.Popen([sys.executable, "-m", "simple_ars_console", "--port", str(port), "--data-dir",
                             str(data), "--no-browser", *extra], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)


def wait_up(port, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        if cli.running_console(port):
            return
        time.sleep(0.1)
    raise AssertionError("console did not start")


@pytest.fixture
def console(tmp_path):
    port = free_port()
    proc = start(port, tmp_path)
    try:
        wait_up(port)
        yield port, proc, tmp_path
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.communicate()


def test_second_start_opens_browser_and_exits(console, monkeypatch):
    port, proc, data = console
    opened = []
    monkeypatch.setattr(cli, "open_browser", opened.append)
    monkeypatch.setattr(cli, "create_app", lambda *a, **k: pytest.fail("second console must not start"))
    assert cli.main(["--port", str(port), "--data-dir", str(data)]) == 0
    assert opened == [f"http://127.0.0.1:{port}/"]
    assert proc.poll() is None


def test_port_taken_by_other_program(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SIMPLE_ARS_CONSOLE_LANG", "zh-TW")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert cli.main(["--port", str(port), "--data-dir", str(tmp_path), "--no-browser"]) == 2
    err = capsys.readouterr().err
    assert "已被其他程式使用" in err and "already used" not in err


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_shutdown_called_on_exit_signal(console):
    port, proc, data = console
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(timeout=20) == 0
    assert "console: closing" in (data / "console.log").read_text(encoding="utf-8")
    out = proc.stdout.read()
    assert ("Keep this window open" in out) != ("保持此視窗開啟" in out)  # one language, the system's
    with pytest.raises(Exception):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/healthz", timeout=1)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_sighup_also_closes(console):
    port, proc, data = console
    proc.send_signal(signal.SIGHUP)
    assert proc.wait(timeout=20) == 0
    assert "console: closing" in (data / "console.log").read_text(encoding="utf-8")


def test_terminal_lines_follow_the_system_language(monkeypatch, capsys):
    from simple_ars_console import __main__ as cli
    monkeypatch.setenv("SIMPLE_ARS_CONSOLE_LANG", "zh-TW")
    cli.say(cli.KEEP_OPEN)
    monkeypatch.setenv("SIMPLE_ARS_CONSOLE_LANG", "en")
    cli.say(cli.KEEP_OPEN)
    monkeypatch.delenv("SIMPLE_ARS_CONSOLE_LANG")
    monkeypatch.setattr(cli.locale, "getlocale", lambda: ("Chinese (Traditional)_Taiwan", "950"))
    cli.say(cli.ALREADY_RUNNING, url="http://127.0.0.1:8300/")
    out = capsys.readouterr().out.splitlines()
    assert out == [cli.KEEP_OPEN[1], cli.KEEP_OPEN[0], "simple-ars-console 已在執行：http://127.0.0.1:8300/"]


def test_port_free_right_after_a_console_closed():
    """After Ctrl-C the browser's connections wait out TIME_WAIT (30 s on macOS); the port can be used at once."""
    import socket
    srv = socket.socket()
    if os.name != "nt":
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]
    cli = socket.create_connection(("127.0.0.1", port))
    conn, _ = srv.accept()
    conn.close()  # the server closes first, as at shutdown
    cli.close()
    srv.close()
    assert cli_port_free(port) is True


def test_running_console_never_asks_a_proxy(monkeypatch):
    """Behind an egress proxy (an agent's VM), the check of our own port must go straight to 127.0.0.1."""
    import urllib.request
    used = {}
    real = urllib.request.build_opener

    def spy(*handlers):
        used["handlers"] = handlers
        return real(*handlers)

    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")  # nothing listens there
    monkeypatch.setattr(urllib.request, "build_opener", spy)
    cli.running_console(1)  # port 1: nothing answers either way
    proxies = [h for h in used.get("handlers", ()) if isinstance(h, urllib.request.ProxyHandler)]
    assert proxies and proxies[0].proxies == {}
