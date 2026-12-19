"""Make a release: bump the version, write the changelog from git history, commit and push.

    uv run python tools/release.py            # 0.2.0 -> 0.2.1 (patch)
    uv run python tools/release.py minor      # 0.2.1 -> 0.3.0
    uv run python tools/release.py major      # 0.3.0 -> 1.0.0
    uv run python tools/release.py --dry-run  # show the new changelog section, change nothing
    uv run python tools/release.py --no-ai    # plain commit list, no `claude -p` call

The new version's section in CHANGELOG.md is built from the subjects of the commits since the last
"Release X.Y.Z" commit (merges and release commits left out), oldest first, and anything written by
hand under "## Unreleased". `claude -p` (Sonnet, no tools, from an empty temp folder) turns them into
a short summary grouped under "New", "Changed" and "Fixed"; the full commit list follows it, folded in
a <details> block. With --no-ai, or if the call fails, the section is the notes, then "### Commits".
If there is no release commit yet, say where to start: --since <commit>.

Everything except CHANGELOG.md must be committed, you must be on main, and main must have every commit
GitHub's main has (pull requests merged there need a `git pull --rebase` first). The script shows the new
section and asks before it commits and pushes (--yes skips the question).

It then:
1. sets the new version in pyproject.toml (and uv.lock, via `uv lock`),
2. renames "## Unreleased" to "## <version> — <today>", adds the commit list, and puts an empty
   "## Unreleased" above it,
3. commits "Release <version>",
4. pushes main as its last step: the release commit and every earlier commit not yet on GitHub,
   then checks that nothing is left unpushed.
"""

from __future__ import annotations

import argparse
import re
import json
import subprocess
import sys
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"
CHANGELOG = ROOT / "CHANGELOG.md"
UNRELEASED = "## Unreleased"
VERSION_RE = re.compile(r'^version = "(\d+)\.(\d+)\.(\d+)"$', re.M)
RELEASE_SUBJECT = re.compile(r"^Release \d+\.\d+\.\d+$")
AI_TIMEOUT = 300  # seconds; one Sonnet call over a few dozen commit subjects
AI_PROMPT = """You write the changelog section for one release of simple_ars, a small self-hosted
audience response system: a presenter runs it on a laptop, and the audience answers polls, word
clouds, party games and quizzes on their phones. The readers are people who run simple_ars (presenters,
event hosts), not its developers.

Below are the hand-written release notes (if any) and the subject lines of every commit in this
release, oldest first, each with its short hash in parentheses.

Write the section body:
- Group the changes under these headings, in this order, leaving out any that would be empty:
  "### New", "### Changed", "### Fixed".
- One bullet per change a reader would notice. Merge commits that are steps of the same feature into
  one bullet. Leave out commits that only touch plans, specs, tests, internal docs or tidy-ups, unless
  they change what a reader sees or does.
- The hand-written notes are the author's own words about the main features: keep their meaning and
  key wording, and fold matching commits into them instead of repeating them.
- Plain words, short sentences, American English only. Keep question-file keys, commands and button
  names exactly as written, in backticks for keys and commands.
- Never mention prices or money amounts. Do not add anything the notes and commits don't say.
- Output only the Markdown: no version heading, no intro or closing sentence, no code fences, no
  commit hashes.

Hand-written notes:
{notes}

Commits:
{commits}
"""


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def fail(msg: str) -> NoReturn:
    print(f"release: {msg}", file=sys.stderr)
    sys.exit(1)


def bump(version: tuple[int, int, int], part: str) -> str:
    major, minor, patch = version
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def last_release_commit() -> str | None:
    """The newest commit whose subject is exactly "Release X.Y.Z"."""
    for line in git("log", "--format=%H%x09%s", "--grep=^Release ", "-E").splitlines():
        sha, subject = line.split("\t", 1)
        if RELEASE_SUBJECT.match(subject):
            return sha
    return None


def commits_since(start: str) -> list[str]:
    """ "subject (short hash)" for each commit after start, oldest first, without merges or releases."""
    out = git("log", "--reverse", "--no-merges", "--format=%h%x09%s", f"{start}..HEAD",
              "--", ".", ":(exclude)console", ":(exclude)powerpoint")  # these have their own releases and changelogs
    lines = []
    for line in out.splitlines():
        sha, subject = line.split("\t", 1)
        if not RELEASE_SUBJECT.match(subject):
            lines.append(f"- {subject} ({sha})")
    return lines


def unpushed() -> list[str]:
    """Commits on main that the remote doesn't have yet (all of them if main has no upstream)."""
    try:
        return git("log", "--format=%h %s", "@{u}..HEAD").splitlines()
    except subprocess.CalledProcessError:
        return git("log", "--format=%h %s").splitlines()


def missing_from_github(git_fn: Callable[..., str] = git) -> list[str] | None:
    """Commits GitHub's main has and this main doesn't (usually merged pull requests), after a fetch.
    None if it can't tell: offline, or main has no upstream."""
    try:
        git_fn("fetch", "--quiet")
        return git_fn("log", "--format=%h %s", "HEAD..@{u}").splitlines()
    except subprocess.CalledProcessError:
        return None


def ai_summary(notes: str, commits: list[str], run: Callable[..., subprocess.CompletedProcess] = subprocess.run
               ) -> str | None:
    """Ask `claude -p` for a grouped, readable summary of the release. None (with a message) on any
    failure, so the caller falls back to the plain list."""
    prompt = AI_PROMPT.format(notes=notes or "(none)", commits="\n".join(commits) or "(none)")
    args = ["claude", "-p", "--model", "sonnet", "--tools", "", "--strict-mcp-config",
            "--no-session-persistence", "--output-format", "json"]
    print("Asking claude -p to write the changelog summary...", file=sys.stderr)
    try:
        with tempfile.TemporaryDirectory(prefix="simple-ars-release-", ignore_cleanup_errors=True) as cwd:
            proc = run(args, input=prompt, cwd=cwd, capture_output=True, text=True, timeout=AI_TIMEOUT)
        data = json.loads(proc.stdout) if proc.returncode == 0 else None
        text = data.get("result") if isinstance(data, dict) and not data.get("is_error") else None
        problem = None if isinstance(text, str) and text.strip() else f"exit {proc.returncode}: {proc.stderr.strip()[:300]}"
    except FileNotFoundError:
        problem = "the claude CLI was not found"
    except subprocess.TimeoutExpired:
        problem = f"no answer within {AI_TIMEOUT} s"
    except ValueError:
        problem = "the output was not JSON"
    if problem:
        print(f"release: claude -p failed ({problem}); using the plain commit list instead.", file=sys.stderr)
        return None
    lines = text.strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:-1] if lines[-1].startswith("```") else lines[1:]
    while lines and (lines[0].startswith("## ") or not lines[0].strip()):
        lines = lines[1:]  # a version heading the model added anyway
    return "\n".join(lines).strip() or None


def build_section(heading: str, notes: str, commits: list[str], summary: str | None) -> str:
    """The new version's changelog section. With an AI summary: the summary, then the commit list
    folded away. Without: the hand-written notes, then "### Commits"."""
    if summary:
        parts = [heading, summary]
        if commits:
            parts.append(f"<details>\n<summary>All commits ({len(commits)})</summary>\n\n" + "\n".join(commits)
                         + "\n\n</details>")
        return "\n\n".join(parts)
    parts = [heading]
    if notes:
        parts.append(notes)
    if commits:
        parts.append("### Commits\n\n" + "\n".join(commits))
    return "\n\n".join(parts)


def split_unreleased(text: str) -> tuple[str, str, str]:
    """(text before "## Unreleased", the notes under it, the rest from the next "## " heading on)."""
    i = text.index(UNRELEASED)
    start = i + len(UNRELEASED)
    nxt = text.find("\n## ", start)
    end = nxt + 1 if nxt != -1 else len(text)
    return text[:i], text[start:end].strip(), text[end:]


def main() -> None:
    p = argparse.ArgumentParser(description="Bump the version, write the changelog from git history, commit and push.")
    p.add_argument("part", nargs="?", choices=("patch", "minor", "major"), default="patch")
    p.add_argument("--since", metavar="COMMIT", help="start of the commit list (default: the last Release commit)")
    p.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    p.add_argument("--yes", action="store_true", help="don't ask before committing and pushing")
    p.add_argument("--no-ai", action="store_true", help="plain commit list; don't ask claude -p for a summary")
    args = p.parse_args()

    # Checks first, so a failed release changes nothing.
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if branch != "main":
        fail(f"you are on {branch!r}; switch to main first.")
    dirty = [line[3:] for line in git("status", "--porcelain").splitlines() if line[3:] != "CHANGELOG.md"]
    if dirty:
        fail("commit or stash these first (only CHANGELOG.md may have uncommitted edits):\n  " + "\n  ".join(dirty))
    missing = missing_from_github()
    if missing is None:
        print("release: couldn't check GitHub (offline, or main has no upstream). If a pull request was merged "
              "there and not pulled, the push at the end will fail.", file=sys.stderr)
    elif missing:
        fail(f"GitHub has {len(missing)} commit(s) this main doesn't have (merged pull requests?):\n  "
             + "\n  ".join(missing) + "\nRun `git pull --rebase`, then try again.")

    pyproject = PYPROJECT.read_text(encoding="utf-8")
    m = VERSION_RE.search(pyproject)
    if not m:
        fail('no `version = "X.Y.Z"` line in pyproject.toml.')
    major, minor, patch = (int(x) for x in m.groups())
    old = f"{major}.{minor}.{patch}"
    new = bump((major, minor, patch), args.part)

    start = args.since or last_release_commit()
    if start is None:
        fail("no \"Release X.Y.Z\" commit yet, so I don't know where this release starts. "
             "Give the last commit of the previous version: --since <commit>.")
    try:
        git("rev-parse", "--verify", f"{start}^{{commit}}")
    except subprocess.CalledProcessError:
        fail(f"--since {start}: no such commit.")
    commits = commits_since(start)

    changelog = CHANGELOG.read_text(encoding="utf-8")
    if changelog.count(UNRELEASED) != 1:
        fail(f'CHANGELOG.md needs exactly one "{UNRELEASED}" heading.')
    if f"## {new} " in changelog:
        fail(f"CHANGELOG.md already has a {new} section.")
    before, notes, rest = split_unreleased(changelog)
    if not commits and not notes:
        fail(f"no commits since {start[:7]} and nothing under \"{UNRELEASED}\": nothing to release.")

    heading = f"## {new} — {date.today().isoformat()}"
    summary = None if args.no_ai else ai_summary(notes, commits)
    section = build_section(heading, notes, commits, summary)
    print(f"Release {old} -> {new}\n\n{section}\n")
    waiting = unpushed()
    if waiting:
        print(f"Also pushed with it ({len(waiting)} commit{'s' if len(waiting) != 1 else ''} not on GitHub yet):")
        print("  " + "\n  ".join(waiting) + "\n")
    if args.dry_run:
        print("(dry run: nothing changed)")
        return
    if not args.yes:
        try:
            answer = input(f"Commit and push {new}? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer not in ("y", "yes"):
            print("Stopped; nothing changed.")
            return

    PYPROJECT.write_text(VERSION_RE.sub(f'version = "{new}"', pyproject, count=1), encoding="utf-8")
    CHANGELOG.write_text(f"{before}{UNRELEASED}\n\n{section}\n\n{rest}", encoding="utf-8")
    files = ["pyproject.toml", "CHANGELOG.md"]
    if (ROOT / "uv.lock").exists():
        subprocess.run(["uv", "lock", "--quiet"], cwd=ROOT, check=True)
        files.append("uv.lock")

    git("add", *files)
    git("commit", "-m", f"Release {new}")
    print(git("log", "--oneline", "-1"))
    # Last step: push main, which sends every commit the remote doesn't have yet, not only the release.
    has_upstream = subprocess.run(["git", "rev-parse", "--abbrev-ref", "@{u}"], cwd=ROOT,
                                  capture_output=True).returncode == 0
    push = ["git", "push"] if has_upstream else ["git", "push", "-u", "origin", "main"]
    if subprocess.run(push, cwd=ROOT).returncode != 0:
        fail(f"{new} is committed here but the push failed. Fix the problem (e.g. `git pull --rebase`), then `git push`.")
    left = unpushed()
    if left:
        fail(f"pushed, but {len(left)} commit(s) are still not on the remote: `git status` to check.")
    print(f"Released {new}. Everything on main is pushed.")
    print("Don't forget: the console may need a patch release to be used with the latest core:\n"
          "  uv run --directory console python tools/release.py patch")


if __name__ == "__main__":
    main()
