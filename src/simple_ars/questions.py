"""Question file: YAML load and validation (design-plan §5)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .pictures import Picture, check_picture, letter
from .mathtext import MathError, Segment, has_math, rich
from .theme import Theme, parse_theme

LANGUAGES = ("en", "zh-TW", "bilingual")
AUDIENCES = ("anonymous", "named")
TYPES = ("choice", "text", "scoreboard", "page")
PAGE_TEXT_WARN_LINES = 14  # more lines than this may not fit on the 1280×720 stage
ID_RE = re.compile(r"^[a-z0-9-]{1,40}$")
RESERVED_IDS = {"title"}  # `/present?q=title` and goto use it for the title page (decisions.md Q66)
_HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
CODE_RE = re.compile(r"^[0-9]{4}$")

TOP_KEYS = {"title", "subtitle", "code", "language", "audience", "ai_moderation", "questions", "theme", "math"}
QUESTION_KEYS = {"id", "type", "title", "subtitle", "options", "hide_results", "sort_answers", "answer", "time_limit", "image", "multiple", "word_cloud", "text"}
RETIRED_KEYS = {"cloud_language": "cloud_language is no longer used: AI theme labels follow the top-level `language`"}
# Renamed keys: using the old one is an error that names the new one.
RENAMED_QUESTION_KEYS = {"select": "select is no longer used: write `multiple: true` instead of `select: many`"}
RENAMED_TOP_KEYS = {"name_check": "name_check is no longer used: write `ai_moderation: false` instead of `name_check: false`"}
# Per-question codes were dropped on 2026-12-02: phones follow the presenter, so one session code is enough.
QUESTION_CODE_RETIRED = ("per-question `code` is no longer used (ignored in {where}); people join with the one "
                         "top-level `code`, shown on every screen")


class _Loader(yaml.SafeLoader):
    """SafeLoader where only true/false are booleans, so options like [Yes, No] stay text (YAML 1.1 quirk)."""


_Loader.yaml_implicit_resolvers = {
    k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:bool"]
    for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
for _ch in "tTfF":
    _Loader.yaml_implicit_resolvers[_ch].append(
        ("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"))
    )


@dataclass(frozen=True)
class Question:
    id: str
    type: str
    title: str
    subtitle: str = ""
    options: tuple[str, ...] = ()
    hide_results: bool = False
    sort_answers: str = ""  # AI instruction for ordering revealed text answers; "" = no sort
    time_limit: int | None = None  # seconds (5-600) after which the vote stops by itself; None = no limit
    answer: int | None = None  # quiz: 0-based index of the correct option (choice questions only)
    multi: bool = False  # `multiple: true`: select-all (choice) or several answers per person (text)
    word_cloud: bool = True  # text questions: False = a list of answers on the presenter screen, no word cloud
    answers: tuple[int, ...] = ()  # multi quiz: sorted 0-based indexes of the correct options (`answer` stays None)
    read_time: int | None = None  # quick-fire: seconds (0-60) to read before voting opens by itself; 0 opens it at once
    image: Picture | None = None  # one picture shown with the question
    option_images: tuple[Picture | None, ...] = ()  # () when no option has a picture, else one entry per option
    picture_only: tuple[int, ...] = ()  # 0-based indexes of options without text (their text is the letter A, B, ...)
    text: str = ""  # info pages: the text block (lines starting with "- " are bullets)

    @property
    def text_lines(self) -> tuple[tuple[bool, str], ...]:
        """One (is_bullet, text) per line of a page's text; blank lines stay as (False, "")."""
        if not self.text:
            return ()
        out = []
        for line in self.text.split("\n"):
            line = line.strip()
            if line.startswith("- "):
                out.append((True, line[2:].strip()))
            else:
                out.append((False, line))
        return tuple(out)

    @property
    def is_quiz(self) -> bool:
        return self.answer is not None or bool(self.answers)

    def is_correct(self, option: int | None, options: list[int] | None) -> bool:
        """Exact match: the one option, or exactly the set of correct options of a select-all question."""
        if not self.is_quiz:
            return False
        if self.multi:
            return sorted(options or []) == list(self.answers)
        return option == self.answer

    @property
    def lettered(self) -> bool:
        """Some option has a picture, so options are shown with letters."""
        return bool(self.option_images)

    @property
    def quick_fire(self) -> bool:
        """`time_limit: [read, answer]`: reading time, then voting opens and closes by itself."""
        return self.read_time is not None

    @property
    def speed_round(self) -> bool:
        """`time_limit: [0, answer]`: quick-fire with no reading time; voting opens at once. Shown as
        "Speed round" so the host can announce it before anyone sees the question."""
        return self.read_time == 0 and self.time_limit is not None

    @property
    def opens_now(self) -> bool:
        """`time_limit: [0, 0]`: voting opens the moment the question is reached and runs until Stop Vote."""
        return self.read_time == 0 and self.time_limit is None


@dataclass(frozen=True)
class QuestionFile:
    title: str
    language: str
    questions: tuple[Question, ...]
    subtitle: str = ""        # shown on the title page
    code: str | None = None   # session code, shown on every screen; None → the engine makes one up at start
    audience: str = "anonymous"  # "named" = guests give a name (party games)
    ai_moderation: bool = True   # False: names show as typed (named runs), no AI name calls
    theme: Theme | None = None   # optional colors, font style and logo; None = today's look
    math: bool = False           # `math: true`: $...$ in titles, subtitles and options are LaTeX formulas
    rich: dict[str, list[Segment]] = field(default_factory=dict, compare=False)  # text -> segments, math files only

    def picture_paths(self) -> list[Path]:
        """Every picture file the file uses (question and option images, info-page images, theme logo), each
        once, in file order. Paths are as resolved at load time."""
        out: list[Path] = []
        for q in self.questions:
            pics = [q.image, *q.option_images]
            out += [p.path for p in pics if p is not None]
        if self.theme is not None and self.theme.logo is not None:
            out.append(self.theme.logo)
        return list(dict.fromkeys(out))

    def rich_of(self, text: str) -> list[Segment] | None:
        """Text and formulas for a question-file string; None when the file has no `math: true`."""
        if not self.math:
            return None
        return self.rich.get(text) or [{"t": text}]

    @property
    def named(self) -> bool:
        return self.audience == "named"

    @property
    def html_lang(self) -> str:
        """The `lang` of the served pages. Browsers offer to translate a page whose declared language
        differs from the reader's, so a Chinese talk must not say "en". A bilingual file shows both
        languages in its buttons; the talk's own text decides: any Chinese character → Chinese."""
        if self.language == "zh-TW":
            return "zh-Hant-TW"
        if self.language == "en":
            return "en"
        texts = [self.title, self.subtitle]
        for q in self.questions:
            texts += [q.title, q.subtitle, q.text, *q.options]
        return "zh-Hant-TW" if any(_HAN.search(t or "") for t in texts) else "en"

    @property
    def has_quiz(self) -> bool:
        return any(q.is_quiz for q in self.questions)

    def number_of(self, index: int) -> int | None:
        """1-based number among the choice and text items; None for scoreboards and pages."""
        if self.questions[index].type not in ("choice", "text"):
            return None
        return sum(1 for q in self.questions[: index + 1] if q.type in ("choice", "text"))

    @property
    def question_count(self) -> int:
        return sum(1 for q in self.questions if q.type in ("choice", "text"))

    def index_of(self, question_id: str) -> int | None:
        for i, q in enumerate(self.questions):
            if q.id == question_id:
                return i
        return None


class QuestionFileError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


def _whole(value: Any, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def load_questions(path: str | Path) -> tuple[QuestionFile, list[str]]:
    """Read and validate a question file. Returns (file, warnings); raises QuestionFileError."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise QuestionFileError([f"cannot read {path}: {e.strerror or e}"]) from e
    except UnicodeDecodeError as e:
        raise QuestionFileError([f"{path} is not UTF-8: {e}"]) from e
    return parse_questions(text, base_dir=Path(path).parent)


def parse_questions(text: str, base_dir: Path | None = None) -> tuple[QuestionFile, list[str]]:
    """base_dir is the question file's folder (for the theme logo); None skips the logo file checks."""
    try:
        data = yaml.load(text, Loader=_Loader)  # noqa: S506 - SafeLoader subclass
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        where = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
        problem = getattr(e, "problem", None) or str(e)
        if "unknown escape" in problem:
            problem += " (a backslash in double quotes starts an escape: write LaTeX in single quotes)"
        raise QuestionFileError([f"YAML syntax error{where}: {problem}"]) from e

    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        raise QuestionFileError(["the file must be a mapping with a 'questions' list"])

    for key in data:
        if key not in TOP_KEYS and key not in RENAMED_TOP_KEYS:
            warnings.append(f"unknown top-level key '{key}' ignored")

    title = data.get("title")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 200:
        errors.append("title: is required (the title page shows it), 1–200 characters")
        title = ""

    file_subtitle = data.get("subtitle", "") or ""
    if not isinstance(file_subtitle, str) or len(file_subtitle) > 200:
        errors.append("subtitle: must be a string of at most 200 characters")
        file_subtitle = ""

    session_code = data.get("code")
    if session_code is not None:
        if not isinstance(session_code, str):
            errors.append('code: must be a quoted 4-digit string — quote the code, e.g. code: "0123"')
            session_code = None
        elif not CODE_RE.match(session_code):
            errors.append(f"code: must be exactly 4 digits (got {session_code!r})")
            session_code = None

    language = data.get("language", "bilingual")
    if language not in LANGUAGES:
        errors.append(f"language: must be one of {', '.join(LANGUAGES)} (got {language!r})")
        language = "bilingual"

    audience = data.get("audience", "anonymous")
    if audience not in AUDIENCES:
        errors.append(f"audience: must be one of {', '.join(AUDIENCES)} (got {audience!r})")
        audience = "anonymous"

    for old, message in RENAMED_TOP_KEYS.items():
        if old in data:
            errors.append(message)
    ai_moderation = data.get("ai_moderation", True)
    if not isinstance(ai_moderation, bool):
        errors.append("ai_moderation: must be true or false")
        ai_moderation = True

    math = data.get("math", False)
    if not isinstance(math, bool):
        errors.append("math: must be true or false")
        math = False

    raw_questions = data.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        errors.append("questions: must be a list with 1 to 200 items")
        raise QuestionFileError(errors)
    if len(raw_questions) > 200:
        errors.append(f"questions: at most 200 items (got {len(raw_questions)})")

    questions: list[Question] = []
    seen_ids: set[str] = set()
    old_codes: list[str] = []

    for i, raw in enumerate(raw_questions):
        label = f"question #{i + 1}"
        if not isinstance(raw, dict):
            errors.append(f"{label}: must be a mapping")
            continue
        qid = raw.get("id")
        if isinstance(qid, str) and ID_RE.match(qid):
            label = f"question '{qid}'"
            if qid in RESERVED_IDS:
                errors.append(f"{label}: id '{qid}' is reserved (it means the title page); choose another id")
            elif qid in seen_ids:
                errors.append(f"{label}: duplicate id")
            seen_ids.add(qid)
        else:
            errors.append(f"{label}: id must match [a-z0-9-]{{1,40}} (got {qid!r})")

        for key in raw:
            if key in RENAMED_QUESTION_KEYS:
                errors.append(f"{label}: {RENAMED_QUESTION_KEYS[key]}")
            elif key in RETIRED_KEYS:
                warnings.append(f"{label}: {RETIRED_KEYS[key]} (ignored)")
            elif key not in QUESTION_KEYS and key != "code":  # old per-question code: one warning below
                warnings.append(f"{label}: unknown key '{key}' ignored")

        qtype = raw.get("type")
        if qtype not in TYPES:
            errors.append(f"{label}: type must be 'choice', 'text', 'scoreboard' or 'page' (got {qtype!r})")

        qtitle = raw.get("title")
        if not isinstance(qtitle, str) or not 1 <= len(qtitle.strip()) <= 200:
            errors.append(f"{label}: title is required, 1–200 characters")
            qtitle = ""

        subtitle = raw.get("subtitle", "") or ""
        if not isinstance(subtitle, str) or len(subtitle) > 200:
            errors.append(f"{label}: subtitle must be a string of at most 200 characters")
            subtitle = ""

        page_text = ""
        if "text" in raw:
            value = raw["text"]
            if qtype != "page":
                errors.append(f"{label}: text is only for pages")
            elif "image" in raw:
                errors.append(f"{label}: a page has text or image, not both")
            elif not isinstance(value, str) or not 1 <= len(value.strip()) <= 1000:
                errors.append(f"{label}: text must be 1–1000 characters")
            else:
                page_text = value.strip("\n").rstrip()
                lines = page_text.count("\n") + 1
                if lines > PAGE_TEXT_WARN_LINES:
                    warnings.append(f"question {i + 1}: info page text has {lines} lines; "
                                    f"more than {PAGE_TEXT_WARN_LINES} may not fit on the screen")
        if qtype == "page":
            if "image" in raw and subtitle:
                errors.append(f"{label}: picture pages have no subtitle")
            for key in ("options", "answer", "multiple", "word_cloud", "hide_results", "sort_answers", "time_limit"):
                if key in raw:
                    errors.append(f"{label}: pages have no {key}")

        if "code" in raw:
            old_codes.append(qid if isinstance(qid, str) else label)

        options = raw.get("options")
        opts: tuple[str, ...] = ()
        option_images: tuple[Picture | None, ...] = ()
        picture_only: list[int] = []
        if qtype == "choice":
            if not isinstance(options, list) or not 2 <= len(options) <= 8:
                errors.append(f"{label}: choice questions need 2–8 options")
            else:
                texts_: list[str] = []
                pics: list[Picture | None] = []
                for j, opt in enumerate(options):
                    pic: Picture | None = None
                    if isinstance(opt, dict):
                        extra = set(opt) - {"text", "image"}
                        if extra:
                            errors.append(f"{label}: option {j + 1} takes only `text` and `image` (got "
                                          f"{', '.join(sorted(map(str, extra)))})")
                            continue
                        if "image" not in opt:
                            errors.append(f"{label}: option {j + 1} needs `image:`; for plain text write the text itself")
                            continue
                        pic, pic_errors, pic_warnings = check_picture(
                            opt["image"], base_dir, f"{label}: option {j + 1} image")
                        errors += pic_errors
                        warnings += pic_warnings
                        text = opt.get("text")
                        if text is None:
                            if pic is not None:
                                picture_only.append(j)
                                texts_.append(letter(j))
                                pics.append(pic)
                            continue
                        opt = text
                    if not isinstance(opt, (str, int, float)) or isinstance(opt, bool):
                        errors.append(f"{label}: option {j + 1} must be text")
                        continue
                    opt = str(opt).strip()
                    if not 1 <= len(opt) <= 80:
                        errors.append(f"{label}: option {j + 1} must be 1–80 characters")
                    texts_.append(opt)
                    pics.append(pic)
                opts = tuple(texts_)
                if any(p is not None for p in pics):
                    option_images = tuple(pics)
        elif qtype == "text" and options is not None:
            errors.append(f"{label}: text questions must not have options")

        image: Picture | None = None
        if "image" in raw:
            if qtype == "scoreboard":
                errors.append(f"{label}: scoreboard items have no image")
            else:
                image, pic_errors, pic_warnings = check_picture(raw["image"], base_dir, f"{label}: image")
                errors += pic_errors
                warnings += pic_warnings

        if qtype == "scoreboard":
            if options is not None:
                errors.append(f"{label}: scoreboard items have no options")
            if "hide_results" in raw:
                errors.append(f"{label}: scoreboard items have no hide_results")
        hide = raw.get("hide_results", False)
        if qtype in ("scoreboard", "page"):
            hide = False
        elif not isinstance(hide, bool):
            errors.append(f"{label}: hide_results must be true or false")
            hide = False

        sort_answers = ""
        if "sort_answers" in raw:
            value = raw["sort_answers"]
            if qtype == "page":
                pass
            elif qtype != "text":
                errors.append(f"{label}: sort_answers is only for text questions")
            elif not isinstance(value, str) or not 1 <= len(value.strip()) <= 200:
                errors.append(f"{label}: sort_answers must be text of 1–200 characters")
            else:
                sort_answers = value.strip()

        time_limit: int | None = None
        read_time: int | None = None
        if "time_limit" in raw:
            value = raw["time_limit"]
            if qtype == "page":
                pass
            elif qtype == "scoreboard":
                errors.append(f"{label}: time_limit is not allowed on a scoreboard")
            elif isinstance(value, list):
                if len(value) == 2 and _whole(value[0], 0, 60) and (_whole(value[1], 0, 0) or _whole(value[1], 5, 600)):
                    read_time = value[0]
                    time_limit = value[1] or None
                    if read_time == 0 and time_limit is not None and time_limit < 10:
                        warnings.append(f"{label}: time_limit [0, {time_limit}] opens voting the moment you press "
                                        "Next; phones may arrive 1-3 s late, so the audience gets less time to answer")
                else:
                    errors.append(f"{label}: time_limit must be one number (seconds to answer, 5 to 600) or two: "
                                  "[seconds to read, 0 to 60, seconds to answer, 0 or 5 to 600] "
                                  "(0 seconds to answer: no limit; [0, 0] opens voting at once)")
            elif _whole(value, 5, 600):
                time_limit = value
            elif _whole(value, 0, 0):
                errors.append(f"{label}: time_limit: 0 is not allowed; leave time_limit out for no limit, "
                              "or write [0, 0] to open voting at once with no limit")
            else:
                errors.append(f"{label}: time_limit must be a whole number of seconds from 5 to 600")

        multi = False
        if "multiple" in raw:
            if qtype == "page":
                pass
            elif qtype not in ("choice", "text"):
                errors.append(f"{label}: multiple is only for choice and text questions")
            elif not isinstance(raw["multiple"], bool):
                errors.append(f"{label}: multiple must be true or false")
            else:
                multi = raw["multiple"]

        word_cloud = True
        if "word_cloud" in raw:
            if qtype == "page":
                pass
            elif qtype != "text":
                errors.append(f"{label}: word_cloud is only for text questions")
            elif not isinstance(raw["word_cloud"], bool):
                errors.append(f"{label}: word_cloud must be true or false")
            else:
                word_cloud = raw["word_cloud"]

        answer: int | None = None
        answers: tuple[int, ...] = ()
        if "answer" in raw:
            value = raw["answer"]
            if qtype == "page":
                pass
            elif qtype != "choice":
                errors.append(f"{label}: answer is only for choice questions")
            elif opts:
                def one_answer(v) -> int | None:
                    if isinstance(v, int) and not isinstance(v, bool):
                        return v - 1 if 1 <= v <= len(opts) else None
                    if isinstance(v, str):
                        return next((j for j, o in enumerate(opts)
                                     if j not in picture_only and o == v.strip()), None)
                    return None

                is_list = isinstance(value, list)
                if is_list and not value:
                    errors.append(f"{label}: answer list must not be empty")
                else:
                    found = [one_answer(v) for v in (value if is_list else [value])]
                    if any(f is None for f in found):
                        if option_images:
                            errors.append(f"{label}: answer must be 1–{len(opts)}; "
                                          "picture options are given by number")
                        else:
                            errors.append(f"{label}: answer must be 1–{len(opts)} or one of the options")
                    elif len(set(found)) != len(found):
                        errors.append(f"{label}: answer lists an option twice")
                    elif multi or len(found) >= 2:
                        multi = True
                        answers = tuple(sorted(found))
                    else:
                        answer = found[0]

        questions.append(
            Question(
                id=qid if isinstance(qid, str) else "",
                type=qtype if qtype in TYPES else "choice",
                title=qtitle.strip(),
                subtitle=subtitle.strip(),
                options=opts,
                hide_results=hide,
                sort_answers=sort_answers,
                time_limit=time_limit,
                answer=answer,
                multi=multi,
                word_cloud=word_cloud,
                answers=answers,
                read_time=read_time,
                image=image,
                option_images=option_images,
                picture_only=tuple(picture_only),
                text=page_text,
            )
        )

    if audience != "named" and any(q.type == "scoreboard" for q in questions):
        errors.append("scoreboard items need `audience: named` at the top of the file")
    if old_codes:
        warnings.append(QUESTION_CODE_RETIRED.format(where=", ".join(old_codes)))
    theme, theme_errors, theme_warnings = parse_theme(
        data.get("theme"), base_dir, has_quiz=any(q.is_quiz for q in questions))
    errors += theme_errors
    warnings += theme_warnings
    rich_map: dict[str, list[Segment]] = {}
    texts = [("title", title), ("subtitle", file_subtitle)]
    for q in questions:
        label = f"question '{q.id}'" if q.id else "question"
        texts += [(f"{label}: title", q.title), (f"{label}: subtitle", q.subtitle)]
        texts += [(f"{label}: option {j + 1}", o) for j, o in enumerate(q.options) if j not in q.picture_only]
        texts += [(f"{label}: text line {j + 1}", line) for j, (_, line) in enumerate(q.text_lines)]
    for where, text in texts:
        text = text.strip() if isinstance(text, str) else ""
        if not text:
            continue
        if not math:
            if has_math(text):
                warnings.append(f"{where}: has $; add `math: true` at the top to show $...$ as a formula "
                                "(and write \\$ for a dollar sign)")
            continue
        try:
            rich_map[text] = rich(text)
        except MathError as e:
            errors.append(f"{where}: {e}")
    if errors:
        raise QuestionFileError(errors)
    qf = QuestionFile(
        title=title.strip(), language=language, questions=tuple(questions),
        subtitle=file_subtitle.strip(), code=session_code, audience=audience,
        ai_moderation=ai_moderation, theme=theme, math=math, rich=rich_map,
    )
    return qf, warnings
