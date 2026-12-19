# simple-ars for PowerPoint

A PowerPoint add-in that shows the simple-ars presenter screen inside a slide, so a talk needs no separate window.
Details, install steps and limits are on the add-in page: https://samsonchen.github.io/simple-ars/powerpoint/

It is its own project: it needs nothing from the core except the presenter screen's address, and the core does not
know it exists.

## Tests

```bash
uv run --directory powerpoint pytest -q -m "not slow"   # quick tests
uv run --directory powerpoint pytest -q                 # also the slow separation test
uv run --directory powerpoint --with playwright python tools/addin_check.py   # browser check of the add-in page
uv run --directory powerpoint python tools/dev_manifest.py --base https://<tunnel>/ --out <file>  # manifest for trying the add-in
```

## Release

`uv run --directory powerpoint python tools/release.py [patch|minor|major]` bumps the version, updates the
changelog and pushes main, which publishes the pages. Samson runs it.

## Documents

- `docs/design.md`: how it works
- `docs/testing.md`: automated checks and the hand checklist on real PowerPoint
- `docs/decisions.md`: decisions and why
- `docs/superpowers/specs/2026-12-19-powerpoint-addin-design.md`: design
- `docs/superpowers/plans/2026-12-19-powerpoint-addin.md`: build plan
- `CHANGELOG.md`: changes by version
