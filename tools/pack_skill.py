#!/usr/bin/env python3
"""Pack the /make-ars-questions skill and the fourteen sample question files (with the two party logos and the
pictures of the two picture samples) into a zip
for the website. Standard library only (runs on the Pages runner's python3).

    python3 tools/pack_skill.py [--out PATH]
"""
import argparse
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
    "sample-math-ee.yaml",
    "sample-math-ee.zh-TW.yaml",
)
LOGOS = ("sample-party.svg", "sample-party.zh-TW.svg")
FIGURES = ("figures/sample-pictures", "figures/sample-math-ee")  # the samples' pictures, same paths inside examples/
DEFAULT_OUT = ROOT / "site" / "downloads" / f"{NAME}.zip"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    out = ap.parse_args().out

    entries = [(SKILL_DIR / n, f"{NAME}/{n}") for n in SKILL_FILES]
    entries += [(ROOT / "questions" / n, f"{NAME}/examples/{n}") for n in SAMPLES]
    entries += [(ROOT / "questions" / "logos" / n, f"{NAME}/examples/logos/{n}") for n in LOGOS]
    for folder in FIGURES:
        entries += [(f, f"{NAME}/examples/{folder}/{f.name}") for f in sorted((ROOT / "questions" / folder).glob("*.png"))]
    missing = [str(src) for src, _ in entries if not src.is_file()]
    if missing:
        print("pack_skill: missing files:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            z.write(src, arc)
    print(f"wrote {out} ({len(entries)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
