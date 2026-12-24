# simple-ars for PowerPoint: Testing

## Automated

```bash
uv run --directory powerpoint pytest -q -m "not slow"        # quick tests
uv run --directory powerpoint pytest -q                      # also the slow separation test
uv run --directory powerpoint --with playwright python tools/addin_check.py
```

- `pytest` checks the manifest (Id, version, published address, icons), the site pages (both languages, links,
  the add-in page asks for no other address), the Windows script's text, the release script and the separation
  rules (nothing outside `powerpoint/` mentions it except the allowed list; nothing in it names the console's folder
  or package).
- `addin_check.py` starts a real simple-ars run (`questions/sample.yaml`, `--no-tunnel`, key `test1234`, run folder
  in a temporary folder), serves `powerpoint/site/`, and opens the add-in page in Chromium and WebKit with a
  stand-in for Office.js (`tools/office_stub.js`). It checks: taking a pasted link apart, Save (the key stays on the
  computer, the slide keeps only the question id, slide id and `nav`), hiding Previous and Next, slide changes loading and unloading frames and the run
  following, forward and back, the paste box, a dead address, the localhost warning on a Mac, the keyboard,
  Traditional Chinese, "Ask at every slide show", the Mac's visibility rule, and a box with the question id `title`
  bringing the run back to the title page. It needs `uv` and Playwright's browsers (`playwright install chromium
  webkit`). It passes when it prints `0 failed`.

The stand-in cannot show what the real PowerPoint does, so every change to the add-in page also goes through the
hand checks below before it is merged.

## On real PowerPoint, before merging

The published page changes when main is pushed, so try a branch's page first through a tunnel.

1. Make a copy of the site folder and serve the copy (the dev manifest goes into the copy, never into the repo):
   `cp -R powerpoint/site /tmp/site-dev && cd /tmp/site-dev && python3 -m http.server 8765`. After editing the
   page, copy the changes again: `rsync -a --exclude manifest.xml powerpoint/site/ /tmp/site-dev/`.
2. In another terminal: `cloudflared tunnel --url http://127.0.0.1:8765`. Note the `https://….trycloudflare.com`
   address.
3. Write the manifest for it:
   `uv run --directory powerpoint python tools/dev_manifest.py --base https://<tunnel>.trycloudflare.com/ --out /tmp/site-dev/manifest.xml`
4. Add it to PowerPoint (quit PowerPoint first):
   - Mac: drag `/tmp/site-dev/manifest.xml` into `~/Library/Containers/com.microsoft.Powerpoint/Data/Documents/wef/`
     (Finder, Go to Folder; make the folder if it is missing), then start PowerPoint.
   - Windows: `.\install-windows.ps1 -ManifestUrl https://<tunnel>.trycloudflare.com/manifest.xml` (the script
     checks only the Id of the file it downloads).
5. Start simple-ars with a Quick Tunnel and a fixed presenter key (`--presenter-key`), so there is an https
   presenter link to paste.
6. Go through the checklist below. Afterwards remove the test add-in (Mac: delete the file from the `wef` folder;
   Windows: `.\install-windows.ps1 -Remove`) and stop the tunnels.

The Claude Code sandbox blocks `cloudflared`'s connection to Cloudflare, and a real AI call needs the network
too: run steps 2 and 5 with the sandbox off.

## Checklist (Mac and Windows)

Do each case on both systems unless it says otherwise. Make a deck of at least five slides, three of them with a
simple-ars box.

1. Insert: Home, Add-ins, simple-ars. The box shows its settings with the version.
2. Paste: paste the presenter link into Address. The address becomes the origin, the key box fills (masked), an
   empty Question id fills from `q=`. Nothing is kept yet.
3. Save: press Save for this slide. The message says the key is kept; the key box empties and says it is kept on this
   computer. Close and reopen the deck: the key appears nowhere, the question id is back.
4. The .pptx holds no key: unzip the saved file and search it for the key (only the question id and slide id).
5. Play forward and back through all simple-ars slides with the keyboard and a clicker: each slide shows its own
   question, live; the run follows; going back to an earlier slide shows its question again (Windows: the old
   question comes back, not the last one).
6. Two boxes in one deck, each with its own question id: each shows its own.
7. Slides 5 and 7 (the later boxes) are not blank, and the first look of each is the right question (Mac: a wrong
   question for about a second after a box starts is not acceptable; report it).
8. Click into the screen, then press the arrows: the slides move, not simple-ars, within a moment.
9. Redraw: when the screen is drawn small or half (Mac), the Redraw button and the R key bring it right.
10. A box with the id `title` shows the title page; coming back to its slide returns the run to it (needs
    simple-ars 2.1.0).
11. Stale address: close simple-ars, start it again with a new Quick Tunnel, play the show. The box says the saved
    address does not answer and shows the paste box, empty. Paste the new link and press Use (or Enter): the screen
    shows at once; the other boxes use the new address without asking.
12. Ask at every slide show: tick it, play twice. The first simple-ars slide asks with the address filled in; Use
    keeps it and the other slides follow without asking; the next show asks again.
13. A second computer: copy the deck, add the add-in there; each box asks once for the link; the key was not in the
    deck.
14. `http://localhost` link (Mac only): the add-in says it will not work and asks for the https link. On Windows it
    shows the screen.
15. Traditional Chinese: with PowerPoint in Chinese (Taiwan), the page is in Traditional Chinese.
16. Copy a simple-ars slide. Windows: the copy shows its screen on its own slide only after Save for this slide is pressed on it once. Mac: it works without.
17. Wrong kept key: the console with a named tunnel or own address and no fixed presenter key. Start a second class
    (new random key) and play the show: the slide shows "Paste this class's presenter link" and says there is a new
    key (needs core 2.2.3; an older core shows its own key box). Paste this class's link, press Use: the screen
    shows, and the next simple-ars slide does not ask. With "Ask for the presenter link at every slide show"
    ticked, the show asks for the link first instead.
18. Hide Previous and Next: tick the box on one slide, press Save for this slide, leave another slide unticked. In the
   show the first has no Previous and Next buttons and the second has them; PowerPoint's own keys move both. Close and
   reopen the deck: the tick is still there.

### Windows script (`install-windows.ps1`)

Parse check first: `[System.Management.Automation.Language.Parser]::ParseFile("install-windows.ps1", [ref]$null, [ref]$errors)`
leaves `$errors` empty. Then:

- add; add again (one registration only afterwards); remove
- a stale test registration with our Id (a dead tunnel) is removed by add
- PowerPoint running: refused, nothing changed
- a bad `-ManifestUrl`: nothing changed
- installed under a path that contains `[1]` (for example `LOCALAPPDATA` redirected), then remove: the value is gone
- the Traditional Chinese text in the saved manifest is intact

## Results

- 2026-12-19, PowerPoint for Mac: the checklist above was run on real PowerPoint by Samson, with the test site
  served through a Quick Tunnel. Passed.
- 2026-12-24, PowerPoint for Mac, add-in 1.1.0 with core 2.3.0: case 18 in a slide show, by Samson. The ticked slide
  has no Previous and Next, the other has both. Passed. (Closing and reopening the deck was not reported.)
- Windows: to be run after the first release, through the console's Settings › PowerPoint (Add) from the
  published site, with this checklist and the console's Windows checklist.
