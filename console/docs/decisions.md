# simple-ars-console: Decisions

Console decisions only. The core's decisions are in `../../docs/decisions.md` and apply to the core only.

| # | Decision | Why |
|---|---|---|
| C1 | Set editor is part of the console; the core's Q15 is unchanged. | The core stays a plain engine with no editing UI. |
| C2 | Sets stored as YAML folders; comments not kept after editing. | Plain files the teacher can copy and open; rewriting the YAML from the editor drops comments. |
| C3 | Closing the console stops a running class. | The engine runs as the console's child process; no orphans left behind. |
| C4 | Never updates itself. | Updates are the teacher's choice. |
| C5 | Own project, own lock file. | Keeps the core's `pyproject.toml` and `uv.lock` unchanged. |
