"""The console page's text: both languages complete, no Simplified Chinese, no browser storage."""
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from simple_ars_console import app as app_module
from simple_ars_console.aidetect import AiStatus

STATIC = Path(app_module.__file__).parent / "static"
I18N = STATIC / "i18n"
H = {"X-Console": "1"}

# Characters only Simplified Chinese uses (each has a different Traditional form).
SIMPLIFIED_ONLY = ("们这说题设开关图选项语时间数学个发动为会对应实现进还输认证检错误链复删导档编辑资夹结东载网络储显"
                   "页报试运启计写讯择单双无线头条组级历记录预览换种类样从")


def load(name: str) -> dict:
    return json.loads((I18N / name).read_text(encoding="utf-8"))


def page_scripts() -> list[Path]:
    return [STATIC / "console.js", *sorted((STATIC / "js").glob("*.js"))]


def test_same_keys_in_both_languages():
    en, zh = load("en.json"), load("zh-TW.json")
    assert en and set(en) == set(zh), set(en) ^ set(zh)
    for key in en:
        assert isinstance(en[key], str) and en[key].strip(), key
        assert isinstance(zh[key], str) and zh[key].strip(), key
        # the same {placeholders} in both
        assert set(re.findall(r"\{(\w+)\}", en[key])) == set(re.findall(r"\{(\w+)\}", zh[key])), key


def test_no_simplified_chinese():
    for name in ("zh-TW.json", "engine.zh-TW.json"):
        text = (I18N / name).read_text(encoding="utf-8")
        found = sorted({c for c in text if c in SIMPLIFIED_ONLY})
        assert not found, f"{name}: {found}"
    for path in [STATIC / "index.html", *page_scripts()]:
        found = sorted({c for c in path.read_text(encoding="utf-8") if c in SIMPLIFIED_ONLY})
        assert not found, f"{path.name}: {found}"


def test_engine_message_table_is_data():
    table = load("engine.zh-TW.json")
    assert isinstance(table, list) and table
    for row in table:
        assert isinstance(row, list) and len(row) == 2 and all(isinstance(x, str) and x for x in row), row


def test_every_key_used_in_js_exists():
    en = load("en.json")
    used = set()
    for path in page_scripts():
        used |= set(re.findall(r"\bt\(\s*\"([^\"]+)\"\s*[,)]", path.read_text(encoding="utf-8")))
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    used |= set(re.findall(r'data-t="([^"]+)"', html))
    assert len(used) > 50
    assert not used - set(en), sorted(used - set(en))


def test_error_codes_translated():
    en, zh = load("en.json"), load("zh-TW.json")
    for code in app_module.ERROR_CODES:
        assert f"error.{code}" in en and f"error.{code}" in zh, code


def test_no_browser_storage():
    for path in [STATIC / "index.html", *page_scripts()]:
        text = path.read_text(encoding="utf-8")
        for word in ("localStorage", "sessionStorage", "indexedDB", "document.cookie"):
            assert word not in text, f"{path.name} uses {word}"


async def _no_ai(env, api=None):
    return AiStatus()


def test_server_sets_no_cookies(tmp_path):
    c = TestClient(app_module.create_app(tmp_path, detect=_no_ai), base_url="http://127.0.0.1:8300")
    for r in (c.get("/"), c.get("/console.js"), c.get("/i18n/en.json"), c.get("/api/state"),
              c.post("/api/settings", json={"ui_language": "zh-TW"}, headers=H)):
        assert r.status_code == 200, r.request.url
        assert "set-cookie" not in r.headers
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["ui_language"] == "zh-TW"


def test_page_loads_its_parts(tmp_path):
    c = TestClient(app_module.create_app(tmp_path, detect=_no_ai), base_url="http://127.0.0.1:8300")
    html = c.get("/").text
    # relative paths: an app may serve this folder from anywhere (hosted mode)
    for sheet in ("css/tokens.css", "css/components.css", "console.css", "css/class.css", "css/editor.css",
                  "css/settings.css"):
        assert f'<link rel="stylesheet" href="{sheet}">' in html
        assert c.get("/" + sheet).status_code == 200, sheet
    assert '<script type="module" src="console.js"></script>' in html
    assert 'href="/' not in html and 'src="/' not in html
    assert "<script>" not in html and not re.search(r"\son\w+=", html)  # no inline code (strict content policies)
    assert c.get("/version.json").json()["api_version"] == app_module.API_VERSION
    assert "http://" not in html and "https://" not in html  # no CDNs
    for path in page_scripts():
        rel = path.relative_to(STATIC).as_posix()
        assert c.get("/" + rel).status_code == 200, rel
        text = path.read_text(encoding="utf-8")
        assert "innerHTML" not in text and "insertAdjacentHTML" not in text, rel


CJK = "㐀-鿿　-〿＀-￯"
HALF_WIDTH_NEXT_TO_CJK = re.compile(rf"[{CJK}][,:;!?()]|[,:;!?()][{CJK}]")


def test_taiwan_punctuation():
    texts = list(load("zh-TW.json").items()) + [(part, line) for part, line in load("engine.zh-TW.json")]
    bad = [(key, text) for key, text in texts if HALF_WIDTH_NEXT_TO_CJK.search(text)]
    assert not bad, bad


def test_engine_table_matches_real_engine_messages():
    """Every part the table looks for is in the engine's (or the console's) own message code."""
    import simple_ars
    from simple_ars_console import sets
    core = Path(simple_ars.__file__).parent
    source = "".join(p.read_text(encoding="utf-8") for p in
                     [core / "questions.py", core / "theme.py", core / "pictures.py", core / "mathtext.py",
                      Path(sets.__file__)])
    source = re.sub(r'"\s*\n\s*f?"', "", source)  # f-strings split over lines
    source += "".join(source.replace("{key}", k) for k in ("accent", "background", "text"))  # theme colors
    missing = [part for part, _ in load("engine.zh-TW.json") if part not in source]
    assert not missing, missing


def test_pictures_line_has_a_chinese_line(tmp_path):
    from PIL import Image
    from simple_ars_console.sets import check_text
    (tmp_path / "figures").mkdir()
    Image.new("RGB", (40, 30), (10, 20, 30)).save(tmp_path / "figures" / "a.png")
    text = ('title: T\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: Q\n'
            '    image: figures/a.png\n    options: ["A", "B"]\n')
    result = check_text(text, tmp_path)
    assert result.ok and result.pictures, result
    assert any(part in result.pictures for part, _ in load("engine.zh-TW.json"))


def test_page_declares_its_language_from_the_start(tmp_path):
    # Browsers decide whether to offer translation from the first lang they see, before console.js runs.
    c = TestClient(app_module.create_app(tmp_path, detect=_no_ai), base_url="http://127.0.0.1:8300")
    assert '<html lang="en">' in c.get("/").text
    assert '<html lang="zh-TW">' in c.get("/", headers={"Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"}).text
    c.post("/api/settings", json={"ui_language": "zh-TW"}, headers=H)
    assert '<html lang="zh-TW">' in c.get("/").text
    assert '<html lang="zh-TW">' in c.get("/index.html").text
    c.post("/api/settings", json={"ui_language": "en"}, headers=H)
    assert '<html lang="en">' in c.get("/", headers={"Accept-Language": "zh-TW"}).text


def test_animated_gif_warnings_have_chinese_lines(tmp_path, monkeypatch):
    import io as _io

    import simple_ars.pictures as pictures
    from PIL import Image
    from simple_ars_console.sets import check_text
    monkeypatch.setattr(pictures, "ANIMATED_GIF_WARN_BYTES", 10)
    (tmp_path / "figures").mkdir()
    imgs = [Image.new("RGB", (8, 6), c).convert("P") for c in ("red", "blue")]
    out = _io.BytesIO()
    imgs[0].save(out, "GIF", save_all=True, append_images=imgs[1:], duration=100, loop=0)
    (tmp_path / "figures" / "spin.gif").write_bytes(out.getvalue())
    text = ('title: T\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: Q\n'
            '    image: figures/spin.gif\n    options: ["A", "B"]\n'
            '  - id: p\n    type: page\n    title: P\n    image: figures/spin.gif\n')
    result = check_text(text, tmp_path)
    assert result.ok and len(result.warnings) == 2, result
    table = load("engine.zh-TW.json")
    lines = [next((zh for part, zh in table if part in w), None) for w in result.warnings]
    assert all(lines) and "動態 GIF" in lines[0] and "資訊頁" in lines[1], lines
