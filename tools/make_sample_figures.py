"""Draw the pictures used by questions/sample-pictures.yaml and its zh-TW version.

Simple black line drawings on white, with no words or numbers in them, so both samples can share them.
Each one is a small palette PNG (well under 150 KB), so simple_ars sends it as it is. The info-page
picture is drawn at projector size (1920x1080), because info-page pictures are never shrunk. The bouncing
ball is a small animated GIF (animated GIFs are always sent as they are, so keep them small).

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

    def frame(self) -> Image.Image:
        img = self.img.resize((self.w, self.h), Image.LANCZOS)
        return img.convert("L").quantize(colors=16)

    def save(self, name: str) -> None:
        path = OUT / name
        self.frame().save(path, optimize=True)
        _report(path)


def _report(path: Path) -> None:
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



def polygon(name: str, sides: int) -> None:
    p = Pen(400, 400)
    r = 150
    start = -math.pi / 2 + (math.pi / sides if sides % 2 == 0 else 0)
    pts = [(200 + r * math.cos(start + 2 * math.pi * i / sides), 210 + r * math.sin(start + 2 * math.pi * i / sides))
           for i in range(sides)]
    p.line(*pts, pts[0], width=8)
    p.save(name)


def bouncing_ball(name: str, bounces: int = 3) -> None:
    """An animated GIF: a ball dropped onto the floor bounces `bounces` times, lower each time, then rests."""
    w, h, r, floor = 480, 320, 26, 280
    heights = [220 * 0.55 ** i for i in range(bounces + 1)]  # the drop, then each bounce
    ys: list[float] = []
    for i, top in enumerate(heights):
        steps = 8 if i == 0 else max(4, round(8 * math.sqrt(top / heights[0])))
        fall = [floor - r - top * (1 - (k / steps) ** 2) for k in range(steps + 1)]
        ys += fall[1:] if i == 0 else [*reversed(fall[1:-1]), *fall]
    ys = [floor - r - heights[0], *ys]
    frames, durations = [], []
    for k, y in enumerate(ys):
        p = Pen(w, h)
        p.line((40, floor), (w - 40, floor), width=6)
        p.circle(w / 2, y, r, width=7, fill="white")
        frames.append(p.frame())
        durations.append(900 if k == 0 else 1600 if k == len(ys) - 1 else 50)
    path = OUT / name
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    _report(path)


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
    bouncing_ball("bouncing-ball.gif")


if __name__ == "__main__":
    main()
