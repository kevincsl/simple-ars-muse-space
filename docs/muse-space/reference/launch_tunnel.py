#!/usr/bin/env python3
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
"""Launch original simple-ars behind a tunnel (Muse VM edition).

Tunnel choice (ARS_TUNNEL env, default auto): a configured Cloudflare
named tunnel (~/.cloudflared/simple-ars.yml, see cf_tunnel.py) wins in
auto mode — fixed HTTPS address, no per-session permission cards, no
60-minute cap. Otherwise Pinggy (Pro token if present, else free TCP).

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

Tunnel link gate (simple-ars 1.5.1+ fixed contract, decisions Q45;
see simple-ars docs/for-ai-agents.md):
The link gate is Muse's code (reference/launch_tunnel.py), not part of
simple-ars. It only calls two endpoints that simple-ars provides, GET
/api/healthz and POST /api/echo, as described in simple-ars docs/for-ai-
agents.md. simple-ars runs its own startup check too: with --public-url
it only shows a warning on the presenter screen and never blocks. The
link gate is what decides whether the space publishes links.
Before the presenter/audience links are published (printed for
tunnel_session.py to relay to the space), the public tunnel base URL must
pass both halves of the engine's self-test contract through the tunnel:
GET /api/healthz -> 200 {"ok": true, "version": ...} (proves the address
reaches a running simple-ars) AND POST /api/echo with a fresh random
nonce -> 200 {"nonce": <same>} (proves POST bodies — votes — pass through
unchanged; some proxies pass GET but block/rewrite POST). No audience-page
scraping: page wording/markup may change any release. Failures retry a
few times (engine/tunnel warmup), then the whole tunnel+engine is
rebuilt, up to LINK_GATE_MAX_TUNNELS attempts within
LINK_GATE_BUDGET_S.
Diagnosis modes: "ok" (both pass), "no_post" (healthz ok, echo fails —
votes may not get through), "none" (no usable answer). Older engines
(<=1.5.0) 404 on /api/healthz; then fall back to GET /healthz plain "ok"
(GET-only proof, POST unverified — recorded as fallback in the summary).
If every attempt fails, no links are printed at all and the launcher
exits with an error, so the space shows an error instead of dead links.
Link-bearing engine lines (Presenter/Audience/Code) are buffered until
the link gate passes, so a failed attempt's stale links (and presenter
key) never reach the log. Every attempt is logged (host only, never the
join code or presenter key) and summarised in a LINK_GATE_JSON line for
tunnel_session.py. Note the engine with --public-url also background-
checks and warns on the presenter screen ("Public URL may not pass
votes"); that is warning-only — this launcher still gates the links.
Note: rebuilding restarts the engine, which creates a fresh runs/<ts>/
folder per attempt; only the final, published attempt's folder is the
session's results (stop/report packaging already picks the newest).

Update check: DISABLED in Muse (Samson, 2026-12-15). The engine's
start-up check fetches raw.githubusercontent.com, and in Muse that
raises a permission card offering only task-scoped Allow/Deny — no
"always allow" — so it re-asked on every class start and stalled it.
The launcher sets SIMPLE_ARS_NO_UPDATE_CHECK=1; there is no update
notice in the space. Teachers update when told (build-procedure
"Updating simple-ars in Muse").

Usage:
  launch_tunnel.py --check [questions.yaml]   # verify only, opens nothing
  launch_tunnel.py [questions.yaml]           # tunnel + engine, Ctrl-C stops
On stop, the newest runs/<timestamp>/ folder is zipped into exports/.
"""
import json, os, re, secrets, shutil, socket, subprocess, sys, threading, time, urllib.error, urllib.request, zipfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
ENGINE_PORT = int(os.environ.get("ENGINE_PORT", "8000"))
BRIDGE_PORT = int(os.environ.get("BRIDGE_PORT", os.environ.get("MUSE_AI_BRIDGE_PORT", "8200")))
DEFAULT_YAML = ROOT / "questions" / "sample.yaml"

# --- tunnel link gate tuning (bounded added startup time) ---
LINK_GATE_MAX_TUNNELS = 3        # total tunnel+engine builds, first included
LINK_GATE_FETCH_TRIES = 3        # checks per tunnel before rebuilding it
LINK_GATE_FETCH_TIMEOUT = 15.0   # seconds per check (healthz + echo);
                                 # POSTs through egress proxy + Pinggy
                                 # are slow/flaky (observed 0.3->6s+)
LINK_GATE_BUDGET_S = 90.0        # overall link gate/rebuild budget
ENGINE_PARALLEL_DELAY_S = 8.0   # delayed-parallel engine start (see main)
# Hold back every key-bearing line until the link gate passes —
# including 1.7.0's Presenter Remote QR line (key in the URL).
LINK_LINE = re.compile(r"^(Presenter:|Presenter Remote:|Presenter Remote QR:|Audience:|Code:|READY_JSON )")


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
    # Update check OFF (see module docstring): its
    # raw.githubusercontent.com fetch raises a task-scoped-only
    # permission card on every class start in Muse.
    env["SIMPLE_ARS_NO_UPDATE_CHECK"] = "1"
    return env

def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0

def engine_cmd(yaml_path: Path, public_url: str | None) -> list[str]:
    # No --no-update-check: the start-up version check stays on.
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
    print(f"tunnel mode: {tunnel_mode()} (ARS_TUNNEL=auto|cloudflare|pinggy)")
    try:
        from cf_tunnel import cloudflare_diagnosis
        print(f"cloudflare named tunnel: {cloudflare_diagnosis()}")
    except Exception as e:
        print(f"cloudflare named tunnel: unavailable ({e})")
    print("engine command would be:")
    print("  " + " ".join(engine_cmd(yaml_path, "https://<pinggy-url>")))
    print("update check: OFF (SIMPLE_ARS_NO_UPDATE_CHECK=1; its "
          "raw.githubusercontent.com fetch would raise a permission "
          "card on every class start in Muse)")
    print(f"link gate: GET /api/healthz + POST /api/echo through the public "
          f"tunnel URL before links are published (up to "
          f"{LINK_GATE_MAX_TUNNELS} tunnel attempts, {LINK_GATE_BUDGET_S:.0f}s budget)")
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

def tunnel_mode() -> str:
    mode = os.environ.get("ARS_TUNNEL", "auto").lower()
    if mode in ("cloudflare", "pinggy"):
        return mode
    try:
        from cf_tunnel import cloudflare_config
        return "cloudflare" if cloudflare_config() else "pinggy"
    except Exception:
        return "pinggy"


def start_tunnel(env: dict):
    """(tunnel handle, public URL) via the selected tunnel provider."""
    if tunnel_mode() == "cloudflare":
        from cf_tunnel import start_cloudflare
        try:
            return start_cloudflare(env)
        except Exception as e:
            raise TunnelError(f"Cloudflare tunnel failed to start: {e}")
    return start_pinggy(env)


# --- tunnel link gate (healthz + echo contract) ---------------------------

def _opener_for(url: str) -> urllib.request.OpenerDirector:
    """Opener for fetching a public tunnel URL from this VM.

    External fetches must go through the egress proxy named in the
    http_proxy/https_proxy env vars (direct egress is blocked); without it
    the link gate would fail even on a healthy tunnel. The handler is built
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


def _fetch(opener, url: str, timeout: float,
           data: bytes | None = None) -> tuple[int, bytes, str]:
    headers = {"User-Agent": "muse-link-gate/2",
               "Accept": "application/json,*/*"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if data is not None else "GET")
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.read(65536), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, e.read(65536) or b"", e.geturl() or url


def _json_body(body: bytes) -> dict:
    try:
        parsed = json.loads(body.decode("utf-8", "replace"))
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def verify_tunnel(base_url: str, timeout: float = LINK_GATE_FETCH_TIMEOUT) -> dict:
    """One link gate check of the public tunnel base URL (Q45 contract).

    Passes ("ok") only when GET /api/healthz returns 200 {"ok": true}
    AND POST /api/echo returns the fresh random nonce unchanged.
    "no_post": healthz passed but echo failed (votes may not pass).
    "none": no usable answer. Older engines (<=1.5.0) 404 on
    /api/healthz: fall back to GET /healthz plain "ok" — a pass, but
    GET-only, recorded with fallback=True / post_verified=False.
    The result records host only — never the join code or presenter key.
    """
    started = time.monotonic()
    base = base_url.rstrip("/")
    result = {"host": urlparse(base).netloc, "mode": "none",
              "healthz_status": None, "version": None,
              "echo_status": None, "echo_ok": False,
              "fallback": False, "post_verified": False,
              "ok": False, "error": None}
    def remaining() -> float:
        return max(0.5, timeout - (time.monotonic() - started))
    try:
        opener = _opener_for(base)
        status, body, _ = _fetch(opener, base + "/api/healthz", remaining())
        result["healthz_status"] = status
        payload = _json_body(body)
        if status == 404:
            # Older engine: plain-text /healthz is the only proof (GET).
            result["fallback"] = True
            f_status, f_body, _ = _fetch(opener, base + "/healthz", remaining())
            result["healthz_status"] = f_status
            if f_status == 200 and f_body.strip() == b"ok":
                result.update(mode="ok", ok=True)
            else:
                result["error"] = f"fallback /healthz status={f_status}"
        elif status == 200 and payload.get("ok") is True:
            version = payload.get("version")
            result["version"] = version if isinstance(version, str) else None
            nonce = secrets.token_hex(8)  # fresh per attempt, 16 hex chars
            e_status, e_body, _ = _fetch(
                opener, base + "/api/echo", remaining(),
                data=json.dumps({"nonce": nonce}).encode())
            result["echo_status"] = e_status
            result["echo_ok"] = bool(
                e_status == 200 and _json_body(e_body).get("nonce") == nonce)
            if result["echo_ok"]:
                result.update(mode="ok", ok=True, post_verified=True)
            else:
                result["mode"] = "no_post"
                result["error"] = f"echo status={e_status} nonce_match=no"
        else:
            result["error"] = f"healthz status={status} ok!=true"
    except Exception as e:
        result["error"] = _scrub(f"{type(e).__name__}: {e}")
        if result["version"] is not None:
            # Healthz proved reachability; the echo leg failed/timed out.
            result["mode"] = "no_post"
    result["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    return result


def link_gate_fetch(base_url: str, tunnel_attempt: int, deadline: float,
                    attempts: list) -> bool:
    """Check-verify with bounded retries/backoff for warmup. Appends one
    record per check to `attempts` and logs each to the session log."""
    for fetch_try in range(1, LINK_GATE_FETCH_TRIES + 1):
        remaining = deadline - time.time()
        if remaining <= 0:
            print("Link gate: budget exhausted before check", flush=True)
            return False
        r = verify_tunnel(base_url, timeout=min(LINK_GATE_FETCH_TIMEOUT, remaining))
        r = {"tunnel_attempt": tunnel_attempt, "fetch_try": fetch_try, **r}
        attempts.append(r)
        print(f"Link gate: tunnel_attempt={tunnel_attempt} fetch_try={fetch_try} "
              f"host={r['host']} mode={r['mode']} "
              f"healthz_status={r['healthz_status']} version={r['version']} "
              f"echo_status={r['echo_status']} "
              f"echo={'ok' if r['echo_ok'] else 'no'} "
              f"fallback={'yes' if r['fallback'] else 'no'} "
              f"post_verified={'yes' if r['post_verified'] else 'no'} "
              f"elapsed_ms={r['elapsed_ms']} ok={'yes' if r['ok'] else 'no'}"
              + (f" error={r['error']}" if r["error"] else ""), flush=True)
        if r["ok"]:
            return True
        if fetch_try < LINK_GATE_FETCH_TRIES:
            time.sleep(min(2 ** (fetch_try - 1), max(0.0, deadline - time.time())))
    return False


def _link_gate_summary(attempts: list, tunnel_attempts: int, ok: bool) -> dict:
    last = attempts[-1] if attempts else {}
    # Overall mode: a pass wins; else no_post if any attempt proved GET
    # but not POST (the actionable diagnosis), else none.
    if ok:
        mode = "ok"
    elif any(a.get("mode") == "no_post" for a in attempts):
        mode = "no_post"
    else:
        mode = "none"
    return {"ok": ok, "mode": mode, "version": last.get("version"),
            "post_verified": bool(last.get("post_verified")),
            "fallback": bool(last.get("fallback")),
            "attempts": attempts, "tunnel_attempts": tunnel_attempts,
            "last_status": last.get("healthz_status"),
            "host": last.get("host"), "checked_at": time.time()}


# --- engine process with link-line buffering ------------------------------

class EngineRun:
    """Engine subprocess whose link-bearing stdout lines are held back
    until publish() (link gate passed). Other lines stream live so AI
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
    """Wait for the engine's local /api/healthz (never through the
    tunnel; plain /healthz fallback for older engines). An engine that
    exits or never answers locally is not a tunnel fault."""
    opener = _opener_for(f"http://127.0.0.1:{ENGINE_PORT}/api/healthz")
    deadline = time.time() + timeout
    while time.time() < deadline:
        if engine.proc.poll() is not None:
            raise EngineStartError(
                f"engine exited with code {engine.proc.returncode} before "
                f"answering on 127.0.0.1:{ENGINE_PORT}")
        try:
            status, body, _ = _fetch(
                opener, f"http://127.0.0.1:{ENGINE_PORT}/api/healthz", 2)
            if status == 200 and _json_body(body).get("ok") is True:
                return
            if status == 404:  # older engine
                status, body, _ = _fetch(
                    opener, f"http://127.0.0.1:{ENGINE_PORT}/healthz", 2)
                if status == 200 and body.strip() == b"ok":
                    return
        except Exception:
            pass
        time.sleep(0.5)
    raise EngineStartError(
        f"engine did not answer /api/healthz on 127.0.0.1:{ENGINE_PORT} "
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
        for f in sorted(latest.rglob("*")):
            if f.is_file() and f.name != ".ars-reported":
                z.write(f, f"{latest.name}/{f.relative_to(latest).as_posix()}")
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
    deadline = time.time() + LINK_GATE_BUDGET_S
    tunnel = None
    engine = None
    published = False
    try:
        for tunnel_attempt in range(1, LINK_GATE_MAX_TUNNELS + 1):
            if tunnel_attempt > 1 and deadline - time.time() < 8:
                print("Link gate: budget exhausted, not rebuilding tunnel",
                      flush=True)
                break
            # Cloudflare hostname is known before the tunnel registers,
            # so start the engine first and let it boot while cloudflared
            # registers (the slow part through the egress proxy). Pinggy
            # URLs are only known after the tunnel starts, so Pinggy
            # keeps the sequential order. Engine is reused across tunnel
            # rebuild attempts.
            # Delayed parallel: tunnel starts in a thread; engine
            # starts ENGINE_PARALLEL_DELAY_S later. The engine's own
            # --public-url self-test only checks for 30 s after engine
            # start, once; starting the engine at t=0 while tunnel
            # registration takes 10-30 s could leave a false
            # "Public URL not reachable" warning on the presenter
            # screen all class. The delay keeps most of the overlap
            # while leaving the self-test window comfortably open.
            _tunnel_box: dict = {}
            def _start_tunnel_thread():
                try:
                    _tunnel_box["result"] = start_tunnel(env)
                except Exception as e:  # TunnelError or unexpected
                    _tunnel_box["error"] = e
            _parallel = False
            if tunnel_mode() == "cloudflare":
                try:
                    from cf_tunnel import cloudflare_config
                    cfg = cloudflare_config()
                except Exception:
                    cfg = None
                if cfg:
                    import threading
                    _th = threading.Thread(target=_start_tunnel_thread,
                                           daemon=True)
                    _th.start()
                    _parallel = True
                    if engine is None:
                        time.sleep(ENGINE_PARALLEL_DELAY_S)
                        engine = EngineRun(
                            engine_cmd(yaml_path, f"https://{cfg[1]}"), env)
                    _th.join()
            try:
                if _parallel:
                    if "error" in _tunnel_box:
                        raise _tunnel_box["error"]
                    tunnel, url = _tunnel_box["result"]
                else:
                    tunnel, url = start_tunnel(env)
            except TunnelError as e:
                attempts.append({"tunnel_attempt": tunnel_attempt, "fetch_try": 0,
                                 "host": None, "mode": "none",
                                 "healthz_status": None, "version": None,
                                 "echo_status": None, "echo_ok": False,
                                 "fallback": False, "post_verified": False,
                                 "ok": False, "error": _scrub(str(e)),
                                 "elapsed_ms": 0})
                print(f"Link gate: tunnel_attempt={tunnel_attempt} "
                      f"tunnel failed: {e}", flush=True)
                continue
            note = ("Cloudflare named tunnel, fixed address"
                    if tunnel_mode() == "cloudflare"
                    else "free tier ~60 min, URL changes next run")
            print(f"Tunnel: {url}  (attempt {tunnel_attempt}/"
                  f"{LINK_GATE_MAX_TUNNELS}; {note})", flush=True)
            if engine is None:
                engine = EngineRun(engine_cmd(yaml_path, url), env)
            try:
                wait_engine_up(engine)
            except EngineStartError as e:
                print(f"Link gate: FAILED — {e}", flush=True)
                print("LINK_GATE_JSON " + json.dumps(
                    _link_gate_summary(attempts, tunnel_attempt, False)),
                    flush=True)
                return 1
            # Link gate the tunnel base URL itself (healthz+echo live at
            # the root; no join code needed or logged).
            if link_gate_fetch(url, tunnel_attempt, deadline, attempts):
                summary = _link_gate_summary(attempts, tunnel_attempt, True)
                engine.publish()  # links reach the log only now
                published = True
                # Record the tunnel actually in use for status.json:
                # tunnel_session copies this into the running status,
                # which wins over the relay's pre-session prediction.
                _mode = tunnel_mode()
                _token_file = (Path.home() / ".config" / "pinggy"
                               / "token")
                if (_mode == "pinggy" and _token_file.exists()
                        and _token_file.read_text().strip()):
                    _mode = "pinggy-pro"
                print("TUNNEL_JSON " + json.dumps({
                    "tunnel_mode": _mode,
                    "tunnel_hostname": urlparse(url).hostname
                    if _mode != "pinggy" else None}), flush=True)
                print("LINK_GATE_JSON " + json.dumps(summary), flush=True)
                print(f"Link gate: OK host={summary['host']} "
                      f"mode={summary['mode']} version={summary['version']} "
                      f"echo={'ok' if summary['post_verified'] else 'unverified'} "
                      f"tunnel_attempt={tunnel_attempt}", flush=True)
                break
            print(f"Link gate: attempt {tunnel_attempt} failed, "
                  f"{'rebuilding tunnel' if tunnel_attempt < LINK_GATE_MAX_TUNNELS else 'giving up'}",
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
            summary = _link_gate_summary(
                attempts, min(LINK_GATE_MAX_TUNNELS,
                              max((a["tunnel_attempt"] for a in attempts),
                                  default=0)), False)
            print("LINK_GATE_JSON " + json.dumps(summary), flush=True)
            print("Link gate: FAILED — 連結把關失敗"
                  f"（mode={summary['mode']}），未發布連結，請再試一次。/ "
                  "Tunnel link gate (healthz+echo) failed; links were not "
                  "published. Please try again.", flush=True)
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
