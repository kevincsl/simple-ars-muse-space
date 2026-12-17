"""The website's question-file reference pages (English and Traditional Chinese)."""

import re
from pathlib import Path

import pytest

from simple_ars.questions import QUESTION_KEYS, TOP_KEYS
from simple_ars.theme import FONTS, THEME_KEYS

SITE = Path(__file__).resolve().parent.parent / "site"
PAGES = {"en": SITE / "question-file.html", "zh-TW": SITE / "zh-tw" / "question-file.html"}
ANCHORS = ["title", "subtitle", "code", "language", "audience", "ai_moderation", "theme", "math", "questions", "id",
           "type", "options", "hide-results", "answer", "time-limit", "multiple", "word_cloud", "sort-answers", "text",
           "info-pages", "samples", "mistakes"]


def _read(lang: str) -> str:
    return PAGES[lang].read_text(encoding="utf-8")


@pytest.mark.parametrize("lang", PAGES)
def test_reference_pages_mention_every_key(lang):
    html = _read(lang)
    missing = [k for k in sorted(TOP_KEYS | QUESTION_KEYS | THEME_KEYS | set(FONTS))
               if f"<code>{k}</code>" not in html and f"{k}:" not in html]
    assert not missing


@pytest.mark.parametrize("lang", PAGES)
def test_reference_has_every_anchor(lang):
    ids = set(re.findall(r'\bid="([^"]+)"', _read(lang)))
    assert not [a for a in ANCHORS if a not in ids]


@pytest.mark.parametrize("lang", PAGES)
def test_reference_anchor_links_exist(lang):
    html = _read(lang)
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    assert not [h for h in re.findall(r'href="#([^"]+)"', html) if h not in ids]


def test_reference_pages_link_each_other():
    assert re.search(r'<a[^>]*hreflang="zh-Hant-TW"[^>]*href="zh-tw/question-file.html"'
                     r'|<a[^>]*href="zh-tw/question-file.html"[^>]*hreflang="zh-Hant-TW"', _read("en"))
    assert 'href="../question-file.html"' in _read("zh-TW")


def test_reference_zh_has_no_simplified_markers():
    html = _read("zh-TW")
    assert not [c for c in "这个们说选项题设时间显开关请数" if c in html]  # characters only Simplified Chinese uses


def test_home_pages_link_reference():
    assert "question-file.html" in (SITE / "index.html").read_text(encoding="utf-8")
    assert "question-file.html" in (SITE / "zh-tw" / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("home", [SITE / "index.html", SITE / "zh-tw" / "index.html"])
def test_home_pages_have_question_file_section(home):
    html = home.read_text(encoding="utf-8")
    assert '<section id="question-file">' in html  # no longer in the top menu (Samson, 2026-12-14)
    section = html[html.index('<section id="question-file">'):]
    section = section[:section.index("</section>")]
    assert 'href="question-file.html"' in section
    assert "math: true" in html  # math formulas are mentioned on the home page


@pytest.mark.parametrize("home", [SITE / "index.html", SITE / "zh-tw" / "index.html"])
def test_home_pages_link_console(home):
    html = home.read_text(encoding="utf-8")
    assert '<section id="console">' in html
    assert 'href="console.html"' in html and 'href="console-quick-start.html"' in html


def test_every_page_has_menu_button():
    assert (SITE / "menu.js").exists()
    for page in [*SITE.glob("*.html"), *(SITE / "zh-tw").glob("*.html")]:
        html = page.read_text(encoding="utf-8")
        assert '<nav id="site-nav">' in html and 'class="menu-btn"' in html and "menu.js" in html, page.name


def test_reference_explains_shrinking():
    en, zh = _read("en"), _read("zh-TW")
    assert "shrinks" in en and "150 KB" in en
    assert "縮小" in zh and "150 KB" in zh


def test_reference_explains_info_pages():
    en, zh = _read("en"), _read("zh-TW")
    assert "<dt>page</dt>" in en and "<dt>page</dt>" in zh
    assert "never shrunk" in en and "1920×1080" in en
    assert "不會縮小" in zh and "1920×1080" in zh
