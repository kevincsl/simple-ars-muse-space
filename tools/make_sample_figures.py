"""Draw the pictures used by questions/sample-pictures.yaml and its zh-TW version.

Simple black line drawings on white, with no words or numbers in them, so both samples can share them.
Each one is a small palette PNG (well under 150 KB), so simple_ars sends it as it is. The info-page
picture is drawn at projector size (1920x1080), because info-page pictures are never shrunk.

    uv run --with pillow python tools/make_sample_figures.py
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "questions" / "figures" / "sample-pictures"
SCALE = 3  # draw large, then scale down for smooth lines
INK = (30, 30, 30)
LINE = 8


class Pen:
    def __init__(self, w: int, h: int) -> None:
        self.w, self.h = w, h
        self.img = Image.new("RGB", (w * SCALE, h * SCALE), "white")
        self.d = ImageDraw.Draw(self.img)

    def line(self, *pts: tuple[float, float], width: float = LINE) -> None:
        p = [(x * SCALE, y * SCALE) for x, y in pts]
        self.d.line(p, fill=INK, width=round(width * SCALE), joint="curve")
        r = width * SCALE / 2
        for x, y in p:  # round ends
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=INK)

    def circle(self, cx: float, cy: float, r: float, width: float = LINE, fill=None) -> None:
        s = SCALE
        self.d.ellipse(((cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s),
                       outline=INK, width=round(width * s), fill=fill)

    def dot(self, cx: float, cy: float, r: float) -> None:
        s = SCALE
        self.d.ellipse(((cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s), fill=INK)

    def save(self, name: str) -> None:
        img = self.img.resize((self.w, self.h), Image.LANCZOS)
        img = img.convert("L").quantize(colors=16)
        path = OUT / name
        img.save(path, optimize=True)
        print(f"{path.relative_to(OUT.parent.parent.parent)}: {path.stat().st_size / 1024:.1f} KB")


def clock() -> None:
    """A clock face with tick marks, showing three o'clock."""
    p = Pen(600, 600)
    cx = cy = 300
    p.circle(cx, cy, 250, width=10)
    for i in range(60):
        a = math.radians(i * 6)
        long = i % 5 == 0
        r1 = 205 if long else 228
        p.line((cx + r1 * math.sin(a), cy - r1 * math.cos(a)),
               (cx + 238 * math.sin(a), cy - 238 * math.cos(a)), width=9 if long else 3)
    p.line((cx, cy), (cx, cy - 190), width=8)  # minute hand on 12
    p.line((cx, cy), (cx + 130, cy), width=14)  # hour hand on 3
    p.dot(cx, cy, 14)
    p.save("clock.png")


def battery(p: Pen, x: float, y: float) -> None:
    """A battery on a vertical wire at x, centred on y: long plate on top, short plate below."""
    p.line((x - 45, y - 12), (x + 45, y - 12), width=7)
    p.line((x - 22, y + 12), (x + 22, y + 12), width=12)


def bulb(p: Pen, x: float, y: float) -> None:
    """A bulb on a horizontal wire: a circle with a cross."""
    r = 40
    p.d.ellipse(((x - r) * SCALE, (y - r) * SCALE, (x + r) * SCALE, (y + r) * SCALE), fill="white")
    p.circle(x, y, r)
    k = r * 0.7
    p.line((x - k, y - k), (x + k, y + k), width=5)
    p.line((x - k, y + k), (x + k, y - k), width=5)


def circuit(name: str, kind: str) -> None:
    """A loop with a battery on the left and a bulb on top; `kind` breaks it in different ways."""
    p = Pen(500, 400)
    left, right, top, bottom = 90, 410, 90, 320
    mid_y = (top + bottom) / 2
    bx = (left + right) / 2
    if kind == "closed":
        p.line((left, mid_y - 12), (left, top), (right, top), (right, bottom), (left, bottom), (left, mid_y + 12))
        battery(p, left, mid_y)
    elif kind == "open-switch":
        p.line((left, mid_y - 12), (left, top), (right, top), (right, bottom), (bx + 40, bottom))
        p.line((bx - 40, bottom), (left, bottom), (left, mid_y + 12))
        p.dot(bx - 40, bottom, 9)
        p.dot(bx + 40, bottom, 9)
        p.line((bx - 40, bottom), (bx + 30, bottom - 50))  # the switch lever, lifted
        battery(p, left, mid_y)
    elif kind == "one-end":
        # Both bulb wires go to the top of the battery; the bottom of the battery is not connected.
        p.line((left, mid_y - 12), (left, top), (right, top), (right, bottom - 40), (left + 110, bottom - 40),
               (left + 110, top + 45), (left, top + 45))
        p.dot(left, top + 45, 10)  # joined to the same end of the battery
        p.line((left, mid_y + 12), (left, mid_y + 50))  # the other end leads nowhere
        battery(p, left, mid_y)
    elif kind == "no-battery":
        p.line((left, top), (right, top), (right, bottom), (left, bottom), (left, top))
    bulb(p, bx, top)
    p.save(name)


def lit_circuit() -> None:
    """For the info page: the closed circuit at projector size, with the bulb glowing and arrows
    showing the current going round the loop."""
    p = Pen(1920, 1080)
    left, right, top, bottom = 460, 1460, 260, 860
    mid_y = (top + bottom) / 2
    bx = (left + right) / 2
    w = 14
    p.line((left, mid_y - 30), (left, top), (right, top), (right, bottom), (left, bottom), (left, mid_y + 30),
           width=w)
    p.line((left - 110, mid_y - 30), (left + 110, mid_y - 30), width=16)  # battery: long plate
    p.line((left - 55, mid_y + 30), (left + 55, mid_y + 30), width=28)  # short plate
    r = 95
    for i in range(12):  # the glow
        a = math.radians(i * 30)
        p.line((bx + (r + 40) * math.cos(a), top + (r + 40) * math.sin(a)),
               (bx + (r + 105) * math.cos(a), top + (r + 105) * math.sin(a)), width=10)
    p.d.ellipse(((bx - r) * SCALE, (top - r) * SCALE, (bx + r) * SCALE, (top + r) * SCALE), fill="white")
    p.circle(bx, top, r, width=w)
    k = r * 0.7
    p.line((bx - k, top - k), (bx + k, top + k), width=10)
    p.line((bx - k, top + k), (bx + k, top - k), width=10)

    def arrow(x: float, y: float, dx: float, dy: float) -> None:
        """A chevron at (x, y) pointing along (dx, dy), set just inside the loop."""
        s = 34
        px, py = -dy, dx  # sideways
        p.line((x - dx * s + px * s, y - dy * s + py * s), (x, y), (x - dx * s - px * s, y - dy * s - py * s),
               width=10)

    inset = 60
    arrow(right - inset, mid_y, 0, 1)  # down the right side
    arrow(bx, bottom - inset, -1, 0)  # left along the bottom
    arrow(left + (bx - left) / 2, top + inset, 1, 0)  # right along the top, before the bulb
    arrow(bx + (right - bx) / 2, top + inset, 1, 0)  # and after it
    p.save("page-lit-circuit.png")


def polygon(name: str, sides: int) -> None:
    p = Pen(400, 400)
    r = 150
    start = -math.pi / 2 + (math.pi / sides if sides % 2 == 0 else 0)
    pts = [(200 + r * math.cos(start + 2 * math.pi * i / sides), 210 + r * math.sin(start + 2 * math.pi * i / sides))
           for i in range(sides)]
    p.line(*pts, pts[0], width=8)
    p.save(name)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    clock()
    circuit("circuit-closed.png", "closed")
    circuit("circuit-open-switch.png", "open-switch")
    circuit("circuit-one-end.png", "one-end")
    circuit("circuit-no-battery.png", "no-battery")
    polygon("triangle.png", 3)
    polygon("square.png", 4)
    polygon("hexagon.png", 6)
    lit_circuit()


if __name__ == "__main__":
    main()
