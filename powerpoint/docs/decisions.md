# simple-ars for PowerPoint: Decisions

Decisions for the PowerPoint add-in only. The core's decisions are in `../../docs/decisions.md` and apply to the core only.

| # | Decision | Why |
|---|---|---|
| P1 | Added 2026-12-19 (Samson): the add-in is its own sub-project in `powerpoint/`, with its own version, changelog, tests and release. Nothing outside the allowed list names it, and the core never depends on it. | The core stays a plain engine, and the add-in can be released or dropped without touching it. |
| P2 | Added 2026-12-19 (Samson): the address and the presenter key are kept per computer in the add-in's browser storage, shared by every simple-ars slide, never in the .pptx. A slide keeps only its question id. Each computer asks once. | A deck sent to someone must not carry the key. |
| P3 | Added 2026-12-19 (Samson): on Windows the console adds and removes the add-in; on a Mac its one button opens the instructions (never called an install), because macOS refuses scripts writing into PowerPoint's folder. | Only a person dragging a file in Finder works on a Mac. |
| P4 | Added 2026-12-19 (Samson): the add-in page and manifest are published with the website at `https://samsonchen.github.io/simple-ars/powerpoint/`; the manifest has the same Id as the test add-in. | One place to update, and slides made while testing keep working. |
| P5 | Added 2026-12-19 (Samson): with a Quick Tunnel the address changes every class, so the presenter pastes the new link once per class; a fixed address (named tunnel) is pasted once. | The add-in does not store anything per class, and no new screen in the core or console is needed. |
| P6 | Added 2026-12-19 (Samson): supported are Microsoft 365 or Office 2021 and newer on Windows (Edge WebView2) and a current PowerPoint for Mac. | Office 2016/2019 run add-ins in Internet Explorer 11 or old Edge, where neither the add-in nor the presenter screen runs. |
