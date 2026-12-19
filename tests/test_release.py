"""tools/release.py: the changelog section, with and without the AI summary."""

import importlib.util
import json
import subprocess
from pathlib import Path

spec = importlib.util.spec_from_file_location("release", Path(__file__).resolve().parents[1] / "tools" / "release.py")
assert spec is not None and spec.loader is not None
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

COMMITS = ["- Phones count down (abc1234)", "- Plan for the countdown (def5678)"]


def fake_run(result=None, returncode=0, is_error=False, raises=None):
    calls = []

    def run(args, **kw):
        calls.append((args, kw))
        if raises:
            raise raises
        out = json.dumps({"type": "result", "is_error": is_error, "result": result}) if result is not None else "oops"
        return subprocess.CompletedProcess(args, returncode, stdout=out, stderr="")
    return run, calls


def test_section_with_ai_summary_folds_the_commit_list():
    s = release.build_section("## 1.2.0 — 2026-12-09", "", COMMITS, "### New\n\n- Countdowns on every screen.")
    assert s.startswith("## 1.2.0 — 2026-12-09\n\n### New\n\n- Countdowns on every screen.")
    assert "<details>\n<summary>All commits (2)</summary>\n\n- Phones count down (abc1234)" in s
    assert s.rstrip().endswith("</details>")
    assert "### Commits" not in s


def test_section_without_ai_is_notes_then_commit_list():
    s = release.build_section("## 1.2.0 — 2026-12-09", "- Big note", COMMITS, None)
    assert s == "## 1.2.0 — 2026-12-09\n\n- Big note\n\n### Commits\n\n" + "\n".join(COMMITS)


def test_ai_summary_prompt_and_flags():
    run, calls = fake_run(result="### New\n\n- Countdowns.\n")
    assert release.ai_summary("- Big note", COMMITS, run=run) == "### New\n\n- Countdowns."
    args, kw = calls[0]
    assert args[:2] == ["claude", "-p"] and args[args.index("--tools") + 1] == ""
    assert "--no-session-persistence" in args and args[args.index("--output-format") + 1] == "json"
    assert args[args.index("--model") + 1] == "sonnet"
    prompt = kw["input"]
    assert "- Big note" in prompt and "- Phones count down (abc1234)" in prompt
    assert "American English" in prompt and "money" in prompt
    assert kw["cwd"] != str(release.ROOT)  # an empty temp folder, not the repo


def test_ai_summary_strips_a_stray_heading_and_fences():
    run, _ = fake_run(result="```markdown\n## 1.2.0\n\n### New\n\n- A.\n```")
    assert release.ai_summary("", COMMITS, run=run) == "### New\n\n- A."


def test_ai_summary_failures_give_none(capsys):
    for run in (fake_run(returncode=1)[0], fake_run(result="x", is_error=True)[0], fake_run(result="  ")[0],
                fake_run(raises=FileNotFoundError())[0], fake_run(raises=subprocess.TimeoutExpired("claude", 1))[0]):
        assert release.ai_summary("", COMMITS, run=run) is None
    assert "plain commit list" in capsys.readouterr().err


def fake_git(log_out="", fail_on=None):
    calls = []

    def git_fn(*args):
        calls.append(args)
        if fail_on and args[0] == fail_on:
            raise subprocess.CalledProcessError(1, ["git", *args])
        return log_out if args[0] == "log" else ""
    return git_fn, calls


def test_missing_from_github_fetches_then_lists_what_main_lacks():
    git_fn, calls = fake_git("abc1234 Muse version: countdown\ndef5678 Fix typo")
    assert release.missing_from_github(git_fn) == ["abc1234 Muse version: countdown", "def5678 Fix typo"]
    assert calls[0] == ("fetch", "--quiet") and calls[1][-1] == "HEAD..@{u}"


def test_missing_from_github_up_to_date_is_empty():
    assert release.missing_from_github(fake_git("")[0]) == []


def test_missing_from_github_offline_or_no_upstream_is_none():
    assert release.missing_from_github(fake_git(fail_on="fetch")[0]) is None
    assert release.missing_from_github(fake_git(fail_on="log")[0]) is None


def test_commit_list_skips_console_and_powerpoint_only_commits(tmp_path, monkeypatch):
    def run(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    def commit(subject, *paths):
        for p in paths:
            f = tmp_path / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(subject)
            run("add", p)
        run("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-m", subject)

    run("init", "-q")
    commit("Start", "README.md")
    run("tag", "start")
    commit("Console only", "console/x")
    commit("Core only", "src/y")
    commit("Both", "console/z", "src/w")
    commit("PowerPoint only", "powerpoint/x")
    commit("Both again", "powerpoint/z", "src/v")
    monkeypatch.setattr(release, "ROOT", tmp_path)
    subjects = [line.split(" (")[0] for line in release.commits_since("start")]
    assert subjects == ["- Core only", "- Both", "- Both again"]
