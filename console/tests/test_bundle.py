import io
import stat
import subprocess
import sys
import zipfile

import pytest
import yaml

from simple_ars_console.bundle import ImportRefused, export_set, import_file
from simple_ars_console.sets import SetStore

def _png() -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, "PNG")
    return buf.getvalue()


PNG = _png()
QUESTIONS = ("title: T\nlanguage: en\nquestions:\n"
             "  - id: q1\n    type: choice\n    title: Q\n    image: figures/{stem}/a.png\n    options: [Y, N]\n")


@pytest.fixture
def store(tmp_path):
    (tmp_path / "sets").mkdir()
    return SetStore(tmp_path)


def make_zip(entries: dict, *, links=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            info = zipfile.ZipInfo(name)
            if name in links:
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, data)
    return buf.getvalue()


def test_import_yaml(store):
    res = import_file(store, "My Talk.yaml", QUESTIONS.format(stem="My Talk").encode())
    assert res.stem == "my-talk"
    assert not res.had_comments
    assert not res.check.ok  # picture missing: imported, error shown
    assert store.get("my-talk")["title"] == "T"
    assert "figures/my-talk/a.png" in store.yaml_path("my-talk").read_text()


def test_import_yaml_with_comments_flags_it(store):
    res = import_file(store, "a.yaml", b"# note\ntitle: T\nquestions:\n  - {id: q1, type: choice, title: Q, options: [Y, N]}\n")
    assert res.had_comments and res.check.ok


def test_import_zip_upstream_layout(store):
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), "figures/a/a.png": PNG})
    res = import_file(store, "whatever.zip", z)
    assert res.stem == "a" and res.check.ok, res.check.errors
    assert (store.root / "sets/a/figures/a/a.png").read_bytes() == PNG


def test_import_zip_with_top_folder(store):
    z = make_zip({"wrap/a.yaml": QUESTIONS.format(stem="a"), "wrap/figures/a/a.png": PNG})
    res = import_file(store, "x.zip", z)
    assert res.stem == "a" and res.check.ok, res.check.errors


def test_import_zip_renamed_stem_moves_pictures(store):
    import_file(store, "a.yaml", b"title: T\nquestions:\n  - {id: q1, type: choice, title: Q, options: [Y, N]}\n")
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), "figures/a/a.png": PNG})
    res = import_file(store, "a.zip", z)
    assert res.stem == "a-2" and res.check.ok, res.check.errors
    assert "figures/a-2/a.png" in store.yaml_path("a-2").read_text()


@pytest.mark.parametrize("bad", ["../evil.png", "/abs.png", pytest.param("figures\\x.png", marks=pytest.mark.skipif(
    sys.platform == "win32", reason="zipfile on Windows turns \\ into / when writing and reading")), "figures/../../e.png"])
def test_zip_slip_refused(store, bad):
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), bad: PNG})
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", z)
    assert store._stems() == set()
    assert list(store.root.iterdir()) == [store.root / "sets"]


def test_zip_symlink_refused(store):
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), "figures/a/a.png": "/etc/passwd"}, links={"figures/a/a.png"})
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", z)


def test_zip_too_many_entries_refused(store):
    entries = {"a.yaml": QUESTIONS.format(stem="a")}
    entries.update({f"figures/a/{i}.png": PNG for i in range(500)})
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", make_zip(entries))


def test_zip_other_entries_and_non_pictures_refused(store):
    for extra in ({"run.sh": "x"}, {"figures/a/a.png": b"not a picture"}):
        with pytest.raises(ImportRefused):
            import_file(store, "a.zip", make_zip({"a.yaml": QUESTIONS.format(stem="a"), **extra}))
    assert store._stems() == set()


def test_export_plain_yaml(store):
    stem = store.create("Plain", "en")
    name, data = export_set(store, stem)
    assert name == f"{stem}.yaml"
    assert yaml.safe_load(data)["title"] == "Plain"


def _set_with_picture(store):
    stem = store.create("Pics", "en")
    rel = store.add_picture(stem, "a.png", PNG)
    d = store.get(stem)
    d["questions"][0]["image"] = rel
    store.save(stem, d)
    return stem


def test_export_zip_roundtrip(store, tmp_path):
    stem = _set_with_picture(store)
    name, data = export_set(store, stem)
    assert name == f"{stem}.zip"
    other = SetStore(tmp_path / "other")
    (tmp_path / "other" / "sets").mkdir(parents=True)
    res = import_file(other, name, data)
    assert res.stem == stem and res.check.ok, res.check.errors
    assert other.get(stem) == store.get(stem)
    assert (other.root / f"sets/{stem}/figures/{stem}/a.png").read_bytes() == PNG


def test_export_zip_runs_in_engine(store, tmp_path):
    stem = _set_with_picture(store)
    _, data = export_set(store, stem)
    out = tmp_path / "unzipped"
    zipfile.ZipFile(io.BytesIO(data)).extractall(out)
    r = subprocess.run([sys.executable, "-m", "simple_ars", "--check", str(out / f"{stem}.yaml")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_damaged_zip_refused(store):
    entries = {"a.yaml": QUESTIONS.format(stem="a"), "figures/a/a.png": PNG}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for n, d in entries.items():
            zf.writestr(n, d)
    raw = bytearray(buf.getvalue())
    at = raw.index(PNG) + 20
    raw[at] ^= 0xFF
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", bytes(raw))
    assert store._stems() == set()
    assert list(store.root.iterdir()) == [store.root / "sets"]


@pytest.mark.parametrize("bad", ["figures/a/b:c.png", "figures/a/CON.png", "figures/a/nul", "figures/a/Aux.PNG",
                                 "figures/a/com1.png", "figures/a/LPT1.x.png", "figures/prn/a.png",
                                 "figures/a/q?.png", "figures/a/end.", "figures/a/end .png "])
def test_names_invalid_on_some_systems_refused(store, bad):
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), bad: PNG})
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", z)
    assert store.list() == []


def test_write_failure_becomes_refusal(store, monkeypatch):
    from pathlib import Path

    def broken(self, data):
        raise OSError(22, "Invalid argument")
    monkeypatch.setattr(Path, "write_bytes", broken)
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), "figures/a/a.png": PNG})
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", z)
    assert store.list() == []


OLD = (b"title: T\naudience: named\nname_check: false\nquestions:\n"
       b"  - {id: q1, type: choice, title: Q, options: [A, B, C], select: many, answer: [1, 2]}\n")


def _assert_new_keys(store, stem, res):
    assert res.check.ok, res.check.errors
    text = store.yaml_path(stem).read_text()
    assert "ai_moderation: false" in text and "multiple: true" in text
    assert "name_check" not in text and "select" not in text


def test_import_old_key_yaml(store):
    res = import_file(store, "old.yaml", OLD)
    _assert_new_keys(store, res.stem, res)


def test_import_old_key_zip(store):
    res = import_file(store, "x.zip", make_zip({"old.yaml": OLD}))
    _assert_new_keys(store, res.stem, res)
