"""tools/release.py: version bump, the places that carry the version, the changelog and the checks.
Git is a fake here: nothing is committed, tagged or pushed."""
import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("powerpoint_release", HERE / "tools" / "release.py")
assert spec is not None and spec.loader is not None
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class FakeGit:
    """Answers git calls from a table keyed by the first arguments; records every call."""

    def __init__(self, branch="main", status="", behind="", log="", fail_fetch=False,
                 tags="", waiting="", last_release="", fail_on=None):
        self.tags, self.waiting, self.last_release, self.fail_on = tags, waiting, last_release, fail_on
        self.calls: list[tuple[str, ...]] = []
        self.branch, self.status, self.behind, self.log, self.fail_fetch = branch, status, behind, log, fail_fetch

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        if self.fail_on and args[0] == self.fail_on:
            raise subprocess.CalledProcessError(1, "git")
        if args[:2] == ("rev-parse", "--abbrev-ref"):
            return self.branch
        if args[0] == "status":
            return self.status
        if args[0] == "fetch":
            if self.fail_fetch:
                raise subprocess.CalledProcessError(1, "git")
            return ""
        if args[0] == "log" and "HEAD..origin/main" in args:
            return self.behind
        if args[0] == "tag" and args[1] == "-l":
            return self.tags
        if args[0] == "log" and "origin/main..HEAD" in args:
            return self.waiting
        if args[0] == "log" and "--grep" in " ".join(args):
            return self.last_release
        if args[0] == "log":
            return self.log
        return ""

    def changing(self) -> list[tuple[str, ...]]:
        return [c for c in self.calls if c[0] in ("add", "commit", "push") or (c[0] == "tag" and c[1] != "-l")]


@pytest.fixture
def tree(tmp_path):
    """A copy of the add-in at version 1.0.0 with a note under Unreleased, whatever the live version is."""
    root = tmp_path / "repo"
    shutil.copytree(HERE, root / "powerpoint",
                    ignore=shutil.ignore_patterns("__pycache__", ".venv", "node_modules", "docs"))
    release.set_version(root, "1.0.0")
    (root / "powerpoint" / "CHANGELOG.md").write_text("# Changelog\n\n## Unreleased\n\n- First version.\n",
                                                      encoding="utf-8")
    return root


def test_bump():
    assert release.bump("1.0.0", "patch") == "1.0.1"
    assert release.bump("1.0.3", "minor") == "1.1.0"
    assert release.bump("1.4.3", "major") == "2.0.0"
    with pytest.raises(ValueError):
        release.bump("1.0", "patch")


def test_set_version_updates_every_place(tree):
    release.set_version(tree, "1.2.3")
    pp = tree / "powerpoint"
    assert 'version = "1.2.3"' in (pp / "pyproject.toml").read_text(encoding="utf-8")
    assert "<Version>1.0.0.0</Version>" in (pp / "site" / "manifest.xml").read_text(encoding="utf-8")  # a release leaves the deck format version alone (P7)
    assert '<meta name="version" content="1.2.3">' in (pp / "site" / "addin" / "index.html").read_text(encoding="utf-8")
    assert 'name = "simple-ars-powerpoint"\nversion = "1.2.3"' in (pp / "uv.lock").read_text(encoding="utf-8")


def test_changelog_section_moves_unreleased():
    text = "# Changelog\n\n## Unreleased\n\n- First version.\n\n## 1.0.0 (2026-01-01)\n\n- Old.\n"
    out = release.update_changelog(text, "1.0.1", ["Fix the slide", "Add a thing"], "2026-12-20")
    assert out.startswith("# Changelog\n\n## Unreleased\n\n## 1.0.1 (2026-12-20)\n")
    assert out.index("- First version.") < out.index("- Fix the slide") < out.index("- Add a thing")
    assert out.index("## 1.0.1") < out.index("## 1.0.0") and "- Old." in out
    assert out.count("## Unreleased") == 1
    assert release.changelog_section("1.0.1", ["A"], "", "2026-12-20") == "## 1.0.1 (2026-12-20)\n\n- A"


def test_refuses_off_main(tree):
    g = FakeGit(branch="feature")
    with pytest.raises(SystemExit):
        release.main(["--yes"], root=tree, git_fn=g)
    assert g.changing() == []


def test_refuses_dirty_tree(tree):
    g = FakeGit(status=" M powerpoint/site/addin/index.html")
    with pytest.raises(SystemExit):
        release.main(["--yes"], root=tree, git_fn=g)
    assert g.changing() == []


def test_changelog_edits_alone_are_allowed(tree):
    g = FakeGit(status=" M powerpoint/CHANGELOG.md", log="abc Something")
    release.main(["--dry-run"], root=tree, git_fn=g)


def test_refuses_when_github_is_ahead(tree):
    g = FakeGit(behind="abc1234 Merged pull request")
    with pytest.raises(SystemExit):
        release.main(["--yes"], root=tree, git_fn=g)
    assert ("fetch", "origin") in g.calls and g.changing() == []


def test_refuses_when_nothing_to_release(tree):
    (tree / "powerpoint" / "CHANGELOG.md").write_text("# Changelog\n\n## Unreleased\n\n## 1.0.0 (2026-01-01)\n\n- Old.\n")
    g = FakeGit()
    with pytest.raises(SystemExit):
        release.main(["--yes"], root=tree, git_fn=g)
    assert g.changing() == []


def test_dry_run_changes_nothing(tree):
    before = (tree / "powerpoint" / "pyproject.toml").read_text(encoding="utf-8")
    g = FakeGit(log="abc1234\tFirst slide")
    release.main(["--dry-run"], root=tree, git_fn=g)
    assert g.changing() == []
    assert (tree / "powerpoint" / "pyproject.toml").read_text(encoding="utf-8") == before


def test_declined_prompt_changes_nothing(tree):
    g = FakeGit(log="abc1234\tFirst slide")
    release.main([], root=tree, git_fn=g, input_fn=lambda _: "n")
    assert g.changing() == []


def test_release_commits_tags_and_pushes(tree):
    g = FakeGit(log="abc1234\tFirst slide")
    release.main(["minor", "--yes"], root=tree, git_fn=g)
    ch = g.changing()
    assert ("commit", "-m", "PowerPoint add-in release 1.1.0") in [c[:3] for c in ch]
    assert ("tag", "powerpoint-v1.1.0") in ch
    assert ("push", "origin", "main") in ch and ("push", "origin", "powerpoint-v1.1.0") in ch
    assert ch.index(("push", "origin", "main")) > ch.index(("tag", "powerpoint-v1.1.0"))
    assert all(a != "-a" and a != "." for c in ch if c[0] == "add" for a in c)
    text = (tree / "powerpoint" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.1.0 (" in text and "First slide" in text


def test_preview_lists_other_commits_pushed(tree, capsys):
    g = FakeGit(log="abc1234\tFirst slide", waiting="d00d111 Core: something\ne11e222 Console: other")
    release.main(["--dry-run"], root=tree, git_fn=g)
    out = capsys.readouterr().out
    assert "2 commits not on GitHub yet" in out and "d00d111 Core: something" in out


def test_refuses_existing_tag(tree):
    g = FakeGit(log="abc1234\tFirst slide", tags="powerpoint-v1.0.1")
    with pytest.raises(SystemExit):
        release.main(["--yes"], root=tree, git_fn=g)
    assert g.changing() == []


def test_failed_commit_says_how_to_undo(tree, capsys):
    g = FakeGit(log="abc1234\tFirst slide", fail_on="commit")
    with pytest.raises(SystemExit):
        release.main(["--yes"], root=tree, git_fn=g)
    err = capsys.readouterr().err
    assert "To undo" in err and "powerpoint-v1.0.1" in err and "reset --hard" in err
    assert not any(c[0] == "push" for c in g.calls)


def test_first_release_uses_whole_history(tree):
    g = FakeGit(log="abc1234\tFirst slide")
    release.commit_subjects(g)
    assert ("log", "--reverse", "--no-merges", "--format=%h%x09%s", "HEAD", "--", "powerpoint") in g.calls


def test_range_starts_at_last_release(tree):
    g = FakeGit(log="abc1234\tFirst slide", last_release="deadbeef\tPowerPoint add-in release 1.0.0")
    release.commit_subjects(g)
    assert ("log", "--reverse", "--no-merges", "--format=%h%x09%s", "deadbeef..HEAD", "--", "powerpoint") in g.calls
