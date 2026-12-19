# Tunnel zip import and Windows file dialog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Settings can import a named tunnel from the zip the tunnel-create script makes (into `~/.cloudflared`, made if missing, asking before replacing a different file), and on Windows the file dialog opens in front of the browser.

**Architecture:** `filedialog.choose_file` gains a `kind` ("config" or "zip") and a Windows script that shows and activates its owner window. A new pure module `tunnelzip.py` checks a zip and installs its two files. Two new console API routes use them; the page holds a token, never a path, between "this would replace a file" and Replace.

**Tech Stack:** Python 3.12, FastAPI, `zipfile`, PowerShell + WinForms (Windows dialog), plain ES modules, pytest, Playwright (`tools/ui_check.py`).

**Spec:** `console/docs/superpowers/specs/2026-12-17-tunnel-import-and-dialog-design.md`

## Global Constraints

- Work only in `console/`. No change to the core (`src/simple_ars/`, root `pyproject.toml`, `uv.lock`) or to `docs/tunnel-scripts/`.
- No `confirm()` dialogs; user text rendered with `textContent` only; UI strings in English and Traditional Chinese (Taiwan) (`static/i18n/en.json`, `zh-TW.json`), never Simplified Chinese. The UI says 中文, and "audience"/聽眾.
- Button label: **Import tunnel file (.zip)…** / **匯入 tunnel 檔案（.zip）…**.
- Zip rules: at most 1 MB (1_048_576 bytes) on disk; exactly two file entries; no `/`, `\` or `..` in either name; one `*.yml` and one `<uuid>.json` (uuid = 36 chars `[0-9a-f-]`, lowercase); the yml passes `named_tunnel_info`; the yml's `tunnel:` equals the json name's uuid; the json parses as an object with `TunnelID` equal to it.
- `~/.cloudflared` made with mode `0o700`, files written atomically with mode `0o600` (POSIX; on Windows the mode calls are harmless).
- The json's content (the tunnel secret) is never logged, returned by the API or shown. Logs name files only by name, never full paths (as the existing `settings: changed … tunnel_config=<name>` line).
- Same name + same bytes → reused silently; any different existing file → nothing written until Replace.
- One file dialog at a time (`con.dialog_open`, error `dialog_open`).
- Commit subjects in plain words for teachers; one commit per task; `git add` files by name; never push.
- Run tests with `uv run --directory console pytest`.

## Review Focus

- A zip with a third file such as `__MACOSX/._room7.yml` (macOS Archive Utility adds these when someone re-zips): rejected with the "one .yml and one .json" message, nothing written. Test in Task 2.
- Upper-case uuid in the json name or `tunnel:` value: compare case-insensitively, keep the names as given. Test in Task 2.
- `.cloudflared` exists as a plain file, or can't be written: an error message, no crash, settings unchanged. Test in Task 2/3.
- The same zip imported twice: second time no question, setting still chosen. Test in Task 3.
- A Replace token used twice, or after another import started: second use is `409 nothing_to_replace`. Test in Task 3.

---

### Task 1: File dialog: zip filter and a Windows dialog in front

**Files:**
- Modify: `console/src/simple_ars_console/filedialog.py`
- Test: `console/tests/test_filedialog.py`

**Interfaces:**
- Produces: `choose_file(title: str, start_dir: Path | None, kind: str = "config", *, platform=..., run=..., which=...) -> str | None`. `kind="config"` keeps today's filters; `kind="zip"` filters `*.zip` ("Tunnel file (*.zip)" + "All files") on Windows, zenity and kdialog (macOS keeps no filter, as today). `default_zip_start(home: Path | None = None) -> Path`: `home/"Downloads"` if it is a dir, else home.

- [ ] **Step 1: Tests**

```python
def test_windows_dialog_is_shown_in_front():
    run = Runner(stdout="C:\\x.yml\r\n")
    choose_file("Pick", Path("C:/Users/me"), platform="win32", run=run, which=both)
    s = run.calls[0][0][4]
    assert "$o.ShowInTaskbar = $true" in s and "ShowInTaskbar = $false" not in s
    assert "$o.Show()" in s and "$o.Activate()" in s and "SetForegroundWindow" in s
    assert s.index("$o.Activate()") < s.index("ShowDialog($o)")

def test_zip_filters():
    run = Runner(stdout="C:\\t.zip\r\n")
    choose_file("Pick", Path("C:/x"), "zip", platform="win32", run=run, which=both)
    assert "*.zip" in run.calls[0][0][4] and "*.yml" not in run.calls[0][0][4]
    run = Runner(stdout="/home/me/t.zip\n")
    choose_file("Pick", Path("/home/me"), "zip", platform="linux", run=run, which=lambda n: n == "zenity")
    assert any("*.zip" in a for a in run.calls[0][0])
    run = Runner(stdout="/home/me/t.zip\n")
    choose_file("Pick", Path("/home/me"), "zip", platform="linux", run=run, which=lambda n: n == "kdialog")
    assert "*.zip" in run.calls[0][0][-1]

def test_default_zip_start(tmp_path):
    assert default_zip_start(tmp_path) == tmp_path
    (tmp_path / "Downloads").mkdir()
    assert default_zip_start(tmp_path) == tmp_path / "Downloads"
```

Update `test_windows_command` only if its asserted parts change (keep `OpenFileDialog`, `TopMost`, `*.yml;*.yaml`, `UTF8`).

- [ ] **Step 2:** `uv run --directory console pytest tests/test_filedialog.py -q` → the three new tests fail.
- [ ] **Step 3: Implement.** Windows owner form: `TopMost = $true`, `ShowInTaskbar = $true`, `FormBorderStyle = 'None'`, `Opacity = 0`, `Size` 1×1, `StartPosition = 'CenterScreen'`, then `$o.Show(); $o.Activate()`, then a foreground call through `Add-Type` P/Invoke on `user32.dll` (`GetForegroundWindow`, `GetWindowThreadProcessId`, `AttachThreadInput`, `SetForegroundWindow`, `BringWindowToTop`): attach this thread to the foreground window's thread, `SetForegroundWindow($o.Handle)`, detach. Wrap the P/Invoke part in `try { } catch { }` so a refusal still opens the dialog. Then `ShowDialog($o)`. Filters come from a dict by `kind`.
- [ ] **Step 4:** the test file passes; `uv run --directory console pytest -q` passes.
- [ ] **Step 5: Commit** `Windows: the file dialog opens in front of the browser, with a taskbar button`.

### Task 2: Check and install a tunnel zip

**Files:**
- Create: `console/src/simple_ars_console/tunnelzip.py`
- Test: `console/tests/test_tunnelzip.py`

**Interfaces:**
- Produces:
  - `class TunnelZipError(Exception)` — `str(e)` is a plain English reason for the page (detail of error `bad_tunnel_zip`).
  - `@dataclass(frozen=True) class TunnelZip: yml_name: str; yml: bytes; json_name: str; json: bytes; host: str; port: int` (`host` = the yml's hostname; `repr` must not include `json` content: `field(repr=False)`).
  - `read_zip(path: Path) -> TunnelZip` — all checks in Global Constraints; the yml check runs `tunnelcfg.named_tunnel_info` on a temp copy (in a `TemporaryDirectory`, with the json beside it is not needed: no `credentials-file` line).
  - `differing(z: TunnelZip, dest: Path) -> list[str]` — names of files in `dest` that exist with other bytes.
  - `install(z: TunnelZip, dest: Path) -> Path` — makes `dest` (0o700) if missing, writes both files atomically (temp file in `dest`, `os.replace`), `chmod 0o600`, returns the yml path. Raises `TunnelZipError` when `dest` is not a folder or can't be written ("Can't write to <dest>: …" with the OS reason).

- [ ] **Step 1: Tests** (a helper `make_zip(tmp_path, files: dict[str, bytes]) -> Path`; a good set = `room7.example.site.yml` with `tunnel: <ID>`, ingress `room7.example.site` → `http://127.0.0.1:8000`, and `<ID>.json` = `{"AccountTag":"a","TunnelSecret":"s3cret","TunnelID":"<ID>"}`):

```python
def test_reads_good_zip(tmp_path):
    z = read_zip(good_zip(tmp_path))
    assert (z.yml_name, z.json_name, z.host, z.port) == ("room7.example.site.yml", f"{ID}.json", "room7.example.site", 8000)
    assert "s3cret" not in repr(z)

@pytest.mark.parametrize("files, words", [
    ({"a.yml": YML}, "one .yml and one .json"),
    ({"a.yml": YML, f"{ID}.json": JSON, "__MACOSX/._a.yml": b"x"}, "one .yml and one .json"),
    ({"x/a.yml": YML, f"{ID}.json": JSON}, "one .yml and one .json"),
    ({"a.yml": YML, "cred.json": JSON}, "one .yml and one .json"),
    ({"a.yml": YML.replace(ID.encode(), OTHER.encode()), f"{ID}.json": JSON}, "does not match"),
    ({"a.yml": YML, f"{ID}.json": b"not json"}, "json"),
    ({"a.yml": b"tunnel: x\n", f"{ID}.json": JSON}, "ingress"),
])
def test_rejects(tmp_path, files, words): ...  # TunnelZipError with `words` in str(e)

def test_rejects_not_a_zip_and_too_big(tmp_path): ...  # a text file named .zip; a 1_048_577-byte file
def test_upper_case_id_matches(tmp_path): ...
def test_install_makes_missing_folder(tmp_path):
    dest = tmp_path / ".cloudflared"
    p = install(read_zip(good_zip(tmp_path)), dest)
    assert p == dest / "room7.example.site.yml" and (dest / f"{ID}.json").read_bytes() == JSON
    if os.name == "posix":
        assert stat.S_IMODE(dest.stat().st_mode) == 0o700 and stat.S_IMODE(p.stat().st_mode) == 0o600
def test_differing(tmp_path): ...  # none → []; same bytes → []; changed yml → ["room7.example.site.yml"]
def test_install_into_a_file_fails_cleanly(tmp_path): ...  # dest is a file → TunnelZipError("Can't write to …")
```

- [ ] **Step 2:** run, fail (module missing).
- [ ] **Step 3:** implement with `zipfile.ZipFile` (`BadZipFile` → "This file is not a zip."; check `os.path.getsize` first). Directory entries (names ending `/`) count as entries.
- [ ] **Step 4:** pass; full console suite passes.
- [ ] **Step 5: Commit** `Check and install a named tunnel's zip into the .cloudflared folder`.

### Task 3: API routes for import and Replace

**Files:**
- Modify: `console/src/simple_ars_console/app.py` (next to `/api/settings/tunnel-config/choose`, and `Console.__init__` for `pending_import`)
- Test: `console/tests/test_app.py` (named tunnel section)

**Interfaces:**
- Consumes: `choose_file(title, start, "zip")`, `default_zip_start()`, `read_zip`, `differing`, `install` (Tasks 1–2).
- Produces:
  - `POST /api/settings/tunnel-config/import` `{}` → `{"chosen": false}` (cancel) | `{"imported": true, "path": str, "check": {...}}` | `{"replace": ["room7.example.site.yml", ...], "token": str}`. Errors: `409 dialog_open`, `409 no_file_dialog`, `400 bad_tunnel_zip` (detail = `str(TunnelZipError)`).
  - `POST /api/settings/tunnel-config/import/replace` `{"token": str, "replace": bool}` → `replace: true`: same body as imported; `replace: false`: `{"imported": false}`. Unknown or used token → `409 nothing_to_replace`.
  - Destination: `Path.home() / ".cloudflared"` read at call time (tests set `HOME`/`USERPROFILE` with monkeypatch).
  - After install: settings `tunnel = "named"`, `tunnel_config = str(yml path)`, saved, `tunnel_check` recomputed (same as choose). Log: `settings: imported tunnel room7.example.site.yml` (+ `, replaced` when it was). The dialog title: `"Choose the tunnel file (.zip)"`.
  - `con.pending_import: tuple[str, TunnelZip] | None` — one at a time; a new import call clears it; token = `secrets.token_urlsafe(16)`, compared with `hmac.compare_digest`.

- [ ] **Step 1: Tests** (use `dialog_client(data, chooser)`; `chooser = lambda title, start, kind="config": str(zip_path)`; build zips with the Task 2 helper, put it in a shared `tests/tunnelzip_util.py` if both files need it):

```python
def test_import_into_missing_cloudflared(tmp_path, data, monkeypatch): ...
    # HOME=tmp_path/home (no .cloudflared) → imported true, file exists, settings tunnel=named, check ok url https://room7.example.site
    # chooser saw kind == "zip" and title "Choose the tunnel file (.zip)"; console.log has "imported tunnel room7.example.site.yml"
    # and neither "s3cret" nor str(tmp_path)
def test_import_same_zip_twice_does_not_ask(...)
def test_import_different_file_asks_then_replace(...)  # first {"replace": [...], "token"}; file unchanged; replace true → new bytes
def test_import_cancel_replace_writes_nothing(...)     # replace false → {"imported": false}; old bytes kept; settings unchanged
def test_replace_token_works_once(...)                 # second use → 409 nothing_to_replace; wrong token → 409
def test_import_bad_zip(...)                           # 400 bad_tunnel_zip, detail has the reason, settings unchanged
def test_import_cancel_dialog(...)                     # {"chosen": false}
def test_import_when_cloudflared_is_a_file(...)        # 400 bad_tunnel_zip "Can't write to"
```

- [ ] **Step 2:** fail. **Step 3:** implement; reuse the `dialog_open` guard as in `choose_tunnel_config` (extract a small helper if both routes need it). **Step 4:** pass; full suite passes.
- [ ] **Step 5: Commit** `Settings: import a named tunnel from its zip file`.

### Task 4: Settings page: the Import button and the Replace question

**Files:**
- Modify: `console/src/simple_ars_console/static/js/settings.js` (tunnel card), `static/i18n/en.json`, `static/i18n/zh-TW.json`, `console/tools/ui_check.py`
- Test: `console/tests/test_i18n.py` (existing key-parity tests must pass), browser check

**Interfaces:**
- Consumes: Task 3 routes.
- New i18n keys (en / zh-TW, exact):
  - `settings.tunnel_import`: "Import tunnel file (.zip)…" / "匯入 tunnel 檔案（.zip）…"
  - `settings.tunnel_import_hint`: "Got a tunnel zip? Import it here. The console puts its files in the .cloudflared folder for you." / "拿到 tunnel 的 zip 檔嗎？在這裡匯入，主控台會幫你把檔案放進 .cloudflared 資料夾。"
  - `settings.tunnel_import_replace`: "{files} is already in the .cloudflared folder and is different. Replace it?" / "{files} 已經在 .cloudflared 資料夾裡，而且內容不同。要取代嗎？"
  - `settings.tunnel_import_replace_yes`: "Replace" / "取代"; `settings.tunnel_import_replace_no`: "Cancel" / "取消"
  - `settings.tunnel_imported`: "Imported {file}." / "已匯入 {file}。"
  - `error.bad_tunnel_zip`: "This zip is not a tunnel file." / "這個 zip 不是 tunnel 檔案。"
  - `error.nothing_to_replace`: "There is nothing to replace any more. Import the file again." / "已經沒有要取代的檔案，請重新匯入。"
- The button sits beside **Choose file…** (`id="tunnel-config-import"`), enabled only when the named radio is chosen, disabled while a request runs. The Replace question shows in the tunnel card (`id="tunnel-import-replace"`, buttons `tunnel-import-replace-yes` / `-no`), file names joined with " and " / "和". After success: `S.refresh()` and the `tunnel-message` slot says `settings.tunnel_imported`.

- [ ] **Step 1:** extend `tools/ui_check.py`: a fake chooser that returns a zip by `kind`; set `HOME` for the console process to a scratch folder; check: import a good zip → path line shows `room7.example.site.yml` and the check line shows the address; import a changed zip → `#tunnel-import-replace` visible → Cancel → gone, file unchanged; again → Replace → message "Imported …"; a bad zip → error text contains "This zip is not a tunnel file."
- [ ] **Step 2:** implement settings.js + i18n. **Step 3:** `uv run --directory console pytest -q` and `uv run --directory console --with playwright python tools/ui_check.py` pass; look at a screenshot of the tunnel card in both languages.
- [ ] **Step 4: Commit** `Settings page: Import tunnel file (.zip) button, with a question before replacing a different file`.

### Task 5: Docs

**Files:**
- Modify: `console/docs/quick-start.md`, `console/docs/quick-start.zh-TW.md`, `site/console-quick-start.html`, `site/zh-tw/console-quick-start.html`, `console/docs/decisions.md` (new row C13, "Added 2026-12-17 (Samson)"), `console/CHANGELOG.md` (`## Unreleased`: Added — import; Fixed — Windows dialog in front)

- [ ] **Step 1:** In each quick start, under **My Cloudflare named tunnel**: "If you were given a tunnel zip, press **Import tunnel file (.zip)…** and choose it; the console puts its files in the `.cloudflared` folder (it makes the folder if needed) and chooses the config file. Importing again asks before replacing a different file." (zh-TW wording in the same plain style, labels as on screen.) Keep the ⌘⇧. tip for Choose file…. Manuals say what and how, not why.
- [ ] **Step 2:** C13 records: zip rules (two files, id match, 1 MB), `~/.cloudflared` made 0700 and files 0600, same bytes reused, different → Replace/Cancel, token not path, secret never logged.
- [ ] **Step 3:** `uv run --directory console pytest -q` (separation and doc tests) passes.
- [ ] **Step 4: Commit** `Console docs: importing a named tunnel's zip`.

### After the tasks

Hand Samson a Windows test list: both buttons open the dialog in front of the browser (Edge and Chrome); with no `.cloudflared` folder, import makes it and the class starts on the named tunnel; importing the same zip again asks nothing; a changed zip asks Replace.
