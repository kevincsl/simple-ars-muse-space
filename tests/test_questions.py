import pytest

from simple_ars.questions import QuestionFileError, parse_questions


def errs(text):
    with pytest.raises(QuestionFileError) as ei:
        parse_questions(text)
    return "\n".join(ei.value.errors)


def test_sample_file_loads():
    from pathlib import Path

    qf, warnings = parse_questions(Path("docs/questions.sample.yaml").read_text(encoding="utf-8"))
    assert qf.language == "en"
    assert len(qf.questions) == 7
    assert warnings == []


def test_defaults():
    qf, _ = parse_questions("title: X\nquestions:\n  - {id: a, type: text, title: T}\n")
    q = qf.questions[0]
    assert qf.language == "bilingual"
    assert q.hide_results is False and qf.code is None


def test_cloud_language_is_retired_with_a_warning():
    qf, w = parse_questions("title: X\nlanguage: zh-TW\nquestions:\n  - {id: a, type: text, title: T, cloud_language: bilingual}\n")
    assert len(qf.questions) == 1 and any("cloud_language is no longer used" in x for x in w)


@pytest.mark.parametrize(
    "body, needle",
    [
        ("questions: []", "1 to 200"),
        ("questions:\n  - {id: A_B, type: text, title: T}", "id must match"),
        ("questions:\n  - {id: a, type: text, title: T}\n  - {id: a, type: text, title: U}", "duplicate id"),
        ("questions:\n  - {id: title, type: text, title: T}", "is reserved"),
        ("questions:\n  - {id: a, type: poll, title: T}", "type must be"),
        ("questions:\n  - {id: a, type: text, title: ''}", "title is required"),
        ("questions:\n  - {id: a, type: choice, title: T, options: [x]}", "2–8 options"),
        ("questions:\n  - {id: a, type: choice, title: T, options: [x, '']}", "option 2"),
        ("questions:\n  - {id: a, type: text, title: T, options: [x, y]}", "must not have options"),
        ("code: 1234\nquestions:\n  - {id: a, type: text, title: T}", "quote the code"),
        ("code: '123'\nquestions:\n  - {id: a, type: text, title: T}", "exactly 4 digits"),
        ("language: zh-CN\nquestions:\n  - {id: a, type: text, title: T}", "language: must be"),
        ("questions:\n  - {id: a, type: text, title: T, hide_results: yes please}", "hide_results"),
        ("questions:\n  - {id: a, type: text, title: T\n", "YAML syntax error (line"),
    ],
)
def test_validation_errors(body, needle):
    assert needle in errs(body)


def test_errors_name_the_question():
    assert "question 'bad'" in errs("questions:\n  - {id: bad, type: choice, title: T}")
    assert "question #2" in errs("questions:\n  - {id: a, type: text, title: T}\n  - {type: text, title: U}")


def test_unknown_keys_warn_not_fail():
    qf, warnings = parse_questions("title: X\nfoo: 1\nquestions:\n  - {id: a, type: text, title: T, colour: red}")
    assert len(qf.questions) == 1
    assert any("foo" in w for w in warnings) and any("colour" in w for w in warnings)


def test_yes_no_options_stay_text():
    qf, _ = parse_questions("title: X\nquestions:\n  - {id: a, type: choice, title: T, options: [Yes, No, On, Off], hide_results: true}")
    assert qf.questions[0].options == ("Yes", "No", "On", "Off")
    assert qf.questions[0].hide_results is True


def test_title_required():
    assert "title" in errs("questions:\n  - {id: a, type: text, title: T}")


def test_title_page_fields_and_session_code():
    qf, w = parse_questions('title: Talk\nsubtitle: Sub\ncode: "1000"\nquestions:\n  - {id: a, type: text, title: T}')
    assert (qf.title, qf.subtitle, qf.code, w) == ("Talk", "Sub", "1000", [])
    assert "quote the code" in errs("title: Talk\ncode: 1000\nquestions:\n  - {id: a, type: text, title: T}")


def test_question_codes_are_retired_with_one_warning():
    qf, w = parse_questions('title: X\ncode: "1000"\nquestions:\n'
                            '  - {id: a, code: "1000", type: text, title: T}\n  - {id: b, code: "1234", type: text, title: U}')
    assert qf.code == "1000" and len(qf.questions) == 2
    assert len(w) == 1 and "per-question `code` is no longer used" in w[0] and "a, b" in w[0]


def test_sort_answers_on_text_question():
    qf, warnings = parse_questions(
        "title: X\nquestions:\n  - id: t\n    type: text\n    title: Ideas?\n"
        '    sort_answers: "  pick the 3 most innovative answers "\n'
    )
    assert qf.questions[0].sort_answers == "pick the 3 most innovative answers"
    assert warnings == []


def test_sort_answers_defaults_to_empty():
    qf, _ = parse_questions("title: X\nquestions:\n  - {id: a, type: text, title: T}\n")
    assert qf.questions[0].sort_answers == ""


@pytest.mark.parametrize(
    "extra, needle",
    [
        ("    type: choice\n    options: [A, B]\n    sort_answers: x\n", "sort_answers is only for text questions"),
        ('    type: text\n    sort_answers: ""\n', "sort_answers must be text of 1–200 characters"),
        ("    type: text\n    sort_answers: " + "x" * 201 + "\n", "sort_answers must be text of 1–200 characters"),
        ("    type: text\n    sort_answers: 3\n", "sort_answers must be text of 1–200 characters"),
    ],
)
def test_sort_answers_errors(extra, needle):
    assert needle in errs("title: X\nquestions:\n  - id: t\n    title: T\n" + extra)


BASE_FILE = "title: X\nquestions:\n  - {id: a, type: text, title: T}\n"
NAMED_FILE = "title: X\naudience: named\nquestions:\n  - {id: a, type: text, title: T}\n"


def test_audience_named():
    qf, _ = parse_questions(NAMED_FILE)
    assert qf.named and qf.audience == "named"


def test_audience_default_anonymous():
    qf, _ = parse_questions(BASE_FILE)
    assert qf.named is False and qf.audience == "anonymous"


def test_audience_invalid():
    assert "audience: must be one of anonymous, named" in errs(BASE_FILE.replace("questions:", "audience: secret\nquestions:"))


def test_ai_moderation_default_true_and_false():
    qf, warnings = parse_questions(NAMED_FILE)
    assert qf.ai_moderation is True and warnings == []
    qf, warnings = parse_questions(NAMED_FILE.replace("questions:", "ai_moderation: false\nquestions:"))
    assert qf.ai_moderation is False and warnings == []


@pytest.mark.parametrize("value", ["true", "false"])
def test_ai_moderation_in_anonymous_file_gives_no_warning(value):
    qf, warnings = parse_questions(BASE_FILE.replace("questions:", f"ai_moderation: {value}\nquestions:"))
    assert qf.ai_moderation is (value == "true") and warnings == []


def test_ai_moderation_must_be_bool():
    assert "ai_moderation: must be true or false" in errs(NAMED_FILE.replace("questions:", "ai_moderation: maybe\nquestions:"))


def test_name_check_is_retired():
    assert "ai_moderation: false" in errs(NAMED_FILE.replace("questions:", "name_check: false\nquestions:"))


def test_scoreboard_item_in_named_file():
    qf, _ = parse_questions(NAMED_FILE + "  - id: halftime\n    type: scoreboard\n    title: Top audience so far\n")
    assert qf.questions[-1].type == "scoreboard" and qf.questions[-1].options == ()


@pytest.mark.parametrize(
    "extra, needle",
    [
        ("options: [A, B]", "scoreboard items have no options"),
        ("hide_results: true", "scoreboard items have no hide_results"),
        ("sort_answers: x", "sort_answers is only for text questions"),
        ("answer: 1", "answer is only for choice questions"),
    ],
)
def test_scoreboard_errors(extra, needle):
    assert needle in errs(NAMED_FILE + f"  - {{id: s, type: scoreboard, title: T, {extra}}}\n")


def test_scoreboard_needs_named_file():
    assert "scoreboard items need `audience: named`" in errs(BASE_FILE + "  - {id: s, type: scoreboard, title: T}\n")


@pytest.mark.parametrize("path", ["questions/sample-party.yaml", "questions/sample-party.zh-TW.yaml"])
def test_party_sample_loads(path):
    from simple_ars.questions import load_questions

    qf, warnings = load_questions(path)
    assert qf.named
    assert qf.has_quiz
    assert any(q.type == "scoreboard" for q in qf.questions)
    assert warnings == []


@pytest.mark.parametrize("path", ["questions/sample-quiz.yaml", "questions/sample-quiz.zh-TW.yaml"])
def test_quiz_sample_loads(path):
    from simple_ars.questions import load_questions

    qf, warnings = load_questions(path)
    assert qf.has_quiz
    assert not qf.named
    assert not any(q.type == "scoreboard" for q in qf.questions)
    assert all(q.is_quiz for q in qf.questions)
    assert sum(q.multi for q in qf.questions) == 1
    assert warnings == []


@pytest.mark.parametrize("path", ["questions/sample-classroom.yaml", "questions/sample-classroom.zh-TW.yaml"])
def test_classroom_sample_loads(path):
    from simple_ars.questions import load_questions

    qf, warnings = load_questions(path)
    assert qf.named and qf.ai_moderation is False and qf.has_quiz
    assert any(q.type == "scoreboard" for q in qf.questions)
    assert warnings == []


def test_talk_samples_stay_simple():
    from simple_ars.questions import load_questions

    for path in ("questions/sample.yaml", "questions/sample.zh-TW.yaml", "docs/questions.sample.yaml"):
        qf, _ = load_questions(path)
        assert not qf.named
        assert not any(q.type == "scoreboard" for q in qf.questions)
        assert all(q.answer is None for q in qf.questions)  # the header explains `answer:`, no question uses it


def test_every_sample_says_what_it_is_for():
    from pathlib import Path

    files = sorted(Path("questions").glob("sample*.yaml"))
    assert files
    for f in files:
        assert f.read_text(encoding="utf-8").startswith("#"), f


def test_samples_come_in_english_and_traditional_chinese():
    from pathlib import Path

    from simple_ars.questions import load_questions

    for en in ("sample", "sample-party", "sample-quiz", "sample-pop-culture", "sample-math", "sample-pictures", "sample-math-ee",
               "sample-classroom"):
        assert load_questions(f"questions/{en}.yaml")[0].language == "en"
        assert load_questions(f"questions/{en}.zh-TW.yaml")[0].language == "zh-TW"


QUIZ_OPTS = "[Library, A wedding, Online, Court]"


@pytest.mark.parametrize("value, idx", [("2", 1), ('"Online"', 2), ("4", 3)])
def test_answer_by_number_or_text(value, idx):
    qf, _ = parse_questions(
        f"title: X\nquestions:\n  - {{id: q, type: choice, title: T, options: {QUIZ_OPTS}, answer: {value}}}\n"
    )
    assert qf.questions[0].answer == idx
    assert qf.has_quiz


@pytest.mark.parametrize(
    "extra, needle",
    [
        ("type: choice\n    options: [A, B]\n    answer: 3", "answer must be 1–2 or one of the options"),
        ("type: choice\n    options: [A, B]\n    answer: C", "answer must be 1–2 or one of the options"),
        ("type: choice\n    options: [A, B]\n    answer: true", "answer must be 1–2 or one of the options"),
        ("type: text\n    answer: 1", "answer is only for choice questions"),
    ],
)
def test_answer_errors(extra, needle):
    assert needle in errs("title: X\nquestions:\n  - id: t\n    title: T\n    " + extra + "\n")


def test_answer_allowed_in_anonymous_file():
    qf, _ = parse_questions("title: X\nquestions:\n  - {id: q, type: choice, title: T, options: [A, B], answer: 1}\n")
    assert not qf.named and qf.questions[0].answer == 0


def test_no_answer_means_no_quiz():
    qf, _ = parse_questions("title: X\nquestions:\n  - {id: q, type: choice, title: T, options: [A, B]}\n")
    assert qf.questions[0].answer is None and not qf.has_quiz


def test_time_limit_parsed_and_checked():
    base = 'title: "T"\nquestions:\n  - id: q1\n    type: choice\n    title: "Q"\n    options: ["a", "b"]\n'
    qf, _ = parse_questions(base + "    time_limit: 20\n")
    assert qf.questions[0].time_limit == 20
    qf, _ = parse_questions(base)
    assert qf.questions[0].time_limit is None
    for v in ("5", "600"):
        assert parse_questions(base + f"    time_limit: {v}\n")[0].questions[0].time_limit == int(v)
    for bad in ("true", "4", "601", "20.5", '"30"', "-5"):
        assert "time_limit must be a whole number of seconds from 5 to 600" in errs(base + f"    time_limit: {bad}\n")


def test_time_limit_on_text_ok_on_scoreboard_error():
    text = 'title: "T"\nquestions:\n  - id: q1\n    type: text\n    title: "Q"\n    time_limit: 30\n'
    assert parse_questions(text)[0].questions[0].time_limit == 30
    board = ('title: "T"\naudience: named\nquestions:\n  - id: q1\n    type: choice\n    title: "Q"\n'
             '    options: ["a", "b"]\n  - id: b\n    type: scoreboard\n    title: "S"\n    time_limit: 30\n')
    msg = errs(board)
    assert "time_limit is not allowed on a scoreboard" in msg
    assert "from 5 to 600" not in msg


def test_time_limit_pair_parsed():
    base = 'title: "T"\nquestions:\n  - id: q1\n    type: choice\n    title: "Q"\n    options: ["a", "b"]\n'
    q = parse_questions(base + "    time_limit: [10, 20]\n")[0].questions[0]
    assert (q.read_time, q.time_limit, q.quick_fire) == (10, 20, True)
    q = parse_questions(base + "    time_limit: 20\n")[0].questions[0]
    assert (q.read_time, q.time_limit, q.quick_fire) == (None, 20, False)
    for ok in ("[0, 20]", "[3, 5]", "[60, 600]"):
        assert parse_questions(base + f"    time_limit: {ok}\n")[0].questions[0].quick_fire
    msg = ("time_limit must be one number (seconds to answer, 5 to 600) or two: "
           "[seconds to read, 0 to 60, seconds to answer, 0 or 5 to 600] "
           "(0 seconds to answer: no limit; [0, 0] opens voting at once)")
    for bad in ("[5]", "[5, 20, 30]", "[-1, 20]", "[5, true]", "[5, false]", "[]", "[61, 20]", "[5, 4]", "[5, 601]", "[5.5, 20]",
                '["5", 20]'):
        out = errs(base + f"    time_limit: {bad}\n")
        assert f"question 'q1': {msg}" in out, bad
    assert "from 5 to 600" in errs(base + "    time_limit: 4\n")


def test_quick_fire_zero_reading_warns_on_short_answer_time():
    base = 'title: "T"\nquestions:\n  - id: q1\n    type: choice\n    title: "Q"\n    options: ["a", "b"]\n'
    q, warnings = parse_questions(base + "    time_limit: [0, 5]\n")
    assert q.questions[0].read_time == 0 and q.questions[0].quick_fire and q.questions[0].speed_round
    assert not parse_questions(base + "    time_limit: [3, 5]\n")[0].questions[0].speed_round
    assert any("phones may arrive 1-3 s late" in w for w in warnings)
    for quiet in ("[0, 10]", "[3, 5]", "5"):
        assert not any("phones may arrive" in w for w in parse_questions(base + f"    time_limit: {quiet}\n")[1]), quiet


# ---- math: true (decisions.md Q41) ----------------------------------------------------------------

MATH_BASE = "title: Calc\nmath: true\nquestions:\n"


def test_math_off_by_default():
    qf, _ = parse_questions("title: X\nquestions:\n  - {id: a, type: text, title: T}\n")
    assert qf.math is False
    assert qf.rich == {}
    assert qf.rich_of("T") is None


def test_math_file_builds_rich():
    qf, w = parse_questions(MATH_BASE + "  - id: a\n    type: text\n    title: 'Area $\\pi r^2$ here'\n")
    assert w == []
    segs = qf.rich_of(qf.questions[0].title)
    assert segs[0] == {"t": "Area "} and segs[1]["m"][0] == "math" and segs[2] == {"t": " here"}
    assert qf.rich_of("Calc") == [{"t": "Calc"}]


def test_math_error_names_question_and_option():
    msg = errs(MATH_BASE + "  - id: lim\n    type: choice\n    title: T\n    options:\n      - '$\\frac{1}{$'\n      - b\n")
    assert "question 'lim'" in msg and "option 1" in msg


def test_math_error_in_talk_title():
    msg = errs("title: 'Bad $x'\nmath: true\nquestions:\n  - {id: a, type: text, title: T}\n")
    assert "title:" in msg and "unclosed" in msg


def test_dollar_without_math_warns():
    qf, w = parse_questions("title: X\nquestions:\n  - {id: a, type: text, title: 'Pay $5 or $6'}\n")
    assert qf.questions[0].title == "Pay $5 or $6"
    assert any("math: true" in x for x in w)


def test_double_quoted_backslash_is_error():
    # "\frac" in double quotes is a form feed + "rac": the formula would be silently wrong.
    msg = errs(MATH_BASE + '  - id: a\n    type: text\n    title: "Half: $\\frac{1}{2}$"\n')
    assert "single quotes" in msg


def test_double_quoted_unknown_escape_hint():
    # "\int" in double quotes is a YAML error; the message says what to do.
    msg = errs(MATH_BASE + '  - id: a\n    type: text\n    title: "$\\int_0^1 x\\,dx$"\n')
    assert "single quotes" in msg


def test_math_must_be_bool():
    assert "math: must be true or false" in errs("title: X\nmath: yes\nquestions:\n  - {id: a, type: text, title: T}\n")


def test_answer_text_matches_raw_latex():
    qf, _ = parse_questions(MATH_BASE + "  - id: a\n    type: choice\n    title: T\n    options: ['$\\frac12$', '$2$']\n"
                            "    answer: '$2$'\n")
    assert qf.questions[0].answer == 1
    assert qf.rich_of("$2$")[0]["m"][0] == "math"


@pytest.mark.parametrize("path", ["questions/sample-math.yaml", "questions/sample-math.zh-TW.yaml"])
def test_math_sample_loads(path):
    from simple_ars.questions import load_questions

    qf, warnings = load_questions(path)
    assert warnings == []
    assert qf.math and qf.has_quiz and not qf.named
    assert all(q.answer is not None for q in qf.questions)
    # a formula in the middle of a sentence, and formulas as options
    assert any(len(segs := qf.rich_of(q.title)) >= 3 and "t" in segs[0] and "m" in segs[1] and "t" in segs[2]
               for q in qf.questions)
    assert any("m" in qf.rich_of(o)[0] for q in qf.questions for o in q.options)


@pytest.mark.parametrize("path", ["questions/sample-pictures.yaml", "questions/sample-pictures.zh-TW.yaml"])
def test_pictures_sample_loads(path):
    from simple_ars.questions import load_questions

    qf, warnings = load_questions(path)
    assert warnings == []
    assert qf.has_quiz and not qf.named
    asked = [q for q in qf.questions if q.type != "page"]
    pages = [q for q in qf.questions if q.type == "page"]
    assert all(q.answer is not None for q in asked)
    assert qf.questions[0].image  # question 1 has a picture, so the title page shows the preload counter
    assert any(q.option_images and len(q.picture_only) == len(q.options) for q in asked)  # pictures only
    assert any(p and j not in q.picture_only for q in asked for j, p in enumerate(q.option_images))
    pics = [p for q in asked for p in (q.image, *q.option_images) if p]
    assert all(p.size <= 150 * 1024 for p in pics)  # sent as they are
    from simple_ars.pictures import shrink
    gifs = [p for p in pics if p.kind == "gif"]
    assert len(gifs) == 1 and shrink(gifs[0].path.read_bytes()).animated  # one small animated GIF
    # one picture page (a photo, sent as is) and one text page with bullets
    assert any(q.image and q.image.path.name == "coffee-break.jpg" for q in pages)
    assert any(q.text_lines and all(bullet for bullet, _ in q.text_lines) for q in pages)



@pytest.mark.parametrize("path", ["questions/sample-math-ee.yaml", "questions/sample-math-ee.zh-TW.yaml"])
def test_math_ee_sample_loads(path):
    from simple_ars.questions import load_questions

    qf, warnings = load_questions(path)
    assert warnings == []
    assert qf.math and qf.has_quiz and qf.named
    assert qf.questions[-1].type == "scoreboard"
    assert all(q.answer is not None for q in qf.questions if q.type == "choice")
    assert qf.questions[0].image  # question 1 has a picture, so the title page shows the preload counter
    pics = [p for q in qf.questions for p in (q.image, *q.option_images) if p]
    assert all(p.size <= 150 * 1024 for p in pics)  # sent as they are


def test_sample_header_links_reference():
    from pathlib import Path

    en = "https://samsonchen.github.io/simple-ars/question-file.html"
    zh = "https://samsonchen.github.io/simple-ars/zh-tw/question-file.html"
    for f in sorted(Path("questions").glob("sample*.yaml")):
        block = []
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.startswith("#"):
                break
            block.append(line)
        text = "\n".join(block)
        want, other = (zh, en) if f.name.endswith(".zh-TW.yaml") else (en, zh)
        assert want in text, f.name
        assert other not in text.replace(want, ""), f.name
        assert len(block) <= 10, (f.name, len(block))


QUIZ_WITH_PICTURES = """\
title: X
questions:
  - id: a
    type: choice
    title: Which?
    image: f/q.png
    options:
      - image: f/a.png
      - "none of all"
      - {text: "maybe", image: f/c.png}
    answer: 1
  - id: b
    type: text
    title: Say
    image: f/q.png
"""


def _pic_file(tmp_path, body):
    from conftest import write_png
    for n in ("q", "a", "c"):
        write_png(tmp_path / "f" / f"{n}.png")
    return parse_questions("title: X\nquestions:\n  - {id: a, type: choice, title: T, " + body + "}\n",
                           base_dir=tmp_path)


def _pic_errs(tmp_path, body):
    with pytest.raises(QuestionFileError) as ei:
        _pic_file(tmp_path, body)
    return ei.value.errors


def test_question_image_and_three_option_forms(tmp_path):
    from conftest import write_png
    for n in ("q", "a", "c"):
        write_png(tmp_path / "f" / f"{n}.png")
    qf, warnings = parse_questions(QUIZ_WITH_PICTURES, base_dir=tmp_path)
    q = qf.questions[0]
    assert q.image.path == (tmp_path / "f" / "q.png").resolve()
    assert q.options == ("A", "none of all", "maybe")
    assert q.picture_only == (0,) and q.lettered
    assert q.option_images[1] is None and q.option_images[2].path.name == "c.png"
    assert q.answer == 0 and warnings == []
    assert qf.questions[1].image is not None and not qf.questions[1].lettered


def test_plain_file_has_no_pictures():
    qf, _ = parse_questions("title: X\nquestions:\n  - {id: a, type: choice, title: T, options: [x, y]}\n")
    assert all(q.image is None and q.option_images == () and not q.lettered for q in qf.questions)


@pytest.mark.parametrize("snippet, needle", [
    ('options: [{image: f/a.png}, b], answer: "A"', "picture options are given by number"),
    ("options: [{text: x}, b]", "needs `image:`"),
    ("options: [{image: f/a.png, size: 3}, b]", "only `text` and `image`"),
    ("options: [{image: [f/a.png, f/c.png]}, b]", "one file path"),
])
def test_picture_option_errors(tmp_path, snippet, needle):
    e = _pic_errs(tmp_path, snippet)
    assert len(e) == 1 and needle in e[0]


def test_scoreboard_cannot_have_image(tmp_path):
    from conftest import write_png
    write_png(tmp_path / "f" / "q.png")
    with pytest.raises(QuestionFileError) as ei:
        parse_questions("title: X\naudience: named\nquestions:\n  - {id: a, type: scoreboard, title: T, image: f/q.png}\n",
                        base_dir=tmp_path)
    assert len(ei.value.errors) == 1 and "scoreboard items have no image" in ei.value.errors[0]


def test_text_option_still_matches_by_text(tmp_path):
    qf, _ = _pic_file(tmp_path, 'options: [{image: f/a.png}, {text: maybe, image: f/c.png}, plain], answer: maybe')
    assert qf.questions[0].answer == 1


def test_text_answer_skips_picture_only_letter(tmp_path):
    qf, _ = _pic_file(tmp_path, 'options: [{image: f/a.png}, "A", "B"], answer: "A"')
    assert qf.questions[0].answer == 1


def test_out_of_range_number_in_lettered_question(tmp_path):
    e = _pic_errs(tmp_path, "options: [{image: f/a.png}, b], answer: 5")
    assert len(e) == 1 and "picture options are given by number" in e[0]


def _text(extra):
    return f"title: X\nquestions:\n  - {{id: q, type: text, title: T, {extra}}}\n"


def _choice(extra, opts="[Red, Green, Blue]"):
    return f"title: X\nquestions:\n  - {{id: q, type: choice, title: T, options: {opts}, {extra}}}\n"


def test_answer_list_makes_multi():
    q = parse_questions(_choice("answer: [3, 1]"))[0].questions[0]
    assert q.multi is True and q.answers == (0, 2) and q.answer is None and q.is_quiz


def test_answer_list_by_text():
    q = parse_questions(_choice('answer: ["Blue", "Red"]'))[0].questions[0]
    assert q.multi and q.answers == (0, 2)


def test_multiple_true_on_choice_is_select_all():
    assert parse_questions(_choice("multiple: true"))[0].questions[0].multi


def test_multiple_true_on_text():
    assert parse_questions(_text("multiple: true"))[0].questions[0].multi


def test_multiple_false_is_single():
    assert not parse_questions(_choice("multiple: false"))[0].questions[0].multi


@pytest.mark.parametrize("value", ["many", "1", "[true]"])
def test_multiple_must_be_bool(value):
    assert "multiple must be true or false" in errs(_choice(f"multiple: {value}"))


def test_select_is_retired():
    assert "multiple: true" in errs(_choice("select: many"))


def test_word_cloud_false_on_text():
    q = parse_questions(_text("word_cloud: false"))[0].questions[0]
    assert q.word_cloud is False
    assert parse_questions(_text("multiple: true"))[0].questions[0].word_cloud is True


def test_word_cloud_on_choice_is_error():
    assert "word_cloud is only for text questions" in errs(_choice("word_cloud: false"))


def test_time_limit_0_0_opens_now_without_limit():
    q = parse_questions(_text("time_limit: [0, 0]"))[0].questions[0]
    assert q.read_time == 0 and q.time_limit is None and q.opens_now and not q.speed_round and q.quick_fire


def test_time_limit_read_then_no_limit():
    q = parse_questions(_text("time_limit: [10, 0]"))[0].questions[0]
    assert q.read_time == 10 and q.time_limit is None and q.quick_fire and not q.opens_now and not q.speed_round


def test_time_limit_single_zero_is_error():
    assert "[0, 0]" in errs(_text("time_limit: 0"))


@pytest.mark.parametrize("bad", ["[0, 1]", "[0, 3]", "[0, 4]", "[5, false]", "[0, -1]"])
def test_time_limit_answer_1_to_4_still_error(bad):
    assert "time_limit must be one number" in errs(_text(f"time_limit: {bad}"))


def test_select_many_without_answer():
    qf, _ = parse_questions(_choice("multiple: true"))
    q = qf.questions[0]
    assert q.multi is True and q.answers == () and not q.is_quiz and not qf.has_quiz


def test_select_many_with_single_answer():
    for a in ("2", "[2]"):
        q = parse_questions(_choice(f"multiple: true, answer: {a}"))[0].questions[0]
        assert q.multi and q.answers == (1,) and q.answer is None


def test_single_entry_list_without_select_is_single():
    q = parse_questions(_choice("answer: [2]"))[0].questions[0]
    assert q.multi is False and q.answer == 1 and q.answers == ()


def test_single_questions_unchanged_by_select_all_fields():
    q = parse_questions(_choice("answer: 2"))[0].questions[0]
    assert not q.multi and q.answers == () and q.is_quiz


@pytest.mark.parametrize("extra, needle", [
    ("multiple: many", "multiple must be true or false"),
    ("multiple: [true]", "multiple must be true or false"),
    ("answer: []", "answer list must not be empty"),
    ("answer: [1, 1]", "answer lists an option twice"),
    ("answer: [1, 9]", "answer must be 1–3"),
])
def test_select_errors(extra, needle):
    assert needle in errs(_choice(extra))


def test_multiple_not_for_scoreboard():
    text = "title: X\naudience: named\nquestions:\n  - {id: q, type: scoreboard, title: T, multiple: true}\n"
    assert "multiple is only for choice and text questions" in errs(text)


def test_list_answer_by_text_on_picture_only_option(tmp_path):
    e = _pic_errs(tmp_path, 'options: [{image: f/a.png}, b], answer: ["A", 2]')
    assert len(e) == 1 and "picture options are given by number" in e[0]


def test_is_correct():
    from simple_ars.questions import Question
    m = Question(id="m", type="choice", title="T", options=("a", "b", "c"), multi=True, answers=(0, 2))
    assert m.is_correct(None, [2, 0]) and not m.is_correct(None, [0]) and not m.is_correct(None, [0, 1, 2])
    assert not m.is_correct(None, None)
    s = Question(id="s", type="choice", title="T", options=("a", "b"), answer=1)
    assert s.is_correct(1, None) and not s.is_correct(0, None)
    n = Question(id="n", type="choice", title="T", options=("a", "b"), multi=True)
    assert not n.is_correct(None, []) and not n.is_correct(0, None)


# --- info pages (type: page) ---

def _page(extra="", head="title: X\n"):
    return head + "questions:\n  - {id: p, type: page, title: P" + extra + "}\n"


def test_page_text():
    qf, _ = parse_questions('title: X\nquestions:\n  - id: p\n    type: page\n    title: P\n'
                            '    text: "Coffee in 204\\n- Room A\\n- Room B"\n')
    assert qf.questions[0].text_lines == ((False, "Coffee in 204"), (True, "Room A"), (True, "Room B"))


def test_page_text_keeps_blank_lines():
    qf, _ = parse_questions('title: X\nquestions:\n  - id: p\n    type: page\n    title: P\n'
                            '    text: |\n      One\n\n      Two\n')
    assert qf.questions[0].text_lines == ((False, "One"), (False, ""), (False, "Two"))


def test_page_text_warns_when_long():
    def page(n):
        body = "".join(f"      line {k}\n" for k in range(n))
        return parse_questions('title: X\nquestions:\n  - {id: a, type: choice, title: A, options: [x, y]}\n'
                               f'  - id: p\n    type: page\n    title: P\n    text: |\n{body}')
    _, warnings = page(14)
    assert warnings == []
    qf, warnings = page(15)
    assert len(qf.questions[1].text_lines) == 15
    assert warnings == ["question 2: info page text has 15 lines; more than 14 may not fit on the screen"]


def test_page_image(tmp_path):
    from conftest import write_png
    write_png(tmp_path / "fig.png")
    qf, _ = parse_questions(_page(", image: fig.png"), base_dir=tmp_path)
    assert qf.questions[0].image is not None and qf.questions[0].type == "page"


@pytest.mark.parametrize(
    "extra, needle",
    [
        (", text: hi, image: fig.png", "text or image, not both"),
        (", text: " + "x" * 1001, "text must be 1–1000 characters"),
        (", text: ''", "text must be 1–1000 characters"),
        (", subtitle: S, image: fig.png", "picture pages have no subtitle"),
        (", options: [a, b]", "pages have no options"),
        (", answer: 1", "pages have no answer"),
        (", multiple: true", "pages have no multiple"),
        (", hide_results: true", "pages have no hide_results"),
        (", sort_answers: by length", "pages have no sort_answers"),
        (", time_limit: 30", "pages have no time_limit"),
    ],
)
def test_page_errors(tmp_path, extra, needle):
    from conftest import write_png
    write_png(tmp_path / "fig.png")
    with pytest.raises(QuestionFileError) as ei:
        parse_questions(_page(extra), base_dir=tmp_path)
    assert needle in "\n".join(ei.value.errors)


def test_text_on_a_choice_question_is_an_error():
    assert "text is only for pages" in errs(
        "title: X\nquestions:\n  - {id: a, type: choice, title: T, options: [x, y], text: hi}\n")


def test_page_subtitle_ok_on_a_text_page():
    qf, _ = parse_questions(_page(", subtitle: S, text: hi"))
    assert qf.questions[0].subtitle == "S"


def test_page_math_lines():
    qf, _ = parse_questions(_page(r", text: 'Area is $x^2$ here'", head="title: X\nmath: true\n"))
    line = qf.questions[0].text_lines[0][1]
    rich = qf.rich_of(line)
    assert rich and any(seg.get("t") != line or len(rich) > 1 for seg in rich)
    assert rich != [{"t": line}]


def test_number_of():
    qf, _ = parse_questions(
        "title: X\naudience: named\nquestions:\n"
        "  - {id: a, type: choice, title: A, options: [x, y]}\n"
        "  - {id: s, type: scoreboard, title: S}\n"
        "  - {id: t, type: text, title: T}\n"
        "  - {id: p, type: page, title: P}\n"
        "  - {id: c, type: choice, title: C, options: [x, y]}\n")
    assert [qf.number_of(i) for i in range(5)] == [1, None, 2, None, 3]
    assert qf.question_count == 3
