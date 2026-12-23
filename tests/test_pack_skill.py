import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "pack_skill.py"
SAMPLES = (
    "sample.yaml",
    "sample.zh-TW.yaml",
    "sample-party.yaml",
    "sample-party.zh-TW.yaml",
    "sample-quiz.yaml",
    "sample-quiz.zh-TW.yaml",
    "sample-pop-culture.yaml",
    "sample-pop-culture.zh-TW.yaml",
    "sample-math.yaml",
    "sample-math.zh-TW.yaml",
    "sample-pictures.yaml",
    "sample-pictures.zh-TW.yaml",
    "sample-classroom.yaml",
    "sample-classroom.zh-TW.yaml",
)
LOGOS = ("sample-party.svg", "sample-party.zh-TW.svg")


def _side_outs(tmp_path):
    """Keep test runs out of site/downloads/: the other outputs go to tmp_path too."""
    return ["--slides-out", str(tmp_path / "side-slides.zip"), "--powerpoint-out", str(tmp_path / "side-ppt.zip"),
            "--sample-out", str(tmp_path / "side-deck.html")]


FIGURES = sorted(f for f in (ROOT / "questions" / "figures" / "sample-pictures").iterdir() if f.suffix in (".png", ".jpg", ".gif"))


def test_pack_contents(tmp_path):
    out = tmp_path / "nested" / "x.zip"
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(out), *_side_outs(tmp_path)],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        assert names == (
            {"make-ars-questions/SKILL.md", "make-ars-questions/rules.md"}
            | {f"make-ars-questions/examples/{n}" for n in SAMPLES}
            | {f"make-ars-questions/examples/logos/{n}" for n in LOGOS}
            | {f"make-ars-questions/examples/figures/sample-pictures/{f.name}" for f in FIGURES}
        )
        for n in SAMPLES:
            assert z.read(f"make-ars-questions/examples/{n}") == (ROOT / "questions" / n).read_bytes()
        for n in ("SKILL.md", "rules.md"):
            src = ROOT / ".claude" / "skills" / "make-ars-questions" / n
            assert z.read(f"make-ars-questions/{n}") == src.read_bytes()


def test_zip_contains_sample_logos(tmp_path):
    out = tmp_path / "x.zip"
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(out), *_side_outs(tmp_path)],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(out) as z:
        for n in LOGOS:
            assert z.read(f"make-ars-questions/examples/logos/{n}") == (ROOT / "questions" / "logos" / n).read_bytes()


def test_default_output_is_ignored_path():
    assert "site/downloads/" in (ROOT / ".gitignore").read_text()


def test_zip_keeps_picture_sample_paths(tmp_path):
    """Unzipped, examples/sample-pictures.yaml finds its pictures at the same relative paths."""
    out = tmp_path / "x.zip"
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(out), *_side_outs(tmp_path)],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert FIGURES
    with zipfile.ZipFile(out) as z:
        z.extractall(tmp_path / "x")
    examples = tmp_path / "x" / "make-ars-questions" / "examples"
    for n in ("sample-pictures.yaml", "sample-pictures.zh-TW.yaml"):
        text = (examples / n).read_text(encoding="utf-8")
        for path in re.findall(r"figures/sample-pictures/[\w.-]+\.(?:png|jpg|gif)", text):
            assert (examples / path).is_file(), path


def test_pack_slides_skill(tmp_path):
    out = tmp_path / "s" / "slides.zip"
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(tmp_path / "q.zip"), "--slides-out", str(out),
                        "--powerpoint-out", str(tmp_path / "p.zip"), "--sample-out", str(tmp_path / "deck.html")],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    slides_dir = ROOT / ".claude" / "skills" / "make-ars-in-html-slides"
    git = subprocess.run(["git", "ls-files", "--", str(slides_dir)], capture_output=True, text=True, cwd=ROOT)
    if git.returncode == 0 and git.stdout.strip():
        tracked = [ROOT / n for n in git.stdout.split()]
    else:  # a copy without git (the console's separation test): the packer walks the folder
        tracked = [f for f in slides_dir.rglob("*") if f.is_file() and f.suffix != ".pyc"
                   and not any(p == "__pycache__" or p.startswith(".") for p in f.relative_to(slides_dir).parts)]
    expected = {"make-ars-in-html-slides/" + f.relative_to(slides_dir).as_posix() for f in tracked}
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        assert names == expected
        for n in ("SKILL.md", "reference.md", "deckmap.py", "build_deck.py", "ars-layer.js", "ars-layer.css",
                  "player.js", "player.css", "examples/simple-ars-sample-deck.html"):
            assert f"make-ars-in-html-slides/{n}" in names
        assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)
        for n in names:
            assert z.read(n) == (ROOT / ".claude" / "skills" / n).read_bytes()


def test_copies_sample_deck(tmp_path):
    """The sample deck is also served on its own, so the website can link to it."""
    out = tmp_path / "d" / "deck.html"
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(tmp_path / "q.zip"),
                        "--slides-out", str(tmp_path / "s.zip"), "--powerpoint-out", str(tmp_path / "p.zip"),
                        "--sample-out", str(out)],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    src = ROOT / ".claude" / "skills" / "make-ars-in-html-slides" / "examples" / "simple-ars-sample-deck.html"
    assert out.read_bytes() == src.read_bytes()


def test_pack_powerpoint_skill(tmp_path):
    """Exactly the skill's four files, so nothing else in the folder is published."""
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(tmp_path / "q.zip"), *_side_outs(tmp_path)],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(tmp_path / "side-ppt.zip") as z:
        assert set(z.namelist()) == {f"make-ars-in-powerpoint/{n}"
                                     for n in ("SKILL.md", "reference.md", "add_boxes.py", "box.png")}
        for n in z.namelist():
            assert z.read(n) == (ROOT / ".claude" / "skills" / n).read_bytes()
