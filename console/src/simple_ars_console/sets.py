"""Question sets kept as simple-ars YAML folders in the data folder, checked with the core's own rules."""
from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from simple_ars.pictures import PagePictures, PictureStore, sniff
from simple_ars.questions import QuestionFileError, parse_questions

KEEP_BACKUPS = 20
_STEM = re.compile(r"[a-z0-9][a-z0-9-]*")  # a set's folder name, and its YAML file's name without .yaml


class SetLocked(Exception):
    """The set is being used by a running class."""


@dataclass
class CheckResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pictures: str | None = None


@dataclass
class SetSummary:
    stem: str
    title: str
    questions: int  # choice and text items only, as the core counts them
    language: str
    audience: str
    modified: float
    scoreboards: int = 0
    pages: int = 0


def item_counts(questions) -> tuple[int, int, int]:
    """(questions, scoreboards, info pages) in a set's raw `questions` list; like the core's --check line,
    only choice and text items are questions."""
    types = [q.get("type") for q in questions if isinstance(q, dict)] if isinstance(questions, list) else []
    return (sum(t in ("choice", "text") for t in types), types.count("scoreboard"), types.count("page"))


def slugify(title: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-") or "set"
    stem, n = base, 2
    while stem in taken:
        stem = f"{base}-{n}"
        n += 1
    return stem


def has_comments(text: str) -> bool:
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            return True
        quote = ""
        for i, ch in enumerate(line):
            if quote:
                if ch == quote:
                    quote = ""
            elif ch in "\"'":
                quote = ch
            elif ch == "#" and i > 0 and line[i - 1] in " \t":
                return True
    return False


def picture_values(data) -> list[tuple[str, object]]:
    """Every picture value in a set: (where, value), for question and option images and the theme logo."""
    found: list[tuple[str, object]] = []
    if not isinstance(data, dict):
        return found
    theme = data.get("theme")
    if isinstance(theme, dict) and "logo" in theme:
        found.append(("theme: logo", theme["logo"]))
    questions = data.get("questions")
    for i, q in enumerate(questions if isinstance(questions, list) else [], 1):
        if not isinstance(q, dict):
            continue
        label = f"question {i}"
        if "image" in q:
            found.append((f"{label}: image", q["image"]))
        options = q.get("options")
        for j, opt in enumerate(options if isinstance(options, list) else [], 1):
            if isinstance(opt, dict) and "image" in opt:
                found.append((f"{label}: option {j} image", opt["image"]))
    return found


def _outside_folder(value: str) -> bool:
    v = value.strip()
    return (v.startswith(("/", "~", "\\")) or "\\" in v or ":" in v
            or ".." in v.replace("\\", "/").split("/"))


def picture_path_errors(data) -> list[str]:
    """Picture paths must stay inside the set's own folder (the core would also accept absolute paths)."""
    errors = []
    for where, value in picture_values(data):
        if isinstance(value, str) and _outside_folder(value):
            errors.append(f"{where}: picture paths must be inside the set's folder (figures/... or logos/...)")
    return errors


def check_text(text: str, base_dir: Path) -> CheckResult:
    """The same steps as the engine's `simple-ars --check`, plus: pictures only from the set's own folder."""
    try:
        loaded = yaml.safe_load(text)
    except yaml.YAMLError:
        loaded = None  # the core reports the YAML error
    path_errors = picture_path_errors(loaded)
    if path_errors:
        return CheckResult(False, errors=path_errors)
    try:
        qfile, warnings = parse_questions(text, base_dir)
    except QuestionFileError as e:
        return CheckResult(False, errors=list(e.errors))
    pictures, picture_warnings = PictureStore.load(qfile.questions, base_dir)
    page_pictures, page_picture_warnings = PagePictures.load(qfile.questions, base_dir)
    if pictures.errors or page_pictures.errors:
        return CheckResult(False, errors=[*pictures.errors, *page_pictures.errors])
    line, total_warnings = pictures.summary(base_dir)
    lines = "\n".join(x for x in (line, page_pictures.summary()) if x)
    return CheckResult(True, warnings=[*warnings, *picture_warnings, *total_warnings, *page_picture_warnings],
                       pictures=lines or None)


def migrate_text(text: str) -> str:
    """Sets written before the core renamed its keys: `select: many` is `multiple: true` and `name_check` is
    `ai_moderation`. Only those keys and values change, found through the YAML parser (so text inside a block
    scalar is never touched); comments, order and line endings stay. A `select` with any other value stays, so
    the core reports it."""
    try:
        root = yaml.compose(text)
    except yaml.YAMLError:
        return text
    if not isinstance(root, yaml.MappingNode):
        return text
    edits: list[tuple[int, int, str]] = []  # (start, end, replacement) in characters of `text`

    def scalar(node, value=None):
        return isinstance(node, yaml.ScalarNode) and (value is None or node.value == value)

    names = {k.value for k, _ in root.value if scalar(k)}
    for k, v in root.value:
        if scalar(k, "name_check") and "ai_moderation" not in names:
            edits.append((k.start_mark.index, k.end_mark.index, "ai_moderation"))
        if scalar(k, "questions") and isinstance(v, yaml.SequenceNode):
            for q in v.value:
                if not isinstance(q, yaml.MappingNode):
                    continue
                for qk, qv in q.value:
                    if scalar(qk, "select") and scalar(qv, "many"):
                        edits.append((qk.start_mark.index, qk.end_mark.index, "multiple"))
                        edits.append((qv.start_mark.index, qv.end_mark.index, "true"))
    for start, end, repl in sorted(edits, reverse=True):
        text = text[:start] + repl + text[end:]
    return text


def set_yaml(data: dict) -> str:
    """The YAML text the store writes for a set (the session code always stays a string)."""
    data = dict(data)
    if "code" in data and data["code"] is not None:
        data["code"] = _Quoted(str(data["code"]))
    return yaml.dump(data, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000)


def _safe_name(name: str, ext: str) -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "-", Path(name.replace("\\", "/")).stem).strip("-")[:60]
    return f"{base or 'picture'}.{ext}"


class SetStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._locked: set[str] = set()

    @property
    def _sets(self) -> Path:
        return self.root / "sets"

    def _dir(self, stem: str) -> Path:
        if not _STEM.fullmatch(stem):
            raise KeyError(stem)
        return self._sets / stem

    def yaml_path(self, stem: str) -> Path:
        return self._dir(stem) / f"{stem}.yaml"

    def _stems(self) -> set[str]:
        """Folders that can be sets: other folders a teacher puts in sets/ (any other name) are left alone."""
        if not self._sets.is_dir():
            return set()
        return {p.name for p in self._sets.iterdir() if p.is_dir() and _STEM.fullmatch(p.name)}

    def _taken(self) -> set[str]:
        """Every name already in sets/, in lower case (a new set must not land in a stray `Quiz` folder)."""
        return {p.name.lower() for p in self._sets.iterdir()} if self._sets.is_dir() else set()

    def list(self) -> list[SetSummary]:
        out = []
        for stem in sorted(self._stems()):
            path = self.yaml_path(stem)
            if not path.is_file():
                continue
            try:
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            except (yaml.YAMLError, UnicodeDecodeError):
                data = {}
            if not isinstance(data, dict):
                data = {}
            n_questions, n_scoreboards, n_pages = item_counts(data.get("questions"))
            out.append(SetSummary(stem, str(data.get("title") or stem), n_questions,
                                  str(data.get("language", "bilingual")), str(data.get("audience", "anonymous")),
                                  path.stat().st_mtime, n_scoreboards, n_pages))
        return out

    def get(self, stem: str) -> dict:
        self.migrate(stem)
        data = yaml.safe_load(self.yaml_path(stem).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}

    def migrate(self, stem: str) -> None:
        """Rewrite the old key names in the file on disk, so the core can read it too."""
        path = self.yaml_path(stem)
        try:
            text = path.read_bytes().decode("utf-8")
            new = migrate_text(text)
            if new != text:
                tmp = path.with_suffix(".yaml.tmp")
                tmp.write_bytes(new.encode("utf-8"))
                tmp.replace(path)
        except (OSError, UnicodeDecodeError):
            pass

    def _write(self, stem: str, data: dict) -> None:
        text = set_yaml(data)
        path = self.yaml_path(stem)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".yaml.tmp")
        tmp.write_text(text, encoding="utf-8", newline="")  # LF on Windows too
        tmp.replace(path)

    def create(self, title: str, language: str) -> str:
        stem = slugify(title, self._taken())
        self._write(stem, {
            "title": title, "language": language,
            "questions": [{"id": "q1", "type": "choice", "title": "Question 1", "options": ["Yes", "No"]}],
        })
        return stem

    def _refuse_if_locked(self, stem: str) -> None:
        if self.locked(stem):
            raise SetLocked(stem)

    def _backup(self, stem: str) -> None:
        path = self.yaml_path(stem)
        if not path.is_file():
            return
        folder = self.root / "backups" / stem
        folder.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000_000:09d}"
        shutil.copy2(path, folder / f"{ts}.yaml")
        for old in sorted(folder.glob("*.yaml"))[:-KEEP_BACKUPS]:
            old.unlink()

    def save(self, stem: str, data: dict) -> CheckResult:
        self._refuse_if_locked(stem)
        self._backup(stem)
        self._write(stem, data)
        return self.check(stem)

    def duplicate(self, stem: str) -> str:
        title = f"{self.get(stem).get('title', stem)} copy"
        new = slugify(title, self._taken())
        shutil.copytree(self._dir(stem), self._dir(new))
        (self._dir(new) / f"{stem}.yaml").rename(self.yaml_path(new))
        figures = self._dir(new) / "figures" / stem
        if figures.is_dir():
            figures.rename(figures.with_name(new))
        data = self.get(new)
        data["title"] = title
        self._rewrite_figure_paths(data, stem, new)
        self._write(new, data)
        return new

    @staticmethod
    def _rewrite_figure_paths(node, old: str, new: str):
        if isinstance(node, dict):
            for k, v in node.items():
                node[k] = SetStore._rewrite_figure_paths(v, old, new)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                node[i] = SetStore._rewrite_figure_paths(v, old, new)
        elif isinstance(node, str) and node.startswith(f"figures/{old}/"):
            return f"figures/{new}/" + node[len(f"figures/{old}/"):]
        return node

    def delete(self, stem: str) -> None:
        self._refuse_if_locked(stem)
        target = self.root / "backups" / stem / f"deleted-{time.strftime('%Y%m%d-%H%M%S')}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(self._dir(stem)), str(target))

    def add_picture(self, stem: str, name: str, raw: bytes) -> str:
        self._refuse_if_locked(stem)
        seen = sniff(raw)
        if seen is None:
            raise ValueError("only PNG and JPEG pictures are accepted")
        ext = "png" if seen[0] == "png" else "jpg"
        folder = self._dir(stem) / "figures" / stem
        folder.mkdir(parents=True, exist_ok=True)
        safe = _safe_name(name, ext)
        base, n = safe[: -len(ext) - 1], 2
        while (folder / safe).exists():
            safe = f"{base}-{n}.{ext}"
            n += 1
        (folder / safe).write_bytes(raw)
        return f"figures/{stem}/{safe}"

    def check(self, stem: str) -> CheckResult:
        path = self.yaml_path(stem)
        self.migrate(stem)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            return CheckResult(False, errors=[f"cannot read {path.name}: {e}"])
        return check_text(text, path.parent)

    def lock(self, stem: str) -> None:
        self._locked.add(stem)

    def unlock(self, stem: str) -> None:
        self._locked.discard(stem)

    def locked(self, stem: str) -> bool:
        return stem in self._locked


class _Quoted(str):
    pass


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(_Quoted, lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", str(v), style='"'))
