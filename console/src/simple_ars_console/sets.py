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

_TITLE_LINE = re.compile(rb"^title:[ \t]*(.*?)[ \t]*\r?$", re.M)  # a top-level `title:` line

KEEP_BACKUPS = 20
SET_ENDINGS = (".yaml", ".yml")  # in this order: name.yaml wins over name.yml; matched without case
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
    sets_total: int = 0  # set files at any depth inside, from folder listings alone (links skipped)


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
        self._titles: dict[str, tuple[tuple[int, int], str]] = {}  # set id -> ((mtime_ns, size), title)

    def available(self) -> bool:
        return self.sets_dir.is_dir()

    # --- paths -------------------------------------------------------------------------------------------

    def _folder(self, folder: str) -> Path:
        return setpaths.resolve(self.sets_dir, folder)

    @staticmethod
    def _entry(folder: Path, name: str, is_dir: bool) -> str | None:
        """The real spelling of `name` in `folder`, matched without case (as macOS and Windows do); the exact
        spelling wins when both exist (case-sensitive file systems)."""
        try:
            names = os.listdir(folder)
        except OSError:
            return None
        hits = sorted((n for n in names if n.casefold() == name.casefold()), key=lambda n: n != name)
        for n in hits:
            p = folder / n
            if setpaths.is_link(p):
                continue
            if p.is_dir() if is_dir else p.is_file():
                return n
        return None

    def _open_folder(self, folder: str) -> tuple[Path, str]:
        """An existing folder by its path, with its real spelling; KeyError when unsafe or missing."""
        setpaths.resolve(self.sets_dir, folder)
        path, parts = self.sets_dir, []
        for part in folder.split("/") if folder else []:
            n = self._entry(path, part, True)
            if n is None:
                raise KeyError(folder)
            path, parts = path / n, [*parts, n]
        if not path.is_dir():
            raise KeyError(folder)
        return path, "/".join(parts)

    def _locate(self, set_id: str) -> tuple[Path, str, bool]:
        """(file, id as spelled on disk, exact) for a set id. `name` finds name.yaml, else name.yml; an id whose
        last part ends in .yaml/.yml (the second of two same-named files) names that exact file (exact=True).
        KeyError when the id is unsafe or no such set exists."""
        if not set_id:
            raise KeyError(set_id)
        setpaths.resolve(self.sets_dir, set_id)
        folder, last = setpaths.split_id(set_id)
        try:
            path, canon = self._open_folder(folder)
        except KeyError:
            raise KeyError(set_id) from None
        for ext in SET_ENDINGS:  # endings match without case (`Quiz.YAML`); the id keeps the name as on disk
            n = self._entry(path, last + ext, False)
            if n is not None and n.casefold().endswith(ext):
                return path / n, setpaths.join(canon, n[: -len(ext)]), False
        if last.casefold().endswith(SET_ENDINGS):
            n = self._entry(path, last, False)
            if n is not None and n.casefold().endswith(SET_ENDINGS):
                return path / n, setpaths.join(canon, n), True
        raise KeyError(set_id)

    def yaml_path(self, set_id: str) -> Path:
        return self._locate(set_id)[0]

    @staticmethod
    def _scan(folder: Path) -> tuple[list[str], list[str]]:
        """One directory listing: (set file names, subfolder names). Names starting with ".", `figures`,
        `logos`, links (symlinks and junctions: never listed or followed) and names the console never follows (":"
        or control characters) are left out; a name the console would not give (trailing space, CON, ...) is kept
        and listed with a note."""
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
                    if setpaths.is_link(e):
                        continue
                    if e.is_dir():
                        if not setpaths.unsafe_part(e.name):
                            dirs.append(e.name)
                    elif e.is_file():
                        stem, ext = os.path.splitext(e.name)
                        if ext.casefold() in SET_ENDINGS and not setpaths.unsafe_part(stem):
                            files.append(e.name)
                except OSError:
                    continue
        files.sort(key=lambda n: (os.path.splitext(n)[0].casefold(), os.path.splitext(n)[0],
                                  SET_ENDINGS.index(os.path.splitext(n)[1].casefold()), n))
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
        return self.tree()[0]

    def tree(self) -> tuple[list[str], list[str]]:
        """(every set id, every folder path) in the tree, from directory listings only (no file is read)."""
        out: list[str] = []
        folders: list[str] = []

        def walk(folder: str) -> None:
            files, dirs = self._scan(self._folder(folder))
            seen: set[str] = set()
            for n in files:
                stem = os.path.splitext(n)[0]
                if stem.casefold() not in seen:
                    seen.add(stem.casefold())
                    out.append(setpaths.join(folder, stem))
            for d in dirs:
                folders.append(setpaths.join(folder, d))
                walk(setpaths.join(folder, d))

        walk("")
        return sorted(out), sorted(folders)

    def title(self, set_id: str) -> str:
        """The set's title for menus, else its file name. The file is read again only after it changed, and only
        its top-level `title:` line is looked at (no full parse)."""
        name = setpaths.split_id(set_id)[1]
        try:
            path = self.yaml_path(set_id)
            st = path.stat()
            key = (st.st_mtime_ns, st.st_size)
            hit = self._titles.get(set_id)
            if hit is not None and hit[0] == key:
                return hit[1]
            raw = path.read_bytes()
        except (OSError, ValueError, LookupError):  # gone, unreadable, or no longer a set
            return name
        title = name
        m = _TITLE_LINE.search(raw)
        if m:
            try:
                value = yaml.safe_load(m.group(1).decode("utf-8"))
            except (yaml.YAMLError, UnicodeDecodeError):
                value = None
            if isinstance(value, (str, int, float)) and str(value).strip():
                title = str(value).strip()
        self._titles[set_id] = (key, title)
        return title

    @classmethod
    def count_sets(cls, folder: Path) -> int:
        """How many set files are in `folder` at any depth, from directory listings only (no file is read)."""
        files, dirs = cls._scan(folder)
        return len(files) + sum(cls.count_sets(folder / d) for d in dirs)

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
        folder = setpaths.split_id(set_id)[0]
        name = path.name[: -len(path.suffix)]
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
            problem = problem or setpaths.name_problem(name)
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
        """One folder: its subfolders (with how many sets are directly inside each and at any depth, from
        listings alone) and its sets. Only this folder's set files are read."""
        path, folder = self._open_folder(folder)
        files, dirs = self._scan(path)
        folders = [FolderEntry(d, setpaths.join(folder, d), len(self._scan(path / d)[0]), self.count_sets(path / d))
                   for d in dirs]
        sets: list[SetSummary] = []
        seen: set[str] = set()
        for n in files:
            stem = os.path.splitext(n)[0]
            if stem.casefold() in seen:  # the second of two same-named files: addressed by its file name
                sets.append(self._summary(path / n, setpaths.join(folder, n), SAME_NAME))
            else:
                seen.add(stem.casefold())
                sets.append(self._summary(path / n, setpaths.join(folder, stem)))
        return FolderListing(folder, folders, sets)

    def search(self, query: str, limit: int = 200) -> tuple[list[FolderEntry], list[SetSummary], bool]:
        """Every folder and set in the tree that has all the words of `query` (without case): in a folder's name,
        or in a set's folder path, file name or file text (title, questions, options). No index: each set file
        is read. At most `limit` sets and `limit` folders; the bool says some were left out."""
        words = [w.casefold() for w in query.split()]
        folders: list[FolderEntry] = []
        sets: list[SetSummary] = []
        more = False
        if not words or not self.available():
            return folders, sets, more

        def hit(text: str) -> bool:
            text = text.casefold()
            return all(w in text for w in words)

        def walk(path: Path, folder: str) -> None:
            nonlocal more
            files, dirs = self._scan(path)
            seen: set[str] = set()
            for n in files:
                stem = os.path.splitext(n)[0]
                same = stem.casefold() in seen
                seen.add(stem.casefold())
                set_id = setpaths.join(folder, n if same else stem)
                try:
                    text = (path / n).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    text = ""
                if not hit(set_id.replace("/", "\n") + "\n" + text):
                    continue
                if len(sets) >= limit:
                    more = True
                    continue
                sets.append(self._summary(path / n, set_id, SAME_NAME if same else None))
            for d in dirs:
                sub = setpaths.join(folder, d)
                if hit(d):
                    if len(folders) >= limit:
                        more = True
                    else:
                        folders.append(FolderEntry(d, sub, len(self._scan(path / d)[0]), self.count_sets(path / d)))
                walk(path / d, sub)

        walk(self.sets_dir, "")
        return folders, sets, more

    def get(self, set_id: str) -> dict:
        data = yaml.safe_load(self.yaml_path(set_id).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}

    def modified(self, set_id: str) -> float:
        """For display. Change detection uses stamp()."""
        return self.yaml_path(set_id).stat().st_mtime

    def stamp(self, set_id: str) -> str:
        """Modified time and size: a file changed on disk has another stamp."""
        st = self.yaml_path(set_id).stat()
        return f"{st.st_mtime_ns}:{st.st_size}"

    # --- writing -----------------------------------------------------------------------------------------

    @staticmethod
    def _write(path: Path, data: dict) -> None:
        """Write atomically with LF line endings."""
        tmp = path.parent / f".{path.name}.tmp"  # starts with "." so it is never listed as a set
        tmp.write_text(set_yaml(data), encoding="utf-8", newline="")  # LF on Windows too
        tmp.replace(path)

    def create(self, title: str, language: str, folder: str = "") -> str:
        path, folder = self._open_folder(folder)
        name = setpaths.unique(setpaths.title_name(title), self._taken(path))
        self._write(path / f"{name}.yaml", {
            "title": title, "language": language,
            "questions": [{"id": "q1", "type": "choice", "title": "Question 1", "options": ["Yes", "No"]}],
        })
        return setpaths.join(folder, name)

    def _refuse_if_locked(self, set_id: str) -> None:
        if self.locked(set_id):
            raise SetLocked(set_id)

    def _backup(self, path: Path, set_id: str) -> None:
        """Copy the file to backups/<id>/ (set_id as spelled on disk)."""
        # long_form: a backup path repeats the set's whole folder path inside the data folder, so on Windows it
        # passes 260 characters long before the set's own path does
        folder = setpaths.long_form(self.root.joinpath("backups", *set_id.split("/")))
        folder.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000_000:09d}"
        shutil.copy2(setpaths.long_form(path), folder / f"{ts}.yaml")
        for old in sorted(p for p in folder.glob("*.yaml") if p.is_file())[:-KEEP_BACKUPS]:
            old.unlink()

    def save(self, set_id: str, data: dict, expected: str | None = None) -> CheckResult:
        """Save an existing set (KeyError when there is none). With `expected` (the stamp() the editor loaded),
        refuse with SetChanged when the file was changed on disk since then; without it, save anyway."""
        path, canon, _ = self._locate(set_id)
        self._refuse_if_locked(canon)
        if expected is not None and self.stamp(canon) != expected:
            raise SetChanged(canon)
        self._backup(path, canon)
        self._write(path, data)
        return self.check(canon)

    def duplicate(self, set_id: str) -> str:
        """A copy in the same folder, titled "<title> copy" and named after that title, with its own pictures."""
        from . import setmoves
        return setmoves.duplicate(self, set_id)

    def delete(self, set_id: str) -> bool:
        """Move the set's file to the system's trash, with each picture and logo no other set in its folder uses;
        True when pictures or logos went too. Raises SetLocked in class, KeyError when missing, ValueError with the reason when refused otherwise."""
        from . import setmoves
        out = setmoves.delete(self, ["set:" + set_id])
        if out.refused:
            reason = out.refused[0][1]
            if reason == setmoves.IN_CLASS:
                raise SetLocked(set_id)
            if reason == setmoves.NOT_FOUND:
                raise KeyError(set_id)
            raise ValueError(reason)
        return out.pictures

    def discard(self, set_id: str) -> None:
        """Remove a set the console has just made and never shown (a failed AI accept). Not the teacher's delete."""
        try:
            path, _, exact = self._locate(set_id)
        except KeyError:
            return
        path.unlink(missing_ok=True)
        if not exact:
            shutil.rmtree(path.parent / "figures" / path.name[: -len(path.suffix)], ignore_errors=True)

    def add_picture(self, set_id: str, name: str, raw: bytes) -> str:
        """Write a picture into `figures/<file name>/` next to the set file; returns its path as written in the file."""
        path, canon, _ = self._locate(set_id)
        self._refuse_if_locked(canon)
        seen = sniff(raw)
        if seen is None:
            raise ValueError("only PNG, JPEG and GIF pictures are accepted")
        ext = seen[0]  # png, jpg or gif, from the file itself; an animated GIF is kept as it is
        set_name = path.name[: -len(path.suffix)]
        folder = path.parent / "figures" / set_name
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
        """Ids are compared without case, as macOS and Windows compare file names."""
        key = set_id.casefold()
        return any(sid.casefold() == key for sid in self._locked)

    def folder_locked(self, folder: str) -> bool:
        """A set inside this folder (at any depth) is in use in class. The question sets folder itself never is."""
        if not folder:
            return False
        prefix = folder.casefold() + "/"
        return any(sid.casefold().startswith(prefix) for sid in self._locked)


class _Quoted(str):
    pass


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(_Quoted, lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", str(v), style='"'))
