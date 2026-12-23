#!/usr/bin/env python3
"""Muse AI bridge: OpenAI-compatible, queues prompts for Muse worker. Loopback only."""
import json, time, uuid, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
BASE=Path(__file__).parent/"ai-bridge"; P=BASE/"pending"; D=BASE/"done"
P.mkdir(parents=True,exist_ok=True); D.mkdir(parents=True,exist_ok=True)
def clear_queue():
    # On start, pending/done leftovers are stale (their callers are gone
    # after a restart); clearing them stops a worker answering a dead
    # request or a late answer being mistaken for a new one.
    for d in (P,D):
        for f in d.iterdir():
            if f.is_file(): f.unlink(missing_ok=True)
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def sendj(self,obj,code=200):
        b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code)
        self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path in ("/healthz","/v1/models"): self.sendj({"ok":True,"data":[{"id":"muse"}]})
        else: self.sendj({"error":"not_found"},404)
    def do_POST(self):
        if not self.path.startswith("/v1/chat/completions"): return self.sendj({"error":"not_found"},404)
        n=int(self.headers.get("Content-Length",0)); body=self.rfile.read(n)
        try: req=json.loads(body)
        except Exception: return self.sendj({"error":"bad_json"},400)
        rid=uuid.uuid4().hex[:16]
        tmp=P/f".{rid}.tmp"; tmp.write_text(json.dumps(req,ensure_ascii=False))
        tmp.replace(P/f"{rid}.json")  # atomic: hook never reads a partial request
        deadline=time.time()+280
        while time.time()<deadline:
            f=D/f"{rid}.txt"
            if f.exists():
                text=f.read_text(); f.unlink(missing_ok=True); (P/f"{rid}.json").unlink(missing_ok=True)
                return self.sendj({"id":rid,"object":"chat.completion","model":"muse","choices":[{"index":0,"message":{"role":"assistant","content":text},"finish_reason":"stop"}]})
            time.sleep(1)
        (P/f"{rid}.json").unlink(missing_ok=True)  # timed out: no stale pending for a later worker
        self.sendj({"error":{"message":"Muse worker timeout"}},504)
if __name__=="__main__":
    clear_queue()
    ThreadingHTTPServer(("127.0.0.1",8200),H).serve_forever()
