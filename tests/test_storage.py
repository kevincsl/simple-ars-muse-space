import json
import subprocess
import sys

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


def test_is_running(tmp_path):
    assert not is_running(tmp_path / "missing")
    assert not is_running(tmp_path)
    p = hold(tmp_path)
    try:
        assert is_running(tmp_path)
    finally:
        p.kill()
        p.wait()
    assert not is_running(tmp_path)


def test_lock_released_when_process_dies(tmp_path):
    p = hold(tmp_path, tail="import os; os._exit(0)\n")
    p.wait()
    assert (tmp_path / "run.lock").exists()
    assert not is_running(tmp_path)


def test_start_refuses_a_run_held_by_another_process(tmp_path, capsys):
    import simple_ars.__main__ as m
    q = tmp_path / "q.yaml"
    q.write_text("title: T\nquestions:\n  - id: a\n    type: choice\n    title: A\n    options: [x, y]\n",
                 encoding="utf-8")
    run = tmp_path / "runs" / "20260101-000000"
    run.mkdir(parents=True)
    (run / "state.json").write_text(json.dumps({"question_file": str(q.resolve())}), encoding="utf-8")
    p = hold(run)
    try:
        with pytest.raises(SystemExit) as e:
            m.main([str(q), "--no-tunnel", "--no-update-check", "--resume", str(run)])
    finally:
        p.kill()
        p.wait()
    assert e.value.code == 2
    assert "This run is already open in another simple-ars." in capsys.readouterr().err
    assert not (run / "events.jsonl").exists()
