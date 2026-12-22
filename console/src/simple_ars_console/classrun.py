"""Running a class: the simple-ars engine as a child process, the link check, and the results when it stops."""

import contextlib
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Callable

import httpx

from . import winjob
from .tunnelcfg import TunnelConfigError, named_tunnel_info
from .settings import SECRET_KEYS, Settings, _atomic_write, env_value, log, mask
from .tunnelcodes import CODES as TUNNEL_CODES, FATAL as FATAL_TUNNEL_CODES

ATTEMPTS = 3
BUSY = ("starting", "checking", "running", "stopping")
PROGRESS_STAGES = ("tunnel_starting", "tunnel_address", "tunnel_testing")  # the core's PROGRESS_JSON stages
PINGGY_MODES = {"pinggy": "free", "pinggy-pro": "pro"}  # the console's tunnel name -> the core's --pinggy value
# Windows: the exit code of a program ended by a console event (its window closed, a log-off)
STATUS_CONTROL_C_EXIT = 0xC000013A
OFFLINE_HINT = "If this file is in Dropbox, Google Drive or iCloud, make it available offline and try again."


class ClassRunError(Exception):
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code = code
        self.extra = extra  # a reason and vars the page says in its own language


PORT_WAIT_S = 10.0  # how long a new try waits for the fixed port to be free again


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def port_free(port: int) -> bool:
    """Can the engine take this port on 127.0.0.1? Busy when anything answers there (also a program on 0.0.0.0
    or [::]), or when binding fails. Like the engine's server, a port only in TIME_WAIT counts as free (the flag
    is not set on Windows, where it would let two programs share a port)."""
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return False
    with socket.socket() as s:
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _json_of(r: httpx.Response) -> dict:
    try:
        data = r.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def link_gate(base: str, budget_s: float = 75, http=httpx.Client, interval_s: float = 2.0,
              cancel: threading.Event | None = None, via_connect: bool | None = None) -> str:
    """Check the public link the way a phone uses it: `GET /api/healthz` and `POST /api/echo` with a fresh
    nonce, again and again until both pass ("ok") or the budget ends ("no_post": GET answered but POST
    never did; "none": nothing answered).

    A plain-http link (Pinggy Free) that fails the normal way is tried again through a CONNECT tunnel via
    the https proxy (the core's connecthttp), for egress proxies that only allow CONNECT. `via_connect`
    defaults to on with the real httpx client and off with a stand-in one."""
    deadline = time.monotonic() + budget_s
    base = base.rstrip("/")
    seen_get = False
    real = http is httpx.Client if via_connect is None else via_connect
    proxy = _connect_proxy(base) if real else None
    with _gate_client(http, base, min(GATE_REQUEST_S, max(budget_s, 0.1))) as c:
        while True:
            get_ok = post_ok = False
            try:
                get_ok = _json_of(c.get(f"{base}/api/healthz")).get("ok") is True
            except httpx.HTTPError:
                pass
            if get_ok:
                seen_get = True
                nonce = secrets.token_urlsafe(16)
                try:
                    post_ok = _json_of(c.post(f"{base}/api/echo", json={"nonce": nonce})).get("nonce") == nonce
                except httpx.HTTPError:
                    pass
            if not (get_ok and post_ok) and proxy is not None:
                step = max(0.1, min(GATE_REQUEST_S, deadline - time.monotonic()))
                get_ok, post_ok = _gate_via_connect(base, proxy, step)
                seen_get = seen_get or get_ok
            if get_ok and post_ok:
                return "ok"
            if time.monotonic() + interval_s >= deadline or (cancel is not None and cancel.is_set()):
                return "no_post" if seen_get else "none"
            time.sleep(interval_s)


# The longest one request of the link check may wait: through an AI agent VM's egress proxy and Pinggy a request
# took about 12 s.
GATE_REQUEST_S = 20.0


def _gate_client(http, base: str, timeout: float):
    """The link check's client with the system's proxy settings. httpx refuses some NO_PROXY values when it makes
    the client (a bracketed IPv6 entry such as `[::1]` raises InvalidURL); then the proxy is picked by the core's
    own reading of them, which skips what it doesn't understand."""
    try:
        return http(timeout=timeout, follow_redirects=False)
    except httpx.InvalidURL:
        pass
    url = httpx.URL(base)
    env = os.environ
    no_proxy = env.get("no_proxy") or env.get("NO_PROXY") or ""
    proxy = (env.get("http_proxy") or env.get("HTTP_PROXY") if url.scheme == "http"
             else env.get("https_proxy") or env.get("HTTPS_PROXY")) or None
    try:
        from simple_ars.sshproxy import no_proxy_matches
        if proxy and no_proxy_matches(url.host, no_proxy):
            proxy = None
    except ImportError:
        pass
    return http(timeout=timeout, follow_redirects=False, trust_env=False, proxy=proxy and proxy.strip() or None)


def _connect_proxy(base: str) -> str | None:
    """The proxy for a CONNECT retry of a plain-http link, or None (https link, no proxy, NO_PROXY, or a
    core too old to have connecthttp)."""
    try:
        from simple_ars import connecthttp
    except ImportError:
        return None
    return connecthttp.proxy_for_url(base)


def _gate_via_connect(base: str, proxy: str, timeout: float) -> tuple[bool, bool]:
    """One GET /api/healthz + POST /api/echo through a CONNECT tunnel: (get passed, post passed)."""
    from simple_ars import connecthttp

    def body(got) -> dict:
        if got is None or got[0] != 200:
            return {}
        try:
            data = json.loads(got[1])
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    if body(connecthttp.check_get(f"{base}/api/healthz", proxy, timeout)).get("ok") is not True:
        return False, False
    nonce = secrets.token_urlsafe(16)
    got = connecthttp.check_post_json(f"{base}/api/echo", {"nonce": nonce}, proxy, timeout)
    return True, body(got).get("nonce") == nonce


def closed_by_window(returncode) -> bool:
    """Windows: the engine was ended by a console event (its window closed), not by a crash of its own."""
    return os.name == "nt" and returncode == STATUS_CONTROL_C_EXIT


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        return winjob.pid_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class _Adopted:
    """An engine started by an earlier console (found after a console crash): known only by its pid."""

    def __init__(self, pid: int):
        self.pid = pid
        self.returncode = None

    def poll(self):
        if self.returncode is None and not pid_alive(self.pid):
            self.returncode = -1
        return self.returncode

    def wait(self, timeout=None):
        end = None if timeout is None else time.monotonic() + timeout
        while self.poll() is None:
            if end is not None and time.monotonic() > end:
                raise subprocess.TimeoutExpired("engine", timeout)
            time.sleep(0.1)
        return self.returncode


class ClassRun:
    """One class at a time. All public methods are safe to call from any thread."""

    def __init__(self, data: Path, store, popen=subprocess.Popen, http=httpx.Client,
                 extra_path: Callable[[], list[Path]] = lambda: [], *, ready_timeout_s: float = 300,
                 gate_budget_s: float = 75, gate_interval_s: float = 2.0, stop_wait_s: float = 45,
                 report_timeout_s: float = 900):
        self.data = Path(data)
        self.store = store
        self.popen = popen
        self.http = http
        self.extra_path = extra_path
        self.ready_timeout_s = ready_timeout_s
        self.gate_budget_s = gate_budget_s
        self.gate_interval_s = gate_interval_s
        self.stop_wait_s = stop_wait_s
        self.report_timeout_s = report_timeout_s
        self.echo = None  # a text stream (the console's window) that also gets the engine's lines, as printed
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._proc = None
        self._worker: threading.Thread | None = None
        self._jobs: dict[int, winjob.Job] = {}  # Windows: each engine's kill-on-close job, by pid
        self._live = False  # the engine passed its first start (later exits are a class that died)
        self._env: dict[str, str] = {}
        self._path_dirs: list[str] = []
        self._st = self._idle()
        # The public address of the last class that got one, and a count raised each time it really changes (also
        # within a class): agents publish the link again when the count moves.
        self._last_url: str | None = None
        self.url_generation = 0

    # ---- status -------------------------------------------------------------------------------------

    @staticmethod
    def _idle() -> dict:
        return {"state": "idle", "set": None, "attempt": 0, "presenter_url": None, "presenter_remote_url": None,
                "presenter_remote_qr_url": None, "audience_url": None, "ai": None, "tunnel": None, "progress": None,
                "started_at": None, "public_url": None, "tunnel_status": None,
                "error": None, "gate": None,
                "results": {"run_dir": None, "report": None, "zip": None, "report_error": None}}

    def status(self) -> dict:
        with self._lock:
            return {**self._st, "results": dict(self._st["results"])}

    def _set(self, **kw) -> None:
        with self._lock:
            self._st.update(kw)

    def _links(self, info: dict | None) -> None:
        info = info or {}
        self._set(presenter_url=info.get("presenter_url"), presenter_remote_url=info.get("presenter_remote_url"),
                  presenter_remote_qr_url=info.get("presenter_remote_qr_url"), audience_url=info.get("audience_url"),
                  public_url=info.get("public_url"))
        url = info.get("public_url")
        with self._lock:
            if url and url != self._last_url:
                self._last_url = url
                self.url_generation += 1

    def _tunnel_status(self, code: str | None, message: str = "") -> None:
        """Keep the last tunnel status code (None once a new address passed its check)."""
        with self._lock:
            self._st["tunnel_status"] = {"code": code, "message": message} if code else None

    # ---- class.json ---------------------------------------------------------------------------------

    @property
    def _class_file(self) -> Path:
        return self.data / "class.json"

    def _save_class(self, **kw) -> None:
        _atomic_write(self._class_file, json.dumps(kw, ensure_ascii=False, indent=2) + "\n")

    def _load_class(self) -> dict | None:
        try:
            data = json.loads(self._class_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def _forget_class(self) -> None:
        self._class_file.unlink(missing_ok=True)

    def _class_record(self, proc, port: int, info: dict | None, report_pending: bool = False) -> None:
        st = self._st
        self._save_class(pid=proc.pid if proc else None, port=port, set=st["set"],
                         run_dir=(info or {}).get("run_dir") or st["results"]["run_dir"],
                         presenter_url=(info or {}).get("presenter_url"),
                         presenter_remote_url=(info or {}).get("presenter_remote_url"),
                         presenter_remote_qr_url=(info or {}).get("presenter_remote_qr_url"),
                         audience_url=(info or {}).get("audience_url"), public_url=(info or {}).get("public_url"),
                         ai=st["ai"], gate=st["gate"],
                         path_dirs=self._path_dirs, started_at=st["started_at"], report_pending=report_pending)

    # ---- start --------------------------------------------------------------------------------------

    def start(self, stem: str, ai_args: list[str], tunnel: Settings, ai_dirs: tuple[Path, ...] | list[Path] = ()) -> None:
        with self._lock:
            if self._st["state"] in BUSY:
                raise ClassRunError("class_running", "A class is already running. Stop it first.")
            if tunnel.tunnel == "public_url" and not tunnel.public_url:
                raise ClassRunError("no_public_url", "The settings choose a fixed public address but give none.")
            fixed_port: int | None = None
            if tunnel.tunnel == "named":
                if not tunnel.tunnel_config:
                    raise ClassRunError("no_tunnel_config", "The settings choose a Cloudflare named tunnel but "
                                                            "give no config file.")
                try:
                    info = named_tunnel_info(tunnel.tunnel_config)
                except Exception as e:
                    raise ClassRunError("tunnel_config_bad", str(e)) from e
                fixed_port = info.port
            elif tunnel.tunnel == "public_url":
                fixed_port = tunnel.public_port
            else:
                fixed_port = tunnel.engine_port  # the same port every class, so slides keep their address
            if not port_free(fixed_port):
                if tunnel.tunnel in ("quick", "none", *PINGGY_MODES):
                    raise ClassRunError("port_busy", f"Port {fixed_port} is in use by another program or by a class "
                                                     "from before. Choose another port in Settings > Presenter screen.",
                                        reason="engine", vars={"port": fixed_port})
                raise ClassRunError("port_busy", f"Port {fixed_port} is in use by another program. Close it, or "
                                                 "choose another port in the settings.")
            try:
                yaml, stem, _ = self.store._locate(stem)  # the id as spelled on disk
            except KeyError:
                raise ClassRunError("set_not_found", "There is no such question set.") from None
            try:
                yaml.read_bytes()
            except OSError as e:
                raise ClassRunError("set_unreadable", f"The question file {yaml.name} could not be read "
                                                      f"({e.strerror or e}). {OFFLINE_HINT}") from None
            check = self.store.check(stem)
            if not check.ok:
                raise ClassRunError("set_has_errors", "This question set has errors: " + "; ".join(check.errors))
            self.store.lock(stem)
            ai = ai_args[ai_args.index("--ai") + 1] if "--ai" in ai_args[:-1] else None
            self._st = {**self._idle(), "state": "starting", "set": stem, "ai": ai, "tunnel": tunnel.tunnel,
                        "started_at": datetime.now().astimezone().isoformat(timespec="seconds")}  # with its zone: a VM in UTC, a phone in +08:00
            self._cancel.clear()
            self._live = False
            self._path_dirs = [str(d) for d in [*ai_dirs, *self.extra_path(), self.data / "bin"]]
            self._env = self._make_env(self._path_dirs)
            if tunnel.tunnel == "named":
                tunnel_args = ["--cloudflare-tunnel-config", tunnel.tunnel_config]
            elif tunnel.tunnel == "public_url":
                tunnel_args = ["--public-url", tunnel.public_url]
            elif tunnel.tunnel == "none":
                tunnel_args = ["--no-tunnel"]
            elif tunnel.tunnel in PINGGY_MODES:  # the system ssh; never cloudflared
                tunnel_args = ["--pinggy", PINGGY_MODES[tunnel.tunnel]]
            else:
                tunnel_args = []
            base = [sys.executable, "-m", "simple_ars", str(yaml)]
            rest = ["--runs-dir", str(self.data / "runs"), "--no-browser", "--no-update-check",
                    *ai_args, *tunnel_args]
            gate = tunnel.tunnel != "none"
            self._worker = threading.Thread(target=self._attempts, args=(base, rest, gate, fixed_port), daemon=True)
            self._worker.start()
        shown = [Path(a).name if i and tunnel_args[i - 1] == "--cloudflare-tunnel-config" else a
                 for i, a in enumerate(tunnel_args)]
        log(self.data, f"class: starting set {stem} ({' '.join([*ai_args, *shown])})")

    def _make_env(self, path_dirs: list[str]) -> dict[str, str]:
        """The engine's environment. The presenter key and the Pinggy token go here, never as flags: a real
        environment variable set when the console started wins over <data>/.env (decision C20)."""
        env = dict(os.environ)
        for key in SECRET_KEYS:
            value = env_value(self.data, key)
            env.pop(key, None)
            if value:
                env[key] = value
        env["PATH"] = os.pathsep.join([*path_dirs, env.get("PATH", "")])
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def _attempts(self, base: list[str], rest: list[str], gate: bool, fixed_port: int | None = None) -> None:
        why = ""
        for attempt in range(1, ATTEMPTS + 1):
            with self._lock:
                if self._cancel.is_set():
                    return
                self._st.update(attempt=attempt, state="starting", gate=None, error=None, progress=None)
            why = self._one_attempt(base, rest, gate, fixed_port)
            if not why:
                return
            log(self.data, f"class: attempt {attempt} failed: {why}")
            with self._lock:
                code = (self._st["tunnel_status"] or {}).get("code")
            if code in FATAL_TUNNEL_CODES:  # trying again can't help (no token, no ssh, no cloudflared)
                why = f"{why}: {code}"
                break
        with self._lock:
            if self._cancel.is_set():
                return
            self._st.update(state="error", error=why)
            self._links(None)
            self.store.unlock(self._st["set"])
            self._proc = None
        self._forget_class()

    def _one_attempt(self, base: list[str], rest: list[str], gate: bool, fixed_port: int | None = None) -> str:
        """Start one engine and wait until it is ready and its link passed. "" on success, else why not."""
        port = fixed_port if fixed_port is not None else free_port()
        if fixed_port is not None:
            # a try after a failed one: the engine before may still be letting go of the port
            deadline = time.monotonic() + PORT_WAIT_S
            while not port_free(port) and time.monotonic() < deadline and not self._cancel.is_set():
                time.sleep(0.2)
        cmd = [*base, "--port", str(port), *rest]
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        ready = threading.Event()
        holder: dict = {}
        with self._lock:
            if self._cancel.is_set():
                return "stopped"
            proc = self.popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=self._env, cwd=str(self.data), text=True, encoding="utf-8", errors="replace",
                              bufsize=1, **kw)
            self._proc = proc
            job = winjob.Job.for_process(proc.pid)
            if job is not None:
                self._jobs[proc.pid] = job
            self._class_record(proc, port, None)
        reader = threading.Thread(target=self._read, args=(proc, ready, holder), daemon=True)
        reader.start()

        end = time.monotonic() + self.ready_timeout_s
        while not ready.wait(0.1):
            if self._cancel.is_set():
                return "stopped"
            if proc.poll() is not None:
                reader.join(timeout=2)  # its last lines (a TUNNEL_JSON code) are read before the attempt is judged
                self._end_group(proc)
                return f"simple-ars stopped before it was ready (exit code {proc.returncode})"
            if time.monotonic() > end:
                self._halt(proc, 5)
                return f"simple-ars was not ready after {self.ready_timeout_s:g} s"
        info = holder["info"]
        with self._lock:
            self._st["results"]["run_dir"] = info.get("run_dir")
            self._class_record(proc, port, None)
        if gate:
            self._set(state="checking")
            result = link_gate(info.get("public_url") or "", self.gate_budget_s, self.http, self.gate_interval_s,
                               self._cancel)
            self._set(gate=result)
            if self._cancel.is_set():
                return "stopped"
            if result != "ok":
                self._tunnel_status(f"gate_failed_{result}")
                self._halt(proc, 10)
                return f"the public link did not pass the check ({result})"
        with self._lock:
            if self._cancel.is_set():
                return "stopped"
            died = proc.poll() is not None  # died after its link passed: not a running class
            if not died:
                self._st["state"] = "running"
                self._st["tunnel_status"] = None
                self._links(info)
                self._live = True
                self._class_record(proc, port, info)
        if died:
            self._end_group(proc)
            return f"simple-ars stopped before the class began (exit code {proc.returncode})"
        log(self.data, f"class: running on port {port}")
        return ""

    def _echo(self, line: str) -> None:
        """Show an engine line in the console's window, as the engine would print it in its own terminal."""
        stream = self.echo
        if stream is None:
            return
        text = "[simple-ars] " + line.rstrip("\r\n") + "\n"
        try:
            stream.write(text)
        except UnicodeEncodeError:  # a Windows window without UTF-8: keep what it can show
            enc = getattr(stream, "encoding", None) or "ascii"
            with contextlib.suppress(Exception):
                stream.write(text.encode(enc, "replace").decode(enc))
        except Exception:
            return  # never stop draining the engine because the window went away
        with contextlib.suppress(Exception):
            stream.flush()

    def _read(self, proc, ready: threading.Event, holder: dict) -> None:
        """Drain the engine's output into the run log (masked) and pick up its READY_JSON lines."""
        name = f"console-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{proc.pid}.log"
        try:
            out = open(self.data / "runs" / name, "a", encoding="utf-8")
        except OSError:
            out = None
        try:
            for line in proc.stdout:
                if out is not None:
                    try:
                        out.write(mask(line))
                        out.flush()
                    except OSError:
                        pass  # keep draining: a full pipe would freeze the engine
                if line.startswith("PROGRESS_JSON "):
                    self._progress(proc, line[len("PROGRESS_JSON "):])
                    continue
                if line.startswith("TUNNEL_JSON "):
                    self._tunnel_line(proc, line[len("TUNNEL_JSON "):])
                    self._echo(line)
                    continue
                if not line.startswith("READY_JSON "):
                    self._echo(line)
                    continue
                try:
                    info = json.loads(line[len("READY_JSON "):])
                except ValueError:
                    continue
                if not isinstance(info, dict):
                    continue
                if not info.get("changed"):
                    holder["info"] = info
                    ready.set()
                else:
                    threading.Thread(target=self._address_changed, args=(proc, info), daemon=True).start()
        finally:
            if out is not None:
                try:
                    out.close()
                except OSError:
                    pass
        proc.wait()
        self._exited(proc)

    def _progress(self, proc, text: str) -> None:
        """The engine's start progress (core 1.10.0 and later; older cores print none): keep the last stage for the
        page. Unknown stages and bad lines are ignored."""
        try:
            info = json.loads(text)
        except ValueError:
            return
        if not isinstance(info, dict) or info.get("stage") not in PROGRESS_STAGES:
            return
        attempt, attempts = info.get("attempt"), info.get("attempts")
        if not (isinstance(attempt, int) and isinstance(attempts, int)):
            return
        with self._lock:
            if proc is self._proc and self._st["state"] == "starting":
                self._st["progress"] = {"stage": info["stage"], "attempt": attempt, "attempts": attempts}

    def _tunnel_line(self, proc, text: str) -> None:
        """The engine's tunnel status (core 2.2.0 and later): keep the last known code. Unknown codes and bad lines
        are ignored."""
        try:
            info = json.loads(text)
        except ValueError:
            return
        if not isinstance(info, dict) or info.get("code") not in (*TUNNEL_CODES, "ok"):
            return
        with self._lock:
            if proc is not self._proc:
                return
            if info["code"] == "ok":  # the tunnel works again: the problem shown before is over
                self._st["tunnel_status"] = None
                log(self.data, "class: tunnel works again")
                return
            message = info.get("message") if isinstance(info.get("message"), str) else ""
            self._st["tunnel_status"] = {"code": info["code"], "message": message}
        log(self.data, f"class: tunnel status {info['code']}")

    def _address_changed(self, proc, info: dict) -> None:
        """A Quick Tunnel came back with a new address: check the new link once before showing it."""
        with self._lock:
            if proc is not self._proc or self._st["state"] != "running":
                return
            self._st.update(state="checking", gate=None, presenter_remote_url=None, presenter_remote_qr_url=None,
                            audience_url=None)
        result = link_gate(info.get("public_url") or "", self.gate_budget_s, self.http, self.gate_interval_s,
                               self._cancel)
        with self._lock:
            if proc is not self._proc or self._st["state"] != "checking":
                return
            self._st.update(state="running", gate=result,
                            error=None if result == "ok" else f"the new public link did not pass the check ({result})")
            self._st["tunnel_status"] = None if result == "ok" else {"code": f"gate_failed_{result}", "message": ""}
            if result == "ok":
                self._links(info)
                self._class_record(proc, info.get("port"), info)
        log(self.data, f"class: public address changed, link check {result}")

    def _end_group(self, proc) -> None:
        """The engine has ended: end whatever it started and left behind (cloudflared). Safe to repeat."""
        if os.name != "nt":
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass  # the group is already gone
        with self._lock:
            job = self._jobs.pop(proc.pid, None)
        if job is not None:
            job.close(kill=True)

    def _exited(self, proc) -> None:
        self._end_group(proc)
        with self._lock:
            if proc is not self._proc or not self._live or self._st["state"] not in ("running", "checking"):
                return
            self._st.update(state="error", error=f"simple-ars stopped by itself (exit code {proc.returncode})")
            self._links(None)
            self.store.unlock(self._st["set"])
            self._proc = None
            self._live = False
        if not closed_by_window(proc.returncode):
            self._forget_class()
        # else the window was closed: this console is ended with it in a moment, as Windows ends the launcher
        # (uv, the venv's python.exe) and its job with it, so it can't stop the class cleanly. The class record
        # stays, and the next start says where the answers are.
        log(self.data, f"class: simple-ars stopped by itself (exit code {proc.returncode})")

    # ---- stop ---------------------------------------------------------------------------------------

    def _halt(self, proc, wait_s: float) -> None:
        """Ask the engine to stop the way Ctrl-C does (it saves the results), then kill it if it won't."""
        if proc.poll() is not None:
            return
        try:
            if os.name == "nt":
                os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
            else:
                os.kill(proc.pid, signal.SIGINT)
        except OSError:
            pass
        try:
            proc.wait(timeout=wait_s)
            return
        except subprocess.TimeoutExpired:
            pass
        log(self.data, f"class: simple-ars did not stop in {wait_s:g} s; killing it")
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass

    def stop(self) -> None:
        """Stop the class cleanly, then make the report and the results zip. Blocks until done."""
        self._stop(report=True)

    def shutdown(self) -> None:
        """The console is closing: stop the class cleanly, and leave the report for the next start."""
        self._stop(report=False)

    def _stop(self, report: bool) -> None:
        with self._lock:
            if self._st["state"] not in BUSY or self._st["state"] == "stopping":
                return
            self._st["state"] = "stopping"
            self._links(None)
            self._cancel.set()
            proc, worker = self._proc, self._worker
        log(self.data, "class: stopping")
        if proc is not None:
            self._halt(proc, self.stop_wait_s)
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=30)
        with self._lock:
            self._proc = None
            self._live = False
            run_dir = self._st["results"]["run_dir"]
            stem, ai = self._st["set"], self._st["ai"]
        has_results = bool(run_dir) and (Path(run_dir) / "sessions.csv").is_file()
        if has_results and report:
            results = self._report_and_zip(Path(run_dir), ai, self._env)
            self._forget_class()
        elif has_results:
            self._save_class(pid=None, port=None, set=stem, run_dir=run_dir, presenter_url=None, ai=ai,
                             path_dirs=self._path_dirs, started_at=self._st["started_at"], report_pending=True)
            results = {"run_dir": run_dir, "report": None, "zip": None, "report_error": None}
        else:
            self._forget_class()
            results = {"run_dir": run_dir, "report": None, "zip": None, "report_error": None}
        with self._lock:
            self._st.update(state="finished", results=results)
            self.store.unlock(stem)
        log(self.data, "class: finished")

    # ---- results ------------------------------------------------------------------------------------

    def _report_and_zip(self, run_dir: Path, ai: str | None, env: dict[str, str]) -> dict:
        """The core's report tool first (it also finishes a run that did not stop, writing its CSV files),
        then the results zip of the CSV files."""
        results = {"run_dir": str(run_dir), "report": None, "zip": None, "report_error": None}
        ai_args = ["--no-ai"] if ai == "none" else ["--ai", ai] if ai else []
        cmd = [sys.executable, "-m", "simple_ars.report", str(run_dir), *ai_args]
        try:
            proc = self.popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=env or self._make_env([]), cwd=str(self.data), text=True, encoding="utf-8",
                              errors="replace")
            try:
                out, _ = proc.communicate(timeout=self.report_timeout_s)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, _ = proc.communicate()
                out += f"\nthe report took longer than {self.report_timeout_s:g} s"
        except OSError as e:
            out = str(e)
            proc = None
        lines = [x.strip() for x in (out or "").splitlines() if x.strip()]
        made = [x[len("Report: "):] for x in lines if x.startswith("Report: ")]
        if made and Path(made[-1]).exists():
            results["report"] = made[-1]
        else:
            code = f" (exit code {proc.returncode})" if proc is not None else ""
            results["report_error"] = mask(lines[-1] if lines else "no output") + code
        zpath = run_dir / f"results_{run_dir.name}.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for csv in sorted(run_dir.glob("*.csv")):
                z.write(csv, csv.name)
        results["zip"] = str(zpath)
        log(self.data, f"class: report {'made' if results['report'] else 'failed: ' + results['report_error']}")
        return results

    def make_run_report(self, run_dir: Path, ai: str | None, path_dirs: list[str] | None = None) -> dict:
        """Make the report and the results zip of any run folder (a class from before, or one that did not
        stop). Blocks until done; the caller makes sure only one report is made at a time."""
        return self._report_and_zip(Path(run_dir), ai, self._make_env(list(path_dirs or [])))

    # ---- after a console restart ---------------------------------------------------------------------

    def _healthy(self, port) -> bool:
        if not isinstance(port, int):
            return False
        try:
            with self.http(timeout=3) as c:
                return _json_of(c.get(f"http://127.0.0.1:{port}/api/healthz")).get("ok") is True
        except httpx.HTTPError:
            return False

    def recover(self) -> dict | None:
        """At console start: is there a class from before? {"kind": "live", ...} for an engine still running
        (offer reconnect or stop), {"kind": "report_pending", ...} for results without a report, {"kind": "lost", ...}
        once for a class whose engine ended without writing its results (its run folder still holds the votes),
        else None."""
        saved = self._load_class()
        if saved is None:
            return None
        pid, run_dir = saved.get("pid"), saved.get("run_dir")
        if isinstance(pid, int) and pid_alive(pid) and self._healthy(saved.get("port")):
            return {"kind": "live", "set": saved.get("set"), "run_dir": run_dir, "started_at": saved.get("started_at")}
        if run_dir and (Path(run_dir) / "sessions.csv").is_file():
            if not saved.get("report_pending"):
                self._save_class(**{**saved, "pid": None, "report_pending": True})
            return {"kind": "report_pending", "set": saved.get("set"), "run_dir": run_dir}
        self._forget_class()
        if run_dir and Path(run_dir).is_dir():  # the engine was killed hard: no report, but say where the votes are
            return {"kind": "lost", "set": saved.get("set"), "run_dir": run_dir}
        return None

    def reconnect(self) -> None:
        """Take over the engine that recover() found running."""
        offer = self.recover()
        saved = self._load_class()
        if not saved or not offer or offer["kind"] != "live":
            raise ClassRunError("nothing_to_reconnect", "No class from before is still running.")
        with self._lock:
            if self._st["state"] in BUSY:
                raise ClassRunError("class_running", "A class is already running. Stop it first.")
            proc = _Adopted(saved["pid"])
            self._proc, self._worker, self._live = proc, None, True
            self._cancel.clear()
            self._path_dirs = list(saved.get("path_dirs") or [])
            self._env = self._make_env(self._path_dirs)
            self._st = {**self._idle(), "state": "running", "set": saved.get("set"), "ai": saved.get("ai"),
                        "started_at": saved.get("started_at"), "gate": saved.get("gate"), "attempt": 1}
            self._st["results"]["run_dir"] = saved.get("run_dir")
            self._links(saved)
            if saved.get("set"):
                self.store.lock(saved["set"])
        threading.Thread(target=self._watch, args=(proc,), daemon=True).start()
        log(self.data, f"class: reconnected to simple-ars (pid {proc.pid})")

    def _watch(self, proc: _Adopted) -> None:
        while proc.poll() is None:
            time.sleep(1.0)
        self._exited(proc)

    def make_pending_report(self) -> dict:
        """Make the report (and zip) a closed console left for later; the results also show in status()."""
        saved = self._load_class()
        if not saved or not saved.get("report_pending") or not saved.get("run_dir"):
            raise ClassRunError("no_pending_report", "There is no report waiting to be made.")
        results = self._report_and_zip(Path(saved["run_dir"]), saved.get("ai"),
                                       self._make_env(list(saved.get("path_dirs") or [])))
        self._forget_class()
        with self._lock:
            if self._st["state"] not in BUSY:
                self._st = {**self._idle(), "state": "finished", "set": saved.get("set"), "ai": saved.get("ai"),
                            "results": results}
        return results

    def forget_pending_for(self, run_dir: Path) -> bool:
        """A report was made for run_dir some other way: if it is the class waiting for its report, stop offering it."""
        saved = self._load_class()
        if saved and saved.get("report_pending") and saved.get("run_dir") \
                and Path(saved["run_dir"]).resolve() == Path(run_dir).resolve():
            self._forget_class()
            return True
        return False

    def discard_pending(self) -> None:
        """The teacher doesn't want the report: forget it (the results stay in the run folder)."""
        saved = self._load_class()
        if saved and saved.get("report_pending"):
            self._forget_class()
