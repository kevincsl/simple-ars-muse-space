"""console/tools/release.py: versions, the console-only commit list, the teacher zip and a dry run.
Nothing here pushes or creates a GitHub release."""
import importlib.util
import json
import stat
import subprocess
import zipfile
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "release.py"
spec = importlib.util.spec_from_file_location("console_release", TOOL)
assert spec is not None and spec.loader is not None
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, path: str, subject: str) -> None:
    f = repo / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f.read_text() + "x\n" if f.exists() else "x\n")
    sh(repo, "git", "add", path)
    sh(repo, "git", "commit", "-q", "-m", subject)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    sh(r, "git", "init", "-q", "-b", "main")
    sh(r, "git", "config", "user.email", "t@example.org")
    sh(r, "git", "config", "user.name", "T")
    sh(r, "git", "config", "commit.gpgsign", "false")
    return r


def test_dev_version_releases_as_is():
    for part in ("patch", "minor", "major"):
        assert release.new_version("1.0.0.dev0", part) == "1.0.0"
    assert release.new_version("2.3.0.dev4", "major") == "2.3.0"


def test_bump_parts():
    assert release.new_version("1.0.0", "patch") == "1.0.1"
    assert release.new_version("1.0.3", "minor") == "1.1.0"
    assert release.new_version("1.4.3", "major") == "2.0.0"
    with pytest.raises(ValueError):
        release.new_version("1.0", "patch")


def test_commit_list_console_only(repo):
    commit(repo, "README.md", "Core start")
    commit(repo, "console/a.py", "Console: first page")
    commit(repo, "console/pyproject.toml", "Console release 1.0.0")
    commit(repo, "src/x.py", "Core: phones count down")
    commit(repo, "console/b.py", "Console: settings page")
    commit(repo, "console/c.py", "Console release notes are not a release")
    start = release.last_console_release(root=repo)
    assert start == sh(repo, "git", "rev-parse", "HEAD~3")
    lines = release.commits_since(start, root=repo)
    assert [line.rsplit(" (", 1)[0] for line in lines] == [
        "- Console: settings page", "- Console release notes are not a release"]
    # no release commit yet: every console commit
    assert [line.rsplit(" (", 1)[0] for line in release.commits_since(None, root=repo)] == [
        "- Console: first page", "- Console: settings page", "- Console release notes are not a release"]


def test_section_heading_notes_and_folded_commits():
    commits = ["- Console: settings page (abc1234)"]
    s = release.build_section("1.0.0", "2026-12-14", "- First release.", commits, "### New\n\n- A console.")
    assert s.startswith("## 1.0.0 (2026-12-14)\n\n### New\n\n- A console.")
    assert "<summary>All commits (1)</summary>" in s
    s = release.build_section("1.0.0", "2026-12-14", "- First release.", commits, None)
    assert s == "## 1.0.0 (2026-12-14)\n\n- First release.\n\n### Commits\n\n- Console: settings page (abc1234)"


def test_ai_summary_uses_claude_p_from_a_temp_folder():
    calls = []

    def run(args, **kw):
        calls.append((args, kw))
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps({"result": "## 1.0.0\n\n### New\n\n- A."}), stderr="")
    assert release.ai_summary("", ["- Console: x (abc)"], run=run) == "### New\n\n- A."
    args, kw = calls[0]
    assert args[:2] == ["claude", "-p"] and args[args.index("--tools") + 1] == ""
    assert "teachers" in kw["input"] and "- Console: x (abc)" in kw["input"]
    assert kw["cwd"] != str(release.ROOT)

    def broken(args, **kw):
        raise FileNotFoundError
    assert release.ai_summary("", [], run=broken) is None


def test_markdown_to_html_escapes_and_converts():
    md = ("# Quick start\n\nOpen **the** `<app>` folder & see [the page](https://example.org/a?b=1&c=2).\n\n"
          "- one\n- two\n\n1. first\n2. second\n\n```\nuv run <x>\n```\n")
    html = release.markdown_to_html(md, "en")
    assert html.startswith("<!DOCTYPE html>") and '<html lang="en">' in html and '<meta charset="utf-8">' in html
    assert "<title>Quick start</title>" in html and "<h1>Quick start</h1>" in html
    assert "<code>&lt;app&gt;</code>" in html and "&amp; see" in html and "<strong>the</strong>" in html
    assert '<a href="https://example.org/a?b=1&amp;c=2">the page</a>' in html
    assert "<ul>\n<li>one</li>\n<li>two</li>\n</ul>" in html
    assert "<ol>\n<li>first</li>\n<li>second</li>\n</ol>" in html
    assert "<pre><code>uv run &lt;x&gt;\n</code></pre>" in html
    assert "<script" not in html and "http" not in html.split("<body>")[0].replace("http-equiv", "")


def test_zip_layout(tmp_path):
    head = release.git("rev-parse", "HEAD")
    path = release.build_zip(head, "9.9.9", tmp_path)
    assert path == tmp_path / "simple-ars-console-9.9.9-windows.zip"
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        top = "simple-ars-console/"  # no version: the folder keeps its name across updates
        assert all(n.startswith(top) for n in names)
        firsts = {n[len(top):].split("/")[0] for n in names}
        assert firsts == {"Start Simple-ARS Console.bat",
                          "Quick start.html", "快速入門.html", "app"}
        assert top + "app/console/pyproject.toml" in names and top + "app/pyproject.toml" in names
        assert top + "app/console/src/simple_ars_console/__main__.py" in names
        for gone in ("tests/", "console/tests/", ".github/", "site/", "variants/", "docs/muse-space/",
                     "docs/superpowers/", "tools/site/", "CLAUDE.md"):
            assert not any(n.startswith(top + "app/" + gone) for n in names), gone
        # read at run time by the console's AI question writing
        assert top + "app/.claude/skills/make-ars-questions/rules.md" in names
        assert b"\r\n" in z.read(top + "Start Simple-ARS Console.bat")
        zh = z.read(top + "快速入門.html").decode("utf-8")
        assert '<html lang="zh-Hant-TW">' in zh


SIGNING = release.macapp.Signing("Developer ID Application: Test (X)", "careactive-notary")


def ok_check():
    return SIGNING


def fake_mac(*a, **kw):
    return Path("/fake/simple-ars-console-1.0.0-mac.zip")


@pytest.fixture
def no_quick_start_files(monkeypatch):
    """The throwaway repos have no console/docs; main() only passes the pages on to build_mac."""
    monkeypatch.setattr(release, "quick_start_pages", lambda commit, root: [])


MAC = {"mac_check": ok_check, "build_mac": fake_mac}


def test_dry_run_changes_nothing(repo, capsys):
    (repo / "console").mkdir()
    (repo / "console" / "pyproject.toml").write_text('[project]\nname = "c"\nversion = "1.0.0.dev0"\n')
    (repo / "console" / "CHANGELOG.md").write_text("# Changelog\n\n## Unreleased\n\n- First release.\n")
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "-q", "-m", "Console: start")
    before = sh(repo, "git", "rev-parse", "HEAD")
    release.main(["--dry-run", "--no-ai"], root=repo, **MAC)
    out = capsys.readouterr().out
    assert "Console release 1.0.0.dev0 -> 1.0.0" in out and "- First release." in out and "- Console: start (" in out
    assert "dry run" in out
    assert sh(repo, "git", "rev-parse", "HEAD") == before and sh(repo, "git", "status", "--porcelain") == ""


def test_refuses_off_main_or_dirty(repo, capsys):
    commit(repo, "console/a.py", "Console: a")
    (repo / "console" / "a.py").write_text("changed\n")
    with pytest.raises(SystemExit):
        release.main(["--dry-run", "--no-ai"], root=repo, **MAC)
    assert "console/a.py" in capsys.readouterr().err
    sh(repo, "git", "stash", "-q")
    sh(repo, "git", "checkout", "-q", "-b", "other")
    with pytest.raises(SystemExit):
        release.main(["--dry-run", "--no-ai"], root=repo, **MAC)
    assert "switch to main" in capsys.readouterr().err


def test_changed_lock_is_not_in_the_way(repo, capsys):
    # After a simple-ars release the console's lock names the new core version; the release locks it again.
    (repo / "console").mkdir()
    (repo / "console" / "pyproject.toml").write_text('[project]\nname = "c"\nversion = "1.0.0.dev0"\n')
    (repo / "console" / "CHANGELOG.md").write_text("# Changelog\n\n## Unreleased\n\n- First release.\n")
    (repo / "console" / "uv.lock").write_text("simple-ars 1.7.1\n")
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "-q", "-m", "Console: start")
    (repo / "console" / "uv.lock").write_text("simple-ars 1.7.2\n")
    release.main(["--dry-run", "--no-ai"], root=repo, **MAC)
    assert "Console release 1.0.0.dev0 -> 1.0.0" in capsys.readouterr().out


def test_refuses_when_github_has_more():
    def git_fn(*args):
        return "abc1234 Merged pull request" if args[0] == "log" else ""
    assert release.missing_from_github(git_fn) == ["abc1234 Merged pull request"]


def ready_repo(repo: Path, with_lock: bool = True) -> str:
    (repo / "console").mkdir()
    (repo / "console" / "pyproject.toml").write_text('[project]\nname = "c"\nversion = "1.0.0.dev0"\n')
    (repo / "console" / "CHANGELOG.md").write_text("# Changelog\n\n## Unreleased\n\n- First release.\n")
    if with_lock:
        (repo / "console" / "uv.lock").write_text("lock v1\n")
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "-q", "-m", "Console: start")
    return sh(repo, "git", "rev-parse", "HEAD")


def guarded_run(fail_on: str | None = None):
    """subprocess.run that fails on the command containing fail_on, and never pushes or calls gh."""
    calls = []

    def run(args, **kw):
        calls.append(args)
        assert args[0] != "gh" and "push" not in args, args
        if fail_on and fail_on in args:
            if fail_on == "lock":  # uv lock changes the file before it fails
                (Path(kw["cwd"]) / "console" / "uv.lock").write_text("half written\n")
            raise subprocess.CalledProcessError(1, args)
        return subprocess.run(args, **kw)
    return run, calls


@pytest.mark.parametrize("step", ["lock", "commit"])
def test_failed_lock_or_commit_puts_everything_back(repo, capsys, step):
    head = ready_repo(repo)
    run, _ = guarded_run(step)
    with pytest.raises(SystemExit):
        release.main(["--yes", "--no-ai"], root=repo, run=run, which=lambda _: "/usr/bin/gh", **MAC)
    assert "nothing was changed" in capsys.readouterr().err
    assert sh(repo, "git", "rev-parse", "HEAD") == head
    assert sh(repo, "git", "status", "--porcelain") == ""


def test_failed_zip_says_how_to_recover(repo, capsys):
    ready_repo(repo, with_lock=False)
    run, calls = guarded_run()

    def build(*a, **kw):
        raise OSError("disk full")
    with pytest.raises(SystemExit):
        release.main(["--yes", "--no-ai"], root=repo, run=run, build=build, which=lambda _: "/usr/bin/gh", **MAC)
    err = capsys.readouterr().err
    assert "disk full" in err and "not pushed" in err and "git reset --hard HEAD~1" in err
    assert sh(repo, "git", "log", "-1", "--format=%s") == "Console release 1.0.0"
    assert not any("push" in c or c[0] == "gh" for c in calls)


def test_main_refuses_when_github_has_more(repo, capsys):
    head = ready_repo(repo)
    with pytest.raises(SystemExit):
        release.main(["--dry-run", "--no-ai"], root=repo, **MAC, check_github=lambda g: ["abc1234 Merged pull request"])
    assert "git pull --rebase" in capsys.readouterr().err
    assert sh(repo, "git", "rev-parse", "HEAD") == head


def test_dry_run_shows_signing(repo, capsys):
    ready_repo(repo)
    release.main(["--dry-run", "--no-ai"], root=repo, **MAC)
    out = capsys.readouterr().out
    assert "Mac app: signing as Developer ID Application: Test (X), notary profile careactive-notary" in out


def test_mac_check_failure_changes_nothing(repo, capsys):
    head = ready_repo(repo)

    def bad():
        raise release.macapp.MacError("no Developer ID")
    with pytest.raises(SystemExit):
        release.main(["--yes", "--no-ai"], root=repo, mac_check=bad, build_mac=fake_mac,
                     which=lambda _: "/usr/bin/gh")
    assert "no Developer ID" in capsys.readouterr().err
    assert sh(repo, "git", "rev-parse", "HEAD") == head and sh(repo, "git", "status", "--porcelain") == ""


def test_failed_mac_build_does_not_push(repo, no_quick_start_files, capsys):
    ready_repo(repo, with_lock=False)
    run, calls = guarded_run()

    def bad_mac(*a, **kw):
        raise release.macapp.MacError("Invalid")
    with pytest.raises(SystemExit):
        release.main(["--yes", "--no-ai"], root=repo, run=run, build=lambda *a, **kw: Path("w.zip"),
                     mac_check=ok_check, build_mac=bad_mac, which=lambda _: "/usr/bin/gh")
    err = capsys.readouterr().err
    assert "Mac app: " in err and "Invalid" in err and "not pushed" in err and "git reset --hard HEAD~1" in err
    assert not any("push" in c or c[0] == "gh" for c in calls)


def test_release_uploads_both_zips(repo, no_quick_start_files):
    ready_repo(repo, with_lock=False)
    calls = []

    def run(args, **kw):
        calls.append(args)
        if args[0] == "gh" or "push" in args:
            return subprocess.CompletedProcess(args, 0)
        return subprocess.run(args, **kw)
    win, mac = Path("/o/simple-ars-console-1.0.0-windows.zip"), Path("/o/simple-ars-console-1.0.0-mac.zip")
    release.main(["--yes", "--no-ai"], root=repo, run=run, build=lambda *a, **kw: win, mac_check=ok_check,
                 build_mac=lambda *a, **kw: mac, which=lambda _: "/usr/bin/gh")
    gh = next(c for c in calls if c[0] == "gh")
    assert str(win) in gh and str(mac) in gh
    notes = gh[gh.index("--notes") + 1]
    assert notes.startswith("Download `simple-ars-console-1.0.0-mac.zip` on a Mac and "
                            "`simple-ars-console-1.0.0-windows.zip` on Windows.")
    assert any("push" in c for c in calls)


def test_build_only_commits_nothing(repo, no_quick_start_files, capsys):
    head = ready_repo(repo)
    seen = []
    run, calls = guarded_run()

    def b(name):
        def f(commit, version, *a, **kw):
            seen.append((name, commit, version))
            return Path(f"/o/{name}.zip")
        return f
    release.main(["--build-only"], root=repo, run=run, build=b("win"), mac_check=ok_check, build_mac=b("mac"),
                 which=lambda _: None)
    assert seen == [("win", head, "1.0.0.dev0"), ("mac", head, "1.0.0.dev0")]
    out = capsys.readouterr().out
    assert str(Path("/o/win.zip")) in out and str(Path("/o/mac.zip")) in out
    assert sh(repo, "git", "rev-parse", "HEAD") == head
    assert not any(c[0] == "gh" or "push" in c or "commit" in c for c in calls)


def test_ctrl_c_during_the_mac_build_says_how_to_recover(repo, capsys, no_quick_start_files):
    ready_repo(repo, with_lock=False)
    run, calls = guarded_run()

    def interrupted(*a, **kw):
        raise KeyboardInterrupt
    with pytest.raises(SystemExit):
        release.main(["--yes", "--no-ai"], root=repo, run=run, build=lambda *a, **kw: Path("w.zip"),
                     mac_check=ok_check, build_mac=interrupted, which=lambda _: "/usr/bin/gh")
    err = capsys.readouterr().err
    assert "Mac app: " in err and "Ctrl-C" in err and "not pushed" in err and "git reset --hard HEAD~1" in err
    assert not any("push" in c or c[0] == "gh" for c in calls)


def core_repo(repo: Path) -> None:
    """A console released with core 1.8.1, then core 1.8.2 released with no console commits after it."""
    (repo / "pyproject.toml").write_text('[project]\nname = "simple-ars"\nversion = "1.8.1"\n')
    (repo / "console").mkdir()
    (repo / "console" / "pyproject.toml").write_text('[project]\nname = "c"\nversion = "1.3.0"\n')
    (repo / "console" / "CHANGELOG.md").write_text("# Changelog\n\n## Unreleased\n\n## 1.3.0 (2026-12-15)\n")
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "-q", "-m", "Console release 1.3.0")
    commit(repo, "src/x.py", "Phones count down")
    (repo / "pyproject.toml").write_text('[project]\nname = "simple-ars"\nversion = "1.8.2"\n')
    sh(repo, "git", "commit", "-q", "-am", "Release 1.8.2")


def test_core_line():
    assert release.core_line("1.8.1", "1.8.2") == "Comes with simple-ars core 1.8.2 (the previous console release had 1.8.1)."
    assert release.core_line("1.8.2", "1.8.2") is None
    assert release.core_line(None, "1.8.2") is None  # first console release: nothing to compare with
    s = release.build_section("1.3.1", "2026-12-16", "", [], None, release.core_line("1.8.1", "1.8.2"))
    assert s == "## 1.3.1 (2026-12-16)\n\nComes with simple-ars core 1.8.2 (the previous console release had 1.8.1)."


def test_a_newer_core_alone_is_a_release(repo, capsys):
    core_repo(repo)
    release.main(["--dry-run"], root=repo, **MAC)  # nothing for the AI to sum up: no claude -p call
    out = capsys.readouterr().out
    assert "Console release 1.3.0 -> 1.3.1" in out
    assert "Comes with simple-ars core 1.8.2 (the previous console release had 1.8.1)." in out


def test_same_core_and_no_console_commits_is_nothing_to_release(repo, capsys):
    core_repo(repo)
    commit(repo, "console/a.py", "Console: settings page")
    commit(repo, "console/pyproject.toml", "Console release 1.3.1")
    with pytest.raises(SystemExit):
        release.main(["--dry-run", "--no-ai"], root=repo, **MAC)
    assert "same simple-ars core (1.8.2): nothing to release" in capsys.readouterr().err


def test_same_core_is_said_but_not_in_the_changelog(repo, capsys):
    core_repo(repo)
    commit(repo, "console/pyproject.toml", "Console release 1.3.1")
    commit(repo, "console/a.py", "Console: settings page")
    release.main(["--dry-run", "--no-ai"], root=repo, **MAC)
    out = capsys.readouterr().out
    assert "Comes with" not in out and "simple-ars core: 1.8.2, the same as in the last console release." in out


def test_page_version_file_matches_the_console():
    import json as _json

    from simple_ars_console import app as app_module
    root = Path(__file__).resolve().parents[2]
    text = (root / "console" / release.VERSION_FILE).read_text(encoding="utf-8")
    version = release.VERSION_LINE.search((root / "console" / "pyproject.toml").read_text(encoding="utf-8")).group(1)
    assert _json.loads(text) == {"console": version, "api_version": app_module.API_VERSION}
    assert text == release.version_json(version, root)
