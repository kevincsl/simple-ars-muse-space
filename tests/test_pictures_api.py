import pytest
from fastapi.testclient import TestClient

from conftest import write_png
from simple_ars.app import create_app
from simple_ars.pictures import PictureStore
from simple_ars.questions import parse_questions
from simple_ars.state import Engine
from simple_ars.storage import NullStorage

KEY = "k" * 24
PLAIN = ("image", "option_images", "picture_only", "next_pictures")

PIC_FILE = """
title: Pics
language: en
questions:
  - id: q1
    type: choice
    title: Which?
    image: figs/one.png
    options: [{image: figs/a.png}, plain, {text: third, image: figs/one.png}]
    answer: 1
  - id: q2
    type: choice
    title: Again?
    image: figs/one.png
    options: [x, y]
  - id: q3
    type: text
    title: Last?
"""


@pytest.fixture
def engine_pictures(tmp_path, sink):
    write_png(tmp_path / "figs" / "one.png", 100, 50, "navy")
    write_png(tmp_path / "figs" / "a.png", 60, 60, "red")
    qf, _ = parse_questions(PIC_FILE, base_dir=tmp_path)
    e = Engine(qf, run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    return e


@pytest.fixture
def app_pictures(engine_pictures):
    return create_app(engine_pictures)


def presenter(app):
    return TestClient(app, headers={"X-ARS-Key": KEY})


def act(app, action):
    p = presenter(app)
    sid = p.get("/api/presenter/state").json()["session"]
    return p.post("/api/presenter/action", json={"action": action, "session_id": sid["id"] if sid else None})


def current(app):
    return TestClient(app).get("/api/current").json()


def test_pic_route_serves_cached_bytes(app_pictures, engine_pictures):
    store = PictureStore.load(engine_pictures.qfile.questions)[0]
    q = engine_pictures.qfile.questions[0]
    ref = store.ref(q.image)
    c = TestClient(app_pictures)
    r = c.get(ref["url"])
    assert r.status_code == 200 and r.content == store.get(ref["url"].split("/")[-1])[0]
    assert r.headers["content-type"] == "image/png"
    assert "immutable" in r.headers["cache-control"] and r.headers["x-content-type-options"] == "nosniff"
    assert c.get("/pic/0000000000.png").status_code == 404
    assert c.get(ref["url"].replace(".png", ".jpg")).status_code == 404


def test_question_keys_only_with_pictures(engine):
    app = create_app(engine)
    c = TestClient(app)
    token = engine.token_for("q1")
    state = c.get(f"/api/q/{token}/state").json()
    assert not any(k in state["question"] or k in state for k in PLAIN)
    assert "next_pictures" not in c.get("/api/current").json()
    pres = presenter(app).get("/api/presenter/state").json()
    assert "pictures" not in pres and not any(k in pres["question"] for k in PLAIN)


def test_state_has_picture_refs(app_pictures, engine_pictures):
    engine_pictures.action("next", None)
    token = engine_pictures.token_for("q1")
    q = TestClient(app_pictures).get(f"/api/q/{token}/state").json()["question"]
    assert q["image"]["w"] == 100 and q["image"]["h"] == 50 and q["image"]["url"].startswith("/pic/")
    assert q["option_images"][1] is None and q["option_images"][0]["w"] == 60
    assert q["picture_only"] == [0]
    pq = presenter(app_pictures).get("/api/presenter/state").json()
    assert pq["question"]["image"] == q["image"] and pq["question"]["picture_only"] == [0]
    assert len(pq["pictures"]) == 2


def test_next_pictures_window(app_pictures, engine_pictures):
    store = PictureStore.load(engine_pictures.qfile.questions)[0]
    qs = engine_pictures.qfile.questions
    assert current(app_pictures)["next_pictures"] == store.urls(qs[0])  # title page: Q1
    engine_pictures.action("next", None)
    assert current(app_pictures)["next_pictures"] == store.urls(qs[1])  # q1 idle
    engine_pictures.action("start", engine_pictures.session.id)
    assert current(app_pictures)["next_pictures"] == store.urls(qs[1])  # voting
    engine_pictures.action("stop", engine_pictures.session.id)
    assert current(app_pictures)["next_pictures"] == store.urls(qs[1])
    old = engine_pictures.token_for("q1")
    engine_pictures.action("next", engine_pictures.session.id)
    c = TestClient(app_pictures)
    # q2: next is q3 (no pictures) -> nothing to preload
    assert "next_pictures" not in c.get(f"/api/q/{old}/state").json()
    engine_pictures.action("next", engine_pictures.session.id)
    assert "next_pictures" not in current(app_pictures)  # last question


def test_shared_figure_is_one_url(engine_pictures):
    store = PictureStore.load(engine_pictures.qfile.questions)[0]
    qs = engine_pictures.qfile.questions
    assert len(store.all_urls(qs)) == 2
    assert len(store.urls(qs[0])) == 2 and len(set(store.urls(qs[0]))) == 2
    assert store.urls(qs[1]) == [store.ref(qs[0].image)["url"]]


def test_csv_and_quiz_result_use_letters(engine_pictures, sink):
    e = engine_pictures
    e.action("next", None)
    e.action("start", e.session.id)
    q = e.current
    e.vote(q, device_id="d1", session_id=e.session.id, option=0)
    e.action("stop", e.session.id)
    you = e.quiz_result(q, "d1")
    assert you["answer"] == "A" and you["letter"] == "A" and you["correct"] is True
    e.action("clear", e.session.id)
    row = sink.csv["answers.csv"][0]
    assert row[4] == "A" and row[11] == 1


def test_quiz_result_without_pictures_has_no_letter(engine_quiz):
    e = engine_quiz
    e.action("start", e.session.id)
    e.action("stop", e.session.id)
    assert "letter" not in e.quiz_result(e.current, "d1")


# ---- info-page pictures: full size, presenter only

def _noise_png(path, w=1000, h=1000):
    """About 3 MB of noise that PNG can't compress, so the picture store must shrink it."""
    import os

    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.frombytes("RGB", (w, h), os.urandom(w * h * 3)).save(path, "PNG")
    return path


PAGE_FILE = """
title: Pages
language: en
questions:
  - id: c1
    type: choice
    title: Pick?
    options: [A, B]
  - id: p1
    type: page
    title: Pump
    image: figs/big.png
"""


def _page_app(tmp_path, sink, text=PAGE_FILE):
    qf, _ = parse_questions(text, base_dir=tmp_path)
    e = Engine(qf, run_secret=b"s" * 32, presenter_key=KEY, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    return e, create_app(e)


def test_page_pictures_not_shrunk(tmp_path, sink):
    big = _noise_png(tmp_path / "figs" / "big.png")
    assert big.stat().st_size > 2_500_000
    text = PAGE_FILE.replace("    options: [A, B]\n", "    image: figs/big.png\n    options: [A, B]\n")
    e, app = _page_app(tmp_path, sink, text)
    p = presenter(app)
    act(app, "next")
    choice_ref = p.get("/api/presenter/state").json()["question"]["image"]
    shrunk = TestClient(app).get(choice_ref["url"])
    assert shrunk.status_code == 200 and len(shrunk.content) < big.stat().st_size
    act(app, "next")
    q = p.get("/api/presenter/state").json()["question"]
    assert q["type"] == "page" and "image" not in q
    ref = q["page_image"]
    assert ref["url"].startswith("/present/page-pic/") and (ref["w"], ref["h"]) == (1000, 1000)
    r = p.get(ref["url"])
    assert r.status_code == 200 and r.content == big.read_bytes()
    assert r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "private, max-age=31536000, immutable"


def test_page_picture_needs_key(tmp_path, sink):
    write_png(tmp_path / "figs" / "big.png", 300, 200, "teal")
    e, app = _page_app(tmp_path, sink)
    act(app, "next"); act(app, "next")
    url = presenter(app).get("/api/presenter/state").json()["question"]["page_image"]["url"]
    name = url.rsplit("/", 1)[1]
    assert TestClient(app).get(url).status_code == 403
    assert TestClient(app).get(url + "?key=wrong").status_code == 403
    assert presenter(app).get(url).status_code == 200
    assert TestClient(app).get(f"{url}?key={KEY}").status_code == 200
    from simple_ars.app import PRESENTER_COOKIE
    c = TestClient(app)
    c.cookies.set(PRESENTER_COOKIE, KEY)
    assert c.get(url).status_code == 200
    assert presenter(app).get("/present/page-pic/0000000000.png").status_code == 404
    assert TestClient(app).get(f"/pic/{name}").status_code == 404
    assert "pictures" not in presenter(app).get("/api/presenter/state").json()


def test_next_pictures_skip_pages(tmp_path, sink):
    write_png(tmp_path / "figs" / "big.png", 300, 200, "teal")
    e, app = _page_app(tmp_path, sink)
    phone = TestClient(app)
    token = e.token_for("p1")
    act(app, "next")  # on c1; the next item is the picture page
    state = phone.get(f"/api/q/{e.token_for('c1')}/state").json()
    assert state.get("next_pictures", []) == []
    assert "next_pictures" not in phone.get("/api/current").json()
    assert "preload" not in presenter(app).get("/api/presenter/state").json()
    act(app, "next")
    page = phone.get(f"/api/q/{token}/state").json()
    assert not any(k in page["question"] for k in ("page_image", "image", "text_lines", "subtitle"))


def test_gif_pictures_served_unchanged_to_phones_and_presenter(tmp_path, sink):
    from conftest import gif_bytes
    figs = tmp_path / "figs"
    figs.mkdir()
    spin = gif_bytes(300, 300, frames=5, noise=True)  # over 150 KB: still sent as it is
    (figs / "spin.gif").write_bytes(spin)
    (figs / "big.png").write_bytes(spin)  # PAGE_FILE's page picture: a GIF under a .png name
    text = PAGE_FILE.replace("    options: [A, B]\n",
                             "    image: figs/spin.gif\n    options: [{image: figs/spin.gif}, B]\n    answer: 1\n")
    e, app = _page_app(tmp_path, sink, text)
    p = presenter(app)
    phone = TestClient(app)
    assert current(app)["next_pictures"] == ["/pic/" + current(app)["next_pictures"][0].split("/")[-1]]
    act(app, "next")
    q = p.get("/api/presenter/state").json()["question"]
    assert q["image"]["url"].endswith(".gif") and q["option_images"][0] == q["image"]
    r = phone.get(q["image"]["url"])
    assert r.status_code == 200 and r.content == spin and r.headers["content-type"] == "image/gif"
    act(app, "next")
    ref = p.get("/api/presenter/state").json()["question"]["page_image"]
    assert ref["url"].endswith(".gif")
    r = p.get(ref["url"])
    assert r.status_code == 200 and r.content == spin and r.headers["content-type"] == "image/gif"
