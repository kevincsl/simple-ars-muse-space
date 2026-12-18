"""The presenter key can be set with --presenter-key or SIMPLE_ARS_PRESENTER_KEY."""

import argparse

import pytest

from simple_ars.__main__ import parse_args, presenter_key_setting, ready_info
from simple_ars.apirunners import load_env_file
from simple_ars.app import remote_link_lines, remote_presenter_url
from simple_ars.state import Engine


def ns(key=None):
    return argparse.Namespace(presenter_key=key)


def test_flag_wins_over_env():
    assert presenter_key_setting(ns("flagkey"), {"SIMPLE_ARS_PRESENTER_KEY": "envkey"}) == "flagkey"


def test_env_used_and_trimmed():
    assert presenter_key_setting(ns(), {"SIMPLE_ARS_PRESENTER_KEY": "  1234 "}) == "1234"


def test_env_from_dotenv_file(tmp_path):
    f = tmp_path / ".env"
    f.write_text("SIMPLE_ARS_PRESENTER_KEY=abcd5678\n", encoding="utf-8")
    env: dict = {}
    load_env_file(f, env)
    assert presenter_key_setting(ns(), env) == "abcd5678"


def test_unset_is_none():
    assert presenter_key_setting(ns(), {}) is None
    assert presenter_key_setting(ns(), {"SIMPLE_ARS_PRESENTER_KEY": "  "}) is None


@pytest.mark.parametrize("bad,word", [("123", "4"), ("12 34", "space"), ("a\tbcd", "space"), ("x" * 201, "200"),
                                      ("ab\x00cd", "keyboard"), ("主持人1234", "keyboard"), ("caf\u00e9123", "keyboard")])
def test_bad_key_exits_2(bad, word, capsys):
    with pytest.raises(SystemExit) as e:
        presenter_key_setting(ns(bad), {})
    assert e.value.code == 2
    assert word in capsys.readouterr().err


def test_parse_args_has_flag():
    assert parse_args(["q.yaml", "--presenter-key", "abcd"]).presenter_key == "abcd"
    assert parse_args(["q.yaml"]).presenter_key is None


def test_printed_addresses_url_encode_the_key(qfile, sink, tmp_path):
    eng = Engine(qfile, run_secret=b"x" * 32, presenter_key="a&b#c", sink=sink)
    eng.public_url = "https://x.example"
    assert remote_presenter_url(eng) == "https://x.example/present?key=a%26b%23c"
    assert "key=a%26b%23c" in remote_link_lines(eng, 8000)[1]
    info = ready_info(eng, argparse.Namespace(port=8000), tmp_path)
    assert info["presenter_url"].endswith("?key=a%26b%23c")
    assert info["presenter_remote_qr_url"].endswith("?key=a%26b%23c")
