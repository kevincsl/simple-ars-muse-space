import pytest

from simple_ars.mathtext import ALLOWED, MathError, formula, has_math, rich, to_mathml


def test_plain_text_is_one_segment():
    assert rich("Hello") == [{"t": "Hello"}]


def test_split_keeps_text_around_formula():
    segs = rich("計算極限值 $\\lim_{x\\to 2}\\frac{x^2-4}{x-2}$ 為何？")
    assert segs[0] == {"t": "計算極限值 "}
    assert segs[2] == {"t": " 為何？"}
    assert segs[1]["m"][0] == "math"


def test_integral_converts():
    node = rich("$\\int_0^2 3x^2\\,dx$")[0]["m"]
    assert "msubsup" in repr(node)


def test_root_is_inline():
    assert rich("$x$")[0]["m"][1].get("display") == "inline"


def test_escaped_dollar():
    assert rich("Costs \\$5") == [{"t": "Costs $5"}]
    assert not has_math("Costs \\$5")
    assert has_math("a $x$")


@pytest.mark.parametrize("bad", ["$x", "a $ b", "$\\frac{1}{$"])
def test_errors(bad):
    with pytest.raises(MathError):
        rich(bad)


def test_empty_formula_is_error():
    with pytest.raises(MathError):
        rich("$$")


def _walk(n):
    if isinstance(n, str):
        return
    tag, attrs, kids = n
    assert tag in ALLOWED, tag
    assert set(attrs) <= ALLOWED[tag], (tag, attrs)
    assert not any(a.startswith("on") or a == "href" for a in attrs)
    for k in kids:
        _walk(k)


def test_tree_has_only_allowed_elements_and_no_script_attrs():
    _walk(rich("$\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}$")[0]["m"])
    _walk(rich("$\\sqrt[3]{x} + \\sum_{i=1}^n i^2 + \\hat{y} + \\mathbb{R}$")[0]["m"])


def test_to_mathml_escapes_text():
    out = to_mathml(["math", {}, [["mo", {}, ["<"]]]])
    assert "&lt;" in out
    assert out.startswith("<math")


def test_to_mathml_round_trip_of_rich():
    out = to_mathml(rich("$\\frac{1}{2}$")[0]["m"])
    assert "<mfrac>" in out


@pytest.mark.parametrize("bad, needle", [
    ("$\\fracc{1}{2}$", "\\fracc"),     # typo: latex2mathml keeps it as text
    ("$\\end{x}$", "\\end"),
    ("$\\frac{1}$", "frac"),            # missing argument: an <mfrac> with one child
    ("$x^{}$", "x^{}"),
])
def test_broken_latex_that_converts_silently_is_an_error(bad, needle):
    with pytest.raises(MathError) as ei:
        rich(bad)
    assert needle in str(ei.value)


def test_backslash_symbol_is_fine():
    assert rich("$a \\backslash b$")[0]["m"][0] == "math"


def test_display_style_is_dropped_so_formulas_stay_line_high():
    # \dfrac and \displaystyle would make tall rows that push options off the 1280x720 stage (inline only, Q41).
    for f in ("$\\dfrac{1}{2}$", "$\\displaystyle\\sum_{n=1}^{\\infty} n$"):
        assert "displaystyle" not in repr(rich(f)[0]["m"])


def _row(latex):
    """The top row of a formula as short labels: 'cos' for a function name, '_' for a thin space."""
    row = formula(latex)[2][0]
    out = []
    for kid in row[2]:
        tag, attrs, kids = kid
        if tag == "mspace":
            assert attrs == {"width": "0.1667em"}
            out.append("_")
        elif tag in ("msub", "msup"):
            out.append(tag)
        else:
            out.append(kids[0] if kids and isinstance(kids[0], str) else tag)
    return out


@pytest.mark.parametrize("latex, row", [
    (r"2x\cos(x^2)", ["2", "x", "_", "cos", "(", "msup", ")"]),   # space before the name, none before "("
    (r"2\cos x", ["2", "_", "cos", "_", "x"]),                     # space on both sides
    (r"\sin(x)", ["sin", "(", "x", ")"]),                          # nothing at the start
    (r"a+\sin x", ["a", "+", "sin", "_", "x"]),                    # the + already spaces it
    (r"\log_2 x", ["msub", "_", "x"]),                             # a name with a subscript
    (r"\ln x + \exp(y)", ["ln", "_", "x", "+", "exp", "(", "y", ")"]),
    (r"xy", ["x", "y"]),                                           # plain letters: no change
])
def test_function_names_get_thin_spaces_like_latex(latex, row):
    assert _row(latex) == row
