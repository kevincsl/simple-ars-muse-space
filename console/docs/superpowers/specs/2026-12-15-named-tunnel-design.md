# Named Cloudflare tunnel in Settings, and a fixed port for "My own address" (2026-12-15)

Short design, agreed with Samson on 2026-12-15.

## Why

Settings → How the audience joins offers "My own address" with the hint "for example a named Cloudflare
tunnel", but the console only passes `--public-url`; a teacher with a named tunnel must start and stop
`cloudflared` by hand, and nothing says so. The core already runs a named tunnel itself with
`--cloudflare-tunnel-config FILE`. Also, the console starts every class on a random free port, while any
fixed tunnel (named or self-run) sends its address to a fixed port, so neither can work reliably today.

## Goals

- A fourth choice, **My Cloudflare named tunnel**, with the config file chosen in the computer's own file
  dialog; the class starts and stops the tunnel by itself (core `--cloudflare-tunnel-config`).
- "My own address" gets a **Port on this computer** field (default 8000), and the class starts on it.
- Clear messages when the config file can't be used or the port is in use.

## Non-goals

- No help with setting up a named tunnel (Cloudflare account, DNS, `cloudflared tunnel create`); the quick
  start links to the existing guide (`docs/tunnel-setup.md`).
- No typed path for the config file; no copy of the file in the console's folder.
- No change to the core (simple-ars).

## Behaviour

Settings → How the audience joins, in this order:

```
( ) Quick Tunnel (internet)
( ) My Cloudflare named tunnel
      Config file: /Users/me/.cloudflared/my-ars-tunnel.yml   [Choose file…]
      Address: https://vote.example.com (port 8000)
( ) My own address
      Address: [https://…]   Port on this computer: [8000]
( ) Same Wi-Fi only
```

Named tunnel:

- **Choose file…** opens the operating system's file dialog on the computer the console runs on (the page
  is only served to this computer):
  - macOS: AppleScript `choose file` (via `osascript`), shown in front of the browser, `with invisibles`
    so hidden files and folders can be reached;
  - Windows: the standard Open dialog (PowerShell, `System.Windows.Forms.OpenFileDialog`), in front;
  - Linux: `zenity`, else `kdialog`; if neither exists the console says no file dialog is available.
  - The dialog starts in `~/.cloudflared/` when that folder exists, else the home folder. Filter:
    `.yml`/`.yaml`, with "all files" allowed.
  - Cancel changes nothing.
- The path is shown, never typed. It is saved in `settings.json` (`tunnel_config`); the file is not copied.
- The file is checked when chosen, when the console starts, and when a class starts: the console reads the
  port from the first ingress rule with a hostname (`service: http://127.0.0.1:<port>` or
  `http://localhost:<port>`), then runs the core's own check (`simple_ars.tunnel.read_named_config`) with
  that port: `tunnel:` line, credentials file, hostname routed to that port. The page shows the address and
  port, or what is wrong (the core's message, under a translated heading).
- A class starts the engine on that port with `--cloudflare-tunnel-config <file>`; the existing link check
  runs as for the other choices.
- cloudflared is downloaded by itself at start when it is missing, as for the Quick Tunnel (decision C9),
  and the Class tab's Download cloudflared button shows for this choice too.

My own address:

- New field **Port on this computer** (whole number 1024–65535, default 8000), saved as `public_port`; a
  class starts the engine on it with `--public-url <address>`. The hint says the teacher keeps their own
  tunnel running during class and points it at `http://127.0.0.1:<port>`; no Cloudflare example.

Both fixed-port choices:

- Before starting, the console checks the port is free on this computer; if not, the class does not start
  and the message says the port is in use (another program or another class), with the port number.
- Quick Tunnel and Same Wi-Fi only keep the random free port.

Support logs: the tunnel line shows the choice; for the named tunnel the config file's name and the
hostname, for "My own address" the host and the port. Never the full path's folders beyond the file name.

## Approaches considered

- **Fourth choice with the OS file dialog (chosen, Samson):** one button like the Quick Tunnel; reuses the
  core's tunnel runner and config check.
- Only rewording "My own address": nothing built, but the teacher runs cloudflared by hand, and the random
  port would still break it.
- A typed path field: simpler, but Samson asked for the system file dialog.
- Port for "My own address": fix it in this work (chosen, Samson) or leave it for later.

## Testing

- Unit tests: the dialog command per platform (fake runner), file chosen / Cancel / no dialog available;
  port read from configs (127.0.0.1, localhost, missing, other host); core check errors passed through;
  settings round-trip; class start arguments and fixed port per choice; port in use refused.
- Browser check (`tools/ui_check.py`): the four choices, the named-tunnel row with a chosen file
  (the dialog replaced by a fake in the test console), the port field.
- The real dialogs are tried by hand: macOS here; Windows by Samson.

## Docs

Quick starts (md, both languages) and the site console quick-start pages: the new choice, the port field,
and one line on showing hidden folders in the macOS dialog (⌘⇧.). Console `design.md`, `testing.md` and
`decisions.md` (a new entry) record it.
