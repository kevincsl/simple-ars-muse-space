"""Make a console release: set the version, write the changelog, commit, build the teacher zip, push,
and put the zip on a GitHub release.

    uv run --directory console python tools/release.py            # 1.0.0 -> 1.0.1 (patch)
    uv run --directory console python tools/release.py minor      # 1.0.1 -> 1.1.0
    uv run --directory console python tools/release.py major      # 1.1.0 -> 2.0.0
    uv run --directory console python tools/release.py --dry-run  # show the new changelog section, change nothing
    uv run --directory console python tools/release.py --no-ai    # plain commit list, no `claude -p` call

A development version such as 1.0.0.dev0 is released as 1.0.0, whatever the part.

The new section in console/CHANGELOG.md is built from the subjects of the commits that touch console/
since the last "Console release X.Y.Z" commit (all of them before the first release), merges and
release commits left out, oldest first, and anything written by hand under "## Unreleased".
`claude -p` (Sonnet, no tools, from an empty temp folder) turns them into a short summary grouped under
"New", "Changed" and "Fixed"; the full commit list follows it, folded in a <details> block. With
--no-ai, or if the call fails, the section is the notes, then "### Commits".

Everything except console/CHANGELOG.md and console/uv.lock (it changes after each simple-ars release, and the
release locks it again) must be committed, you must be on main, and main must have every
commit GitHub's main has. The script shows the new section and asks before it changes anything (--yes
skips the question). It then:
1. sets the version in console/pyproject.toml and console/uv.lock (`uv lock --project console`),
2. moves the "## Unreleased" notes into "## <version> (<today>)" and leaves an empty "## Unreleased",
3. commits "Console release <version>",
4. builds console/dist/simple-ars-console-<version>.zip from that commit: the start files and the quick
   starts (as HTML) at the top, the repository in app/,
5. pushes main, then runs `gh release create console-v<version>` with the zip and the section as notes.
"""

from __future__ import annotations

import argparse
import html
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[2]
UNRELEASED = "## Unreleased"
VERSION_LINE = re.compile(r'^version = "([^"]+)"$', re.M)
VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:\.dev\d+)?$")
RELEASE_SUBJECT = re.compile(r"^Console release \d+\.\d+\.\d+$")
AI_TIMEOUT = 300  # seconds; one Sonnet call over a few dozen commit subjects

# Left out of app/ in the teacher zip: not needed to run anything.
EXCLUDE = (".github", ".superpowers", "site", "variants", "tests", "console/tests", "docs/muse-space",
           "docs/superpowers", "tools/site", "CLAUDE.md")
LAUNCHERS = ("Start Simple-ARS Console.bat", "Start Simple-ARS Console.command")
QUICK_STARTS = (("quick-start.md", "Quick start.html", "en"), ("quick-start.zh-TW.md", "快速入門.html", "zh-Hant-TW"))

AI_PROMPT = """You write the changelog section for one release of the Simple-ARS Console, a program
teachers start by double-clicking. In a browser page on their own computer they make and edit question
sets, write them with AI, and run classes with simple_ars (the audience answers polls, word clouds and
quizzes on their phones). The readers are teachers who use the console, not its developers.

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
- Plain words, short sentences, American English only. Keep button and menu names exactly as written.
- Never mention prices or money amounts. Do not add anything the notes and commits don't say.
- Output only the Markdown: no version heading, no intro or closing sentence, no code fences, no
  commit hashes.

Hand-written notes:
{notes}

Commits:
{commits}
"""


def git(*args: str, root: Path = ROOT) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def fail(msg: str) -> NoReturn:
    print(f"release: {msg}", file=sys.stderr)
    sys.exit(1)


def new_version(current: str, part: str) -> str:
    """The version to release: a .devN version as it is, otherwise the next patch/minor/major."""
    m = VERSION.match(current)
    if not m:
        raise ValueError(f"not a version I can release: {current!r}")
    major, minor, patch = (int(x) for x in m.groups())
    if current.count(".") == 3:  # X.Y.Z.devN
        return f"{major}.{minor}.{patch}"
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def last_console_release(root: Path = ROOT) -> str | None:
    """The newest commit whose subject is exactly "Console release X.Y.Z"."""
    for line in git("log", "--format=%H%x09%s", "--grep=^Console release ", "-E", root=root).splitlines():
        sha, subject = line.split("\t", 1)
        if RELEASE_SUBJECT.match(subject):
            return sha
    return None


def commits_since(start: str | None, root: Path = ROOT) -> list[str]:
    """"- subject (short hash)" for each commit touching console/ after start (from the beginning if
    None), oldest first, without merges or release commits."""
    rng = f"{start}..HEAD" if start else "HEAD"
    out = git("log", "--reverse", "--no-merges", "--format=%h%x09%s", rng, "--", "console", root=root)
    lines = []
    for line in out.splitlines():
        sha, subject = line.split("\t", 1)
        if not RELEASE_SUBJECT.match(subject):
            lines.append(f"- {subject} ({sha})")
    return lines


def unpushed(root: Path = ROOT) -> list[str]:
    """Commits on main that the remote doesn't have yet (all of them if main has no upstream)."""
    try:
        return git("log", "--format=%h %s", "@{u}..HEAD", root=root).splitlines()
    except subprocess.CalledProcessError:
        return git("log", "--format=%h %s", root=root).splitlines()


def missing_from_github(git_fn: Callable[..., str] = git) -> list[str] | None:
    """Commits GitHub's main has and this main doesn't, after a fetch. None if it can't tell."""
    try:
        git_fn("fetch", "--quiet")
        return git_fn("log", "--format=%h %s", "HEAD..@{u}").splitlines()
    except subprocess.CalledProcessError:
        return None


def ai_summary(notes: str, commits: list[str], run: Callable[..., subprocess.CompletedProcess] = subprocess.run
               ) -> str | None:
    """Ask `claude -p` for a grouped, readable summary. None (with a message) on any failure."""
    prompt = AI_PROMPT.format(notes=notes or "(none)", commits="\n".join(commits) or "(none)")
    args = ["claude", "-p", "--model", "sonnet", "--tools", "", "--strict-mcp-config",
            "--no-session-persistence", "--output-format", "json"]
    print("Asking claude -p to write the changelog summary...", file=sys.stderr)
    try:
        with tempfile.TemporaryDirectory(prefix="simple-ars-console-release-", ignore_cleanup_errors=True) as cwd:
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


def build_section(version: str, day: str, notes: str, commits: list[str], summary: str | None) -> str:
    """The new version's changelog section: the AI summary with the commit list folded away, or the
    hand-written notes then "### Commits"."""
    heading = f"## {version} ({day})"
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


# ---- Markdown -> HTML for the quick starts (headings, lists, links, code, bold, paragraphs) ----

CSS = """body{font-family:system-ui,-apple-system,"Segoe UI","Microsoft JhengHei","PingFang TC",sans-serif;
max-width:46rem;margin:2rem auto;padding:0 1.2rem;line-height:1.6;color:#1d1d1f;background:#fff}
h1{font-size:1.8rem}h2{font-size:1.3rem;margin-top:2rem;border-bottom:1px solid #ddd}h3{font-size:1.1rem}
code{background:#f2f2f4;padding:.1rem .3rem;border-radius:4px;font-size:.95em}
pre{background:#f2f2f4;padding:.8rem;border-radius:6px;overflow-x:auto}pre code{padding:0}
a{color:#0b57d0}li{margin:.25rem 0}"""
LINK = re.compile(r"\[([^\]]+)\]\(((?:https?://|mailto:)[^)\s]+)\)")
BOLD = re.compile(r"\*\*(.+?)\*\*")
ITEM_UL = re.compile(r"^[-*] (.*)$")
ITEM_OL = re.compile(r"^\d+\. (.*)$")
HEADING = re.compile(r"^(#{1,4}) (.*)$")


def _inline(text: str) -> str:
    out = []
    for i, part in enumerate(text.split("`")):
        if i % 2:
            out.append(f"<code>{html.escape(part)}</code>")
        else:
            part = html.escape(part)
            part = LINK.sub(lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', part)
            out.append(BOLD.sub(r"<strong>\1</strong>", part))
    return "".join(out)


def markdown_to_html(md: str, lang: str) -> str:
    """A whole HTML page from simple Markdown. All text is escaped; only http(s)/mailto links."""
    body: list[str] = []
    title = ""
    para: list[str] = []
    list_tag: str | None = None
    code: list[str] | None = None

    def flush() -> None:
        nonlocal list_tag
        if para:
            body.append(f"<p>{_inline(' '.join(para))}</p>")
            para.clear()
        if list_tag:
            body.append(f"</{list_tag}>")
            list_tag = None

    for line in md.splitlines():
        if code is not None:
            if line.startswith("```"):
                body.append(f"<pre><code>{html.escape(''.join(code))}</code></pre>")
                code = None
            else:
                code.append(line + "\n")
            continue
        if line.startswith("```"):
            flush()
            code = []
            continue
        if not line.strip():
            flush()
            continue
        h = HEADING.match(line)
        ul, ol = ITEM_UL.match(line), ITEM_OL.match(line)
        if h:
            flush()
            level = len(h.group(1))
            title = title or h.group(2)
            body.append(f"<h{level}>{_inline(h.group(2))}</h{level}>")
        elif ul or ol:
            tag = "ul" if ul else "ol"
            if para or list_tag != tag:
                flush()
                body.append(f"<{tag}>")
                list_tag = tag
            body.append(f"<li>{_inline((ul or ol).group(1))}</li>")
        elif list_tag and line.startswith("   "):  # continuation of a list item
            body[-1] = body[-1][:-len("</li>")] + " " + _inline(line.strip()) + "</li>"
        else:
            if list_tag:
                flush()
            para.append(line.strip())
    if code is not None:
        body.append(f"<pre><code>{html.escape(''.join(code))}</code></pre>")
    flush()
    plain_title = html.escape(re.sub(r"[`*]", "", title))
    return (f'<!DOCTYPE html>\n<html lang="{lang}">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{plain_title}</title>\n'
            f"<style>\n{CSS}\n</style>\n</head>\n<body>\n" + "\n".join(body) + "\n</body>\n</html>\n")


# ---- The teacher zip ----

def _excluded(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in EXCLUDE)


def _show(commit: str, path: str, root: Path) -> bytes:
    return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root, check=True, capture_output=True).stdout


def build_zip(commit: str, version: str, out_dir: Path, root: Path = ROOT) -> Path:
    """console/dist-style teacher zip of `commit`: simple-ars-console-<version>/ with the start files
    and quick starts at the top and the repository (minus EXCLUDE) in app/. Returns the zip's path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"simple-ars-console-{version}"
    out = out_dir / f"{name}.zip"
    stamp = time.localtime(int(git("show", "-s", "--format=%ct", commit, root=root)))[:6]
    archive = subprocess.run(["git", "archive", "--format=tar", commit], cwd=root, check=True,
                             capture_output=True).stdout

    def add(z: zipfile.ZipFile, path: str, data: bytes, mode: int, when=stamp) -> None:
        info = zipfile.ZipInfo(f"{name}/{path}", date_time=when)
        info.external_attr = (0o100000 | mode) << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, data)

    with zipfile.ZipFile(out, "w") as z:
        for launcher in LAUNCHERS:
            mode = 0o755 if launcher.endswith(".command") else 0o644
            add(z, launcher, _show(commit, f"console/launchers/{launcher}", root), mode)
        for src, target, lang in QUICK_STARTS:
            md = _show(commit, f"console/docs/{src}", root).decode("utf-8")
            add(z, target, markdown_to_html(md, lang).encode("utf-8"), 0o644)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for member in tar:
                if not member.isfile() or _excluded(member.name):
                    continue
                data = tar.extractfile(member).read()
                add(z, f"app/{member.name}", data, 0o755 if member.mode & 0o111 else 0o644,
                    time.localtime(member.mtime)[:6])
    return out


def commit_release(root: Path, new: str, pyproject_text: str, changelog_text: str,
                   run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> None:
    """Write the new version and changelog, lock, and commit "Console release <new>". If any step
    fails, put the files back as they were and stop: nothing is changed."""
    pyproject_path = root / "console" / "pyproject.toml"
    changelog_path = root / "console" / "CHANGELOG.md"
    lock_path = root / "console" / "uv.lock"
    old_pyproject = pyproject_path.read_text(encoding="utf-8")
    old_changelog = changelog_path.read_text(encoding="utf-8")
    files = ["console/pyproject.toml", "console/CHANGELOG.md"] + (["console/uv.lock"] if lock_path.exists() else [])
    try:
        pyproject_path.write_text(pyproject_text, encoding="utf-8")
        changelog_path.write_text(changelog_text, encoding="utf-8")
        if lock_path.exists():
            run(["uv", "lock", "--project", "console", "--quiet"], cwd=root, check=True)
        run(["git", "add", *files], cwd=root, check=True, capture_output=True)
        run(["git", "commit", "-q", "-m", f"Console release {new}"], cwd=root, check=True, capture_output=True)
    except (subprocess.CalledProcessError, OSError) as e:
        pyproject_path.write_text(old_pyproject, encoding="utf-8")
        changelog_path.write_text(old_changelog, encoding="utf-8")
        subprocess.run(["git", "reset", "-q", "--", *files], cwd=root, capture_output=True)
        if lock_path.exists():
            subprocess.run(["git", "checkout", "--", "console/uv.lock"], cwd=root, capture_output=True)
        fail(f"the release commit could not be made ({e}); the files were put back, nothing was changed.")


def main(argv: list[str] | None = None, root: Path = ROOT, *,
         run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
         build: Callable[..., Path] = build_zip,
         check_github: Callable[..., list[str] | None] = missing_from_github,
         which: Callable[[str], str | None] = shutil.which) -> None:
    """The release. run, build, check_github and which are only swapped in tests."""
    p = argparse.ArgumentParser(description="Release the console: changelog, commit, teacher zip, push, GitHub release.")
    p.add_argument("part", nargs="?", choices=("patch", "minor", "major"), default="patch")
    p.add_argument("--since", metavar="COMMIT", help="start of the commit list (default: the last Console release commit)")
    p.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    p.add_argument("--yes", action="store_true", help="don't ask before committing and pushing")
    p.add_argument("--no-ai", action="store_true", help="plain commit list; don't ask claude -p for a summary")
    args = p.parse_args(argv)

    def g(*a: str) -> str:
        return git(*a, root=root)

    # Checks first, so a failed release changes nothing.
    branch = g("rev-parse", "--abbrev-ref", "HEAD")
    if branch != "main":
        fail(f"you are on {branch!r}; switch to main first.")
    status = subprocess.run(["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True,
                            text=True).stdout  # not stripped: each line starts with a two-letter code
    dirty = [line[3:] for line in status.splitlines() if line[3:] not in ("console/CHANGELOG.md", "console/uv.lock")]
    if dirty:
        fail("commit or stash these first (only console/CHANGELOG.md and console/uv.lock may have uncommitted edits):\n  "
             + "\n  ".join(dirty))
    missing = check_github(g)
    if missing is None:
        print("release: couldn't check GitHub (offline, or main has no upstream). If a pull request was merged "
              "there and not pulled, the push at the end will fail.", file=sys.stderr)
    elif missing:
        fail(f"GitHub has {len(missing)} commit(s) this main doesn't have (merged pull requests?):\n  "
             + "\n  ".join(missing) + "\nRun `git pull --rebase`, then try again.")
    if not args.dry_run and which("gh") is None:
        fail("the GitHub CLI `gh` is needed for the GitHub release; install it and sign in (`gh auth login`).")

    pyproject_path = root / "console" / "pyproject.toml"
    changelog_path = root / "console" / "CHANGELOG.md"
    pyproject = pyproject_path.read_text(encoding="utf-8")
    m = VERSION_LINE.search(pyproject)
    if not m:
        fail('no `version = "..."` line in console/pyproject.toml.')
    old = m.group(1)
    try:
        new = new_version(old, args.part)
    except ValueError as e:
        fail(str(e))

    start = args.since or last_console_release(root)
    if start:
        try:
            g("rev-parse", "--verify", f"{start}^{{commit}}")
        except subprocess.CalledProcessError:
            fail(f"--since {start}: no such commit.")
    commits = commits_since(start, root)

    if not changelog_path.exists():
        fail(f'console/CHANGELOG.md is missing; make one with a "{UNRELEASED}" heading.')
    changelog = changelog_path.read_text(encoding="utf-8")
    if changelog.count(UNRELEASED) != 1:
        fail(f'console/CHANGELOG.md needs exactly one "{UNRELEASED}" heading.')
    if f"## {new} " in changelog:
        fail(f"console/CHANGELOG.md already has a {new} section.")
    before, notes, rest = split_unreleased(changelog)
    if not commits and not notes:
        fail(f"no console commits since the last release and nothing under \"{UNRELEASED}\": nothing to release.")

    summary = None if args.no_ai else ai_summary(notes, commits)
    section = build_section(new, date.today().isoformat(), notes, commits, summary)
    print(f"Console release {old} -> {new}\n\n{section}\n")
    waiting = unpushed(root)
    if waiting:
        print(f"Also pushed with it ({len(waiting)} commit{'s' if len(waiting) != 1 else ''} not on GitHub yet):")
        print("  " + "\n  ".join(waiting) + "\n")
    if args.dry_run:
        print("(dry run: nothing changed)")
        return
    if not args.yes:
        try:
            answer = input(f"Commit, build the zip, push and publish console {new}? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer not in ("y", "yes"):
            print("Stopped; nothing changed.")
            return

    commit_release(root, new, VERSION_LINE.sub(f'version = "{new}"', pyproject, count=1),
                   f"{before}{UNRELEASED}\n\n{section}\n\n{rest}", run)
    print(g("log", "--oneline", "-1"))

    try:
        zip_path = build(g("rev-parse", "HEAD"), new, root / "console" / "dist", root)
    except Exception as e:  # noqa: BLE001 - any failure: say how to recover
        fail(f"the zip could not be built ({e}). The commit \"Console release {new}\" is made here but not "
             "pushed. Fix the cause, then undo the commit with `git reset --hard HEAD~1` and run the script again.")
    print(f"Built {zip_path}")

    has_upstream = subprocess.run(["git", "rev-parse", "--abbrev-ref", "@{u}"], cwd=root,
                                  capture_output=True).returncode == 0
    push = ["git", "push"] if has_upstream else ["git", "push", "-u", "origin", "main"]
    if run(push, cwd=root).returncode != 0:
        fail(f"console {new} is committed and the zip is built, but the push failed. Fix the problem "
             "(e.g. `git pull --rebase`), `git push`, then create the GitHub release by hand.")
    notes_body = section.split("\n", 1)[1].strip()
    tag = f"console-v{new}"
    gh = ["gh", "release", "create", tag, str(zip_path), "--target", "main",
          "--title", f"Simple-ARS Console {new}", "--notes", notes_body]
    if run(gh, cwd=root).returncode != 0:
        fail(f"pushed, but `gh release create {tag}` failed. Run it again by hand with {zip_path}.")
    print(f"Released console {new}: GitHub release {tag} with {zip_path.name}.")


if __name__ == "__main__":
    main()
