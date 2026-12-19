import os
import stat

import pytest

from simple_ars_console.tunnelzip import TunnelZipError, differing, install, read_zip
from tunnelzip_util import HOST, ID, JSON, OTHER, YML, good_zip, make_zip


def test_reads_good_zip(tmp_path):
    z = read_zip(good_zip(tmp_path))
    assert (z.yml_name, z.json_name, z.host, z.port) == (f"{HOST}.yml", f"{ID}.json", HOST, 8000)
    assert "s3cret" not in repr(z)


@pytest.mark.parametrize("files, words", [
    ({"a.yml": YML}, "one .yml and one .json"),
    ({"a.yml": YML, f"{ID}.json": JSON, "__MACOSX/._a.yml": b"x"}, "one .yml and one .json"),
    ({"x/a.yml": YML, f"{ID}.json": JSON}, "one .yml and one .json"),
    ({"C:evil.yml": YML, f"{ID}.json": JSON}, "one .yml and one .json"),
    ({"con.yml": YML, f"{ID}.json": JSON}, "one .yml and one .json"),
    ({"a.yml": YML, "cred.json": JSON}, "one .yml and one .json"),
    ({"a.yml": YML, f"{ID}.json\n": JSON}, "one .yml and one .json"),
    ({"a.yml\n": YML, f"{ID}.json": JSON}, "one .yml and one .json"),
    ({"a.yml": YML.replace(ID.encode(), OTHER.encode()), f"{ID}.json": JSON}, "does not match"),
    ({"a.yml": YML, f"{ID}.json": b"not json"}, "json"),
    ({"a.yml": b"tunnel: x\n", f"{ID}.json": JSON}, "ingress"),
])
def test_rejects(tmp_path, files, words):
    with pytest.raises(TunnelZipError) as e:
        read_zip(make_zip(tmp_path, files))
    assert words in str(e.value)
    assert "s3cret" not in str(e.value)


def test_rejects_json_id_mismatch(tmp_path):
    bad = JSON.replace(ID.encode(), OTHER.encode())
    with pytest.raises(TunnelZipError, match="does not match"):
        read_zip(make_zip(tmp_path, {"a.yml": YML, f"{ID}.json": bad}))


def test_rejects_not_a_zip_and_too_big(tmp_path):
    t = tmp_path / "x.zip"
    t.write_text("hello")
    with pytest.raises(TunnelZipError, match="not a zip"):
        read_zip(t)
    big = tmp_path / "big.zip"
    big.write_bytes(b"0" * 1_048_577)
    with pytest.raises(TunnelZipError, match="too big"):
        read_zip(big)


def test_upper_case_id_matches(tmp_path):
    up = ID.upper()
    z = read_zip(make_zip(tmp_path, {"a.yml": YML.replace(ID.encode(), up.encode()), f"{ID}.json": JSON}))
    assert z.yml_name == "a.yml" and z.json_name == f"{ID}.json"


def test_install_makes_missing_folder(tmp_path):
    dest = tmp_path / ".cloudflared"
    p = install(read_zip(good_zip(tmp_path)), dest)
    assert p == dest / f"{HOST}.yml" and (dest / f"{ID}.json").read_bytes() == JSON
    if os.name == "posix":
        assert stat.S_IMODE(dest.stat().st_mode) == 0o700 and stat.S_IMODE(p.stat().st_mode) == 0o600
        assert stat.S_IMODE((dest / f"{ID}.json").stat().st_mode) == 0o600


def test_differing(tmp_path):
    z = read_zip(good_zip(tmp_path))
    dest = tmp_path / "d"
    assert differing(z, dest) == []
    install(z, dest)
    assert differing(z, dest) == []
    (dest / f"{HOST}.yml").write_bytes(b"other")
    assert differing(z, dest) == [f"{HOST}.yml"]


def test_install_into_a_file_fails_cleanly(tmp_path):
    f = tmp_path / "afile"
    f.write_text("x")
    with pytest.raises(TunnelZipError, match="Can't write to"):
        install(read_zip(good_zip(tmp_path)), f)


def test_password_protected_or_unsupported_zip(tmp_path, monkeypatch):
    p = good_zip(tmp_path)
    import zipfile
    def boom(self, *a, **k):
        raise RuntimeError("File is encrypted, password required for extraction")
    monkeypatch.setattr(zipfile.ZipFile, "read", boom)
    with pytest.raises(TunnelZipError, match="password-protected or packed"):
        read_zip(p)
    monkeypatch.undo()
    def nope(self, *a, **k):
        raise NotImplementedError("That compression method is not supported")
    monkeypatch.setattr(zipfile.ZipFile, "read", nope)
    with pytest.raises(TunnelZipError, match="password-protected or packed"):
        read_zip(p)


@pytest.mark.parametrize("files, reason", [
    ({"a.yml": YML}, "shape"),
    ({"a.yml": YML, f"{ID}.json": b"not json"}, "json_bad"),
    ({"a.yml": YML.replace(ID.encode(), OTHER.encode()), f"{ID}.json": JSON}, "id_mismatch"),
    ({"a.yml": b"tunnel: x\n", f"{ID}.json": JSON}, "config"),
])
def test_refusals_carry_a_reason_the_page_can_translate(tmp_path, files, reason):
    with pytest.raises(TunnelZipError) as e:
        read_zip(make_zip(tmp_path, files))
    assert e.value.reason == reason
    assert all(isinstance(v, str) for v in e.value.vars.values())
    assert "s3cret" not in str(e.value.vars)
