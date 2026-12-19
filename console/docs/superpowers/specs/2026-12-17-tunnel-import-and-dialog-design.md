# Import a named tunnel from its zip, and a file dialog that stays in front on Windows (2026-12-17)

Short design, agreed with Samson on 2026-12-17.

## Why

1. On Windows, the file dialog opened by **Choose file…** often opens behind the browser. Teachers think the
   console has frozen. The dialog is shown by a PowerShell child of the console. Windows does not let a
   background process take the foreground, and the dialog's owner window is `TopMost` but never shown, so
   that has no effect. `ShowInTaskbar = $false` also hides the dialog's taskbar button, so there is no way
   to find it.
2. A presenter gets their named tunnel as a zip (from the tunnel-create script: `<name>.<domain>.yml` and
   `<tunnel-id>.json`) and must put both files into the hidden `.cloudflared` folder in their home folder.
   Most teachers don't know how to make or find that folder, on Windows or macOS. In most cases the folder
   does not exist yet.

## Goals

- On Windows the file dialog comes to the front, above the browser. If Windows still refuses, the dialog
  has a taskbar button.
- Settings → How the audience joins gets **Import tunnel file (.zip)…**. It installs the zip's two files
  into `~/.cloudflared` (made if missing), chooses the imported config, and shows the usual check.
- Importing again is safe: the same files are reused silently. A different file with the same name is
  replaced only after the teacher says yes.

## Non-goals

- No change to the core (simple-ars) or to the tunnel scripts.
- No creating tunnels from the console. No Cloudflare login. No API token.
- No removing tunnels or old files from `.cloudflared`.

## Behaviour

```
( ) My Cloudflare named tunnel
      Config file: C:\Users\amy\.cloudflared\room7.example.site.yml   [Choose file…] [Import tunnel file (.zip)…]
      Address: https://room7.example.site (port 8000)
```

- **Import tunnel file (.zip)…** opens the system file dialog for `*.zip`. It starts in the Downloads folder
  if there is one, otherwise the home folder. Cancel does nothing.
- The zip is checked before anything is written:
  - it holds exactly two files, with no folders or paths in their names: one `*.yml` and one
    `<uuid>.json`. The zip is at most 1 MB;
  - the yml passes the existing config check (`named_tunnel_info`: an ingress rule with a hostname,
    `service: http://127.0.0.1:<port>`);
  - the yml's `tunnel:` value equals the json's file name without `.json`, and the json parses and has a
    `TunnelID` equal to it.

  A zip that fails says why in the tunnel message, in plain words ("This zip is not a tunnel file: it should
  hold one .yml and one .json file."), and nothing is written.
- `~/.cloudflared` is made if missing (`0700` on macOS and Linux). Each file is written atomically, readable
  only by the user (`0600` on macOS and Linux). The json holds the tunnel's secret: it is never logged and
  never shown.
- **Already there:** a file with the same name and the same bytes is kept as it is. If either file exists
  with different bytes, nothing is written yet and the tunnel area asks in the page (no `confirm()`):
  "`room7.example.site.yml` is already in .cloudflared and is different. Replace it?" with **Replace** and
  **Cancel**. Replace writes both files. Cancel writes none.
- After an import (or a reuse), the setting becomes My Cloudflare named tunnel with the imported yml as the
  config file, and the existing check runs and shows the address and port.
- The confirm step uses the zip the console chose itself: the page sends a token for it, never a path, so
  the page can't make the console install a file it did not choose.
- One file dialog at a time, as today (`dialog_open`).

### Windows dialog

The PowerShell script shows its owner window for real: small, transparent, `TopMost`, with a taskbar
button. It activates that window and brings it to the foreground before calling `ShowDialog($owner)`, using
a Win32 call Windows allows for this (for example attaching to the foreground window's input thread, or a
synthetic Alt key press before `SetForegroundWindow`; the builder picks the one that works). The same
function serves both dialogs, with a filter parameter (`*.yml;*.yaml` or `*.zip`). macOS and Linux keep
today's code, with the zip filter added.

## Docs

The console quick start (`docs/quick-start.md`, `quick-start.zh-TW.md`) and the console pages on the
website (`site/console-quick-start.html` and its `zh-tw` version) say: if you got a tunnel zip, press
**Import tunnel file (.zip)…**; there is no need to make `.cloudflared` yourself. A console decision entry
records the import rules. The UI strings are in English and 中文.

## Tests

- Unit tests: zip checks (wrong count, a path in a name, a json whose id differs, a bad yml, over 1 MB),
  install into a missing `.cloudflared`, same bytes reused, different bytes ask, Replace and Cancel, the
  token can't be reused for another path, settings set after import.
- The file-dialog argv for the zip filter on each platform.
- Browser check (`tools/ui_check.py`): the button, the error message, and the Replace question.
- On Windows, by Samson or a Claude Code session on his Windows computer: the dialog opens in front of
  the browser for both buttons, and importing works with and without `.cloudflared`.

## Left to the builder

The exact Win32 foreground call; button wording beyond the label above; where the Replace question sits in
the tunnel card.
