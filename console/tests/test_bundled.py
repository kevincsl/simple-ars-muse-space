"""The sample sets and question-writing rules the console's wheel carries (pyproject.toml force-include),
and the lookups that use them when the core is not a source checkout (pip install ./ ./console)."""

import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

import simple_ars
from simple_ars_console import aiq, paths, samples
from simple_ars_console.sets import picture_values

CONSOLE = Path(__file__).resolve().parents[1]
ROOT = CONSOLE.parent
PREFIX = "simple_ars_console/bundled/"


def _force_include() -> dict[str, str]:
    data = tomllib.loads((CONSOLE / "pyproject.toml").read_text(encoding="utf-8"))
    return data["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]


def _tracked(*patterns: str) -> set[str]:
    out = subprocess.run(["git", "ls-files", "--", *patterns], cwd=ROOT, check=True,
                         capture_output=True, text=True).stdout
    return set(out.split())


def _bundled_sources() -> dict[str, str]:
    """{repo path: path inside the wheel} for every force-included source, relative to the repo root."""
    out = {}
    for src, dest in _force_include().items():
        rel = (CONSOLE / src).resolve().relative_to(ROOT).as_posix()
        out[rel] = dest
    return out


def test_force_include_lists_exactly_the_tracked_samples():
    """Every git-tracked sample question file is in the wheel, and nothing else from questions/ is listed one
    by one (the folder also holds the author's own, git-ignored files)."""
    listed = {p for p in _bundled_sources() if p.startswith("questions/") and p.endswith(".yaml")}
    assert listed == _tracked("questions/sample*.yaml")


def test_force_include_takes_the_figure_folders_whole():
    """The two sample figure folders are listed as folders, so a new picture in them is carried without
    editing the list, and every tracked file in questions/figures/ is in one of them."""
    sources = _bundled_sources()
    folders = {"questions/figures/sample-pictures", "questions/figures/sample-math-ee"}
    assert folders <= set(sources)
    assert all((ROOT / f).is_dir() for f in folders)
    for path in _tracked("questions/figures"):
        assert any(path.startswith(f + "/") for f in folders), path


def test_force_include_keeps_the_questions_layout():
    """Inside the wheel the files keep their place under questions/, so the samples' picture paths work."""
    for src, dest in _bundled_sources().items():
        if src.startswith("questions/"):
            assert dest == PREFIX + src
    assert _bundled_sources()[".claude/skills/make-ars-questions/rules.md"] == PREFIX + "rules.md"


def test_every_sample_picture_and_logo_is_carried():
    sources = _bundled_sources()
    for sample in sorted(_tracked("questions/sample*.yaml")):
        data = yaml.safe_load((ROOT / sample).read_text(encoding="utf-8"))
        for where, value in picture_values(data):
            if not isinstance(value, str):
                continue
            path = "questions/" + value
            assert any(path == s or path.startswith(s + "/") for s in sources), f"{sample} {where}: {value}"
            assert path in _tracked(path), f"{sample} {where}: {value} is not tracked by git"


def test_never_the_whole_questions_folder():
    assert not any(src in ("questions", "questions/figures", "questions/logos") for src in _bundled_sources())


# ---- lookups -----------------------------------------------------------------------------------------

@pytest.fixture
def installed(tmp_path, monkeypatch):
    """A core that is not a source checkout, and a console with a bundled folder."""
    core = tmp_path / "site-packages/simple_ars/__init__.py"
    core.parent.mkdir(parents=True)
    core.write_text("")
    monkeypatch.setattr(simple_ars, "__file__", str(core))
    bundled = tmp_path / "site-packages/simple_ars_console/bundled"
    monkeypatch.setattr(paths, "BUNDLED", bundled)
    return bundled


def test_default_dir_uses_the_bundled_samples(installed):
    (installed / "questions").mkdir(parents=True)
    (installed / "questions/sample.yaml").write_text("title: x\n")
    assert samples.default_dir() == installed / "questions"


def test_default_dir_none_without_any_samples(installed):
    assert samples.default_dir() is None


def test_default_dir_prefers_the_source_checkout(tmp_path, monkeypatch):
    checkout = tmp_path / "repo"
    (checkout / "src/simple_ars").mkdir(parents=True)
    (checkout / "src/simple_ars/__init__.py").write_text("")
    (checkout / "questions").mkdir()
    (checkout / "questions/sample.yaml").write_text("title: x\n")
    monkeypatch.setattr(simple_ars, "__file__", str(checkout / "src/simple_ars/__init__.py"))
    bundled = tmp_path / "bundled"
    (bundled / "questions").mkdir(parents=True)
    (bundled / "questions/sample.yaml").write_text("title: y\n")
    monkeypatch.setattr(paths, "BUNDLED", bundled)
    assert samples.default_dir() == checkout / "questions"


def test_rules_path_uses_the_bundled_rules(installed):
    assert aiq.rules_path() == installed / "rules.md"


def test_rules_path_prefers_the_source_checkout():
    path = aiq.rules_path()
    assert path == ROOT / ".claude/skills/make-ars-questions/rules.md" and path.is_file()
