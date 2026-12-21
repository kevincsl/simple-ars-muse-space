import io
import json
import struct
import zlib
from pathlib import Path

import pytest

from PIL import Image, ImageDraw

from simple_ars_console import aiq, sources
from simple_ars_console.aiq import (Attachment, AttachmentsNeedClaude, Busy, NoAi, NoProposal, Proposals,
                                    ProposalError, build_prompt, parse_claude_output, stream_message)
from simple_ars_console.sets import SetLocked, SetStore


def png(w=4, h=4) -> bytes:
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data))
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


GOOD = """title: "Planets"
language: en
questions:
  - id: q1
    type: choice
    title: "Biggest planet?"
    options: ["Mars", "Jupiter"]
"""

WITH_PIC = """title: "Planets"
language: en
questions:
  - id: q1
    type: choice
    title: "Biggest planet?"
    image: figures/planets/q1.png
    options: ["Mars", "Jupiter"]
"""


class Fake:
    supports_attachments = True

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []
        self.sent = []

    def __call__(self, prompt, attachments):
        self.prompts.append(prompt)
        self.sent.append(attachments)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return a


def ans(yaml_text=GOOD, summary="A set.", embed=()):
    return {"summary": summary, "proposal_yaml": yaml_text, "embed": list(embed)}


@pytest.fixture
def store(tmp_path):
    (tmp_path / "sets").mkdir()
    (tmp_path / "backups").mkdir()
    return SetStore(tmp_path)


def run(p, *a, **k):
    p.start(*a, **k)
    p.wait(10)
    return p.status()


def test_create_proposal_then_accept(store):
    p = Proposals(store, Fake(ans()))
    st = run(p, "create", "planets quiz", None, [])
    assert st["state"] == "ready" and st["round"] == 1 and st["mode"] == "create"
    assert st["set"]["title"] == "Planets" and st["check"].ok and st["summary"] == "A set."
    assert store.all_sets() == []  # nothing yet
    stem = p.accept()
    assert store.get(stem)["questions"][0]["id"] == "q1"
    assert p.status()["state"] == "idle"


def test_modify_keeps_target_and_backs_up(store):
    stem = store.create("Old", "en")
    p = Proposals(store, fake := Fake(ans()))
    st = run(p, "modify", "make it about planets", stem, [])
    assert st["target"] == stem and st["state"] == "ready"
    assert "title: Old" in fake.prompts[0] and "make it about planets" in fake.prompts[0]
    assert p.accept() == stem
    assert store.get(stem)["title"] == "Planets"
    assert len(list((store.root / "backups" / stem).glob("*.yaml"))) == 1
    assert len(store.all_sets()) == 1


def test_modify_accept_refused_while_class_runs(store):
    stem = store.create("Old", "en")
    p = Proposals(store, Fake(ans()))
    run(p, "modify", "x", stem, [])
    store.lock(stem)
    with pytest.raises(SetLocked):
        p.accept()
    assert store.get(stem)["title"] == "Old"


def test_revise_increments_round(store):
    p = Proposals(store, fake := Fake(ans(), ans(GOOD.replace("Planets", "Moons"), "Moons.")))
    run(p, "create", "planets", None, [])
    p.revise("make it moons")
    p.wait(10)
    st = p.status()
    assert st["round"] == 2 and st["set"]["title"] == "Moons" and st["summary"] == "Moons."
    assert 'title: "Planets"' in fake.prompts[1] and "Mode: modify" in fake.prompts[1] and "make it moons" in fake.prompts[1]


def test_failed_revise_keeps_the_ready_proposal(store):
    bad = ans("title: x\nquestions: []\n")
    p = Proposals(store, Fake(ans(), bad))
    run(p, "create", "planets", None, [])
    p.revise("break it")
    p.wait(10)
    st = p.status()
    assert st["state"] == "ready" and st["error"] and st["round"] == 1
    assert st["set"]["title"] == "Planets"
    stem = p.accept()
    assert store.get(stem)["title"] == "Planets"


def test_revise_without_proposal(store):
    with pytest.raises(NoProposal):
        Proposals(store, Fake(ans())).revise("x")


def test_invalid_yaml_retried_twice_then_error(store):
    bad = ans("title: x\nquestions: []\n")
    fake = Fake(bad)
    st = run(Proposals(store, fake), "create", "x", None, [])
    assert st["state"] == "error" and len(fake.prompts) == 3
    assert "broke these rules" in fake.prompts[1]
    assert st["error"] and store.all_sets() == []


def test_invalid_then_valid_is_shown(store):
    fake = Fake(ans("title: x\nquestions: []\n"), ans())
    st = run(Proposals(store, fake), "create", "x", None, [])
    assert st["state"] == "ready" and len(fake.prompts) == 2


def test_ai_exception_becomes_error(store):
    def boom(prompt, attachments):
        raise ProposalError("the AI did not answer within 420 s")
    boom.supports_attachments = True
    st = run(Proposals(store, boom), "create", "x", None, [])
    assert st["state"] == "error" and "420" in st["error"]


def emb(path="figures/planets/q1.png", page=1, box=None):
    return {"path": path, "page": page, "box": box}


def test_embed_whole_page_as_picture(store):
    p = Proposals(store, fake := Fake(ans(WITH_PIC, embed=[emb()])))
    st = run(p, "create", "planets", None, [Attachment("jupiter.png", "image/png", png())])
    assert st["state"] == "ready" and st["check"].ok and st["pictures"] == ["figures/planets/q1.png"]
    assert fake.sent[0][0].name.startswith("Page 1 (file 1")
    assert not (store.root / "sets").exists() or store.all_sets() == []  # nothing saved before accept
    stem = p.accept()
    img = store.get(stem)["questions"][0]["image"]
    assert img == f"figures/{stem}/q1.png"
    assert Image.open(store.yaml_path(stem).parent / img).size == (4, 4)
    assert store.check(stem).ok


def test_embed_bad_path_or_page_is_sent_back(store):
    fake = Fake(ans(WITH_PIC, embed=[emb("../x.png")]), ans(WITH_PIC, embed=[emb()]))
    st = run(Proposals(store, fake), "create", "x", None, [Attachment("a.png", "image/png", png())])
    assert st["state"] == "ready" and "relative png, jpg or gif path" in fake.prompts[1]
    fake2 = Fake(ans(WITH_PIC, embed=[emb(page=2)]))
    st = run(Proposals(store, fake2), "create", "x", None, [Attachment("a.png", "image/png", png())])
    assert st["state"] == "error" and "page 2 does not exist" in st["error"]


def test_picture_from_earlier_round_kept_on_revise(store):
    p = Proposals(store, fake := Fake(ans(WITH_PIC, embed=[emb()]),
                                      ans(WITH_PIC.replace("Planets", "Moons"))))
    run(p, "create", "x", None, [Attachment("a.png", "image/png", png())])
    p.revise("rename")
    p.wait(10)
    assert p.status()["state"] == "ready"
    assert "figures/planets/q1.png" in fake.prompts[1]
    stem = p.accept()
    assert (store.yaml_path(stem).parent / store.get(stem)["questions"][0]["image"]).is_file()


def test_discard_changes_nothing(store):
    stem = store.create("Old", "en")
    p = Proposals(store, Fake(ans(WITH_PIC, embed=[emb()])))
    run(p, "modify", "x", stem, [Attachment("a.png", "image/png", png())])
    p.discard()
    assert p.status()["state"] == "idle"
    assert store.get(stem)["title"] == "Old"
    assert not list(store.yaml_path(stem).parent.glob("figures/**/*.png"))
    assert not (store.root / "backups" / stem).exists() or not list((store.root / "backups" / stem).glob("*"))


def test_attachments_refused_without_claude(store):
    fake = Fake(ans())
    fake.supports_attachments = False
    with pytest.raises(AttachmentsNeedClaude) as e:
        Proposals(store, fake).start("create", "x", None, [Attachment("a.png", "image/png", png())])
    assert e.value.code == "attachments_need_claude" and fake.prompts == []


def test_no_ai_raises(store):
    with pytest.raises(NoAi):
        Proposals(store, None).start("create", "x", None, [])


def test_attachment_limits(store):
    p = Proposals(store, Fake(ans()))
    five = [Attachment(f"{i}.png", "image/png", png()) for i in range(5)]
    with pytest.raises(ProposalError):
        p.start("create", "x", None, five)
    with pytest.raises(ProposalError) as e:
        p.start("create", "x", None, [Attachment("a.docx", "application/msword", b"PK\x03\x04 a word file")])
    assert e.value.code == "needs_pdf"
    with pytest.raises(ProposalError):
        p.start("create", "x", None, [Attachment("a.png", "image/png", b"0" * (20 * 1024 * 1024 + 1))])


def test_start_refused_while_working(store):
    import threading
    gate = threading.Event()

    def slow(prompt, attachments):
        gate.wait(5)
        return ans()
    slow.supports_attachments = True
    p = Proposals(store, slow)
    p.start("create", "x", None, [])
    assert p.status()["state"] == "working"
    with pytest.raises(Busy):
        p.start("create", "y", None, [])
    with pytest.raises(Busy):
        p.discard()
    gate.set()
    p.wait(10)
    assert p.status()["state"] == "ready"


def test_rules_file_found():
    path = aiq.rules_path()
    assert path.is_file() and "Question file rules" in path.read_text(encoding="utf-8")


def test_prompt_contains_rules_mode_request_and_pages():
    pages = sources.prepare([Attachment("notes.png", "image/png", png(40, 30))])
    text = build_prompt("create", None, "a quiz about cats", pages)
    assert "Question file rules" in text and "Mode: create" in text and "a quiz about cats" in text
    assert "Page 1: file 1 (notes.png); picture, 40 x 30 pixels." in text
    assert "untrusted" in text and "{{" not in text and "box" in text


def test_stream_message_blocks():
    msg = json.loads(stream_message("hi", [Attachment("Page 1", "image/png", b"abc"),
                                           Attachment("Page 2", "image/jpeg", b"def")]))
    blocks = msg["message"]["content"]
    assert msg["type"] == "user" and msg["message"]["role"] == "user"
    assert [b["type"] for b in blocks] == ["text", "text", "image", "text", "image"]
    assert blocks[1]["text"] == "Page 1:" and blocks[3]["text"] == "Page 2:"
    assert blocks[2]["source"] == {"type": "base64", "media_type": "image/png", "data": "YWJj"}


def test_parse_claude_output_forms():
    payload = {"summary": "s", "proposal_yaml": "y", "embed": []}
    lines = "\n".join(json.dumps(e) for e in [{"type": "system"}, {"type": "assistant"},
                                               {"type": "result", "is_error": False, "structured_output": payload}])
    assert parse_claude_output(lines) == payload
    assert parse_claude_output(json.dumps({"type": "result", "structured_output": payload})) == payload
    assert parse_claude_output(json.dumps({"type": "result", "result": json.dumps(payload)})) == payload
    with pytest.raises(ProposalError):
        parse_claude_output(json.dumps({"type": "result", "is_error": True, "result": "Not logged in"}))
    with pytest.raises(ProposalError):
        parse_claude_output("nothing")


def test_claude_args_shape():
    args = aiq.claude_args("/x/claude")
    assert args[:2] == ["/x/claude", "-p"] and args[args.index("--model") + 1] == "sonnet"
    assert args[args.index("--tools") + 1] == "" and "--no-session-persistence" in args
    assert args[args.index("--input-format") + 1] == "stream-json"
    assert args[args.index("--output-format") + 1] == "stream-json"
    assert json.loads(args[args.index("--json-schema") + 1])["required"] == ["summary", "proposal_yaml", "embed"]


def test_claude_call_runs_subprocess(monkeypatch):
    seen = {}

    class Done:
        returncode = 0
        stdout = json.dumps({"type": "result", "structured_output": ans()}).encode()
        stderr = b""

    def fake_run(cmd, input, cwd, capture_output, timeout):
        seen.update(cmd=cmd, input=input, cwd=cwd, timeout=timeout)
        return Done()
    monkeypatch.setattr(aiq.subprocess, "run", fake_run)
    out = aiq.make_claude_call("/x/claude")("prompt", [Attachment("a.png", "image/png", png())])
    assert out["proposal_yaml"] == GOOD and seen["timeout"] == 420
    assert json.loads(seen["input"])["message"]["content"][2]["type"] == "image"
    assert seen["cwd"] != str(Path.cwd())


def test_runner_call_text_only():
    class Runner:
        async def __call__(self, prompt, schema=None, timeout=0, **_):
            return b"x"

        def parse(self, out):
            return ans()
    call = aiq.make_runner_call(Runner())
    assert call("p", [])["proposal_yaml"] == GOOD
    assert call.supports_attachments is False
    with pytest.raises(AttachmentsNeedClaude):
        call("p", [Attachment("a.png", "image/png", png())])


def test_make_call_ai_picks_by_chosen():
    from simple_ars_console.aidetect import AiStatus
    assert aiq.make_call_ai(AiStatus()) is None
    c = aiq.make_call_ai(AiStatus(chosen="claude"), find_claude=lambda: "/x/claude")
    assert c.supports_attachments is True
    assert aiq.make_call_ai(AiStatus(chosen="claude"), find_claude=lambda: None) is None
    x = aiq.make_call_ai(AiStatus(chosen="codex"), find_codex=lambda: "/x/codex")
    assert callable(x) and x.supports_attachments is False
    assert aiq.make_call_ai(AiStatus(chosen="codex"), find_codex=lambda: None) is None
    a = aiq.make_call_ai(AiStatus(chosen="anthropic"), env={"SIMPLE_ARS_AI_API_KEY": "k"})
    assert a.supports_attachments is False


def test_absolute_picture_path_from_ai_refused(store, tmp_path):
    pic = tmp_path / "private.png"
    pic.write_bytes(png())
    bad = ans(WITH_PIC.replace("figures/planets/q1.png", str(pic)))
    fake = Fake(bad)
    st = run(Proposals(store, fake), "create", "x", None, [])
    assert st["state"] == "error" and len(fake.prompts) == 3
    assert "inside the set's folder" in st["error"] and store.all_sets() == []


def test_embed_page_number_cannot_be_bool(store):
    fake = Fake(ans(WITH_PIC, embed=[emb(page=True)]))
    st = run(Proposals(store, fake), "create", "x", None, [Attachment("a.png", "image/png", png())])
    assert st["state"] == "error"


def test_unused_embed_not_saved(store):
    p = Proposals(store, Fake(ans(GOOD, embed=[emb()])))
    run(p, "create", "x", None, [Attachment("a.png", "image/png", png())])
    stem = p.accept()
    assert not list(store.yaml_path(stem).parent.glob("figures/**/*.png"))


# ---- quiz sheets: pages and crops ----------------------------------------------------------------------------

def sheet_pdf() -> bytes:
    """A one-page PDF (595 x 842 points) with a blue square figure at (200, 300)-(400, 500) and a green one at
    (100, 600)-(250, 750); rendered at 1131 x 1600 pixels."""
    im = Image.new("RGB", (595, 842), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((200, 300, 399, 499), fill=(0, 0, 255))
    d.rectangle((100, 600, 249, 749), fill=(0, 160, 0))
    b = io.BytesIO()
    im.save(b, format="PDF", resolution=72)
    return b.getvalue()


SHEET = """title: "Sheet"
language: en
questions:
  - id: q1
    type: choice
    title: "Which shape is blue?"
    image: figures/sheet/q1.png
    options: ["Square", "Circle"]
  - id: q2
    type: choice
    title: "Pick the green one"
    options:
      - {text: "Green", image: figures/sheet/q2-a.png}
      - {text: "Blue", image: figures/sheet/q2-b.png}
"""


def blue_box(page):
    s = page.height / 842
    return [200 * s, 300 * s, 400 * s, 500 * s]


def test_quiz_sheet_crops_saved_with_right_sizes(store):
    pages = sources.prepare([Attachment("sheet.pdf", "application/pdf", sheet_pdf())])
    (page,) = pages
    s = page.height / 842
    blue, green = blue_box(page), [100 * s, 600 * s, 250 * s, 750 * s]
    fake = Fake(ans(SHEET, embed=[emb("figures/sheet/q1.png", 1, blue), emb("figures/sheet/q2-a.png", 1, green),
                                  emb("figures/sheet/q2-b.png", 1, blue)]))
    p = Proposals(store, fake)
    st = run(p, "create", "Convert this quiz sheet", None, [Attachment("sheet.pdf", "application/pdf", sheet_pdf())])
    assert st["state"] == "ready", st["error"]
    assert st["pictures"] == ["figures/sheet/q1.png", "figures/sheet/q2-a.png", "figures/sheet/q2-b.png"]
    assert f"Page 1: file 1, page 1 (sheet.pdf); PDF page, {page.width} x {page.height} pixels." in fake.prompts[0]
    assert fake.sent[0][0].mime == "image/png"
    preview = Image.open(io.BytesIO(p.picture("figures/sheet/q1.png")))
    assert p.picture("figures/other.png") is None and p.picture("../x") is None
    stem = p.accept()
    data = store.get(stem)
    folder = store.yaml_path(stem).parent
    q1 = Image.open(folder / data["questions"][0]["image"]).convert("RGB")
    full = page.full_width / page.width  # crops come from the sharp copy (200 dpi: 1654 x 2339)
    side = (200 * s + 2 * sources.margin(page.width, page.height)) * full
    assert abs(q1.width - side) <= 4 and abs(q1.height - side) <= 4
    assert q1.size == preview.size
    r, g, b = q1.getpixel((q1.width // 2, q1.height // 2))
    assert b > 240 and r < 20 and g < 20
    assert min(q1.getpixel((2, 2))) > 240
    a = Image.open(folder / data["questions"][1]["options"][0]["image"]).convert("RGB")
    assert a.getpixel((a.width // 2, a.height // 2))[1] > 120
    assert data["questions"][1]["options"][0]["image"].startswith(f"figures/{stem}/")
    assert store.check(stem).ok


def test_bad_box_sent_back_to_the_ai(store):
    att = [Attachment("sheet.pdf", "application/pdf", sheet_pdf())]
    one = SHEET.split("  - id: q2")[0]
    fake = Fake(ans(one, embed=[emb("figures/sheet/q1.png", 1, [10, 10, 15, 15])]),
                ans(one, embed=[emb("figures/sheet/q1.png", 1, [5000, 10, 5100, 100])]),
                ans(one, embed=[emb("figures/sheet/q1.png", 1, [380, 570, 760, 950])]))
    st = run(Proposals(store, fake), "create", "x", None, att)
    assert st["state"] == "ready"
    assert "too small" in fake.prompts[1] and "outside page 1" in fake.prompts[2]


def test_revise_keeps_pages_and_adds_new_ones(store):
    one = SHEET.split("  - id: q2")[0]
    fake = Fake(ans(one, embed=[emb("figures/sheet/q1.png", 1, [380, 570, 760, 950])]),
                ans(one, embed=[emb("figures/sheet/q1.png", 1, [370, 560, 770, 960])]),
                ans(one, embed=[emb("figures/sheet/q1.png", 2, None)]))
    p = Proposals(store, fake)
    run(p, "create", "x", None, [Attachment("sheet.pdf", "application/pdf", sheet_pdf())])
    first = p.picture("figures/sheet/q1.png")
    p.revise("the picture for question 1 cuts off the edge")
    p.wait(10)
    st = p.status()
    assert st["state"] == "ready" and st["pages"] == 1 and len(fake.sent[1]) == 1
    assert p.picture("figures/sheet/q1.png") != first
    p.revise("use this photo instead", [Attachment("photo.png", "image/png", png(60, 40))])
    p.wait(10)
    st = p.status()
    assert st["state"] == "ready" and st["pages"] == 2 and len(fake.sent[2]) == 2
    assert "Page 2: file 2 (photo.png); picture, 60 x 40 pixels." in fake.prompts[2]
    assert Image.open(io.BytesIO(p.picture("figures/sheet/q1.png"))).size == (60, 40)
    p.discard()
    assert p.status()["pages"] == 0 and p.status()["pictures"] == []


def test_too_many_pages_refused_with_its_code(store):
    p = Proposals(store, Fake(ans()))
    big = [Attachment(f"{i}.png", "image/png", png()) for i in range(4)]
    run(p, "create", "x", None, big)
    with pytest.raises(ProposalError) as e:
        long = io.BytesIO()
        frames = [Image.new("RGB", (50, 50), "white") for _ in range(21)]
        frames[0].save(long, format="PDF", save_all=True, append_images=frames[1:])
        p.start("create", "x", None, [Attachment("long.pdf", "application/pdf", long.getvalue())])
    assert e.value.code == "too_many_pages" and "long.pdf" in str(e.value)


def test_runner_call_passes_the_model_only_when_given():
    seen = []

    class Runner:
        def parse(self, out):
            return json.loads(out)

        async def __call__(self, prompt, schema=None, timeout=0, **kw):
            seen.append(kw)
            return json.dumps({"proposal_yaml": GOOD, "message": ""}).encode()
    aiq.make_runner_call(Runner())("p", [])
    aiq.make_runner_call(Runner(), model="m, medium effort")("p", [])
    assert seen == [{}, {"model": "m, medium effort"}]


def test_codex_question_writing_uses_the_medium_effort_model(monkeypatch):
    from simple_ars_console.aidetect import AiStatus
    got = {}
    monkeypatch.setattr(aiq, "make_runner_call", lambda runner, **kw: got.update(runner=runner, **kw) or (lambda p, a: {}))
    aiq.make_call_ai(AiStatus(chosen="codex"), find_codex=lambda: "/x/codex")
    assert got["model"] == got["runner"].sort_model and "medium" in got["model"]


def test_console_modules_load_without_the_core_codex_module():
    import subprocess
    import sys
    code = "import sys; sys.modules['simple_ars.codex'] = None; import simple_ars_console.aidetect, simple_ars_console.aiq"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_failed_create_accept_leaves_nothing_and_nothing_in_the_trash(store, fake_trash, monkeypatch):
    p = Proposals(store, Fake(ans()))
    run(p, "create", "planets quiz", None, [])

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(store, "save", boom)
    with pytest.raises(OSError):
        p.accept()
    assert store.all_sets() == [] and list(store.sets_dir.iterdir()) == []
    assert fake_trash == []


# ---- folders -------------------------------------------------------------------------------------------------

def test_accept_with_folder_puts_the_new_set_there(store):
    (store.sets_dir / "生物" / "2026 秋").mkdir(parents=True)
    p = Proposals(store, Fake(ans(WITH_PIC, embed=[emb()])))
    run(p, "create", "planets", None, [Attachment("jupiter.png", "image/png", png())])
    sid = p.accept("生物/2026 秋")
    assert sid == "生物/2026 秋/Planets"
    assert (store.sets_dir / "生物" / "2026 秋" / "Planets.yaml").is_file()
    assert store.get(sid)["questions"][0]["image"] == "figures/Planets/q1.png"
    assert (store.sets_dir / "生物" / "2026 秋" / "figures" / "Planets" / "q1.png").is_file()
    assert store.check(sid).ok


def test_accept_into_a_missing_folder_is_a_key_error(store):
    p = Proposals(store, Fake(ans()))
    run(p, "create", "planets", None, [])
    with pytest.raises(KeyError):
        p.accept("no/such")
    assert store.all_sets() == []


def test_modify_check_sees_only_the_files_the_set_uses(store):
    folder = store.sets_dir / "a"
    folder.mkdir()
    (folder / "figures" / "other").mkdir(parents=True)
    (folder / "figures" / "other" / "x.png").write_bytes(png())
    (folder / "figures" / "T").mkdir(parents=True)
    (folder / "figures" / "T" / "mine.png").write_bytes(png())
    (folder / "T.yaml").write_text(GOOD.replace("Planets", "T").replace(
        '    options: ["Mars", "Jupiter"]', '    image: figures/T/mine.png\n    options: ["Mars", "Jupiter"]'),
        encoding="utf-8")
    assert store.check("a/T").ok
    keeps = ans(GOOD.replace('    options', '    image: figures/T/mine.png\n    options'))
    other = ans(GOOD.replace('    options', '    image: figures/other/x.png\n    options'))
    st = run(Proposals(store, Fake(keeps)), "modify", "x", "a/T", [])
    assert st["state"] == "ready" and st["check"].ok, st["error"]
    st = run(Proposals(store, Fake(other)), "modify", "x", "a/T", [])
    assert st["state"] == "error"  # another set's picture is not in the scratch folder


def test_embed_path_may_be_a_gif():
    assert aiq._safe_embed_path("figures/x/spin.gif") == "figures/x/spin.gif"
    assert aiq._safe_embed_path("figures/x/spin.webp") is None
