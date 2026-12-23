import json
import subprocess
import sys
import time

import pytest

from simple_ars.storage import RunLock, RunLocked, is_running

HOLDER = (
    "import sys, time\n"
    "from simple_ars.storage import RunLock\n"
    "l = RunLock(sys.argv[1]); assert l.acquire()\n"
    "print('held', flush=True)\n"
    "{tail}"
)


def hold(run_dir, tail="time.sleep(60)\n"):
    p = subprocess.Popen([sys.executable, "-c", HOLDER.format(tail=tail), str(run_dir)],
                         stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "held"
    return p


def test_lock_blocks_second_holder(tmp_path):
    first, second = RunLock(tmp_path / "r"), RunLock(tmp_path / "r")
    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()


def test_lock_as_context_manager_raises_when_held(tmp_path):
    with RunLock(tmp_path):
        with pytest.raises(RunLocked):
            with RunLock(tmp_path):
                pass
    with RunLock(tmp_path):
        pass


def released(run_dir) -> bool:
    """True once no process holds the run folder. On Windows the virtual environment's python.exe only starts the real
    Python, which ends (and lets go of the lock) a few ms after p.wait() returns."""
    deadline = time.monotonic() + 2
    while is_running(run_dir):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def test_is_running(tmp_path):
    assert not is_running(tmp_path / "missing")
    assert not is_running(tmp_path)
    p = hold(tmp_path)
    try:
        assert is_running(tmp_path)
    finally:
        p.kill()
        p.wait()
    assert released(tmp_path)


def test_lock_released_when_process_dies(tmp_path):
    p = hold(tmp_path, tail="import os; os._exit(0)\n")
    p.wait()
    assert (tmp_path / "run.lock").exists()
    assert released(tmp_path)


def test_start_refuses_a_run_held_by_another_process(tmp_path, monkeypatch, capsys):
    import simple_ars.__main__ as m
    q = tmp_path / "q.yaml"
    q.write_text("title: T\nquestions:\n  - id: a\n    type: choice\n    title: A\n    options: [x, y]\n",
                 encoding="utf-8")
    runs = tmp_path / "runs"

    class Held:
        def __init__(self, run_dir):
            self.run_dir = run_dir

        def acquire(self):
            return False
    monkeypatch.setattr(m, "RunLock", Held)
    with pytest.raises(SystemExit) as e:
        m.main([str(q), "--no-tunnel", "--no-update-check", "--runs-dir", str(runs)])
    assert e.value.code == 2
    assert "This run is already open in another simple-ars." in capsys.readouterr().err
    assert not list(runs.glob("*/events.jsonl"))
