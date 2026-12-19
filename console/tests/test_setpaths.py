from pathlib import Path
import pytest
from simple_ars_console import setpaths as sp

def test_names():
    assert sp.name_problem("第三週複習：植物") is None
    assert sp.name_problem("2026 秋") is None
    for bad in ("a/b", "a\\b", "a:b", "a?", "a*", 'a"', "a<", "a|", "a.", "a ", ".", "..", "", "CON", "nul.yaml", "Com1", ".hidden", "figures", "LOGOS"):
        assert sp.name_problem(bad), bad

def test_title_name():
    assert sp.title_name("第三週複習：植物") == "第三週複習：植物"
    assert sp.title_name('  Quiz: "Week 3"?  ') == "Quiz Week 3"
    assert sp.title_name("???") == "set"
    assert len(sp.title_name("x" * 200)) == 60
    assert sp.title_name("CON") == "CON-set"  # reserved word is made safe
    assert sp.title_name("Figures") == "Figures-set"
    assert sp.name_problem(sp.title_name("ab." + "x" * 56 + ". .")) is None

def test_unique_ignores_case():
    assert sp.unique("Midterm", {"midterm.yaml"}, ".yaml") == "Midterm-2"
    assert sp.unique("a", {"a", "A-2"}) == "a-3"

def test_ids_and_resolve(tmp_path):
    assert sp.split_id("生物/2026 秋/midterm") == ("生物/2026 秋", "midterm")
    assert sp.split_id("midterm") == ("", "midterm")
    assert sp.join("", "m") == "m" and sp.join("生物", "m") == "生物/m"
    assert sp.resolve(tmp_path, "生物/2026 秋") == tmp_path / "生物" / "2026 秋"
    assert sp.resolve(tmp_path, "") == tmp_path
    for bad in ("../x", "a/../../x", "/etc", "a\\b", "figures/x", "a//b", ".git", "a/."):
        with pytest.raises(KeyError):
            sp.resolve(tmp_path, bad)


def test_resolve_refuses_only_unsafe_parts(tmp_path):
    for bad in ("a:b", "a/b:c", "a/\x01b", "LOGOS/x", "..", "x/.."):
        with pytest.raises(KeyError):
            sp.resolve(tmp_path, bad)
    # names the console would not give a new item, but which are safe to read: listed with a note
    for ok in ("x./y", "x /y", "CON", "a/nul.txt", "2026 秋 /midterm "):
        assert sp.resolve(tmp_path, ok) == tmp_path.joinpath(*ok.split("/"))


def test_os_problem_names_a_long_windows_path():
    e = OSError(2, "The system cannot find the path specified", "C:\\" + "a" * 250)
    e.winerror = 3  # as Windows sets it
    assert sp.os_problem(e, "win32") == sp.TOO_LONG
    assert sp.os_problem(e, "darwin") == str(e)
    short = OSError(2, "The system cannot find the path specified", "C:\\a")
    short.winerror = 3
    assert sp.os_problem(short, "win32") == str(short)


def test_long_form_only_on_windows():
    assert sp.long_form(Path("a/b"), "darwin") == Path("a/b")
    assert sp.long_form(Path("a/b"), "linux") == Path("a/b")
