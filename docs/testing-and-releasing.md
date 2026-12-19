# Testing and releasing

For people changing simple_ars. To use it, see [user-manual.md](user-manual.md).

## 1. Tests

Setup once: `uv sync` (installs pytest and httpx with the app).

### Unit and API tests

```bash
uv run pytest                                   # all tests, a few seconds
uv run pytest tests/test_state.py::test_name    # one test
```

No network needed. AI calls use a fake runner; the tunnel tests use a fake `cloudflared`.

### simple-ars embed check

```bash
uv run --with playwright python tools/embed_check.py
```

Runs the app and a second page on another port that holds two frames of `/present?q=<id>`, in a headless browser. It passes when the key is typed once for both frames, a reload of a frame during a vote does not stop it, moving to the other frame's question stops the vote, and clicks inside a frame work, and `?q=_title` goes to the title page (stopping an open vote first). Exits with an error if any check fails.

### Phone page recovery check

```bash
uv run --with playwright python tools/phone_recovery_check.py
```

Runs the app on `127.0.0.1:8797` (no tunnel, no AI) and opens the phone page in a headless browser. It fakes a Cloudflare 429, a request that stalls past the 10-second timeout, a vote whose response is lost, and failing polls. It passes when every answer still arrives without anyone tapping again, and nothing is counted twice. Takes about a minute; exits with an error if any check fails.

First time only, install the browser: `uv run --with playwright playwright install chromium`.

Run it after any change to `src/simple_ars/static/audience.js`.

### Load test

Not written yet (milestone M5): 100 simulated phones through the public URL, pass = 0 errors and p95 under 500 ms. Until then, nobody has measured the real ceiling.

### By hand, before a talk

- Start with `--no-tunnel` and vote from your own phone on the same Wi-Fi.
- Start with the Quick Tunnel and vote from your phone on mobile data.
- Press Ctrl-C mid-vote, run `uv run simple-ars-report runs/<folder>`, and check the votes are in the results.
- The full pre-talk checklist is in [user-manual.md §8](user-manual.md#8-before-every-talk).

### Running tests from Claude Code

Claude Code's Bash sandbox blocks `cloudflared` from reaching `api.trycloudflare.com`, and real `claude -p` calls need network too. Run tunnel and live-AI tests with the sandbox disabled. The unit tests and the phone recovery check work inside it.

### Website screenshots

```bash
uv run --with playwright python tools/site/screens.py
```

Takes the screenshots in `site/img/<en|zh-TW>/` from the real app, using `tools/site/demo.*.yaml`. It calls `claude -p`, so it needs network. Re-run it after UI changes. The website deploys by itself on every push to `main` (`.github/workflows/pages.yml`); it is not tied to releases.

## 2. Changelog

[CHANGELOG.md](../CHANGELOG.md) is for people running simple_ars. The release script writes each version's section from git history and your notes:

- **The input**: the subject line of every commit since the last `Release X.Y.Z` commit, oldest first, with its short hash (merges and release commits left out), and the **hand-written notes** under `## Unreleased`, if any. Use the notes for what a list of commits doesn't say well: the main new features, or something people must do differently.
- **The summary**: `claude -p` (Sonnet, no tools, run from an empty temp folder) turns them into short bullets under `### New`, `### Changed` and `### Fixed`. It merges commits that are steps of one feature, keeps the meaning of your notes, and leaves out plan, spec, test and tidy-up commits. The full commit list follows, folded in an "All commits (N)" `<details>` block. One call takes about a minute and needs network (run it outside Claude Code's sandbox).
- **Without AI**: with `--no-ai`, or when the `claude` call fails (the script says so), the section is the notes, then a plain `### Commits` list.

Read the summary before answering y: the AI can merge or word things wrongly. To change it, answer N, edit the notes under `## Unreleased` (or use `--no-ai`), and run the script again.

Because commit subjects end up in the changelog, write them so people running simple_ars understand them: "Phone page recovers by itself from temporary failures", not "fix submit() 429 handling".

## 3. Releasing

Versions are `MAJOR.MINOR.PATCH`, kept in `pyproject.toml`:

- **patch** (0.2.0 → 0.2.1): fixes only.
- **minor** (0.2.1 → 0.3.0): something new, or a change in behavior.
- **major**: not before 1.0.

Steps:

1. Optional: write notes under `## Unreleased` in `CHANGELOG.md`.
2. `uv run pytest` (and the phone recovery check if the phone page changed).
3. `uv run python tools/release.py minor --dry-run` to see the new version and its changelog section.
4. `uv run python tools/release.py minor` (or `patch` / `major`). It shows the section again and asks `Commit and push? [y/N]`; `--yes` skips the question.

The script stops, changing nothing, unless:

- you are on `main`,
- only `CHANGELOG.md` has uncommitted edits,
- your `main` has every commit GitHub's `main` has. After merging a pull request on GitHub, run `git pull --rebase` first. The script fetches to check; if it can't (offline), it only warns.
- there are commits since the last release, or notes under `## Unreleased`,
- the new version is not already in the changelog,
- it knows where the release starts: the last `Release X.Y.Z` commit. Before the first release made by the script there is none, so give the last commit of the previous version: `--since <commit>` (for 0.2.0: `--since 7ead28b`, the end of 0.1.0).

Then it:

1. sets the new version in `pyproject.toml` and `uv.lock` (via `uv lock`),
2. renames `## Unreleased` to `## <version> — <today>`, puts the AI summary and the folded commit list there (or the notes and `### Commits`), and puts an empty `## Unreleased` above it,
3. commits `Release <version>`,
4. pushes `main` as its last step: the release commit and every earlier commit not yet on GitHub. Before asking, it lists those commits; after pushing, it checks none is left behind, then prints a reminder that the console may need a patch release, with its command.

It does not make git tags.
