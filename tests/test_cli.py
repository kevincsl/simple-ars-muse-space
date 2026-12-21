"""Command-line details: version label."""

import json

import pytest


def test_version_label_reads_release_date_from_changelog(tmp_path):
    from importlib.metadata import version

    from simple_ars.__main__ import version_label
    v = version("simple-ars")
    log = tmp_path / "CHANGELOG.md"
    log.write_text(f"# Changelog\n\n## Unreleased\n\n## {v} — 2026-12-03\n\n- x\n", encoding="utf-8")
    assert version_label(log) == f"{v} (2026-12-03)"
    log.write_text("# Changelog\n\n## 9.9.9 — 2030-01-01\n", encoding="utf-8")
    assert version_label(log) == v  # no section for this version: version only
    assert version_label(tmp_path / "missing.md") == v


def test_tunnel_options_are_exclusive(capsys):
    import pytest
    from simple_ars.__main__ import parse_args
    a = parse_args(["q.yaml", "--cloudflare-tunnel-config", "x.yml"])
    assert a.cloudflare_tunnel_config == "x.yml"
    with pytest.raises(SystemExit):
        parse_args(["q.yaml", "--cloudflare-tunnel-config", "x.yml", "--public-url", "https://a.b"])


def _run_check(argv):
    from simple_ars.__main__ import main
    try:
        main(argv)
    except SystemExit as e:
        return e.code
    return 0


def test_check_ok_talk(capsys):
    assert _run_check(["--check", "questions/sample.yaml"]) == 0
    assert capsys.readouterr().out.startswith("OK: questions/sample.yaml: 8 questions, 1 info page (talk), language en")


def test_check_ok_party_quiz(capsys):
    assert _run_check(["--check", "questions/sample-party.yaml"]) == 0
    assert "(party, quiz)" in capsys.readouterr().out
    assert _run_check(["--check", "questions/sample-quiz.zh-TW.yaml"]) == 0
    assert "6 questions (quiz), 1 select-all, language zh-TW" in capsys.readouterr().out


def test_check_warning_still_ok(tmp_path, capsys):
    f = tmp_path / "q.yaml"
    f.write_text('title: T\nquestions:\n  - id: a\n    type: choice\n    title: Q\n    code: "1234"\n'
                 '    options: [x, y]\n', encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("OK: ")
    assert "\n  warning: " in out


def test_check_errors_exit_2(tmp_path, capsys):
    f = tmp_path / "q.yaml"
    f.write_text("title: T\nquestions:\n  - id: s\n    type: scoreboard\n    title: S\n", encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 2
    assert "scoreboard items need `audience: named`" in capsys.readouterr().err


def test_check_missing_file_exit_2(tmp_path, capsys):
    assert _run_check(["--check", str(tmp_path / "nope.yaml")]) == 2
    err = capsys.readouterr().err
    assert "cannot read" in err and "Traceback" not in err


def test_check_starts_nothing(monkeypatch, capsys):
    import uvicorn
    import simple_ars.__main__ as m

    def boom(*a, **k):
        raise AssertionError("--check must not start anything")
    monkeypatch.setattr(uvicorn, "run", boom)
    monkeypatch.setattr(m, "RunStorage", boom)
    monkeypatch.setattr(m, "QuickTunnel", boom)
    monkeypatch.setattr(m, "check_available", boom)
    assert _run_check(["--check", "questions/sample.yaml"]) == 0


def test_check_prints_theme_warnings(tmp_path, capsys):
    f = tmp_path / "q.yaml"
    f.write_text('title: T\nquestions:\n  - {id: a, type: choice, title: Q, options: [x, y]}\n'
                 'theme:\n  background: "#ffffff"\n  text: "#bbbbbb"\n', encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 0
    assert "\n  warning: theme: text on background" in capsys.readouterr().out


def test_ai_api_options(monkeypatch, capsys):
    import pytest
    from simple_ars.__main__ import parse_args
    monkeypatch.delenv("SIMPLE_ARS_AI_MODEL", raising=False)
    with pytest.raises(SystemExit):
        parse_args(["q.yaml", "--ai", "openai"])  # no model anywhere
    assert "SIMPLE_ARS_AI_MODEL" in capsys.readouterr().err
    assert parse_args(["q.yaml", "--ai", "openai", "--ai-model", "gpt-oss-120b"]).ai_model == "gpt-oss-120b"
    monkeypatch.setenv("SIMPLE_ARS_AI_MODEL", "gpt-oss-120b")
    assert parse_args(["q.yaml", "--ai", "openai"]).ai == "openai"
    assert parse_args(["q.yaml", "--ai", "anthropic", "--ai-model", "claude-haiku-5-5"]).ai == "anthropic"
    with pytest.raises(SystemExit):
        parse_args(["q.yaml", "--ai-model", "x"])  # --ai claude takes no model


def test_ai_none_parses(capsys):
    from simple_ars.__main__ import parse_args
    assert parse_args(["q.yaml", "--ai", "none"]).ai == "none"


def test_ai_none_rejects_ai_model(capsys):
    import pytest
    from simple_ars.__main__ import parse_args
    with pytest.raises(SystemExit):
        parse_args(["q.yaml", "--ai", "none", "--ai-model", "x"])
    assert "--ai none" in capsys.readouterr().err


def _pictures_file(tmp_path, pics):
    import io

    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (100, 50), "navy").save(out, "PNG")
    for name, data in pics.items():
        (tmp_path / name).write_bytes(out.getvalue() if data is None else data)
    f = tmp_path / "q.yaml"
    f.write_text("title: T\nquestions:\n"
                 "  - id: a\n    type: choice\n    title: Q\n    image: a.png\n    options: [x, y]\n"
                 "  - id: b\n    type: choice\n    title: Q2\n    image: a.png\n"
                 "    options: [{image: b.png}, {image: b.png}]\n", encoding="utf-8")
    return f


def test_check_prints_picture_total(tmp_path, capsys):
    f = _pictures_file(tmp_path, {"a.png": None, "b.png": None})
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert "pictures: 2 files, 1 KB as sent; every phone downloads these during the quiz\n" in out
    assert "shrunk" not in out


def test_check_shows_shrunk_picture_with_relative_path(tmp_path, capsys):
    from conftest import line_drawing_png
    f = _pictures_file(tmp_path, {"a.png": line_drawing_png(6000, 4000), "b.png": None})
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert "(1 shrunk from" in out and "\n  a.png: " in out


def test_check_without_pictures_has_no_pictures_line(capsys):
    assert _run_check(["--check", "questions/sample.yaml"]) == 0
    assert "pictures:" not in capsys.readouterr().out


def test_check_broken_picture_is_an_error(tmp_path, capsys):
    from conftest import png_bytes
    f = _pictures_file(tmp_path, {"a.png": png_bytes(100, 50)[:40], "b.png": None})
    assert _run_check(["--check", str(f)]) == 2
    err = capsys.readouterr().err
    assert "has errors" in err and ": picture a.png: cannot open the picture" in err


def test_ready_info_fields(qfile, sink, tmp_path):
    import json
    from pathlib import Path
    from types import SimpleNamespace

    from simple_ars.__main__ import ready_info
    from simple_ars.state import Engine

    engine = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    args = SimpleNamespace(port=8123)
    info = ready_info(engine, args, tmp_path / "runs" / "x")
    assert set(info) == {"version", "port", "presenter_url", "presenter_remote_url",
                         "presenter_remote_qr_url", "audience_url", "public_url", "run_dir"}
    assert info["port"] == 8123
    assert info["presenter_url"] == f"http://localhost:8123/present?key={'k' * 24}"
    assert "key=" in info["presenter_url"]
    assert Path(info["run_dir"]).is_absolute()
    assert info["presenter_remote_url"] is None and info["audience_url"] is None and info["public_url"] is None
    assert info["presenter_remote_qr_url"] is None
    json.dumps(info)

    engine.set_tunnel("ready", "https://x.example")
    info = ready_info(engine, args, tmp_path)
    assert info["public_url"] == "https://x.example"
    assert info["presenter_remote_url"] == f"https://x.example/present?key={'k' * 24}"
    assert info["audience_url"].startswith("https://x.example/join")
    assert info["presenter_remote_qr_url"] == f"http://localhost:8123/present/qr?key={'k' * 24}"


def test_stop_signals_posix():
    import signal
    import sys

    import pytest
    from simple_ars.__main__ import stop_signals
    if sys.platform == "win32":
        pytest.skip("POSIX only")
    assert signal.SIGTERM in stop_signals() and signal.SIGHUP in stop_signals()


def test_stop_signals_windows(monkeypatch):
    import signal
    import sys

    from simple_ars.__main__ import stop_signals
    if sys.platform != "win32":  # elsewhere SIGBREAK does not exist: pretend, with a stand-in number
        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setattr(signal, "SIGBREAK", 9999, raising=False)
    got = stop_signals()
    assert signal.SIGBREAK in got and signal.SIGTERM in got
    assert not hasattr(signal, "SIGHUP") or signal.SIGHUP not in got


def test_sighup_writes_results(tmp_path):
    import json
    import os
    import signal
    import socket
    import subprocess
    import sys
    import time
    import urllib.request
    from pathlib import Path

    import pytest
    if sys.platform == "win32":
        pytest.skip("SIGHUP is POSIX only")
    root = Path(__file__).resolve().parent.parent
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen(
        [sys.executable, "-m", "simple_ars", str(root / "questions" / "sample.yaml"), "--no-tunnel",
         "--no-browser", "--port", str(port)],
        cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(root / "src"), "SIMPLE_ARS_NO_UPDATE_CHECK": "1"},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        info = None
        deadline = time.time() + 30
        while info is None and time.time() < deadline:
            line = proc.stdout.readline()
            if not line:
                break
            if line.startswith("READY_JSON "):
                info = json.loads(line[len("READY_JSON "):])
        assert info, "no READY_JSON line"
        base = f"http://127.0.0.1:{info['port']}"
        key = info["presenter_url"].split("key=")[1]

        def call(path, body=None):
            req = urllib.request.Request(base + path, headers={"X-ARS-Key": key, "Content-Type": "application/json"},
                                         data=None if body is None else json.dumps(body).encode())
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read())

        call("/api/presenter/action", {"action": "next", "session_id": None})
        sid = call("/api/presenter/state")["session"]["id"]
        call("/api/presenter/action", {"action": "start", "session_id": sid})  # a started session gets a sessions.csv row
        proc.send_signal(signal.SIGHUP)
        proc.wait(timeout=20)
        assert (Path(info["run_dir"]) / "sessions.csv").exists()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_check_counts_select_all(tmp_path, capsys):
    f = tmp_path / "f.yaml"
    f.write_text("title: T\nquestions:\n"
                 "  - {id: a, type: choice, title: A, options: [x, y, z], answer: [1, 3]}\n"
                 "  - {id: b, type: choice, title: B, options: [x, y], answer: 1}\n"
                 "  - {id: c, type: choice, title: C, options: [x, y]}\n", encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 0
    assert f"OK: {f}: 3 questions (quiz), 1 select-all, language " in capsys.readouterr().out


def test_check_line_counts_kinds(tmp_path, capsys):
    f = tmp_path / "f.yaml"
    f.write_text("title: T\naudience: named\nquestions:\n"
                 "  - {id: a, type: choice, title: A, options: [x, y]}\n"
                 "  - {id: b, type: text, title: B}\n"
                 "  - {id: c, type: choice, title: C, options: [x, y], answer: [1, 2]}\n"
                 "  - {id: s, type: scoreboard, title: S}\n"
                 "  - {id: p, type: page, title: P, text: hi}\n", encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 0
    assert (f"OK: {f}: 3 questions, 1 scoreboard, 1 info page (party, quiz), 1 select-all, language bilingual"
            in capsys.readouterr().out)
    g = tmp_path / "g.yaml"
    g.write_text("title: T\nquestions:\n  - {id: p, type: page, title: P}\n  - {id: q, type: page, title: Q}\n",
                 encoding="utf-8")
    assert _run_check(["--check", str(g)]) == 0
    assert f"OK: {g}: 0 questions, 2 info pages (talk), language bilingual" in capsys.readouterr().out


def test_check_prints_page_picture_summary(tmp_path, capsys):
    f = _pictures_file(tmp_path, {"a.png": None, "b.png": None, "page.png": None})
    from conftest import line_drawing_png
    (tmp_path / "page.png").write_bytes(line_drawing_png(3000, 2000))
    f.write_text(f.read_text(encoding="utf-8")
                 + "  - id: p\n    type: page\n    title: Pump\n    image: page.png\n", encoding="utf-8")
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert "2 questions, 1 info page" in out
    assert "pictures: 2 files, 1 KB as sent; every phone downloads these during the quiz\n" in out
    from simple_ars.pictures import _size_text
    size = _size_text((tmp_path / "page.png").stat().st_size)
    assert f"\nInfo-page pictures: 1, {size} in all (presenter only, not shrunk)\n" in out
    assert out.index("pictures: 2 files") < out.index("Info-page pictures")


def _huge_page_file(tmp_path):
    f = _pictures_file(tmp_path, {"a.png": None, "b.png": None})
    from conftest import line_drawing_png
    (tmp_path / "page.png").write_bytes(line_drawing_png(5000, 3000))
    f.write_text(f.read_text(encoding="utf-8")
                 + "  - id: p\n    type: page\n    title: Pump\n    image: page.png\n", encoding="utf-8")
    return f


def test_check_warns_about_huge_page_picture(tmp_path, capsys):
    f = _huge_page_file(tmp_path)
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert "\n  warning: question 3: info-page picture page.png is 5000×3000, " in out
    assert "about 1920×1080 is enough\n" in out


def test_start_prints_page_picture_line_and_warning(tmp_path, monkeypatch, capsys):
    import pytest
    import simple_ars.__main__ as m

    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop
    monkeypatch.setattr(m, "RunLock", stop)  # right after the start-up lines
    f = _huge_page_file(tmp_path)
    with pytest.raises(Stop):
        m.main([str(f), "--no-tunnel", "--no-update-check"])
    cap = capsys.readouterr()
    assert "\nInfo-page pictures: 1, " in cap.out and "pictures: 2 files" in cap.out
    assert "warning: question 3: info-page picture page.png is 5000×3000, " in cap.err


def test_ai_codex_is_accepted_with_and_without_a_model():
    from simple_ars.__main__ import parse_args
    assert parse_args(["q.yaml", "--ai", "codex"]).ai == "codex"
    assert parse_args(["q.yaml", "--ai", "codex", "--ai-model", "gpt-x"]).ai_model == "gpt-x"


def test_start_never_asks_about_earlier_runs(tmp_path, monkeypatch, capsys):
    import simple_ars.__main__ as m
    q = tmp_path / "q.yaml"
    q.write_text("title: T\nquestions:\n  - id: a\n    type: choice\n    title: A\n    options: [x, y]\n",
                 encoding="utf-8")
    old = tmp_path / "runs" / "20260101-000000"
    old.mkdir(parents=True)
    (old / "state.json").write_text(json.dumps({"question_file": str(q.resolve())}), encoding="utf-8")

    class Stop(Exception):
        pass

    def stop(run_dir):
        raise Stop(str(run_dir))
    monkeypatch.setattr(m, "RunLock", stop)
    monkeypatch.setattr("builtins.input", lambda *a: (_ for _ in ()).throw(AssertionError("asked")))
    with pytest.raises(Stop) as e:
        m.main([str(q), "--no-tunnel", "--no-update-check", "--runs-dir", str(tmp_path / "runs")])
    assert "20260101-000000" not in str(e.value)


def test_two_starts_in_one_second_get_their_own_run_folders(tmp_path):
    from datetime import datetime
    from simple_ars.__main__ import new_run_dir
    now = datetime(2026, 12, 18, 15, 0, 0)
    first, second, third = (new_run_dir(tmp_path / "runs", now) for _ in range(3))
    assert [first.name, second.name, third.name] == ["20261218-150000", "20261218-150000-2", "20261218-150000-3"]
    assert all(f.is_dir() for f in (first, second, third))


def _args(**kw):
    from types import SimpleNamespace
    return SimpleNamespace(**{"public_url": None, "cloudflare_tunnel_config": None, "no_tunnel": False, **kw})


def test_signal_cap_only_limited_on_own_quick_tunnel():
    from simple_ars.__main__ import signal_cap_for
    from simple_ars.signals import DEFAULT_SIGNAL_CAP, QUICK_TUNNEL_SIGNAL_CAP
    assert signal_cap_for(_args()) == QUICK_TUNNEL_SIGNAL_CAP == 100
    assert signal_cap_for(_args(public_url="https://x.example")) == DEFAULT_SIGNAL_CAP == 2000
    assert signal_cap_for(_args(cloudflare_tunnel_config="t.yml")) == 2000
    assert signal_cap_for(_args(no_tunnel=True)) == 2000


def test_shutdown_closes_signal_sockets(tmp_path):
    import os
    import signal
    import socket
    import subprocess
    import sys
    import time
    from pathlib import Path

    from websockets.sync.client import connect

    if sys.platform == "win32":
        pytest.skip("SIGINT to a child is POSIX only")
    root = Path(__file__).resolve().parent.parent
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen(
        [sys.executable, "-m", "simple_ars", str(root / "questions" / "sample.yaml"), "--no-tunnel",
         "--no-browser", "--port", str(port)],
        cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(root / "src"), "SIMPLE_ARS_NO_UPDATE_CHECK": "1"},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    socks = []
    try:
        deadline = time.time() + 30
        ready = False
        while time.time() < deadline:
            line = proc.stdout.readline()
            if not line:
                break
            if line.startswith("READY_JSON "):
                ready = True
                break
        assert ready, "no READY_JSON line"
        socks = [connect(f"ws://127.0.0.1:{port}/api/signal") for _ in range(3)]
        time.sleep(0.3)
        t0 = time.time()
        proc.send_signal(signal.SIGINT)
        proc.wait(timeout=5)
        assert time.time() - t0 < 5
        for ws in socks:  # the server said goodbye: recv ends with a close, not a timeout
            from websockets.exceptions import ConnectionClosed
            with pytest.raises(ConnectionClosed):
                ws.recv(timeout=2)
    finally:
        for ws in socks:
            ws.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_signal_cap_also_limited_for_public_url_on_a_quick_tunnel():
    from simple_ars.__main__ import signal_cap_for
    assert signal_cap_for(_args(public_url="https://abc-def.trycloudflare.com")) == 100
    assert signal_cap_for(_args(public_url="https://abc-def.trycloudflare.com/")) == 100
    assert signal_cap_for(_args(public_url="https://nottrycloudflare.com")) == 2000


def _gif_file(tmp_path, spin: bytes):
    from conftest import gif_bytes
    (tmp_path / "spin.gif").write_bytes(spin)
    (tmp_path / "dot.gif").write_bytes(gif_bytes(40, 30))
    (tmp_path / "page.gif").write_bytes(spin)
    f = tmp_path / "q.yaml"
    f.write_text("title: T\nquestions:\n"
                 "  - id: a\n    type: choice\n    title: Q\n    image: spin.gif\n    options: [x, y]\n    answer: 1\n"
                 "  - id: b\n    type: choice\n    title: Q2\n    options: [{image: dot.gif}, {image: spin.gif}]\n"
                 "  - id: p\n    type: page\n    title: Pump\n    image: page.gif\n", encoding="utf-8")
    return f


def test_check_counts_animated_gifs_at_full_size_and_names_them(tmp_path, capsys):
    from conftest import gif_bytes
    from simple_ars.pictures import _size_text
    spin = gif_bytes(300, 300, frames=5, noise=True)
    f = _gif_file(tmp_path, spin)
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    total = _size_text(len(spin) + (tmp_path / "dot.gif").stat().st_size)
    assert (f"pictures: 2 files, {total} as sent; animated GIFs, sent as is: spin.gif; "
            "every phone downloads these during the quiz\n") in out
    assert f"Info-page pictures: 1, {_size_text(len(spin))} in all" in out
    assert "warning" not in out  # under 1 MB


def test_check_warns_about_an_animated_gif_over_1_mb_but_accepts_it(tmp_path, capsys, monkeypatch):
    import simple_ars.pictures as pictures
    from conftest import gif_bytes
    monkeypatch.setattr(pictures, "ANIMATED_GIF_WARN_BYTES", 100 * 1024)
    f = _gif_file(tmp_path, gif_bytes(300, 300, frames=5, noise=True))
    assert _run_check(["--check", str(f)]) == 0
    out = capsys.readouterr().out
    assert "  warning: question 1: picture spin.gif is an animated GIF of " in out
    assert "every phone downloads it (100 phones: about " in out
    assert "  warning: question 3: info-page picture page.gif is an animated GIF of " in out
