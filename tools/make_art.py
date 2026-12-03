#!/usr/bin/env python3
"""
Generates every animation and picture of the Coin Flip app. Nothing is read from disk: each pixel is computed
here and the random parts use fixed seeds, so two runs give identical files.

    src/animations/coin.anim     idle, charge, flip_heads, flip_tails, rest_heads, rest_tails
    src/animations/dice.anim     idle, charge, roll_1 .. roll_6, rest_1 .. rest_6
    src/animations/number.anim   idle, charge, draw, rest
    src/animations/dice2_left.anim, dice2_right.anim              two dice, played one over the other: the sections
                                                                  of dice.anim in each, frame for frame alike
    src/images/sum_0.png .. sum_9.png, sum_gold_0.png .. sum_gold_9.png   the two dice's total, 16 px tall digits
    src/images/back_heads.png, back_tails.png, back_coin.png      the coin's faces, and the coin turning
    src/images/back_dice_1.png .. back_dice_6.png                 the die's faces
    src/images/back_number.png                                    the lottery ball
    src/images/icon_source.png   16x16 RGBA, the coin the app icons are made from
    tools/sheets/*.png           every section enlarged, to look at without a bar (not committed)

The animations are 72x16 at 25 fps for the front display; the back pictures are 44x44, gray + alpha.

Run it with the project's Python (3.14 + Pillow):

    /Users/MortzArt/Documents/fun-projects/busybar/.tools/venv/bin/python tools/make_art.py

The .anim files are packed with the firmware's own encoder (scripts/seq2anim.py). FIRMWARE points at a copy of
busybar-firmware; without it the copy in <busybar>/.tools is used.

Coin, die and number ball are at home in x 2..15, y 1..14, and leave x >= 19 to the app's text in idle, charge, rest
and the last frame of a one-shot (the number ball: in every frame). The pair of dice is at home in the corners,
x 1..14 and x 57..70, and leaves the middle, x 17..54, to the app in the same frames.
  The coin: a two-metal token. Heads is gold with a crown, tails is silver with a crescent moon and a star.
  The die: ivory, seen from above, with unlit pixels for pips and a big red pip for the one.
  The number: a blue lottery ball with a '#' on its label.
The animations only use fully opaque or fully transparent pixels and a small fixed set of colors: frames are stored
as differences, and a color seen before costs one byte.
"""

import hashlib
import json
import math
import os
import random
import struct
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
APP = HERE.parent
FIRMWARE = Path(os.environ.get("FIRMWARE", Path(__file__).resolve().parents[3] / ".tools/busybar-firmware"))
SHEETS = HERE / "sheets"

W, H = 72, 16
FPS = 25
CLEAR = (0, 0, 0, 0)

HOME_X, HOME_Y = 2, 1  # the top left corner of the resting coin
COIN = 14  # its diameter
TEXT_X = 19  # from this column on, the app's text: idle, rest and the last frame of a flip leave it empty


def rgb(hex_color):
    """An opaque color from '#RRGGBB'."""
    red, green, blue = bytes.fromhex(hex_color.lstrip("#"))
    return (red, green, blue, 255)


def mix(a, b, t):
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t), 255)


class Bitmap:
    """A small picture kept as the pixels that are lit: {(x, y): color}. Everything else is transparent."""

    def __init__(self, width=W, height=H):
        self.width, self.height = width, height
        self.lit = {}

    def plot(self, x, y, color):
        """Lights one pixel; outside the picture nothing happens."""
        if 0 <= x < self.width and 0 <= y < self.height:
            self.lit[(x, y)] = color

    def stamp(self, sprite, x, y, palette):
        """Draws a sprite (rows of palette keys, '.' is nothing) with its top left corner at x, y."""
        for j, row in enumerate(sprite):
            for i, key in enumerate(row):
                if key != ".":
                    self.plot(x + i, y + j, palette[key])

    def picture(self):
        """The bitmap as an RGBA image."""
        im = Image.new("RGBA", (self.width, self.height), CLEAR)
        for at, color in self.lit.items():
            im.putpixel(at, color)
        return im

    def colors(self):
        return set(self.lit.values())

    def lit_in(self, first, last):
        """True if a pixel is lit in the columns first..last."""
        return any(first <= px <= last for px, _ in self.lit)

    def __eq__(self, other):
        return (self.width, self.height, self.lit) == (other.width, other.height, other.lit)


# ------------------------------------------------------------------------------------------------------ the coin

# Half the width of each row of a pixel circle.
HALF = {
    14: [3, 5, 6, 6, 7, 7, 7, 7, 7, 7, 6, 6, 5, 3],
    16: [3, 5, 6, 7, 7, 8, 8, 8, 8, 8, 8, 7, 7, 6, 5, 3],
}

# The emblems, in the dark color of their metal ('e'), stamped on the middle of a face.
CROWN = [
    "e..ee..e",
    "e..ee..e",
    "ee.ee.ee",
    "eeeeeeee",
    "eeeeeeee",
    "........",
    "eeeeeeee",
]
MOON = [
    "..eeee....",
    ".eee......",
    "eee....e..",
    "eee...eee.",
    "eee....e..",
    "eeee......",
    ".eeeeeee..",
    "..eeeee...",
]
EMBLEM = {"H": (CROWN, 0, 0), "T": (MOON, 0, 0)}  # art, nudge x, nudge y

# Palette keys: h r d = the rim lit, plain, in shade; f = the face; s = the face in the rim's shadow; e = the emblem;
# w = the glint; g = the glint's soft edge; L = the emblem under the glint; a b c = the reeded edge, seen in a spin.
GOLD = {
    "h": rgb("#FFF2A6"),
    "r": rgb("#FFB81C"),
    "d": rgb("#C87400"),
    "f": rgb("#FFD63A"),
    "s": rgb("#F2A60C"),
    "e": rgb("#8E4400"),
    "w": rgb("#FFFFFF"),
    "g": rgb("#FFF2A6"),
    "L": rgb("#D88A1E"),
    "a": rgb("#E89A10"),
    "b": rgb("#9A5600"),
    "c": rgb("#FFE27A"),
}
SILVER = {
    "h": rgb("#FFFFFF"),
    "r": rgb("#A9BBD6"),
    "d": rgb("#5C6F92"),
    "f": rgb("#D6E2F4"),
    "s": rgb("#9FB1CE"),
    "e": rgb("#35487A"),
    "w": rgb("#FFFFFF"),
    "g": rgb("#F2F7FF"),
    "L": rgb("#8496BC"),
    "a": GOLD["a"],
    "b": GOLD["b"],
    "c": GOLD["c"],
}
BASE = {"H": GOLD, "T": SILVER}

# The coin heating up as it is charged: every color moves towards a white heat, in three fixed steps.
HEAT_TARGET = {
    "h": rgb("#FFFFFF"),
    "r": rgb("#FFF6C0"),
    "d": rgb("#FFDC6A"),
    "f": rgb("#FFFDE8"),
    "s": rgb("#FFF6C0"),
    "e": rgb("#FFE68C"),
    "w": rgb("#FFFFFF"),
    "g": rgb("#FFFFFF"),
    "L": rgb("#FFF0B0"),
    "a": rgb("#FFF0B0"),
    "b": rgb("#FFD060"),
    "c": rgb("#FFFFFF"),
}
HEAT_STEPS = [0.0, 0.3, 0.6, 0.85]


def heated(palette, heat):
    return {k: mix(v, HEAT_TARGET[k], HEAT_STEPS[heat]) for k, v in palette.items()}


PALETTE = {(face, heat): heated(BASE[face], heat) for face in "HT" for heat in range(4)}
HALO = [None, None, rgb("#6E3E00"), rgb("#B87010")]  # the glow around the coin, by heat

SPARK_GOLD = [rgb("#FFFFFF"), rgb("#FFE66A"), rgb("#E89A10"), rgb("#8A5200"), rgb("#4E2E00")]
SPARK_SILVER = [rgb("#FFFFFF"), rgb("#CFE0FF"), rgb("#8AA4D8"), rgb("#4E6296"), rgb("#2C3A5E")]
STREAK = [rgb("#D08A0C"), rgb("#8A5200"), rgb("#4E2E00")]


def lit(nx, ny):
    """The rim's key from the direction it faces: the light comes from the top left."""
    light = -(nx + ny) / (math.hypot(nx, ny) * math.sqrt(2) or 1)
    return "h" if light > 0.4 else "d" if light < -0.4 else "r"


def ring(mask):
    """The pixels of a mask on its border."""
    h, w = len(mask), len(mask[0])

    def inside(x, y):
        return 0 <= x < w and 0 <= y < h and mask[y][x]

    return {(x, y) for y in range(h) for x in range(w) if mask[y][x] and not (inside(x - 1, y) and inside(x + 1, y) and inside(x, y - 1) and inside(x, y + 1))}


def face_sprite(face, d=COIN):
    """A face seen straight on: rows of palette keys, d x d."""
    half = HALF[d]
    mask = [[abs(x + 0.5 - d / 2) < half[y] for x in range(d)] for y in range(d)]
    rim = ring(mask)
    rows = [["f" if mask[y][x] else "." for x in range(d)] for y in range(d)]
    for x, y in rim:
        rows[y][x] = lit(x + 0.5 - d / 2, y + 0.5 - d / 2)
    # The raised rim throws a thin shadow on the lower right of the face.
    for y in range(d):
        for x in range(d):
            if rows[y][x] == "f" and ((x + 1, y) in rim or (x, y + 1) in rim) and (x + y) > d:
                rows[y][x] = "s"
    art, nx, ny = EMBLEM[face]
    ox = (d - len(art[0])) // 2 + nx
    oy = (d - len(art) + 1) // 2 + ny
    for j, row in enumerate(art):
        for i, key in enumerate(row):
            if key != ".":
                rows[oy + j][ox + i] = key
    return rows


FACE = {face: face_sprite(face) for face in "HT"}

EDGE_ON = [list(".a." if y in (0, COIN - 1) else "c" + ("a" if y % 2 else "b") + "b") for y in range(COIN)]

# Narrow views of a face drawn by hand where squeezing the columns makes a mess of the emblem.
NARROW = {}


def spin_sprite(face, wf, edge, side):
    """A face turned about its upright axis: wf px wide, with `edge` px of the coin's reeded edge on `side` (L or R)."""
    if wf < 2:
        return EDGE_ON
    if wf >= COIN:
        return FACE[face]
    base = FACE[face]
    width = wf + edge
    off = edge if side == "L" else 0
    rows = [["."] * width for _ in range(COIN)]
    mask = [[False] * wf for _ in range(COIN)]
    for y in range(COIN):
        hw = max(1, round(HALF[COIN][y] * wf / COIN))
        for j in range(wf):
            mask[y][j] = abs(j + 0.5 - wf / 2) < hw
    rim = ring(mask)
    narrow = NARROW.get((face, wf))
    for y in range(COIN):
        for j in range(wf):
            if not mask[y][j]:
                continue
            if (j, y) in rim:
                key = lit((j + 0.5 - wf / 2) / (wf / 2), (y + 0.5 - COIN / 2) / (COIN / 2))
            elif narrow:
                key = narrow[y][j] if narrow[y][j] != "." else "f"
            else:
                key = base[y][int((j + 0.5) * COIN / wf)]
                if key in ".hrd":
                    key = "f"
            rows[y][off + j] = key
    # The edge: what the face leaves uncovered of the same shape, shifted to the side.
    step = -1 if side == "L" else 1
    for y in range(COIN):
        for j in range(wf):
            if mask[y][j]:
                for n in range(1, edge + 1):
                    x = off + j + step * n
                    if 0 <= x < width and rows[y][x] == ".":
                        rows[y][x] = "a" if y % 2 else "b"
    return rows


def pose(face_from, turns):
    """The coin after `turns` half turns (a fraction) from showing `face_from`: (sprite, face shown, heat-free)."""
    half = int(math.floor(turns + 1e-9))
    a = (turns - half) * math.pi
    showing = face_from if half % 2 == 0 else other(face_from)
    c = math.cos(a)
    if c < 0:
        showing = other(showing)
    q = COIN * abs(c)
    wf = 2 * round(q / 2)
    if wf >= COIN:
        return FACE[showing], showing
    edge = 1 if wf >= 10 else 2
    side = "R" if c >= 0 else "L"
    return spin_sprite(showing, wf, edge, side), showing


def other(face):
    return "T" if face == "H" else "H"


def draw_coin(canvas, sprite, palette, dx=0, dy=0, halo=None):
    """A coin sprite centered on the home spot moved by dx, dy; a halo color lights the pixels around it."""
    x = HOME_X + dx + (COIN - len(sprite[0])) // 2
    y = HOME_Y + dy
    if halo:
        for j, row in enumerate(sprite):
            for i, key in enumerate(row):
                if key != ".":
                    for ax, ay in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        canvas.plot(x + i + ax, y + j + ay, halo)
    canvas.stamp(sprite, x, y, palette)


def glinted(sprite, c):
    """The sprite with a slanted streak of light where x + y is c: the glint that sweeps over a resting coin."""
    rows = [row[:] for row in sprite]
    for y, row in enumerate(rows):
        for x, key in enumerate(row):
            if key == ".":
                continue
            band = x + y - c
            if band in (0, 1):
                rows[y][x] = "L" if key == "e" else "w"
            elif band in (-1, 2) and key in "fs":
                rows[y][x] = "g"
            elif band == -3 and key in "fsr":
                rows[y][x] = "g"
    return rows


def twinkle(canvas, x, y, size, colors):
    """A four-pointed star: size 0 is a dot, 1 a plus, 2 a plus with longer arms."""
    for n in range(size, 0, -1):
        color = colors[min(n, len(colors) - 1)]
        for ax, ay in ((-n, 0), (n, 0), (0, -n), (0, n)):
            canvas.plot(x + ax, y + ay, color)
    canvas.plot(x, y, colors[0])


# ------------------------------------------------------------------------------------------------- the sections

GLINT_STEPS = list(range(-2, 30, 3))  # where the streak is, frame by frame: 11 frames across the coin


def resting(face, count=50, glint_at=22, star_at=None):
    """A calm loop: the coin at home, a glint crossing it once; with star_at, a twinkle on its rim after the glint."""
    frames = []
    for k in range(count):
        canvas = Bitmap()
        sprite = FACE[face]
        if glint_at <= k < glint_at + len(GLINT_STEPS):
            sprite = glinted(sprite, GLINT_STEPS[k - glint_at])
        draw_coin(canvas, sprite, PALETTE[(face, 0)])
        if star_at is not None and star_at <= k < star_at + 6:
            size = [0, 1, 2, 2, 1, 0][k - star_at]
            twinkle(canvas, HOME_X + 12, HOME_Y + 2, size, [rgb("#FFFFFF"), rgb("#FFF2A6"), rgb("#FFD63A")])
        frames.append(canvas)
    return frames


def charge():
    """Held: the coin heats up and trembles, pulse after pulse. The first frame is the idle coin."""
    heat = [0, 1, 1, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 2, 2, 1]
    dx = [0, 0, 0, 1, 0, -1, 1, -1, 1, -1, 1, -1, 1, -1, 0, 0]
    dy = [0, 0, 0, 0, 0, 0, 0, 1, 0, -1, 0, 0, 1, 0, 0, 0]
    rnd = random.Random(7)
    # Sparks pop in the free corners around the coin while it is hottest.
    corners = [(0, 0), (1, 1), (0, 14), (1, 15), (16, 0), (17, 1), (17, 14), (16, 15), (18, 2), (18, 13), (0, 2), (17, 3), (17, 12)]
    frames = []
    for k in range(len(heat)):
        canvas = Bitmap()
        if heat[k] >= 2:
            for _ in range(heat[k] - 1):
                x, y = rnd.choice(corners)
                canvas.plot(x, y, SPARK_GOLD[rnd.choice([0, 1, 1, 2])])
        draw_coin(canvas, FACE["H"], PALETTE[("H", heat[k])], dx[k], dy[k], HALO[heat[k]])
        frames.append(canvas)
    return frames


FLIP_FRAMES = 40
APEX_FRAME = 12  # the flight is a toss laid on its side: out to the right, slowing, and back
APEX_X = 54
LAND_FRAME = 2 * APEX_FRAME
BOUNCE = [(6, 5.0), (4, 2.0)]  # the hops after landing: frames, px
SPIN_END = LAND_FRAME + BOUNCE[0][0]
HALF_TURNS = {"H": 6, "T": 7}  # from heads up: an even number lands on heads
SPIN_EASE = {"H": 1.45, "T": 1.5}


def flight_x(k):
    """How far right of home the coin is at frame k."""
    if k <= LAND_FRAME:
        return APEX_X * (1 - ((k - APEX_FRAME) / APEX_FRAME) ** 2)
    start = LAND_FRAME
    for frames, height in BOUNCE:
        if k <= start + frames:
            half = frames / 2
            return height * (1 - ((k - start - half) / half) ** 2)
        start += frames
    return 0.0


def flip(result):
    """Released: the coin shoots off spinning, turns back, lands at home on `result` and settles."""
    rnd = random.Random(11)  # the same sparks for both results: only the spin differs
    sparks = []  # [x, y, vx, vy, born, life, colors, star]
    frames = []
    turns_total = HALF_TURNS[result]
    star_at = SPIN_END + BOUNCE[1][0] - 1
    for k in range(FLIP_FRAMES):
        canvas = Bitmap()
        x = flight_x(k)
        v = x - flight_x(k - 1) if k > 0 else 0.0
        u = min(1.0, k / SPIN_END)
        turns = turns_total * (1 - (1 - u) ** SPIN_EASE[result])
        sprite, showing = pose("H", turns)
        heat = [3, 3, 2, 1][k] if k < 4 else 0
        if k == LAND_FRAME:
            heat = 2
        elif k == LAND_FRAME + 1:
            heat = 1
        airborne = 2 < k < LAND_FRAME - 1
        dx = round(x) - (1 if k in (0, LAND_FRAME) else 0)  # wound back before the launch, pressed in as it lands
        dy = -1 if airborne else 0
        left = HOME_X + dx + (COIN - len(sprite[0])) // 2
        right = left + len(sprite[0]) - 1
        colors = SPARK_GOLD if showing == "H" else SPARK_SILVER

        # Speed lines behind the coin, longer the faster it goes.
        if abs(v) >= 2.5 and k < LAND_FRAME:
            for row, part in ((3, 1.0), (6, 0.55), (9, 0.8), (12, 0.45)):
                length = min(12, round(abs(v) * 1.5 * part))
                for n in range(1, length + 1):
                    sx = left - n if v > 0 else right + n
                    canvas.plot(sx, HOME_Y + dy + row - 1, STREAK[min(2, n * 3 // (length + 1))])
        # Sparks shed along the way.
        if 1 <= k < LAND_FRAME and abs(v) >= 1.5:
            for _ in range(2 if abs(v) >= 4.5 else 1):
                sx = (left - rnd.randint(0, 3)) if v > 0 else (right + rnd.randint(0, 3))
                sparks.append([sx, rnd.randint(1, 14), -0.3 if v > 0 else 0.3, 0.0, k, rnd.randint(4, 7), colors, rnd.random() < 0.3])
        # The launch kicks sparks back, each landing throws them forward.
        if k == 1:
            for _ in range(6):
                sparks.append([HOME_X + rnd.randint(2, 8), rnd.randint(1, 14), rnd.uniform(-0.2, 1.2), rnd.uniform(-0.6, 0.6), k, rnd.randint(4, 7), SPARK_GOLD, False])
        if k == LAND_FRAME:
            for n in range(9):
                angle = (n - 4) / 4 * 1.25
                speed = rnd.uniform(2.2, 4.6)
                sparks.append([HOME_X + COIN, 8 + math.sin(angle) * 5, math.cos(angle) * speed, math.sin(angle) * speed * 0.45, k, rnd.randint(4, 7), colors, n % 3 == 0])
        if k == SPIN_END:
            for n in range(3):
                sparks.append([HOME_X + COIN, 3 + n * 5, rnd.uniform(1.0, 2.0), (n - 1) * 0.5, k, 3, colors, False])
        for s in sparks:
            age = k - s[4]
            if age < 0 or age >= s[5]:
                continue
            px, py = round(s[0] + s[2] * age * (1 - 0.06 * age)), round(s[1] + s[3] * age)
            step = min(4, age * 5 // s[5])
            if s[7] and age <= 1:
                twinkle(canvas, px, py, 1, [s[6][0], s[6][2]])
            else:
                canvas.plot(px, py, s[6][step])

        halo = HALO[3] if k == 0 else HALO[2] if k == LAND_FRAME else None
        draw_coin(canvas, sprite, PALETTE[(showing, heat)], dx, dy, halo)
        if star_at <= k < star_at + 6:
            size = [0, 1, 2, 2, 1, 0][k - star_at]
            star = [rgb("#FFFFFF"), rgb("#FFF2A6"), rgb("#FFD63A")] if result == "H" else [rgb("#FFFFFF"), rgb("#F2F7FF"), rgb("#A9BBD6")]
            twinkle(canvas, HOME_X + 12, HOME_Y + 2, size, star)
        frames.append(canvas)
    return frames


# ------------------------------------------------------------------------------------------- the back display

GRAY_STEPS = 15  # the back display shows 16 grays


def in_polygon(x, y, points):
    inside = False
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def star_points(cx, cy, outer, inner, turn=-math.pi / 2):
    return [(cx + math.cos(turn + i * math.pi / 5) * (outer if i % 2 == 0 else inner), cy + math.sin(turn + i * math.pi / 5) * (outer if i % 2 == 0 else inner)) for i in range(10)]


CROWN_BODY = [(-11, 4.5), (-12.5, -6.5), (-6, -0.5), (0, -10), (6, -0.5), (12.5, -6.5), (11, 4.5)]
MOON_STAR = star_points(6.2, -0.5, 5.6, 2.3)


def big_face(face, x, y):
    """The gray (0..255) of a face 43 px across at x, y from its middle, or None outside it."""
    r = math.hypot(x, y)
    if r > 21.5:
        return None
    light = -(x + y) / (r * math.sqrt(2)) if r else 0
    if r > 18.2:
        # The rim: lit from the top left, with reeding on its outer half.
        tone = 255 if light > -0.25 else 170
        if r > 19.8 and int((math.atan2(y, x) + math.pi) / (2 * math.pi) * 56) % 2:
            tone -= 68
        return tone
    if r > 16.8:
        return 85 if face == "H" else 136
    if face == "H":
        ground, ink, gem = 221, 34, 255
        if r > 15.6 and light < -0.3:
            return 170  # the rim's shadow on the face
        if abs(x) <= 11 and 6.4 <= y <= 10.8:
            if math.hypot(x, y - 8.6) < 1.5 or math.hypot(abs(x) - 6.5, y - 8.6) < 1.2:
                return gem
            return ink
        for cx, cy in ((-12.5, -7.2), (0, -10.8), (12.5, -7.2)):
            if math.hypot(x - cx, y - cy) < 2.2:
                return ink
        if in_polygon(x, y, CROWN_BODY):
            return ink
        return ground
    ground, ink = 51, 255
    if math.hypot(x + 1.5, y) < 12.2 and math.hypot(x - 3.6, y + 2.4) > 10.4:
        return ink
    if in_polygon(x, y, MOON_STAR):
        return ink
    for cx, cy, size in ((-9.5, -11.5, 0.9), (11.5, 8.5, 0.9), (2.5, 12.8, 0.7)):
        if abs(x - cx) + abs(y - cy) < size + 0.6:
            return 170
    return ground


def back_image(shader, size=44, samples=4):
    """A gray + alpha picture from a shader(x, y) -> gray or None: smooth inside, a hard edge outside."""
    im = Image.new("LA", (size, size), (0, 0))
    for py in range(size):
        for px in range(size):
            tones = []
            for sy in range(samples):
                for sx in range(samples):
                    tone = shader(px + (sx + 0.5) / samples - size / 2, py + (sy + 0.5) / samples - size / 2)
                    if tone is not None:
                        tones.append(tone)
            if len(tones) * 2 >= samples * samples:
                gray = round(sum(tones) / len(tones) / 255 * GRAY_STEPS) * 255 // GRAY_STEPS
                im.putpixel((px, py), (gray, 255))
    return im


def turning_coin(x, y):
    """The coin caught in a turn: the heads face squeezed, its reeded edge showing, two sparkles beside it."""
    squeeze, thick = 0.6, 5.0
    fx = (x + thick / 2 - 1) / squeeze
    tone = big_face("H", fx, y)
    if tone is not None:
        return tone
    ex = x - 1
    nearest = max(-thick / 2, min(thick / 2, ex))
    if math.hypot((ex - nearest) / squeeze, y) <= 21.5:
        return 187 if int((y + 22) / 2) % 2 else 102
    for cx, cy, arm in ((-17.5, -14.5, 4.2), (17.5, 13.5, 3.4)):
        ax, ay = abs(x - cx), abs(y - cy)
        if ax * ay < 0.45 and ax < arm and ay < arm:
            return 255
    return None


# ------------------------------------------------------------------------------------------------- shared effects


def stamp_colors(canvas, rows, x, y):
    """Draws rows of colors (None is nothing) with their top left corner at x, y."""
    for j, row in enumerate(rows):
        for i, color in enumerate(row):
            if color:
                canvas.plot(x + i, y + j, color)


def swept(sprite, c, keep="", soft=""):
    """A sprite of palette keys with the glint's streak where x + y is c; keys in `keep` stay as they are."""
    rows = [row[:] for row in sprite]
    for y, row in enumerate(rows):
        for x, key in enumerate(row):
            if key == "." or key in keep:
                continue
            band = x + y - c
            if band in (0, 1):
                rows[y][x] = "w"
            elif band in (-1, 2, -3) and key in soft:
                rows[y][x] = "g"
    return rows


class Sparks:
    """Sparks that fly, slow down and fade through a list of colors."""

    def __init__(self):
        self.items = []

    def add(self, x, y, vx, vy, born, life, colors, star=False):
        self.items.append((x, y, vx, vy, born, life, colors, star))

    def draw(self, canvas, k, max_x=None):
        for x, y, vx, vy, born, life, colors, star in self.items:
            age = k - born
            if age < 0 or age >= life:
                continue
            px, py = round(x + vx * age * (1 - 0.06 * age)), round(y + vy * age)
            if max_x is not None and px > max_x:
                continue
            if star and age <= 1:
                if max_x is None or px + 1 <= max_x:
                    twinkle(canvas, px, py, 1, [colors[0], colors[2]])
            else:
                canvas.plot(px, py, colors[min(len(colors) - 1, age * len(colors) // life)])


# ------------------------------------------------------------------------------------------------------- the die

# An ivory die seen from above, 14 px, at home where the coin is. Its pips are unlit pixels, two by two; the one is a
# big red pip. It rolls about its upright axis, as a die sent along the bar would: the top face slides off one side
# and the next one comes up on the other, so its outline grows wider in a turn but never taller.
PIP_AT = {"tl": (2, 2), "tr": (10, 2), "ml": (2, 6), "mr": (10, 6), "c": (6, 6), "bl": (2, 10), "br": (10, 10)}
PIPS = {1: [], 2: ["tr", "bl"], 3: ["tr", "c", "bl"], 4: ["tl", "tr", "bl", "br"], 5: ["tl", "tr", "c", "bl", "br"], 6: ["tl", "ml", "bl", "tr", "mr", "br"]}
ONE_PIP = [".RR.", "RrRR", "RRRR", ".RR."]
BLACK = (0, 0, 0, 255)
# Keys: W = the body; H = its lit edges (top, left); S = its shaded edges; p = a pip; R r = the one's pip and its shine;
# w g = the glint. Three tones: a face towards us, half turned, nearly turned away.
DIE_TONE = {
    "lit": {"W": rgb("#F4E6BE"), "H": rgb("#FFFFFF"), "S": rgb("#B9A272"), "p": BLACK, "R": rgb("#E8142C"), "r": rgb("#FF8A8A"), "w": rgb("#FFFFFF"), "g": rgb("#FFF8E6")},
    "mid": {"W": rgb("#CDBE98"), "H": rgb("#E4D8B6"), "S": rgb("#9A8960"), "p": BLACK, "R": rgb("#B80F22"), "r": rgb("#B80F22")},
    "dark": {"W": rgb("#998C6C"), "H": rgb("#AC9F80"), "S": rgb("#756A4C"), "p": BLACK, "R": rgb("#860A18"), "r": rgb("#860A18")},
}
DIE_SPARK = [rgb("#FFFFFF"), rgb("#FFE9B0"), rgb("#C8A860"), rgb("#7A6438"), rgb("#463A20")]
DIE_STREAK = [rgb("#B8A478"), rgb("#7A6C4E"), rgb("#4A4230")]
DIE_STAR = [rgb("#FFFFFF"), rgb("#FFF8E6"), rgb("#CDBE98")]


def die_face(n):
    """The face with n pips: rows of palette keys, 14 x 14."""
    d = COIN
    rows = [["W"] * d for _ in range(d)]
    for i in range(d):
        rows[d - 1][i] = rows[i][d - 1] = "S"
    for i in range(d - 1):
        rows[0][i] = rows[i][0] = "H"
    for x, y in ((0, 0), (d - 1, 0), (0, d - 1), (d - 1, d - 1)):
        rows[y][x] = "."
    if n == 1:
        for j, row in enumerate(ONE_PIP):
            for i, key in enumerate(row):
                if key != ".":
                    rows[5 + j][5 + i] = key
    for name in PIPS[n]:
        x, y = PIP_AT[name]
        for j in range(2):
            for i in range(2):
                rows[y + j][x + i] = "p"
    return rows


DIE_FACE = {n: die_face(n) for n in range(1, 7)}


def die_columns(n, width, tone):
    """A face squeezed to `width` columns, as colors."""
    palette = DIE_TONE[tone]
    return [[palette[key] if key != "." else palette["W"] for key in (row[int((j + 0.5) * COIN / width)] for j in range(width))] for row in DIE_FACE[n]]


def die_turn(face, next_face, a, direction):
    """The die a part `a` (0..1) of a quarter turn from `face` to `next_face`, rolling right (1) or left (-1): colors."""
    angle = a * math.pi / 2
    wa, wb = round(COIN * math.cos(angle)), round(COIN * math.sin(angle))

    def tone(width):
        return "lit" if width >= 11 else "mid" if width >= 6 else "dark"

    parts = []
    if wb >= 1:
        parts.append(die_columns(next_face, wb, tone(wb)))
    if wa >= 1:
        parts.append(die_columns(face, wa, tone(wa)))
    if direction < 0:
        parts.reverse()
    rows = [sum((part[y] for part in parts), []) for y in range(COIN)]
    for y in (0, COIN - 1):
        rows[y][0] = rows[y][-1] = None
    return rows


def draw_die(canvas, rows, dx=0, dy=0):
    stamp_colors(canvas, rows, HOME_X + dx + (COIN - len(rows[0])) // 2, HOME_Y + dy)


def die_resting(n, count=50, glint_at=22, star_at=None):
    """A calm loop: the die at home on n, a glint crossing it once."""
    frames = []
    for k in range(count):
        canvas = Bitmap()
        sprite = DIE_FACE[n]
        if glint_at <= k < glint_at + len(GLINT_STEPS):
            sprite = swept(sprite, GLINT_STEPS[k - glint_at], keep="pRr", soft="WS")
        canvas.stamp(sprite, HOME_X, HOME_Y, DIE_TONE["lit"])
        if star_at is not None and star_at <= k < star_at + 6:
            twinkle(canvas, HOME_X + 13, HOME_Y + 1, [0, 1, 2, 2, 1, 0][k - star_at], DIE_STAR)
        frames.append(canvas)
    return frames


DIE_IDLE = 5  # the face an unrolled die shows

# The rattle: (face, face it turns to, part of the turn, direction, dx, dy), frame by frame. It starts flat on the
# idle face and comes back to it.
RATTLE = [
    (5, 5, 0.0, 1, 0, 0),
    (5, 4, 0.3, 1, 0, -1),
    (5, 4, 0.7, 1, 1, 0),
    (4, 4, 0.0, 1, 2, 1),
    (4, 6, 0.35, -1, 0, 0),
    (6, 6, 0.0, -1, -1, -1),
    (6, 2, 0.3, 1, 0, 1),
    (6, 2, 0.7, 1, 1, 0),
    (2, 2, 0.0, 1, 2, -1),
    (2, 3, 0.35, -1, 1, 0),
    (2, 3, 0.7, -1, 0, 1),
    (3, 3, 0.0, -1, -1, 0),
    (3, 1, 0.3, 1, 0, -1),
    (1, 1, 0.0, 1, 2, 0),
    (1, 5, 0.35, -1, 1, 1),
    (1, 5, 0.7, -1, 0, 0),
]


def die_charge():
    """Held: the die rattles as if shaken in a fist, a new face up every few frames."""
    frames = []
    for k, (face, next_face, a, direction, dx, dy) in enumerate(RATTLE):
        canvas = Bitmap()
        rows = die_turn(face, next_face, a, direction)
        draw_die(canvas, rows, dx, dy)
        # Shake marks on the side it has just left.
        if a == 0.0 and k > 0:
            x = 0 if dx > 0 else 18
            for y in (4, 8, 12):
                canvas.plot(x, y + dy, DIE_STREAK[0])
        frames.append(canvas)
    return frames


ROLL_FRAMES = 36
ROLL_OUT = 9  # frames to the right wall
ROLL_BACK = 20  # frames back home, slowing
ROLL_REACH = 56  # the die's left edge is this far from home when it hits the wall
ROLL_EASE = 1.75
OUT_FACES = [DIE_IDLE, 4, 2, 3, 6]  # the same for every roll: the faces up on the way out
OUT_DY = [0, -1, -1, 0, 1, 1, 0, -1, 0, 0]
ROCK = [0.14, 0.2, 0.1]  # after landing the die tips on and falls back


def neighbours(a, b):
    """True if a face can follow another in a roll: not itself, not the one opposite."""
    return a != b and a + b != 7


def back_faces(n):
    """The faces up on the way back from the wall, the last one n, and the face that peeks as the die rocks."""
    rnd = random.Random(100 + n)
    start = OUT_FACES[-1]
    ways = [(a, b, c) for a in range(1, 7) for b in range(1, 7) for c in range(1, 7) if neighbours(start, a) and neighbours(a, b) and neighbours(b, c) and neighbours(c, n) and len({a, b, c, n}) == 4]
    peek = rnd.choice([f for f in range(1, 7) if neighbours(n, f)])
    return [start, *rnd.choice(ways), n], peek


def roll(n):
    """Released: the die is thrown along the bar, hits the right wall, rolls back slowing and stops at home on n."""
    rnd = random.Random(23)  # the same sparks for every result
    sparks = Sparks()
    faces, peek = back_faces(n)
    frames = []
    last_dx = 0
    for k in range(ROLL_FRAMES):
        canvas = Bitmap()
        dy = 0
        direction = 1
        if k == 0:
            rows, dx = die_turn(DIE_IDLE, DIE_IDLE, 0, 1), -1
        elif k < ROLL_OUT:
            turns = 4 * k / ROLL_OUT
            i = int(turns)
            rows = die_turn(OUT_FACES[i], OUT_FACES[i + 1], turns - i, 1)
            dx, dy = round(ROLL_REACH * k / ROLL_OUT), OUT_DY[k]
        elif k == ROLL_OUT:
            # Flat against the wall, squeezed by the hit.
            rows = die_columns(OUT_FACES[-1], 12, "lit")
            for y in (0, COIN - 1):
                rows[y][0] = rows[y][-1] = None
            dx = ROLL_REACH + 1
        elif k <= ROLL_OUT + ROLL_BACK:
            direction = -1
            done = 1 - (1 - (k - ROLL_OUT) / ROLL_BACK) ** ROLL_EASE
            turns = 4 * done
            i = min(3, int(turns + 1e-9))
            rows = die_turn(faces[i], faces[i + 1], turns - i, -1)
            dx = round(ROLL_REACH * (1 - done))
        else:
            direction = -1
            j = k - ROLL_OUT - ROLL_BACK
            rows = die_turn(n, peek, ROCK[j - 1] if j <= len(ROCK) else 0, -1)
            dx = 0
        v = dx - last_dx
        last_dx = dx
        left = HOME_X + dx + (COIN - len(rows[0])) // 2
        right = left + len(rows[0]) - 1

        # Speed lines behind the die.
        if abs(v) >= 3 and k != ROLL_OUT:
            for row, part in ((2, 0.9), (6, 0.5), (9, 1.0), (12, 0.6)):
                length = min(11, round(abs(v) * 1.4 * part))
                for m in range(1, length + 1):
                    canvas.plot(left - m if v > 0 else right + m, HOME_Y + dy + row, DIE_STREAK[min(2, m * 3 // (length + 1))])
        if 1 <= k < ROLL_OUT + ROLL_BACK - 6 and abs(v) >= 2 and k % 2 == 0:
            x = (left - rnd.randint(0, 3)) if v > 0 else (right + rnd.randint(0, 3))
            sparks.add(x, rnd.randint(1, 14), 0, 0, k, rnd.randint(3, 5), DIE_SPARK, rnd.random() < 0.3)
        if k == ROLL_OUT:
            for m in range(8):
                angle = (m - 3.5) / 3.5 * 1.2
                speed = rnd.uniform(2.0, 4.2)
                sparks.add(W - 2, 8 + math.sin(angle) * 6, -math.cos(angle) * speed, math.sin(angle) * speed * 0.4, k, rnd.randint(4, 6), DIE_SPARK, m % 3 == 0)
        if k == ROLL_OUT + ROLL_BACK:
            for m in range(3):
                sparks.add(HOME_X + COIN + 1, 3 + m * 5, rnd.uniform(0.6, 1.4), (m - 1) * 0.4, k, 4, DIE_SPARK)
        sparks.draw(canvas, k)
        # The wall lights up where the die hits it.
        if ROLL_OUT <= k < ROLL_OUT + 3:
            for y in range(1 + (k - ROLL_OUT) * 2, H - 1 - (k - ROLL_OUT) * 2):
                canvas.plot(W - 1, y, [rgb("#FFFFFF"), rgb("#C8A860"), rgb("#7A6438")][k - ROLL_OUT])

        if k == ROLL_OUT:
            stamp_colors(canvas, rows, W - 1 - len(rows[0]), HOME_Y)
        else:
            draw_die(canvas, rows, dx, dy)
        star_at = ROLL_OUT + ROLL_BACK + 1
        if star_at <= k < star_at + 5:
            twinkle(canvas, HOME_X + 13, HOME_Y + 1, [0, 1, 2, 1, 0][k - star_at], DIE_STAR)
        frames.append(canvas)
    return frames


# ------------------------------------------------------------------------------------------------ the number ball

# A blue lottery ball, 14 px, with a white label and a '#' on its front and its back. It never leaves its place: the
# app flickers numbers beside it. It spins about a leaning axis, so the labels cross it one after the other.
HASH = [".k..k.", "kkkkkk", ".k..k.", ".k..k.", "kkkkkk", ".k..k."]
# Keys: b h d = the ball plain, lit, in shade; w = its shine and the glint; l s = the label, and in shade; k = the '#'.
BALL = {
    "b": rgb("#1E8CFF"),
    "h": rgb("#62BEFF"),
    "d": rgb("#0C52C4"),
    "w": rgb("#FFFFFF"),
    "g": rgb("#A8DCFF"),
    "l": rgb("#FFFFFF"),
    "s": rgb("#BCD6FF"),
    "k": rgb("#0E2C78"),
}
BALL_SPARK = [rgb("#FFFFFF"), rgb("#A8DCFF"), rgb("#1E8CFF"), rgb("#0C52C4"), rgb("#0A3A8C")]
BALL_STAR = [rgb("#FFFFFF"), rgb("#A8DCFF"), rgb("#62BEFF")]
BALL_LEAN = 0.35
LABEL_COS = 0.815  # the label reaches 4 px from the middle


def ball_sprite(turn=0.0, rx=7.0, ry=7.0):
    """The ball turned by `turn` (in whole turns) about its axis; rx, ry squash or stretch it. Rows of palette keys."""
    w, h = round(2 * rx), round(2 * ry)
    phi = turn * 2 * math.pi
    cl, sl = math.cos(BALL_LEAN), math.sin(BALL_LEAN)
    cp, sp = math.cos(phi), math.sin(phi)
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            nx, ny = (x + 0.5 - rx) / rx, (y + 0.5 - ry) / ry
            if (rx, ry) == (7.0, 7.0):
                inside = abs(x + 0.5 - 7) < HALF[COIN][y]
            else:
                inside = nx * nx + ny * ny <= 1.08  # a little fuller than an ellipse: no pointed ends
            if not inside:
                row.append(".")
                continue
            nz = math.sqrt(max(0.0, 1 - nx * nx - ny * ny))
            light = -0.58 * nx - 0.66 * ny + 0.48 * nz
            key = "w" if light > 0.95 else "h" if light > 0.72 else "d" if light < 0.12 else "b"
            # Into the ball's own frame: undo the lean, the turn, then lean again.
            ax, ay = nx * cl + ny * sl, -nx * sl + ny * cl
            bx, bz = ax * cp - nz * sp, ax * sp + nz * cp
            qx, qy, qz = bx * cl - ay * sl, bx * sl + ay * cl, bz
            if abs(qz) > LABEL_COS:
                if qz < 0:
                    qx = -qx
                gx, gy = math.floor(qx * 7 + 3), math.floor(qy * 7 + 3)
                if 0 <= gx < 6 and 0 <= gy < 6 and HASH[gy][gx] == "k":
                    key = "k"
                else:
                    key = "s" if light < 0.12 else "l"
            row.append(key)
        rows.append(row)
    return rows


def draw_ball(canvas, sprite, dx=0, dy=0):
    """A ball sprite standing on the home spot's floor, centered on it."""
    canvas.stamp(sprite, HOME_X + dx + (COIN - len(sprite[0])) // 2, HOME_Y + dy + COIN - len(sprite), BALL)


def ball_resting(count=50, glint_at=22, star_at=None):
    frames = []
    for k in range(count):
        canvas = Bitmap()
        sprite = ball_sprite()
        if glint_at <= k < glint_at + len(GLINT_STEPS):
            sprite = swept(sprite, GLINT_STEPS[k - glint_at], keep="kl", soft="bd")
        draw_ball(canvas, sprite)
        if star_at is not None and star_at <= k < star_at + 6:
            twinkle(canvas, HOME_X + 3, HOME_Y + 2, [0, 1, 2, 2, 1, 0][k - star_at], BALL_STAR)
        frames.append(canvas)
    return frames


BUBBLES = [(0, 3), (1, 0), (16, 2), (17, 4), (18, 1)]  # column, phase: the blower's air rising beside the ball


def ball_charge(count=20):
    """Held: the ball whirls in the blower, two turns a loop, bobbing, air rising around it."""
    frames = []
    for k in range(count):
        canvas = Bitmap()
        for x, phase in BUBBLES:
            if k == 0:
                break
            y = 15 - ((k + phase * 4) % 10) * 2
            if 0 <= y < H:
                canvas.plot(x, y, BALL_SPARK[2] if y > 8 else BALL_SPARK[1])
        dy = [0, 0, -1, -1, 0, 0, 1, 1, 0, 0][k % 10] if k else 0
        dx = [0, 1, 0, -1][k % 4] if k else 0
        draw_ball(canvas, ball_sprite(2 * k / count), dx, dy)
        frames.append(canvas)
    return frames


DRAW_FRAMES = 25
DRAW_SPIN = 18  # frames the ball spins for
DRAW_TURNS = 3
DRAW_HOP = [0, -1, -2, -2, -2, -1, 0, 0, -1, -1, 0, 0]  # up and down again, and a small second hop


def ball_draw():
    """Released: the ball pops up spinning, lands, spins down and stops with its label to the front."""
    rnd = random.Random(31)
    sparks = Sparks()
    frames = []
    wobble = {DRAW_SPIN + 1: 0.045, DRAW_SPIN + 2: -0.025}
    star_at = DRAW_SPIN + 1
    for k in range(DRAW_FRAMES):
        canvas = Bitmap()
        u = min(1.0, k / DRAW_SPIN)
        turn = DRAW_TURNS * (1 - (1 - u) ** 1.9) + wobble.get(k, 0.0)
        dy = DRAW_HOP[k] if k < len(DRAW_HOP) else 0
        rx, ry = 7.0, 7.0
        if k == 0:
            rx, ry = 8.0, 6.0  # pressed down before it pops
        elif k == 6:
            rx, ry = 8.0, 6.0  # and as it lands
        elif k in (1, 2):
            rx, ry = 6.0, 8.0
        if k in (1, 6, 10):
            for m in range(4 if k != 10 else 2):
                side = -1 if m % 2 else 1
                x = HOME_X + (COIN if side > 0 else -1) + side * rnd.randint(0, 1)
                sparks.add(x, 15 - rnd.randint(0, 3), side * 0.3, -rnd.uniform(0.8, 1.6), k, rnd.randint(3, 5), BALL_SPARK)
        if 2 <= k < DRAW_SPIN - 4 and k % 3 == 0:
            x, y = rnd.choice([(0, 1), (17, 1), (18, 6), (0, 9), (17, 12), (1, 14), (18, 3)])
            sparks.add(x, y, 0, 0, k, 3, BALL_SPARK, True)
        sparks.draw(canvas, k, max_x=TEXT_X - 1)
        draw_ball(canvas, ball_sprite(turn, rx, ry), 0, dy)
        if star_at <= k < star_at + 5:
            twinkle(canvas, HOME_X + 3, HOME_Y + 2, [0, 1, 2, 1, 0][k - star_at], BALL_STAR)
        frames.append(canvas)
    return frames


# ------------------------------------------------------------------------------------------------ the pair of dice

# Two dice: two files played at once, one over the other, each a whole 72x16 frame with one die in it. The left die
# is at home in the left corner, x 1..14, the right one in the right corner, x 57..70. The middle, x 17..54, is the
# app's: the two numbers and their total. Idle, charge, rest and the last frame of a roll leave it empty.
#
# The throw is one story told by both files. The dice fly at each other from their corners and clash in the middle
# with a flash. The left one is sent straight back and stops first. The right one is knocked into a spin, takes its
# time rolling home and stops last. The right file is drawn on top: near the middle its die carries a ring of unlit
# pixels, so that a dark line parts the dice if they ever overlap.
PAIR_HOME = {"L": 1, "R": 57}
PAIR_IDLE = {"L": 3, "R": 4}  # the faces of an unrolled pair
PAIR_MIDDLE = (17, 54)
PAIR_GLINT = {"L": (22, 10, 19), "R": (30, 18, 27)}  # frames of: the glint at rest, the glint in idle, idle's twinkle
PAIR_STAR_X = {"L": 14, "R": 57}  # each die twinkles on its top corner next to the middle; the arms stop short of it
PAIR_OUT = {"L": [3, 6, 2], "R": [4, 1, 5]}  # the faces up on the way to the clash, the same for every result

# The rattles, as RATTLE: (face, face it turns to, part of the turn, direction, dx, dy). The two are out of step:
# one die turns while the other lies flat, and they jump opposite ways. A turning die is wider, so the left one
# only moves left while it turns and the right one only right: neither reaches into the middle.
PAIR_RATTLE = {
    "L": [
        (3, 3, 0.0, 1, 0, 0),
        (3, 1, 0.3, 1, 0, -1),
        (3, 1, 0.7, 1, 0, 0),
        (1, 1, 0.0, 1, 1, 1),
        (1, 5, 0.35, -1, 0, 0),
        (5, 5, 0.0, -1, -1, -1),
        (5, 6, 0.3, 1, -1, 1),
        (5, 6, 0.7, 1, 0, 0),
        (6, 6, 0.0, 1, 2, -1),
        (6, 2, 0.35, -1, 0, 0),
        (6, 2, 0.7, -1, -1, 1),
        (2, 2, 0.0, -1, -1, 0),
        (2, 3, 0.3, 1, 0, -1),
        (2, 3, 0.7, 1, 0, 0),
        (3, 3, 0.0, 1, 1, 1),
        (3, 3, 0.0, 1, 0, -1),
    ],
    "R": [
        (4, 4, 0.0, 1, 0, 0),
        (4, 4, 0.0, 1, -1, 1),
        (4, 6, 0.2, -1, 0, 0),
        (4, 6, 0.7, -1, 1, -1),
        (6, 6, 0.0, -1, 1, 0),
        (6, 3, 0.3, 1, 0, 1),
        (3, 3, 0.0, 1, -2, 0),
        (3, 3, 0.0, 1, 0, -1),
        (3, 1, 0.2, -1, 0, 0),
        (3, 1, 0.7, -1, 1, 1),
        (1, 1, 0.0, -1, 1, 0),
        (1, 2, 0.3, 1, 0, -1),
        (2, 2, 0.0, 1, -1, 0),
        (2, 2, 0.0, 1, 0, 1),
        (2, 4, 0.3, -1, 1, 0),
        (2, 4, 0.8, -1, 0, -1),
    ],
}


def place_die(canvas, rows, left, top, ring=False):
    """One die of the pair, as rows of colors; with a ring of unlit pixels around it if asked."""
    if ring:
        for j, row in enumerate(rows):
            for i, color in enumerate(row):
                if color:
                    for ax in (-1, 0, 1):
                        for ay in (-1, 0, 1):
                            canvas.plot(left + i + ax, top + j + ay, BLACK)
    stamp_colors(canvas, rows, left, top)


def lit_die(sprite):
    """A die sprite of palette keys as rows of colors, facing us."""
    return [[DIE_TONE["lit"][key] if key != "." else None for key in row] for row in sprite]


def squeezed_die(face):
    """A die flat on `face`, pressed to 12 px by a knock."""
    rows = die_columns(face, 12, "lit")
    for y in (0, COIN - 1):
        rows[y][0] = rows[y][-1] = None
    return rows


def pair_resting(which, n, glint_at, star_at=None, count=50):
    """A calm loop: one die of the pair at home on n, a glint crossing it once."""
    home = PAIR_HOME[which]
    frames = []
    for k in range(count):
        canvas = Bitmap()
        sprite = DIE_FACE[n]
        if glint_at <= k < glint_at + len(GLINT_STEPS):
            sprite = swept(sprite, GLINT_STEPS[k - glint_at], keep="pRr", soft="WS")
        place_die(canvas, lit_die(sprite), home, HOME_Y)
        if star_at is not None and star_at <= k < star_at + 6:
            twinkle(canvas, PAIR_STAR_X[which], HOME_Y + 1, [0, 1, 2, 2, 1, 0][k - star_at], DIE_STAR)
        frames.append(canvas)
    return frames


def pair_charge(which):
    """Held: one die of the pair rattling in its corner. The two are out of step."""
    frames = []
    for face, next_face, a, direction, dx, dy in PAIR_RATTLE[which]:
        canvas = Bitmap()
        rows = die_turn(face, next_face, a, direction)
        place_die(canvas, rows, PAIR_HOME[which] + dx + (COIN - len(rows[0])) // 2, HOME_Y + dy)
        frames.append(canvas)
    return frames


def pair_faces(which, n):
    """The faces up on the way home, the last one n, and the face that peeks as the die rocks."""
    rnd = random.Random((200 if which == "L" else 300) + n)
    start = PAIR_OUT[which][-1]
    if which == "L":
        ways = [(a,) for a in range(1, 7) if neighbours(start, a) and neighbours(a, n)]
    else:
        ways = [(a, b) for a in range(1, 7) for b in range(1, 7) if neighbours(start, a) and neighbours(a, b) and neighbours(b, n) and a != n]
    peek = rnd.choice([f for f in range(1, 7) if neighbours(n, f)])
    return [start, *rnd.choice(ways), n], peek


def turned(faces, turns, direction):
    """The die `turns` quarter turns along a list of faces."""
    i = min(len(faces) - 2, int(turns + 1e-9))
    return die_turn(faces[i], faces[i + 1], turns - i, direction)


PAIR_HIT = 6  # the frame the dice clash: the left one's left edge at x 23, the right one's at x 37
CLASH_X = 36  # the flash is in columns 35..38, between the two squeezed dice
LEFT_HOME_AT = 17  # the frames they are back home
RIGHT_HOME_AT = 26
PAIR_ROCK = {"L": [0.14, 0.2, 0.1], "R": [0.12, 0.18, 0.08]}


def left_die(k, faces, n, peek):
    """The left die at frame k of a roll: (x of its left edge, rows of colors, left edge to pin it to or None)."""
    idle = PAIR_IDLE["L"]
    if k == 0:
        return 0.0, die_turn(idle, idle, 0, 1), None  # wound back into its corner
    if k < PAIR_HIT:
        x = 1 + 22 * (k / PAIR_HIT) ** 0.9
        return x, turned(PAIR_OUT["L"], 2 * (x - 1) / 22, 1), None
    if k == PAIR_HIT:
        return 23.0, squeezed_die(PAIR_OUT["L"][-1]), 23
    if k <= LEFT_HOME_AT:
        # Straight back, two quarter turns over 22 px.
        x = 23 - 22 * (1 - (1 - (k - PAIR_HIT) / (LEFT_HOME_AT - PAIR_HIT)) ** 1.8)
        return x, turned(faces, 2 * (23 - x) / 22, -1), None
    j = k - LEFT_HOME_AT
    return 1.0, die_turn(n, peek, PAIR_ROCK["L"][j - 1] if j <= 3 else 0, -1), 1


def right_die(k, faces, n, peek):
    """The right die at frame k of a roll, as left_die."""
    idle = PAIR_IDLE["R"]
    if k <= 1:
        return 58.0 if k == 0 else 57.0, die_turn(idle, idle, 0, 1), None  # it leaves a beat after the left one
    if k < PAIR_HIT:
        x = 57 - 20 * (k - 1) / (PAIR_HIT - 1)
        return x, turned(PAIR_OUT["R"], 2 * (57 - x) / 20, -1), None
    if k == PAIR_HIT:
        return 37.0, squeezed_die(PAIR_OUT["R"][-1]), 39
    if k <= RIGHT_HOME_AT:
        # Knocked into a spin: three quarter turns over 20 px, the last one slow.
        x = 37 + 20 * (1 - (1 - (k - PAIR_HIT) / (RIGHT_HOME_AT - PAIR_HIT)) ** 2.4)
        return x, turned(faces, 3 * (x - 37) / 20, 1), None
    j = k - RIGHT_HOME_AT
    rows = die_turn(n, peek, PAIR_ROCK["R"][j - 1] if j <= 3 else 0, 1)
    return 57.0, rows, 71 - len(rows[0])  # it tips over its right edge, which stays where it is


def left_reach(k):
    """The rightmost column the left die covers at frame k of a roll: the same for every result."""
    faces, peek = pair_faces("L", 1)
    x, rows, pinned = left_die(min(k, ROLL_FRAMES - 1), faces, 1, peek)
    left = pinned if pinned is not None else round(x) + (COIN - len(rows[0])) // 2
    return left + len(rows[0]) - 1


def pair_roll(which, n):
    """Released: one die of the pair in the throw described above, stopping at its home on n."""
    rnd = random.Random(41 if which == "L" else 43)  # the same sparks for every result
    sparks = Sparks()
    faces, peek = pair_faces(which, n)
    home_at = LEFT_HOME_AT if which == "L" else RIGHT_HOME_AT
    frames = []
    last_x = None
    for k in range(ROLL_FRAMES):
        canvas = Bitmap()
        x, rows, pinned = (left_die if which == "L" else right_die)(k, faces, n, peek)
        v = 0.0 if last_x is None else x - last_x
        last_x = x
        width = len(rows[0])
        left = pinned if pinned is not None else round(x) + (COIN - width) // 2
        right = left + width - 1
        # In the middle of a fast turn the die is off the table: the right one jumps up, the left one down.
        dy = 0
        if width > 16 and abs(v) >= 2 and pinned is None:
            dy = -1 if which == "R" else 1
        # The right file is drawn over the left die: its streaks and sparks keep clear of it.
        keep_off = max(left_reach(k + m) for m in range(6)) + 2 if which == "R" else 0

        if abs(v) >= 3 and k != PAIR_HIT:
            lines = ((2, 0.9), (6, 0.5), (9, 1.0), (12, 0.6)) if which == "R" else ((3, 0.7), (7, 1.0), (11, 0.5))
            for row, part in lines:
                length = min(11, round(abs(v) * 1.4 * part))
                for m in range(1, length + 1):
                    sx = left - m if v > 0 else right + m
                    if sx >= keep_off:
                        canvas.plot(sx, HOME_Y + dy + row, DIE_STREAK[min(2, m * 3 // (length + 1))])
        if abs(v) >= 2 and k % 2 == (0 if which == "R" else 1) and k != PAIR_HIT:
            sx = (left - rnd.randint(0, 3)) if v > 0 else (right + rnd.randint(0, 3))
            sy, life, star = rnd.randint(1, 14), rnd.randint(3, 5), rnd.random() < 0.3
            if sx - 1 >= keep_off:
                sparks.add(sx, sy, 0, 0, k, life, DIE_SPARK, star)
        if which == "R" and k == PAIR_HIT:
            # The clash throws sparks all round; they show as the dice part.
            for m in range(12):
                angle = m / 12 * 2 * math.pi + 0.26
                speed = rnd.uniform(1.2, 3.0)
                sparks.add(CLASH_X + 0.5, 7.5, math.cos(angle) * speed, math.sin(angle) * speed * 0.7, k, rnd.randint(4, 7), DIE_SPARK, m % 4 == 0)
        if k == home_at:
            # A puff on the side it came from.
            side = 1 if which == "L" else -1
            for m in range(3):
                sparks.add(right + 2 if which == "L" else left - 2, 3 + m * 5, side * rnd.uniform(0.6, 1.4), (m - 1) * 0.4, k, 4, DIE_SPARK)
        sparks.draw(canvas, k)

        place_die(canvas, rows, left, HOME_Y + dy, ring=which == "R" and 0 < k and left <= 50)
        if which == "R" and PAIR_HIT <= k < PAIR_HIT + 3:
            # The flash where they meet: a tall white spindle, then two fainter, shorter ones.
            step = k - PAIR_HIT
            for dx, top, bottom in ((0, 1 + step * 3, 14 - step * 3), (1, 1 + step * 3, 14 - step * 3), (-1, 5 + step, 10 - step), (2, 5 + step, 10 - step)):
                for y in range(top, bottom + 1):
                    canvas.plot(CLASH_X + dx, y, DIE_STAR[step])
        star_at = home_at + 2
        if star_at <= k < star_at + 5:
            twinkle(canvas, PAIR_STAR_X[which], HOME_Y + 1, [0, 1, 2, 1, 0][k - star_at], DIE_STAR)
        frames.append(canvas)
    return frames


# -------------------------------------------------------------------------------------------- the total's digits

# The total of two dice, bigger than any font of the bar: digits as tall as the display, built like a seven-bar
# display from bars 3 px thick, with the corners where two bars meet taken off as on the dice; a bar's free end
# stays square. Ten px wide; the 1 is six.
# Ivory for a total, gold for doubles; the pixels on the lower and right edges are a tone darker.
DIGIT_H = 16
BARS = {  # left, top, right, bottom: inclusive, on a 10 x 16 grid
    "a": (0, 0, 9, 2),
    "g": (0, 6, 9, 8),
    "d": (0, 13, 9, 15),
    "f": (0, 0, 2, 8),
    "b": (7, 0, 9, 8),
    "e": (0, 6, 2, 15),
    "c": (7, 6, 9, 15),
}
DIGIT_BARS = {0: "abcdef", 2: "abged", 3: "abgcd", 4: "fgbc", 5: "afgcd", 6: "afgecd", 7: "abc", 8: "abcdefg", 9: "abfgcd"}
HOOK = (0, 0, 2, 4)  # the 7's: it keeps a 7 from reading as a 1
ONE = ["...###", "..####", ".#####", "######", "######"] + ["...###"] * 11  # a stem and a slanted flag
SUM_COLORS = {"": (rgb("#F4E6BE"), rgb("#B9A272")), "gold_": (rgb("#FFD63A"), rgb("#C87400"))}  # body, shade


def digit_shape(n):
    """The pixels of a digit: a set of (x, y), and its width."""
    if n == 1:
        return {(x, y) for y, row in enumerate(ONE) for x, ch in enumerate(row) if ch == "#"}, len(ONE[0])
    bars = [BARS[name] for name in DIGIT_BARS[n]] + ([HOOK] if n == 7 else [])
    filled = {(x, y) for x0, y0, x1, y1 in bars for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}

    def joint(x, y, ax, ay):
        """True for the outer corner pixel of two bars meeting: open on two sides, a bar running on along each."""
        return (x + ax, y) not in filled and (x, y + ay) not in filled and (x - 3 * ax, y) in filled and (x, y - 3 * ay) in filled

    rounded = {(x, y) for x, y in filled if not any(joint(x, y, ax, ay) for ax in (-1, 1) for ay in (-1, 1))}
    return rounded, max(x for x, _ in rounded) + 1


def digit_bitmap(n, colors):
    shape, width = digit_shape(n)
    body, shade = colors
    canvas = Bitmap(width, DIGIT_H)
    for x, y in shape:
        canvas.plot(x, y, shade if (x + 1, y) not in shape or (x, y + 1) not in shape else body)
    return canvas


# A stand-in for the bar's bold 11 px font, only for the mock sheet: the app draws each die's number with the real one.
SMALL_DIGITS = {
    1: ["..##..", ".###..", "####..", "..##..", "..##..", "..##..", "..##..", "..##..", "######"],
    2: [".####.", "##..##", "....##", "....##", "...##.", "..##..", ".##...", "##....", "######"],
    3: [".####.", "##..##", "....##", "....##", "..###.", "....##", "....##", "##..##", ".####."],
    4: ["...###", "..####", ".##.##", "##..##", "##..##", "######", "....##", "....##", "....##"],
    5: ["######", "##....", "##....", "#####.", "....##", "....##", "....##", "##..##", ".####."],
    6: [".####.", "##..##", "##....", "#####.", "##..##", "##..##", "##..##", "##..##", ".####."],
}


def total_mock(left_frame, right_frame, a, b):
    """The end of a roll as the app shows it: the two dice, their numbers beside them, the total big in the middle."""
    canvas = together(left_frame, right_frame)
    small = rgb("#B9A272")
    for n, x in ((a, 17), (b, 55 - 6)):
        for j, row in enumerate(SMALL_DIGITS[n]):
            for i, ch in enumerate(row):
                if ch == "#":
                    canvas.plot(x + i, 2 + j, small)
    digits = [digit_bitmap(int(ch), SUM_COLORS["gold_" if a == b else ""]) for ch in str(a + b)]
    width = sum(d.width for d in digits) + 2 * (len(digits) - 1)
    x = 36 - width // 2
    for d in digits:
        for (px, py), color in d.lit.items():
            canvas.plot(x + px, py, color)
        x += d.width + 2
    return canvas


def together(under, over):
    """Two frames as the bar shows them: the second drawn over the first."""
    both = Bitmap(under.width, under.height)
    both.lit = {**under.lit, **over.lit}
    return both


# ------------------------------------------------------------------------------- the back display: die and ball


def big_die(n, x, y):
    """The gray of a die face 41 px across at x, y from its middle, or None outside it."""
    half, corner = 20.5, 6.5
    qx, qy = abs(x) - (half - corner), abs(y) - (half - corner)
    edge = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - corner
    if edge > 0:
        return None
    if edge > -2.4:
        return 255 if x + y < 0 else 136  # the bevel: lit at the top and left
    spots = {"tl": (-11, -11), "tr": (11, -11), "ml": (-11, 0), "mr": (11, 0), "c": (0, 0), "bl": (-11, 11), "br": (11, 11)}
    if n == 1:
        r = math.hypot(x, y)
        if r < 7.4:
            return 153 if math.hypot(x + 2.6, y + 2.6) < 1.7 else 68
    for name in PIPS[n]:
        cx, cy = spots[name]
        if math.hypot(x - cx, y - cy) < 4.4:
            return 0 if math.hypot(x - cx, y - cy) > 3.4 or math.hypot(x - cx + 1.3, y - cy + 1.3) > 1.0 else 85
    return 221


def big_ball(x, y):
    """The gray of the lottery ball 43 px across at x, y from its middle, or None outside it."""
    r = math.hypot(x, y)
    if r > 21.5:
        return None
    nx, ny = x / 21.5, y / 21.5
    nz = math.sqrt(max(0.0, 1 - nx * nx - ny * ny))
    light = -0.52 * nx - 0.6 * ny + 0.6 * nz
    if math.hypot(x + 10.5, y + 12) < 2.6:
        return 255  # the shine
    if r < 12.6:
        for at in (-3.7, 3.7):
            if (abs(x - at) < 1.6 and abs(y) < 8.6) or (abs(y - at) < 1.6 and abs(x) < 8.6):
                return 17
        return 255 if light > 0.45 else 221
    if r < 14.0:
        return 34  # the label's ring
    return round(60 + 125 * max(0.0, min(1.0, (light + 0.25) / 1.2)))


# ----------------------------------------------------------------------------------------------------- output


def firmware_encoder():
    """The firmware's .anim encoder, imported from its scripts folder."""
    scripts = FIRMWARE / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    try:
        from seq2anim import BSBAnimConverter
    except ImportError as problem:
        raise SystemExit(f"Cannot import seq2anim from {scripts}: {problem}. Point FIRMWARE at a busybar-firmware checkout.")
    return BSBAnimConverter()


def encode_anim(frames, sections, target):
    """Writes bitmaps and their (name, first, last) sections as one .anim file; returns its size in bytes."""
    encoder = firmware_encoder()
    meta = {"fps": FPS, "color_mode": "argb8888", "sections": [{"name": n, "start": a, "end": b} for n, a, b in sections]}
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="coin-flip-frames-") as scratch:
        folder = Path(scratch)
        (folder / "meta.json").write_text(json.dumps(meta))
        for index, frame in enumerate(frames):
            frame.picture().save(folder / f"frame_{index}.png")
        encoder.convert_dir(folder, target)
    return target.stat().st_size


GUTTER = 4  # px between the tiles of a sheet
SHEET_GROUND = (40, 40, 60)


def tile(bitmap, zoom=1, window=None):
    """A bitmap as it looks on the unlit display, optionally cut to a window (left, top, right, bottom) and enlarged."""
    lit = bitmap.picture()
    seen = Image.new("RGB", lit.size, (0, 0, 0))
    seen.paste(lit, mask=lit)
    if window:
        seen = seen.crop(window)
    return seen.resize((seen.width * zoom, seen.height * zoom), Image.NEAREST) if zoom != 1 else seen


def contact_sheet(frames, target, zoom=6, columns=FPS, window=None):
    """An animation as one picture: its frames in reading order, `columns` to a line (25 is a line per second)."""
    tiles = [tile(frame, zoom, window) for frame in frames]
    step_x, step_y = tiles[0].width + GUTTER, tiles[0].height + GUTTER
    board = Image.new("RGB", (columns * step_x, -(-len(tiles) // columns) * step_y), SHEET_GROUND)
    for index, picture in enumerate(tiles):
        line, column = divmod(index, columns)
        board.paste(picture, (column * step_x, line * step_y))
    target.parent.mkdir(parents=True, exist_ok=True)
    board.save(target)


def strip_sheet(sprites, path):
    """Sprites (a Bitmap each, 20x16) in a row at 1x, 2x and 8x, wrapped to fit a screen."""
    per_row = 9
    rows = math.ceil(len(sprites) / per_row)
    out = Image.new("RGB", (per_row * 164, 60 + rows * 132), SHEET_GROUND)
    for i, canvas in enumerate(sprites):
        im = tile(canvas)
        if i < 36:
            out.paste(im, (i * 21, 0))
            out.paste(im.resize((canvas.width * 2, canvas.height * 2), Image.NEAREST), (i * 41, 20))
        out.paste(im.resize((canvas.width * 8, canvas.height * 8), Image.NEAREST), ((i % per_row) * 164, 60 + (i // per_row) * 132))
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path)


def sprite_sheets():
    coins = []
    for face in "HT":
        for wf, edge in ((14, 0), (12, 1), (10, 1), (8, 2), (6, 2), (4, 2), (2, 2), (0, 0)):
            canvas = Bitmap(20, 16)
            sprite = spin_sprite(face, wf, edge, "R")
            canvas.stamp(sprite, 3 + (COIN - len(sprite[0])) // 2, 1, PALETTE[(face, 0)])
            coins.append(canvas)
    strip_sheet(coins, SHEETS / "review-coin-sprites.png")
    dice = []
    for n in range(1, 7):
        canvas = Bitmap(20, 16)
        canvas.stamp(DIE_FACE[n], 3, 1, DIE_TONE["lit"])
        dice.append(canvas)
    for a in (0.15, 0.3, 0.45, 0.6, 0.75, 0.9):
        canvas = Bitmap(20, 16)
        rows = die_turn(5, 6, a, 1)
        stamp_colors(canvas, rows, 3 + (COIN - len(rows[0])) // 2, 1)
        dice.append(canvas)
    strip_sheet(dice, SHEETS / "review-dice-sprites.png")
    balls = []
    for i in range(18):
        canvas = Bitmap(20, 16)
        canvas.stamp(ball_sprite(i / 18), 3, 1, BALL)
        balls.append(canvas)
    strip_sheet(balls, SHEETS / "review-number-sprites.png")


def back_sheet(images, path, scale=4):
    per_row = 6
    rows = math.ceil(len(images) / per_row)
    out = Image.new("RGB", (per_row * (44 * scale + 8), rows * (44 * scale + 44 + 16)), (0, 0, 0))
    for i, im in enumerate(images):
        on_black = Image.new("LA", im.size, (0, 255))
        on_black.alpha_composite(im)
        on_black = on_black.convert("RGB")
        x, y = (i % per_row) * (44 * scale + 8), (i // per_row) * (44 * scale + 44 + 16)
        out.paste(on_black.resize((44 * scale, 44 * scale), Image.NEAREST), (x, y))
        out.paste(on_black, (x, y + 44 * scale + 8))
    out.save(path)


ONE_SHOT = ("flip_", "roll_", "draw")


def write_anim(stem, named, all_clear=False, text=(TEXT_X, W - 1), window=(0, 0, 20, 16)):
    """Checks the frames of an animation, packs them into src/animations/<stem>.anim and writes its sheets."""
    for name, part in named:
        once = name.startswith(ONE_SHOT)
        for i, frame in enumerate(part):
            assert frame.width == W and frame.height == H
            assert all(color[3] == 255 for color in frame.colors()), f"{stem} {name}: a half transparent pixel"
            if all_clear or not once or i == len(part) - 1:
                assert not frame.lit_in(*text), f"{stem} {name} frame {i} draws where the text goes"

    frames, sections = [], []
    for name, part in named:
        sections.append((name, len(frames), len(frames) + len(part) - 1))
        frames += part
    anim = APP / f"src/animations/{stem}.anim"
    size = encode_anim(frames, sections, anim)

    # Read the file back: its header and its sections.
    data = anim.read_bytes()
    head = "<8s BBBB HHBB II II"
    sig, _flags, width, height, mode, _mm, _mp, fps, _pad, _sections_len, _frames_len, section_count, frame_count = struct.unpack_from(head, data)
    assert (sig, width, height, mode, fps, frame_count) == (b"bicycle1", W, H, 2, FPS, len(frames))
    found, at = [], struct.calcsize(head)
    for _ in range(section_count):
        start, end, _offs = struct.unpack_from("<III", data, at)
        stop = data.index(b"\0", at + 12)
        found.append((data[at + 12 : stop].decode(), start, end))
        at = stop + 1
    assert found == [("default", 0, len(frames) - 1)] + sections, found

    print(f"src/animations/{stem}.anim: {W}x{H}, {FPS} fps, {len(frames)} frames, {size} bytes")
    with tempfile.TemporaryDirectory(prefix="coin-flip-size-") as tmp:
        for (name, first, last), (_, part) in zip(sections, named):
            alone = encode_anim(part, [], Path(tmp) / f"{name}.anim")
            kind = "one-shot" if name.startswith(ONE_SHOT) else "loop"
            print(f"  {name:<11} frames {first:>3}..{last:<3} {len(part):>2} frames  {len(part) * 1000 // FPS:>4} ms  {kind:<8} ~{alone} bytes")

    # Contact sheets: the whole frames at 6x, a row per second; and smaller ones that fit a screen.
    for name, part in named:
        contact_sheet(part, SHEETS / f"{stem}-{name}.png")
        if name.startswith(("flip_", "roll_")):
            contact_sheet(part, SHEETS / f"review-{stem}-{name}.png", zoom=4, columns=5)
        elif window is None:
            contact_sheet(part, SHEETS / f"review-{stem}-{name}.png", zoom=4, columns=5)
        else:
            contact_sheet(part, SHEETS / f"review-{stem}-{name}.png", zoom=8, columns=1480 // ((window[2] - window[0]) * 8 + GUTTER), window=window)
    return anim


def main():
    SHEETS.mkdir(parents=True, exist_ok=True)
    written = []

    # The coin.
    idle = resting("H", glint_at=10, star_at=19)
    charging = charge()
    flips = {"H": flip("H"), "T": flip("T")}
    rests = {"H": resting("H"), "T": resting("T")}
    assert charging[0] == idle[0], "charge must start from the idle coin"
    assert flips["H"][0] == flips["T"][0], "both flips start alike"
    assert flips["H"][-1] == rests["H"][0] and flips["T"][-1] == rests["T"][0], "a flip must end on the first frame of its rest"
    assert all(30 <= len(f) <= 45 for f in flips.values())
    written.append(
        write_anim(
            "coin",
            [("idle", idle), ("charge", charging), ("flip_heads", flips["H"]), ("flip_tails", flips["T"]), ("rest_heads", rests["H"]), ("rest_tails", rests["T"])],
        )
    )

    # The die.
    die_idle = die_resting(DIE_IDLE, glint_at=10, star_at=19)
    rattle = die_charge()
    rolls = {n: roll(n) for n in range(1, 7)}
    die_rests = {n: die_resting(n) for n in range(1, 7)}
    assert rattle[0] == die_idle[0], "charge must start from the idle die"
    for n in range(1, 7):
        assert rolls[n][0] == rolls[1][0], "every roll starts alike"
        assert rolls[n][-1] == die_rests[n][0], "a roll must end on the first frame of its rest"
        assert 30 <= len(rolls[n]) <= 40
    written.append(
        write_anim(
            "dice",
            [("idle", die_idle), ("charge", rattle), *((f"roll_{n}", rolls[n]) for n in range(1, 7)), *((f"rest_{n}", die_rests[n]) for n in range(1, 7))],
        )
    )

    # The number ball.
    ball_idle = ball_resting(glint_at=10, star_at=19)
    whirl = ball_charge()
    drawing = ball_draw()
    ball_rest = ball_resting()
    assert whirl[0] == ball_idle[0], "charge must start from the idle ball"
    assert drawing[-1] == ball_rest[0], "the draw must end on the first frame of the rest"
    written.append(write_anim("number", [("idle", ball_idle), ("charge", whirl), ("draw", drawing), ("rest", ball_rest)], all_clear=True))

    # The pair of dice: two files with the same sections, frame for frame.
    pair = {}
    for which, stem in (("L", "dice2_left"), ("R", "dice2_right")):
        rest_glint, idle_glint, idle_star = PAIR_GLINT[which]
        pair_idle = pair_resting(which, PAIR_IDLE[which], idle_glint, idle_star)
        pair_rattle = pair_charge(which)
        pair_rolls = {n: pair_roll(which, n) for n in range(1, 7)}
        pair_rests = {n: pair_resting(which, n, rest_glint) for n in range(1, 7)}
        assert len(pair_idle) == 50 and len(pair_rattle) == 16
        assert pair_rattle[0] == pair_idle[0], "charge must start from the idle die"
        for n in range(1, 7):
            assert len(pair_rolls[n]) == 36 and len(pair_rests[n]) == 50
            assert pair_rolls[n][0] == pair_rolls[1][0], "every roll starts alike"
            assert pair_rolls[n][-1] == pair_rests[n][0], "a roll must end on the first frame of its rest"
        pair[which] = [("idle", pair_idle), ("charge", pair_rattle), *((f"roll_{n}", pair_rolls[n]) for n in range(1, 7)), *((f"rest_{n}", pair_rests[n]) for n in range(1, 7))]
        written.append(write_anim(stem, pair[which], text=PAIR_MIDDLE, window=None))
    assert [(name, len(part)) for name, part in pair["L"]] == [(name, len(part)) for name, part in pair["R"]], "the two files must keep step"
    # The two files as the bar shows them, the right one over the left one.
    both = {name: (dict(pair["L"])[name], dict(pair["R"])[name]) for name, _ in pair["L"]}
    for name in ("idle", "charge", "rest_2"):
        frames = [together(a, b) for a, b in zip(*both[name])]
        contact_sheet(frames, SHEETS / f"review-dice2-{name}.png", zoom=4, columns=5)
    for a, b in ((1, 6), (3, 3), (5, 2), (6, 4)):
        frames = [together(x, y) for x, y in zip(dict(pair["L"])[f"roll_{a}"], dict(pair["R"])[f"roll_{b}"])]
        contact_sheet(frames, SHEETS / f"review-dice2-roll_{a}+{b}.png", zoom=4, columns=5)
        contact_sheet(frames, SHEETS / f"dice2-roll_{a}+{b}.png")
    # The end of a roll with the app's part mocked in: each die's number beside it, the total in the middle.
    ends = [(4, 3), (1, 6), (6, 6), (5, 5), (1, 1), (5, 6), (2, 2), (6, 4)]
    mocks = [total_mock(dict(pair["L"])[f"rest_{a}"][0], dict(pair["R"])[f"rest_{b}"][0], a, b) for a, b in ends]
    contact_sheet(mocks, SHEETS / "review-dice2-total.png", zoom=8, columns=2)

    # The pictures.
    images = APP / "src/images"
    images.mkdir(parents=True, exist_ok=True)
    backs = {
        "back_heads.png": back_image(lambda x, y: big_face("H", x, y)),
        "back_tails.png": back_image(lambda x, y: big_face("T", x, y)),
        "back_coin.png": back_image(turning_coin),
        **{f"back_dice_{n}.png": back_image(lambda x, y, n=n: big_die(n, x, y)) for n in range(1, 7)},
        "back_number.png": back_image(big_ball),
    }
    for name, im in backs.items():
        assert im.size == (44, 44) and im.mode == "LA"
        im.save(images / name, optimize=True)
    sums = {}
    for prefix, colors in SUM_COLORS.items():
        for n in range(10):
            sums[f"sum_{prefix}{n}.png"] = digit_bitmap(n, colors)
    for name, bitmap in sums.items():
        bitmap.picture().save(images / name, optimize=True)
        written.append(images / name)
    print("src/images/sum_N.png and sum_gold_N.png: RGBA, 16 px tall; widths " + ", ".join(f"{n}: {sums[f'sum_{n}.png'].width}" for n in range(10)))
    strip = Bitmap(120, 34)
    x = 1
    for n in range(10):
        for row, prefix in enumerate(SUM_COLORS):
            for (px, py), color in sums[f"sum_{prefix}{n}.png"].lit.items():
                strip.plot(x + px, row * 18 + py, color)
        x += sums[f"sum_{n}.png"].width + 2
    tile(strip, 8).save(SHEETS / "review-sum-digits.png")
    icon = Bitmap(16, 16)
    icon.stamp(face_sprite("H", 16), 0, 0, GOLD)
    icon.picture().save(images / "icon_source.png", optimize=True)
    for name in [*backs, "icon_source.png"]:
        with Image.open(images / name) as im:
            print(f"src/images/{name}: {im.size[0]}x{im.size[1]} {im.mode}, {(images / name).stat().st_size} bytes")
        written.append(images / name)

    sprite_sheets()
    back_sheet(list(backs.values()), SHEETS / "review-back.png")
    tile(icon, 8).save(SHEETS / "review-icon.png")

    digest = hashlib.sha256()
    for path in written:
        digest.update(path.read_bytes())
    print(f"sheets in tools/sheets/; sha256 of the art {digest.hexdigest()[:16]}")


if __name__ == "__main__":
    main()
