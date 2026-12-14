import json
import struct
import zlib
from pathlib import Path

import pytest

from simple_ars_console import aiq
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
    assert store.list() == []  # nothing yet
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
    assert len(store.list()) == 1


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
    assert st["error"] and store.list() == []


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


def test_embed_attachment_as_picture(store):
    p = Proposals(store, Fake(ans(WITH_PIC, embed=[{"path": "figures/planets/q1.png", "attachment": 1}])))
    st = run(p, "create", "planets", None, [Attachment("jupiter.png", "image/png", png())])
    assert st["state"] == "ready" and st["check"].ok
    assert not (store.root / "sets").exists() or store.list() == []  # nothing saved before accept
    stem = p.accept()
    img = store.get(stem)["questions"][0]["image"]
    assert img == f"figures/{stem}/q1.png"
    assert (store.yaml_path(stem).parent / img).read_bytes() == png()
    assert store.check(stem).ok


def test_embed_bad_path_or_pdf_is_sent_back(store):
    fake = Fake(ans(WITH_PIC, embed=[{"path": "../x.png", "attachment": 1}]),
                ans(WITH_PIC, embed=[{"path": "figures/planets/q1.png", "attachment": 1}]))
    st = run(Proposals(store, fake), "create", "x", None, [Attachment("a.png", "image/png", png())])
    assert st["state"] == "ready" and "relative png or jpg path" in fake.prompts[1]
    fake2 = Fake(ans(WITH_PIC, embed=[{"path": "figures/planets/q1.png", "attachment": 1}]))
    st = run(Proposals(store, fake2), "create", "x", None, [Attachment("a.pdf", "application/pdf", b"%PDF-1.4")])
    assert st["state"] == "error" and "not a PNG or JPEG" in st["error"]


def test_picture_from_earlier_round_kept_on_revise(store):
    p = Proposals(store, fake := Fake(ans(WITH_PIC, embed=[{"path": "figures/planets/q1.png", "attachment": 1}]),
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
    p = Proposals(store, Fake(ans(WITH_PIC, embed=[{"path": "figures/planets/q1.png", "attachment": 1}])))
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
    with pytest.raises(ProposalError):
        p.start("create", "x", None, [Attachment("a.gif", "image/gif", b"GIF89a")])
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


def test_prompt_contains_rules_mode_request_and_attachments():
    text = build_prompt("create", None, "a quiz about cats", [Attachment("notes.pdf", "application/pdf", b"x")])
    assert "Question file rules" in text and "Mode: create" in text and "a quiz about cats" in text
    assert "1. notes.pdf (application/pdf)" in text and "untrusted" in text and "{{" not in text


def test_stream_message_blocks():
    msg = json.loads(stream_message("hi", [Attachment("a.png", "image/png", b"abc"),
                                           Attachment("b.pdf", "application/pdf", b"def")]))
    blocks = msg["message"]["content"]
    assert msg["type"] == "user" and msg["message"]["role"] == "user"
    assert [b["type"] for b in blocks] == ["text", "image", "document"]
    assert blocks[1]["source"] == {"type": "base64", "media_type": "image/png", "data": "YWJj"}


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
    assert json.loads(seen["input"])["message"]["content"][1]["type"] == "image"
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
    a = aiq.make_call_ai(AiStatus(chosen="anthropic"), env={"SIMPLE_ARS_AI_API_KEY": "k"})
    assert a.supports_attachments is False


def test_absolute_picture_path_from_ai_refused(store, tmp_path):
    pic = tmp_path / "private.png"
    pic.write_bytes(png())
    bad = ans(WITH_PIC.replace("figures/planets/q1.png", str(pic)))
    fake = Fake(bad)
    st = run(Proposals(store, fake), "create", "x", None, [])
    assert st["state"] == "error" and len(fake.prompts) == 3
    assert "inside the set's folder" in st["error"] and store.list() == []


def test_embed_attachment_number_cannot_be_bool(store):
    fake = Fake(ans(WITH_PIC, embed=[{"path": "figures/planets/q1.png", "attachment": True}]))
    st = run(Proposals(store, fake), "create", "x", None, [Attachment("a.png", "image/png", png())])
    assert st["state"] == "error"


def test_unused_embed_not_saved(store):
    p = Proposals(store, Fake(ans(GOOD, embed=[{"path": "figures/planets/q1.png", "attachment": 1}])))
    run(p, "create", "x", None, [Attachment("a.png", "image/png", png())])
    stem = p.accept()
    assert not list(store.yaml_path(stem).parent.glob("figures/**/*.png"))
