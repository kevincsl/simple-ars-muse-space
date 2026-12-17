"""Question sets kept as simple-ars YAML folders in the data folder, checked with the core's own rules."""
from __future__ import annotations

import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from simple_ars.pictures import PagePictures, PictureStore, sniff
from simple_ars.questions import QuestionFileError, parse_questions

from . import setpaths, trash

KEEP_BACKUPS = 20
SET_ENDINGS = (".yaml", ".yml")  # in this order: name.yaml wins over name.yml
SAME_NAME = "same name as another set"


class SetLocked(Exception):
    """The set is being used by a running class."""


class SetChanged(Exception):
    """The set's file was changed on disk since the editor loaded it."""


@dataclass
class CheckResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pictures: str | None = None


@dataclass
class SetSummary:
    stem: str  # the set's id (the API keeps the field name)
    title: str
    questions: int  # choice and text items only, as the core counts them
    language: str
    audience: str
    modified: float
    scoreboards: int = 0
    pages: int = 0
    name: str = ""  # file name without the ending (`stem` holds the id)
    folder: str = ""
    problem: str | None = None  # why the file cannot be used as it is (unreadable, invalid, same name)


@dataclass
class FolderEntry:
    name: str
    path: str
    sets: int  # set files directly inside, from the folder listing alone


@dataclass
class FolderListing:
    path: str
    folders: list[FolderEntry]
    sets: list[SetSummary]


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
    """Question sets are `.yaml`/`.yml` files in a folder tree below `sets_dir` (the core's `questions/` layout:
    pictures in `figures/<file name>/`, logos in `logos/`, next to the set file). A set's id is its path below
    `sets_dir` without the ending, with `/` between parts, for example `生物/2026 秋/midterm`."""

    def __init__(self, root: Path, sets_dir: Path | None = None):
        self.root = Path(root)
        self.sets_dir = Path(sets_dir) if sets_dir is not None else self.root / "sets"
        self._locked: set[str] = set()

    def available(self) -> bool:
        return self.sets_dir.is_dir()

    # --- paths -------------------------------------------------------------------------------------------

    def _folder(self, folder: str) -> Path:
        return setpaths.resolve(self.sets_dir, folder)

    def _base(self, set_id: str) -> Path:
        """The set's path without its ending; KeyError for an id that is not safe."""
        if not set_id:
            raise KeyError(set_id)
        return setpaths.resolve(self.sets_dir, set_id)

    def yaml_path(self, set_id: str) -> Path:
        base = self._base(set_id)
        for ext in SET_ENDINGS:
            path = base.parent / (base.name + ext)
            if path.is_file():
                return path
        raise KeyError(set_id)

    @staticmethod
    def _scan(folder: Path) -> tuple[list[str], list[str]]:
        """One directory listing: (set file names, subfolder names). Names starting with ".", `figures`,
        `logos` and names the console could not use as an id are left out."""
        files: list[str] = []
        dirs: list[str] = []
        try:
            entries = os.scandir(folder)
        except OSError:
            return files, dirs
        with entries:
            for e in entries:
                if e.name.startswith("."):
                    continue
                try:
                    if e.is_dir():
                        if setpaths.name_problem(e.name) is None:
                            dirs.append(e.name)
                    elif e.is_file():
                        stem, ext = os.path.splitext(e.name)
                        if ext in SET_ENDINGS and setpaths.name_problem(stem) is None:
                            files.append(e.name)
                except OSError:
                    continue
        files.sort(key=lambda n: (os.path.splitext(n)[0].casefold(), os.path.splitext(n)[0],
                                  SET_ENDINGS.index(os.path.splitext(n)[1])))
        dirs.sort(key=lambda n: (n.casefold(), n))
        return files, dirs

    def _taken(self, folder: Path) -> set[str]:
        """Names a new set file in this folder must not take: other sets and existing picture folders."""
        files, _ = self._scan(folder)
        taken = {os.path.splitext(n)[0] for n in files}
        figures = folder / "figures"
        if figures.is_dir():
            taken |= {p.name for p in figures.iterdir()}
        return taken

    def all_sets(self) -> list[str]:
        """Every set id in the tree, from directory listings only (no file is read)."""
        out: list[str] = []

        def walk(folder: str) -> None:
            files, dirs = self._scan(self._folder(folder))
            seen: set[str] = set()
            for n in files:
                stem = os.path.splitext(n)[0]
                if stem.casefold() not in seen:
                    seen.add(stem.casefold())
                    out.append(setpaths.join(folder, stem))
            for d in dirs:
                walk(setpaths.join(folder, d))

        walk("")
        return sorted(out)

    def folders(self) -> list[str]:
        """Every folder path in the tree, sorted, "" (the question sets folder itself) first."""
        out: list[str] = []

        def walk(folder: str) -> None:
            for d in self._scan(self._folder(folder))[1]:
                path = setpaths.join(folder, d)
                out.append(path)
                walk(path)

        walk("")
        return ["", *sorted(out)]

    # --- reading -----------------------------------------------------------------------------------------

    @staticmethod
    def _summary(path: Path, set_id: str, problem: str | None = None) -> SetSummary:
        folder, name = setpaths.split_id(set_id)
        data: dict = {}
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            text = None
            problem = problem or f"cannot read {path.name}: {e}"
        if text is not None:
            try:
                loaded = yaml.safe_load(text)
                data = loaded if isinstance(loaded, dict) else {}
            except yaml.YAMLError:
                pass
            if problem is None:
                try:
                    parse_questions(text, None)  # no picture or logo files are opened
                except QuestionFileError as e:
                    problem = e.errors[0] if e.errors else "not a valid question file"
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = 0.0
        n_questions, n_scoreboards, n_pages = item_counts(data.get("questions"))
        return SetSummary(set_id, str(data.get("title") or name), n_questions,
                          str(data.get("language", "bilingual")), str(data.get("audience", "anonymous")),
                          mtime, n_scoreboards, n_pages, name=name, folder=folder, problem=problem)

    def listing(self, folder: str) -> FolderListing:
        """One folder: its subfolders (with how many sets are directly inside each, from the listing alone)
        and its sets. Only this folder's set files are read."""
        path = self._folder(folder)
        if not path.is_dir():
            raise KeyError(folder)
        files, dirs = self._scan(path)
        folders = [FolderEntry(d, setpaths.join(folder, d), len(self._scan(path / d)[0])) for d in dirs]
        sets: list[SetSummary] = []
        seen: set[str] = set()
        for n in files:
            stem = os.path.splitext(n)[0]
            problem = SAME_NAME if stem.casefold() in seen else None
            seen.add(stem.casefold())
            sets.append(self._summary(path / n, setpaths.join(folder, stem), problem))
        return FolderListing(folder, folders, sets)

    def list(self) -> list[SetSummary]:
        # transitional: removed in Task 6 (reads every set file in the tree)
        return [self._summary(self.yaml_path(sid), sid) for sid in self.all_sets()]

    def get(self, set_id: str) -> dict:
        data = yaml.safe_load(self.yaml_path(set_id).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}

    def modified(self, set_id: str) -> float:
        return self.yaml_path(set_id).stat().st_mtime

    # --- writing -----------------------------------------------------------------------------------------

    def _write(self, set_id: str, data: dict) -> None:
        """Write atomically with LF line endings; a new set gets a `.yaml` file."""
        try:
            path = self.yaml_path(set_id)
        except KeyError:
            base = self._base(set_id)
            path = base.parent / (base.name + ".yaml")
        tmp = path.parent / f".{path.name}.tmp"  # starts with "." so it is never listed as a set
        tmp.write_text(set_yaml(data), encoding="utf-8", newline="")  # LF on Windows too
        tmp.replace(path)

    def create(self, title: str, language: str, folder: str = "") -> str:
        path = self._folder(folder)
        if not path.is_dir():
            raise KeyError(folder)
        set_id = setpaths.join(folder, setpaths.unique(setpaths.title_name(title), self._taken(path)))
        self._write(set_id, {
            "title": title, "language": language,
            "questions": [{"id": "q1", "type": "choice", "title": "Question 1", "options": ["Yes", "No"]}],
        })
        return set_id

    def _refuse_if_locked(self, set_id: str) -> None:
        if self.locked(set_id):
            raise SetLocked(set_id)

    def _backup(self, set_id: str) -> None:
        try:
            path = self.yaml_path(set_id)
        except KeyError:
            return
        folder = self.root.joinpath("backups", *set_id.split("/"))
        folder.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000_000:09d}"
        shutil.copy2(path, folder / f"{ts}.yaml")
        for old in sorted(folder.glob("*.yaml"))[:-KEEP_BACKUPS]:
            old.unlink()

    def save(self, set_id: str, data: dict, expected: float | None = None) -> CheckResult:
        """Save a set. With `expected` (the modified time the editor loaded), refuse with SetChanged when the
        file was changed on disk since then; without it, save anyway."""
        self._refuse_if_locked(set_id)
        if expected is not None and self.modified(set_id) != expected:
            raise SetChanged(set_id)
        self._backup(set_id)
        self._write(set_id, data)
        return self.check(set_id)

    def duplicate(self, set_id: str) -> str:
        """A copy in the same folder, named after the new title, with its own `figures/<name>/`."""
        folder, name = setpaths.split_id(set_id)
        data = self.get(set_id)
        title = f"{data.get('title', name)} copy"
        parent = self.yaml_path(set_id).parent
        new = setpaths.unique(setpaths.title_name(title), self._taken(parent))
        figures = parent / "figures" / name
        if figures.is_dir():
            shutil.copytree(figures, parent / "figures" / new)
        data["title"] = title
        self._rewrite_figure_paths(data, name, new)
        new_id = setpaths.join(folder, new)
        self._write(new_id, data)
        return new_id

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

    def delete(self, set_id: str) -> None:
        """Move the set's file, then its own `figures/<name>/` folder, to the system's trash."""
        self._refuse_if_locked(set_id)
        path = self.yaml_path(set_id)
        figures = path.parent / "figures" / setpaths.split_id(set_id)[1]
        trash.move(path)
        if figures.is_dir():
            trash.move(figures)

    def discard(self, set_id: str) -> None:
        """Remove a set the console has just made and never shown (a failed AI accept). Not the teacher's delete."""
        try:
            path = self.yaml_path(set_id)
        except KeyError:
            return
        path.unlink(missing_ok=True)
        shutil.rmtree(path.parent / "figures" / setpaths.split_id(set_id)[1], ignore_errors=True)

    def add_picture(self, set_id: str, name: str, raw: bytes) -> str:
        """Write a picture into `figures/<file name>/` next to the set file; returns its path as written in the file."""
        self._refuse_if_locked(set_id)
        seen = sniff(raw)
        if seen is None:
            raise ValueError("only PNG and JPEG pictures are accepted")
        ext = "png" if seen[0] == "png" else "jpg"
        set_name = setpaths.split_id(set_id)[1]
        folder = self.yaml_path(set_id).parent / "figures" / set_name
        folder.mkdir(parents=True, exist_ok=True)
        safe = _safe_name(name, ext)
        base, n = safe[: -len(ext) - 1], 2
        while (folder / safe).exists():
            safe = f"{base}-{n}.{ext}"
            n += 1
        (folder / safe).write_bytes(raw)
        return f"figures/{set_name}/{safe}"

    def check(self, set_id: str) -> CheckResult:
        path = self.yaml_path(set_id)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            return CheckResult(False, errors=[f"cannot read {path.name}: {e}"])
        return check_text(text, path.parent)

    # --- class locks -------------------------------------------------------------------------------------

    def lock(self, set_id: str) -> None:
        self._locked.add(set_id)

    def unlock(self, set_id: str) -> None:
        self._locked.discard(set_id)

    def locked(self, set_id: str) -> bool:
        return set_id in self._locked

    def folder_locked(self, folder: str) -> bool:
        """A set inside this folder (at any depth) is in use in class. The question sets folder itself never is."""
        if not folder:
            return False
        return any(sid.startswith(folder + "/") for sid in self._locked)


class _Quoted(str):
    pass


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(_Quoted, lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", str(v), style='"'))
