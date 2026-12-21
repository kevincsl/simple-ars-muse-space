import io
import stat
import subprocess
import sys
import zipfile

import pytest
import yaml

from simple_ars_console.bundle import ImportRefused, export_set, import_file
from simple_ars_console.sets import SetStore

def _png(color="red") -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), color).save(buf, "PNG")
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
    assert res.stem == "My Talk"  # the file keeps its own name
    assert not res.had_comments
    assert not res.check.ok  # picture missing: imported, error shown
    assert store.get("My Talk")["title"] == "T"
    assert "figures/My Talk/a.png" in store.yaml_path("My Talk").read_text()


def test_import_yaml_keeps_yml_ending_and_takes_a_free_name(store):
    store.create("a", "en")
    res = import_file(store, "A.yml", b"title: T\nquestions:\n  - {id: q1, type: choice, title: Q, options: [Y, N]}\n")
    assert res.stem == "A-2" and (store.sets_dir / "A-2.yml").is_file()


def test_import_unusable_name_made_safe(store):
    res = import_file(store, "figures.yaml", b"title: T\nquestions:\n  - {id: q1, type: choice, title: Q, options: [Y, N]}\n")
    assert res.stem == "figures-set" and res.check.ok


def test_import_into_a_folder(store):
    (store.sets_dir / "生物" / "2026 秋").mkdir(parents=True)
    z = make_zip({"T.yaml": QUESTIONS.format(stem="T"), "figures/T/a.png": PNG})
    res = import_file(store, "T.zip", z, "生物/2026 秋")
    assert res.stem == "生物/2026 秋/T" and res.check.ok, res.check.errors
    assert (store.sets_dir / "生物/2026 秋/figures/T/a.png").read_bytes() == PNG
    with pytest.raises(KeyError):
        import_file(store, "T.zip", z, "no/such")


def test_import_name_taken_by_a_folder(store):
    (store.sets_dir / "T").mkdir()
    res = import_file(store, "T.yaml", b"title: T\nquestions:\n  - {id: q1, type: choice, title: Q, options: [Y, N]}\n")
    assert res.stem == "T-2"


def test_import_logo_clash(store):
    q = "title: T\ntheme:\n  logo: logos/x.png\nquestions:\n  - {id: q1, type: choice, title: Q, options: [Y, N]}\n"
    import_file(store, "A.zip", make_zip({"A.yaml": q, "logos/x.png": PNG}))
    other = _png("blue")
    res = import_file(store, "B.zip", make_zip({"B.yaml": q, "logos/x.png": other}))
    assert res.check.ok and store.get("B")["theme"]["logo"] == "logos/x-2.png"
    assert (store.sets_dir / "logos/x-2.png").read_bytes() == other
    res = import_file(store, "C.zip", make_zip({"C.yaml": q, "logos/x.png": PNG}))  # same bytes: shared
    assert store.get("C")["theme"]["logo"] == "logos/x.png"
    assert sorted(p.name for p in (store.sets_dir / "logos").iterdir()) == ["x-2.png", "x.png"]


def test_import_yaml_with_comments_flags_it(store):
    res = import_file(store, "a.yaml", b"# note\ntitle: T\nquestions:\n  - {id: q1, type: choice, title: Q, options: [Y, N]}\n")
    assert res.had_comments and res.check.ok


def test_import_zip_upstream_layout(store):
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), "figures/a/a.png": PNG})
    res = import_file(store, "whatever.zip", z)
    assert res.stem == "a" and res.check.ok, res.check.errors
    assert (store.sets_dir / "figures/a/a.png").read_bytes() == PNG


def test_import_zip_with_top_folder(store):
    z = make_zip({"wrap/a.yaml": QUESTIONS.format(stem="a"), "wrap/figures/a/a.png": PNG})
    res = import_file(store, "x.zip", z)
    assert res.stem == "a" and res.check.ok, res.check.errors


def test_import_zip_renamed_stem_moves_pictures(store):
    import_file(store, "a.yaml", b"title: T\nquestions:\n  - {id: q1, type: choice, title: Q, options: [Y, N]}\n")
    z = make_zip({"a.yaml": "# kept\n" + QUESTIONS.format(stem="a"), "figures/a/a.png": PNG})
    res = import_file(store, "a.zip", z)
    assert res.stem == "a-2" and res.check.ok, res.check.errors
    text = store.yaml_path("a-2").read_text()
    assert "figures/a-2/a.png" in text and text.startswith("# kept\n")
    assert (store.sets_dir / "figures/a-2/a.png").read_bytes() == PNG and not (store.sets_dir / "figures/a").exists()


@pytest.mark.parametrize("bad", ["../evil.png", "/abs.png", pytest.param("figures\\x.png", marks=pytest.mark.skipif(
    sys.platform == "win32", reason="zipfile on Windows turns \\ into / when writing and reading")), "figures/../../e.png"])
def test_zip_slip_refused(store, bad):
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), bad: PNG})
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", z)
    assert store.all_sets() == []
    assert list(store.root.iterdir()) == [store.root / "sets"]
    assert list(store.sets_dir.iterdir()) == []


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
    assert store.all_sets() == []


def test_export_plain_yaml(store):
    stem = store.create("Plain", "en")
    name, data = export_set(store, stem)
    assert stem == "Plain" and name == "Plain.yaml"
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
    assert sorted(zipfile.ZipFile(io.BytesIO(data)).namelist()) == [f"{stem}.yaml", f"figures/{stem}/a.png"]
    other = SetStore(tmp_path / "other")
    (tmp_path / "other" / "sets").mkdir(parents=True)
    res = import_file(other, name, data)
    assert res.stem == stem and res.check.ok, res.check.errors
    assert other.get(stem) == store.get(stem)
    assert (other.sets_dir / f"figures/{stem}/a.png").read_bytes() == PNG


def test_export_holds_exactly_the_files_the_set_uses(store):
    folder = store.sets_dir / "生物"
    folder.mkdir()
    (folder / "figures/shared").mkdir(parents=True)
    (folder / "figures/shared/s.png").write_bytes(PNG)
    (folder / "figures/T").mkdir(parents=True)
    (folder / "figures/T/unused.png").write_bytes(PNG)
    (folder / "logos").mkdir()
    (folder / "logos/l.png").write_bytes(PNG)
    (folder / "logos/other.png").write_bytes(PNG)
    (folder / "T.yaml").write_text("title: T\ntheme:\n  logo: logos/l.png\nquestions:\n"
                                   "  - {id: q1, type: choice, title: Q, image: ./figures/shared/s.png, options: [Y, N]}\n",
                                   encoding="utf-8")
    name, data = export_set(store, "生物/T")
    assert name == "T.zip"
    assert sorted(zipfile.ZipFile(io.BytesIO(data)).namelist()) == ["T.yaml", "figures/shared/s.png", "logos/l.png"]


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
    assert store.all_sets() == []
    assert list(store.root.iterdir()) == [store.root / "sets"]


@pytest.mark.parametrize("bad", ["figures/a/b:c.png", "figures/a/CON.png", "figures/a/nul", "figures/a/Aux.PNG",
                                 "figures/a/com1.png", "figures/a/LPT1.x.png", "figures/prn/a.png",
                                 "figures/a/q?.png", "figures/a/end.", "figures/a/end .png "])
def test_names_invalid_on_some_systems_refused(store, bad):
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), bad: PNG})
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", z)
    assert store.all_sets() == []


def test_write_failure_becomes_refusal(store, monkeypatch):
    from pathlib import Path

    def broken(self, data):
        raise OSError(22, "Invalid argument")
    monkeypatch.setattr(Path, "write_bytes", broken)
    z = make_zip({"a.yaml": QUESTIONS.format(stem="a"), "figures/a/a.png": PNG})
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", z)
    assert store.all_sets() == []


OLD = (b"title: T\naudience: named\nname_check: false\nquestions:\n"
       b"  - {id: q1, type: choice, title: Q, options: [A, B, C], select: many, answer: [1, 2]}\n")


def _assert_kept_as_is(store, stem, res):
    """An old-key set is imported unchanged; the check shows the core's error, which names the new key."""
    assert not res.check.ok
    assert store.yaml_path(stem).read_bytes() == OLD


def test_import_old_key_yaml(store):
    res = import_file(store, "old.yaml", OLD)
    _assert_kept_as_is(store, res.stem, res)


def test_import_old_key_zip(store):
    res = import_file(store, "x.zip", make_zip({"old.yaml": OLD}))
    _assert_kept_as_is(store, res.stem, res)


# ---- fix round 1 ---------------------------------------------------------------------------------------------

def test_picture_outside_figures_round_trips(store):
    folder = store.sets_dir / "a"
    (folder / "pics").mkdir(parents=True)
    (folder / "pics" / "a.png").write_bytes(PNG)
    (folder / "top.png").write_bytes(PNG)
    (folder / "T.yaml").write_text("title: T\nquestions:\n"
                                   "  - {id: q1, type: choice, title: Q, image: pics/a.png, options: [Y, N]}\n"
                                   "  - {id: q2, type: choice, title: Q, image: top.png, options: [Y, N]}\n",
                                   encoding="utf-8")
    assert store.check("a/T").ok
    name, data = export_set(store, "a/T")
    assert sorted(zipfile.ZipFile(io.BytesIO(data)).namelist()) == ["T.yaml", "pics/a.png", "top.png"]
    (store.sets_dir / "b").mkdir()
    res = import_file(store, name, data, "b")
    assert res.stem == "b/T" and res.check.ok, res.check.errors
    assert (store.sets_dir / "b/pics/a.png").read_bytes() == PNG
    assert (store.sets_dir / "b/top.png").read_bytes() == PNG


@pytest.mark.parametrize("bad", ["pics/notes.txt", "pics/run.sh", ".hidden/a.png", "pics/.a.png", "two.yaml"])
def test_other_entries_outside_figures_refused(store, bad):
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", make_zip({"a.yaml": QUESTIONS.format(stem="a"), bad: PNG}))
    assert store.all_sets() == []


def test_picture_outside_figures_must_be_a_picture(store):
    with pytest.raises(ImportRefused):
        import_file(store, "a.zip", make_zip({"a.yaml": QUESTIONS.format(stem="a"), "pics/a.png": b"not a picture"}))


def test_yaml_import_with_a_new_name_points_at_its_own_pictures(store):
    (store.sets_dir / "figures/a").mkdir(parents=True)
    (store.sets_dir / "figures/a/a.png").write_bytes(PNG)
    (store.sets_dir / "a.yaml").write_text(QUESTIONS.format(stem="a"), encoding="utf-8")
    assert store.check("a").ok
    text = "# note: see the picture\n" + QUESTIONS.format(stem="a")
    res = import_file(store, "a.yaml", text.encode())
    assert res.stem == "a-2"
    saved = store.yaml_path("a-2").read_text(encoding="utf-8")
    assert "image: figures/a-2/a.png" in saved and saved.startswith("# note: see the picture\n")
    assert not res.check.ok  # its own picture is missing; it does not borrow the other set's


def _gif(frames=3) -> bytes:
    """A small real GIF: animated when frames > 1."""
    import io as _io

    from PIL import Image as _Image
    imgs = [_Image.new("RGB", (8, 6), c).convert("P") for c in ("red", "blue", "green", "gold")[:frames]]
    out = _io.BytesIO()
    imgs[0].save(out, "GIF", save_all=frames > 1, append_images=imgs[1:], duration=100, loop=0)
    return out.getvalue()


def test_import_zip_with_gif_pictures(store):
    gif = _gif()
    text = ("title: T\nquestions:\n"
            "  - {id: q1, type: choice, title: Q, image: figures/a/spin.gif, options: [Y, N]}\n"
            "  - {id: q2, type: choice, title: Q, image: pics/still.gif, options: [Y, N]}\n")
    res = import_file(store, "a.zip", make_zip({"a.yaml": text, "figures/a/spin.gif": gif, "pics/still.gif": _gif(1)}))
    assert res.check.ok, res.check.errors
    assert (store.yaml_path(res.stem).parent / "figures/a/spin.gif").read_bytes() == gif


def test_fake_gif_refused(store):
    with pytest.raises(ImportRefused, match="not a PNG, JPEG or GIF picture"):
        import_file(store, "a.zip", make_zip({"a.yaml": QUESTIONS.format(stem="a"), "pics/a.gif": b"not a picture"}))
