import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

from simple_ars_console import __main__ as cli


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


def test_port_taken_by_other_program(tmp_path, capsys):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert cli.main(["--port", str(port), "--data-dir", str(tmp_path), "--no-browser"]) == 2
    err = capsys.readouterr().err
    assert "already used" in err and "已被其他程式使用" in err and "；" not in err.split("\n")[0]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_shutdown_called_on_exit_signal(console):
    port, proc, data = console
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(timeout=20) == 0
    assert "console: closing" in (data / "console.log").read_text(encoding="utf-8")
    out = proc.stdout.read()
    assert "Keep this window open" in out and "保持此視窗開啟" in out
    with pytest.raises(Exception):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/healthz", timeout=1)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_sighup_also_closes(console):
    port, proc, data = console
    proc.send_signal(signal.SIGHUP)
    assert proc.wait(timeout=20) == 0
    assert "console: closing" in (data / "console.log").read_text(encoding="utf-8")
