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
    "sample-math-ee.yaml",
    "sample-math-ee.zh-TW.yaml",
)
LOGOS = ("sample-party.svg", "sample-party.zh-TW.svg")
FIGURES = sorted(f.relative_to(ROOT / "questions").as_posix()
                 for d in ("sample-pictures", "sample-math-ee")
                 for f in (ROOT / "questions" / "figures" / d).glob("*.png"))


def test_pack_contents(tmp_path):
    out = tmp_path / "nested" / "x.zip"
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(out)],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(out) as z:
        names = set(z.namelist())
        assert names == (
            {"make-ars-questions/SKILL.md", "make-ars-questions/rules.md"}
            | {f"make-ars-questions/examples/{n}" for n in SAMPLES}
            | {f"make-ars-questions/examples/logos/{n}" for n in LOGOS}
            | {f"make-ars-questions/examples/{f}" for f in FIGURES}
        )
        for n in SAMPLES:
            assert z.read(f"make-ars-questions/examples/{n}") == (ROOT / "questions" / n).read_bytes()
        for n in ("SKILL.md", "rules.md"):
            src = ROOT / ".claude" / "skills" / "make-ars-questions" / n
            assert z.read(f"make-ars-questions/{n}") == src.read_bytes()


def test_zip_contains_sample_logos(tmp_path):
    out = tmp_path / "x.zip"
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(out)],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(out) as z:
        for n in LOGOS:
            assert z.read(f"make-ars-questions/examples/logos/{n}") == (ROOT / "questions" / "logos" / n).read_bytes()


def test_default_output_is_ignored_path():
    assert "site/downloads/" in (ROOT / ".gitignore").read_text()


def test_zip_keeps_picture_sample_paths(tmp_path):
    """Unzipped, the picture samples in examples/ find their pictures at the same relative paths."""
    out = tmp_path / "x.zip"
    r = subprocess.run([sys.executable, str(SCRIPT), "--out", str(out)],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert FIGURES
    with zipfile.ZipFile(out) as z:
        z.extractall(tmp_path / "x")
    examples = tmp_path / "x" / "make-ars-questions" / "examples"
    for n in ("sample-pictures.yaml", "sample-pictures.zh-TW.yaml", "sample-math-ee.yaml", "sample-math-ee.zh-TW.yaml"):
        text = (examples / n).read_text(encoding="utf-8")
        paths = re.findall(r"figures/[\w-]+/[\w.-]+\.png", text)
        assert paths, n
        for path in paths:
            assert (examples / path).is_file(), path
