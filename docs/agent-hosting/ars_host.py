#!/usr/bin/env python3
"""Runs simple-ars-console for an AI agent and connects it to the agent's app. Standard library only, Python 3.12+,
Linux and macOS. The guide is build-procedure.md in this folder.

    ars_host.py init --language en --tunnel quick --ai bridge   write data/settings.json and data/.env (never replaces)
    ars_host.py page OUT [--platform DIR]                       copy the console's page with the host scripts added
    ars_host.py start | stop [--force] | status                 the console, the gateway and (when used) the AI bridge
    ars_host.py work [--wait]                                   what the agent has to do now, as JSON
    ars_host.py answer ID FILE                                  answer an AI request ("-" reads standard input)
    ars_host.py done ID                                         a file was delivered, or a notice was passed on

Everything lives in one folder: --home, or ARS_HOST_HOME, or ~/simple-ars-host. Ports: ARS_CONSOLE_PORT (8300),
ARS_GATEWAY_PORT (8100), ARS_BRIDGE_PORT (8200), ARS_ENGINE_PORT (8000, used by init only).
"""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATIC = HERE.parents[1] / "console" / "src" / "simple_ars_console" / "static"
CONSOLE_PORT = int(os.environ.get("ARS_CONSOLE_PORT", "8300"))
GATEWAY_PORT = int(os.environ.get("ARS_GATEWAY_PORT", "8100"))
BRIDGE_PORT = int(os.environ.get("ARS_BRIDGE_PORT", "8200"))
ENGINE_PORT = int(os.environ.get("ARS_ENGINE_PORT", "8000"))
API_VERSION = 1
MAX_FILE = 20 * 1024 * 1024
MAX_BODY = 125 * 1024 * 1024  # the console itself refuses bodies over 120 MB
BRIDGE_WAIT = float(os.environ.get("ARS_BRIDGE_WAIT", "280"))  # below the 300 s the console waits (init's .env)
LEASE = 150  # seconds before `work` reports the same item again
BLOCKED_EVERY = 300  # seconds between two connection_blocked notices
TUNNELS = ["quick", "named", "pinggy", "pinggy-pro", "none"]
CSP = "default-src 'self'; img-src 'self' data:"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".png": "image/png"}
# Local calls never go through the machine's proxy.
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def write_atomic(path: Path, text: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    tmp.replace(path)


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def console_call(method: str, path: str, body=None, timeout: float = 110) -> tuple[int, object]:
    """One console API call: (HTTP status, parsed JSON). Status 0: the console can't be reached."""
    data = json.dumps(body if body is not None else {}).encode() if method == "POST" else None
    req = urllib.request.Request(f"http://127.0.0.1:{CONSOLE_PORT}{path}", method=method, data=data,
                                 headers={"X-Console": "1", "Content-Type": "application/json"})
    try:
        with LOCAL.open(req, timeout=timeout) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except (OSError, ValueError):
        return 0, {}
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, {"error": "non_json", "detail": raw[:500].decode(errors="replace")}


def health(port: int, path: str = "/healthz") -> dict:
    try:
        with LOCAL.open(f"http://127.0.0.1:{port}{path}", timeout=3) as r:
            data = json.loads(r.read())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


class Server(BaseHTTPRequestHandler):
    """Shared by the gateway and the bridge. Requests need this machine's Host header (or one the gateway was told
    to accept) and POSTs need a JSON content type, so a web page from elsewhere can't use them."""
    home: Path
    hosts: set[str]

    def log_message(self, *args):
        pass

    def send(self, data, status: int = 200, ctype: str = "application/json", headers: dict | None = None) -> None:
        raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass  # the caller went away

    def host_ok(self) -> bool:
        if self.headers.get("Host", "").lower() in self.hosts:
            return True
        self.send({"error": "forbidden", "detail": "unknown Host header"}, 403)
        return False

    def json_body(self) -> dict | None:
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            self.send({"error": "bad_request", "detail": "Content-Type must be application/json"}, 400)
            return None
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            self.close_connection = True
            self.send({"error": "too_large" if size > MAX_BODY else "bad_request"}, 413 if size > MAX_BODY else 400)
            return None
        try:
            body = json.loads(self.rfile.read(size))
        except ValueError:
            body = None
        if not isinstance(body, dict):
            self.send({"error": "bad_json"}, 400)
            return None
        return body


# -- the gateway: the app's only way to the console ------------------------------------------------------------

class Gateway(Server):
    blocked_at = 0.0

    def do_GET(self):
        if not self.host_ok():
            return
        path = self.path.split("?")[0]
        if path == "/healthz":
            return self.send({"ok": True, "app": "ars-gateway", "home": str(self.home)})
        root = (self.home / "page").resolve()
        target = (root / (path.lstrip("/") or "index.html")).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            return self.send({"error": "not_found"}, 404)
        self.send(target.read_bytes(), ctype=TYPES.get(target.suffix, "application/octet-stream"),
                  headers={"Content-Security-Policy": CSP + "; frame-ancestors 'self'",
                           "X-Content-Type-Options": "nosniff"})

    def do_POST(self):
        if not self.host_ok():
            return
        body = self.json_body()
        if body is None:
            return
        if self.path == "/hosted":
            return self.hosted(body)
        if self.path == "/save-file":
            return self.save_file(body)
        self.send({"error": "not_found"}, 404)

    def hosted(self, body: dict) -> None:
        method, path = body.get("method"), body.get("path")
        if method not in ("GET", "POST") or not isinstance(path, str) or not re.fullmatch(r"/api/[a-z][^\s\\#]*", path) \
                or ".." in path.split("?")[0]:
            return self.send({"error": "bad_path"}, 400)
        status, data = console_call(method, path, body.get("body"))
        if path == "/api/state" and isinstance(data, dict):
            code = (data.get("tunnel_status") or {}).get("code")
            if code == "connection_blocked" and time.time() - Gateway.blocked_at > BLOCKED_EVERY:
                Gateway.blocked_at = time.time()
                add_event(self.home, {"kind": "notice", "code": code, "message": data["tunnel_status"].get("message")})
        self.send({"status": status, "data": data})

    def save_file(self, body: dict) -> None:
        name = re.sub(r"[^\w.\- ]", "_", Path(str(body.get("filename") or "")).name).lstrip(". ")[-150:] or "file"
        try:
            raw = base64.b64decode(body.get("data") or "", validate=True)
        except (binascii.Error, TypeError, ValueError):
            return self.send({"ok": False, "error": "bad_base64"}, 400)
        if len(raw) > MAX_FILE:
            return self.send({"ok": False, "error": "too_large"}, 413)
        folder = self.home / "exports" / uuid.uuid4().hex[:8]  # its own folder, so the file keeps its name
        folder.mkdir(parents=True)
        (folder / name).write_bytes(raw)
        add_event(self.home, {"kind": "file", "filename": name, "path": str(folder / name)})
        self.send({"ok": True, "filename": name})


def add_event(home: Path, event: dict) -> None:
    name = f"{int(time.time() * 1000):013d}-{uuid.uuid4().hex[:8]}"
    write_atomic(home / "events" / f"{name}.json", json.dumps({"id": name, **event}, ensure_ascii=False))


# -- the AI bridge: an OpenAI-compatible address whose answers the agent writes -----------------------------------

class Bridge(Server):
    def do_GET(self):
        if not self.host_ok():
            return
        if self.path == "/healthz":
            return self.send({"ok": True, "app": "ars-bridge", "home": str(self.home)})
        if self.path == "/v1/models":
            return self.send({"object": "list", "data": [{"id": "agent", "object": "model"}]})
        self.send({"error": {"message": "not found"}}, 404)

    def do_POST(self):
        if not self.host_ok():
            return
        body = self.json_body()
        if body is None:
            return
        if self.path != "/v1/chat/completions":
            return self.send({"error": {"message": "not found"}}, 404)
        rid = uuid.uuid4().hex[:16]
        ask, reply = self.home / "ai" / f"{rid}.json", self.home / "ai" / f"{rid}.txt"
        write_atomic(ask, json.dumps(body, ensure_ascii=False))
        try:
            end = time.monotonic() + BRIDGE_WAIT
            while not reply.exists():
                if time.monotonic() > end:
                    return self.send({"error": {"message": "the agent did not answer in time"}}, 504)
                time.sleep(0.3)
            text = reply.read_text(encoding="utf-8")
        finally:  # answered or given up: either way nobody waits for this request any more
            ask.unlink(missing_ok=True)
            reply.unlink(missing_ok=True)
        self.send({"id": rid, "object": "chat.completion", "created": int(time.time()), "model": "agent",
                   "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                   "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}})


def serve(kind: str, home: Path) -> int:
    port, cls = (GATEWAY_PORT, Gateway) if kind == "gateway" else (BRIDGE_PORT, Bridge)
    extra = os.environ.get("ARS_GATEWAY_HOSTS", "") if kind == "gateway" else ""
    cls.home = home
    cls.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"} | {h.strip().lower() for h in extra.split(",") if h.strip()}
    server = ThreadingHTTPServer(("127.0.0.1", port), cls)
    if kind == "bridge":  # requests from before a restart have nobody waiting
        shutil.rmtree(home / "ai", ignore_errors=True)
    server.serve_forever()
    return 0


# -- start, stop, status ------------------------------------------------------------------------------------------

def uses_bridge(home: Path) -> bool:
    try:
        env = (home / "data" / ".env").read_text(encoding="utf-8")
    except OSError:
        return False
    return re.search(rf"^SIMPLE_ARS_AI_BASE_URL=\W*http://(127\.0\.0\.1|localhost):{BRIDGE_PORT}\b", env, re.M) is not None


def services(home: Path) -> list[str]:
    return (["bridge"] if uses_bridge(home) else []) + ["console", "gateway"]


def own_pid(home: Path, name: str) -> int | None:
    """The process this script started, if it still runs (the command is compared, because pids are reused)."""
    try:
        pid = int((home / "run" / f"{name}.pid").read_text())
    except (OSError, ValueError):
        return None
    r = subprocess.run(["ps", "-ww", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
    want = "simple-ars-console" if name == "console" else f"ars_host.py --home {home} _{name}"
    return pid if want in r.stdout else None


def is_up(home: Path, name: str) -> bool:
    if name == "console":
        return health(CONSOLE_PORT, "/api/healthz").get("app") == "simple-ars-console"
    return health(GATEWAY_PORT if name == "gateway" else BRIDGE_PORT).get("home") == str(home)


def start(home: Path) -> int:
    exe = home / "venv" / "bin" / "simple-ars-console"
    if not exe.exists():
        print(f"{exe} is missing: install the console first (build-procedure.md, step 1)", file=sys.stderr)
        return 1
    if not (home / "data" / "settings.json").exists():
        print("data/settings.json is missing: run init first (build-procedure.md, step 2)", file=sys.stderr)
        return 1
    env = dict(os.environ)
    for key in ("NO_PROXY", "no_proxy"):  # the console calls the bridge on this machine, never through a proxy
        parts = [p for p in env.get(key, "").split(",") if p.strip()]
        env[key] = ",".join(parts + [h for h in ("127.0.0.1", "localhost") if h not in parts])
    commands = {"console": [str(exe), "--data-dir", str(home / "data"), "--port", str(CONSOLE_PORT), "--no-browser",
                            "--agent-mode"]}
    for name in ("gateway", "bridge"):
        commands[name] = [sys.executable, str(HERE / "ars_host.py"), "--home", str(home), f"_{name}"]
    (home / "run").mkdir(parents=True, exist_ok=True)
    for name in services(home):
        pid = own_pid(home, name)
        if is_up(home, name):
            if pid is None:
                print(f"{name}: its port is used by one this script did not start; stop that one, or set another port",
                      file=sys.stderr)
                return 1
            print(f"{name}: already running")
            continue
        log = home / "run" / f"{name}.log"
        if pid is None:
            with log.open("ab") as out:
                p = subprocess.Popen(commands[name], cwd=home, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                     start_new_session=True)
            (home / "run" / f"{name}.pid").write_text(str(p.pid))
        end = time.monotonic() + 40
        while not is_up(home, name):
            if time.monotonic() > end or (pid is None and p.poll() is not None):
                tail = log.read_text(errors="replace")[-2000:] if log.exists() else ""
                print(f"{name}: did not start. End of {log}:\n{tail}", file=sys.stderr)
                return 1
            time.sleep(0.3)
        print(f"{name}: started")
    return check(home)


def check(home: Path) -> int:
    """status: exit 0 when everything needed runs and fits together."""
    problems = [f"{name} is down" for name in services(home) if not is_up(home, name)]
    if not problems:
        status, state = console_call("GET", "/api/state")
        h = health(CONSOLE_PORT, "/api/healthz")
        if status != 200 or not isinstance(state, dict):
            problems.append(f"the console's state answered {status}")
        else:
            if state.get("api_version") != API_VERSION:
                problems.append(f"the console API is version {state.get('api_version')}, this script needs {API_VERSION}")
            if not h.get("core_ok"):
                problems.append(f"the installed core {h.get('core_version')} is too old for the console")
            problems += [f"warning {w.get('code')}: {w.get('message')}" for w in state.get("warnings") or []]
            ai = state.get("ai") or {}
            print(json.dumps({"console": h.get("version"), "core": h.get("core_version"),
                              "ai": ai.get("state") if ai.get("state") == "checking" else ai.get("picked"),
                              "tunnel": state["settings"].get("tunnel"), "sets": len(state.get("sets") or []),
                              "class": (state.get("class") or {}).get("state")}))
    for p in problems:
        print(p, file=sys.stderr)
    return 1 if problems else 0


def stop(home: Path, force: bool) -> int:
    if not force and own_pid(home, "console"):
        _, state = console_call("GET", "/api/state", timeout=5)
        now = (state.get("class") or {}).get("state") if isinstance(state, dict) else None
        if now in ("starting", "checking", "running", "stopping"):
            print(f"a class is {now}: stop it in the console first, or use --force", file=sys.stderr)
            return 1
    write_atomic(home / "run" / "stopped", "")  # stopped on purpose: `work` doesn't ask for a start
    left = []
    for name in ("gateway", "console", "bridge"):
        pid = own_pid(home, name)
        if pid is None:
            continue
        os.kill(pid, signal.SIGTERM)
        end = time.monotonic() + 60  # a running class saves its results first
        while own_pid(home, name) and time.monotonic() < end:
            time.sleep(0.2)
        if own_pid(home, name):
            left.append(name)
        else:
            (home / "run" / f"{name}.pid").unlink(missing_ok=True)
            print(f"{name}: stopped")
    if "bridge" not in left:  # its open requests have nobody waiting any more
        shutil.rmtree(home / "ai", ignore_errors=True)
    for name in left:
        print(f"{name}: still running", file=sys.stderr)
    return 1 if left else 0


# -- the agent's work ----------------------------------------------------------------------------------------------

def find_work(home: Path) -> list[dict]:
    items = [{"kind": "ai", "id": p.stem, "request": str(p)} for p in sorted((home / "ai").glob("*.json"))
             if not p.with_suffix(".txt").exists()]
    items += [e for e in map(read_json, sorted((home / "events").glob("*.json"))) if e.get("id")]
    down = [name for name in services(home) if not is_up(home, name)]
    if down and not (home / "run" / "stopped").exists():
        items.append({"kind": "down", "id": "down", "services": down})
    return items


def work(home: Path, wait: bool) -> int:
    """Prints new work as {"work": [...]} (exit 0), or nothing (exit 1). An item comes again after LEASE seconds if
    it is still there, so work that was lost with its agent isn't lost for good."""
    seen_file = home / "run" / "work-seen.json"
    while True:
        items, now = find_work(home), time.time()
        seen = {k: t for k, t in read_json(seen_file).items() if k in {i["id"] for i in items} and now - t < LEASE}
        new = [i for i in items if i["id"] not in seen]
        if new:
            write_atomic(seen_file, json.dumps({**seen, **{i["id"]: now for i in new}}))
            print(json.dumps({"work": new}, ensure_ascii=False))
            return 0
        if not wait:
            return 1
        time.sleep(1)


def answer(home: Path, rid: str, source: str) -> int:
    ask = home / "ai" / f"{rid}.json"
    if not re.fullmatch(r"[0-9a-f]{16}", rid) or not ask.exists():
        print("no such request: it was answered already, or the console gave up waiting", file=sys.stderr)
        return 1
    text = (sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")).strip()
    if not text:
        print("the answer is empty", file=sys.stderr)
        return 1
    if str((read_json(ask).get("response_format") or {}).get("type", "")).startswith("json"):
        try:
            json.loads(text)
        except ValueError as e:
            print(f"this request needs plain JSON, without code fences or other text: {e}", file=sys.stderr)
            return 1
    write_atomic(ask.with_suffix(".txt"), text)
    return 0


def done(home: Path, item: str) -> int:
    path = home / "events" / f"{item}.json"
    if not re.fullmatch(r"\d{13}-[0-9a-f]{8}", item) or not path.exists():
        print("no such item", file=sys.stderr)
        return 1
    path.unlink()
    return 0


# -- setup ---------------------------------------------------------------------------------------------------------

def init(home: Path, language: str, tunnel: str, ai: str) -> int:
    settings, env = home / "data" / "settings.json", home / "data" / ".env"
    there = [str(p) for p in (settings, env) if p.exists()]
    if there:
        print("already there, not changed: " + ", ".join(there), file=sys.stderr)
        return 1
    write_atomic(settings, json.dumps({
        "agent_mode": True, "update_check": False, "ui_language": language, "engine_port": ENGINE_PORT,
        "ai": "openai" if ai == "bridge" else ai, "tunnel": tunnel,
        "allowed_tunnels": [t for t in TUNNELS if t != "none" or tunnel == "none"],
        "allow_cloudflared_download": tunnel == "quick"}, indent=2) + "\n")
    lines = {"bridge": [f"SIMPLE_ARS_AI_BASE_URL=http://127.0.0.1:{BRIDGE_PORT}/v1",
                        "# a placeholder, not a secret: the bridge has no key, but the console asks for one",
                        "SIMPLE_ARS_AI_API_KEY=agent-bridge", "SIMPLE_ARS_AI_MODEL=agent", "SIMPLE_ARS_AI_TIMEOUT=300"],
             "openai": ["SIMPLE_ARS_AI_BASE_URL=", "SIMPLE_ARS_AI_API_KEY=", "SIMPLE_ARS_AI_MODEL="],
             "anthropic": ["SIMPLE_ARS_AI_API_KEY="]}.get(ai, [])
    write_atomic(env, "".join(line + "\n" for line in lines))
    print(f"wrote {settings} and {env}")
    if ai in ("openai", "anthropic"):
        print(f"fill in the empty lines of {env} before start")
    return 0


def build_page(out: Path, platform: Path) -> int:
    """The console's static folder as it is, plus platform.js, host.js and their tags in index.html."""
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    script, head = '<script type="module" src="console.js"></script>', "</title>"
    if index.count(script) != 1 or index.count(head) != 1:
        print("the console's index.html has changed: this script needs an update", file=sys.stderr)
        return 1
    if not (platform / "platform.js").is_file():
        print(f"{platform} has no platform.js", file=sys.stderr)
        return 1
    if out.exists() and any(out.iterdir()) and not (out / "version.json").is_file():
        print(f"{out} is not empty and not a console page: choose another folder", file=sys.stderr)
        return 1
    files = [p for p in platform.iterdir() if p.is_file() and not p.name.startswith(".")]
    clash = [p.name for p in files if (STATIC / p.name).exists() or p.name == "host.js"]
    if clash:
        print("these platform files would replace the console's: " + ", ".join(clash), file=sys.stderr)
        return 1
    shutil.copytree(STATIC, out, dirs_exist_ok=True)
    for p in [HERE / "page" / "host.js", *files]:
        shutil.copyfile(p, out / p.name)
    css = '  <link rel="stylesheet" href="platform.css">\n' if (platform / "platform.css").is_file() else ""
    index = index.replace(head, head + '\n  <link rel="icon" href="data:,">')
    index = index.replace("initial-scale=1\"", "initial-scale=1, viewport-fit=cover\"")
    index = index.replace("  " + script, css + '  <script type="module" src="platform.js"></script>\n'
                                               '  <script type="module" src="host.js"></script>\n  ' + script)
    (out / "index.html").write_text(index, encoding="utf-8")
    print(f"{out}: the page of console {read_json(STATIC / 'version.json').get('console')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--home", default=os.environ.get("ARS_HOST_HOME") or "~/simple-ars-host")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")
    q = sub.add_parser("init")
    q.add_argument("--language", choices=["en", "zh-TW"], required=True)
    q.add_argument("--tunnel", choices=TUNNELS, required=True)
    q.add_argument("--ai", choices=["bridge", "claude", "codex", "antigravity", "openai", "anthropic", "none"],
                   required=True)
    q = sub.add_parser("page")
    q.add_argument("out", type=Path)
    q.add_argument("--platform", type=Path, default=HERE / "page" / "browser")
    sub.add_parser("start")
    sub.add_parser("stop").add_argument("--force", action="store_true")
    sub.add_parser("status")
    sub.add_parser("work").add_argument("--wait", action="store_true")
    q = sub.add_parser("answer")
    q.add_argument("id")
    q.add_argument("file")
    sub.add_parser("done").add_argument("id")
    sub.add_parser("_gateway")
    sub.add_parser("_bridge")
    a = p.parse_args(argv)
    home = Path(a.home).expanduser().resolve()
    match a.cmd:
        case "init": return init(home, a.language, a.tunnel, a.ai)
        case "page": return build_page(a.out.expanduser(), a.platform)
        case "start":
            code = start(home)
            (home / "run" / "stopped").unlink(missing_ok=True)
            return code
        case "stop": return stop(home, a.force)
        case "status": return check(home)
        case "work": return work(home, a.wait)
        case "answer": return answer(home, a.id, a.file)
        case "done": return done(home, a.id)
        case _: return serve(a.cmd[1:], home)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
