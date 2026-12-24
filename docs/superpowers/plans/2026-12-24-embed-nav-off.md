# `nav=off` Implementation Plan

**Goal:** a slide can show the presenter screen without Previous and Next.
**Spec:** `docs/superpowers/specs/2026-12-24-embed-nav-off-design.md`
**Constraints:** nothing on the server; without the setting every page and file is as before; the add-in's `<Version>`
stays `1.0.0.0`; English or Traditional Chinese (Taiwan) only.

- [x] **1. Core** (`present.js`: `navOff`, `mountFoot`, `keyAction`). Checks: `tools/embed_check.py` step 8c on title,
  choice, scoreboard, text page and picture page; `test_goto_opens_a_scoreboard_and_an_info_page_by_id`.
- [x] **2. Add-in** (`#navoff`, setting `nav`, `screenUrl(addr, key, qid, navOff)`). Check: `addin_check.py` step 3b.
- [x] **3. HTML skill** (`deckmap.load_map`, `ars-layer.js`, sample deck). Checks: `test_load_map_nav_off`,
  `test_load_map_rejects_bad_nav`, `tools/slides_skill_check.py`.
- [x] **4. PowerPoint skill** (`add_boxes.py`: map, `list`, corrected boxes). Check:
  `test_nav_off_is_kept_until_the_map_says_otherwise`.
- [x] **5. Docs:** manuals, website, `for-ai-agents.md`, `design-plan.md`, decisions Q74 and P10, changelogs.
- [ ] **6. By hand on real PowerPoint:** the tick box and the slide show (the add-in's own test checklist, case 18).
