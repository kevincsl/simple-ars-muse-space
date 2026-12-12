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
    assert "next_pictures" not in current(app_pictures)  # q1 idle
    engine_pictures.action("start", engine_pictures.session.id)
    assert "next_pictures" not in current(app_pictures)  # voting
    engine_pictures.action("stop", engine_pictures.session.id)
    assert current(app_pictures)["next_pictures"] == store.urls(qs[1])
    old = engine_pictures.token_for("q1")
    engine_pictures.action("next", engine_pictures.session.id)
    c = TestClient(app_pictures)
    assert "next_pictures" not in c.get(f"/api/q/{old}/state").json()  # q2 idle: position-based
    engine_pictures.action("start", engine_pictures.session.id)
    engine_pictures.action("stop", engine_pictures.session.id)
    # q2 stopped: next is q3 (no pictures) -> nothing to preload
    assert "next_pictures" not in c.get(f"/api/q/{old}/state").json()
    engine_pictures.action("next", engine_pictures.session.id)
    engine_pictures.action("start", engine_pictures.session.id)
    engine_pictures.action("stop", engine_pictures.session.id)
    assert "next_pictures" not in current(app_pictures)  # last question stopped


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
