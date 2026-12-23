"""Browser check of the console page, in English and Traditional Chinese.

Runs the real console in this process on a free port with a fresh data folder and a fake AI (no network), then
drives the page with Chromium: switch language (saved in settings.json, kept after a reload), create a set, add
a choice question with a picture, a select-all question with two correct answers, an info page with text and one
with a picture, see a check error in both languages, export, import, write a new set with the
(fake) AI and accept it, preview a proposal with a select-all question and an info page, convert an attached quiz sheet PDF (the preview shows the cut-out pictures) and accept it, change a set with AI from Question sets (and from the editor) and accept it, choose the AI in Settings (API fields, No AI, an AI that is not ready), see the no-AI
note, choose the tunnel in Settings (my Cloudflare named tunnel with a fake file dialog: good and bad config file;
my own address with a port; Pinggy Free and Pinggy Pro with its masked access token field and an agent's allow-list), the PowerPoint section (this system's view, then Windows with a stand-in registry
and Linux), start a class on the same Wi-Fi (no tunnel, no AI) and stop it,
and take a screenshot of each area in both languages. It also checks the welcome card on a first start (language, then the sample question sets, shown whenever there are no sets: Add the samples).
Prints OK per step and the screenshot folder at the end.

    uv run --directory console --with playwright python tools/ui_check.py
"""
from __future__ import annotations

import json
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import os
import zipfile
from pathlib import Path

import httpx
import uvicorn
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from simple_ars_console.aidetect import AiStatus
from simple_ars_console import sources
from simple_ars_console.aiq import Attachment, Proposals
from simple_ars_console.app import create_app
from simple_ars_console import app as app_module
from simple_ars_console import powerpoint as pp_mod
from simple_ars_console import trash as trash_mod
from simple_ars_console.sets import SetStore
from simple_ars_console.settings import read_env

BIN = {"mac": "Trash", "windows": "Recycle Bin"}.get(trash_mod.kind(), "trash")  # the page's word for this system

# This check writes sets straight to disk (as a sync client would) and waits for the page: the list of sets
# is read again after 1 s here instead of 10 s, so those waits stay short.
app_module.SETS_CACHE_SECONDS = 1.0

AI = {"available": ["claude"]}

# The PowerPoint add-in's manifest as the website would send it (the Windows view's Add downloads it).
PP_MANIFEST = (f'<?xml version="1.0" encoding="UTF-8"?>\n<OfficeApp xmlns="http://schemas.microsoft.com/office/appforoffice/1.1">'
               f'<Id>{pp_mod.ADDIN_ID}</Id><DefaultSettings><SourceLocation DefaultValue="{pp_mod.HOME_URL}addin/index.html"/>'
               f'</DefaultSettings></OfficeApp>\n').encode("utf-8")

PROPOSAL = """title: Plants review
language: en
questions:
  - id: q1
    type: choice
    title: Where does photosynthesis happen?
    options: [Roots, Leaves, Flowers]
    answer: 2
  - id: q2
    type: text
    title: One word for a plant cell?
"""

COMMENTED = """# A hand-written file
title: Hand made  # with a comment
code: "1234"
language: en
questions:
  - id: q1
    type: choice
    title: Yes or no?
    options: ["Yes", "No"]
"""


async def fake_detect(env, api=None):
    available = list(AI["available"])
    missing = [n for n in ("claude", "antigravity", "codex", "anthropic") if n not in available]
    return AiStatus(chosen=available[0] if available else "none", available=available, missing=missing)


CHANGED = PROPOSAL.replace("title: Plants review", "title: Plants review, changed") + """  - id: q3
    type: choice
    title: What do roots take in?
    options: [Water, Light]
    answer: 1
"""


SHEET_PROPOSAL = """title: Circuits sheet
language: en
questions:
  - id: q1
    type: choice
    title: How many resistors are in the circuit?
    image: figures/circuits/q1.png
    options: ["1", "2", "3"]
    answer: 2
  - id: q2
    type: choice
    title: Which bar is tallest?
    options:
      - {text: "Left", image: figures/circuits/q2-a.png}
      - {text: "Right", image: figures/circuits/q2-b.png}
  - id: sheet
    type: page
    title: The whole sheet
    image: figures/circuits/sheet.png
"""

# The quiz sheet the check attaches: an A4 page (595 x 842 points) with a red figure and two blue bars.
SHEET_FIGURES = {"q1": (150, 200, 350, 400), "q2-a": (100, 560, 200, 760), "q2-b": (300, 600, 400, 760),
                 "sheet": (20, 20, 575, 822)}  # the last one is the info page's picture


def make_sheet(path: Path) -> None:
    from PIL import ImageDraw
    im = Image.new("RGB", (595, 842), "white")
    d = ImageDraw.Draw(im)
    d.text((40, 40), "Quiz sheet", fill="black")
    d.text((40, 170), "1. How many resistors are in the circuit?", fill="black")
    x0, y0, x1, y1 = SHEET_FIGURES["q1"]
    d.rectangle((x0, y0, x1, y1), outline=(220, 0, 0), width=4)
    d.line((x0 + 40, y0 + 60, x0 + 60, y0 + 48, x0 + 80, y0 + 72, x0 + 100, y0 + 60), fill=(220, 0, 0), width=4)
    d.text((40, 520), "2. Which bar is tallest?", fill="black")
    for key in ("q2-a", "q2-b"):
        d.rectangle(SHEET_FIGURES[key], fill=(0, 60, 220))
    d.rectangle(SHEET_FIGURES["sheet"], outline=(0, 0, 0), width=2)
    im.save(path, format="PDF", resolution=72)


def sheet_answer(text: str) -> dict:
    m = re.search(r"Page 1: .*?(\d+) x (\d+) pixels", text)
    w, h = int(m.group(1)), int(m.group(2))
    s = h / 842
    embed = [{"path": f"figures/circuits/{k}.png", "page": 1, "box": [round(v * s) for v in box]}
             for k, box in SHEET_FIGURES.items()]
    return {"summary": "Two questions from the sheet, with their figures cut out.", "proposal_yaml": SHEET_PROPOSAL,
            "embed": embed}


MIXED = """title: Break and primes
language: en
questions:
  - id: q1
    type: choice
    title: Which numbers are prime?
    options: ["2", "4", "5", "9"]
    answer: [1, "5"]
  - id: break
    type: page
    title: Coffee break
    text: |-
      Back at 10:30
      - get a coffee
      - stretch
"""


def fake_call_ai(text, attachments):
    time.sleep(0.5)
    if "break page" in text:
        return {"summary": "A select-all question and an info page.", "proposal_yaml": MIXED, "embed": []}
    if attachments and "Convert this quiz sheet" in text:
        return sheet_answer(text)
    if "Mode: modify" in text:
        return {"summary": "Added a question about roots.", "proposal_yaml": CHANGED, "embed": []}
    return {"summary": "Two questions about plants.", "proposal_yaml": PROPOSAL, "embed": []}


fake_call_ai.supports_attachments = True


DIALOG = {"path": None, "zip": None, "folder": None}
OPENED_DIRS: list[list[str] | str] = []  # what Open folder would have run (one command line on Windows)


def fake_choose_file(title, start_dir, kind="config"):
    return DIALOG["zip"] if kind == "zip" else DIALOG["path"]


def fake_choose_folder(title, start_dir):
    return DIALOG["folder"]


def titled(store: SetStore, title: str) -> str | None:
    """The id of the set with this title (reads every set file), or None."""
    for sid in store.all_sets():
        try:
            if store.get(sid).get("title") == title:
                return sid
        except Exception:
            continue
    return None


def write_tunnel_config(folder: Path, name: str, good: bool) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    creds = folder / "cred.json"
    creds.write_text("{}", encoding="utf-8")
    lines = ["tunnel: abc", f"credentials-file: {creds}", "ingress:"]
    if good:
        lines += ["  - hostname: vote.example.com", "    service: http://127.0.0.1:8000"]
    else:
        lines += ["  - hostname: vote.example.com", "    service: http://192.168.1.5:8000"]
    lines.append("  - service: http_status:404")
    path = folder / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


trashed: list[Path] = []  # what the console moved to the (fake) trash


class Steps:
    def __init__(self, shots: Path):
        self.shots = shots
        self.n = 0

    def ok(self, text: str) -> None:
        self.n += 1
        print(f"OK   {self.n:2d} {text}", flush=True)

    def shot(self, page, name: str) -> None:
        page.screenshot(path=str(self.shots / f"{name}.png"), full_page=True)

    def shot_of(self, locator, name: str) -> None:
        locator.screenshot(path=str(self.shots / f"{name}.png"))


def keep_browsers() -> None:
    """Playwright looks for its browsers under HOME, which the checks change to a scratch folder: name the real
    place first (macOS, Linux; Windows uses LOCALAPPDATA, which the checks leave alone)."""
    if sys.platform == "darwin":
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / "Library/Caches/ms-playwright"))
    elif sys.platform.startswith("linux"):
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache/ms-playwright"))
    elif os.environ.get("LOCALAPPDATA"):
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path(os.environ["LOCALAPPDATA"]) / "ms-playwright"))


def start_console(data: Path):
    """Another console on its own empty data folder (real sample folder). Returns (base, stop function)."""
    data.mkdir(parents=True, exist_ok=True)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    store = SetStore(data)
    app = create_app(data, detect=fake_detect, proposals=Proposals(store, fake_call_ai), port=port)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            if httpx.get(base + "/api/healthz", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)

    def stop() -> None:
        app.state.console.classrun.shutdown()
        server.should_exit = True
        thread.join(timeout=10)
    return base, stop


class _FakeRegistry:
    """The Windows registry's add-in values, for the PowerPoint section's Windows view on any system."""

    def __init__(self):
        self.data: dict[str, str] = {}

    def values(self):
        return dict(self.data)

    def set(self, name, value):
        self.data[name] = value

    def delete(self, name):
        self.data.pop(name, None)


TOKEN = "fakeUiToken7"  # a placeholder, never a real Pinggy token


def check_pinggy(page, base: str, data: Path, steps, area, lang) -> None:
    """Pinggy Free and Pinggy Pro in Settings: the masked token field, its hint and guide link, a pasted dashboard
    command, a refused token in both languages, Remove, the Class tab's note, and the allow-list."""
    expect(page.locator('input[data-tunnel="pinggy"]')).to_have_count(1)
    expect(page.locator("#pinggy-token")).to_be_disabled()
    page.check('input[data-tunnel="pinggy"]')
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["tunnel"] == "pinggy"
    area("class")
    expect(page.locator(".class-line-text").first).to_have_text(
        "The audience joins through Pinggy Free (a new address each class).")
    area("settings")
    page.check('input[data-tunnel="pinggy-pro"]')
    token = page.locator("#pinggy-token")
    expect(token).to_be_enabled()
    assert token.get_attribute("type") == "password"
    pro = page.locator("#pinggy-pro-part")
    expect(pro).to_contain_text("Pinggy Pro access token")
    expect(pro).to_contain_text("The code before @pro.pinggy.io in your Pinggy dashboard command.")
    guide = page.locator("#pinggy-guide")
    assert guide.get_attribute("href").endswith("/docs/user-manual.md#pinggy-pro"), guide.get_attribute("href")
    assert guide.get_attribute("target") == "_blank"
    token.fill("tok en")
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("This is not a Pinggy Pro access token.")
    expect(page.locator("#tunnel-message")).to_contain_text("the code before @pro.pinggy.io")
    assert "SIMPLE_ARS_PINGGY_TOKEN" not in read_env(data)
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-pinggy-bad-en")
    lang("zh-TW")
    area("settings")
    page.check('input[data-tunnel="pinggy-pro"]')
    expect(page.locator("#pinggy-pro-part")).to_contain_text("Pinggy Pro 存取權杖")
    assert page.locator("#pinggy-guide").get_attribute("href").endswith("/docs/user-manual.zh-TW.md#pinggy-pro")
    page.fill("#pinggy-token", "a@b")
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("這不是 Pinggy Pro 存取權杖。")
    expect(page.locator("#tunnel-message")).not_to_contain_text("letters")  # no English rule in the Chinese page
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-pinggy-bad-zh-TW")
    lang("en")
    area("settings")
    page.check('input[data-tunnel="pinggy-pro"]')
    expect(page.locator("#pinggy-token")).to_have_value("a@b")  # the draft keeps what was typed
    page.fill("#pinggy-token", "")
    page.click("#tunnel-save")  # Pro without a token can be chosen; a class can't start
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    area("class")
    expect(page.locator("#class-needs-token")).to_have_text("Enter your Pinggy Pro access token in Settings first.")
    expect(page.locator("#class-start")).to_be_disabled()
    area("settings")
    expect(page.locator('input[data-tunnel="pinggy-pro"]')).to_be_checked()
    page.fill("#pinggy-token", f"ssh -p 443 -R0:localhost:8000 -o StrictHostKeyChecking=no {TOKEN}@pro.pinggy.io")
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    assert read_env(data)["SIMPLE_ARS_PINGGY_TOKEN"] == TOKEN  # only the token, from the pasted command
    assert TOKEN not in (data / "settings.json").read_text(encoding="utf-8")
    expect(page.locator("#pinggy-token")).to_have_value("")  # never shown again
    expect(page.locator("#pinggy-token")).to_have_attribute("placeholder", "A token is saved")
    expect(page.locator("#pinggy-token-saved")).to_have_text("A token is saved. Type a new one to replace it.")
    assert TOKEN not in page.content()
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-pinggy-pro-en")
    area("class")
    expect(page.locator("#class-needs-token")).to_have_count(0)
    expect(page.locator(".class-line-text").first).to_have_text("The audience joins through your Pinggy Pro address.")
    area("settings")
    page.click("#pinggy-token-remove")
    expect(page.locator("#tunnel-message")).to_contain_text("Token removed.")
    assert "SIMPLE_ARS_PINGGY_TOKEN" not in read_env(data)
    expect(page.locator("#pinggy-token-remove")).to_have_count(0)
    steps.ok("settings: Pinggy Free and Pro; the token field is masked, links to the guide, takes a pasted command, "
             "refuses a bad token in both languages, Remove; the Class tab asks for a token")
    # an agent's allow-list: the menu offers only those tunnels
    console = _console_of(base)
    console.allowed_override = ["pinggy", "none"]
    page.reload()
    area("settings")
    radios = page.locator('#settings-tunnel input[name="tunnel"]')
    expect(radios).to_have_count(2)  # once the page has the new state
    assert [radios.nth(i).get_attribute("value") for i in range(radios.count())] == ["pinggy", "none"]
    r = httpx.post(base + "/api/settings", json={"tunnel": "quick"}, headers={"X-Console": "1"})
    assert r.status_code == 400 and r.json()["error"] == "tunnel_not_allowed", r.text
    console.allowed_override = None
    page.reload()
    area("settings")
    expect(radios).to_have_count(6)
    page.check('input[data-tunnel="none"]')
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    steps.ok("settings: with an allow-list only the allowed tunnels are offered, and others are refused")


CONSOLES: dict[str, object] = {}  # base address -> the Console object, for steps that set what an agent would


def _console_of(base: str):
    return CONSOLES[base]


def check_powerpoint(page, data: Path, steps, area, lang) -> None:
    def reopen() -> None:
        area("about")
        area("settings")

    section = page.locator("#settings-powerpoint")
    real = pp_mod.platform_name()
    reopen()
    if real == "mac":
        expect(section).to_be_visible()
        expect(section.locator("h3")).to_have_text("PowerPoint")
        link = page.locator("#powerpoint-mac")
        expect(link).to_have_text("How to add simple-ars to PowerPoint")
        expect(link).to_have_attribute("href", pp_mod.HOME_URL + "#mac")
        expect(link).to_have_attribute("target", "_blank")
        expect(link).to_have_attribute("rel", "noopener")
        expect(page.locator("#powerpoint-link-hint")).to_contain_text("Presenter page (other device)")
        expect(page.locator("#powerpoint-add")).to_have_count(0)
        steps.shot_of(section, "settings-powerpoint-mac-en")
        lang("zh-TW")
        area("settings")
        expect(page.locator("#powerpoint-mac")).to_have_text("如何把 simple-ars 加到 PowerPoint")
        expect(page.locator("#powerpoint-mac")).to_have_attribute("href", pp_mod.HOME_URL + "zh-tw/#mac")
        expect(page.locator("#powerpoint-link-hint")).to_contain_text("簡報者頁面（其他裝置）")
        steps.shot_of(section, "settings-powerpoint-mac-zh-TW")
        lang("en")
        area("settings")
        steps.ok("settings: PowerPoint on a Mac: How to add simple-ars to PowerPoint opens the Mac steps (zh-tw/#mac in 中文)")
    elif real == "other":
        expect(section).to_be_hidden()
        steps.ok("settings: no PowerPoint section on this system")

    saved = {n: getattr(pp_mod, n) for n in ("platform_name", "Registry", "powerpoint_running", "fetch_manifest")}
    reg = _FakeRegistry()
    fake = {"running": False, "fetch": lambda url: PP_MANIFEST}
    pp_mod.platform_name = lambda platform=None: "windows"
    pp_mod.Registry = lambda: reg
    pp_mod.powerpoint_running = lambda **kw: fake["running"]
    pp_mod.fetch_manifest = lambda url: fake["fetch"](url)
    try:
        reopen()
        expect(section).to_be_visible()
        expect(page.locator("#powerpoint-status")).to_have_text("Not added to PowerPoint")
        expect(page.locator("#powerpoint-add")).to_have_text("Add simple-ars to PowerPoint")
        expect(page.locator("#powerpoint-remove")).to_be_disabled()
        expect(page.locator("#powerpoint-mac")).to_have_count(0)
        expect(page.locator("#powerpoint-link-hint")).to_contain_text('"Presenter page (other device)" on the Class tab')
        steps.shot_of(section, "settings-powerpoint-windows-en")

        def down(url):
            raise pp_mod.PowerPointError("network", "no route to host")
        fake["fetch"] = down
        page.click("#powerpoint-add")
        expect(page.locator("#powerpoint-message")).to_contain_text("could not be downloaded")
        expect(page.locator("#powerpoint-status")).to_have_text("Not added to PowerPoint")
        assert reg.data == {} and not (data / "powerpoint").exists()
        fake["fetch"] = lambda url: b"<html>not found"
        page.click("#powerpoint-add")
        expect(page.locator("#powerpoint-message")).to_contain_text("not a valid add-in manifest")
        assert reg.data == {}
        steps.ok("settings: PowerPoint on Windows: a failed download or a bad file says so and changes nothing")

        fake["fetch"] = lambda url: PP_MANIFEST
        fake["running"] = True
        page.click("#powerpoint-add")
        expect(page.locator("#powerpoint-status")).to_have_text("Added to PowerPoint")
        expect(page.locator("#powerpoint-message")).to_contain_text("Developer Add-ins")
        expect(page.locator("#powerpoint-restart")).to_contain_text("Quit PowerPoint and start it again")
        path = (data / "powerpoint" / "manifest.xml").resolve()  # registered by its absolute path
        assert path.read_bytes() == PP_MANIFEST and reg.data == {str(path): str(path)}, reg.data
        expect(page.locator("#powerpoint-remove")).to_be_enabled()
        steps.shot_of(section, "settings-powerpoint-windows-added-en")
        lang("zh-TW")
        area("settings")
        expect(page.locator("#powerpoint-status")).to_have_text("已加到 PowerPoint")
        expect(page.locator("#powerpoint-remove")).to_have_text("從 PowerPoint 移除")
        steps.shot_of(section, "settings-powerpoint-windows-added-zh-TW")
        lang("en")
        area("settings")
        fake["running"] = False
        page.click("#powerpoint-remove")
        expect(page.locator("#powerpoint-status")).to_have_text("Not added to PowerPoint")
        expect(page.locator("#powerpoint-restart")).to_have_count(0)
        assert reg.data == {} and not path.exists()
        steps.ok("settings: PowerPoint on Windows: Add writes the manifest and registers it (restart note while PowerPoint is open); Remove takes it away")

        pp_mod.platform_name = lambda platform=None: "other"
        reopen()
        expect(section).to_be_hidden()
        steps.ok("settings: no PowerPoint section on Linux")
    finally:
        for name, value in saved.items():
            setattr(pp_mod, name, value)
        reopen()


def run(page, base: str, data: Path, scratch: Path, steps: Steps, context, store: SetStore) -> None:

    def lang(code: str) -> None:
        page.select_option("#language", code)
        expect(page.locator("html")).to_have_attribute("lang", code)

    def area(name: str) -> None:
        page.click(f'nav.tabs button[data-area="{name}"]')
        expect(page.locator("#area")).to_have_attribute("data-area", name)

    def saved_language(want: str) -> None:
        """The page shows the new language at once and saves it a moment later: wait for the save."""
        got = None
        for _ in range(50):
            try:
                got = json.loads((data / "settings.json").read_text(encoding="utf-8")).get("ui_language")
            except PermissionError:  # Windows: the console is replacing the file right now
                got = None
            if got == want:
                return
            page.wait_for_timeout(100)
        raise AssertionError(f"settings.json ui_language is {got!r}, not {want!r}")

    def act(row, name: str) -> None:
        """Click a row action; the ones that live in the row's ⋯ menu need the menu opened first."""
        target = row.locator(f'[data-act="{name}"]')
        if not target.is_visible():
            row.locator('[data-act="more"]').click()
        target.click()

    def open_q(card) -> None:
        """Open a question in the set editor (a question shows as one line until it is opened)."""
        toggle = card.locator(".q-toggle")
        if toggle.get_attribute("aria-expanded") != "true":
            toggle.click()
        expect(card.locator(".q-toggle")).to_have_attribute("aria-expanded", "true")

    def pick_set(title: str, stem: str | None = None) -> None:
        """Choose a set in the Class tab's set picker: open it, search for the title, click the set."""
        page.click("#class-set")
        expect(page.locator("#class-set-search")).to_be_focused()
        page.fill("#class-set-search", title)
        rows = page.locator('#class-set-list [data-kind="set"]')
        (rows.and_(page.locator(f'[data-value="{stem}"]')) if stem else rows.filter(has_text=title).first).click()
        expect(page.locator("#class-set-list")).to_be_hidden()

    def run_actions(row, shown: list[str], in_menu: list[str]) -> None:
        """A Results row's visible action buttons and the items of its ⋯ menu."""
        expect(row.locator(".row-actions > button")).to_have_text(shown)
        expect(row.locator(".row-actions .menu [data-act]")).to_have_text(in_menu)

    def import_file(path) -> None:
        if not page.locator("#import-file").count():
            page.click("#sets-import-open")
        page.set_input_files("#import-file", str(path))

    def new_set(title: str) -> None:
        if not page.locator("#new-set-title").is_visible():
            page.click("#sets-new-open")
        page.fill("#new-set-title", title)
        page.click("#new-set-create")

    # -- welcome card ---------------------------------------------------------------------------------------
    page.goto(base + "/")
    expect(page.locator("#welcome .welcome")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page.locator('#welcome button[data-lang="en"]')).to_have_class("primary")
    expect(page.locator('#welcome button[data-lang="zh-TW"]')).to_have_text("中文")
    steps.shot(page, "welcome-language-en")
    steps.ok("welcome card asks the language, English is the primary button (browser language en-US)")
    page.click('#welcome button[data-lang="zh-TW"]')
    expect(page.locator("h1")).to_have_text("simple-ars 主控台")
    saved_language("zh-TW")
    expect(page.locator("#welcome-add")).to_have_text("加入範例")
    expect(page.locator("#welcome button")).to_have_count(1)
    steps.shot(page, "welcome-samples-zh-TW")
    steps.ok("中文 saved from the card; the card now offers the samples in Chinese")
    options = page.locator("#language option").all_text_contents()
    assert options == ["English", "中文"], options
    steps.ok("language menu says English and 中文")
    page.reload()
    expect(page.locator("h1")).to_have_text("simple-ars 主控台")
    expect(page.locator("#welcome-add")).to_be_visible()
    steps.ok("the samples offer stays while there are no sets, also after a reload")

    # -- language -------------------------------------------------------------------------------------------
    expect(page.locator("html")).to_have_attribute("lang", "zh-TW")
    steps.ok("page opens in the saved language (中文)")
    lang("en")
    lang("zh-TW")
    expect(page.locator("h1")).to_have_text("simple-ars 主控台")
    saved_language("zh-TW")
    page.reload()
    expect(page.locator("html")).to_have_attribute("lang", "zh-TW")
    expect(page.locator("h1")).to_have_text("simple-ars 主控台")
    steps.ok("language menu: 中文 saved in settings.json and kept after a reload")
    lang("en")
    saved_language("en")
    steps.ok("language menu: back to English")

    # -- create a set and add a choice question with a picture -------------------------------------------------
    area("sets")
    new_set("Week 1 review")
    expect(page.locator("#editor-save")).to_be_visible()
    stem = "Week 1 review"  # a set the console makes is named after its title
    assert store.yaml_path(stem).is_file()
    expect(page.locator("#welcome .welcome")).to_have_count(0)
    steps.ok("create a set: the editor opens, and the samples offer is gone")

    picture = scratch / "planet.gif"  # an animated GIF: kept as it is, previewed like any picture
    frames = [Image.new("RGB", (120, 80), c).convert("P") for c in ((40, 90, 160), (200, 120, 40), (40, 160, 90))]
    frames[0].save(picture, save_all=True, append_images=frames[1:], duration=150, loop=0)
    page.click("#add-choice")
    card = page.locator(".question").last
    card.locator('[data-key="title"]').fill("Which planet is the largest?")
    card.locator('[data-key="option"]').nth(0).fill("Jupiter")
    card.locator('[data-key="option"]').nth(1).fill("Mars")
    card.locator('.q-body > .picture[data-picture="image"] [data-key="image-file"]').set_input_files(str(picture))
    card = page.locator(".question").last
    expect(card.locator('.q-body > .picture[data-picture="image"] img.thumb')).to_be_visible()
    card.locator('select[data-key="answer"]').select_option("1")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    saved_set = store.get(stem)
    q = saved_set["questions"][-1]
    assert q["image"].startswith(f"figures/{stem}/") and q["options"] == ["Jupiter", "Mars"] and q["answer"] == 1, q
    assert q["image"].endswith(".gif") and (store.yaml_path(stem).parent / q["image"]).read_bytes() == picture.read_bytes()
    accept = card.locator('.q-body > .picture[data-picture="image"] [data-key="image-file"]').get_attribute("accept")
    assert "image/gif" in accept, accept
    expect(page.locator("#editor-check .check-title.ok")).to_be_visible()
    # subtitle, ID and picture sit between the options and Type; the ID copies, and shows on a closed question
    order = card.evaluate("""c => ['.options', '[data-key="subtitle"]', '[data-key="id"]', '.q-body > .picture', '[data-key="type"]']
        .map((s) => c.querySelector(s).getBoundingClientRect().top)""")
    assert order[0] < order[1] == order[2] < order[3] < order[4], order
    card.locator('.id-row [data-act="copy"]').click()
    expect(card.locator(".copy-note")).to_have_text("Copied")
    assert page.evaluate("navigator.clipboard.readText()") == q["id"]
    steps.shot_of(card, "editor-question-open-en")
    long_title = "Which planet is the largest? " * 6
    card.locator('[data-key="title"]').fill(long_title)
    card.locator(".q-toggle").click()
    card = page.locator(".question").last
    expect(card.locator(".q-id")).to_have_text(q["id"])
    assert card.locator(".q-id-text").evaluate("e => e.scrollWidth <= e.clientWidth")  # the title gives way, not the ID
    page.evaluate("navigator.clipboard.writeText('')")
    card.locator(".q-id").click()  # copies, and does not open the question
    expect(card.locator(".q-id.copied")).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()") == q["id"]
    expect(card.locator(".q-toggle")).to_have_attribute("aria-expanded", "false")
    tops = card.locator(".question-head").evaluate("h => [...h.children].slice(0, 5).map((c) => { const r = c.getBoundingClientRect(); return r.top + r.height / 2; })")
    assert max(tops) - min(tops) < 2, tops  # a long title does not push Up, Down and Remove to a second line
    steps.shot_of(card, "editor-question-closed-long-en")
    expect(card.locator(".q-id.copied")).to_have_count(0)
    steps.shot_of(page.locator(".q-list"), "editor-questions-closed-en")
    page.set_viewport_size({"width": 390, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert card.locator(".q-title").bounding_box()["width"] > 100  # the title is not pushed out
    for head in page.locator(".question-head").all():  # the ID tag and the buttons share one line below the title
        mids = head.evaluate("h => [...h.children].slice(1, 5).map((c) => { const r = c.getBoundingClientRect(); return r.top + r.height / 2; })")
        assert max(mids) - min(mids) < 2, mids
    steps.shot_of(page.locator(".q-list"), "editor-questions-closed-phone-en")
    # the longest ID, at every width: the title keeps some room, the ID and the buttons share a line, nothing overlaps
    card.locator(".q-toggle").click()
    card = page.locator(".question").last
    card.locator('[data-key="id"]').fill("a-question-id-as-long-as-an-id-can-be-40")
    card.locator(".q-toggle").click()
    card = page.locator(".question").last
    for width in (360, 390, 520, 639, 640, 660, 680, 760, 860, 861, 880, 900, 940, 1000, 1060, 1100, 1140, 1180, 1181, 1280):
        page.set_viewport_size({"width": width, "height": 900})
        title = card.locator(".q-title").bounding_box()
        assert title["width"] >= 100, (width, title)
        got = card.locator(".question-head").evaluate("""h => {
            const r = (n) => n.getBoundingClientRect(), mids = [...h.children].slice(1, 5).map((c) => r(c).top + r(c).height / 2);
            const toggle = h.querySelector('.q-toggle'), last = [...toggle.children].filter((c) => r(c).width).pop();
            return {spread: Math.max(...mids) - Math.min(...mids), over: r(last).right - r(toggle).right,
                    page: document.documentElement.scrollWidth - innerWidth}; }""")
        assert got["spread"] < 2 and got["over"] <= 1 and got["page"] <= 0, (width, got)
    page.set_viewport_size({"width": 900, "height": 900})
    steps.shot_of(page.locator(".q-list"), "editor-questions-closed-900-en")
    page.set_viewport_size({"width": 1280, "height": 900})
    card.locator(".q-toggle").click()
    card = page.locator(".question").last
    card.locator('[data-key="id"]').fill(q["id"])
    card.locator('[data-key="title"]').fill("Which planet is the largest?")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    steps.ok("subtitle, ID and picture above Type; the ID copies and shows on the closed line; a long title keeps the buttons on its line")
    steps.ok("add a choice question with an animated GIF picture and a correct answer; saved as it is and checked")

    expect(page.locator("#editor-cancel")).to_be_disabled()  # nothing to drop
    card = page.locator(".question").last
    card.locator('[data-key="title"]').fill("Which planet is the smallest?")
    page.click("#add-text")
    expect(page.locator("#editor-cancel")).to_be_enabled()
    page.click("#editor-cancel")
    page.locator(".editor-bar .confirm button.danger").click()
    expect(page.locator("#editor-message")).to_contain_text("Your changes were dropped")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    expect(page.locator("#editor-cancel")).to_be_disabled()
    expect(page.locator(".question")).to_have_count(len(store.get(stem)["questions"]))
    expect(page.locator(".question").last.locator('[data-key="title"]')).to_have_value("Which planet is the largest?")
    assert store.get(stem)["questions"][-1]["title"] == "Which planet is the largest?"
    steps.ok("editor Cancel: asks, then drops the changes and shows the set as saved; the editor stays open")

    card = page.locator(".question").last
    card.locator('[data-option="1"] [data-act="option-up"]').click()
    card = page.locator(".question").last
    expect(card.locator('select[data-key="answer"]')).to_have_value("2")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert q["options"] == ["Mars", "Jupiter"] and q["answer"] == 2, q
    page.locator(".question").last.locator('[data-option="1"] [data-act="option-up"]').click()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert q["options"] == ["Jupiter", "Mars"] and q["answer"] == 1, q
    steps.ok("moving an option up keeps the correct answer on the same option")

    # -- a select-all question ----------------------------------------------------------------------------
    page.click("#add-choice")
    card = page.locator(".question").last
    card.locator('[data-key="title"]').fill("Which numbers are prime?")
    card.locator('[data-key="option"]').nth(0).fill("2")
    card.locator('[data-key="option"]').nth(1).fill("4")
    card.locator('[data-act="add-option"]').click()
    card = page.locator(".question").last
    card.locator('[data-key="option"]').nth(2).fill("5")
    expect(card.locator('[data-key="answer-tick"]')).to_have_count(0)
    card.locator('input[data-key="multiple"]').check()
    card = page.locator(".question").last
    expect(card.locator('select[data-key="answer"]')).to_have_count(0)
    ticks = card.locator('[data-key="answer-tick"]')
    expect(ticks).to_have_count(3)
    ticks.nth(0).check()
    ticks.nth(2).check()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert q["multiple"] is True and q["answer"] == [1, 3] and q["options"] == ["2", "4", "5"], q
    expect(page.locator("#editor-check .check-title.ok")).to_be_visible()
    assert store.check(stem).ok, store.check(stem).errors
    steps.shot_of(page.locator(".question").last, "editor-select-all-en")
    steps.ok("select all that apply with two correct answers ticked: saved as multiple: true and answer: [1, 3]; check OK")

    page.locator(".question").last.locator('[data-option="2"] [data-act="option-up"]').click()
    card = page.locator(".question").last
    expect(card.locator('[data-key="answer-tick"]').nth(1)).to_be_checked()
    expect(card.locator('[data-key="answer-tick"]').nth(2)).not_to_be_checked()
    card.locator('[data-option="1"] [data-act="option-remove"]').click()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert q["options"] == ["2", "4"] and q["answer"] == [1], q
    page.locator(".question").last.locator('[data-act="add-option"]').click()
    card = page.locator(".question").last
    card.locator('[data-key="option"]').nth(2).fill("5")
    card.locator('[data-key="answer-tick"]').nth(2).check()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    assert store.get(stem)["questions"][-1]["answer"] == [1, 3]
    steps.ok("moving or removing an option keeps the ticked correct answers on their options")

    page.locator(".question").last.locator('input[data-key="multiple"]').uncheck()
    card = page.locator(".question").last
    expect(card.locator('[data-note="answers-dropped"]')).to_contain_text("only the first correct answer is kept")
    expect(card.locator('select[data-key="answer"]')).to_have_value("1")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert "multiple" not in q and q["answer"] == 1, q
    page.locator(".question").last.locator('input[data-key="multiple"]').check()
    page.locator(".question").last.locator('[data-key="answer-tick"]').nth(2).check()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert q["multiple"] is True and q["answer"] == [1, 3], q
    steps.ok("select-all off keeps the first correct answer and says so; on again ticks two")

    # -- new text options: answer list, several answers, opens at once ---------------------------------------
    page.click("#add-text")
    card = page.locator(".question").last
    card.locator('[data-key="title"]').fill("Open question")
    card.locator('input[data-key="word_cloud"]').check()
    card.locator('input[data-key="multiple"]').check()
    card.locator('select[data-key="time_mode"]').select_option("open")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert q["word_cloud"] is False and q["multiple"] is True and q["time_limit"] == [0, 0], q
    assert store.check(stem).ok
    page.click("#editor-back")
    page.locator(f'.set-row[data-stem="{stem}"] [data-act="edit"]').click()
    card = page.locator(".question").last
    open_q(card)
    expect(card.locator('input[data-key="word_cloud"]')).to_be_checked()
    expect(card.locator('input[data-key="multiple"]')).to_be_checked()
    expect(card.locator('select[data-key="time_mode"]')).to_have_value("open")
    expect(card.locator(".in-file")).to_have_count(0)
    card.locator('select[data-key="time_mode"]').select_option("quick")
    card.locator('input[data-key="time_answer"]').fill("0")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    assert store.get(stem)["questions"][-1]["time_limit"] == [5, 0]
    card.locator('input[data-key="word_cloud"]').uncheck()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    assert "word_cloud" not in store.get(stem)["questions"][-1]
    card.locator('.question-head [data-act="remove-question"]').click()
    card.locator(".confirm button.danger").click()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    steps.ok("text question: answer list, several answers, opens at once saved and still set after reopening; "
             "quick-fire with answer time 0 saved as [5, 0]; unticking the list removes the key")

    # -- `multiple` is not carried over when the type changes ---------------------------------------------------
    page.click("#add-text")
    card = page.locator(".question").last
    card.locator('input[data-key="multiple"]').check()
    card.locator('select[data-key="type"]').select_option("choice")
    card = page.locator(".question").last
    expect(card.locator('input[data-key="multiple"]')).not_to_be_checked()
    card.locator('input[data-key="multiple"]').check()
    card.locator('select[data-key="type"]').select_option("text")
    card = page.locator(".question").last
    expect(card.locator('input[data-key="multiple"]')).not_to_be_checked()
    card.locator('.question-head [data-act="remove-question"]').click()
    card.locator(".confirm button.danger").click()
    steps.ok("multiple is dropped when a question changes between text and choice, both ways")

    # -- info pages: text and picture ------------------------------------------------------------------------
    page.click("#add-page")
    card = page.locator(".question").last
    expect(card.locator('select[data-key="type"]')).to_have_value("page")
    card.locator('[data-key="title"]').fill("Coffee break")
    card.locator('[data-key="subtitle"]').fill("Back at 10:30")
    card.locator('textarea[data-key="text"]').fill("Before we go on:\n- get a coffee\n- stretch")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert q["type"] == "page" and q["text"] == "Before we go on:\n- get a coffee\n- stretch" and "image" not in q, q
    assert q["subtitle"] == "Back at 10:30", q
    expect(page.locator("#editor-check .check-title.ok")).to_be_visible()
    steps.shot_of(page.locator(".question").last, "editor-page-text-en")
    steps.ok("an info page with text: saved as type: page with its text; check OK")

    slide = scratch / "slide.png"
    Image.new("RGB", (640, 360), (230, 200, 120)).save(slide)
    page.click("#add-page")
    card = page.locator(".question").last
    card.locator('[data-key="title"]').fill("Group photo")
    card.locator('select[data-key="page_kind"]').select_option("picture")
    card = page.locator(".question").last
    expect(card.locator('textarea[data-key="text"]')).to_have_count(0)
    expect(card.locator('[data-key="subtitle"]')).to_have_count(0)
    expect(card).to_contain_text("never sent to phones")
    card.locator('[data-picture="image"] [data-key="image-file"]').set_input_files(str(slide))
    card = page.locator(".question").last
    expect(card.locator('[data-picture="image"] img.thumb')).to_be_visible()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q = store.get(stem)["questions"][-1]
    assert q["type"] == "page" and q["image"].startswith(f"figures/{stem}/") and "text" not in q, q
    assert store.check(stem).ok, store.check(stem).errors
    expect(page.locator("#editor-check .check-title.ok")).to_be_visible()
    expect(page.locator("#editor-check .check-pictures")).to_contain_text("Info-page pictures: 1")
    steps.shot_of(page.locator(".question").last, "editor-page-picture-en")
    expect(page.locator("#questions h3 .hint")).to_have_text("3 questions, 2 info pages")
    lang("zh-TW")
    expect(page.locator("#questions h3 .hint")).to_have_text("3 題、2 個資訊頁")
    expect(page.locator("#editor-check .check-pictures .engine-zh")).to_have_count(2)
    expect(page.locator('#questions select[data-key="type"]').last.locator("option:checked")).to_have_text("資訊頁")
    steps.shot_of(page.locator(".question").last, "editor-page-picture-zh-TW")
    steps.shot_of(page.locator(".question").nth(-3), "editor-select-all-zh-TW")
    lang("en")
    steps.ok("an info page with a picture: saved with image only; check OK; the count says 3 questions, 2 info pages")

    # -- a check error, in both languages ----------------------------------------------------------------
    page.locator('#set-fields [data-key="code"]').fill("12")
    errors = page.locator("#editor-check .check-list.errors")
    expect(errors).to_contain_text("code: must be exactly 4 digits")
    expect(page.locator("#editor-status")).to_have_text("Unsaved changes")
    steps.shot(page, "editor-error-en")
    lang("zh-TW")
    expect(page.locator("#editor-check .check-title.bad")).to_contain_text("錯誤")
    expect(errors).to_contain_text("加入代碼必須剛好是 4 位數字")
    steps.shot(page, "editor-error-zh-TW")
    steps.ok("check error shown live in English, and with a Traditional Chinese line")
    lang("en")
    page.locator('#set-fields [data-key="code"]').fill("1234")
    expect(page.locator("#editor-check .check-title.ok")).to_be_visible()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    assert store.get(stem)["code"] == "1234"
    steps.ok("error fixed: check is clean again and the code is saved as text")
    expect(page.locator("#editor-check .check-pictures")).to_contain_text("every phone downloads these")
    lang("zh-TW")
    expect(page.locator("#editor-check .check-pictures .engine-zh").first).to_contain_text("每支手機上課時都會下載")
    lang("en")
    steps.ok("the pictures line of the check has a Traditional Chinese line")
    page.click("#editor-back")
    expect(page.locator("#sets-list .item-list")).to_be_visible()
    expect(page.locator(f'.set-row[data-stem="{stem}"]')).to_contain_text("3 questions, 2 info pages")
    steps.ok("Question sets: the row counts questions and info pages apart")

    # -- a set written by hand: select-all from an answer list, type changes, page Text / Picture ------------
    hand_stem = store.create("From a file", "en")
    slide_rel = store.add_picture(hand_stem, "slide.png", slide.read_bytes())
    hand = store.get(hand_stem)
    hand["questions"] = [
        {"id": "q1", "type": "choice", "title": "Untick one", "options": ["A", "B", "C"], "answer": [1, 3]},
        {"id": "q2", "type": "choice", "title": "Remove one", "options": ["A", "B", "C"], "answer": [1, 3]},
        {"id": "q3", "type": "choice", "title": "Becomes a page", "options": ["A", "B"], "multiple": True,
         "answer": [1, 2], "time_limit": 20},
        {"id": "q4", "type": "page", "title": "Becomes a question", "text": "Some text"},
        {"id": "q5", "type": "page", "title": "Picture page", "image": slide_rel},
        {"id": "q6", "type": "page", "title": "Text page", "subtitle": "A subtitle", "text": "Words"},
    ]
    assert store.save(hand_stem, hand).ok
    row = page.locator(f'.set-row[data-stem="{hand_stem}"]')
    expect(row).to_be_visible(timeout=20000)
    row.locator('[data-act="edit"]').click()
    expect(page.locator("#editor-save")).to_be_visible()
    cards = page.locator(".question")
    expect(cards).to_have_count(6)
    expect(cards.locator(".q-body")).to_have_count(0)  # questions show as one line until opened
    for k in range(6):
        open_q(cards.nth(k))
    expect(cards.nth(0).locator('input[data-key="multiple"]')).to_be_checked()
    expect(cards.nth(1).locator('input[data-key="multiple"]')).to_be_checked()
    cards.nth(0).locator('[data-key="answer-tick"]').nth(2).uncheck()
    cards.nth(1).locator('[data-option="0"] [data-act="option-remove"]').click()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    saved_qs = store.get(hand_stem)["questions"]
    assert saved_qs[0]["multiple"] is True and saved_qs[0]["answer"] == 1, saved_qs[0]
    assert saved_qs[1]["multiple"] is True and saved_qs[1]["answer"] == [2], saved_qs[1]
    assert saved_qs[1]["options"] == ["B", "C"], saved_qs[1]
    expect(cards.nth(0).locator('input[data-key="multiple"]')).to_be_checked()
    expect(cards.nth(1).locator('input[data-key="multiple"]')).to_be_checked()
    steps.ok("an answer list from a file stays select-all when a tick or an option is removed")

    cards.nth(1).locator('[data-key="answer-tick"]').nth(0).check()
    cards.nth(1).locator('input[data-key="multiple"]').uncheck()
    expect(cards.nth(1).locator('[data-note="answers-dropped"]')).to_be_visible()
    expect(cards.nth(1).locator('select[data-key="answer"]')).to_have_value("1")
    steps.ok("select-all off keeps the correct answer with the lowest option number")

    cards.nth(2).locator('select[data-key="type"]').select_option("page")
    cards.nth(3).locator('select[data-key="type"]').select_option("choice")
    cards.nth(4).locator('select[data-key="type"]').select_option("text")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    saved_qs = store.get(hand_stem)["questions"]
    assert saved_qs[2] == {"id": "q3", "type": "page", "title": "Becomes a page"}, saved_qs[2]
    assert saved_qs[3]["type"] == "choice" and "text" not in saved_qs[3] and saved_qs[3]["options"] == ["", ""], saved_qs[3]
    assert saved_qs[4] == {"id": "q5", "type": "text", "title": "Picture page"}, saved_qs[4]
    steps.ok("changing the type to or from an info page drops the keys the new type does not have")

    # the AI check box: an anonymous set shows it once it has a text question; off writes ai_moderation: false
    box = page.locator('#set-fields input[data-key="ai_moderation"]')
    expect(box).to_be_visible()
    expect(box).to_be_checked()
    box.uncheck()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    saved = store.get(hand_stem)
    assert saved["ai_moderation"] is False and "name_check" not in saved, saved
    box.check()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    assert "ai_moderation" not in store.get(hand_stem)
    steps.ok("the AI check (names and answers) box shows for an anonymous set with a text question and saves ai_moderation")

    cards.nth(4).locator('select[data-key="type"]').select_option("page")
    card = page.locator(".question").nth(4)
    card.locator('select[data-key="page_kind"]').select_option("picture")
    card = page.locator(".question").nth(4)
    card.locator('[data-picture="image"] [data-key="image-file"]').set_input_files(str(slide))
    card = page.locator(".question").nth(4)
    expect(card.locator('[data-picture="image"] img.thumb')).to_be_visible()
    card.locator('[data-picture="image"] button', has_text="Remove").click()
    card = page.locator(".question").nth(4)
    expect(card.locator('select[data-key="page_kind"]')).to_have_value("picture")
    expect(card.locator('textarea[data-key="text"]')).to_have_count(0)
    steps.ok("removing an info page's picture keeps the card on Picture")

    card = page.locator(".question").nth(5)
    card.locator('select[data-key="page_kind"]').select_option("picture")
    card = page.locator(".question").nth(5)
    expect(card.locator('[data-key="subtitle"]')).to_have_value("A subtitle")
    expect(card.locator('[data-hint="no-subtitle"]')).to_be_visible()
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q6 = store.get(hand_stem)["questions"][5]
    assert q6.get("subtitle") == "A subtitle" and "text" not in q6, q6
    card.locator('[data-picture="image"] [data-key="image-file"]').set_input_files(str(slide))
    card = page.locator(".question").nth(5)
    expect(card.locator('[data-picture="image"] img.thumb')).to_be_visible()
    expect(card.locator('[data-key="subtitle"]')).to_have_count(0)
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    q6 = store.get(hand_stem)["questions"][5]
    assert "subtitle" not in q6 and q6["image"].startswith(f"figures/{hand_stem}/"), q6
    steps.ok("Text to Picture keeps the subtitle until a picture is chosen, with a hint that it goes then")

    page.click("#editor-back")
    row = page.locator(f'.set-row[data-stem="{hand_stem}"]')
    act(row, "delete")
    expect(row.locator(".confirm")).to_contain_text(f"to the {BIN}? You can put it back from there.")
    row.locator(".confirm button.danger").click()
    expect(page.locator(f'.set-row[data-stem="{hand_stem}"]')).to_have_count(0)
    expect(page.locator("#page-message")).to_contain_text(f"The set was moved to the {BIN}.")
    assert f"{hand_stem}.yaml" in [p.name for p in trashed], trashed
    steps.ok("Delete a set: asks first, then moves it to the system trash")

    # -- export and import -------------------------------------------------------------------------------
    row = page.locator(f'.set-row[data-stem="{stem}"]')
    with page.expect_download() as info:
        act(row, "export")
    exported = scratch / info.value.suggested_filename
    info.value.save_as(exported)
    assert exported.suffix == ".zip", exported
    with zipfile.ZipFile(exported) as z:
        names = z.namelist()
    assert any(n.endswith(".yaml") for n in names) and any(n.endswith(".png") for n in names), names
    steps.ok(f"export downloads {exported.name} with the YAML and the picture")
    expect(row.locator('[data-act="save-export"]')).to_have_count(0)

    hand = scratch / "hand-made.yaml"
    hand.write_text(COMMENTED, encoding="utf-8")
    import_file(hand)
    expect(page.locator("#page-message")).to_contain_text('Imported "Hand made"')
    expect(page.locator("#page-message")).to_contain_text("not kept once you edit")
    lang("zh-TW")
    expect(page.locator("#page-message")).to_contain_text("已匯入「Hand made」")
    expect(page.locator("#page-message")).to_contain_text("註解不會保留")
    lang("en")
    expect(page.locator("#page-message")).to_contain_text('Imported "Hand made"')
    steps.ok("the import notice follows the language menu")
    import_file(exported)
    expect(page.locator("#page-message")).to_contain_text('Imported "Week 1 review"')
    expect(page.locator("#sets-list .set-row")).to_have_count(3)
    steps.ok("import a hand-written file (comments note shown) and the exported zip")
    steps.shot(page, "sets-en")

    # -- AI ----------------------------------------------------------------------------------------------
    area("ai")
    expect(page.locator("#ai-in-use")).to_contain_text("Claude Code")
    expect(page.locator("#ai-mode")).to_have_count(0)
    expect(page.locator("#ai-target")).to_have_count(0)
    expect(page.locator("#ai-new-only")).to_contain_text("This makes a new set.")
    steps.ok("Write with AI: no What to do menu; it says it makes a new set")
    page.fill("#ai-prompt", "A short review of plants")
    page.click("#ai-send")
    expect(page.locator("#ai-preview")).to_contain_text("Where does photosynthesis happen?", timeout=20000)
    expect(page.locator("#ai-preview")).to_contain_text("One word for a plant cell?")
    expect(page.locator("#ai-preview li.correct")).to_contain_text("Leaves")
    steps.shot(page, "ai-proposal-en")
    page.click("#ai-accept")
    expect(page.locator("#ai-proposal")).to_contain_text('Saved as "Plants review"')
    assert titled(store, "Plants review")
    steps.ok("AI proposal: preview of every question, accepted as a new set")
    page.get_by_role("button", name="Write another").click()
    expect(page.locator("#ai-prompt")).to_be_visible()

    page.fill("#ai-prompt", "A break page and a select-all question")
    page.click("#ai-send")
    preview = page.locator("#ai-preview")
    expect(preview).to_contain_text("Which numbers are prime?", timeout=20000)
    expect(preview).to_contain_text("1 question, 1 info page")
    expect(preview.locator(".preview-q").first).to_contain_text("Multiple choice · Select all")
    expect(preview.locator("li.correct")).to_have_count(2)
    expect(preview.locator("li.correct").nth(0)).to_contain_text("1. 2")
    expect(preview.locator("li.correct").nth(1)).to_contain_text("3. 5")
    expect(preview.locator(".preview-page")).to_contain_text("Info page")
    expect(preview.locator(".preview-page .page-text li")).to_have_count(2)
    expect(preview.locator(".preview-page .page-text p").first).to_have_text("Back at 10:30")
    steps.shot_of(preview, "ai-preview-select-all-page-en")
    lang("zh-TW")
    expect(preview.locator(".preview-q").first).to_contain_text("可複選")
    expect(preview.locator(".preview-page")).to_contain_text("資訊頁")
    expect(preview).to_contain_text("1 題、1 個資訊頁")
    steps.shot_of(preview, "ai-preview-select-all-page-zh-TW")
    lang("en")
    page.click("#ai-reject")
    expect(page.locator("#ai-prompt")).to_be_visible()
    steps.ok("AI preview: a select-all question (every correct answer marked) and an info page with its text")

    # -- change a set with AI, from Question sets -----------------------------------------------------------
    plants = titled(store, "Plants review")
    area("sets")
    row = page.locator(f'.set-row[data-stem="{plants}"]')
    expect(row.locator('[data-act="change-ai"]')).to_have_text("Change with AI")
    expect(page.locator('[data-act="change-ai"]')).to_have_count(4)
    steps.ok("Question sets: each row has Change with AI right after Edit while an AI is ready")
    act(row, "change-ai")
    expect(page.locator("#change-card")).to_be_visible()
    expect(page.locator("#area h2").first).to_have_text('Change with AI: Plants review')
    expect(page.locator("#change-card [data-key=attachments]")).to_be_visible()
    steps.shot(page, "change-en")
    lang("zh-TW")
    expect(page.locator("#area h2").first).to_have_text("用 AI 修改「Plants review」")
    expect(page.locator("#change-card")).to_contain_text("要怎麼修改？")
    steps.shot(page, "change-zh-TW")
    lang("en")
    page.fill("#change-prompt", "Add a question about roots")
    page.click("#change-send")
    expect(page.locator("#ai-preview")).to_contain_text("What do roots take in?", timeout=20000)
    expect(page.locator("#ai-preview")).to_contain_text("Added a question about roots.")
    expect(page.locator("#ai-accept")).to_have_text('Accept: save over "Plants review"')
    preview_box = page.locator("#ai-preview").bounding_box()
    decide_box = page.locator("#ai-decide").bounding_box()
    assert decide_box["y"] + decide_box["height"] <= preview_box["y"] + 1, (preview_box, decide_box)  # Accept/Reject in the bar above the proposal
    expect(page.locator("#ai-decide")).to_have_css("position", "sticky")  # and it stays at the top while the preview scrolls
    steps.shot(page, "change-proposal-en")
    lang("zh-TW")
    expect(page.locator("#ai-accept")).to_have_text("接受：覆蓋「Plants review」")
    steps.shot(page, "change-proposal-zh-TW")
    lang("en")
    steps.ok("Change with AI: the request is sent with the fake AI and the preview shows the changed set")

    area("ai")
    expect(page.locator("#ai-elsewhere")).to_contain_text('A change to "Plants review" is being prepared in Question sets.')
    expect(page.locator("#ai-prompt")).to_have_count(0)
    page.click("#ai-go-sets")
    expect(page.locator("#ai-accept")).to_be_visible()
    steps.ok("Write with AI shows that a change is being prepared in Question sets, with a button to go there")

    before = store.yaml_path(plants).read_text(encoding="utf-8")
    page.click("#ai-accept")
    expect(page.locator("#page-message")).to_contain_text('"Plants review, changed" was changed.')
    expect(page.locator("#sets-list .item-list")).to_be_visible()
    after = store.yaml_path(plants).read_text(encoding="utf-8")
    assert after != before and "What do roots take in?" in after, after
    backups = list((data / "backups" / plants).glob("*.yaml"))
    assert backups and any(b.read_text(encoding="utf-8") == before for b in backups), backups
    page.click("#sets-open-editor")
    expect(page.locator("#editor-save")).to_be_visible()
    steps.ok("Accept saves over the set (file on disk changed, backup kept); back to the list with Open in the editor")

    expect(page.locator("#editor-change-ai")).to_have_text("Change with AI")
    page.locator('#set-fields [data-key="subtitle"]').fill("Unsaved words")
    page.click("#editor-change-ai")
    expect(page.locator(".toolbar .confirm")).to_contain_text("Leave without saving?")
    page.locator(".toolbar .confirm button.danger").click()
    expect(page.locator("#change-prompt")).to_be_visible()
    assert "Unsaved words" not in store.yaml_path(plants).read_text(encoding="utf-8")
    page.click("#change-back")
    expect(page.locator("#sets-list .item-list")).to_be_visible()
    steps.ok("the editor's Change with AI asks first about unsaved changes, then opens the change view")
    store.lock(plants)  # what a running class does
    expect(page.locator(f'.set-row[data-stem="{plants}"] .tag')).to_be_visible(timeout=20000)
    expect(page.locator(f'.set-row[data-stem="{plants}"] [data-act="change-ai"]')).to_have_count(0)
    store.unlock(plants)
    expect(page.locator(f'.set-row[data-stem="{plants}"] [data-act="change-ai"]')).to_have_count(1, timeout=20000)
    steps.ok("a set a class is using has no Change with AI")
    store.lock(plants)
    expect(page.locator(f'.set-row[data-stem="{plants}"] .tag')).to_be_visible(timeout=20000)
    page.locator(f'.set-row[data-stem="{plants}"] [data-act="edit"]').click()
    expect(page.locator(".editor-locked")).to_contain_text("You can look at it, but not change it.")
    expect(page.locator("#editor-save")).to_be_disabled()
    expect(page.locator("#editor-change-ai")).to_have_count(0)
    sub = page.locator("#set-fields [data-key='subtitle']")
    assert sub.evaluate("n => n.readOnly && !n.disabled"), "text boxes are read-only, not disabled"
    assert sub.evaluate("n => getComputedStyle(n).cursor") != "not-allowed"
    title = page.locator("#set-fields [data-key='title']")
    title.evaluate("n => { n.focus(); n.select(); }")
    assert title.evaluate("n => n.selectionEnd - n.selectionStart") > 0, "the text of a read-only box can be selected"
    steps.shot_of(page.locator(".editor-form"), "editor-readonly")
    sel = title.evaluate("n => { const c = getComputedStyle(n, '::selection'); return [c.backgroundColor, c.color]; }")
    assert sel[0] == "rgb(47, 95, 204)" and sel[1] == "rgb(255, 255, 255)", sel  # marked text stands out from the grey box
    assert page.evaluate("[...document.querySelectorAll('.editor-form.read-only :disabled')].every(n => getComputedStyle(n).cursor !== 'not-allowed')")
    toggle = page.locator(".q-toggle").first
    was = toggle.get_attribute("aria-expanded")
    toggle.click()
    assert page.locator(".q-toggle").first.get_attribute("aria-expanded") != was
    enabled = page.locator(".editor-form input:enabled:not([readonly]), .editor-form select:enabled, "
                           ".editor-form textarea:enabled:not([readonly]), "
                           ".editor-form button:enabled:not(.q-toggle):not([data-act='toggle-all'])"
                           ":not([data-act='copy'])").count()
    assert enabled == 0, enabled
    page.click("#editor-back")
    expect(page.locator("#sets-list .item-list")).to_be_visible()
    store.unlock(plants)
    steps.ok("a set a class is using opens read-only: notice, fields and Save off, questions still open")

    # -- folders in Question sets ------------------------------------------------------------------------------
    lang("zh-TW")
    area("sets")
    expect(page.locator("#sets-path .crumb.current")).to_have_text("最上層")  # the top: only its own name
    expect(page.locator("#sets-search")).to_have_attribute("placeholder", "搜尋所有題組")
    page.click("#folder-new")
    page.fill("#folder-new-name", "生物")
    page.locator('#folder-new-form [data-act="name-save"]').click()
    folder_row = page.locator('.folder-row[data-folder="生物"]')
    expect(folder_row).to_contain_text("0 個題組")
    assert (data / "sets" / "生物").is_dir()
    folder_row.locator('[data-act="open"]').click()
    expect(page.locator("#sets-path")).to_contain_text("最上層 › 生物")
    expect(page.locator("#sets-empty")).to_be_visible()
    new_set("細胞")
    expect(page.locator("#editor-save")).to_be_visible()
    assert store.yaml_path("生物/細胞").is_file()
    page.click("#editor-back")
    expect(page.locator("#sets-path")).to_contain_text("最上層 › 生物")
    expect(page.locator('.set-row[data-stem="生物/細胞"]')).to_be_visible()
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["open_folder"] == "生物"
    second = store.create("Second", "en", "生物")
    expect(page.locator(f'.set-row[data-stem="{second}"]')).to_be_visible(timeout=20000)
    steps.shot(page, "sets-folder-zh-TW")
    steps.ok("New folder 生物, open it (path line 最上層 › 生物), a new set made inside it; the open folder is saved")
    page.reload()
    area("sets")
    expect(page.locator("#sets-path")).to_contain_text("最上層 › 生物")
    steps.ok("the tab opens the saved folder after a reload")

    # every control the keyboard reaches shows where the focus is (an outline, or a ring on text fields)
    page.locator("body").click(position={"x": 5, "y": 5})
    seen = []
    for _ in range(40):
        page.keyboard.press("Tab")
        info = page.evaluate("""() => { const e = document.activeElement; const c = getComputedStyle(e);
            return {tag: e.tagName, name: (e.id || e.getAttribute('data-act') || e.getAttribute('aria-label')
                    || e.textContent || '').trim().slice(0, 30),
                    mark: c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0 || c.boxShadow !== 'none'}; }""")
        if info["tag"] == "BODY":
            continue
        seen.append(info)
        assert info["mark"], f"no visible focus on {info}"
    assert len(seen) >= 20, seen
    steps.ok(f"keyboard: {len(seen)} controls in a row by Tab, each with a visible focus mark")

    # ticking a row moves no row: the selection bar floats at the bottom of the window
    rows = page.locator("#sets-list .list-row")
    before = [rows.nth(i).bounding_box() for i in range(rows.count())]
    page.locator('.set-row[data-stem="生物/細胞"] [data-act="tick"]').check()
    expect(page.locator("#sets-bar")).to_be_visible()
    expect(page.locator("body")).to_have_class(re.compile(r"\bbar-up\b"))
    after_tick = [rows.nth(i).bounding_box() for i in range(rows.count())]
    assert [(b["x"], b["y"]) for b in before] == [(b["x"], b["y"]) for b in after_tick], (before, after_tick)
    bar = page.locator("#sets-bar").bounding_box()
    assert bar["y"] + bar["height"] <= page.viewport_size["height"] and bar["y"] > after_tick[-1]["y"], bar
    steps.ok("ticking a set moves no row; the selection bar floats at the bottom of the window")

    page.locator(f'.set-row[data-stem="{second}"] [data-act="tick"]').check()
    expect(page.locator("#sets-bar-count")).to_have_text("已選 2 個")
    page.click("#sets-move")
    move_list = page.locator("#sets-move-list")
    expect(move_list.locator('button[data-dest=""]')).to_have_text("最上層")
    expect(move_list.locator('button[data-dest="生物"]')).to_have_count(0)
    steps.shot(page, "sets-move-zh-TW")
    move_list.locator('button[data-dest=""]').click()
    expect(page.locator("#sets-list .set-row")).to_have_count(0)
    expect(page.locator("#page-message")).to_contain_text("已把 2 個項目移到「最上層」。")
    expect(page.locator("#sets-bar")).to_have_count(0)
    expect(page.locator("body")).not_to_have_class(re.compile(r"\bbar-up\b"))
    assert store.yaml_path("細胞").is_file() and store.yaml_path("Second").is_file()
    steps.ok("tick two sets, Move to… the top: the list offers every other folder, both leave 生物")

    page.locator('#sets-path button[data-path=""]').click()
    expect(page.locator("#sets-path .crumb.current")).to_have_text("最上層")
    row = page.locator('.folder-row[data-folder="生物"]')
    act(row, "rename")
    row.locator('[data-key="new-name"]').fill("生物科")
    row.locator('[data-act="name-save"]').click()
    expect(page.locator('.folder-row[data-folder="生物科"]')).to_be_visible()
    assert (data / "sets" / "生物科").is_dir() and not (data / "sets" / "生物").exists()
    steps.ok("rename a folder")

    inside = store.create("In the folder", "en", "生物科")
    row = page.locator('.folder-row[data-folder="生物科"]')
    expect(row).to_contain_text("1 個題組", timeout=20000)
    act(row, "delete")
    expect(row.locator(".confirm")).to_contain_text("要把「生物科」和裡面的 1 個題組移到")
    steps.shot_of(row, "sets-folder-delete-zh-TW")
    trashed.clear()
    row.locator(".confirm button.danger").click()
    expect(page.locator('.folder-row[data-folder="生物科"]')).to_have_count(0)
    assert [p.name for p in trashed] == ["生物科"], trashed
    assert inside.startswith("生物科/")
    steps.ok("delete a folder with one set in it: asks with the count, then the folder goes to the (fake) trash")

    row = page.locator('.set-row[data-stem="細胞"]')
    act(row, "rename-file")
    row.locator('[data-key="new-name"]').fill("細胞 第一週")
    row.locator('[data-act="name-save"]').click()
    expect(page.locator('.set-row[data-stem="細胞 第一週"]')).to_be_visible()
    expect(page.locator('.set-row[data-stem="細胞 第一週"] [data-key="file-name"]')).to_have_text("細胞 第一週")
    assert store.yaml_path("細胞 第一週").is_file() and not (data / "sets" / "細胞.yaml").exists()
    row = page.locator('.set-row[data-stem="細胞 第一週"]')
    act(row, "rename-file")
    row.locator('[data-key="new-name"]').fill("a/b")
    row.locator('[data-act="name-save"]').click()
    expect(page.locator("#page-message")).to_contain_text("無法使用這個名稱。")
    row.locator('[data-act="name-cancel"]').click()
    steps.ok("rename a set's file; a name with / is refused with the reason")

    lang("en")
    page.locator('.set-row[data-stem="細胞 第一週"] [data-act="tick"]').check()
    page.locator('.set-row[data-stem="Second"] [data-act="tick"]').check()
    page.click("#sets-delete")
    expect(page.locator("#sets-bar .confirm")).to_contain_text("Move 2 items to the")
    steps.shot(page, "sets-bar-en")
    page.locator("#sets-bar .confirm button.danger").click()
    expect(page.locator('.set-row[data-stem="Second"]')).to_have_count(0)
    expect(page.locator("#page-message")).to_contain_text("2 items moved to the")
    expect(page.locator('[data-act="change-ai"]')).to_have_count(4)
    steps.ok("tick two sets and Delete: asks with the count, both go to the trash")

    # search: every folder, also words that are only inside a question
    deep = data / "sets" / "Deep" / "Inner"
    deep.mkdir(parents=True)
    (deep / "light.yaml").write_text("title: Light and leaves\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n"
                                     "    title: Which part holds the chlorophyll?\n    options: [Root, Leaf]\n",
                                     encoding="utf-8")
    page.fill("#sets-search", "CHLOROPHYLL")
    found = page.locator('#sets-results .set-row[data-stem="Deep/Inner/light"]')
    expect(found).to_be_visible()
    expect(page.locator("#sets-results .list-row")).to_have_count(1)
    expect(page.locator("#sets-search-count")).to_have_text("1 set found")
    expect(found.locator('[data-key="where"]')).to_have_text("Deep › Inner")
    expect(found.locator('[data-act="class"]')).to_be_visible()
    steps.shot(page, "sets-search-en")
    page.fill("#sets-search", "inner")
    expect(page.locator('#sets-results .folder-row[data-folder="Deep/Inner"]')).to_be_visible()
    expect(page.locator("#sets-search-count")).to_have_text("1 set and 1 folder found")
    page.fill("#sets-search", "no such words here")
    expect(page.locator("#sets-search-empty")).to_contain_text("No sets match “no such words here”")
    page.press("#sets-search", "Escape")
    expect(page.locator("#sets-search")).to_have_value("")
    expect(page.locator('.folder-row[data-folder="Deep"]')).to_be_visible(timeout=20000)
    expect(page.locator("#sets-results")).to_have_count(0)
    shutil.rmtree(data / "sets" / "Deep")
    expect(page.locator('.folder-row[data-folder="Deep"]')).to_have_count(0, timeout=20000)
    steps.ok("search finds a set in a subfolder by a word only in its question; Escape goes back to the open folder")

    page.click("#folder-new")
    page.fill("#folder-new-name", "Biology")
    page.locator('#folder-new-form [data-act="name-save"]').click()
    page.locator('.folder-row[data-folder="Biology"] [data-act="open"]').click()
    expect(page.locator("#sets-path")).to_contain_text("Top level › Biology")
    steps.shot(page, "sets-folder-en")
    shutil.rmtree(data / "sets" / "Biology")
    page.click("#folder-new")
    page.fill("#folder-new-name", "Inside")
    page.locator('#folder-new-form [data-act="name-save"]').click()
    expect(page.locator("#page-message")).to_contain_text("That set or folder is not there any more.")
    expect(page.locator("#sets-path .crumb.current")).to_have_text("Top level")
    steps.ok("a folder that went away meanwhile: not found, and the list is read again (back at the top)")

    # -- the editor: the file changed on disk since it was opened -----------------------------------------------
    page.locator(f'.set-row[data-stem="{stem}"] [data-act="edit"]').click()
    expect(page.locator("#editor-save")).to_be_visible()
    page.locator('#set-fields [data-key="subtitle"]').fill("Typed here")
    on_disk = store.get(stem)
    on_disk["subtitle"] = "From the cloud"
    time.sleep(0.05)
    store.save(stem, on_disk)
    page.click("#editor-save")
    expect(page.locator("#editor-message")).to_contain_text(
        "This file was changed after you opened it (for example by cloud sync).")
    expect(page.locator("#editor-reload")).to_be_visible()
    expect(page.locator("#editor-reload-hint")).to_have_text("Reload drops the changes you made here.")
    expect(page.locator("#editor-save-anyway")).to_be_visible()
    assert store.get(stem)["subtitle"] == "From the cloud"
    steps.shot(page, "editor-changed-en")
    lang("zh-TW")
    expect(page.locator("#editor-message")).to_contain_text("這個檔案在你開啟之後被改過（例如雲端同步）。")
    expect(page.locator("#editor-reload")).to_have_text("重新載入")
    expect(page.locator("#editor-reload-hint")).to_have_text("重新載入會放棄你在這裡的修改。")
    steps.shot(page, "editor-changed-zh-TW")
    lang("en")
    page.click("#editor-reload")
    expect(page.locator('#set-fields [data-key="subtitle"]')).to_have_value("From the cloud")
    page.locator('#set-fields [data-key="subtitle"]').fill("Typed again")
    on_disk = store.get(stem)
    on_disk["subtitle"] = "Cloud again"
    time.sleep(0.05)
    store.save(stem, on_disk)
    page.click("#editor-save")
    expect(page.locator("#editor-save-anyway")).to_be_visible()
    page.click("#editor-save-anyway")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    assert store.get(stem)["subtitle"] == "Typed again"
    page.locator('#set-fields [data-key="subtitle"]').fill("")
    page.click("#editor-save")
    expect(page.locator("#editor-status")).to_have_text("All changes saved")
    assert "subtitle" not in store.get(stem)
    page.click("#editor-back")
    steps.ok("editor: a file changed on disk stops Save with Reload and Save anyway; Reload reads it, "
             "Save anyway saves over it, and the next Save uses the new stamp")

    good = store.yaml_path(stem).read_text(encoding="utf-8")
    store.yaml_path(stem).write_text("title: [broken\n", encoding="utf-8")
    page.locator(f'.set-row[data-stem="{stem}"] [data-act="edit"]').click()
    expect(page.locator("#page-message")).to_contain_text("This file has a mistake (line 2), so the editor can't open it.")
    expect(page.locator("#editor-save")).to_have_count(0)
    store.yaml_path(stem).write_text(good, encoding="utf-8")
    steps.ok("editor: a file with a mistake says so instead of opening (not \"not there any more\")")

    # -- convert a quiz sheet (PDF) with pictures cut out ---------------------------------------------------
    sheet = scratch / "quiz-sheet.pdf"
    make_sheet(sheet)
    area("ai")
    expect(page.locator("#area")).to_contain_text("Up to 4 files: PDF or pictures (PNG, JPEG, HEIC and others).")
    page.set_input_files("#area [data-key=attachments]", str(sheet))
    expect(page.locator("#area .attachments li")).to_contain_text("quiz-sheet.pdf")
    page.fill("#ai-prompt", "Convert this quiz sheet into a question set.")
    page.click("#ai-send")
    expect(page.locator("#ai-preview")).to_contain_text("How many resistors are in the circuit?", timeout=20000)
    pics = page.locator("#ai-preview img")
    expect(pics).to_have_count(4)
    for i in range(4):
        expect(pics.nth(i)).to_have_js_property("complete", True)
        assert pics.nth(i).evaluate("img => img.naturalWidth") > 0, i
    first = page.locator("#ai-preview img.preview-picture").first
    expect(page.locator("#ai-preview .preview-page")).to_contain_text("Info page")
    expect(page.locator("#ai-preview .preview-page img.preview-picture")).to_be_visible()
    assert first.get_attribute("src").startswith("/api/ai/proposal/picture?path=figures%2Fcircuits%2Fq1.png")
    expect(page.locator("#ai-preview img.preview-option-picture")).to_have_count(2)
    steps.shot(page, "ai-sheet-pictures-en")
    lang("zh-TW")
    expect(page.locator("#area")).to_contain_text("最多 4 個檔案：PDF 或圖片（PNG、JPEG、HEIC 等）。")
    expect(page.locator("#ai-preview img")).to_have_count(4)
    steps.shot(page, "ai-sheet-pictures-zh-TW")
    lang("en")
    steps.ok("a quiz sheet PDF: the preview shows each cut-out picture next to its question and options, "
             "and the info page's picture")
    page.click("#ai-accept")
    expect(page.locator("#ai-proposal")).to_contain_text('Saved as "Circuits sheet"')
    stem = titled(store, "Circuits sheet")
    saved = store.get(stem)
    folder = store.yaml_path(stem).parent
    q1 = Image.open(folder / saved["questions"][0]["image"])
    (src,) = sources.prepare([Attachment("quiz-sheet.pdf", "application/pdf", sheet.read_bytes())])
    side = (200 * src.height / 842 + 2 * sources.margin(src.width, src.height)) * src.full_width / src.width
    assert abs(q1.width - side) <= 4 and abs(q1.height - side) <= 4, (q1.size, side)
    for opt in saved["questions"][1]["options"]:
        assert (folder / opt["image"]).is_file() and opt["image"].startswith(f"figures/{stem}/")
    assert store.check(stem).ok
    steps.ok(f"Accept saves the cut-out pictures ({q1.width} x {q1.height} for question 1) and the set points to them")
    page.get_by_role("button", name="Write another").click()
    expect(page.locator("#ai-prompt")).to_be_visible()

    # -- Settings: choose the AI -------------------------------------------------------------------------
    area("settings")
    card = page.locator("#settings-ai")
    for value in ("claude", "antigravity", "codex", "api", "none"):
        expect(card.locator(f'input[data-ai="{value}"]')).to_be_visible()
    expect(card.locator('input[data-ai="claude"]')).to_be_checked()
    expect(card.locator('input[data-ai="claude"]').locator("xpath=..")).to_contain_text("Recommended · Chosen automatically")
    expect(card.locator('[data-ai-status="claude"]')).to_have_text("Ready")
    expect(card.locator('[data-ai-status="antigravity"]')).to_have_text("Not found on this computer")
    expect(card.locator('[data-ai-status="codex"]')).to_have_text("Not found on this computer")
    expect(card).to_contain_text("ChatGPT (Codex)")
    expect(card.locator('[data-ai-status="api"]')).to_have_text("Not set up")
    expect(card.locator('[data-env="api_key"]')).to_have_count(0)
    steps.ok("settings: the five AI choices, Claude Code chosen automatically, a status for each")
    steps.shot_of(card, "settings-ai-en")
    lang("zh-TW")
    expect(card.locator('input[data-ai="claude"]').locator("xpath=..")).to_contain_text("建議使用 · 自動選擇")
    expect(card.locator('[data-ai-status="antigravity"]')).to_have_text("這台電腦上找不到")
    steps.shot_of(card, "settings-ai-zh-TW")
    lang("en")

    card.locator('input[data-ai="api"]').check()
    expect(card.locator("#ai-api")).to_be_visible()
    expect(card.locator('input[data-service="anthropic"]')).to_be_checked()
    expect(card.locator('[data-env="api_key"]')).to_be_visible()
    expect(card.locator('[data-env="base_url"]')).to_have_count(0)
    card.locator('input[data-service="openai"]').check()
    expect(card.locator('[data-env="base_url"]')).to_be_visible()
    expect(card.locator('[data-env="reasoning_effort"]')).to_be_visible()
    steps.shot_of(card, "settings-ai-api-en")
    card.locator('input[data-service="anthropic"]').check()
    expect(card.locator('[data-env="base_url"]')).to_have_count(0)
    steps.ok("settings: API key shows its fields; the address only for an OpenAI-compatible service")

    page.click("#ai-cancel")
    expect(card.locator("#ai-api")).to_have_count(0)  # back to the saved choice
    expect(page.locator("#ai-cancel")).to_be_disabled()
    expect(page.locator("#ai-save")).to_be_disabled()
    steps.ok("settings: AI Cancel puts the section back as saved")

    card.locator('input[data-ai="none"]').check()
    expect(card.locator("#ai-api")).to_have_count(0)
    page.click("#ai-save")
    expect(page.locator("#ai-settings-message")).to_contain_text("Saved.")
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["ai"] == "none"
    area("ai")
    expect(page.locator("#ai-in-use")).to_have_text("AI is off.")
    expect(page.locator("#no-ai")).to_contain_text("AI is off. Choose an AI in Settings")
    area("sets")
    expect(page.locator("#sets-list .item-list")).to_be_visible()
    expect(page.locator('[data-act="change-ai"]')).to_have_count(0)
    steps.ok("settings: No AI saved; the AI area shows the no-AI note and Question sets has no Change with AI")

    area("settings")
    page.locator('#settings-ai input[data-ai="antigravity"]').check()
    page.click("#ai-save")
    not_ready = "Gemini (Antigravity) is chosen but not ready on this computer. AI question writing is off until it is."
    expect(page.locator("#settings-ai-not-ready")).to_have_text(not_ready)
    expect(page.locator('#settings-ai input[data-ai="antigravity"]')).to_be_checked()
    expect(page.locator("#settings-ai")).not_to_contain_text("Chosen automatically")
    area("ai")
    expect(page.locator("#ai-in-use")).to_have_text("Gemini (Antigravity): not ready")  # header badge
    expect(page.locator("#no-ai")).to_contain_text(not_ready)
    lang("zh-TW")
    expect(page.locator("#ai-in-use")).to_have_text("Gemini（Antigravity）：還不能使用")
    expect(page.locator("#no-ai")).to_contain_text("已選擇 Gemini（Antigravity），但這台電腦上還不能使用。在它可以使用之前，AI 出題會關閉。")
    expect(page.locator("#ai-status button")).to_have_count(0)
    lang("en")
    area("settings")
    expect(page.locator("#settings-ai")).to_be_visible()
    steps.shot_of(page.locator("#settings-ai"), "settings-ai-not-ready-en")
    steps.ok("a chosen AI that is not ready is not replaced: the note on Settings and the AI area (no buttons there)")

    page.locator('#settings-ai input[data-ai="claude"]').check()
    page.click("#ai-save")
    area("ai")
    expect(page.locator("#ai-in-use")).to_contain_text("Claude Code")
    steps.ok("settings: Claude Code chosen again and in use")
    r = httpx.post(base + "/api/settings", json={"ai": None}, headers={"X-Console": "1"})
    assert r.status_code == 200, r.text  # back to automatic for the steps below
    page.reload()
    area("ai")

    AI["available"] = []
    area("settings")
    page.click("#settings-ai-check")
    page.click("#settings-ai-help")
    expect(page.locator("#settings-help")).to_contain_text("Claude Code (recommended)")
    area("ai")
    expect(page.locator("#no-ai")).to_contain_text("AI question writing needs an AI on this computer.", timeout=20000)
    expect(page.locator("#no-ai")).to_contain_text("Choose or set up an AI under AI in Settings.")
    expect(page.locator("#no-ai")).to_contain_text("make-ars-questions skill in claude.ai")
    expect(page.locator("#no-ai button")).to_have_count(0)
    steps.shot(page, "ai-none-en")
    steps.ok("no AI: Check again and How to add an AI in Settings; the AI area shows the note without buttons")

    # -- class: same Wi-Fi, no AI --------------------------------------------------------------------------
    area("settings")
    radios = page.locator('#settings-tunnel input[name="tunnel"]')
    assert [radios.nth(i).get_attribute("value") for i in range(radios.count())] == [
        "quick", "named", "pinggy", "pinggy-pro", "public_url", "none"]
    good = write_tunnel_config(scratch / "tunnel-good", "config.yml", True)
    bad = write_tunnel_config(scratch / "tunnel-bad", "config.yml", False)
    page.check('input[data-tunnel="named"]')
    expect(page.locator("#tunnel-config-path")).to_have_text("No file chosen")
    DIALOG["path"] = good
    page.click("#tunnel-config-choose")
    expect(page.locator("#tunnel-config-path")).to_have_text(good)
    expect(page.locator("#tunnel-config-check")).to_have_text("Address: https://vote.example.com (port 8000)")
    expect(page.locator('input[data-tunnel="named"]')).to_be_checked()
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert saved["tunnel"] == "named" and saved["tunnel_config"] == good, saved  # choosing a file saves it
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-named-en")
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert saved["tunnel"] == "named" and saved["tunnel_config"] == good, saved
    expect(page.locator("#tunnel-cancel")).to_be_disabled()
    page.check('input[data-tunnel="none"]')
    expect(page.locator("#tunnel-cancel")).to_be_enabled()
    page.click("#tunnel-cancel")
    expect(page.locator('input[data-tunnel="named"]')).to_be_checked()
    expect(page.locator("#tunnel-save")).to_be_disabled()
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["tunnel"] == "named"
    steps.ok("settings: How the audience joins Cancel puts the section back as saved")
    DIALOG["path"] = bad
    page.click("#tunnel-config-choose")
    expect(page.locator("#tunnel-config-check")).to_contain_text("This config file can't be used:")
    expect(page.locator("#tunnel-config-check")).to_contain_text("http://127.0.0.1:")
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-named-bad-en")
    # The same file, fixed on disk meanwhile, shows the new check at once.
    fixed = write_tunnel_config(scratch / "tunnel-bad", "config.yml", True)
    assert fixed == bad
    page.click("#tunnel-config-choose")
    expect(page.locator("#tunnel-config-check")).to_have_text("Address: https://vote.example.com (port 8000)")
    write_tunnel_config(scratch / "tunnel-bad", "config.yml", False)
    page.click("#tunnel-config-choose")
    expect(page.locator("#tunnel-config-check")).to_contain_text("This config file can't be used:")
    DIALOG["path"] = None  # Cancel keeps the file
    page.click("#tunnel-config-choose")
    expect(page.locator("#tunnel-config-path")).to_have_text(bad)
    steps.ok("settings: my Cloudflare named tunnel: file dialog, address and port, a bad file shows why, Save keeps it")
    lang("zh-TW")
    area("settings")
    expect(page.locator('input[data-tunnel="named"]')).to_be_checked()
    expect(page.locator("#tunnel-config-check")).to_contain_text("這個設定檔無法使用：")
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-named-zh-TW")
    lang("en")
    area("settings")
    # -- import a named tunnel from its zip (HOME is a scratch folder, see main) --------------------------
    uid = "0a1b2c3d-1111-2222-3333-444455556666"
    yml = f"tunnel: {uid}\ningress:\n  - hostname: room7.example.site\n    service: http://127.0.0.1:8000\n  - service: http_status:404\n"
    cred = '{"AccountTag":"a","TunnelSecret":"s3cret","TunnelID":"%s"}' % uid

    def tzip(name: str, files: dict) -> str:
        path = scratch / name
        with zipfile.ZipFile(path, "w") as zf:
            for n, d in files.items():
                zf.writestr(n, d)
        return str(path)
    good_zip = tzip("tunnel-good.zip", {"room7.example.site.yml": yml, f"{uid}.json": cred})
    changed_zip = tzip("tunnel-changed.zip", {"room7.example.site.yml": yml + "# changed\n", f"{uid}.json": cred})
    bad_zip = tzip("tunnel-bad.zip", {"notes.txt": "hello"})
    cf = Path(os.environ["HOME"]) / ".cloudflared"
    assert not cf.exists()
    expect(page.locator("#tunnel-config-import")).to_have_text("Import tunnel file (.zip)…")
    expect(page.locator("#tunnel-import-replace")).to_have_count(0)
    DIALOG["zip"] = good_zip
    page.click("#tunnel-config-import")
    expect(page.locator("#tunnel-config-path")).to_have_text(str(cf / "room7.example.site.yml"))
    expect(page.locator("#tunnel-config-check")).to_have_text("Address: https://room7.example.site (port 8000)")
    expect(page.locator("#tunnel-message")).to_have_text("Imported room7.example.site.yml.")
    assert (cf / f"{uid}.json").read_text() == cred
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-imported-en")
    DIALOG["zip"] = changed_zip
    page.click("#tunnel-config-import")
    expect(page.locator("#tunnel-import-replace")).to_be_visible()
    expect(page.locator("#tunnel-import-replace")).to_contain_text("room7.example.site.yml is already in the .cloudflared folder and is different. Replace it?")
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-replace-en")
    page.click("#tunnel-import-replace-no")
    expect(page.locator("#tunnel-import-replace")).to_have_count(0)
    assert (cf / "room7.example.site.yml").read_text() == yml
    page.click("#tunnel-config-import")
    expect(page.locator("#tunnel-import-replace")).to_be_visible()
    lang("zh-TW")
    area("settings")
    expect(page.locator("#tunnel-import-replace")).to_contain_text("已經在 .cloudflared 資料夾裡，而且內容不同。要取代嗎？")
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-replace-zh-TW")
    lang("en")
    area("settings")
    page.click("#tunnel-import-replace-yes")
    expect(page.locator("#tunnel-import-replace")).to_have_count(0)
    expect(page.locator("#tunnel-message")).to_have_text("Imported room7.example.site.yml.")
    assert (cf / "room7.example.site.yml").read_text() == yml + "# changed\n"
    DIALOG["zip"] = bad_zip
    page.click("#tunnel-config-import")
    expect(page.locator("#tunnel-message")).to_contain_text(
        "This zip is not a tunnel file. The zip must hold exactly one .yml and one .json file")
    lang("zh-TW")
    area("settings")
    page.click("#tunnel-config-import")
    expect(page.locator("#tunnel-message")).to_contain_text("這個 zip 不是 tunnel 檔案。zip 裡必須剛好有一個 .yml 檔")
    lang("en")
    area("settings")
    # A waiting Replace question goes away when another way to join is chosen.
    DIALOG["zip"] = good_zip
    (cf / "room7.example.site.yml").write_text(yml + "# changed by hand\n")
    page.click("#tunnel-config-import")
    expect(page.locator("#tunnel-import-replace")).to_be_visible()
    page.check('input[name="tunnel"][value="quick"]')
    expect(page.locator("#tunnel-import-replace")).to_have_count(0)
    page.check('input[name="tunnel"][value="named"]')
    (cf / "room7.example.site.yml").write_text(yml + "# changed\n", newline="")  # as in the zip (no CRLF on Windows)
    DIALOG["zip"] = None  # Cancel keeps everything
    page.click("#tunnel-config-import")
    expect(page.locator("#tunnel-config-path")).to_have_text(str(cf / "room7.example.site.yml"))
    steps.ok("settings: import a tunnel zip: good, changed (Cancel keeps, Replace writes), bad zip message in both languages, zh-TW question, Replace question dropped when leaving the named tunnel")
    # An answer that arrives late (an import finishing, the poll showing the new tunnel file) draws the section again:
    # what is typed meanwhile stays in the draft and the field.
    DIALOG["zip"] = changed_zip
    page.evaluate("""() => { const f = window.fetch; window.fetch = async (u, ...a) => { const r = await f(u, ...a);
      if (String(u).includes('tunnel-config/import')) await new Promise(k => setTimeout(k, 1500)); return r; }; }""")
    page.click("#tunnel-config-import")
    page.check('input[data-tunnel="public_url"]')
    page.fill("#public-url", "https://typed.example.org")
    page.fill("#public-port", "80")
    page.focus("#public-url")
    expect(page.locator("#tunnel-message")).to_have_text("Imported room7.example.site.yml.")
    expect(page.locator('input[data-tunnel="public_url"]')).to_be_checked()
    expect(page.locator("#public-url")).to_have_value("https://typed.example.org")
    expect(page.locator("#public-port")).to_have_value("80")
    expect(page.locator("#public-url")).to_be_focused()
    expect(page.locator("#tunnel-save")).to_be_enabled()
    steps.ok("settings: what is typed in my own address survives a late import answer (draft, value and focus kept)")
    page.check('input[data-tunnel="public_url"]')
    page.fill("#public-url", "https://ars.example.org")
    page.fill("#public-port", "80")
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Something in the request is not right.")
    page.fill("#public-port", "8123")
    steps.shot_of(page.locator("#settings-tunnel"), "settings-tunnel-public-en")
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert saved["tunnel"] == "public_url" and saved["public_port"] == 8123, saved
    steps.ok("settings: my own address with a port: 80 is refused, 8123 saved")
    page.fill("#public-port", "")  # a garbled port never blocks saving another choice
    page.check('input[data-tunnel="none"]')
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["tunnel"] == "none"
    steps.ok("settings: same Wi-Fi only saved")
    check_pinggy(page, base, data, steps, area, lang)

    # -- presenter screen: key and port ---------------------------------------------------------------------
    expect(page.locator("#settings-presenter h2, #settings-presenter h3").first).to_have_text("Presenter screen")
    assert page.get_attribute("#presenter-key", "type") == "password"
    expect(page.locator("#presenter-port")).to_have_value("8000")
    expect(page.locator("#presenter-save")).to_be_disabled()
    expect(page.locator("#presenter-cancel")).to_be_disabled()
    expect(page.locator("#presenter-port-own")).to_have_count(0)  # Same Wi-Fi uses this port
    page.fill("#presenter-key", "ab c")
    page.fill("#presenter-port", "8456")
    expect(page.locator("#presenter-cancel")).to_be_enabled()
    page.click("#presenter-cancel")
    expect(page.locator("#presenter-key")).to_have_value("")
    expect(page.locator("#presenter-port")).to_have_value("8000")
    expect(page.locator("#presenter-save")).to_be_disabled()
    steps.ok("settings: Presenter screen Cancel puts the section back as saved")
    page.fill("#presenter-key", "ab c")
    page.click("#presenter-save")
    expect(page.locator("#presenter-message")).to_contain_text("It cannot contain spaces.")
    page.fill("#presenter-key", "abc")
    page.click("#presenter-save")
    expect(page.locator("#presenter-message")).to_contain_text("Use 4 to 200 characters.")
    page.fill("#presenter-key", "slides-2026")
    page.fill("#presenter-port", "80")
    page.click("#presenter-save")
    expect(page.locator("#presenter-message")).to_contain_text("Something in the request is not right.")
    page.fill("#presenter-port", "8456")
    steps.shot_of(page.locator("#settings-presenter"), "settings-presenter-en")
    page.click("#presenter-save")
    expect(page.locator("#presenter-message")).to_contain_text("Saved.")
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert "presenter_key" not in saved and saved["engine_port"] == 8456, saved  # the key is kept in .env (C20)
    assert read_env(data)["SIMPLE_ARS_PRESENTER_KEY"] == "slides-2026"
    expect(page.locator("#presenter-save")).to_be_disabled()
    assert page.get_attribute("#presenter-key", "type") == "password"
    page.click("#presenter-key-show")
    assert page.get_attribute("#presenter-key", "type") == "text"
    expect(page.locator("#presenter-key-show")).to_have_attribute("aria-label", "Hide the key")
    expect(page.locator("#presenter-key-show")).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("document.activeElement.id") == "presenter-key"
    page.click("#presenter-key-show")
    assert page.get_attribute("#presenter-key", "type") == "password"
    expect(page.locator("#presenter-key-show")).to_have_attribute("aria-label", "Show the key")
    assert page.evaluate("document.getElementById('presenter-key').getBoundingClientRect().width") == \
        page.evaluate("document.getElementById('presenter-port').getBoundingClientRect().width")
    assert page.evaluate("document.getElementById('presenter-key').getBoundingClientRect().left") == \
        page.evaluate("document.getElementById('presenter-port').getBoundingClientRect().left")
    steps.shot_of(page.locator("#settings-presenter"), "settings-presenter-saved-en")
    lang("zh-TW")
    area("settings")
    expect(page.locator("#presenter-key-show")).to_have_attribute("aria-label", "顯示金鑰")
    steps.shot_of(page.locator("#settings-presenter"), "settings-presenter-saved-zh-TW")
    page.click("#presenter-key-show")
    expect(page.locator("#presenter-key-show")).to_have_attribute("aria-label", "隱藏金鑰")
    assert page.evaluate("document.getElementById('presenter-key').getBoundingClientRect().width") == \
        page.evaluate("document.getElementById('presenter-port').getBoundingClientRect().width")
    steps.shot_of(page.locator("#settings-presenter"), "settings-presenter-shown-zh-TW")
    lang("en")
    area("settings")
    steps.ok("settings: the eye reads the presenter key and keeps focus")
    page.click("#presenter-random")
    expect(page.locator("#presenter-key")).to_have_value("")
    expect(page.locator("#presenter-save")).to_be_enabled()
    expect(page.locator("#presenter-cancel")).to_be_enabled()
    expect(page.locator("#presenter-random")).to_be_hidden()  # the draft has no key now
    expect(page.locator("#presenter-key-show")).to_have_count(1)
    assert read_env(data)["SIMPLE_ARS_PRESENTER_KEY"] == "slides-2026"  # nothing saved yet
    page.click("#presenter-cancel")
    expect(page.locator("#presenter-key")).to_have_value("slides-2026")
    expect(page.locator("#presenter-random")).to_be_visible()
    page.click("#presenter-random")
    page.click("#presenter-save")
    expect(page.locator("#presenter-message")).to_contain_text("Saved.")
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert "SIMPLE_ARS_PRESENTER_KEY" not in read_env(data) and saved["engine_port"] == 8456, saved
    expect(page.locator("#presenter-key")).to_have_value("")
    expect(page.locator("#presenter-random")).to_have_count(0)  # no key saved: no button
    page.fill("#presenter-key", "slides-2026")
    page.click("#presenter-save")
    expect(page.locator("#presenter-message")).to_contain_text("Saved.")
    expect(page.locator("#presenter-random")).to_have_count(1)
    steps.ok("settings: the random-key button empties the key in the draft; Save saves it, Cancel restores it")
    page.check('input[data-tunnel="public_url"]')
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    expect(page.locator("#presenter-port-own")).to_contain_text("My own address")
    expect(page.locator("#presenter-port-own")).to_contain_text("8123")
    page.check('input[data-tunnel="named"]')
    page.click("#tunnel-save")
    expect(page.locator("#presenter-port-own")).to_contain_text("named tunnel")
    page.check('input[data-tunnel="none"]')
    page.click("#tunnel-save")
    expect(page.locator("#tunnel-message")).to_contain_text("Saved.")
    expect(page.locator("#presenter-port-own")).to_have_count(0)
    steps.ok("settings: Presenter screen: password field, bad key and port refused, saved; the note names the port of my own address / named tunnel")

    # -- PowerPoint: this system's view, then Windows (fake registry and download) and Linux (hidden) ---------
    check_powerpoint(page, data, steps, area, lang)

    # -- support logs ----------------------------------------------------------------------------------------
    page.click("#support-logs")
    expect(page.locator("#support-path")).to_contain_text("support-logs-")
    zips = list((data / "logs").glob("support-logs-*.zip"))
    assert len(zips) == 1, zips
    expect(page.locator("#support-path")).to_contain_text(str(zips[0]))
    with zipfile.ZipFile(zips[0]) as z:
        assert "about.txt" in z.namelist() and "console.log" in z.namelist(), z.namelist()
    expect(page.locator("#support-open")).to_be_visible()
    steps.ok("settings: Save logs for support makes a zip in the logs folder and shows its path and Open folder")

    area("class")
    H = {"X-Console": "1"}
    deep = httpx.post(base + "/api/folders/create", json={"parent": "", "name": "Picker term"}, headers=H).json()["path"]
    deeper = httpx.post(base + "/api/folders/create", json={"parent": deep, "name": "Week 9"}, headers=H).json()["path"]
    deep_stem = httpx.post(base + "/api/sets/create", json={"title": "Zebra crossing quiz", "language": "en",
                                                            "folder": deeper}, headers=H).json()["stem"]
    pick_set("Circuits sheet", stem)
    folder = stem.rpartition("/")[0]
    expect(page.locator("#class-set")).to_have_attribute("data-value", stem)
    expect(page.locator("#class-set .set-picker-title")).to_have_text("Circuits sheet")  # the title, not the file name
    if folder:
        expect(page.locator("#class-set .set-picker-path")).to_have_text(" / ".join(folder.split("/")))
    steps.ok("class: the set picker shows the set's title (with its folder), not its file name")
    page.click("#class-set")
    expect(page.locator("#class-set-search")).to_be_focused()
    expect(page.locator(f'#class-set-list [data-value="{stem}"]')).to_have_attribute("aria-selected", "true")
    page.keyboard.press("Escape")
    expect(page.locator("#class-set-list")).to_be_hidden()
    expect(page.locator("#class-set")).to_be_focused()
    page.click("#class-set")
    page.locator(".set-picker-head .crumb").first.click()  # Top level
    expect(page.locator(".set-picker-head")).to_contain_text("Top level")
    page.locator(f'#class-set-list [data-kind="folder"][data-value="{deep}"]').click()
    expect(page.locator(".set-picker-head")).to_contain_text("Picker term")
    sub = page.locator(f'#class-set-list [data-kind="folder"][data-value="{deeper}"]')
    expect(sub).to_contain_text("1 set")
    page.keyboard.press("ArrowRight")  # the highlighted row is Week 9: open it with the keyboard
    expect(page.locator(f'#class-set-list [data-value="{deep_stem}"]')).to_be_visible()
    page.keyboard.press("ArrowLeft")  # and back up one folder
    expect(sub).to_be_visible()
    sub.click()
    page.locator(f'#class-set-list [data-value="{deep_stem}"]').click()
    expect(page.locator("#class-set")).to_have_attribute("data-value", deep_stem)
    expect(page.locator("#class-set .set-picker-path")).to_have_text("Picker term / Week 9")
    steps.ok("class: the set picker opens folders (click, arrow keys) and picks a set in a subfolder")
    page.click("#class-set")
    page.keyboard.type("zebra")
    found = page.locator('#class-set-list [data-kind="set"]')
    expect(found).to_have_count(1)
    expect(found.first).to_contain_text("Picker term / Week 9")
    page.keyboard.type("-nothing")
    expect(page.locator("#class-set-list")).to_contain_text("No sets match")
    page.fill("#class-set-search", "circuits")
    expect(found.first).to_have_attribute("data-value", stem)
    page.keyboard.press("Enter")
    expect(page.locator("#class-set")).to_have_attribute("data-value", stem)
    steps.ok("class: search in the set picker finds sets in every folder, says when none match, Enter picks")
    steps.shot(page, "class-start-en")
    page.click("#class-start")
    expect(page.locator("#class-running")).to_be_visible(timeout=90000)
    presenter = page.locator("#link-presenter input").input_value()
    audience = page.locator("#link-audience input").input_value()
    assert presenter.startswith("http") and "key=" in presenter, presenter
    assert audience.startswith("http"), audience
    expect(page.locator("#class-running")).to_contain_text("None")  # AI in use
    expect(page.locator("#class-elapsed")).not_to_have_text("")
    steps.ok("class started: presenter and audience links, AI in use, time since start")
    with context.expect_page() as popup_info:
        page.click("#class-open-presenter")
    popup = popup_info.value
    popup.wait_for_load_state()
    assert popup.url.startswith(presenter.split("?")[0]), popup.url
    popup.get_by_role("button", name=re.compile("Next")).first.click()  # question 1, and a vote to save
    popup.get_by_role("button", name=re.compile("Start")).first.click()
    popup.wait_for_timeout(1500)
    popup.close()
    steps.ok("Open presenter page opens the engine's presenter page (a vote started on question 1)")
    with context.expect_page() as popup_info:
        page.click("#class-phone-qr")
    popup = popup_info.value
    popup.wait_for_load_state()
    assert "/present/qr" in popup.url and "key=" not in popup.url, popup.url  # 1.7.0 drops the key from the address bar
    expect(popup.locator(".qr svg")).to_be_visible()
    popup.close()
    steps.ok("Run the class from my phone opens the engine's QR page for the presenter page")
    page.locator("#link-audience button").click()  # the copy icon button
    expect(page.locator("#link-audience .copy-note")).to_have_text("Copied")
    steps.ok("Copy copies the audience link")
    steps.shot(page, "class-running-en")
    lang("zh-TW")
    expect(page.locator("#class-open-presenter")).to_have_text("開啟簡報者頁面")
    steps.shot(page, "class-running-zh-TW")
    lang("en")
    page.click("#class-look-set")
    expect(page.locator(".editor-locked")).to_be_visible()
    expect(page.locator("#editor-save")).to_be_disabled()
    page.click("#editor-back")
    area("class")
    expect(page.locator("#class-running")).to_be_visible()
    steps.ok("Look at the set on the running class opens the set read-only")
    page.click("#class-stop")
    page.locator("#class-running .confirm button.danger").click()
    expect(page.locator("#class-results")).to_be_visible(timeout=180000)
    expect(page.locator("#open-results")).to_be_visible()
    status = httpx.get(base + "/api/state").json()["class"]
    assert status["state"] == "finished" and status["results"]["run_dir"] and status["results"]["zip"], status
    assert status["results"]["report"] or status["results"]["report_error"], status
    steps.ok("class stopped: results with Open results folder" + (" and Open report" if status["results"]["report"] else ""))
    steps.shot(page, "class-finished-en")

    # -- about ---------------------------------------------------------------------------------------------
    area("about")
    from simple_ars_console import __version__ as console_version
    expect(page.locator("#about-console-version")).to_have_text(console_version)
    expect(page.locator("#about-core-version")).not_to_have_text("")
    expect(page.locator("#about-repo")).to_have_attribute("href", "https://github.com/samsonchen/simple-ars")
    expect(page.locator("#about")).to_contain_text("Samson Chen")
    expect(page.locator("#about")).not_to_contain_text("null")
    lang("zh-TW")
    expect(page.locator("#about-site")).to_have_attribute("href", "https://samsonchen.github.io/simple-ars/zh-tw/")
    lang("en")
    steps.ok("About: what it is, the author, the source code, the website and both versions")

    # -- every area in both languages ----------------------------------------------------------------------
    for code in ("en", "zh-TW"):
        lang(code)
        for name in ("sets", "ai", "class", "results", "settings", "about"):
            area(name)
            steps.shot(page, f"area-{name}-{code}")
    steps.ok("screenshots of every area in English and Traditional Chinese")

    # -- Settings: the question sets folder ----------------------------------------------------------------------
    lang("en")
    default_dir = data / "sets"
    synced = scratch / "Dropbox" / "ARS sets"
    synced.mkdir(parents=True)
    (synced / "From Dropbox.yaml").write_text(
        "title: Shared quiz\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: Yes?\n"
        "    options: [\"Yes\", \"No\"]\n", encoding="utf-8")
    area("sets")
    page.locator(f'.set-row[data-stem="{stem}"] [data-act="edit"]').click()
    page.locator('#set-fields [data-key="subtitle"]').fill("Not saved yet")
    area("settings")
    card = page.locator("#settings-sets-dir")
    expect(card.locator("#sets-dir-path")).to_have_text(str(default_dir))  # the whole path, never cut
    expect(card.locator("#sets-dir-default-name")).to_be_visible()
    expect(card.locator("#sets-dir-default")).to_have_count(0)
    DIALOG["folder"] = str(synced)
    card.locator("#sets-dir-choose").click()
    expect(card.locator("#sets-dir-message")).to_contain_text("The editor has unsaved changes.")
    expect(card.locator("#sets-dir-question")).to_have_count(0)
    steps.ok("settings: the folder can't change while the editor has unsaved changes")
    area("sets")
    page.click("#editor-back")
    page.locator(".toolbar .confirm button.danger").click()
    page.locator(f'.set-row[data-stem="{stem}"] [data-act="edit"]').click()  # open, nothing changed
    expect(page.locator("#editor-save")).to_be_visible()
    area("settings")
    card = page.locator("#settings-sets-dir")
    card.locator("#sets-dir-choose").click()
    expect(card.locator("#sets-dir-question")).to_contain_text(str(synced))
    expect(card.locator("#sets-dir-move")).to_be_visible()
    steps.shot_of(card, "settings-sets-dir-en")
    lang("zh-TW")
    area("settings")
    card = page.locator("#settings-sets-dir")
    expect(card.locator("#sets-dir-use")).to_have_text("直接使用這個資料夾")
    steps.shot_of(card, "settings-sets-dir-zh-TW")
    lang("en")
    area("settings")
    card = page.locator("#settings-sets-dir")
    card.locator("#sets-dir-use").click()
    expect(card.locator("#sets-dir-message")).to_contain_text("The question sets folder was changed.")
    expect(card.locator("#sets-dir-path")).to_have_text(str(synced))
    expect(card.locator("#sets-dir-default-name")).to_have_count(0)
    saved = json.loads((data / "settings.json").read_text(encoding="utf-8"))
    assert saved["sets_dir"] == str(synced) and saved["open_folder"] == "", saved
    assert (default_dir / f"{stem}.yaml").is_file()  # "as it is": the sets stay in the old folder
    card.locator("#sets-dir-open").click()
    page.wait_for_timeout(300)
    last = OPENED_DIRS[-1] if OPENED_DIRS else ""
    assert str(synced.resolve()) in (last if isinstance(last, str) else " ".join(last)), OPENED_DIRS
    area("sets")
    expect(page.locator("#editor-save")).to_have_count(0)  # the editor closed with the old folder
    expect(page.locator('.set-row[data-stem="From Dropbox"]')).to_contain_text("Shared quiz")
    expect(page.locator(f'.set-row[data-stem="{stem}"]')).to_have_count(0)
    steps.ok("settings: Choose folder… (fake dialog) and Use this folder as it is: the tab lists that folder; "
             "Open folder opens it; an open editor closes")

    gone = scratch / "Dropbox" / "ARS sets (offline)"
    synced.rename(gone)
    expect(page.locator("#sets-missing")).to_be_visible(timeout=20000)
    expect(page.locator("#sets-missing #sets-dir-choose")).to_be_visible()
    steps.shot(page, "sets-missing-en")
    expect(page.locator("#welcome-add")).to_be_visible(timeout=20000)
    page.click("#welcome-add")
    toast = page.locator("#page-message .toast.error")
    expect(toast).to_be_visible()
    page.wait_for_timeout(5000)  # several state polls: an action's error is not closed by them
    expect(toast).to_be_visible()
    toast.locator(".toast-close").click()
    expect(toast).to_have_count(0)
    steps.ok("Add the samples with the chosen folder missing: the error stays until closed")
    other = scratch / "Other sets"
    other.mkdir()
    DIALOG["folder"] = str(other)
    page.locator("#sets-missing #sets-dir-choose").click()
    expect(page.locator("#sets-missing #sets-dir-move")).to_have_count(0)
    page.locator("#sets-missing #sets-dir-use").click()
    expect(page.locator("#sets-missing")).to_have_count(0, timeout=20000)
    expect(page.locator("#sets-empty")).to_be_visible()
    steps.ok("a missing question sets folder: the tab says so and offers Choose folder… (no Move my sets there)")

    area("settings")
    card = page.locator("#settings-sets-dir")
    card.locator("#sets-dir-default").click()
    card.locator("#sets-dir-use").click()
    expect(card.locator("#sets-dir-path")).to_have_text(str(default_dir))
    expect(card.locator("#sets-dir-default")).to_have_count(0)
    area("sets")
    expect(page.locator(f'.set-row[data-stem="{stem}"]')).to_be_visible()
    assert json.loads((data / "settings.json").read_text(encoding="utf-8"))["sets_dir"] == ""
    steps.ok("settings: Use the default folder brings the console's own folder back")

    # -- Results: past classes, Make report, the message about a lost class -----------------------------------
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
    from test_runs import make_run
    from simple_ars_console import app as app_module
    rdata = scratch / "data-results"
    (rdata / "runs").mkdir(parents=True)
    (rdata / "settings.json").write_text(json.dumps({"ui_language": "en", "ai": "none"}),
                                         encoding="utf-8")
    make_run(rdata / "runs", "20261217-140500", report=True)             # stopped, with a report
    lost_run = make_run(rdata / "runs", "20261217-101200", stop=False)  # the computer shut down in class
    make_run(rdata / "runs", "20261216-093000", votes=False)            # opened, nobody answered
    (rdata / "class.json").write_text(json.dumps({
        "pid": None, "port": 1, "set": "week-1", "run_dir": str(lost_run), "presenter_url": None,
        "started_at": "x", "report_pending": False}), encoding="utf-8")
    opened: list[Path] = []
    real_open = app_module.open_path
    app_module.open_path = lambda p: opened.append(Path(p))
    trashed.clear()
    base4, stop4 = start_console(rdata)
    try:
        page.goto(base4 + "/")
        lang("en")
        area("class")
        expect(page.locator("#class-lost")).to_contain_text("Results")
        steps.shot(page, "class-lost-en")
        page.click("#class-lost-results")
        expect(page.locator("#area")).to_have_attribute("data-area", "results")
        rows = page.locator(".run-row")
        expect(rows).to_have_count(3)
        statuses = [rows.nth(i).locator(".status-line").inner_text() for i in range(3)]
        assert statuses == ["Report ready", "Did not stop", "No answers"], statuses
        expect(page.locator("#results .page-desc")).to_contain_text("Your classes, newest first.")
        expect(rows.nth(0)).to_contain_text("1 question answered")
        expect(rows.nth(1)).to_contain_text("The computer may have shut down during class.")
        # each row: Open folder (quiet) and the main action on the row, the rest in its ⋯ menu
        report_row = (["Open folder", "Open report"], ["Make report again", "Delete"])
        run_actions(rows.nth(0), *report_row)
        run_actions(rows.nth(1), ["Open folder", "Make report"], ["Delete"])
        run_actions(rows.nth(2), ["Open folder"], ["Delete"])
        steps.shot(page, "results-en")
        lang("zh-TW")
        expect(page.locator("nav.tabs button[data-area=results]")).to_have_text("結果")
        statuses = [rows.nth(i).locator(".status-line").inner_text() for i in range(3)]
        assert statuses == ["報告已完成", "沒有正常結束", "沒有作答"], statuses
        steps.shot(page, "results-zh-TW")
        lang("en")
        steps.ok("lost class message: Go to Results opens the tab; three rows with their statuses and buttons")
        page.goto(base4 + "/")
        expect(page.locator("#class-lost")).to_have_count(0)
        area("class")
        expect(page.locator("#class-lost")).to_have_count(0)
        steps.ok("the lost class message shows only once")
        area("results")
        rows = page.locator(".run-row")
        rows.nth(0).get_by_role("button", name="Open folder").click()
        rows.nth(0).get_by_role("button", name="Open report").click()
        page.wait_for_timeout(300)
        assert [p.name for p in opened] == ["20261217-140500", "ars_report_20261217-140500.pdf"], opened
        steps.ok("Open folder and Open report open the class's folder and its report")
        rows.nth(1).get_by_role("button", name="Make report").click()
        expect(rows.nth(1).locator(".status-line")).to_have_text("Report ready", timeout=90000)
        run_actions(rows.nth(1), *report_row)
        assert list(lost_run.glob("ars_report_*")), list(lost_run.iterdir())
        assert (lost_run / "sessions.csv").is_file()
        steps.shot(page, "results-made-en")
        steps.ok("Make report on the class that did not stop finishes it: Report ready, Open report")

        empty_run = rdata / "runs" / "20261216-093000"
        act(rows.nth(2), "delete")
        expect(rows.nth(2).locator(".confirm")).to_contain_text("Move this class to the")
        rows.nth(2).get_by_role("button", name="No").click()
        expect(rows.nth(2).locator(".confirm")).to_have_count(0)
        assert empty_run.is_dir()
        act(rows.nth(2), "delete")
        steps.shot(page, "results-delete-en")
        rows.nth(2).get_by_role("button", name="Yes").click()
        expect(rows).to_have_count(2)
        expect(page.locator("#results-message")).to_contain_text("The class was moved to the")
        assert trashed == [empty_run] and not empty_run.exists(), trashed
        steps.ok("Delete asks first; No keeps the class, Yes moves it to the system trash and the row goes")
        search = page.locator("#results-search")
        expect(search).to_be_visible()
        search.fill("20261217-1012")  # a run folder name
        expect(rows).to_have_count(1)
        expect(rows.first).to_have_attribute("data-run", "20261217-101200")
        expect(page.locator("#results-count")).to_have_text("1 of 2")
        run_actions(rows.first, *report_row)  # a found row keeps its actions
        search.fill("no such class")
        expect(rows).to_have_count(0)
        expect(page.locator("#results-none")).to_contain_text("No results match")
        steps.shot(page, "results-search-none-en")
        search.press("Escape")
        expect(search).to_have_value("")
        expect(rows).to_have_count(2)
        expect(page.locator("#results-count")).to_have_text("")
        steps.ok("Results search: filters by folder name with a count, says when none match, Escape clears it")
    finally:
        app_module.open_path = real_open
        stop4()

    # -- the samples: Add the samples (on a new data folder) ----------------------------------------------
    from simple_ars_console import samples as samples_mod
    wanted = []
    for path in sorted(samples_mod.default_dir().glob("sample*.yaml")):
        if not path.name.endswith(".zh-TW.yaml"):
            wanted.append(re.search(r"^title:\s*(.+)$", path.read_text(encoding="utf-8"), re.M).group(1).strip("\"' "))
    base2, stop2 = start_console(scratch / "data-add")
    try:
        page.goto(base2 + "/")
        page.click('#welcome button[data-lang="en"]')
        expect(page.locator("#welcome-add")).to_be_visible()
        steps.shot(page, "welcome-samples-en")
        page.click("#welcome-add")
        expect(page.locator("#welcome .welcome")).to_have_count(0)
        expect(page.locator("#area")).to_have_attribute("data-area", "sets")
        expect(page.locator("#page-message")).to_contain_text(
            f'Added {len(wanted)} sample sets to the folder "Samples".')
        expect(page.locator("#sets-path")).to_contain_text("Top level › Samples")
        for title in wanted:
            expect(page.locator("#sets-list")).to_contain_text(title)
        assert sorted(p.name for p in (scratch / "data-add" / "sets").iterdir()) == ["Samples"]
        steps.shot(page, "welcome-added-en")
    finally:
        stop2()
    steps.ok(f"Add the samples: {len(wanted)} English sets in a new folder Samples, opened; the notice says how many")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # Chinese in step names, also into a pipe on Windows
    scratch = Path(tempfile.mkdtemp(prefix="console-ui-check-"))
    # never the real Trash or Recycle Bin: a deleted folder goes to the scratch folder instead
    trash_mod.send2trash = lambda p: (trashed.append(Path(p)), shutil.move(p, scratch / f"trash-{len(trashed)}-{Path(p).name}"))
    keep_browsers()
    os.environ["HOME"] = os.environ["USERPROFILE"] = str(scratch / "home")  # the tunnel import writes ~/.cloudflared
    data = scratch / "data"
    data.mkdir()
    shots = scratch / "shots"
    shots.mkdir()
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    store = SetStore(data)
    app = create_app(data, detect=fake_detect, proposals=Proposals(store, fake_call_ai), port=port,
                     choose_file=fake_choose_file, choose_folder=fake_choose_folder, open_runner=OPENED_DIRS.append)
    CONSOLES[base] = app.state.console
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            if httpx.get(base + "/api/healthz", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    steps = Steps(shots)
    failed = False
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(locale="en-US", viewport={"width": 1280, "height": 900}, accept_downloads=True)
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
        page = context.new_page()
        problems: list[str] = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        try:
            run(page, base, data, scratch, steps, context, store)  # the app's own store (locks live in it)
            if problems:
                raise AssertionError("errors in the page: " + "; ".join(problems))
        except Exception as e:
            failed = True
            page.screenshot(path=str(shots / "FAILED.png"), full_page=True)
            print(f"FAIL after step {steps.n}: {type(e).__name__}: {e}", flush=True)
            if problems and not str(e).startswith("errors in the page"):
                print("errors in the page: " + "; ".join(problems), flush=True)
        finally:
            browser.close()
    app.state.console.classrun.shutdown()
    server.should_exit = True
    thread.join(timeout=10)
    print(f"Screenshots: {shots}")
    print("FAILED" if failed else "ALL STEPS OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
