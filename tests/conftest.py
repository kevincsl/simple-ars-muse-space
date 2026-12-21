import struct
import zlib
from pathlib import Path

import pytest

from simple_ars.questions import parse_questions
from simple_ars.state import Engine
from simple_ars.storage import NullStorage

SAMPLE = """
title: Test talk
language: en
questions:
  - id: q1
    type: choice
    title: First?
    options: [A, B, C]
  - id: q2
    type: text
    title: Second?
  - id: q3
    type: choice
    title: Third?
    hide_results: true
    options: [Yes, No]
"""


@pytest.fixture
def qfile():
    return parse_questions(SAMPLE)[0]


@pytest.fixture
def sink():
    return NullStorage()


@pytest.fixture
def engine(qfile, sink):
    e = Engine(qfile, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)  # leave the title page; most tests start on q1
    return e


@pytest.fixture
def engine_sorting(qfile, sink):
    """Like `engine`, but the text question q2 has sort_answers."""
    from dataclasses import replace

    qs = list(qfile.questions)
    qs[1] = replace(qs[1], sort_answers="pick the 2 best answers")
    e = Engine(replace(qfile, questions=tuple(qs)), run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e


NAMED = SAMPLE.replace("language: en\n", "language: en\naudience: named\n") + """  - id: board
    type: scoreboard
    title: Top audience
"""


@pytest.fixture
def engine_no_check(sink):
    """A named run with `ai_moderation: false`, standing on q1."""
    qf = parse_questions(NAMED.replace("audience: named\n", "audience: named\nai_moderation: false\n"))[0]
    e = Engine(qf, run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e


@pytest.fixture
def engine_named(sink):
    """A named run (guest names, scoreboard as the 4th item), standing on q1."""
    e = Engine(parse_questions(NAMED)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e


QUIZ = SAMPLE.replace("    options: [A, B, C]\n", "    options: [A, B, C]\n    answer: 2\n")


@pytest.fixture
def engine_quiz(sink):
    """An anonymous quiz: q1 has `answer: 2` (1-based: option B)."""
    e = Engine(parse_questions(QUIZ)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e


@pytest.fixture
def engine_quiz_named(sink):
    """The same quiz in a named run."""
    e = Engine(parse_questions(QUIZ.replace("language: en\n", "language: en\naudience: named\n"))[0],
               run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e


MULTI = SAMPLE.replace("    options: [A, B, C]\n", "    options: [Red, Green, Blue]\n    multiple: true\n")
MULTI_TEXT = SAMPLE.replace("    title: Second?\n", "    title: Second?\n    multiple: true\n")
MULTI_QUIZ = MULTI.replace("    multiple: true\n", "    answer: [1, 3]\n")


def make_engine(text, sink):
    """An engine for a question file text, standing on q1."""
    e = Engine(parse_questions(text)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.start()
    e.action("next", None)
    return e


@pytest.fixture
def engine_multi(sink):
    """q1 is a select-all question with options Red, Green, Blue."""
    return make_engine(MULTI, sink)


@pytest.fixture
def engine_multi_text(sink):
    """q2 is a text question with `multiple: true` (several answers per person); the engine stands on q2."""
    e = make_engine(MULTI_TEXT, sink)
    e.action("next", e.session.id)
    return e


@pytest.fixture
def engine_multi_quiz(sink):
    """q1 is a select-all quiz question; the correct set is Red and Blue (0-based (0, 2))."""
    return make_engine(MULTI_QUIZ, sink)


class FakeClock:
    """A controllable clock for timed questions: advance it with `.advance(seconds)`."""

    def __init__(self):
        from datetime import datetime

        self.now = datetime(2026, 12, 9, 12, 0, 0).astimezone()

    def __call__(self):
        return self.now

    def advance(self, seconds):
        from datetime import timedelta

        self.now += timedelta(seconds=seconds)


TIMED = SAMPLE.replace("    options: [A, B, C]\n", "    options: [A, B, C]\n    time_limit: 20\n")


@pytest.fixture
def engine_timed(sink):
    """q1 is a choice question with time_limit: 20; `e.clock` is a FakeClock."""
    e = Engine(parse_questions(TIMED)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.clock = FakeClock()
    e.start()
    e.action("next", None)
    return e


@pytest.fixture
def engine_timed_named(sink):
    e = Engine(parse_questions(TIMED.replace("language: en\n", "language: en\naudience: named\n"))[0],
               run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.clock = FakeClock()
    e.start()
    e.action("next", None)
    return e


QUICK = (SAMPLE.replace("    options: [A, B, C]\n", "    options: [A, B, C]\n    time_limit: [10, 20]\n")
         .replace("    title: Second?\n", "    title: Second?\n    time_limit: [10, 20]\n"))


@pytest.fixture
def engine_quick(sink):
    """q1 (choice) and q2 (text) are quick-fire, `time_limit: [10, 20]`; `e.clock` is a FakeClock.
    Next from the title page has put q1 in `reading`."""
    e = Engine(parse_questions(QUICK)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.clock = FakeClock()
    e.start()
    e.action("next", None)
    return e


QUICK0 = QUICK.replace("time_limit: [10, 20]", "time_limit: [0, 20]")


@pytest.fixture
def engine_quick0(sink):
    """Like engine_quick, but `time_limit: [0, 20]`: Next from the title page has opened voting on q1."""
    e = Engine(parse_questions(QUICK0)[0], run_secret=b"s" * 32, presenter_key="k" * 24, sink=sink)
    e.public_url = "http://test.local"
    e.clock = FakeClock()
    e.start()
    e.action("next", None)
    return e


@pytest.fixture(autouse=True)
def _no_developer_env_file(monkeypatch):
    """Tests never read the .env of whoever runs them (it may hold their AI API settings and key)."""
    import simple_ars.__main__ as cli
    import simple_ars.apirunners as ar
    monkeypatch.setattr(cli, "load_env_file", lambda *a, **k: [])
    real = ar.load_env_file
    monkeypatch.setattr(ar, "load_env_file", lambda path=None, environ=None: real(path, environ) if path else [])
    for name in ("SIMPLE_ARS_AI_BASE_URL", "SIMPLE_ARS_AI_API_KEY", "SIMPLE_ARS_AI_MODEL",
                 "SIMPLE_ARS_AI_SORT_MODEL", "SIMPLE_ARS_AI_TIMEOUT", "SIMPLE_ARS_AI_REASONING_EFFORT"):
        monkeypatch.delenv(name, raising=False)


def png_bytes(w: int, h: int) -> bytes:
    """A minimal PNG: signature plus an IHDR chunk (enough for header checks, not for decoding)."""
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
            + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr)))


def jpeg_bytes(w: int, h: int) -> bytes:
    """A minimal JPEG: SOI, an APP0 segment, a SOF0 segment with the size, EOI."""
    app0 = b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = struct.pack(">BHHB", 8, h, w, 1) + b"\x01\x11\x00"
    return (b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", len(app0) + 2) + app0
            + b"\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof + b"\xff\xd9")


def write_png(path: Path, w: int = 100, h: int = 50, color: str = "navy") -> Path:
    """A real PNG that Pillow can open."""
    from PIL import Image
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (w, h), color).save(path, "PNG")
    return path


def line_drawing_png(w, h):
    """A big black-on-white line drawing: compresses well as PNG."""
    import io
    import random

    from PIL import Image, ImageDraw
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    rng = random.Random(1)
    for _ in range(40):
        draw.line([(rng.randrange(w), rng.randrange(h)), (rng.randrange(w), rng.randrange(h))],
                  fill="black", width=3)
    draw.text((50, 50), "R1 = 10 kOhm", fill="black")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def gif_bytes(w: int, h: int, frames: int = 1, noise: bool = False) -> bytes:
    """A real GIF that Pillow can open: one frame (a still GIF) or several (an animated GIF).
    With noise=True every frame is random pixels, so the file is big (about w*h bytes a frame)."""
    import io
    import os

    from PIL import Image
    shades = ["navy", "teal", "orange", "crimson", "gold", "purple"]
    images = [Image.frombytes("L", (w, h), os.urandom(w * h)).convert("P") if noise
              else Image.new("RGB", (w, h), shades[i % len(shades)]).convert("P")
              for i in range(frames)]
    out = io.BytesIO()
    if frames == 1:
        images[0].save(out, "GIF")
    else:
        images[0].save(out, "GIF", save_all=True, append_images=images[1:], duration=200, loop=0)
    return out.getvalue()
