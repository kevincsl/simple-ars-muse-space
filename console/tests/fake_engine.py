"""A stand-in for the simple-ars engine (and its report), for the class-run tests.

Engine: fake_engine.py <yaml> --port N --runs-dir DIR [other flags...]
  Makes a run folder with state.json, serves /api/healthz and /api/echo on 127.0.0.1:N, prints READY_JSON,
  and on SIGINT (SIGBREAK on Windows) writes sessions.csv and answers.csv and exits 0.
  Env: FAKE_NO_POST=1 (POST /api/echo answers 404), FAKE_NEVER_READY=1 (never prints READY_JSON),
  FAKE_DIE_AFTER=<s> (exits with code 3 after s seconds, writing nothing; FAKE_DIE_CODE=<n> for another code),
  FAKE_CHANGE_AFTER=<s> (prints READY_JSON again with "changed": true after s seconds),
  FAKE_PROGRESS=<s> (prints the Quick Tunnel PROGRESS_JSON lines, a failed first tunnel and a second one, and
  waits s seconds at its test before READY_JSON),
  FAKE_DIE_AFTER_ECHO=1 (exits with code 3 right after answering POST /api/echo),
  FAKE_TUNNEL_CODE=<code> (prints a TUNNEL_JSON line with that code before READY_JSON; with FAKE_TUNNEL_EXIT=1 it
  then exits with code 2 instead, as the core does for a tunnel that can't start),
  FAKE_CHANGE_URL=1 (the READY_JSON of FAKE_CHANGE_AFTER has a new public_url: http://localhost:<port>),
  FAKE_GRANDCHILD=<file> (starts a long-sleeping child in its own process group, like cloudflared, and
  appends that child's pid to <file>).
Report: fake_engine.py report <run_dir> [flags...]  -- writes ars_report_<run>.pdf and prints "Report: <path>".
  A run with events.jsonl but no sessions.csv (one that did not stop) is finished first, as the core does:
  sessions.csv gets a row and events.jsonl a run_stopped line. Env: FAKE_REPORT_WAIT=<file> (waits until
  <file> exists before writing anything).
"""

import json
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def report(argv: list[str]) -> None:
    run_dir = Path(argv[0])
    (run_dir / "report_args.json").write_text(json.dumps(argv), encoding="utf-8")
    if os.environ.get("FAKE_REPORT_FAIL"):
        print("no browser", file=sys.stderr)
        sys.exit(2)
    gate = os.environ.get("FAKE_REPORT_WAIT")
    while gate and not Path(gate).exists():
        time.sleep(0.05)
    events = run_dir / "events.jsonl"
    if events.is_file() and not (run_dir / "sessions.csv").exists():
        (run_dir / "sessions.csv").write_text("\ufeffquestion_id,total\r\nq1,2\r\n", encoding="utf-8")
        with open(events, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "run_stopped", "at": "finished later"}) + "\n")
    out = run_dir / f"ars_report_{run_dir.name}.pdf"
    out.write_bytes(b"%PDF-fake")
    print(f"Report: {out}", flush=True)


def engine(argv: list[str]) -> None:
    port = int(argv[argv.index("--port") + 1])
    runs = Path(argv[argv.index("--runs-dir") + 1])
    base, n = f"{time.strftime('%Y%m%d-%H%M%S')}-{port}", 1
    runs.mkdir(parents=True, exist_ok=True)
    while True:  # like the core: a second start within the same second gets its own folder
        run_dir = runs / (base if n == 1 else f"{base}-{n}")
        try:
            run_dir.mkdir()
            break
        except FileExistsError:
            n += 1
    (run_dir / "state.json").write_text("{}", encoding="utf-8")
    (run_dir / "argv.json").write_text(json.dumps({"argv": argv, "path": os.environ.get("PATH", "")}),
                                       encoding="utf-8")
    no_post = bool(os.environ.get("FAKE_NO_POST"))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body: dict) -> None:
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/api/healthz":
                self._send(200, {"ok": True, "version": "9.9.9"})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/api/echo" and not no_post:
                self._send(200, {"nonce": json.loads(body)["nonce"]})
                if os.environ.get("FAKE_DIE_AFTER_ECHO"):
                    self.wfile.flush()
                    os._exit(3)
            else:
                self._send(404, {"error": "not found"})

    pid_file = os.environ.get("FAKE_GRANDCHILD")
    if pid_file:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(pid_file, "a", encoding="utf-8") as f:
            f.write(f"{child.pid}\n")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def finish(*_):
        (run_dir / "sessions.csv").write_text("session_id,question_id\n1,q1\n", encoding="utf-8-sig")
        (run_dir / "answers.csv").write_text("session_id,answer\n1,Yes\n", encoding="utf-8-sig")
        print("Results saved", flush=True)
        os._exit(0)

    signal.signal(signal.SIGINT, finish)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, finish)

    base = f"http://127.0.0.1:{port}"
    public = base  # with --no-tunnel the core gives its LAN address here
    info = {"version": "9.9.9", "port": port, "presenter_url": f"http://localhost:{port}/present?key=SECRETKEY",
            "presenter_remote_url": f"{public}/present?key=SECRETKEY",
            "presenter_remote_qr_url": f"http://localhost:{port}/present/qr?key=SECRETKEY",
            "audience_url": f"{public}/join?code=1234",
            "public_url": public, "run_dir": str(run_dir.resolve())}
    wait = float(os.environ.get("FAKE_PROGRESS") or 0)
    if wait:
        for attempt in (1, 2):  # the first tunnel fails its test, the second passes
            for stage in ("tunnel_starting", "tunnel_address", "tunnel_testing"):
                line = {"stage": stage, "tunnel": "quick", "attempt": attempt, "attempts": 5}
                print(f"PROGRESS_JSON {json.dumps(line)}", flush=True)
        time.sleep(wait)
    code = os.environ.get("FAKE_TUNNEL_CODE")
    if code:
        line = {"code": code, "tunnel": "pinggy-pro", "message": f"English message for {code}"}
        print(f"TUNNEL_JSON {json.dumps(line)}", flush=True)
        if os.environ.get("FAKE_TUNNEL_EXIT"):
            sys.exit(2)
    print("simple-ars 9.9.9 ready", flush=True)
    print(f"Presenter: {info['presenter_url']}", flush=True)
    if not os.environ.get("FAKE_NEVER_READY"):
        print(f"READY_JSON {json.dumps(info)}", flush=True)
    start = time.monotonic()
    die_after = float(os.environ.get("FAKE_DIE_AFTER") or 0)
    change_after = float(os.environ.get("FAKE_CHANGE_AFTER") or 0)
    while True:
        time.sleep(0.05)
        if die_after and time.monotonic() - start > die_after:
            print("crashed", file=sys.stderr, flush=True)
            os._exit(int(os.environ.get("FAKE_DIE_CODE") or 3))
        if change_after and time.monotonic() - start > change_after:
            change_after = 0
            info = {**info, "audience_url": f"{public}/join?code=5678", "changed": True}
            if os.environ.get("FAKE_CHANGE_URL"):
                info["public_url"] = f"http://localhost:{port}"
            print(f"READY_JSON {json.dumps(info)}", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "report":
        report(sys.argv[2:])
    else:
        engine(sys.argv[1:])
