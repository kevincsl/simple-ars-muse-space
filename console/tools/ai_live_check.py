"""Live check of AI proposals with the real `claude -p`. Run by hand, outside the sandbox (it needs the network):

    uv run --directory console python console/tools/ai_live_check.py [path/to/picture.png]

Proves what the offline tests cannot: that `--input-format stream-json` with `--output-format stream-json
--verbose` returns a final `result` line with `structured_output`, that a picture attachment reaches the model,
and that a proposal passes the core checks. Never run by pytest. Prints PASS or FAIL for each step.
"""
import struct
import sys
import tempfile
import zlib
from pathlib import Path

from simple_ars_console.aidetect import find_claude
from simple_ars_console.aiq import Attachment, Proposals, make_claude_call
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


def main() -> int:
    exe = find_claude()
    if not exe:
        print("FAIL Claude Code not found")
        return 1
    picture = Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else red_png()
    good = True
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "sets").mkdir()
        (Path(tmp) / "backups").mkdir()
        store = SetStore(Path(tmp))
        call = make_claude_call(exe)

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
            p3.start("create", "Make a 2-question quiz from the attached PDF.", None,
                     [Attachment(pdf_attach.name, "application/pdf", pdf_attach.read_bytes())])
            p3.wait(480)
            good &= step(f"PDF attachment ({pdf_attach.name})", p3.status()["state"] == "ready", p3.status()["error"])
        else:
            print("SKIP PDF attachment: no small PDF found")
    print("ALL PASS" if good else "SOME FAILED")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
