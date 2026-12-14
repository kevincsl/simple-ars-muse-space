import sys

from . import __version__


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--version" in args:
        print(f"simple-ars-console {__version__}")
        return 0
    print("simple-ars-console: nothing to run yet (use --version).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
