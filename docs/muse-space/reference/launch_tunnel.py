#!/usr/bin/env python3
"""Launch original simple-ars behind a Pinggy tunnel (Muse VM edition).

Why this exists (learned 2026-12-11):
- simple-ars finds the AI CLI with shutil.which("agy"), but agy lives in
  ~/.local/bin, which is NOT on this VM's default PATH. Without the PATH
  fix below, AI word-cloud grouping silently falls back to raw answers
  even after a successful Google login.
- AI grouping uses Muse itself: simple-ars 1.2.0 --ai openai pointed at the
  local Muse AI bridge (127.0.0.1:BRIDGE_PORT, default 8200; muse_ai_bridge.py + ars-ai-bridge
  hook), which routes each grouping prompt to a Muse worker. No API key.
- httpx crashes on this VM's NO_PROXY (bracketed [::1] entries), so the
  engine env gets a clean NO_PROXY=127.0.0.1,localhost.
- Only the engine port (ENGINE_PORT, default 8000) is tunnelled. The relay control API (RELAY_PORT, default 8100)
  is unauthenticated and must never be exposed publicly.
- Pinggy free tunnels expire after ~60 minutes and the URL changes each run.
- Run this from a shell that has the VM egress-proxy env vars (https_proxy);
  the systemd relay daemon does not have them and cannot do this.

Tunnel self-test (blank audience page diagnosis):
Some users report a blank audience page through the tunnel, cause unknown.
So before the presenter/audience links are published (printed for
tunnel_session.py to relay to the space), the public audience URL is
fetched back through the tunnel and must return HTTP 200 with the landing
page markers plus its key static script. Fetch failures retry a few times
(engine/tunnel warmup), then the whole tunnel+engine is rebuilt, up to
SELF_TEST_MAX_TUNNELS attempts within SELF_TEST_BUDGET_S. If every attempt
fails, no links are printed at all and the launcher exits with an error, so
the space shows an error instead of dead links. Link-bearing engine lines
(Presenter/Audience/Code) are buffered until the self-test passes, so a
failed attempt's stale links (and presenter key) never reach the log.
Every fetch attempt is logged (host only, never the join code or presenter
key) and summarised in a SELF_TEST_JSON line for tunnel_session.py.
Note: rebuilding restarts the engine, which creates a fresh runs/<ts>/
folder per attempt; only the final, published attempt's folder is the
session's results (stop/report packaging already picks the newest).

Usage:
  launch_tunnel.py --check [questions.yaml]   # verify only, opens nothing
  launch_tunnel.py [questions.yaml]           # tunnel + engine, Ctrl-C stops
On stop, the newest runs/<timestamp>/ folder is zipped into exports/.
"""
import json, os, re, shutil, socket, subprocess, sys, threading, time, urllib.error, urllib.request, zipfile
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent
ENGINE_PORT = int(os.environ.get("ENGINE_PORT", "8000"))
BRIDGE_PORT = int(os.environ.get("BRIDGE_PORT", os.environ.get("MUSE_AI_BRIDGE_PORT", "8200")))
DEFAULT_YAML = ROOT / "questions" / "sample.yaml"

# --- tunnel self-test tuning (bounded added startup time) ---
SELF_TEST_MAX_TUNNELS = 3        # total tunnel+engine builds, first included
SELF_TEST_FETCH_TRIES = 3        # fetches per tunnel before rebuilding it
SELF_TEST_FETCH_TIMEOUT = 6.0    # seconds per fetch (page or static file)
SELF_TEST_BUDGET_S = 90.0        # overall self-test/rebuild budget
# Stable markers of the engine's audience landing page (static/landing.html
# in simple-ars 1.3.0 and current source): the join page title and the
# script that renders it. A blank page typically means one of these (or the
# script fetch below) did not arrive intact through the tunnel.
AUDIENCE_MARKERS = (b"<title>Join</title>", b"/static/landing.js")
STATIC_REF = re.compile(rb'(?:src|href)="(/static/[^"]+\.(?:js|css))"')
LINK_LINE = re.compile(r"^(Presenter:|Presenter Remote:|Audience:|Code:)")


class TunnelError(Exception):
    """Pinggy did not produce a URL (retryable by rebuilding the tunnel)."""


class EngineStartError(Exception):
    """The engine itself failed to come up locally (not a tunnel problem,
    so rebuilding the tunnel would not help)."""


def fixed_env() -> dict:
    env = dict(os.environ)
    local_bin = str(Path.home() / ".local" / "bin")
    if local_bin not in env.get("PATH", "").split(":"):
        env["PATH"] = local_bin + ":" + env.get("PATH", "")
    env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
    env["SIMPLE_ARS_AI_BASE_URL"] = f"http://127.0.0.1:{BRIDGE_PORT}/v1"
    env["SIMPLE_ARS_AI_MODEL"] = "muse"
    env["SIMPLE_ARS_AI_TIMEOUT"] = "300"
    return env

def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0

def engine_cmd(yaml_path: Path, public_url: str | None) -> list[str]:
    cmd = [str(ROOT / "venv" / "bin" / "python"), "-m", "simple_ars",
           str(yaml_path), "--port", str(ENGINE_PORT), "--ai", "openai"]
    if public_url:
        cmd += ["--public-url", public_url]
    else:
        cmd += ["--no-tunnel"]
    return cmd

def check(yaml_path: Path) -> int:
    env = fixed_env()
    ok = True
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{BRIDGE_PORT}/healthz", timeout=3) as r:
            bridge = r.status == 200
    except Exception:
        bridge = False
    print(f"muse ai bridge: {f'up on 127.0.0.1:{BRIDGE_PORT}' if bridge else 'DOWN — grouping will be raw (start this instance\'s muse-ai-bridge unit)'}")
    print(f"questions: {yaml_path} ({'exists' if yaml_path.exists() else 'MISSING'})")
    ok &= yaml_path.exists()
    print(f"port {ENGINE_PORT}: {'free' if port_free(ENGINE_PORT) else 'IN USE — stop the old engine first'}")
    ok &= port_free(ENGINE_PORT)
    print(f"proxy env present: {'yes' if env.get('https_proxy') or env.get('HTTPS_PROXY') else 'NO — tunnel will likely fail from this shell'}")
    print("engine command would be:")
    print("  " + " ".join(engine_cmd(yaml_path, "https://<pinggy-url>")))
    print(f"self-test: public audience page fetched through the tunnel before "
          f"links are published (up to {SELF_TEST_MAX_TUNNELS} tunnel attempts, "
          f"{SELF_TEST_BUDGET_S:.0f}s budget)")
    print("check:", "OK" if ok else "problems above")
    return 0 if ok else 1

def start_pinggy(env: dict) -> tuple[subprocess.Popen, str]:
    proxy = env.get("https_proxy") or env.get("HTTPS_PROXY") or ""
    cmd = ["ssh", "-p", "443", "-o", "StrictHostKeyChecking=accept-new",
           "-o", "ServerAliveInterval=30", "-R", f"0:localhost:{ENGINE_PORT}"]
    if proxy:
        # nc -x cannot do proxy auth; proxy_connect.py reads https_proxy itself,
        # so credentials never appear in argv.
        cmd += ["-o", f"ProxyCommand={sys.executable} {ROOT / 'proxy_connect.py'} %h %p"]
    token_file = Path.home() / ".config" / "pinggy" / "token"
    token = token_file.read_text().strip() if token_file.exists() else ""
    if token:
        # Pro: HTTPS, persistent subdomain, no screening page, no 60-min cap.
        cmd.append(f"{token}@pro.pinggy.io")
    else:
        # Free: raw TCP, no browser screening page (HTTP tunnels show one;
        # X-Pinggy-No-Screen is client-side only). Plain http + port.
        cmd.append("tcp@a.pinggy.io")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=env)
    # readline() blocks, so enforce the deadline by killing ssh on expiry;
    # the read then returns "" and we raise TunnelError below.
    killer = threading.Timer(45, proc.kill)
    killer.start()
    url = None
    try:
        while True:
            line = proc.stdout.readline()
            if not line:
                break
            m = re.search(r"tcp://([A-Za-z0-9.-]+:\d+)", line) or re.search(r"(https://[A-Za-z0-9.-]+\.pinggy\.(?:link|net))", line)
            if m:
                url = m.group(1) if m.group(1).startswith("https://") else "http://" + m.group(1)
                break
    finally:
        killer.cancel()
    if not url:
        proc.kill()
        raise TunnelError("Pinggy tunnel did not produce a URL within 45s.")
    return proc, url


# --- audience page self-test ---------------------------------------------

def _opener_for(url: str) -> urllib.request.OpenerDirector:
    """Opener for fetching a public tunnel URL from this VM.

    External fetches must go through the egress proxy named in the
    http_proxy/https_proxy env vars (direct egress is blocked); without it
    the self-test would fail even on a healthy tunnel. The handler is built
    explicitly from those vars instead of urllib's env defaults so the VM's
    NO_PROXY quirks ([::1] entries) cannot interfere — a public tunnel host
    is never a NO_PROXY host. Localhost URLs (unit tests, health checks)
    bypass the proxy entirely.
    """
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() in ("127.0.0.1", "localhost", "::1"):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    proxy = (os.environ.get(f"{parsed.scheme}_proxy")
             or os.environ.get(f"{parsed.scheme.upper()}_PROXY") or "")
    if proxy and urlparse(proxy).scheme in ("http", "https"):
        return urllib.request.build_opener(
            urllib.request.ProxyHandler({parsed.scheme: proxy}))
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _scrub(text: str) -> str:
    """Strip anything secret-shaped from an error string before logging:
    proxy credentials, presenter key, join code."""
    text = re.sub(r"://[^/@\s]+@", "://", text)
    text = re.sub(r"([?&](?:key|code)=)[^&\s]+", r"\1…", text)
    return text[:300]


def _fetch(opener, url: str, timeout: float) -> tuple[int, bytes, str]:
    req = urllib.request.Request(url, headers={
        "User-Agent": "simple-ars-tunnel-self-test/1",
        "Accept": "text/html,*/*"})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.read(262144), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, e.read(262144) or b"", e.geturl() or url


def verify_audience_page(url: str, timeout: float = SELF_TEST_FETCH_TIMEOUT) -> dict:
    """One self-test fetch of the public audience URL.

    Passes only on HTTP 200 + landing-page markers + the key static script
    it references also returning 200 with a non-trivial body (a page whose
    HTML arrives but whose JS does not is exactly a blank audience page).
    The result records host only — never the join code in the URL.
    """
    started = time.monotonic()
    result = {"host": urlparse(url).netloc, "status": None, "bytes": 0,
              "marker": False, "static": None, "static_status": None,
              "static_bytes": 0, "ok": False, "error": None}
    try:
        opener = _opener_for(url)
        status, body, final_url = _fetch(opener, url, timeout)
        result.update(status=status, bytes=len(body),
                      marker=all(m in body for m in AUDIENCE_MARKERS))
        refs = [r.decode() for r in STATIC_REF.findall(body)]
        # The rendering script matters most; fall back to a stylesheet.
        ref = next((r for r in refs if r.endswith(".js")), refs[0] if refs else None)
        if ref:
            remaining = max(1.0, timeout - (time.monotonic() - started))
            s_status, s_body, _ = _fetch(opener, urljoin(final_url, ref), remaining)
            result.update(static=ref, static_status=s_status,
                          static_bytes=len(s_body))
        result["ok"] = bool(
            status == 200 and result["marker"]
            and result["static_status"] == 200 and result["static_bytes"] > 100)
    except Exception as e:
        result["error"] = _scrub(f"{type(e).__name__}: {e}")
    result["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    return result


def self_test_fetch(url: str, tunnel_attempt: int, deadline: float,
                    attempts: list) -> bool:
    """Fetch-verify with bounded retries/backoff for warmup. Appends one
    record per fetch to `attempts` and logs each to the session log."""
    for fetch_try in range(1, SELF_TEST_FETCH_TRIES + 1):
        remaining = deadline - time.time()
        if remaining <= 0:
            print("Self-test: budget exhausted before fetch", flush=True)
            return False
        r = verify_audience_page(url, timeout=min(SELF_TEST_FETCH_TIMEOUT, remaining))
        r = {"tunnel_attempt": tunnel_attempt, "fetch_try": fetch_try, **r}
        attempts.append(r)
        print(f"Self-test: tunnel_attempt={tunnel_attempt} fetch_try={fetch_try} "
              f"host={r['host']} status={r['status']} bytes={r['bytes']} "
              f"marker={'yes' if r['marker'] else 'no'} "
              f"static={r['static']} static_status={r['static_status']} "
              f"static_bytes={r['static_bytes']} elapsed_ms={r['elapsed_ms']} "
              f"ok={'yes' if r['ok'] else 'no'}"
              + (f" error={r['error']}" if r["error"] else ""), flush=True)
        if r["ok"]:
            return True
        if fetch_try < SELF_TEST_FETCH_TRIES:
            time.sleep(min(2 ** (fetch_try - 1), max(0.0, deadline - time.time())))
    return False


def _self_test_summary(attempts: list, tunnel_attempts: int, ok: bool) -> dict:
    last = attempts[-1] if attempts else {}
    return {"ok": ok, "attempts": attempts, "tunnel_attempts": tunnel_attempts,
            "last_status": last.get("status"), "host": last.get("host"),
            "checked_at": time.time()}


# --- engine process with link-line buffering ------------------------------

class EngineRun:
    """Engine subprocess whose link-bearing stdout lines are held back
    until publish() (self-test passed). Other lines stream live so AI
    grouping readiness etc. still appear in the log in real time. Children
    stay in the launcher's process group, as before, so tunnel_session's
    group SIGTERM still reaches engine + ssh directly."""

    def __init__(self, cmd: list[str], env: dict):
        self.proc = subprocess.Popen(cmd, cwd=ROOT, env=env, text=True,
                                     bufsize=1, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT)
        self.audience_url = None
        self._published = False
        self._buffered: list[str] = []
        self._lock = threading.Lock()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self):
        for line in self.proc.stdout:
            m = re.match(r"Audience:\s+(https?://\S+)", line)
            if m:
                self.audience_url = m.group(1)
            with self._lock:
                if not self._published and LINK_LINE.match(line):
                    self._buffered.append(line)
                else:
                    print(line, end="", flush=True)

    def publish(self):
        with self._lock:
            self._published = True
            for line in self._buffered:
                print(line, end="", flush=True)
            self._buffered.clear()

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)


def wait_engine_up(engine: EngineRun, timeout: float = 25.0) -> None:
    """Wait for the engine's local /healthz (never through the tunnel).
    An engine that exits or never answers locally is not a tunnel fault."""
    opener = _opener_for(f"http://127.0.0.1:{ENGINE_PORT}/healthz")
    deadline = time.time() + timeout
    while time.time() < deadline:
        if engine.proc.poll() is not None:
            raise EngineStartError(
                f"engine exited with code {engine.proc.returncode} before "
                f"answering on 127.0.0.1:{ENGINE_PORT}")
        try:
            status, _, _ = _fetch(opener, f"http://127.0.0.1:{ENGINE_PORT}/healthz", 2)
            if status == 200:
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise EngineStartError(
        f"engine did not answer /healthz on 127.0.0.1:{ENGINE_PORT} "
        f"within {timeout:.0f}s")


def _stop_tunnel(tunnel: subprocess.Popen | None) -> None:
    if tunnel is not None and tunnel.poll() is None:
        tunnel.terminate()
        try:
            tunnel.wait(timeout=5)
        except subprocess.TimeoutExpired:
            tunnel.kill()
            tunnel.wait(timeout=5)


def package_latest_run() -> None:
    runs = sorted((ROOT / "runs").glob("20*"), key=lambda p: p.stat().st_mtime)
    if not runs:
        return
    latest = runs[-1]
    out = ROOT / "exports" / f"simple-ars-{latest.name}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in latest.iterdir():
            if f.is_file():
                z.write(f, f"{latest.name}/{f.name}")
    print(f"Results packaged: {out}")

def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--check"]
    yaml_path = Path(args[0]).expanduser() if args else DEFAULT_YAML
    if "--check" in sys.argv:
        return check(yaml_path)
    if check(yaml_path) != 0:
        return 1
    env = fixed_env()
    attempts: list = []
    deadline = time.time() + SELF_TEST_BUDGET_S
    tunnel = None
    engine = None
    published = False
    try:
        for tunnel_attempt in range(1, SELF_TEST_MAX_TUNNELS + 1):
            if tunnel_attempt > 1 and deadline - time.time() < 8:
                print("Self-test: budget exhausted, not rebuilding tunnel",
                      flush=True)
                break
            try:
                tunnel, url = start_pinggy(env)
            except TunnelError as e:
                attempts.append({"tunnel_attempt": tunnel_attempt, "fetch_try": 0,
                                 "host": None, "status": None, "bytes": 0,
                                 "marker": False, "static": None,
                                 "static_status": None, "static_bytes": 0,
                                 "ok": False, "error": _scrub(str(e)),
                                 "elapsed_ms": 0})
                print(f"Self-test: tunnel_attempt={tunnel_attempt} "
                      f"pinggy failed: {e}", flush=True)
                continue
            print(f"Tunnel: {url}  (attempt {tunnel_attempt}/"
                  f"{SELF_TEST_MAX_TUNNELS}; free tier ~60 min, URL changes "
                  f"next run)", flush=True)
            engine = EngineRun(engine_cmd(yaml_path, url), env)
            try:
                wait_engine_up(engine)
            except EngineStartError as e:
                print(f"Self-test: FAILED — {e}", flush=True)
                print("SELF_TEST_JSON " + json.dumps(
                    _self_test_summary(attempts, tunnel_attempt, False)),
                    flush=True)
                return 1
            # Prefer the exact audience URL the engine printed (join code
            # included; it is fetched, never logged). Fall back to the
            # landing page at the tunnel root.
            wait_until = time.time() + 3
            while not engine.audience_url and time.time() < wait_until \
                    and engine.proc.poll() is None:
                time.sleep(0.2)
            audience_url = engine.audience_url or (url.rstrip("/") + "/")
            if self_test_fetch(audience_url, tunnel_attempt, deadline, attempts):
                summary = _self_test_summary(attempts, tunnel_attempt, True)
                engine.publish()  # links reach the log only now
                published = True
                print("SELF_TEST_JSON " + json.dumps(summary), flush=True)
                print(f"Self-test: OK host={summary['host']} "
                      f"tunnel_attempt={tunnel_attempt}", flush=True)
                break
            print(f"Self-test: attempt {tunnel_attempt} failed, "
                  f"{'rebuilding tunnel' if tunnel_attempt < SELF_TEST_MAX_TUNNELS else 'giving up'}",
                  flush=True)
            engine.stop()
            engine = None
            _stop_tunnel(tunnel)
            tunnel = None
            # Free Pinggy allows one concurrent tunnel: make sure the old
            # engine port is released before the next build.
            port_deadline = time.time() + 5
            while not port_free(ENGINE_PORT) and time.time() < port_deadline:
                time.sleep(0.5)
            time.sleep(1)
        if not published:
            summary = _self_test_summary(
                attempts, min(SELF_TEST_MAX_TUNNELS,
                              max((a["tunnel_attempt"] for a in attempts),
                                  default=0)), False)
            print("SELF_TEST_JSON " + json.dumps(summary), flush=True)
            print("Self-test: FAILED — 學生頁面自我測試失敗（隧道可能無法連通），"
                  "未發布連結，請再試一次。/ Audience page self-test failed "
                  "through the tunnel; links were not published. "
                  "Please try again.", flush=True)
            return 1
        try:
            return engine.proc.wait()
        except KeyboardInterrupt:
            # Ctrl-C also reached the engine (same process group); give it
            # time to save results before packaging in the finally block.
            try:
                engine.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                engine.stop()
            return 0
    finally:
        if engine is not None:
            engine.stop()
        _stop_tunnel(tunnel)
        if published:
            package_latest_run()

if __name__ == "__main__":
    raise SystemExit(main())
