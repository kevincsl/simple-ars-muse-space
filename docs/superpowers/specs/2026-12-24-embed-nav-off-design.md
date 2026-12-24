# Hide Previous and Next on a slide (`nav=off`)

Approved by Samson 2026-12-24.

## Why

A deck with a slide for each question moves by its slides. The presenter screen's Previous and Next buttons are then
only clutter on the projector, and a click on one leads to another question. The page the audience sees should be as
clean as possible. Other slides may still go back and forth, so it is a setting for each slide.

## Design

- **Core:** `/present?q=<id>&nav=off`: no Previous and Next buttons; →, ←, Page Up and Page Down do nothing. Start, Stop,
  Start now, Clear, Enter and ↑/↓ are unchanged. Every kind of item, title page, info pages and scoreboards included
  (`goto` already takes any item's id). Only `off` counts: the default is as before. `nav` stays on the address.
- **PowerPoint add-in:** a tick box, kept with the slide as `nav`, written only when ticked. `<Version>` stays `1.0.0.0`.
- **Skills:** `{"id": "<id>", "nav": "off"}` in place of an id in the map, `"nav"` in a "new" row for PowerPoint. The
  table shows it; suggested for a slide with one item. A plain id is as before; an existing PowerPoint box keeps its
  setting unless the map says otherwise.
- **Not changed:** the server, phones, the console, the Muse docs (they install the latest release).

## Accepted

- Presenter Remote still moves the run; the slide then shows that question until it is opened again.
- An older core ignores `nav=off` and shows the buttons.
- An HTML deck carries its own copy of the layer, so decks made earlier have to be made again.

## Approaches

- **A URL parameter (chosen):** per slide, next to `q`; nothing on the server.
- A key in the question file: would apply to every screen, Presenter Remote too.
- A server setting or action: would lock every presenter screen, and slides would have to switch it on and off.

## Release order

Core 2.3.0, then the add-in, then the console (patch, so that its app brings the new core).
