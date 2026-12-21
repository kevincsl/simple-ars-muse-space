#!/usr/bin/env python3
# Muse reference code for the simple-ars Muse version. Not part of simple-ars; maintained by Muse; runs only on the Muse VM.
"""ARS relay daemon: localhost control API between the Muse space and the
original simple-ars engine (tunnel edition).

The space (question creator UI) cannot spawn processes, open tunnels, or
wake agents. This daemon is the narrow bridge:

  Muse space --HTTP--> relay (127.0.0.1:8100) --request files--> hooks
                                                              |
                                              Muse worker (has proxy env)
                                                              v
                                    Pinggy tunnel + simple-ars engine (8000)

The daemon itself never opens the tunnel: under systemd it has no
egress-proxy credentials. It records requests as JSON files under
tunnel/; Muse hooks poll those files and wake a worker agent, which
does the privileged work and reports state back through this API.

Endpoints include GET /version (core engine version, cached),
POST /yaml/export / /yaml/import / /yaml/send converting
between a space question set and simple-ars YAML (PyYAML, a
simple-ars dependency — run this with the instance venv's python, as
ars-relay.service does), POST /bundle/export / /bundle/import /
/bundle/send for the upstream zip layout (root <stem>.yaml +
figures/<stem>/... + logos/...; plain YAML when a set has no
pictures/logo), and a content-addressed asset store under assets/
(POST /assets, GET /assets/<sha256>.<ext>, POST /assets/get) holding
question/option pictures and theme logos. Sets carry `math: bool`, `aiModeration: bool` (space default
false for school teachers; YAML `ai_moderation`, written explicitly;
legacy `nameCheck`/`name_check` imports are migrated),
question `image` / `optionImages` asset refs ("asset:<sha256>.<ext>"),
and theme `logo` asset refs. The relay deliberately has no QR
endpoint: audience QR/join code belong on the original presenter
first page, not in the Muse space.

Stdlib only otherwise. Run:  python3 relay.py
Env: RELAY_PORT (default 8100), RELAY_WORKDIR (default: parent of the
directory containing this file; canonical layout ~/workspace/ars-muse-space
with this file in relay/).

SECURITY: this API is unauthenticated. Bind loopback only and NEVER
tunnel port 8100 (or the AI bridge on 8200) to the public internet.
Only the simple-ars engine port (8000) is ever exposed. The relay does
not proxy presenter traffic; Cloudflare connects directly to the engine.
`GET /present` without a key shows only the key box, while presenter
QR/page pictures and `/api/presenter/*` require the key (403 without it)
and wrong-key pause returns 429 with `Retry-After: 60`.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

WORKDIR = Path(os.environ.get("RELAY_WORKDIR", Path(__file__).resolve().parent.parent))
RELAY_PORT = int(os.environ.get("RELAY_PORT", "8100"))
TUNNEL_DIR = WORKDIR / "tunnel"
ASSETS_DIR = WORKDIR / "assets"

# Pictures (question/option images) are PNG/JPEG up to 20 MB; a theme
# logo may also be WebP/SVG but at most 1 MB (simple-ars limits).
PICTURE_EXTS = (".png", ".jpg", ".jpeg")
LOGO_EXTS = PICTURE_EXTS + (".webp", ".svg")
PICTURE_MAX_BYTES = 20 * 1024 * 1024
LOGO_MAX_BYTES = 1024 * 1024
_EXT_MIME = {".png": "image/png", ".jpg": "image/jpeg",
             ".jpeg": "image/jpeg", ".webp": "image/webp",
             ".svg": "image/svg+xml"}
_MIME_EXT = {"image/png": ".png", "image/jpeg": ".jpg",
             "image/webp": ".webp", "image/svg+xml": ".svg"}
_ASSET_REF_RE = re.compile(r"asset:([0-9a-f]{64})(\.[a-z0-9]+)")
_MAX_BODY_BYTES = 300 * 1024 * 1024  # bundle zips carry pictures


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


_ENGINE_VERSION = None  # cached once known; "unknown" is not cached


def engine_version() -> str:
    """Installed simple-ars version for GET /version (space header).

    Sourced from the venv package metadata (the relay runs with the
    venv python; this equals `venv/bin/simple-ars --version` without
    spawning the engine per request), falling back to running that
    binary when metadata is unavailable (relay started with another
    python). Cached after the first success. Any failure returns
    "unknown" — the space hides/shows-unknown, never breaks.
    """
    global _ENGINE_VERSION
    if _ENGINE_VERSION:
        return _ENGINE_VERSION
    version = None
    try:
        from importlib.metadata import version as _pkg_version
        version = _pkg_version("simple-ars")
    except Exception:
        version = None
    if not version:
        binary = WORKDIR / "venv" / "bin" / "simple-ars"
        try:
            proc = subprocess.run([str(binary), "--version"], timeout=10,
                                  capture_output=True, text=True)
            match = re.search(r"(\d+(?:\.\d+)+)", proc.stdout or "")
            version = match.group(1) if proc.returncode == 0 and match else None
        except Exception:
            version = None
    if version:
        _ENGINE_VERSION = str(version)
        return _ENGINE_VERSION
    return "unknown"

def tunnel_info() -> dict:
    """Current tunnel mode for the space's starting/running wording.

    {"tunnel_mode": "pinggy"|"pinggy-pro"|"cloudflare",
     "tunnel_hostname": fixed hostname or None}
    Uses the launcher's own check — cf_tunnel.cloudflare_diagnosis()
    == "configured" (config + credentials file + cloudflared binary),
    honoring ARS_TUNNEL=auto|cloudflare|pinggy — so a half-set-up
    named tunnel is not reported as Cloudflare while the class runs
    on free Pinggy http. A running session's status.json carries the
    launcher-recorded mode/hostname and wins over this prediction
    (merge {**tunnel_info(), **status})."""
    mode = os.environ.get("ARS_TUNNEL", "auto").lower()
    if mode != "pinggy":
        try:
            import sys
            if str(WORKDIR) not in sys.path:
                sys.path.insert(0, str(WORKDIR))
            from cf_tunnel import cloudflare_diagnosis, CF_CONFIG
            if cloudflare_diagnosis() == "configured":
                m = re.search(r"hostname:\s*([A-Za-z0-9.-]+)",
                              CF_CONFIG.read_text())
                return {"tunnel_mode": "cloudflare",
                        "tunnel_hostname": m.group(1) if m else None}
        except Exception:
            pass
        if mode == "cloudflare":
            # Forced but not usable: launcher will fail loudly; do not
            # claim a fixed address that does not exist.
            return {"tunnel_mode": "cloudflare", "tunnel_hostname": None}
    token_file = Path.home() / ".config" / "pinggy" / "token"
    if token_file.exists() and token_file.read_text().strip():
        return {"tunnel_mode": "pinggy-pro", "tunnel_hostname": None}
    return {"tunnel_mode": "pinggy", "tunnel_hostname": None}


# --- asset store (pictures + logos, content-addressed) --------------------

def stem_from_name(name, provided=None) -> str:
    """ASCII slug for bundle/YAML filenames; fallback 'ars-set'."""
    for candidate in (provided, name):
        if isinstance(candidate, str) and candidate.strip():
            # Drop $...$ formulas so math titles slugify to their words
            candidate = re.sub(r"\$[^$]*\$", " ", candidate)
            ascii_text = unicodedata.normalize("NFKD", candidate)
            ascii_text = ascii_text.encode("ascii", "ignore").decode()
            slug = re.sub(r"[^a-z0-9-]", "-", ascii_text.lower())
            slug = re.sub(r"-+", "-", slug).strip("-")[:60].strip("-")
            if slug:
                return slug
    return "ars-set"


def parse_asset_ref(ref, *, logo=False, label="image"):
    """Validate 'asset:<sha256>.<ext>'; return (hash, ext)."""
    match = _ASSET_REF_RE.fullmatch(ref) if isinstance(ref, str) else None
    if not match:
        raise ValueError(f"{label} must be an asset reference (asset:<sha256>.<ext>)")
    digest, ext = match.groups()
    allowed = LOGO_EXTS if logo else PICTURE_EXTS
    if ext not in allowed:
        kind = "logo" if logo else "picture"
        raise ValueError(f"{label}: {kind} must be one of {', '.join(allowed)} (got {ext})")
    return digest, ext


def asset_path(ref, *, logo=False, label="image") -> Path:
    digest, ext = parse_asset_ref(ref, logo=logo, label=label)
    path = (ASSETS_DIR / f"{digest}{ext}").resolve()
    if path.parent != ASSETS_DIR.resolve():  # containment (regex already ensures)
        raise ValueError(f"{label}: invalid asset reference")
    return path


def require_asset_file(ref, *, logo=False, label="image") -> Path:
    path = asset_path(ref, logo=logo, label=label)
    if not path.is_file():
        raise ValueError(f"{label}: asset not found in store: {ref}")
    return path


def _check_image_bytes(raw: bytes, ext: str, label="image"):
    """Magic-byte check so a mislabeled upload cannot enter the store."""
    ok = (
        (ext == ".png" and raw.startswith(b"\x89PNG\r\n\x1a\n"))
        or (ext in (".jpg", ".jpeg") and raw.startswith(b"\xff\xd8\xff"))
        or (ext == ".webp" and len(raw) >= 12
            and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
        or (ext == ".svg" and b"<svg" in raw[:4096].lower())
    )
    if not ok:
        raise ValueError(f"{label}: file content does not match {ext}")


def store_asset(raw: bytes, ext: str) -> tuple[str, bool]:
    """Write bytes to assets/<sha256>.<ext>; return (asset_ref, created)."""
    digest = hashlib.sha256(raw).hexdigest()
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    path = ASSETS_DIR / f"{digest}{ext}"
    created = not path.is_file()
    if created:
        tmp = ASSETS_DIR / f".{digest}{ext}.tmp"
        tmp.write_bytes(raw)
        tmp.rename(path)
    return f"asset:{digest}{ext}", created


def upload_asset(payload):
    """POST /assets {mime, base64, logo?} -> {asset_ref, mime}."""
    if not isinstance(payload, dict):
        raise ValueError("asset payload must be an object")
    mime = payload.get("mime")
    ext = _MIME_EXT.get(mime)
    logo = bool(payload.get("logo"))
    if not ext or (not logo and ext not in PICTURE_EXTS):
        allowed = "PNG, JPEG, WebP, or SVG" if logo else "PNG or JPEG"
        raise ValueError(f"unsupported {'logo' if logo else 'picture'} type: {mime} (use {allowed})")
    try:
        raw = base64.b64decode(payload.get("base64") or "", validate=True)
    except Exception:
        raise ValueError("base64 is not valid")
    if not raw:
        raise ValueError("empty file")
    limit = LOGO_MAX_BYTES if logo else PICTURE_MAX_BYTES
    if len(raw) > limit:
        raise ValueError(f"{'logo' if logo else 'picture'} too large "
                         f"(max {limit // (1024 * 1024)} MB)")
    _check_image_bytes(raw, ext, "logo" if logo else "picture")
    ref, _created = store_asset(raw, ext)
    return {"asset_ref": ref, "mime": mime}


def asset_relpath(ref, stem, *, logo=False) -> str:
    """Upstream bundle layout path for an asset ref."""
    digest, ext = parse_asset_ref(ref, logo=logo,
                                  label="theme.logo" if logo else "image")
    if logo:
        return f"logos/{digest}{ext}"
    return f"figures/{stem}/{digest}{ext}"


def materialize_assets(picture_refs, logo_ref, target_dir, stem):
    """Copy asset files into target_dir in upstream layout.

    Writes figures/<stem>/<hash>.<ext> for pictures and
    logos/<hash>.<ext> for the logo, next to where the YAML lives.
    Returns {asset_ref: relative_path}.
    """
    target_dir = Path(target_dir)
    written = {}
    for ref in dict.fromkeys(picture_refs or []):
        if not ref:
            continue
        rel = asset_relpath(ref, stem)
        dest = target_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(require_asset_file(ref), dest)
        written[ref] = rel
    if logo_ref:
        rel = asset_relpath(logo_ref, stem, logo=True)
        dest = target_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(require_asset_file(logo_ref, logo=True,
                                           label="theme.logo"), dest)
        written[logo_ref] = rel
    return written


def collect_picture_refs(questions):
    """Question image + optionImages refs from space/build question dicts."""
    refs = []
    for q in questions or []:
        if not isinstance(q, dict):
            continue
        if q.get("image"):
            refs.append(q["image"])
        for ref in q.get("optionImages") or q.get("option_images") or []:
            if ref:
                refs.append(ref)
    return refs


def normalize_assets_mapping(assets):
    """Accept {path: asset_ref} or [{path, asset_ref}] -> normalized dict."""
    mapping = {}
    if isinstance(assets, dict):
        items = assets.items()
    elif isinstance(assets, list):
        items = [(a.get("path"), a.get("asset_ref"))
                 for a in assets if isinstance(a, dict)]
    else:
        return mapping
    for path, ref in items:
        if isinstance(path, str) and isinstance(ref, str) and path and ref:
            mapping[_normalize_rel_path(path)] = ref
    return mapping


def _normalize_rel_path(path: str) -> str:
    rel = str(path).replace("\\", "/").strip()
    while rel.startswith("./"):
        rel = rel[2:]
    return rel.lstrip("/")


# --- question set -> simple-ars YAML -------------------------------------

def yaml_str(value) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def _yaml_image_path(ref_or_path, stem, *, logo=False):
    """Asset ref -> upstream relative path; plain path passes through."""
    if isinstance(ref_or_path, str) and ref_or_path.startswith("asset:"):
        return asset_relpath(ref_or_path, stem, logo=logo)
    return str(ref_or_path)


def build_yaml(title, subtitle, language, code, questions, audience="named", theme=None, append_scoreboard=True, math=False, stem="ars-set", ai_moderation=False) -> str:
    """Render a space question set as a simple-ars YAML question file.

    Space answers are 0-based; YAML answers are 1-based. A final
    scoreboard is appended for named sets unless the set already
    ends with one. Picture/logo asset refs become upstream paths
    figures/<stem>/<hash>.<ext> / logos/<hash>.<ext> (the caller
    materializes the files next to the YAML); math emits `math: true`.
    `ai_moderation: true/false` is written explicitly either way
    (space default false, simple-ars default true — the file must say
    which); it controls both name checking and text-answer moderation.
    """
    if not isinstance(ai_moderation, bool):
        raise ValueError("ai_moderation must be true or false")
    lines = [f"title: {yaml_str(title)}"]
    if subtitle:
        lines.append(f"subtitle: {yaml_str(subtitle)}")
    if code:
        lines.append(f"code: {yaml_str(code)}")
    lines.append(f"language: {language}")
    lines.append(f"audience: {audience}")
    lines.append(f"ai_moderation: {'true' if ai_moderation else 'false'}")
    if math:
        lines.append("math: true")
    if theme and (any(theme.get(k) for k in ("accent", "background", "text", "logo")) or theme.get("font") not in (None, "", "sans")):
        lines.append("")
        lines.append("theme:")
        for k in ("accent", "background", "text"):
            if theme.get(k):
                lines.append(f"  {k}: {yaml_str(theme[k])}")
        if theme.get("font") and theme["font"] != "sans":
            lines.append(f"  font: {theme['font']}")
        if theme.get("logo"):
            logo_path = _yaml_image_path(theme["logo"], stem, logo=True)
            lines.append(f"  logo: {yaml_str(logo_path)}")
    lines.append("")
    lines.append("questions:")
    seen = set()
    for i, q in enumerate(questions):
        qid = re.sub(r"[^a-z0-9-]", "-", str(q.get("slug") or q.get("id") or f"q{i+1}").lower()).strip("-")[:40] or f"q{i+1}"
        base, n = qid, 2
        while qid in seen:
            qid = f"{base}-{n}"; n += 1
        seen.add(qid)
        lines.append(f"  - id: {qid}")
        lines.append(f"    type: {q['type']}")
        lines.append(f"    title: {yaml_str(q['title'])}")
        if q.get("subtitle"):
            lines.append(f"    subtitle: {yaml_str(q['subtitle'])}")
        if q["type"] == "page":
            # Info page (Q54): text XOR image, title-only allowed;
            # picture pages have no subtitle (validated upstream).
            if q.get("text"):
                lines.append(f"    text: {yaml_str(q['text'])}")
            elif q.get("image"):
                lines.append(f"    image: {yaml_str(_yaml_image_path(q['image'], stem))}")
            continue
        if q["type"] in ("choice", "text") and q.get("image"):
            image_path = _yaml_image_path(q["image"], stem)
            lines.append(f"    image: {yaml_str(image_path)}")
        if q["type"] == "choice":
            option_images = q.get("optionImages") or q.get("option_images") or []
            if any(option_images):
                lines.append("    options:")
                for i, option in enumerate(q["options"]):
                    ref = option_images[i] if i < len(option_images) else ""
                    if ref and option:
                        lines.append(f"      - text: {yaml_str(option)}")
                        lines.append(f"        image: {yaml_str(_yaml_image_path(ref, stem))}")
                    elif ref:  # picture-only option
                        lines.append(f"      - image: {yaml_str(_yaml_image_path(ref, stem))}")
                    else:
                        lines.append(f"      - {yaml_str(option)}")
            else:
                opts = ", ".join(yaml_str(o) for o in q["options"])
                lines.append(f"    options: [{opts}]")
            # Select-all: canonical multiple wins when present, even
            # when false; legacy selectMany/select_many are consulted
            # only when multiple is absent. multiple with no answer is
            # a poll; with one answer that option alone is right.
            multiple = (q["multiple"] if "multiple" in q else
                        q.get("selectMany", q.get("select_many", False)))
            if multiple:
                lines.append("    multiple: true")
            if isinstance(q.get("answer"), list):
                lines.append("    answer: [" + ", ".join(
                    str(int(a) + 1) for a in q["answer"]) + "]")
            elif q.get("answer") is not None:
                lines.append(f"    answer: {int(q['answer']) + 1}")  # YAML is 1-based
        # sort_answers is text ("" = default); normalize defensively —
        # a space that stored boolean false must not emit `sort_answers: "False"`.
        sort_answers = q.get("sort_answers")
        if q["type"] == "text":
            # Canonical multiple wins when present, even when false;
            # multipleAnswers is only a legacy fallback.
            multiple = (q["multiple"] if "multiple" in q else
                        q.get("multipleAnswers", False))
            if multiple:
                lines.append("    multiple: true")
            if q.get("wordCloud", q.get("word_cloud", True)) is False:
                lines.append("    word_cloud: false")
            if isinstance(sort_answers, str) and sort_answers:
                lines.append(f"    sort_answers: {yaml_str(sort_answers)}")
        if q["type"] not in ("scoreboard", "page") and q.get("hide_results"):
            lines.append("    hide_results: true")
        if q["type"] not in ("scoreboard", "page"):
            read = q.get("read_time_sec", q.get("readTimeSec"))
            tl = q.get("time_limit_sec", q.get("timeLimitSec")) or 0
            if read is not None:
                # [read, answer]; answer 0 = opens and runs until Stop.
                answer = 0 if int(tl) == 0 else max(5, min(600, int(tl)))
                lines.append(f"    time_limit: [{max(0, min(60, int(read)))}, {answer}]")
            elif tl:
                lines.append(f"    time_limit: {max(5, min(600, int(tl)))}")
    if append_scoreboard and audience == "named" and (not questions or questions[-1].get("type") != "scoreboard"):
        lines += ["  - id: final-scoreboard", "    type: scoreboard",
                  f"    title: {yaml_str('Leaderboard' if language == 'en' else '排行榜')}"]
    return "\n".join(lines) + "\n"


_LANGUAGES = ("en", "zh-TW", "bilingual")
_AUDIENCES = ("anonymous", "named")
_QUESTION_TYPES = ("choice", "text", "scoreboard", "page")
_TOP_KEYS = {"title", "subtitle", "code", "language", "audience", "theme",
             "questions", "math", "ai_moderation", "name_check"}
_QUESTION_KEYS = {"id", "type", "title", "subtitle", "options", "answer",
                  "hide_results", "sort_answers", "time_limit", "image",
                  "multiple", "word_cloud", "select", "text"}
_THEME_KEYS = {"accent", "background", "text", "font", "logo"}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _clean_slug(value, fallback):
    slug = re.sub(r"[^a-z0-9-]", "-", str(value or "").lower()).strip("-")[:40].strip("-")
    return slug or fallback


def _normalize_code(value):
    """Return a zero-padded 4-digit code, or '' when unset.

    The YAML importer passes the raw scalar text here, so an unquoted
    0520 is preserved instead of being read by YAML 1.1 as octal 336.
    """
    if value is None or value == "":
        return ""
    code = str(value).strip()
    if not code.isdigit() or len(code) > 4:
        raise ValueError("code must be 1-4 digits (quote it in YAML, e.g. code: \"0520\")")
    return code.zfill(4)


def _resolve_picture_path(path, label, assets, missing, *, logo=False):
    """YAML picture/logo path -> asset ref.

    Asset refs pass through (validated). Relative paths resolve via
    the supplied assets mapping {relative_path: asset_ref}; without a
    mapping entry the path is collected in `missing` so the caller can
    raise one error naming every missing picture — never a silent drop.
    """
    kind = "logo" if logo else "picture"
    allowed = LOGO_EXTS if logo else PICTURE_EXTS
    if not isinstance(path, str) or not path.strip():
        raise ValueError(f"{label} must be a {kind} file path")
    path = path.strip()
    if path.startswith("asset:"):
        parse_asset_ref(path, logo=logo, label=label)
        return path
    ext = Path(path).suffix.lower()
    if ext not in allowed:
        raise ValueError(f"{label}: {kind} must be one of "
                         f"{', '.join(allowed)} (got {path!r})")
    ref = (assets or {}).get(_normalize_rel_path(path))
    if ref:
        parse_asset_ref(ref, logo=logo, label=label)
        return ref
    missing.append(path)
    return ""


def _missing_pictures_error(missing):
    names = ", ".join(dict.fromkeys(missing))
    return ValueError(
        f"missing picture file(s) referenced by the YAML: {names} "
        "(not found next to the YAML / inside the zip bundle). "
        "Plain YAML cannot carry pictures — import a .zip containing "
        "the YAML and its picture files instead.")


def _validate_theme(theme, warnings, *, for_export=False, assets=None, missing=None):
    if theme is None:
        theme = {}
    if not isinstance(theme, dict):
        raise ValueError("theme must be a mapping")
    for key in sorted(set(theme) - _THEME_KEYS):
        warnings.append(f"unknown theme key ignored: theme.{key}")
    out = {}
    for key in ("accent", "background", "text"):
        value = theme.get(key) or ""
        if not isinstance(value, str) or (value and not re.fullmatch(r"#[0-9a-fA-F]{6}", value)):
            raise ValueError(f"theme.{key} must be a #rrggbb color")
        out[key] = value
    font = theme.get("font") or "sans"
    if font not in ("sans", "serif", "rounded"):
        raise ValueError("theme.font must be sans, serif, or rounded")
    out["font"] = font
    logo = theme.get("logo") or ""
    if not logo:
        out["logo"] = ""
    elif for_export:
        # Space sets carry asset refs, never filesystem paths.
        parse_asset_ref(logo, logo=True, label="theme.logo")
        out["logo"] = logo
    else:
        out["logo"] = _resolve_picture_path(
            logo, "theme.logo", assets,
            missing if missing is not None else [], logo=True)
        if missing is None and not out["logo"]:
            raise _missing_pictures_error([logo])
    return out


def _validate_time_limit(value, label):
    """YAML time_limit -> (readTimeSec, timeLimitSec), with validation."""
    if value is None:
        return None, 0
    if _is_int(value):
        if not 5 <= value <= 600:
            raise ValueError(f"{label}.time_limit must be 5-600 seconds")
        return None, value
    if isinstance(value, list) and len(value) == 2 and all(_is_int(v) for v in value):
        read, answer = value
        if not 0 <= read <= 60 or not (answer == 0 or 5 <= answer <= 600):
            raise ValueError(f"{label}.time_limit must be [read 0-60, answer 0 or 5-600]")
        return read, answer
    raise ValueError(f"{label}.time_limit must be seconds or [read, answer]")


def parse_yaml_set(text, assets=None, *, ai_moderation_default=True):
    """simple-ars YAML -> (space set dict, warnings).

    Raises ValueError with a teacher-readable message. Missing
    language/audience use simple-ars defaults (bilingual/anonymous),
    not the space UI defaults, so importing a talk cannot silently
    turn it into a named party game. YAML answers are 1-based (or the
    exact option text; picture-only options need a numeric answer);
    space answers are 0-based. Picture/logo paths in the YAML resolve
    to asset refs through `assets` ({relative_path: asset_ref} or a
    [{path, asset_ref}] list); a referenced picture with no supplied
    asset is a clear error naming it, never a silent drop.
    `ai_moderation` absent uses `ai_moderation_default`: True for
    imports (the simple-ars default), False for AI proposals
    (space-created sets default to no AI moderation for school
    teachers). Legacy `name_check` is migrated with a warning.
    """
    assets = normalize_assets_mapping(assets)
    missing = []
    import yaml  # PyYAML ships with simple-ars (venv python)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("missing YAML text")
    try:
        data = yaml.safe_load(text)
        root = yaml.compose(text)
    except Exception as e:
        raise ValueError(f"YAML parse error: {e}")
    if not isinstance(data, dict):
        raise ValueError("YAML must be a mapping with title and questions")
    warnings = [f"unknown key ignored: {key}" for key in sorted(set(data) - _TOP_KEYS)]
    title = data.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ValueError("title is required and must be 1-200 characters")
    subtitle = data.get("subtitle") or ""
    if not isinstance(subtitle, str) or len(subtitle) > 200:
        raise ValueError("subtitle must be at most 200 characters")
    language = data.get("language") or "bilingual"
    if language not in _LANGUAGES:
        raise ValueError("language must be en, zh-TW, or bilingual")
    audience = data.get("audience") or "anonymous"
    if audience not in _AUDIENCES:
        raise ValueError("audience must be anonymous or named")

    # safe_load has already applied YAML 1.1 octal rules to an unquoted
    # code such as 0520. Recover the raw scalar from the node tree.
    raw_code = data.get("code")
    if root is not None and hasattr(root, "value") and isinstance(root.value, list):
        for key_node, value_node in root.value:
            if getattr(key_node, "value", None) == "code":
                if not hasattr(value_node, "value") or isinstance(value_node.value, list):
                    raise ValueError("code must be a quoted 4-digit string")
                raw_code = value_node.value
                break
    code = _normalize_code(raw_code)
    math = data.get("math", False)
    if not isinstance(math, bool):
        raise ValueError("math must be true or false")
    if "ai_moderation" in data and "name_check" in data:
        raise ValueError("use ai_moderation only; name_check is the old name")
    if "name_check" in data:
        warnings.append("name_check is the old name; migrated to ai_moderation")
    ai_moderation = data.get("ai_moderation", data.get("name_check", ai_moderation_default))
    if not isinstance(ai_moderation, bool):
        raise ValueError("ai_moderation must be true or false")
    theme = _validate_theme(data.get("theme"), warnings,
                            assets=assets, missing=missing)

    qs = data.get("questions")
    if not isinstance(qs, list) or not qs:
        raise ValueError("missing questions")
    if len(qs) > 200:
        raise ValueError("at most 200 questions are supported")
    questions, seen_slugs = [], set()
    for index, q in enumerate(qs, 1):
        label = f"questions[{index}]"
        if not isinstance(q, dict):
            raise ValueError(f"{label} must be a mapping")
        warnings.extend(f"unknown key ignored: {label}.{key}"
                        for key in sorted(set(q) - _QUESTION_KEYS))
        qtype = q.get("type")
        if qtype not in _QUESTION_TYPES:
            raise ValueError(f"{label}.type must be choice, text, scoreboard, or page")
        qtitle = q.get("title")
        if not isinstance(qtitle, str) or not qtitle.strip():
            raise ValueError(f"{label}.title is required")
        qsubtitle = q.get("subtitle") or ""
        if not isinstance(qsubtitle, str):
            raise ValueError(f"{label}.subtitle must be text")
        slug = _clean_slug(q.get("id"), f"q{index}")
        if slug in seen_slugs:
            base, n = slug, 2
            while slug in seen_slugs:
                slug = f"{base}-{n}"; n += 1
            warnings.append(f"duplicate question id renamed: {base} -> {slug}")
        seen_slugs.add(slug)

        if qtype == "scoreboard":
            if audience != "named":
                raise ValueError("scoreboard questions require audience: named")
            for key in ("options", "answer", "hide_results", "sort_answers",
                        "time_limit", "image", "multiple", "word_cloud",
                        "select", "text"):
                if q.get(key) not in (None, "", [], False):
                    raise ValueError(f"{label}.{key} is not allowed on a scoreboard")
            questions.append({"slug": slug, "type": qtype, "title": qtitle,
                              "subtitle": qsubtitle, "options": [], "answer": None,
                              "image": "", "optionImages": [],
                              "hideResults": False, "sortAnswers": "",
                              "multiple": False, "selectMany": False,
                              "wordCloud": True, "text": "",
                              "readTimeSec": None, "timeLimitSec": 0})
            continue

        if qtype == "page":
            # Info page (Q54): text (1-1000 chars, "- " bullets) XOR
            # image, never both; title-only allowed; picture pages
            # may not have a subtitle and their picture is never
            # shrunk / presenter-only (engine behavior).
            for key in ("options", "answer", "multiple", "word_cloud",
                        "select", "hide_results", "sort_answers", "time_limit"):
                if key in q:  # engine refuses even hide_results: false
                    raise ValueError(f"{label}.{key} is not allowed on an info page")
            page_text = q.get("text") or ""
            if (not isinstance(page_text, str)
                    or len(page_text.strip()) > 1000
                    or ("text" in q and not page_text.strip())):
                raise ValueError(f"{label}.text must be 1-1000 characters after trimming")
            if page_text and q.get("image"):
                raise ValueError(f"{label} info page has text or image, never both")
            if q.get("image") and qsubtitle:
                raise ValueError(f"{label} picture page may not have a subtitle")
            if page_text and len(page_text.splitlines()) > 14:
                warnings.append(f"{label}.text is over 14 lines; it may not fit the screen")
            page_image = (_resolve_picture_path(q["image"], f"{label}.image",
                                                assets, missing)
                          if q.get("image") else "")
            questions.append({"slug": slug, "type": qtype, "title": qtitle,
                              "subtitle": qsubtitle, "options": [],
                              "answer": None, "image": page_image,
                              "optionImages": [], "hideResults": False,
                              "sortAnswers": "", "multiple": False,
                              "selectMany": False, "wordCloud": True,
                              "text": page_text,
                              "readTimeSec": None, "timeLimitSec": 0})
            continue

        image = ""
        if q.get("image"):
            image = _resolve_picture_path(q["image"], f"{label}.image",
                                          assets, missing)
        raw_options = q.get("options") or []
        answer = q.get("answer")
        options, option_images = [], []
        if qtype == "choice":
            if not isinstance(raw_options, list) or not 2 <= len(raw_options) <= 8:
                raise ValueError(f"{label}.options must contain 2-8 options")
            for oi, option in enumerate(raw_options, 1):
                olabel = f"{label}.options[{oi}]"
                if isinstance(option, str):
                    text, ref = option, ""
                elif isinstance(option, dict):
                    unknown = sorted(set(option) - {"text", "image"})
                    if unknown:
                        raise ValueError(f"{olabel} has unknown key(s): "
                                         f"{', '.join(unknown)} (use text and/or image)")
                    text = option.get("text") or ""
                    ref = ""
                    if option.get("image"):
                        ref = _resolve_picture_path(option["image"],
                                                    f"{olabel}.image",
                                                    assets, missing)
                    elif not text:
                        raise ValueError(f"{olabel} needs text and/or image")
                else:
                    raise ValueError(f"{olabel} must be text or a "
                                     "{text, image} / {image} mapping")
                if not isinstance(text, str) or len(text) > 80:
                    raise ValueError(f"{olabel} text must be at most 80 characters")
                if not text.strip() and not ref and not missing:
                    raise ValueError(f"{olabel} must not be empty")
                options.append(text if text.strip() else "")
                option_images.append(ref)
            multiple = q.get("multiple", False)
            if not isinstance(multiple, bool):
                raise ValueError(f"{label}.multiple must be true or false")
            if q.get("select") is not None:
                if q["select"] != "many":
                    raise ValueError(f"{label}.select must be 'many'")
                warnings.append(f"{label}.select is the old name; migrated to multiple: true")
                multiple = True
            if q.get("word_cloud") is not None:
                raise ValueError(f"{label}.word_cloud is only allowed on text questions")
            select_many = multiple
            if isinstance(answer, list):
                # Select-all (Q53): 2+ entries, 1-based numbers or
                # exact option texts; picture-only options by number.
                if len(answer) < 1:
                    raise ValueError(f"{label}.answer list must not be empty")
                resolved = []
                for entry in answer:
                    if _is_int(entry):
                        if not 1 <= entry <= len(options):
                            raise ValueError(f"{label}.answer is out of range for {len(options)} options")
                        resolved.append(entry - 1)
                    elif isinstance(entry, str) and entry.strip() in options:
                        # Engine trims answer texts; number+text naming
                        # the same option is caught by the duplicate check.
                        resolved.append(options.index(entry.strip()))
                    else:
                        raise ValueError(f"{label}.answer entries must be 1-{len(options)} or exact option texts")
                if len(set(resolved)) != len(resolved):
                    raise ValueError(f"{label}.answer lists an option twice")
                if len(resolved) == 1:
                    # One-entry list: alone a normal single answer;
                    # with multiple: true, select-all with one right
                    # option — stored as integer + multiple.
                    answer = resolved[0]
                else:
                    answer, select_many = sorted(resolved), True
            elif answer is not None:
                if _is_int(answer):
                    if not 1 <= answer <= len(options):
                        raise ValueError(f"{label}.answer is out of range for {len(options)} options")
                    answer -= 1
                elif isinstance(answer, str) and answer.strip() in options:
                    answer = options.index(answer.strip())
                else:
                    raise ValueError(f"{label}.answer must be 1-{len(options)} or an exact option text")
        else:  # text
            multiple = q.get("multiple", False)
            if not isinstance(multiple, bool):
                raise ValueError(f"{label}.multiple must be true or false")
            if q.get("select") is not None:
                raise ValueError(f"{label}.select is only allowed on choice questions")
            select_many = False
            if raw_options:
                raise ValueError(f"{label}.options is only allowed on choice questions")
            if answer is not None:
                raise ValueError(f"{label}.answer is only allowed on choice questions")
        if q.get("text"):
            raise ValueError(f"{label}.text is only allowed on info pages")
        hide = q.get("hide_results", False)
        if not isinstance(hide, bool):
            raise ValueError(f"{label}.hide_results must be true or false")
        sort_answers = q.get("sort_answers") or ""
        if sort_answers and qtype != "text":
            raise ValueError(f"{label}.sort_answers is only allowed on text questions")
        if not isinstance(sort_answers, str) or len(sort_answers) > 200:
            raise ValueError(f"{label}.sort_answers must be text up to 200 characters")
        word_cloud = q.get("word_cloud", True)
        if not isinstance(word_cloud, bool):
            raise ValueError(f"{label}.word_cloud must be true or false")
        if qtype != "text" and q.get("word_cloud") is not None:
            raise ValueError(f"{label}.word_cloud is only allowed on text questions")
        read, time_limit = _validate_time_limit(q.get("time_limit"), label)
        if read == 0 and 0 < time_limit < 10:
            warnings.append(f"{label} is a speed round with under 10 seconds to answer")
        questions.append({"slug": slug, "type": qtype, "title": qtitle,
                          "subtitle": qsubtitle, "options": options, "answer": answer,
                          "image": image, "optionImages": option_images,
                          "hideResults": hide, "sortAnswers": sort_answers,
                          "multiple": multiple if qtype == "text" else select_many,
                          "selectMany": select_many,
                          "wordCloud": word_cloud if qtype == "text" else True,
                          "text": "",
                          "readTimeSec": read, "timeLimitSec": time_limit})
    if missing:
        raise _missing_pictures_error(missing)
    return ({"name": title, "subtitle": subtitle, "code": code,
             "language": language, "audience": audience, "math": math,
             "aiModeration": ai_moderation,
             "nameCheck": ai_moderation,
             "theme": theme, "questions": questions}, warnings)


def samples_add(language="zh-TW", existing_titles=()):
    """Sample question sets of one language from the cloned repo.

    Muse equivalent of console 1.2.0's welcome-card samples (the
    language is fixed at build time here, so no language question):
    parse every questions/sample*.yaml of the build language —
    pictures/logos into the asset store — and return the sets for
    the space to import. Titles already present are skipped; a
    sample that fails is named in "failed", never silently dropped.
    """
    folder = WORKDIR / "simple-ars" / "questions"
    if not folder.is_dir():
        folder = WORKDIR / "simple-ars-src" / "questions"
    if language == "zh-TW":
        files = sorted(folder.glob("sample*.zh-TW.yaml"))
    elif language == "en":
        files = sorted(p for p in folder.glob("sample*.yaml")
                       if not p.name.endswith(".zh-TW.yaml"))
    else:
        raise ValueError("language must be en or zh-TW")
    if not files:
        raise ValueError("sample sets not found in the simple-ars clone")
    titles = set(existing_titles or ())
    added, skipped, failed = [], [], []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
            # Store referenced pictures/logos first so parse can
            # resolve them to asset refs.
            assets = {}
            for rel in sorted(set(re.findall(
                    r"(?:figures|logos)/[A-Za-z0-9_./-]+\.(?:png|jpe?g|webp|svg)",
                    text))):
                raw = (folder / rel).read_bytes()
                assets[rel], _ = store_asset(raw, Path(rel).suffix.lower())
            question_set, _warnings = parse_yaml_set(text, assets=assets)
            if question_set["name"] in titles:
                skipped.append(question_set["name"])
                continue
            titles.add(question_set["name"])
            added.append(question_set)
        except Exception:
            failed.append(path.name)
    return {"added": added, "skipped": skipped, "failed": failed}

def _validate_set_payload(payload):
    """Validate a space set payload; return normalized export fields.

    Unlike a tunnel session, export does not append a scoreboard.
    Missing language/audience use simple-ars defaults. Picture/logo
    fields must be asset refs whose files exist in the store. Raises
    ValueError; the HTTP layer turns that into 400 {error}.
    """
    if not isinstance(payload, dict):
        raise ValueError("set payload must be an object")
    title = payload.get("name") or payload.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ValueError("title is required and must be 1-200 characters")
    subtitle = payload.get("subtitle") or ""
    if not isinstance(subtitle, str) or len(subtitle) > 200:
        raise ValueError("subtitle must be at most 200 characters")
    language = payload.get("language") or "bilingual"
    if language not in _LANGUAGES:
        raise ValueError("language must be en, zh-TW, or bilingual")
    audience = payload.get("audience") or "anonymous"
    if audience not in _AUDIENCES:
        raise ValueError("audience must be anonymous or named")
    code = _normalize_code(payload.get("code"))
    math = payload.get("math", False)
    if not isinstance(math, bool):
        raise ValueError("math must be true or false")
    # Space payloads: absent aiModeration means the space default
    # false. Legacy nameCheck/name_check payloads are accepted.
    ai_moderation = next((payload[k] for k in
                          ("aiModeration", "ai_moderation", "nameCheck", "name_check")
                          if k in payload), False)
    if not isinstance(ai_moderation, bool):
        raise ValueError("aiModeration must be true or false")
    theme = _validate_theme(payload.get("theme"), [], for_export=True)
    if theme.get("logo"):
        require_asset_file(theme["logo"], logo=True, label="theme.logo")
    raw_questions = payload.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        raise ValueError("no questions")
    if len(raw_questions) > 200:
        raise ValueError("at most 200 questions are supported")
    questions = []
    for index, q in enumerate(raw_questions, 1):
        label = f"questions[{index}]"
        if not isinstance(q, dict):
            raise ValueError(f"{label} must be an object")
        qtype = q.get("type")
        if qtype not in _QUESTION_TYPES:
            raise ValueError(f"{label}.type must be choice, text, scoreboard, or page")
        qtitle = q.get("title")
        if not isinstance(qtitle, str) or not qtitle.strip():
            raise ValueError(f"{label}.title is required")
        options = q.get("options") or []
        answer = q.get("answer")
        image = q.get("image") or ""
        if not isinstance(image, str):
            raise ValueError(f"{label}.image must be an asset reference or empty")
        if image:
            if qtype == "scoreboard":
                raise ValueError(f"{label}.image is not allowed on a scoreboard")
            require_asset_file(image, label=f"{label}.image")
        option_images = q.get("optionImages", q.get("option_images"))
        if qtype == "scoreboard" and audience != "named":
            raise ValueError("scoreboard questions require audience: named")
        if qtype == "choice":
            if not isinstance(options, list) or not 2 <= len(options) <= 8:
                raise ValueError(f"{label}.options must contain 2-8 options")
            if option_images is None:
                option_images = [""] * len(options)
            if (not isinstance(option_images, list)
                    or len(option_images) != len(options)
                    or any(not isinstance(r, str) for r in option_images)):
                raise ValueError(f"{label}.optionImages must parallel options "
                                 f"({len(options)} entries, '' or an asset reference)")
            clean_options = []
            for oi, (option, ref) in enumerate(zip(options, option_images), 1):
                if not isinstance(option, str) or len(option) > 80:
                    raise ValueError(f"{label}.options[{oi}] must be text up to 80 characters")
                if ref:
                    require_asset_file(ref, label=f"{label}.optionImages[{oi}]")
                if not option.strip() and not ref:
                    raise ValueError(f"{label}.options[{oi}] needs text and/or a picture")
                clean_options.append(option if option.strip() else "")
            options = clean_options
            if isinstance(answer, list):
                if len(answer) < 1:
                    raise ValueError(f"{label}.answer list must not be empty")
                if any(not _is_int(a) or not 0 <= a < len(options) for a in answer):
                    raise ValueError(f"{label}.answer is out of range for {len(options)} options")
                if len(set(answer)) != len(answer):
                    raise ValueError(f"{label}.answer lists an option twice")
                answer = answer[0] if len(answer) == 1 else sorted(answer)
            elif answer is not None and (not _is_int(answer) or not 0 <= answer < len(options)):
                raise ValueError(f"{label}.answer is out of range for {len(options)} options")
        else:
            if options or answer is not None:
                raise ValueError(f"{label}.options/answer are only allowed on choice questions")
            if option_images and any(option_images):
                raise ValueError(f"{label}.optionImages is only allowed on choice questions")
            options, option_images = [], []
        multiple = q.get("multiple", q.get("multipleAnswers",
                           q.get("selectMany", q.get("select_many", False))))
        if not isinstance(multiple, bool):
            raise ValueError(f"{label}.multiple must be true or false")
        if multiple and qtype not in ("choice", "text"):
            raise ValueError(f"{label}.multiple is only allowed on choice/text questions")
        select_many = multiple if qtype == "choice" else False
        if isinstance(answer, list) and len(answer) >= 2:
            multiple = select_many = True
        word_cloud = q.get("wordCloud", q.get("word_cloud", True))
        if not isinstance(word_cloud, bool):
            raise ValueError(f"{label}.wordCloud must be true or false")
        if qtype != "text" and word_cloud is False:
            raise ValueError(f"{label}.wordCloud is only allowed on text questions")
        page_text = q.get("text") or ""
        if qtype == "page":
            if options or answer is not None or multiple or word_cloud is False:
                raise ValueError(f"{label}.options/answer/multiple/wordCloud are not allowed on an info page")
            if (q.get("hideResults", q.get("hide_results"))
                    or q.get("sortAnswers", q.get("sort_answers"))):
                raise ValueError(f"{label}.hideResults/sortAnswers are not allowed on an info page")
            if (q.get("timeLimitSec", q.get("time_limit_sec")) or
                    q.get("readTimeSec", q.get("read_time_sec")) is not None):
                raise ValueError(f"{label} timing is not allowed on an info page")
            if (not isinstance(page_text, str)
                    or len(page_text.strip()) > 1000
                    or ("text" in q and page_text and not page_text.strip())):
                raise ValueError(f"{label}.text must be 1-1000 characters after trimming")
            if page_text and image:
                raise ValueError(f"{label} info page has text or image, never both")
            if image and (q.get("subtitle") or ""):
                raise ValueError(f"{label} picture page may not have a subtitle")
            options, option_images = [], []
        elif page_text:
            raise ValueError(f"{label}.text is only allowed on info pages")
        sort_answers = q.get("sortAnswers", q.get("sort_answers"))
        if not isinstance(sort_answers, str):
            sort_answers = ""  # defensive: older spaces stored boolean false
        if sort_answers and qtype != "text":
            raise ValueError(f"{label}.sortAnswers is only allowed on text questions")
        read = q.get("readTimeSec", q.get("read_time_sec"))
        time_limit = q.get("timeLimitSec", q.get("time_limit_sec")) or 0
        if qtype in ("scoreboard", "page"):
            read, time_limit = None, 0
        elif read is None:
            if not _is_int(time_limit) or not (time_limit == 0 or 5 <= time_limit <= 600):
                raise ValueError(f"{label}.timeLimitSec must be 0 or 5-600")
        elif not _is_int(read) or not 0 <= read <= 60 or not _is_int(time_limit) or not (time_limit == 0 or 5 <= time_limit <= 600):
            raise ValueError(f"{label} timing must be read 0-60 and answer 0 or 5-600")
        questions.append({"slug": q.get("slug"), "type": qtype, "title": qtitle,
                          "subtitle": q.get("subtitle") or "", "options": options,
                          "answer": answer, "image": image,
                          "optionImages": option_images,
                          "hide_results": bool(q.get("hideResults", q.get("hide_results")))
                          if qtype != "page" else False,
                          "sort_answers": sort_answers,
                          "multiple": multiple, "selectMany": select_many,
                          "wordCloud": word_cloud, "text": page_text,
                          "read_time_sec": read,
                          "time_limit_sec": time_limit})
    return {"title": title, "subtitle": subtitle, "language": language,
            "audience": audience, "code": code, "math": math,
            "ai_moderation": ai_moderation,
            "theme": theme, "questions": questions,
            "picture_refs": collect_picture_refs(questions),
            "logo_ref": theme.get("logo") or ""}


def _render_validated(validated, stem):
    return build_yaml(validated["title"], validated["subtitle"],
                      validated["language"], validated["code"] or None,
                      validated["questions"], audience=validated["audience"],
                      theme=validated["theme"], append_scoreboard=False,
                      math=validated["math"], stem=stem,
                      ai_moderation=validated["ai_moderation"])


def export_yaml(payload, stem=None):
    """Space set -> simple-ars YAML text (picture paths figures/<stem>/...)."""
    validated = _validate_set_payload(payload)
    stem = stem_from_name(validated["title"],
                          stem if stem is not None else payload.get("stem"))
    return _render_validated(validated, stem)


def _set_and_stem(payload):
    """Bundle payloads are {set, stem?}; a bare set is also accepted."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    question_set = payload.get("set") if isinstance(payload.get("set"), dict) else payload
    validated = _validate_set_payload(question_set)
    stem = stem_from_name(validated["title"], payload.get("stem"))
    set_id = question_set.get("id") if isinstance(question_set, dict) else None
    if not payload.get("stem") and isinstance(set_id, int):
        # Unique per set: Chinese-only titles all slugify to ars-set,
        # and same-named sets would overwrite each other on export.
        stem = f"{stem}-{set_id}"
    return validated, stem


def bundle_export(payload):
    """{set, stem?} -> {kind: yaml|zip, filename, yaml|zip_base64}.

    No pictures/logo: plain YAML. Otherwise a zip in exactly the
    upstream layout — root <stem>.yaml + figures/<stem>/... +
    logos/... — with no manifest or metadata entries, so unzipping
    into questions/ works with original simple-ars.
    """
    validated, stem = _set_and_stem(payload)
    yaml_text = _render_validated(validated, stem)
    picture_refs = list(dict.fromkeys(validated["picture_refs"]))
    if not picture_refs and not validated["logo_ref"]:
        return {"kind": "yaml", "filename": f"{stem}.yaml", "yaml": yaml_text}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr(f"{stem}.yaml", yaml_text)
        for ref in picture_refs:
            bundle.write(require_asset_file(ref), asset_relpath(ref, stem))
        if validated["logo_ref"]:
            bundle.write(require_asset_file(validated["logo_ref"], logo=True,
                                            label="theme.logo"),
                         asset_relpath(validated["logo_ref"], stem, logo=True))
    return {"kind": "zip", "filename": f"{stem}.zip",
            "zip_base64": base64.b64encode(buffer.getvalue()).decode()}


def bundle_import(payload):
    """{filename, base64} zip bundle, or {yaml} passthrough -> {set, warnings}.

    Zip: tolerates a single wrapping folder, finds the one .yaml,
    extracts every picture/logo the YAML references — from wherever
    it sits in the zip (figures/, figs/, any folder next to the YAML,
    as original simple-ars allows) — into the asset store (zip-slip
    protection, per-file size caps, magic-byte checks), and parses
    the YAML with the path->asset-ref mapping. Export always writes
    the canonical figures/<stem>/ + logos/ layout.
    """
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if isinstance(payload.get("yaml"), str) and payload["yaml"].strip():
        question_set, warnings = parse_yaml_set(payload["yaml"],
                                                assets=payload.get("assets"))
        return {"set": question_set, "warnings": warnings}
    filename = str(payload.get("filename") or "")
    if filename and not filename.lower().endswith(".zip"):
        raise ValueError("bundle import needs a .zip file (or {yaml} text)")
    try:
        raw = base64.b64decode(payload.get("base64") or "", validate=True)
    except Exception:
        raise ValueError("base64 is not valid")
    if not raw:
        raise ValueError("missing zip data (base64)")
    try:
        bundle = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError("file is not a valid zip bundle")
    entries = []
    for info in bundle.infolist():
        name = info.filename.replace("\\", "/")
        if info.is_dir() or name.startswith("__MACOSX/") or name.endswith("/.DS_Store"):
            continue
        parts = [p for p in name.split("/") if p not in ("", ".")]
        if name.startswith("/") or ".." in parts:
            raise ValueError(f"unsafe path in zip bundle: {info.filename!r}")
        entries.append(("/".join(parts), info))
    if len(entries) > 500:
        raise ValueError("zip bundle has too many files (max 500)")
    if sum(info.file_size for _name, info in entries) > 200 * 1024 * 1024:
        raise ValueError("zip bundle is too large when unzipped (max 200 MB)")
    yaml_entries = [(name, info) for name, info in entries
                    if name.lower().endswith((".yaml", ".yml"))]
    if not yaml_entries:
        raise ValueError("zip bundle contains no .yaml question file")
    if len(yaml_entries) > 1:
        names = ", ".join(name for name, _info in yaml_entries)
        raise ValueError(f"zip bundle must contain exactly one .yaml file (found: {names})")
    yaml_name, yaml_info = yaml_entries[0]
    prefix = yaml_name.rsplit("/", 1)[0] + "/" if "/" in yaml_name else ""
    try:
        yaml_text = bundle.read(yaml_info).decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{yaml_name} is not UTF-8 text")
    # Collect every picture/logo path the YAML references, wherever
    # it lives relative to the YAML (simple-ars allows any folder).
    import yaml as _yaml
    try:
        _data = _yaml.safe_load(yaml_text) or {}
    except Exception:
        _data = {}
    referenced = {}  # normalized rel path -> is_logo
    def _note(path, is_logo):
        if isinstance(path, str) and path.strip() and not path.startswith("asset:"):
            referenced[_normalize_rel_path(path.strip())] = is_logo
    if isinstance(_data, dict):
        _theme = _data.get("theme")
        if isinstance(_theme, dict):
            _note(_theme.get("logo"), True)
        for _q in _data.get("questions") or []:
            if not isinstance(_q, dict):
                continue
            _note(_q.get("image"), False)
            for _opt in _q.get("options") or []:
                if isinstance(_opt, dict):
                    _note(_opt.get("image"), False)
    by_rel = {}
    for name, info in entries:
        rel = name[len(prefix):] if prefix and name.startswith(prefix) else name
        by_rel[_normalize_rel_path(rel)] = (name, info)
    mapping, warnings, created_paths = {}, [], []
    try:
        for rel, is_logo in referenced.items():
            found = by_rel.get(rel)
            if not found:
                continue  # parse_yaml_set reports it missing, by name
            name, info = found
            ext = Path(rel).suffix.lower()
            allowed = LOGO_EXTS if is_logo else PICTURE_EXTS
            limit = LOGO_MAX_BYTES if is_logo else PICTURE_MAX_BYTES
            if ext not in allowed:
                raise ValueError(f"{name}: {'logo' if is_logo else 'picture'} "
                                 f"must be one of {', '.join(allowed)}")
            if info.file_size > limit:
                raise ValueError(f"{name} is too large "
                                 f"(max {limit // (1024 * 1024)} MB)")
            data = bundle.read(info)
            _check_image_bytes(data, ext, name)
            ref, created = store_asset(data, ext)
            if created:
                created_paths.append(asset_path(ref, logo=is_logo))
            mapping[rel] = ref
        for name, _info in entries:
            rel = name[len(prefix):] if prefix and name.startswith(prefix) else name
            if name != yaml_name and _normalize_rel_path(rel) not in referenced:
                warnings.append(f"ignored file in bundle: {name}")
        question_set, parse_warnings = parse_yaml_set(yaml_text, assets=mapping)
    except Exception:
        for path in created_paths:  # failed import leaves no orphans
            path.unlink(missing_ok=True)
        raise
    return {"set": question_set, "warnings": warnings + parse_warnings}


# --- request/status files (the hook interface) ----------------------------

def _write(name, obj):
    TUNNEL_DIR.mkdir(parents=True, exist_ok=True)
    tmp = TUNNEL_DIR / (name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    tmp.rename(TUNNEL_DIR / name)  # atomic: hooks never read a partial file


def _read(name):
    try:
        return json.loads((TUNNEL_DIR / name).read_text(encoding="utf-8"))
    except Exception:
        return None


def tunnel_request(payload):
    title = payload.get("title") or payload.get("name") or "ARS"
    questions = payload.get("questions") or []
    if not questions:
        return {"ok": False, "error": "no questions"}
    math = payload.get("math", False)
    if not isinstance(math, bool):
        return {"ok": False, "error": "math must be true or false"}
    ai_moderation = next((payload[k] for k in
                          ("aiModeration", "ai_moderation", "nameCheck", "name_check")
                          if k in payload), False)
    if not isinstance(ai_moderation, bool):
        return {"ok": False, "error": "aiModeration must be true or false"}
    theme = payload.get("theme") or {}
    # The engine resolves figures/<stem>/ and logos/ relative to the
    # YAML file, which is always tunnel/questions.yaml, so the stem
    # is "questions" and assets materialize under tunnel/.
    stem = "questions"
    try:
        picture_refs = collect_picture_refs(questions)
        logo_ref = theme.get("logo") or "" if isinstance(theme, dict) else ""
        for ref in picture_refs:
            require_asset_file(ref)
        if logo_ref:
            require_asset_file(logo_ref, logo=True, label="theme.logo")
        yaml_text = build_yaml(title, payload.get("subtitle"),
                               payload.get("language") or "zh-TW",
                               payload.get("code"), questions,
                               audience=payload.get("audience") or "named",
                               theme=theme, math=math, stem=stem,
                               ai_moderation=ai_moderation)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    TUNNEL_DIR.mkdir(parents=True, exist_ok=True)
    # Drop the previous session's pictures so stale files never leak
    # into this session (only these two exact directories).
    for stale in (TUNNEL_DIR / "figures" / stem, TUNNEL_DIR / "logos"):
        if stale.is_dir():
            shutil.rmtree(stale)
    materialize_assets(picture_refs, logo_ref, TUNNEL_DIR, stem)
    qpath = TUNNEL_DIR / "questions.yaml"
    qpath.write_text(yaml_text, encoding="utf-8")
    req = {"action": "start", "title": title, "yaml": str(qpath),
           "requested_at": time.time()}
    # Record the start time here, at request receipt — not in the
    # worker, which may never run the start if Stop is pressed within
    # one hook poll. stop() only reports run folders newer than this.
    _write("session-started.json", {"requested_at": req["requested_at"]})
    _write("request.json", req)
    _write("status.json", {"state": "starting", "title": title,
                           "requested_at": req["requested_at"]})
    return {"ok": True, "state": "starting"}


def tunnel_stop():
    _write("request.json", {"action": "stop", "requested_at": time.time()})
    _write("status.json", {"state": "stopping", "requested_at": time.time()})
    return {"ok": True, "state": "stopping"}



def _preserved_proposal(status):
    """Last good proposal carried through generating/error so a failed
    revision never loses it. Accepts a proposal_ready status or one
    already carrying preserved_proposal."""
    if not isinstance(status, dict):
        return None
    if isinstance(status.get("preserved_proposal"), dict) and status["preserved_proposal"].get("proposal_yaml"):
        return status["preserved_proposal"]
    if status.get("proposal_yaml"):
        keys = ("mode", "target_set_id", "target_set_name", "set_name",
                "question_count", "summary", "proposal_yaml", "revision_round",
                "assets")
        return {k: status.get(k) for k in keys}
    return None


def ai_generate(payload):
    prompt = (payload.get("prompt") or "").strip() if isinstance(payload.get("prompt"), str) else ""
    if not prompt:
        return 400, {"error": "prompt required"}
    attachments = payload.get("images") or []
    if not isinstance(attachments, list) or len(attachments) > 4:
        return 400, {"error": "at most 4 attachments"}
    decoded = []
    for img in attachments:
        if not isinstance(img, dict):
            return 400, {"error": "attachment must be an object"}
        ext = {"image/png": ".png", "image/jpeg": ".jpg",
               "image/webp": ".webp", "image/gif": ".gif",
               "application/pdf": ".pdf"}.get(img.get("mime"))
        if not ext:
            return 400, {"error": f"unsupported attachment type: {img.get('mime')}"}
        try:
            raw = base64.b64decode(img.get("base64") or "", validate=True)
        except Exception:
            return 400, {"error": "attachment is not valid base64"}
        limit = 20 * 1024 * 1024 if ext == ".pdf" else 5 * 1024 * 1024
        if len(raw) > limit:
            return 400, {"error": f"attachment too large (max {limit // (1024 * 1024)} MB)"}
        decoded.append((ext, raw))
    images = []
    imgdir = TUNNEL_DIR / "ai-images"
    imgdir.mkdir(parents=True, exist_ok=True)
    for i, (ext, raw) in enumerate(decoded):
        name = f"ai-{int(time.time())}-{i}{ext}"
        (imgdir / name).write_bytes(raw)
        images.append(str(imgdir / name))
    mode = payload.get("mode") or "create"
    if mode not in ("create", "modify"):
        return 400, {"error": "mode must be create or modify"}
    target_set_id = payload.get("target_set_id")
    base_yaml = payload.get("base_yaml") or ""
    if mode == "modify" and (target_set_id is None or not isinstance(base_yaml, str) or not base_yaml.strip()):
        return 400, {"error": "modify requires target_set_id and base_yaml"}
    revision = bool(payload.get("revision"))
    if revision and not (isinstance(base_yaml, str) and base_yaml.strip()):
        return 400, {"error": "revision requires base_yaml (current proposal)"}
    try:
        revision_round = int(payload.get("revision_round") or (2 if revision else 1))
    except (TypeError, ValueError):
        return 400, {"error": "revision_round must be an integer"}
    request = {"prompt": prompt, "images": images, "mode": mode,
               "revision": revision, "revision_round": revision_round,
               "requested_at": time.time()}
    status = {"state": "generating", "mode": mode, "revision": revision,
              "revision_round": revision_round,
              "requested_at": request["requested_at"]}
    if base_yaml:
        # create revision: base is the current proposal; modify (first
        # or later round): base is the target set / current proposal
        request["base_yaml"] = base_yaml
    assets = payload.get("assets")
    if assets is not None:
        if not isinstance(assets, list) or not all(
                isinstance(a, dict) and isinstance(a.get("path"), str)
                and isinstance(a.get("asset_ref"), str) for a in assets):
            return 400, {"error": "assets must be [{path, asset_ref}]"}
        # pictures already in the asset store that base_yaml references;
        # worker carries them into the proposal unchanged unless revised
        request["assets"] = assets
    if mode == "modify":
        request.update({"target_set_id": target_set_id,
                        "target_set_name": payload.get("target_set_name") or ""})
        status.update({"target_set_id": target_set_id,
                       "target_set_name": payload.get("target_set_name") or ""})
    if revision:
        preserved = _preserved_proposal(_read("ai-status.json") or {})
        if preserved:
            status["preserved_proposal"] = preserved
    _write("ai-request.json", request)
    _write("ai-status.json", status)
    return 200, {"ok": True, "state": "generating"}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, code, raw, content_type):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > _MAX_BODY_BYTES:
            raise ValueError("request body too large")
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw or b"{}")

    def do_GET(self):
        try:
            if self.path == "/healthz":
                return self._send(200, {"ok": True})
            if self.path == "/version":
                return self._send(200, {"version": engine_version(), **tunnel_info()})
            if self.path == "/tunnel/status":
                status = _read("status.json") or {"state": "idle"}
                return self._send(200, {**tunnel_info(), **status})
            if self.path == "/ai/status":
                status = _read("ai-status.json") or {"state": "idle"}
                # A proposal with pictures carries assets:
                # [{path, asset_ref}] mapping YAML paths to store refs.
                if status.get("state") == "proposal_ready" and status.get("proposal_yaml"):
                    try:
                        # AI proposal: absent ai_moderation is the space
                        # default false, not the import default true.
                        proposal_set, warnings = parse_yaml_set(
                            status["proposal_yaml"], assets=status.get("assets"),
                            ai_moderation_default=False)
                        status = {**status, "proposal_set": proposal_set,
                                  "warnings": warnings}
                    except ValueError as e:
                        status = {**status, "state": "error",
                                  "error": f"invalid proposal YAML: {e}"}
                preserved = _preserved_proposal(status)
                if preserved and status.get("state") in ("generating", "error"):
                    status = {**status, "preserved_proposal": preserved}
                    try:
                        pset, pwarn = parse_yaml_set(
                            preserved["proposal_yaml"],
                            assets=preserved.get("assets") or status.get("assets"),
                            ai_moderation_default=False)
                        status["preserved_proposal_set"] = pset
                        status["preserved_warnings"] = pwarn
                    except ValueError:
                        pass
                return self._send(200, status)
            asset_match = re.fullmatch(
                r"/assets/([0-9a-f]{64})(\.(?:png|jpg|jpeg|webp|svg))",
                urlparse(self.path).path)
            if asset_match:
                # Localhost only (loopback bind); regex + containment
                # keep this inside the asset store.
                path = (ASSETS_DIR / "".join(asset_match.groups())).resolve()
                if path.parent != ASSETS_DIR.resolve() or not path.is_file():
                    return self._send(404, {"error": "asset not found"})
                return self._send_bytes(200, path.read_bytes(),
                                        _EXT_MIME[asset_match.group(2)])
            if self.path.startswith("/tunnel/download"):
                # Kept for completeness; the Muse space webview blocks blob
                # downloads, so report/zip are normally delivered in chat
                # via /tunnel/send-files instead.
                kind = parse_qs(urlparse(self.path).query).get("kind", [""])[0]
                status = _read("status.json") or {}
                target = status.get("report" if kind == "report" else "export")
                if not target:
                    return self._send(404, {"error": "no file"})
                path = Path(target).resolve()
                if not (path.is_relative_to((WORKDIR / "exports").resolve())
                        or path.is_relative_to((WORKDIR / "runs").resolve())):
                    return self._send(403, {"error": "forbidden"})
                if not path.is_file():
                    return self._send(404, {"error": "missing"})
                return self._send(200, {"filename": path.name,
                                        "base64": base64.b64encode(path.read_bytes()).decode()})
            return self._send(404, {"error": "not_found"})
        except Exception as e:
            return self._send(500, {"error": repr(e)})

    def do_POST(self):
        try:
            payload = self._body()
            if self.path == "/yaml/send":
                if not isinstance(payload.get("yaml"), str) or not payload["yaml"].strip():
                    return self._send(400, {"error": "yaml required"})
                # Basename only, and strip leading dots/spaces so a name
                # like ../evil cannot become a hidden ..evil.yaml.
                name = str(payload.get("filename") or "questions.yaml").replace("\\", "/")
                name = name.rsplit("/", 1)[-1].strip().lstrip(". ").strip()
                if not name:
                    name = "questions.yaml"
                if not name.lower().endswith((".yaml", ".yml")):
                    name += ".yaml"
                outdir = WORKDIR / "exports"; outdir.mkdir(exist_ok=True)
                path = outdir / name
                path.write_text(payload.get("yaml") or "", encoding="utf-8")
                _write("notify.json", {"action": "send-files",
                    "yaml": str(path), "requested_at": time.time()})
                return self._send(200, {"ok": True, "filename": name})
            if self.path == "/tunnel/request":
                return self._send(200, tunnel_request(payload))
            if self.path == "/tunnel/stop":
                return self._send(200, tunnel_stop())
            if self.path == "/tunnel/status":
                # worker reports session state (running/error/idle+files)
                _write("status.json", payload)
                return self._send(200, {"ok": True})
            if self.path == "/tunnel/send-files":
                status = _read("status.json") or {}
                if not status.get("report") and not status.get("export"):
                    return self._send(404, {"error": "no files"})
                notify = {"action": "send-files",
                          "report": status.get("report"),
                          "export": status.get("export"),
                          "requested_at": time.time()}
                # Carry why there is no PDF (no votes / report error) so
                # the delivery message can say it plainly on resend too.
                for key in ("report_error", "report_skipped_reason"):
                    if status.get(key):
                        notify[key] = status[key]
                _write("notify.json", notify)
                return self._send(200, {"ok": True})
            if self.path == "/yaml/export":
                try:
                    return self._send(200, {"yaml": export_yaml(payload)})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if self.path == "/yaml/import":
                try:
                    question_set, warnings = parse_yaml_set(
                        payload.get("yaml") or "", assets=payload.get("assets"))
                    return self._send(200, {"set": question_set, "warnings": warnings})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if self.path == "/samples/add":
                try:
                    return self._send(200, samples_add(
                        payload.get("language") or "zh-TW",
                        payload.get("existing_titles") or ()))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if self.path == "/bundle/export":
                try:
                    return self._send(200, bundle_export(payload))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if self.path == "/bundle/import":
                try:
                    return self._send(200, bundle_import(payload))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if self.path == "/bundle/send":
                try:
                    result = bundle_export(payload)
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                outdir = WORKDIR / "exports"; outdir.mkdir(exist_ok=True)
                path = outdir / result["filename"]
                if path.exists():  # never overwrite an earlier export
                    path = outdir / f"{path.stem}-{int(time.time())}{path.suffix}"
                if result["kind"] == "yaml":
                    path.write_text(result["yaml"], encoding="utf-8")
                else:
                    path.write_bytes(base64.b64decode(result["zip_base64"]))
                notify = {"action": "send-files", "bundle": str(path),
                          "kind": result["kind"],
                          "filename": result["filename"],
                          "requested_at": time.time()}
                # No legacy report/export alias: a question-set bundle
                # must never be mistaken for class results. Workers
                # read bundle+kind.
                _write("notify.json", notify)
                return self._send(200, {"ok": True, "kind": result["kind"],
                                        "filename": result["filename"]})
            if self.path == "/assets":
                try:
                    return self._send(200, upload_asset(payload))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if self.path == "/assets/get":
                ref = payload.get("asset_ref") or ""
                try:
                    _digest, ext = parse_asset_ref(ref, logo=True,
                                                   label="asset_ref")
                    path = asset_path(ref, logo=True, label="asset_ref")
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                if not path.is_file():
                    return self._send(404, {"error": "asset not found"})
                return self._send(200, {
                    "mime": _EXT_MIME[ext],
                    "base64": base64.b64encode(path.read_bytes()).decode()})
            if self.path == "/ai/generate":
                code, obj = ai_generate(payload)
                return self._send(code, obj)
            if self.path == "/ai/status":
                # worker reports generation result (proposal_ready/error);
                # it must never import/apply the proposal itself. On
                # error, preserve the last good proposal (and mode/target)
                # so the teacher can still accept it or retry.
                if payload.get("state") == "error":
                    preserved = _preserved_proposal(_read("ai-status.json") or {})
                    if preserved:
                        payload = {**payload, "preserved_proposal": preserved}
                        for k in ("mode", "target_set_id", "target_set_name"):
                            if payload.get(k) is None:
                                payload[k] = preserved.get(k)
                _write("ai-status.json", payload)
                return self._send(200, {"ok": True})
            if self.path == "/ai/discard":
                _write("ai-status.json", {"state": "idle",
                                          "discarded_at": time.time()})
                return self._send(200, {"ok": True, "state": "idle"})
            return self._send(404, {"error": "not_found"})
        except ValueError as e:  # invalid JSON / oversized body
            return self._send(400, {"error": str(e)})
        except Exception as e:
            log("request error", self.path, repr(e))
            return self._send(500, {"error": repr(e)})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    WORKDIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", RELAY_PORT), Handler)
    log(f"relay listening on 127.0.0.1:{RELAY_PORT}, workdir {WORKDIR}")
    server.serve_forever()
