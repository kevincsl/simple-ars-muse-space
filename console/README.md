# simple-ars-console

A separate project for teachers who don't use a terminal. It runs simple-ars for you: make question sets
(by hand, imported, or written by an AI), run a class from a page in your browser, and get the results and a
PDF report. The audience joins on their phones.

Needs simple-ars 2.2.2 or newer (the release where wrong presenter keys from others behind the same address no longer pause the presenter).

## Run it

From the repository root:

```bash
uv run --project console simple-ars-console            # the console page opens on http://127.0.0.1:8300
uv run --directory console pytest                      # console tests (add -m "not slow" to skip the slow ones)
```

Useful options: `--port N`, `--data-dir DIR` (default: your user data folder, see design §6.7).

Teachers don't run these commands: they unzip the release and double-click the app (Mac) or the start file (Windows), see the quick
starts below.

## Release

```bash
uv run --directory console python tools/release.py [patch|minor|major] [--dry-run] [--yes] [--no-ai]
```

The script writes the changelog section, commits `Console release X.Y.Z`, builds the two teacher zips
`console/dist/simple-ars-console-X.Y.Z-mac.zip` (a signed, notarized app) and `-windows.zip`, pushes, and makes the GitHub release. It runs on Samson's Mac (Developer ID certificate and notary keychain profile), only on main, with everything committed and main up to date with GitHub. The usage is in the
docstring at the top of `tools/release.py`.

## Documents

- Quick start for teachers: [English](docs/quick-start.md), [繁體中文](docs/quick-start.zh-TW.md)
- [Design](docs/design.md)
- [Decisions](docs/decisions.md)
- [Testing and the Windows checklist](docs/testing.md)
- [Changelog](CHANGELOG.md)
