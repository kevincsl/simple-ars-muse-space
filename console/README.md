# simple-ars-console

A separate project for teachers who don't use a terminal. It runs simple-ars for you: make question sets
(by hand, imported, or written by an AI), run a class from a page in your browser, and get the results and a
PDF report. Students join on their phones.

Needs simple-ars 1.6.0 or newer, and more exactly the simple-ars release that prints the start line (`READY_JSON`); the exact version will be set at console 1.0.0.

## Run it

From the repository root:

```bash
uv run --project console simple-ars-console            # the console page opens on http://127.0.0.1:8300
uv run --directory console pytest                      # console tests (add -m "not slow" to skip the slow ones)
```

Useful options: `--port N`, `--data-dir DIR` (default: your user data folder, see design §6.7).

Teachers don't run these commands: they unzip the release and double-click a start file, see the quick
starts below.

## Release

```bash
uv run --directory console python tools/release.py [patch|minor|major] [--dry-run] [--yes] [--no-ai]
```

The script writes the changelog section, commits `Console release X.Y.Z`, builds the teacher zip
`console/dist/simple-ars-console-X.Y.Z.zip`, pushes, and makes the GitHub release. It runs only on main, with everything committed and main up to date with GitHub. The usage is in the
docstring at the top of `tools/release.py`.

## Documents

- Quick start for teachers: [English](docs/quick-start.md), [繁體中文](docs/quick-start.zh-TW.md)
- [Design](docs/design.md)
- [Decisions](docs/decisions.md)
- [Testing and the Windows checklist](docs/testing.md)
- [Changelog](CHANGELOG.md)
