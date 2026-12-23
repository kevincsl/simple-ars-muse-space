"""Make a PowerPoint add-in release: set the version, write the changelog, commit, tag and push.

    uv run --directory powerpoint python tools/release.py            # 1.0.0 -> 1.0.1 (patch)
    uv run --directory powerpoint python tools/release.py minor      # 1.0.1 -> 1.1.0
    uv run --directory powerpoint python tools/release.py major      # 1.1.0 -> 2.0.0
    uv run --directory powerpoint python tools/release.py --dry-run  # show the new changelog section, change nothing
    uv run --directory powerpoint python tools/release.py --yes      # don't ask before committing and pushing

The version is set in powerpoint/pyproject.toml, powerpoint/site/addin/index.html (<meta name="version">) and the
add-in's own entry in powerpoint/uv.lock. The <Version> in powerpoint/site/manifest.xml is not touched: it is
a deck format version. PowerPoint writes it into every box in a deck and refuses a box with another number, so it is
changed by hand, and only when a new add-in cannot work with the boxes in older decks (decisions.md P7).

The new section in powerpoint/CHANGELOG.md is whatever is written by hand under "## Unreleased", followed by the
subjects of the commits that touch powerpoint/ since the last "PowerPoint add-in release X.Y.Z" commit (all of
them before the first release), merges and release commits left out, oldest first. No AI call.

Everything except powerpoint/CHANGELOG.md must be committed, you must be on main, and origin/main must have no
commit this main lacks. The script shows the section and asks first. It then commits
"PowerPoint add-in release X.Y.Z", tags it powerpoint-vX.Y.Z, and pushes main and the tag. Pushing main sends
every commit that is not on GitHub yet (core and console commits included, not only add-in ones); the preview
lists them first, before the question. The add-in itself is published by the Pages workflow when main is pushed.
It refuses to run when the Unreleased section and the commit
list are both empty.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[2]
UNRELEASED = "## Unreleased"
VERSION_LINE = re.compile(r'^version = "([^"]+)"$', re.M)
VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
RELEASE_SUBJECT = re.compile(r"^PowerPoint add-in release \d+\.\d+\.\d+$")
META_VERSION = re.compile(r'<meta name="version" content="[^"]*">')
LOCK_VERSION = re.compile(r'(name = "simple-ars-powerpoint"\nversion = )"[^"]*"')
FILES = ("powerpoint/pyproject.toml", "powerpoint/site/addin/index.html", "powerpoint/uv.lock",
         "powerpoint/CHANGELOG.md")


def make_git(root: Path) -> Callable[..., str]:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
    return git


def fail(msg: str) -> NoReturn:
    print(f"release: {msg}", file=sys.stderr)
    sys.exit(1)


def bump(version: str, part: str) -> str:
    m = VERSION.match(version)
    if not m:
        raise ValueError(f"not a version I can release: {version!r}")
    major, minor, patch = (int(x) for x in m.groups())
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def set_version(root: Path, new: str) -> None:
    """Write the new version into the places that carry it (uv.lock too, so `uv run` does not change it later)."""
    pp = root / "powerpoint"
    for rel, pattern, repl in (
        ("pyproject.toml", VERSION_LINE, f'version = "{new}"'),
        ("site/addin/index.html", META_VERSION, f'<meta name="version" content="{new}">'),
        ("uv.lock", LOCK_VERSION, None),
    ):
        path = pp / rel
        text = path.read_text(encoding="utf-8")
        out, n = pattern.subn(lambda m, r=repl: r if r is not None else f'{m.group(1)}"{new}"', text, count=1)
        if n != 1:
            raise ValueError(f"no version found in powerpoint/{rel}")
        path.write_text(out, encoding="utf-8")


def split_unreleased(text: str) -> tuple[str, str, str]:
    """(text before "## Unreleased", the notes under it, the rest from the next "## " heading on)."""
    i = text.index(UNRELEASED)
    start = i + len(UNRELEASED)
    nxt = text.find("\n## ", start)
    end = nxt + 1 if nxt != -1 else len(text)
    return text[:i], text[start:end].strip(), text[end:]


def changelog_section(new: str, subjects: list[str], notes: str = "", day: str | None = None) -> str:
    """"## X.Y.Z (date)", the hand-written notes, then one bullet per commit subject."""
    parts = [f"## {new} ({day or date.today().isoformat()})"]
    if notes:
        parts.append(notes)
    if subjects:
        parts.append("\n".join(f"- {s}" for s in subjects))
    return "\n\n".join(parts)


def update_changelog(text: str, new: str, subjects: list[str], day: str | None = None) -> str:
    """The changelog with the Unreleased notes moved into the new section and an empty Unreleased left."""
    before, notes, rest = split_unreleased(text)
    section = changelog_section(new, subjects, notes, day)
    return f"{before}{UNRELEASED}\n\n{section}\n\n{rest}".rstrip() + "\n"


def commit_subjects(git_fn: Callable[..., str]) -> list[str]:
    """Subjects of the commits touching powerpoint/ since the last release commit, oldest first."""
    last = None
    for line in git_fn("log", "--format=%H%x09%s", "--grep=^PowerPoint add-in release ", "-E").splitlines():
        sha, _, subject = line.partition("\t")
        if RELEASE_SUBJECT.match(subject):
            last = sha
            break
    rng = f"{last}..HEAD" if last else "HEAD"
    out = git_fn("log", "--reverse", "--no-merges", "--format=%h%x09%s", rng, "--", "powerpoint")
    subjects = []
    for line in out.splitlines():
        _, _, subject = line.partition("\t")
        if subject and not RELEASE_SUBJECT.match(subject):
            subjects.append(subject)
    return subjects


def main(argv: list[str] | None = None, root: Path = ROOT, *, git_fn: Callable[..., str] | None = None,
         input_fn: Callable[[str], str] = input) -> None:
    """The release. git_fn and input_fn are only swapped in tests."""
    p = argparse.ArgumentParser(description="Release the PowerPoint add-in: version, changelog, commit, tag, push.")
    p.add_argument("part", nargs="?", choices=("patch", "minor", "major"), default="patch")
    p.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    p.add_argument("--yes", action="store_true", help="don't ask before committing and pushing")
    args = p.parse_args(argv)
    g = git_fn or make_git(root)

    # Checks first, so a failed release changes nothing.
    branch = g("rev-parse", "--abbrev-ref", "HEAD")
    if branch != "main":
        fail(f"you are on {branch!r}; switch to main first.")
    dirty = []
    for line in g("status", "--porcelain").splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and parts[1] != "powerpoint/CHANGELOG.md":
            dirty.append(parts[1])
    if dirty:
        fail("commit or stash these first (only powerpoint/CHANGELOG.md may have uncommitted edits):\n  "
             + "\n  ".join(dirty))
    try:
        g("fetch", "origin")
        missing = g("log", "--format=%h %s", "HEAD..origin/main").splitlines()
    except subprocess.CalledProcessError:
        fail("couldn't check GitHub (offline?). Try again when you are online.")
    if missing:
        fail(f"GitHub has {len(missing)} commit(s) this main doesn't have (merged pull requests?):\n  "
             + "\n  ".join(missing) + "\nRun `git pull --rebase`, then try again.")

    pyproject = root / "powerpoint" / "pyproject.toml"
    m = VERSION_LINE.search(pyproject.read_text(encoding="utf-8"))
    if not m:
        fail('no `version = "..."` line in powerpoint/pyproject.toml.')
    old = m.group(1)
    try:
        new = bump(old, args.part)
    except ValueError as e:
        fail(str(e))
    changelog_path = root / "powerpoint" / "CHANGELOG.md"
    if not changelog_path.exists():
        fail(f'powerpoint/CHANGELOG.md is missing; make one with a "{UNRELEASED}" heading.')
    changelog = changelog_path.read_text(encoding="utf-8")
    if changelog.count(UNRELEASED) != 1:
        fail(f'powerpoint/CHANGELOG.md needs exactly one "{UNRELEASED}" heading.')
    if f"## {new} " in changelog:
        fail(f"powerpoint/CHANGELOG.md already has a {new} section.")
    subjects = commit_subjects(g)
    _, notes, _ = split_unreleased(changelog)
    if not subjects and not notes:
        fail(f'no commits touching powerpoint/ since the last release and nothing under "{UNRELEASED}": '
             "nothing to release.")

    tag = f"powerpoint-v{new}"
    if g("tag", "-l", tag).strip():
        fail(f"the tag {tag} already exists.")
    try:
        waiting = g("log", "--format=%h %s", "origin/main..HEAD").splitlines()
    except subprocess.CalledProcessError:
        waiting = []
    print(f"PowerPoint add-in release {old} -> {new}\n\n{changelog_section(new, subjects, notes)}\n")
    if waiting:
        print(f"Also pushed with it ({len(waiting)} commit{'s' if len(waiting) != 1 else ''} not on GitHub yet):")
        print("  " + "\n  ".join(waiting) + "\n")
    if args.dry_run:
        print("(dry run: nothing changed)")
        return
    if not args.yes:
        try:
            answer = input_fn(f"Commit, tag and push PowerPoint add-in {new}? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer not in ("y", "yes"):
            print("Stopped; nothing changed.")
            return

    set_version(root, new)
    changelog_path.write_text(update_changelog(changelog, new, subjects), encoding="utf-8")
    try:
        g("add", *FILES)
        g("commit", "-m", f"PowerPoint add-in release {new}")
        g("tag", tag)
    except subprocess.CalledProcessError as e:
        fail(f"git failed ({e}); nothing was pushed. The version files and CHANGELOG.md are changed here, and a "
             f"release commit or the tag {tag} may exist. To undo: `git tag -d {tag}` if it is yours, "
             f"`git reset --hard HEAD~1` if the commit \"PowerPoint add-in release {new}\" was made, otherwise "
             "`git restore --staged powerpoint` (or `git reset -q`) and then `git checkout -- powerpoint`, then run the script again.")
    try:
        g("push", "origin", "main")
        g("push", "origin", tag)
    except subprocess.CalledProcessError:
        fail(f"{new} is committed and tagged here, but the push failed. Fix the problem "
             f"(e.g. `git pull --rebase`), then `git push origin main` and `git push origin {tag}`.")
    print(f"Released PowerPoint add-in {new}: tag {tag} pushed; the Pages workflow publishes it.")


if __name__ == "__main__":
    main()
