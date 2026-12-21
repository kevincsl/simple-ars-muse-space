"""AI attachments over the OpenAI-compatible API (issue #5): the page pictures go as image parts of the chat
completions message, through the core's runner (fake HTTP transport, no network)."""
import base64
import json

import httpx
import pytest

from simple_ars_console import aiq, sources
from simple_ars_console.aidetect import AiStatus
from simple_ars_console.aiq import Attachment, Proposals
from simple_ars_console.sets import SetStore
from simple_ars_console.paths import data_dir
from test_sources import pdf

ENV = {"SIMPLE_ARS_AI_BASE_URL": "http://127.0.0.1:9/v1", "SIMPLE_ARS_AI_MODEL": "vision-model",
       "SIMPLE_ARS_AI_API_KEY": "sk-fake"}
GOOD = 'title: "Planets"\nlanguage: en\nquestions:\n  - id: q1\n    type: choice\n    title: Which is biggest?\n' \
       '    options: [Mars, Jupiter]\n'


class Server:
    """A fake chat completions server that records each request."""

    def __init__(self, status=200, answer=None):
        self.requests: list[dict] = []
        self.status = status
        self.answer = answer or {"summary": "s", "proposal_yaml": GOOD, "embed": []}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "image input is not supported"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(self.answer)},
                                                      "finish_reason": "stop"}]})


def pictures_of(body: dict) -> list[str]:
    return [p["image_url"]["url"] for p in body["messages"][0]["content"] if p["type"] == "image_url"]


def test_openai_call_sends_pictures_as_image_parts():
    server = Server()
    call = aiq.make_openai_call(ENV, transport=httpx.MockTransport(server))
    assert call.supports_attachments is True
    pages = sources.prepare([Attachment("sheet.pdf", "application/pdf", pdf(2))])
    sent = aiq.page_attachments(pages)
    out = call("Make a quiz", sent)
    assert out["proposal_yaml"] == GOOD
    body = server.requests[0]
    assert body["model"] == "vision-model" and body["response_format"]["type"] == "json_schema"
    content = body["messages"][0]["content"]
    assert content[0]["type"] == "text" and content[0]["text"].startswith("Make a quiz")
    assert "JSON Schema" in content[0]["text"]  # the core runner's schema line is kept
    urls = pictures_of(body)
    assert len(urls) == 2 and all(u.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")) for u in urls)
    raw = base64.b64decode(urls[0].split(",", 1)[1])
    assert raw == sent[0].raw
    assert content[1] == {"type": "text", "text": sent[0].name + ":"}


def test_openai_call_without_pictures_sends_plain_text():
    server = Server()
    aiq.make_openai_call(ENV, transport=httpx.MockTransport(server))("Make a quiz", [])
    assert isinstance(server.requests[0]["messages"][0]["content"], str)


def test_a_model_that_cannot_read_pictures_says_so():
    server = Server(status=400)
    call = aiq.make_openai_call(ENV, transport=httpx.MockTransport(server))
    png = aiq.page_attachments(sources.prepare([Attachment("p.pdf", "application/pdf", pdf(1))]))
    with pytest.raises(aiq.ProposalError) as e:
        call("x", png)
    assert "vision model" in str(e.value) and "sk-fake" not in str(e.value)


def test_only_pictures_are_sent():
    with pytest.raises(aiq.BadAttachment):
        aiq.openai_content("x", [Attachment("a.pdf", "application/pdf", b"%PDF")])


def test_make_call_ai_openai_takes_attachments():
    call = aiq.make_call_ai(AiStatus(chosen="openai"), env=ENV)
    assert call.supports_attachments is True
    assert aiq.make_call_ai(AiStatus(chosen="anthropic"), env={"SIMPLE_ARS_AI_API_KEY": "k"}).supports_attachments \
        is False


def test_proposal_with_a_pdf_over_openai(tmp_path):
    data = data_dir(str(tmp_path / "data"))
    server = Server()
    p = Proposals(SetStore(data), aiq.make_openai_call(ENV, transport=httpx.MockTransport(server)))
    p.start("create", "Make a quiz from this sheet", attachments=[Attachment("sheet.pdf", "application/pdf", pdf(1))])
    p.wait(30)
    st = p.status()
    assert st["state"] == "ready", st
    assert len(pictures_of(server.requests[0])) == 1
