# Presenter Remote QR — short design

Approved by Samson on 2026-12-14. Recorded as decisions.md Q49.

## Intent

Since the presenter page works on a phone held sideways (Q48), a presenter wants to get the Presenter Remote
link onto their phone quickly. Typing or messaging a long link with a key is slow. simple-ars prints one more
terminal line that opens a page with a QR code of the Presenter Remote link; the presenter scans it.

## Goals

- A terminal line `Presenter Remote QR: http://localhost:<port>/present/qr?key=<key>`, printed only when
  `Presenter Remote` is printed, and printed again after a Quick Tunnel restart.
- The page `/present/qr` shows a large QR code of the **current public** Presenter Remote link
  (`<public>/present?key=<key>`), with one line: "Scan with your phone to run the presenter screen. Don't show
  this on the projector." / 「用手機掃描即可操作講者畫面。請勿投影這個畫面。」
- The page works on the local address and the public address alike (Muse uses the public one).

## Non-goals / anti-goals

- No button or link to it anywhere on the presenter screen (a presenter could tap it by accident mid-talk and
  project the key).
- No QR code drawn in the terminal (text blocks look broken; Muse reads the terminal).
- No new option to turn the line off.

## Approaches considered

1. **Terminal link to a separate page `/present/qr` (picked).** Simple route; the presenter page stays untouched.
2. Extra argument on `/present` (`?qr=1`). The presenter page strips `?key=` and would have to branch at the
   top; mixing two pages in one route for no gain.
3. QR drawn in the terminal with segno. Rejected by Samson: looks broken, and Muse parses the terminal output.

## Design

- **Route** `GET /present/qr` in `app.py`: same key check as `/present` (missing or wrong key → the existing
  403 page `PRESENTER_FORBIDDEN`). With no public address (`engine.public_url` empty), the page shows a short
  text instead of a code: "No public address yet, so there is no Presenter Remote link." / 「還沒有公開網址，
  所以沒有 Presenter Remote 連結。」 The page is server-rendered HTML with the SVG from `qr_svg()` inline,
  `Cache-Control: no-store`, `noindex`; with the key in the address it also sets the presenter cookie and has one line of script that takes the key out of the address bar (amended for 1.7.1: a redirect to the bare address lost the Strict cookie when opened from another site); it is built from the current `engine.public_url` on every
  load, so after a tunnel restart a reload shows the new link. Text in the file's language (en, zh-TW or both),
  from `i18n.py`.
- **Link helper.** The Presenter Remote URL is built in one place in `app.py` (moved from `__main__.py`) and
  used by the terminal lines and the page.
- **Terminal.** After `Presenter Remote:` print `Presenter Remote QR: http://localhost:<port>/present/qr?key=<key>`
  (the local address works at once; a new trycloudflare name can take a minute to resolve on the Mac itself).
  The restart message prints it again after the new `Presenter Remote` line.
- **Docs for launchers** (`docs/for-ai-agents.md`): the new line, and that the same page is at the public
  address: take the `Presenter Remote` link and change `/present` to `/present/qr`. Treat it like the other
  key lines.
- **Muse** (for Samson to pass on; docs/muse-space is never edited here): add `Presenter Remote QR:` to the
  lines held back until the link check passes; optionally show the public QR link in the space.

## Checks

pytest: right key → 200 with an `<svg` whose QR encodes the public Presenter Remote link (compare with
`qr_svg(expected)`); wrong or missing key → 403; no public address → 200 with the no-address text and no `<svg`;
after `engine.set_tunnel("ready", <new url>)` the page encodes the new link; the language follows the file.
CLI: the startup output has the `Presenter Remote QR:` line only when `Presenter Remote:` is printed.
