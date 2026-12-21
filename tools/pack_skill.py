#!/usr/bin/env python3
"""Pack the /make-ars-questions skill and the twelve sample question files (with the two party logos and the
pictures of the picture sample) into a zip
for the website. Standard library only (runs on the Pages runner's python3).

    python3 tools/pack_skill.py [--out PATH] [--slides-out PATH] [--sample-out PATH]

Also packs the /add-ars-to-slides skill (every git-tracked file of its folder) into its own zip, and copies
its sample deck to the downloads folder so the website can link to it.
"""
import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "make-ars-questions"
SKILL_DIR = ROOT / ".claude" / "skills" / NAME
SKILL_FILES = ("SKILL.md", "rules.md")
SAMPLES = (
    "sample.yaml",
    "sample.zh-TW.yaml",
    "sample-party.yaml",
    "sample-party.zh-TW.yaml",
    "sample-quiz.yaml",
    "sample-quiz.zh-TW.yaml",
    "sample-pop-culture.yaml",
    "sample-pop-culture.zh-TW.yaml",
    "sample-math.yaml",
    "sample-math.zh-TW.yaml",
    "sample-pictures.yaml",
    "sample-pictures.zh-TW.yaml",
    "sample-classroom.yaml",
    "sample-classroom.zh-TW.yaml",
)
LOGOS = ("sample-party.svg", "sample-party.zh-TW.svg")
FIGURES = "figures/sample-pictures"  # the picture sample's pictures, same path inside examples/
DEFAULT_OUT = ROOT / "site" / "downloads" / f"{NAME}.zip"
SLIDES_NAME = "add-ars-to-slides"
SLIDES_DIR = ROOT / ".claude" / "skills" / SLIDES_NAME
DEFAULT_SLIDES_OUT = ROOT / "site" / "downloads" / f"{SLIDES_NAME}.zip"
SAMPLE_DECK = SLIDES_DIR / "examples" / "simple-ars-sample-deck.html"
DEFAULT_SAMPLE_OUT = ROOT / "site" / "downloads" / SAMPLE_DECK.name


def slides_files() -> list[Path]:
    """Every git-tracked file of the slides skill; without git, walk the folder (no caches, no dot files)."""
    try:
        r = subprocess.run(["git", "ls-files", "-z", "--", str(SLIDES_DIR)], cwd=ROOT, capture_output=True,
                           text=True, check=True)
        files = [ROOT / n for n in r.stdout.split("\0") if n]
        if files:
            return sorted(files)
    except (OSError, subprocess.CalledProcessError):
        pass
    return sorted(
        f for f in SLIDES_DIR.rglob("*")
        if f.is_file() and not f.suffix == ".pyc"
        and not any(p == "__pycache__" or p.startswith(".") for p in f.relative_to(SLIDES_DIR).parts)
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--slides-out", type=Path, default=DEFAULT_SLIDES_OUT)
    ap.add_argument("--sample-out", type=Path, default=DEFAULT_SAMPLE_OUT)
    args = ap.parse_args()
    out = args.out

    entries = [(SKILL_DIR / n, f"{NAME}/{n}") for n in SKILL_FILES]
    entries += [(ROOT / "questions" / n, f"{NAME}/examples/{n}") for n in SAMPLES]
    entries += [(ROOT / "questions" / "logos" / n, f"{NAME}/examples/logos/{n}") for n in LOGOS]
    entries += [(f, f"{NAME}/examples/{FIGURES}/{f.name}") for f in sorted((ROOT / "questions" / FIGURES).iterdir()) if f.suffix in (".png", ".jpg")]
    missing = [str(src) for src, _ in entries if not src.is_file()]
    if missing:
        print("pack_skill: missing files:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            z.write(src, arc)
    print(f"wrote {out} ({len(entries)} files)")

    slides = slides_files()
    if not slides:
        print(f"pack_skill: no files in {SLIDES_DIR}", file=sys.stderr)
        return 1
    args.slides_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.slides_out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in slides:
            z.write(f, f"{SLIDES_NAME}/{f.relative_to(SLIDES_DIR).as_posix()}")
    print(f"wrote {args.slides_out} ({len(slides)} files)")

    if not SAMPLE_DECK.is_file():
        print(f"pack_skill: missing file:\n  {SAMPLE_DECK}", file=sys.stderr)
        return 1
    args.sample_out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SAMPLE_DECK, args.sample_out)
    print(f"wrote {args.sample_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
