"""Write the add-in manifest with the published address replaced by another one.

For trying the add-in on real PowerPoint through a tunnel before it is published:

    python tools/dev_manifest.py --base https://<tunnel>.trycloudflare.com/ --out dev-manifest.xml
"""
import argparse
import sys
from pathlib import Path

PUBLISHED = "https://samsonchen.github.io/simple-ars/powerpoint/"
MANIFEST = Path(__file__).resolve().parents[1] / "site" / "manifest.xml"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--base", required=True, help="new address of the site's powerpoint/ folder; ends with /")
    p.add_argument("--out", help="file to write (default: standard output)")
    args = p.parse_args()
    if not args.base.endswith("/"):
        p.error("--base must end with /")
    text = MANIFEST.read_text(encoding="utf-8").replace(PUBLISHED, args.base)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
