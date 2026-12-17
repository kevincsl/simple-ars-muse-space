"""Moving, renaming, copying and deleting question sets with the pictures and logos they use, and folders.

A set is one `.yaml`/`.yml` file; the pictures and logos it uses are the paths in its file (inside its folder).
A file used by no other set in the same folder goes with the set; a file another set there also uses is copied,
so neither set breaks. At the destination a different file with the same name makes the moved file `x-2.png`
and the set's text follows (only the exact path strings change, so comments stay); the same bytes are shared.
A set moves as one unit: everything is copied first, then the originals are removed; on any error what was done
is undone and the set is refused."""
from __future__ import annotations

import copy
import filecmp
import json
import os
import posixpath
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import setpaths, trash
from .sets import SetLocked, SetStore, _outside_folder, picture_values, set_yaml

IN_CLASS = "in use in class"
NOT_FOUND = "not found"
SET_TAKEN = "a set with that name is already there"
FOLDER_TAKEN = "a folder with that name is already there"
ALREADY_THERE = "is already in that folder"
INSIDE_ITSELF = "can't go inside itself"
TOP_FOLDER = "the question sets folder itself can't be moved or deleted"
PATHS_NOT_CHANGED = "its picture paths could not be changed in the file"


@dataclass
class Outcome:
    done: list[str] = field(default_factory=list)
    refused: list[tuple[str, str]] = field(default_factory=list)  # (item, reason in English)
    pictures: bool = False  # a deleted set's pictures or logos went to the trash as items of their own


class _Refused(Exception):
    pass


# --- what a set uses -----------------------------------------------------------------------------------------

def _strings(data) -> list:
    """Every picture value in order, strings stripped (other values as they are)."""
    return [v.strip() if isinstance(v, str) else v for _, v in picture_values(data)]


def _inside(folder: Path, rel: str) -> bool:
    if not rel or _outside_folder(rel):
        return False
    try:
        return (folder / rel).resolve().is_relative_to(folder.resolve())
    except (OSError, ValueError):
        return False


def _used(data, folder: Path) -> list[str]:
    out: list[str] = []
    for v in _strings(data):
        if isinstance(v, str) and v not in out and _inside(folder, v):
            out.append(v)
    return out


def _load(path: Path):
    """(text, data) of a set file; data is None when the file is not YAML."""
    text = path.read_text(encoding="utf-8")
    try:
        return text, yaml.safe_load(text)
    except yaml.YAMLError:
        return text, None


def _key(rel: str) -> str:
    return posixpath.normpath(rel).casefold()


def assets(store: SetStore, set_id: str) -> list[str]:
    """Relative picture and logo paths the set's file uses, only those inside its folder."""
    path = store.yaml_path(set_id)
    try:
        _, data = _load(path)
    except (OSError, UnicodeDecodeError):
        return []
    return _used(data, path.parent)


def _used_by_others(folder: Path, own_name: str, candidates: list[str]) -> set[str]:
    """Which of `candidates` (relative paths) the other sets in this folder use, as _key. A set that is not
    valid YAML uses every candidate its text names; a set that can't be read uses every candidate (so nothing it
    might need is moved or deleted, only copied)."""
    files, _ = SetStore._scan(folder)
    used: set[str] = set()
    for n in files:
        if n == own_name:
            continue
        try:
            text, data = _load(folder / n)
        except (OSError, UnicodeDecodeError):
            return {_key(c) for c in candidates}
        if data is None:
            norm = text.replace("\\", "/")
            used |= {_key(c) for c in candidates if c in text or posixpath.normpath(c) in norm}
            continue
        used |= {_key(v) for v in _used(data, folder)}
    return used


def _own_files(folder: Path, name: str) -> list[str]:
    d = folder / "figures" / name
    if not d.is_dir() or setpaths.is_link(d):
        return []
    out: list[str] = []
    for top, dirs, files in os.walk(d):  # links are never followed or carried
        dirs[:] = [n for n in dirs if not setpaths.is_link(Path(top) / n)]
        out += [(Path(top) / n).relative_to(folder).as_posix() for n in files
                if not setpaths.is_link(Path(top) / n) and (Path(top) / n).is_file()]
    return sorted(out)


def _name_taken(folder: Path, name: str) -> str | None:
    """The reason when a set or folder named `name` (without case) is already in `folder`."""
    files, dirs = SetStore._scan(folder)
    key = name.casefold()
    if any(os.path.splitext(n)[0].casefold() == key for n in files):
        return SET_TAKEN
    if any(d.casefold() == key for d in dirs):
        return FOLDER_TAKEN
    return None


# --- text changes --------------------------------------------------------------------------------------------

def _rewrite(text: str, mapping: dict[str, str]) -> str:
    """Change only the exact path strings (quoted or bare) in one pass."""
    if not mapping:
        return text
    alts = "|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True))
    pattern = re.compile(r"(?<![^\s\"'\[{,])(" + alts + r")(?![^\s\"',\]}])")
    return pattern.sub(lambda m: mapping[m.group(1)], text)


def _mapped(data, mapping: dict[str, str]):
    """A copy of the loaded set with each picture value (stripped) changed by `mapping`; everything else as it
    is. What the file must read as after its path strings were rewritten."""
    data = copy.deepcopy(data)

    def fix(holder: dict, key: str) -> None:
        v = holder.get(key)
        if isinstance(v, str) and v.strip() in mapping:
            start = len(v) - len(v.lstrip())
            holder[key] = v[:start] + mapping[v.strip()] + v[start + len(v.strip()):]

    if not isinstance(data, dict):
        return data
    if isinstance(data.get("theme"), dict) and "logo" in data["theme"]:
        fix(data["theme"], "logo")
    for q in data.get("questions") if isinstance(data.get("questions"), list) else []:
        if not isinstance(q, dict):
            continue
        if "image" in q:
            fix(q, "image")
        for opt in q.get("options") if isinstance(q.get("options"), list) else []:
            if isinstance(opt, dict) and "image" in opt:
                fix(opt, "image")
    return data


def _set_title(text: str, title: str) -> str:
    """Change the top-level title in the text. When the changed text would not read back as the same set with
    the new title (a folded title, a `---` line, ...), the whole file is written anew instead."""
    try:
        before = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise _Refused("the file is not valid YAML") from e
    if before is None:
        before = {}
    if not isinstance(before, dict):
        raise _Refused("the file is not a question file")
    wanted = {**before, "title": title}
    line = "title: " + json.dumps(title, ensure_ascii=False)
    m = re.search(r"(?m)^title:[ \t]*(.*)$", text)
    candidate = text[: m.start()] + line + text[m.end():] if m else line + "\n" + text
    try:
        if yaml.safe_load(candidate) == wanted:
            return candidate
    except yaml.YAMLError:
        pass
    return set_yaml(wanted)


# --- one set as one unit -------------------------------------------------------------------------------------

@dataclass
class _Step:
    src: str
    dst: str
    write: bool  # copy the bytes to dst (False: the same bytes are already there)
    remove: bool  # remove the original afterwards (moved, not copied)


def _same_bytes(a: Path, b: Path) -> bool:
    try:
        return filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _target(dest: Path, src: Path, rel: str, planned: set[str]) -> tuple[str, bool, bool]:
    """(path at the destination, bytes must be written, it is the very same file)."""
    stem, ext = posixpath.splitext(rel)
    cand, n = rel, 1
    while True:
        if cand.casefold() not in planned:
            p = dest / cand
            if not os.path.lexists(p):
                return cand, True, False
            if p.is_file() and _same_file(src, p):
                return cand, False, True
            if p.is_file() and _same_bytes(src, p):
                return cand, False, False
        n += 1
        cand = f"{stem}-{n}{ext}"


def _mkdirs(folder: Path, created: list[Path]) -> None:
    missing = []
    while not folder.exists():
        missing.append(folder)
        folder = folder.parent
    for d in reversed(missing):
        d.mkdir()
        created.append(d)


def _prune(start: Path, stop: Path) -> None:
    """Remove empty folders from `start` up to (not including) `stop`."""
    d = start
    while d != stop and stop in d.parents:
        try:
            d.rmdir()
        except OSError:
            return
        d = d.parent


def _carry(src: Path, exact: bool, dest: Path, new: str, keep_source: bool, title: str | None = None) -> None:
    """Move (or with keep_source copy) the set file `src` to `dest/<new><ending>` with what it uses."""
    src_dir = src.parent
    old = src.name[: -len(src.suffix)]
    try:
        text, data = _load(src)
    except (OSError, UnicodeDecodeError) as e:
        raise _Refused(f"cannot read {src.name}: {e}") from e
    same_place = _same_file(src_dir, dest)
    own_prefix = f"figures/{old}/"
    rels = _used(data, src_dir) + ([] if exact else _own_files(src_dir, old))
    spellings: dict[str, list[str]] = {}  # one file, every way the text writes it (`./figures/x.png`, ...)
    for r in rels:
        if (src_dir / r).is_file():
            spellings.setdefault(_key(r), []).append(r)
    others = set() if keep_source else _used_by_others(src_dir, src.name, rels)

    steps: list[_Step] = []
    mapping: dict[str, str] = {}
    planned: set[str] = set()
    for key, raws in spellings.items():
        rel = raws[0]
        norm = posixpath.normpath(rel)
        own = norm.startswith(own_prefix)
        want = f"figures/{new}/{norm[len(own_prefix):]}" if own and new != old else norm
        if same_place and want == norm:
            continue  # stays where it is
        dst, write, very_same = _target(dest, src_dir / rel, want, planned)
        planned.add(dst.casefold())
        remove = not keep_source and key not in others and not very_same
        steps.append(_Step(rel, dst, write, remove))
        if dst != norm:
            for raw in raws:
                mapping[raw] = dst

    new_text = _rewrite(text, mapping)
    if mapping:
        try:
            after = yaml.safe_load(new_text)
        except yaml.YAMLError:
            after = None
        if after != _mapped(data, mapping):  # only the picture values may change, nothing else
            raise _Refused(PATHS_NOT_CHANGED)
    if title is not None:
        new_text = _set_title(new_text, title)
    new_text = new_text.replace("\r\n", "\n")

    dest_file = dest / f"{new}{src.suffix}"
    written: list[Path] = []
    created: list[Path] = []
    try:
        for s in steps:
            if s.write:
                target = dest / s.dst
                _mkdirs(target.parent, created)
                if os.path.lexists(target):
                    raise FileExistsError(f"{s.dst} appeared while moving")
                shutil.copy2(src_dir / s.src, target)
                written.append(target)
        if os.path.lexists(dest_file):
            raise _Refused(SET_TAKEN)
        tmp = dest / f".{dest_file.name}.tmp"
        written.append(tmp)  # first, so a failed write leaves no temp file
        tmp.write_text(new_text, encoding="utf-8", newline="")
        os.replace(tmp, dest_file)
        written[-1] = dest_file
        if not keep_source:
            src.unlink()
    except (OSError, _Refused) as e:
        for p in reversed(written):
            try:
                p.unlink()
            except OSError:
                pass
        for d in reversed(created):
            try:
                d.rmdir()
            except OSError:
                pass
        if isinstance(e, _Refused):
            raise
        raise _Refused(setpaths.os_problem(e) if isinstance(e, OSError) else str(e) or type(e).__name__) from e

    for s in steps:  # the set is in its new place; leftovers here only cost space
        if s.remove:
            p = src_dir / s.src
            try:
                p.unlink()
            except OSError:
                continue
            _prune(p.parent, src_dir)


def carry(src: Path, dest: Path, new: str) -> None:
    """Move the set file `src` (with its own `figures/<name>/` and what it uses) into the folder `dest` as
    `<new><ending>`, as one unit. ValueError with the reason when refused; nothing is changed then."""
    try:
        _carry(src, False, dest, new, keep_source=False)
    except _Refused as e:
        raise ValueError(str(e)) from e


def _move_backups(store: SetStore, old_id: str, new_id: str) -> None:
    """A moved or renamed item's backups go with it. Backups are never deleted: with both folders, files merge."""
    if old_id == new_id:
        return
    move_backup_folder(store.root.joinpath("backups", *old_id.split("/")),
                       store.root.joinpath("backups", *new_id.split("/")))


def move_backup_folder(src: Path, dst: Path) -> None:
    """Move one backups folder to another place; with both folders the files merge (never deleted)."""
    src, dst = setpaths.long_form(src), setpaths.long_form(dst)  # Windows: backup paths get long (see _backup)
    if not src.is_dir():
        return
    try:
        if not dst.exists() or _same_file(src, dst):
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.rename(src, dst)
            return
        for f in sorted(src.iterdir()):
            target, n = dst / f.name, 2
            while os.path.lexists(target):
                target = dst / f"{f.stem}-{n}{f.suffix}"
                n += 1
            os.rename(f, target)
        src.rmdir()
    except OSError:
        pass  # the set itself has moved; old backups stay where they were


# --- moving --------------------------------------------------------------------------------------------------

def _move_set(store: SetStore, ref: str, dest: Path, dest_canon: str) -> None:
    try:
        path, canon, exact = store._locate(ref)
    except KeyError:
        raise _Refused(NOT_FOUND) from None
    if store.locked(canon):
        raise _Refused(IN_CLASS)
    if _same_file(path.parent, dest):
        raise _Refused(ALREADY_THERE)
    name = path.name[: -len(path.suffix)]
    taken = _name_taken(dest, name)
    if taken:
        raise _Refused(taken)
    _carry(path, exact, dest, name, keep_source=False)
    _move_backups(store, canon, store._locate(setpaths.join(dest_canon, name))[1])


def _move_folder(store: SetStore, ref: str, dest: Path, dest_canon: str) -> None:
    if not ref:
        raise _Refused(TOP_FOLDER)
    try:
        path, canon = store._open_folder(ref)
    except KeyError:
        raise _Refused(NOT_FOUND) from None
    if not canon:
        raise _Refused(TOP_FOLDER)
    if store.folder_locked(canon):
        raise _Refused(IN_CLASS)
    cf, dc = canon.casefold(), dest_canon.casefold()
    if dc == cf or dc.startswith(cf + "/"):
        raise _Refused(INSIDE_ITSELF)
    parent, name = setpaths.split_id(canon)
    if parent.casefold() == dc:
        raise _Refused(ALREADY_THERE)
    taken = _name_taken(dest, name)
    if taken:
        raise _Refused(taken)
    try:
        os.rename(path, dest / name)
    except OSError as e:
        raise _Refused(setpaths.os_problem(e)) from e
    _move_backups(store, canon, setpaths.join(dest_canon, name))


def move(store: SetStore, items: list[str], dest: str) -> Outcome:
    """Move sets ("set:<id>") and folders ("folder:<path>") into the folder `dest` (KeyError when it is missing).
    Each item is moved or refused on its own."""
    dest_path, dest_canon = store._open_folder(dest)
    out = Outcome()
    for item in items:
        kind, _, ref = item.partition(":")
        try:
            if kind == "set":
                _move_set(store, ref, dest_path, dest_canon)
            elif kind == "folder":
                _move_folder(store, ref, dest_path, dest_canon)
            else:
                raise _Refused(NOT_FOUND)
            out.done.append(item)
        except _Refused as e:
            out.refused.append((item, str(e)))
    return out


# --- renaming, copying, folders ------------------------------------------------------------------------------

def rename_set(store: SetStore, set_id: str, new_name: str) -> str:
    """Rename a set's file (its own pictures folder and those paths follow); returns the new id. KeyError when
    missing, SetLocked in class, ValueError with the reason otherwise."""
    path, canon, exact = store._locate(set_id)
    problem = setpaths.name_problem(new_name)
    if problem:
        raise ValueError(problem)
    if store.locked(canon):
        raise SetLocked(canon)
    folder = setpaths.split_id(canon)[0]
    old = path.name[: -len(path.suffix)]
    if not exact and new_name.casefold() == old.casefold():
        if new_name != old:  # only the case changes: the file alone is renamed, its picture paths still work
            try:
                os.rename(path, path.with_name(new_name + path.suffix))
            except OSError as e:
                raise ValueError(setpaths.os_problem(e)) from e
        new_id = setpaths.join(folder, new_name)
        _move_backups(store, canon, new_id)
        return new_id
    taken = _name_taken(path.parent, new_name)
    if taken:
        raise ValueError(taken)
    try:
        _carry(path, exact, path.parent, new_name, keep_source=False)
    except _Refused as e:
        raise ValueError(str(e)) from e
    new_id = store._locate(setpaths.join(folder, new_name))[1]
    _move_backups(store, canon, new_id)
    return new_id


def duplicate(store: SetStore, set_id: str) -> str:
    """A copy in the same folder with the title + " copy", its file named after that title, with its own
    `figures/<new name>/`; returns the new id."""
    path, canon, exact = store._locate(set_id)
    folder = setpaths.split_id(canon)[0]
    old = path.name[: -len(path.suffix)]
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        data = None
    original = data.get("title") if isinstance(data, dict) else None
    title = f"{original or old} copy"
    new = setpaths.unique(setpaths.title_name(title), store._taken(path.parent))
    try:
        _carry(path, exact, path.parent, new, keep_source=True, title=title)
    except _Refused as e:
        raise ValueError(str(e)) from e
    return store._locate(setpaths.join(folder, new))[1]


def create_folder(store: SetStore, parent: str, name: str) -> str:
    path, canon = store._open_folder(parent)
    problem = setpaths.name_problem(name)
    if problem:
        raise ValueError(problem)
    taken = _name_taken(path, name)
    if taken:
        raise ValueError(taken)
    try:
        (path / name).mkdir()
    except OSError as e:
        raise ValueError(setpaths.os_problem(e)) from e
    return setpaths.join(canon, name)


def rename_folder(store: SetStore, folder: str, new_name: str) -> str:
    if not folder:
        raise ValueError(TOP_FOLDER)
    path, canon = store._open_folder(folder)
    problem = setpaths.name_problem(new_name)
    if problem:
        raise ValueError(problem)
    if store.folder_locked(canon):
        raise SetLocked(canon)
    parent, old = setpaths.split_id(canon)
    if new_name == old:
        return canon
    if new_name.casefold() != old.casefold():
        taken = _name_taken(path.parent, new_name)
        if taken:
            raise ValueError(taken)
    try:
        os.rename(path, path.with_name(new_name))
    except OSError as e:
        raise ValueError(setpaths.os_problem(e)) from e
    new = setpaths.join(parent, new_name)
    _move_backups(store, canon, new)
    return new


# --- deleting ------------------------------------------------------------------------------------------------

def _to_trash(path: Path) -> None:
    try:
        trash.move(path)
    except Exception as e:  # send2trash raises several kinds; nothing is deleted then
        raise _Refused(str(e) or "could not be moved to the trash") from e


def _delete_set(store: SetStore, ref: str) -> bool:
    """True when some of its pictures or logos went to the trash too."""
    try:
        path, canon, exact = store._locate(ref)
    except KeyError:
        raise _Refused(NOT_FOUND) from None
    if store.locked(canon):
        raise _Refused(IN_CLASS)
    folder = path.parent
    name = path.name[: -len(path.suffix)]
    try:
        _, data = _load(path)
    except (OSError, UnicodeDecodeError):
        data = None
    used = [v for v in _used(data, folder) if (folder / v).is_file()]
    others = _used_by_others(folder, path.name, used + ([] if exact else _own_files(folder, name)))
    _to_trash(path)  # first: if this fails, nothing is deleted

    own_dir = folder / "figures" / name
    own_key = f"figures/{name}/".casefold()
    own_gone = False
    if not exact and own_dir.is_dir() and not any(k.startswith(own_key) for k in others):
        try:
            _to_trash(own_dir)
            own_gone = True
        except _Refused:
            pass
    pictures = own_gone
    for v in used:
        if (own_gone and _key(v).startswith(own_key)) or _key(v) in others:
            continue
        p = folder / v
        try:
            _to_trash(p)
        except _Refused:
            continue
        pictures = True
        if _key(v).startswith("figures/"):
            _prune(p.parent, folder / "figures")
    if not own_gone and own_dir.is_dir():
        _prune(own_dir, folder / "figures")
    return pictures


def _delete_folder(store: SetStore, ref: str) -> None:
    if not ref:
        raise _Refused(TOP_FOLDER)
    try:
        path, canon = store._open_folder(ref)
    except KeyError:
        raise _Refused(NOT_FOUND) from None
    if not canon:
        raise _Refused(TOP_FOLDER)
    if store.folder_locked(canon):
        raise _Refused(IN_CLASS)
    _to_trash(path)


def delete(store: SetStore, items: list[str]) -> Outcome:
    """Move sets and folders to the system's trash. A set's pictures and logos go too, each only when no other
    set in that folder uses it."""
    out = Outcome()
    for item in items:
        kind, _, ref = item.partition(":")
        try:
            if kind == "set":
                out.pictures = _delete_set(store, ref) or out.pictures
            elif kind == "folder":
                _delete_folder(store, ref)
            else:
                raise _Refused(NOT_FOUND)
            out.done.append(item)
        except _Refused as e:
            out.refused.append((item, str(e)))
    return out
