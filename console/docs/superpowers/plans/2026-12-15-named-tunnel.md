# Named Tunnel Choice and Fixed Port Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Settings gets a "My Cloudflare named tunnel" choice whose config file is picked in the operating system's file dialog (the class runs the tunnel via core `--cloudflare-tunnel-config`), and "My own address" gets a "Port on this computer" field; both fixed-port choices start the engine on that port.

**Architecture:** Two small new modules: `filedialog.py` (native open-file dialog per platform, via a subprocess) and `tunnelcfg.py` (read the port from a named-tunnel config, then run the core's `read_named_config`). `settings.py`, `app.py`, `classrun.py` and `support.py` gain the new choice and port; `static/js/settings.js` and `classarea.js` draw it.

**Tech Stack:** Python 3.12, FastAPI, PyYAML, pytest; plain ES modules.

**Spec:** `console/docs/superpowers/specs/2026-12-15-named-tunnel-design.md`

## Global Constraints

- Only files under `console/` and the two site pages `site/console-quick-start.html`, `site/zh-tw/console-quick-start.html` change. No change to `src/simple_ars/` (the core). Never touch `docs/muse-space/`.
- The console may import public core functions: `simple_ars.tunnel.read_named_config`, `simple_ars.tunnel.TunnelSetupError`.
- Interface text: English or Traditional Chinese (Taiwan) only; say "audience"/聽眾, never guest/student/來賓/學生. No `confirm()`/`alert()`; user text with `el()`/`textContent`.
- The config path is never typed by the teacher and the file is never copied.
- Port for "My own address": whole number 1024–65535, default 8000.
- Quick Tunnel and Same Wi-Fi only keep the random free port.
- One commit per task, plain-words subject, message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; `git add` by name; never push.

- zh-TW wording keeps the word "tunnel" untranslated, as the existing interface and site do (Quick Tunnel, Cloudflare tunnel).

## Review Focus

- The dialog is cancelled: settings unchanged, no error shown. → Task 1 `test_cancel_returns_none` per platform; Task 2 `test_choose_cancel_changes_nothing`.
- The chosen file is later moved or deleted: console start and class start report it, no crash. → Task 2 `test_tunnel_check_on_start_missing_file`, `test_class_start_named_bad_config`.
- The fixed port is already in use (another program, or a second console): class refused with `port_busy` naming the port. → Task 2 `test_class_start_port_busy`.
- Path with spaces or non-ASCII characters (Windows user folders, Chinese folder names): the dialog output is decoded and passed through intact. → Task 1 `test_path_with_spaces_and_chinese`.
- Two clicks on Choose file… while a dialog is open: the second is refused (`dialog_open`), not a second dialog. → Task 2 `test_choose_twice_refused`.

---

### Task 1: `filedialog.py` and `tunnelcfg.py`

**Files:**
- Create: `console/src/simple_ars_console/filedialog.py`, `console/src/simple_ars_console/tunnelcfg.py`
- Test: `console/tests/test_filedialog.py`, `console/tests/test_tunnelcfg.py`

**Interfaces:**
- Produces (filedialog.py):
  - `class NoDialog(Exception)` — no file dialog on this system.
  - `choose_file(title: str, start_dir: Path | None, *, platform: str = sys.platform, run=subprocess.run, which=shutil.which) -> str | None` — the chosen absolute path, `None` on Cancel. Output decoded as UTF-8, trailing newline stripped.
  - `default_start(home: Path | None = None) -> Path` — `~/.cloudflared` if it is a folder, else home.
  - Per platform:
    - `darwin`: `osascript` with an AppleScript that runs `choose file with prompt <title> default location (POSIX file <dir>) with invisibles` inside `tell application (path to frontmost application as text)` and returns `POSIX path of` the result; Cancel = non-zero exit whose stderr contains `-128` → `None`; any other failure → `NoDialog`. Quote the title and folder for AppleScript (escape `\` and `"`).
    - `win32`: `powershell -NoProfile -STA -Command <script>`: `Add-Type -AssemblyName System.Windows.Forms`, an `OpenFileDialog` with `Title`, `InitialDirectory`, `Filter = "Cloudflare config (*.yml;*.yaml)|*.yml;*.yaml|All files (*.*)|*.*"`, shown with a hidden `TopMost` owner form; prints the path on OK, nothing on Cancel. Set `[Console]::OutputEncoding = [Text.Encoding]::UTF8` first. Empty output → `None`. Use `creationflags=subprocess.CREATE_NO_WINDOW`.
    - other: `zenity --file-selection --title=<title> --filename=<dir>/ --file-filter=*.yml *.yaml`, else `kdialog --getopenfilename <dir> "*.yml *.yaml"`; exit 1 → `None`; neither found → `NoDialog`.
- Produces (tunnelcfg.py):
  - `class TunnelConfigError(Exception)` (message is English, from the core or this module).
  - `@dataclass NamedTunnel: path: str; url: str; port: int`.
  - `named_tunnel_info(path: str | Path) -> NamedTunnel`: read the YAML; first ingress rule with a `hostname`; its `service` must be `http://127.0.0.1:<port>` or `http://localhost:<port>` (trailing `/` allowed) with 1 ≤ port ≤ 65535, else `TunnelConfigError` saying the service must be `http://127.0.0.1:<port>`; then `read_named_config(path, port)` (core) for the full check, its `TunnelSetupError` re-raised as `TunnelConfigError` with the same message.

- [ ] **Step 1: Write the failing tests.**
  - test_filedialog.py (fake `run` recording the argv and returning a `CompletedProcess`; fake `which`):
    - `test_mac_command`: argv[0] == "osascript"; the script contains `choose file`, `with invisibles`, `POSIX path of`, and the start folder; returns the stdout path stripped.
    - `test_cancel_returns_none` (parametrize darwin: returncode 1, stderr "execution error: User canceled. (-128)"; win32: returncode 0, stdout ""; linux zenity: returncode 1) → `None`.
    - `test_mac_other_failure_is_no_dialog`: returncode 1, stderr "some error" → raises `NoDialog`.
    - `test_windows_command`: argv starts `["powershell", "-NoProfile", "-STA", "-Command"]`; script has `OpenFileDialog`, `TopMost`, `*.yml;*.yaml`, `UTF8`.
    - `test_linux_prefers_zenity_then_kdialog`, `test_linux_without_tools_is_no_dialog`.
    - `test_quotes_are_escaped`: title `Pick "this"` and folder `/tmp/a"b` appear escaped in the AppleScript.
    - `test_path_with_spaces_and_chinese`: stdout `"/Users/me/My Files/隧道.yml\n"` → `"/Users/me/My Files/隧道.yml"`.
    - `test_default_start`: with and without `<home>/.cloudflared`.
  - test_tunnelcfg.py (configs written in `tmp_path`, credentials JSON file created):
    - `test_reads_url_and_port`: `service: http://127.0.0.1:8123` → `NamedTunnel(path, "https://vote.example.com", 8123)`.
    - `test_localhost_and_trailing_slash`: `http://localhost:8000/` → port 8000.
    - `test_other_service_refused`: `http://192.168.1.5:8000` and `https://127.0.0.1:8000` → `TunnelConfigError` mentioning `http://127.0.0.1:`.
    - `test_core_errors_pass_through`: no `tunnel:` line → message contains "`tunnel:`"; missing credentials file → contains "credentials-file".
    - `test_missing_file`: path that does not exist → `TunnelConfigError`.

- [ ] **Step 2: Run, see them fail.** `uv run --directory console pytest tests/test_filedialog.py tests/test_tunnelcfg.py -v` → FAIL (modules missing).
- [ ] **Step 3: Implement both modules** as specified.
- [ ] **Step 4: Run, see them pass;** then `uv run --directory console pytest -q` all pass.
- [ ] **Step 5: Commit** — `git add` the four files; subject: `Console: open the system file dialog, and read a named tunnel's address and port`.

### Task 2: Settings, API and class start

**Files:**
- Modify: `console/src/simple_ars_console/settings.py`, `app.py`, `classrun.py`, `support.py`, `static/i18n/en.json`, `static/i18n/zh-TW.json` (error texts only)
- Test: `console/tests/test_app.py`, `test_classrun.py`, `test_support.py`

**Interfaces:**
- Consumes: Task 1's `choose_file`, `NoDialog`, `default_start`, `named_tunnel_info`, `NamedTunnel`, `TunnelConfigError`.
- Produces:
  - `TUNNELS = ("quick", "named", "public_url", "none")`; `Settings.tunnel_config: str = ""`; `Settings.public_port: int = 8000` (loaded only when an int in 1024–65535). Update the `assert set(TUNNELS) == …` and `SettingsBody.tunnel` literal; `SettingsBody.public_port: StrictInt | None` (400 `bad_request` outside 1024–65535). `SettingsBody` does not take `tunnel_config`.
  - `create_app(..., choose_file=filedialog.choose_file)`; `Console.dialog_open: bool`; `Console.tunnel_check: dict` = `{"ok": bool, "url": str, "port": int | None, "error": str}` (empty/`ok: False, error: ""` when no file is set), computed at console start and after each choose; included in `GET /api/state` as `"tunnel_check"`.
  - `POST /api/settings/tunnel-config/choose` (body `{}`): 409 `dialog_open` if a dialog is already open; runs `choose_file("Choose the Cloudflare tunnel config file", default_start())`; `NoDialog` → 409 `no_file_dialog`; `None` → `{"chosen": false}` and nothing changes; a path → saved as `settings.tunnel_config` (log `settings: changed tunnel_config=<file name only>`), `tunnel_check` recomputed, answer `{"chosen": true, "path": ..., "check": tunnel_check}`.
  - `fetch_cloudflared_if_needed`: also when `tunnel == "named"`.
  - `ClassRun.start`: `named` without `tunnel_config` → `ClassRunError("no_tunnel_config")`; `named_tunnel_info` failure → `ClassRunError("tunnel_config_bad", <message>)`; `named` → args `["--cloudflare-tunnel-config", path]` and fixed port = the config's port; `public_url` → args `["--public-url", url]` and fixed port = `public_port`; before each attempt with a fixed port, a port that cannot be bound on 127.0.0.1 → `ClassRunError("port_busy", "Port <n> is in use …")` (raised from `start`, so the HTTP answer is 409 with that code). `quick`/`none` unchanged (random free port). Gate (link check) runs for `named` too.
  - Error codes added to `ERROR_CODES` and both i18n files:

| code | en | zh-TW |
|---|---|---|
| `dialog_open` | A file dialog is already open. | 檔案選擇視窗已經開著。 |
| `no_file_dialog` | This computer has no file dialog the console can open. | 這台電腦沒有主控台能開啟的檔案選擇視窗。 |
| `no_tunnel_config` | Settings: "My Cloudflare named tunnel" is chosen but no config file is chosen. | 設定：選了「我的 Cloudflare 具名 tunnel」，但還沒選設定檔。 |
| `tunnel_config_bad` | The named tunnel's config file can't be used. | 具名 tunnel的設定檔無法使用。 |
| `port_busy` | The port is in use by another program. | 這個連接埠正被其他程式使用。 |

  - `support.about_text(..., tunnel, public_url, tunnel_config: str = "", public_port: int = 8000, named_host: str = "")`: tunnel line `Tunnel: named (config file: <name>, host: <host>)` / `Tunnel: public_url (address host: <host>, port <n>)`.

- [ ] **Step 1: Write the failing tests.**
  - test_app.py (an app with a fake `choose_file` returning a prepared config path, `None`, or raising `NoDialog`):
    - `test_settings_named_and_port_round_trip`: POST `{tunnel: "named"}` and `{tunnel: "public_url", public_url: "https://a.example", public_port: 8123}` saved; `public_port: 80` → 400.
    - `test_choose_saves_path_and_checks`: answer `chosen: true`, `check.ok`, `check.url == "https://vote.example.com"`, `check.port == 8000`; `settings.json` has `tunnel_config`; state `tunnel_check` the same.
    - `test_choose_cancel_changes_nothing`, `test_choose_without_dialog` (409 `no_file_dialog`), `test_choose_twice_refused` (fake that checks `con.dialog_open` / a second call while the first blocks → 409 `dialog_open`).
    - `test_tunnel_check_on_start_missing_file`: settings with a `tunnel_config` that does not exist → state `tunnel_check.ok` False with an error, no exception.
    - `test_choose_bad_config_shows_error`: chosen file with service on another host → `check.ok` False, `check.error` mentions `http://127.0.0.1:`.
    - `test_cloudflared_fetched_for_named`: as the existing quick-tunnel fetch test, with `tunnel: "named"`.
  - test_classrun.py (extend `test_tunnel_args` style with the fake Popen):
    - `test_named_args_and_port`: cmd has `--cloudflare-tunnel-config <path>` and `--port 8123` (config's port).
    - `test_public_url_uses_public_port`: `--public-url https://a.example` and `--port 8123`.
    - `test_quick_keeps_random_port`.
    - `test_class_start_named_bad_config` → `ClassRunError` code `tunnel_config_bad`; `test_named_without_config` → `no_tunnel_config`.
    - `test_class_start_port_busy`: bind a socket on 127.0.0.1:<port> first → `ClassRunError` code `port_busy`, message contains the port, set not left locked.
  - test_support.py: the two new tunnel lines; the config's folder does not appear.
- [ ] **Step 2: Run, see them fail.** `uv run --directory console pytest tests/test_app.py tests/test_classrun.py tests/test_support.py -q` → the new tests FAIL.
- [ ] **Step 3: Implement** as specified (existing patterns: `ApiError`, `log`, `con.lock` for settings; `dialog_open` set/cleared under `con.lock`, the dialog itself run outside it).
- [ ] **Step 4: Run, see them pass;** full `uv run --directory console pytest -q` passes (including `test_separation.py`, `test_i18n.py`).
- [ ] **Step 5: Commit** — subject: `Console: run a named Cloudflare tunnel with the class, and start own-address classes on a fixed port`.

### Task 3: Settings and Class pages

**Files:**
- Modify: `console/src/simple_ars_console/static/js/settings.js`, `static/js/classarea.js`, `static/i18n/en.json`, `static/i18n/zh-TW.json`, `static/console.css` (only if needed), `console/tools/ui_check.py`

**Interfaces:**
- Consumes: Task 2's settings fields, `state.tunnel_check`, `POST /api/settings/tunnel-config/choose`, error codes.
- Produces: radio order Quick Tunnel, named, public_url, none (`data-tunnel="named"`); under named: the path (text, `id="tunnel-config-path"`, "No file chosen" when empty), button `id="tunnel-config-choose"`, and the check line (`id="tunnel-config-check"`: address and port, or the error heading plus the core message as detail); under public_url: address and a number input `id="public-port"` (min 1024, max 65535). Save posts `tunnel`, `public_url`, `public_port`. Choose file… disables itself while waiting. Class tab: `class.via_named` text; the Download cloudflared box and the start block also for `named`; start errors shown with `errorText`.

New and changed keys:

| key | en | zh-TW |
|---|---|---|
| `settings.tunnel_named` | My Cloudflare named tunnel | 我的 Cloudflare 具名 tunnel |
| `settings.tunnel_named_hint` | A fixed address from your own Cloudflare tunnel. The console starts and stops the tunnel with each class. | 用你自己的 Cloudflare tunnel 提供固定網址。主控台會在每堂課開始和結束時啟動和關閉 tunnel。 |
| `settings.tunnel_config` | Config file | 設定檔 |
| `settings.tunnel_config_none` | No file chosen | 尚未選擇檔案 |
| `settings.tunnel_config_choose` | Choose file… | 選擇檔案… |
| `settings.tunnel_config_ok` | Address: {url} (port {port}) | 網址：{url}（連接埠 {port}） |
| `settings.tunnel_config_error` | This config file can't be used: | 這個設定檔無法使用： |
| `settings.tunnel_public_hint` (changed) | An address from a tunnel you run yourself. Keep it running during class and point it at http://127.0.0.1 and the port below. | 你自己執行的 tunnel 所提供的網址。上課時讓它保持執行，並指向 http://127.0.0.1 和下面的連接埠。 |
| `settings.public_port` | Port on this computer | 這台電腦的連接埠 |
| `class.via_named` | The audience joins through your named tunnel: {url} | 聽眾透過你的具名 tunnel加入：{url} |

- [ ] **Step 1: Update `ui_check.py`** (the test console gets `create_app(..., choose_file=<fake returning a config written in the scratch folder, with a credentials file>)`): Settings shows four choices in order; choose named → Choose file… → path and "Address: https://vote.example.com (port 8000)" shown; Save → `settings.json` `tunnel == "named"` and `tunnel_config` set; a second fake run returning a bad config shows the error heading; public_url with port 8123 saved; port 80 shows an error; back to Same Wi-Fi only before the class steps (the existing class steps keep running on Same Wi-Fi only). Screenshot `settings-tunnel-named` in both languages. Update the docstring.
- [ ] **Step 2: Run, see it fail.** `uv run --directory console --with playwright python tools/ui_check.py`.
- [ ] **Step 3: Implement** the pages and keys.
- [ ] **Step 4: Run, see it pass;** `uv run --directory console pytest -q` passes. Look at the screenshots in both languages.
- [ ] **Step 5: Commit** — subject: `Console: Settings offers my Cloudflare named tunnel with a file dialog, and a port for my own address`.

### Task 4: Docs

**Files:**
- Modify: `console/docs/design.md`, `console/docs/testing.md`, `console/docs/decisions.md`, `console/docs/quick-start.md`, `console/docs/quick-start.zh-TW.md`, `site/console-quick-start.html`, `site/zh-tw/console-quick-start.html`

- [ ] **Step 1: Design docs.** `design.md` (the tunnel settings part near "A settings page allows `--public-url URL` or `--no-tunnel`", and the cloudflared download part): the four choices, the file dialog per platform, the check, the fixed ports, port in use. `decisions.md`: entry C11 "Added 2026-12-15 (Samson): …" with the reason (one button like the Quick Tunnel; the system file dialog; the fixed port fixes own addresses). `testing.md`: checklist lines — choose a real config with the macOS dialog (hidden folder reachable); Windows dialog by Samson; a class with the named tunnel; port in use message.
- [ ] **Step 2: Teacher docs** (what/how only, no reasons; English only in English files, Chinese only in zh-TW files, except screen labels named as the screen shows them): the named-tunnel choice (Choose file…, the address shown; the tunnel starts and stops with the class), a link to the tunnel guide `https://github.com/samsonchen/simple-ars/blob/main/docs/tunnel-setup.md` for setting one up, one line: in the macOS dialog, ⌘⇧. shows hidden folders such as `.cloudflared`; "My own address": keep your tunnel running, point it at `http://127.0.0.1:<port>`, set the port. Remove "for example a named Cloudflare tunnel" from the "My own address" text.
- [ ] **Step 3: Check.** `grep -n "named Cloudflare tunnel" site/console-quick-start.html console/docs/quick-start.md` only finds the new choice's text; `uv run --directory console pytest -q` passes.
- [ ] **Step 3b: Site screenshot.** `console/tools/site_screens.py` shoots `#settings-tunnel` as `settings-join`; re-run it (`uv run --directory console --with playwright python tools/site_screens.py`). It needs network for the AI; if the sandbox blocks it, say so in the report and leave the screenshots for the controller.
- [ ] **Step 4: Commit** — subject: `Console docs: the named tunnel choice and the port for my own address`.
