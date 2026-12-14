"""Live check of AI proposals with the real `claude -p`. Run by hand, outside the sandbox (it needs the network):

    uv run --directory console python tools/ai_live_check.py [--sheet-only] [--out DIR] [path/to/picture.png]

Proves what the offline tests cannot: that `--input-format stream-json` with `--output-format stream-json
--verbose` returns a final `result` line with `structured_output`, that a picture attachment reaches the model,
and that a proposal passes the core checks. Then it converts quiz sheets: a 2-page PDF drawn here (numbered
questions; a red circuit and a blue bar chart as figures) and a photo-like JPEG of a page stored sideways with an
EXIF turn, both with a student's green answer marks near the figures; then only questions 2 and 5 from the PDF.
A sheet passes when every question's text is found, every figure question has a picture (and no other picture
is made), each crop holds at least 60 % of its figure's colored pixels, is at most 3 times the figure's area and
holds at most 5 % of the green answer mark. The crop boxes are printed; the sheet files, the accepted sets and the crops are kept in --out (default: a new temp folder).
Never run by pytest. Prints PASS or FAIL for each step.
"""
import difflib
import io
import re
import struct
import sys
import tempfile
import zlib
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

from simple_ars_console import sources
from simple_ars_console.aidetect import find_claude
from simple_ars_console.aiq import Attachment, ProposalError, Proposals, make_claude_call
from simple_ars_console.sets import SetStore


def red_png(size: int = 64) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data))
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * size for _ in range(size))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def step(name: str, ok: bool, detail: str = "") -> bool:
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""))
    return ok


# ---- quiz sheets --------------------------------------------------------------------------------------------

RED, BLUE, GREEN = (210, 20, 20), (30, 70, 210), (20, 170, 60)  # green: the answer marks a student made
# (page, number, text, options, figure color or None)
SHEET = [
    (1, 1, "What is the unit of electrical resistance?", ["Volt", "Ampere", "Ohm", "Watt"], None),
    (1, 2, "In the circuit below, how many resistors are connected in series?", ["1", "2", "3", "4"], "red"),
    (1, 3, "Which material is a good conductor of electricity?", ["Rubber", "Copper", "Glass", "Wood"], None),
    (2, 4, "The bar chart shows rainfall in four months. Which month had the most rain?",
     ["March", "April", "May", "June"], "blue"),
    (2, 5, "Which gas do plants take in for photosynthesis?", ["Oxygen", "Nitrogen", "Carbon dioxide", "Helium"], None),
]


def draw_circuit(d: ImageDraw.ImageDraw, x: int, y: int) -> None:
    """A red loop with a battery and three resistor zigzags, about 520 x 300 px."""
    w, h, lw = 520, 300, 5
    d.line((x, y, x + w, y), fill=RED, width=lw)
    d.line((x + w, y, x + w, y + h), fill=RED, width=lw)
    d.line((x, y + h, x + w, y + h), fill=RED, width=lw)
    d.line((x, y, x, y + 110), fill=RED, width=lw)
    d.line((x - 30, y + 110, x + 30, y + 110), fill=RED, width=lw)  # battery
    d.line((x - 15, y + 135, x + 15, y + 135), fill=RED, width=lw)
    d.line((x, y + 135, x, y + h), fill=RED, width=lw)
    for k in range(3):  # resistors on the top wire
        x0 = x + 70 + k * 150
        d.rectangle((x0, y - 12, x0 + 90, y + 12), fill="white")
        pts = [(x0 + i * 15, y + (0 if i in (0, 6) else (-14 if i % 2 else 14))) for i in range(7)]
        d.line(pts, fill=RED, width=lw)


def draw_bars(d: ImageDraw.ImageDraw, x: int, y: int, font) -> None:
    """A blue bar chart with black axes, about 560 x 320 px."""
    d.line((x, y, x, y + 300), fill="black", width=3)
    d.line((x, y + 300, x + 560, y + 300), fill="black", width=3)
    for k, (name, value) in enumerate((("Mar", 120), ("Apr", 210), ("May", 280), ("Jun", 160))):
        x0 = x + 40 + k * 130
        d.rectangle((x0, y + 300 - value, x0 + 80, y + 298), fill=BLUE)
        d.text((x0 + 10, y + 308), name, fill="black", font=font)


def sheet_pages() -> list[Image.Image]:
    """The two pages of the sheet at 150 dpi (A4, 1240 x 1754)."""
    font, big = ImageFont.load_default(size=30), ImageFont.load_default(size=40)
    pages = []
    for n in (1, 2):
        im = Image.new("RGB", (1240, 1754), "white")
        d = ImageDraw.Draw(im)
        d.text((100, 80), f"Science quiz - page {n}", fill="black", font=big)
        y = 200
        for page, num, text, options, fig in SHEET:
            if page != n:
                continue
            words, line, lines = text.split(), "", []
            for w in words:
                if d.textlength(line + " " + w, font=font) > 1000:
                    lines.append(line)
                    line = w
                else:
                    line = (line + " " + w).strip()
            lines.append(line)
            d.text((100, y), f"{num}.", fill="black", font=font)
            for ln in lines:
                d.text((150, y), ln, fill="black", font=font)
                y += 44
            y += 10
            if fig == "red":
                draw_circuit(d, 260, y + 30)
                y += 380
            elif fig == "blue":
                draw_bars(d, 250, y + 10, font)
                y += 380
            for k, opt in enumerate(options):
                d.text((150 + (k % 2) * 450, y + (k // 2) * 46), f"({'ABCD'[k]}) {opt}", fill="black", font=font)
            if fig == "red":  # the answer circled under the circuit
                d.ellipse((135, y + 40, 215, y + 96), outline=GREEN, width=5)
            if fig == "blue":  # the answer written next to the chart
                d.text((870, y - 230), "Ans: C", fill=GREEN, font=big)
                d.line((880, y - 170, 900, y - 150, 940, y - 200), fill=GREEN, width=5)
            y += 160
        pages.append(im)
    return pages


def sheet_pdf(pages: list[Image.Image]) -> bytes:
    b = io.BytesIO()
    pages[0].save(b, format="PDF", resolution=150, save_all=True, append_images=pages[1:])
    return b.getvalue()


def photo_jpeg(page: Image.Image) -> bytes:
    """The page as a phone photo: warm paper, a little noise, stored sideways with EXIF orientation 6."""
    im = page.convert("RGB")
    im = Image.blend(im, Image.new("RGB", im.size, (235, 225, 205)), 0.12)
    noise = Image.effect_noise(im.size, 18).convert("RGB")
    im = Image.blend(im, noise, 0.05)
    stored = im.transpose(Image.Transpose.ROTATE_90)  # shown upright after a 90 degree clockwise turn
    exif = Image.Exif()
    exif[0x0112] = 6
    b = io.BytesIO()
    stored.save(b, format="JPEG", quality=85, exif=exif.tobytes())
    return b.getvalue()


def color_mask(im: Image.Image, color: str) -> Image.Image:
    """Pixels of the figure's color, as an L mask (255 = the color)."""
    def pick(px):
        r, g, b = px
        if color == "red":
            return 255 if r > 140 and g < 110 and b < 110 and r - g > 70 else 0
        return 255 if b > 140 and r < 120 and b - r > 60 else 0
    def pick_any(px):
        r, g, b = px
        if color == "green":
            return 255 if g > 120 and r < 110 and b < 130 and g - r > 50 else 0
        return pick(px)
    rgb = im.convert("RGB")
    pixels = getattr(rgb, "get_flattened_data", rgb.getdata)()
    return Image.frombytes("L", rgb.size, bytes(pick_any(px) for px in pixels))


def count(mask: Image.Image) -> int:
    return mask.histogram()[255]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", str(text).lower())).strip()


def check_sheet(label: str, answer: dict, pages: list, st: dict, expected: list, out: Path) -> bool:
    """Compare a ready proposal with the sheet; print each crop box and how much of the figure it holds."""
    good = True
    qs = st["set"]["questions"]
    embeds = {e.get("path"): e for e in answer.get("embed") or [] if isinstance(e, dict)}
    for page, num, text, options, fig in expected:
        best = max(qs, key=lambda q: difflib.SequenceMatcher(None, norm(q.get("title")), norm(text)).ratio())
        ratio = difflib.SequenceMatcher(None, norm(best.get("title")), norm(text)).ratio()
        opts = [str(o.get("text") if isinstance(o, dict) else o) for o in best.get("options") or []]
        opts_ok = all(any(norm(o) == norm(e) or norm(e) in norm(o) for o in opts) for e in options)
        good &= step(f"{label}: question {num} text", ratio >= 0.8 and opts_ok,
                     f"ratio {ratio:.2f}, title {best.get('title')!r}, options {opts}")
        if not fig:
            continue
        path = best.get("image")
        e = embeds.get(path)
        if not path or not e:
            good &= step(f"{label}: question {num} has a picture", False, f"image {path!r}")
            continue
        n, box = e.get("page"), e.get("box")
        src = pages[n - 1]
        im = Image.open(io.BytesIO(src.raw))
        mask = color_mask(im, fig)
        total = count(mask)
        fb = mask.getbbox()
        cut = (0, 0, src.width, src.height) if box is None else sources.crop_box(box, src.width, src.height)
        inside = count(mask.crop(cut))
        marks = color_mask(im, "green")
        mark_total, mark_inside = count(marks), count(marks.crop(cut))
        mark_share = mark_inside / mark_total if mark_total else 0.0
        fig_area = (fb[2] - fb[0]) * (fb[3] - fb[1]) if fb else 0
        cut_area = (cut[2] - cut[0]) * (cut[3] - cut[1])
        share = inside / total if total else 0.0
        times = cut_area / fig_area if fig_area else float("inf")
        print(f"     {label} q{num}: page {n} ({src.width} x {src.height}), box {box}, cut {cut}, "
              f"figure {fb}, {share:.0%} of the figure inside, crop {times:.2f} x the figure's area, "
              f"{mark_share:.0%} of the answer mark inside")
        Image.open(io.BytesIO(sources.crop(src, box))).save(out / f"{label}-q{num}.png")
        good &= step(f"{label}: question {num} picture holds its figure", share >= 0.6 and times <= 3.0,
                     f"{share:.0%} inside, {times:.2f} x area")
        good &= step(f"{label}: question {num} picture leaves out the answer mark", mark_share <= 0.05,
                     f"{mark_share:.0%} of the green answer mark inside")
    return good


def run_sheet(label: str, call, store: SetStore, attachments: list[Attachment], expected: list, out: Path,
              request: str = "Convert this quiz sheet into a question set.") -> bool:
    answers = []

    def recording(prompt, atts):
        a = call(prompt, atts)
        answers.append(a)
        return a
    recording.supports_attachments = True
    p = Proposals(store, recording)
    p.start("create", request, None, attachments)
    p.wait(600)
    st = p.status()
    if not step(f"{label}: proposal is ready", st["state"] == "ready", st["error"] or st["summary"]):
        return False
    (out / f"{label}.yaml").write_text(yaml.safe_dump(st["set"], allow_unicode=True, sort_keys=False), encoding="utf-8")
    pages = list(p._pages)
    good = step(f"{label}: {len(st['set']['questions'])} questions for {len(expected)} on the sheet",
                len(st["set"]["questions"]) == len(expected))
    good &= check_sheet(label, answers[-1], pages, st, expected, out)
    used = {v for q in st["set"]["questions"]
            for v in [q.get("image")] + [o.get("image") for o in q.get("options") or [] if isinstance(o, dict)] if v}
    figures = sum(1 for q in expected if q[4])
    good &= step(f"{label}: {len(used)} pictures for {figures} figure questions", len(used) == figures, str(sorted(used)))
    stem = p.accept()
    good &= step(f"{label}: accepted set passes the core check", store.check(stem).ok,
                 str(store.yaml_path(stem).parent))
    return good


def main() -> int:
    exe = find_claude()
    if not exe:
        print("FAIL Claude Code not found")
        return 1
    args = sys.argv[1:]
    sheet_only = "--sheet-only" in args
    args = [a for a in args if a != "--sheet-only"]
    out = Path(tempfile.mkdtemp(prefix="console-ai-live-"))
    if "--out" in args:
        i = args.index("--out")
        out = Path(args[i + 1])
        del args[i:i + 2]
    out.mkdir(parents=True, exist_ok=True)
    picture = Path(args[0]).read_bytes() if args else red_png()
    good = True
    # the sets are kept in --out/data for a look afterwards
    (out / "data" / "sets").mkdir(parents=True, exist_ok=True)
    (out / "data" / "backups").mkdir(parents=True, exist_ok=True)
    store = SetStore(out / "data")
    call = make_claude_call(exe)

    pages = sheet_pages()
    pdf = sheet_pdf(pages)
    (out / "quiz-sheet.pdf").write_bytes(pdf)
    photo = photo_jpeg(pages[1])
    (out / "quiz-sheet-page2-photo.jpg").write_bytes(photo)
    good &= run_sheet("pdf", call, store, [Attachment("quiz-sheet.pdf", "application/pdf", pdf)], SHEET, out)
    good &= run_sheet("photo", call, store, [Attachment("IMG_2041.jpg", "image/jpeg", photo)],
                      [q for q in SHEET if q[0] == 2], out)
    good &= run_sheet("pick", call, store, [Attachment("quiz-sheet.pdf", "application/pdf", pdf)],
                      [q for q in SHEET if q[1] in (2, 5)], out,
                      "Take only questions 2 and 5 from this quiz sheet and make a question set from them.")
    if sheet_only:
        print(f"Files: {out}")
        print("ALL PASS" if good else "SOME FAILED")
        return 0 if good else 1

    p = Proposals(store, call)
    p.start("create", "Make a 2-question English quiz about primary colors. Use the attached picture as the "
                      "picture of question 1.", None, [Attachment("picture.png", "image/png", picture)])
    p.wait(480)
    st = p.status()
    good &= step("text + picture proposal is ready", st["state"] == "ready", st["error"] or st["summary"])
    if st["state"] == "ready":
        good &= step("check passed", st["check"].ok, "; ".join(st["check"].errors))
        good &= step("picture embedded", "image" in str(st["set"]), "")
        stem = p.accept()
        good &= step("accepted set passes the core check", store.check(stem).ok)

        p2 = Proposals(store, call)
        p2.start("modify", "Add a third question about a mixing colors.", stem, [])
        p2.wait(480)
        st2 = p2.status()
        good &= step("modify proposal is ready", st2["state"] == "ready" and st2["check"].ok, st2["error"])
        if st2["state"] == "ready":
            good &= step("modify added a question", len(st2["set"]["questions"]) >= 3)
            p2.discard()

    pdf_attach = None
    for candidate in Path(__file__).parents[2].rglob("*.pdf"):
        if candidate.stat().st_size < 2_000_000:
            pdf_attach = candidate
            break
    if pdf_attach:
        p3 = Proposals(store, call)
        try:
            p3.start("create", "Make a 2-question quiz from the attached PDF.", None,
                     [Attachment(pdf_attach.name, "application/pdf", pdf_attach.read_bytes())])
        except ProposalError as e:
            print(f"SKIP PDF attachment ({pdf_attach.name}): {e}")
        else:
            p3.wait(480)
            good &= step(f"PDF attachment ({pdf_attach.name})", p3.status()["state"] == "ready", p3.status()["error"])
    else:
        print("SKIP PDF attachment: no small PDF found")
    print(f"Files: {out}")
    print("ALL PASS" if good else "SOME FAILED")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
