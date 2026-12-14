#!/usr/bin/env python3
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
"""Muse AI bridge: a local OpenAI-compatible endpoint for simple-ars.

simple-ars 1.2.0 --ai openai POSTs grouping prompts to
{SIMPLE_ARS_AI_BASE_URL}/chat/completions. Point it at this bridge
(http://127.0.0.1:8200/v1) and the prompt is queued as a file under
ai-bridge/; a Muse hook wakes a Muse worker, which reads the prompt,
produces the JSON result, and writes the response file. The bridge then
returns it in OpenAI chat-completions format. No external API key: the
model doing the grouping is Muse itself.

Audience answers inside prompts are untrusted data; the worker is
instructed to only produce the grouping JSON.

Failure contract: the worker must ALWAYS write done/<id>.txt, even when
it cannot or will not process a request (safe fallback result — see
hooks/HOOKS.md). As a backstop, this bridge sweeps pending files older
than STALE_SECS (default 240 s = 4 min; normal grouping takes ~15-35 s,
so 4 min is generous headroom while still beating the ~280 s wait):
a stale file is logged and dropped, and a request still waiting on it
notices the drop and returns 504 promptly instead of blocking for the
full wait. Without the sweep, a refused request would sit in pending/
(re-triggering the hook) while the engine waited out the whole timeout.
"""
import json
import os
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "ai-bridge"
PENDING = ROOT / "pending"
DONE = ROOT / "done"
PORT = int(os.environ.get("MUSE_AI_BRIDGE_PORT", "8200"))
WAIT_SECS = float(os.environ.get("MUSE_AI_BRIDGE_WAIT", "280"))
# Pending files older than this are presumed refused/abandoned and are
# logged and dropped. Keep it comfortably above normal worker latency
# (~15-35 s) and below WAIT_SECS so the waiting request gets its 504
# from the sweep rather than from the full wait expiring.
STALE_SECS = float(os.environ.get("MUSE_AI_BRIDGE_STALE_SECS", "240"))


def sweep_stale():
    """Log-and-drop pending requests older than STALE_SECS.

    A pending file whose done/<id>.txt already exists is answered, not
    stale — leave it for its waiting thread to clean up.
    """
    now = time.time()
    try:
        entries = list(PENDING.glob("*.json"))
    except Exception:
        return
    for path in entries:
        try:
            age = now - path.stat().st_mtime
            if age <= STALE_SECS:
                continue
            if (DONE / f"{path.stem}.txt").exists():
                continue
            path.unlink(missing_ok=True)
            print(f"{time.strftime('%H:%M:%S')} dropped stale pending "
                  f"request {path.stem} (age {age:.0f}s > {STALE_SECS:.0f}s; "
                  f"worker never answered)", flush=True)
        except Exception as e:
            print(f"sweep_stale: {path}: {e!r}", flush=True)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path in ("/healthz", "/v1/healthz"):
            return self._send(200, {"ok": True})
        return self._send(404, {"error": {"message": "not found"}})

    def do_POST(self):
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self._send(404, {"error": {"message": "not found"}})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            prompt = body["messages"][0]["content"]
        except Exception as e:
            return self._send(400, {"error": {"message": f"bad request: {e}"}})
        PENDING.mkdir(parents=True, exist_ok=True)
        DONE.mkdir(parents=True, exist_ok=True)
        sweep_stale()
        req_id = uuid.uuid4().hex[:16]
        req = {"id": req_id, "model": body.get("model"), "prompt": prompt,
               "created_at": time.time()}
        tmp = PENDING / f"{req_id}.json.tmp"
        tmp.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
        tmp.rename(PENDING / f"{req_id}.json")
        pending_path = PENDING / f"{req_id}.json"
        deadline = time.time() + WAIT_SECS
        resp_path = DONE / f"{req_id}.txt"
        last_sweep = time.time()
        while time.time() < deadline:
            if resp_path.exists():
                content = resp_path.read_text(encoding="utf-8")
                pending_path.unlink(missing_ok=True)
                resp_path.unlink(missing_ok=True)
                return self._send(200, {
                    "id": f"chatcmpl-{req_id}", "object": "chat.completion",
                    "model": body.get("model") or "muse",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": content}}],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                })
            if not pending_path.exists():
                # Swept as stale (or dropped externally) with no answer:
                # fail promptly instead of blocking until WAIT_SECS.
                return self._send(504, {"error": {"message":
                    "Muse AI bridge request dropped as stale "
                    f"(no worker answer within {STALE_SECS:.0f}s)"}})
            if time.time() - last_sweep >= 5:
                sweep_stale()
                last_sweep = time.time()
            time.sleep(0.5)
        pending_path.unlink(missing_ok=True)
        return self._send(504, {"error": {"message": "Muse AI bridge timed out waiting for Muse"}})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    PENDING.mkdir(parents=True, exist_ok=True)
    DONE.mkdir(parents=True, exist_ok=True)
    sweep_stale()
    print(f"muse ai bridge on 127.0.0.1:{PORT} "
          f"(wait {WAIT_SECS:.0f}s, stale sweep {STALE_SECS:.0f}s)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
