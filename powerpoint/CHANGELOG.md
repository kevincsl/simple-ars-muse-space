# Changelog

## Unreleased

## 1.1.1 (2026-12-24)

- The settings and the web pages no longer say which simple-ars version a setting needs.

- PowerPoint add-in: test result for the tick box on the Mac
- PowerPoint add-in: the settings and web pages no longer say which simple-ars version is needed

## 1.1.0 (2026-12-24)

- New tick box in a slide's settings: hide the Previous and Next buttons on that slide, for decks with a slide for each question. It needs simple-ars 2.3.0 or newer. Slides you already have keep their buttons and need no change.

- PowerPoint add-in: a tick box hides the Previous and Next buttons on a slide

## 1.0.2 (2026-12-23)

- You can paste the whole presenter link into a key field too: the add-in takes the key from it. Before, it kept the whole link as the key, and no slide worked. Several terminal lines at once, or a link without `https://`, work too.
- When a class has a new presenter key, the slide show asks for the new link once, and every simple-ars slide uses it. This needs simple-ars 2.2.3 or newer.
- The sample decks work again on a Mac: PowerPoint said "This add-in is no longer available" on their simple-ars slides.
- If you added simple-ars 1.0.1 to PowerPoint, add it again with the new `manifest.xml`; simple-ars slides made with 1.0.1 have to be made again.
- Decks you make now keep working after later releases of the add-in, unless a release says that older decks need new simple-ars boxes.

- PowerPoint add-in changelog: 1.0.1 says only "First version."
- PowerPoint add-in release script: also sets the version in uv.lock; its tests no longer depend on the live version
- PowerPoint add-in: the manifest's version is now a deck format version (1.0.0.0) that releases leave alone, so decks keep working after an update and the sample decks open on a Mac
- Design draft: a skill that adds simple-ars boxes to a PowerPoint deck
- Skills have matching names: /make-ars-questions, /make-ars-in-html-slides, and /make-ars-in-powerpoint (planned)
- New skill /make-ars-in-powerpoint: puts your simple-ars questions into a copy of your PowerPoint deck
- PowerPoint add-in tests read files as UTF-8, so they pass on Windows
- PowerPoint add-in: a pasted link gives its key, and a new key is asked for once for every slide
- PowerPoint add-in: takes the link from several terminal lines, or without https://

## 1.0.1 (2026-12-19)

- First version.
