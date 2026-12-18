#!/usr/bin/env python3
"""Real skins, in the real 64x64 layout.

    python3 tools/skins.py   ->  film/skins/{bo,nan,wick,wooly,pip}.png

Every region is where the game puts it: a head occupies (0,0)-(32,16), a body
(16,16)-(40,32), the right arm (40,16)-(56,32), the left arm (32,48)-(48,64),
the right leg (0,16)-(16,32), the left leg (16,48)-(32,64).  The face is the
8x8 at (8,8) - one face, on the front, and nowhere else.
"""
import math
import os
import struct
import zlib

W = 64


def blank():
    return [[(255, 0, 255)] * W for _ in range(W)]


def put(c, x, y, col):
    if 0 <= x < W and 0 <= y < W:
        c[y][x] = col


def rect(c, x0, y0, x1, y1, col):
    for y in range(int(y0), int(y1)):
        for x in range(int(x0), int(x1)):
            put(c, x, y, col)


def hashnoise(x, y, amt, seed=0):
    h = (x * 374761393 + y * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((h >> 11) % 1001) / 1000.0 * 2.0 * amt - amt


def shade(col, d):
    return tuple(max(0, min(255, int(v + d))) for v in col)


def fill(c, x0, y0, x1, y1, col, amt=5, seed=0):
    """a flat colour that is not dead flat: one texel at a time"""
    for y in range(int(y0), int(y1)):
        for x in range(int(x0), int(x1)):
            put(c, x, y, shade(col, hashnoise(x, y, amt, seed)))


def faces(u, v, w, h, d):
    """the six rectangles of a box, measured from the box's own base"""
    return {
        "+y": (u + d, v, u + d + w, v + d),
        "-y": (u + d + w, v, u + d + 2 * w, v + d),
        "+x": (u, v + d, u + d, v + d + h),
        "-z": (u + d, v + d, u + d + w, v + d + h),
        "-x": (u + d + w, v + d, u + d + w + d, v + d + h),
        "+z": (u + d + w + d, v + d, u + d + 2 * w + d, v + d + h),
    }


HEAD = faces(0, 0, 8, 8, 8)
BODY = faces(16, 16, 8, 12, 4)
ARM_R = faces(40, 16, 4, 12, 4)
ARM_L = faces(32, 48, 4, 12, 4)
LEG_R = faces(0, 16, 4, 12, 4)
LEG_L = faces(16, 48, 4, 12, 4)
PARTS = {"head": HEAD, "body": BODY, "arm_r": ARM_R, "arm_l": ARM_L,
         "leg_r": LEG_R, "leg_l": LEG_L}


def face_front(c, skin, hair, cap, beard, brow, seed):
    """the 8x8 at (8,8).  Steve's order, nothing else:
    hair, brow, eyes, nose, mouth, chin."""
    x, y = 8, 8
    for yy in range(y, y + 8):
        for xx in range(x, x + 8):
            put(c, xx, yy, shade(skin, hashnoise(xx, yy, 3, seed)))
    fill(c, x, y, x + 8, y + 2, hair, 4, seed)              # hairline
    fill(c, x, y + 2, x + 8, y + 3, cap, 3, seed + 2)       # cap band, 1 px
    for ex in (x + 1, x + 5):                                # two eyes, 2x2
        rect(c, ex, y + 3, ex + 2, y + 5, (248, 248, 246))
        rect(c, ex + 1, y + 3, ex + 2, y + 4, brow)
        rect(c, ex + 1, y + 4, ex + 2, y + 5, (34, 44, 62))
    rect(c, x + 3, y + 5, x + 5, y + 6, shade(skin, -22))    # nose
    rect(c, x + 2, y + 6, x + 6, y + 7, shade(skin, -46))    # mouth line
    if beard:
        rect(c, x, y + 6, x + 1, y + 8, hair)                # jawline
        rect(c, x + 7, y + 6, x + 8, y + 8, hair)
        rect(c, x, y + 7, x + 8, y + 8, hair)


def person(name, skin, hair, tunic, tunic_d, trouser, boot, cap, cap_d, beard, seed):
    c = blank()
    f = HEAD
    fill(c, *f["+x"], skin, 4, seed + 10)
    fill(c, *f["-x"], skin, 4, seed + 11)
    fill(c, *f["+y"], cap, 4, seed + 12)
    fill(c, *f["-y"], shade(hair, -10), 4, seed + 13)
    fill(c, *f["+z"], hair, 4, seed + 14)
    fill(c, *f["-z"], skin, 4, seed + 15)
    face_front(c, skin, hair, cap_d, beard, (30, 36, 50), seed)
    # the hairline wraps the sides and the back
    for side in ("+x", "-x", "+z"):
        x0, y0, x1, y1 = f[side]
        rect(c, x0, y0, x1, y0 + 3, hair)
    x0, y0, x1, y1 = f["+x"]
    rect(c, x0, y0 + 3, x0 + 1, y1, hair)                    # sideburn
    x0, y0, x1, y1 = f["-x"]
    rect(c, x1 - 1, y0 + 3, x1, y1, hair)
    # the cap sits over the top of the head and the first pixel of every side
    for side in ("+x", "-x", "+z", "-z"):
        x0, y0, x1, y1 = f[side]
        rect(c, x0, y0, x1, y0 + 1, cap_d)

    b = BODY
    for side in ("+x", "-x", "+z", "-z", "+y", "-y"):
        fill(c, *b[side], tunic, 4, seed + 20)
    x0, y0, x1, y1 = b["-z"]
    rect(c, x0, y0, x1, y0 + 1, tunic_d)                     # collar
    rect(c, x0 + 4, y0 + 1, x0 + 5, y0 + 8, tunic_d)         # placket
    rect(c, x0, y0 + 8, x1, y0 + 10, shade(trouser, 10))     # belt
    rect(c, x0 + 3, y0 + 8, x0 + 5, y0 + 10, (196, 168, 92))  # buckle
    rect(c, x0 + 1, y0 + 3, x0 + 2, y0 + 4, tunic_d)          # two buttons
    rect(c, x0 + 6, y0 + 3, x0 + 7, y0 + 4, tunic_d)
    x0, y0, x1, y1 = b["+z"]
    rect(c, x0 + 1, y0 + 1, x1 - 1, y0 + 8, tunic_d)          # back yoke
    x0, y0, x1, y1 = b["+y"]
    rect(c, x0, y0, x1, y1, tunic_d)                          # shoulders

    for part, sleeve in ((ARM_R, True), (ARM_L, True)):
        for side in ("+x", "-x", "+z", "-z", "+y", "-y"):
            fill(c, *part[side], tunic, 4, seed + 30)
        for side in ("+x", "-x", "+z", "-z"):
            x0, y0, x1, y1 = part[side]
            rect(c, x0, y0 + 8, x1, y1, skin)               # bare forearm
            rect(c, x0, y1 - 1, x1, y1, shade(skin, -20))    # hand
        x0, y0, x1, y1 = part["+y"]
        rect(c, x0, y0, x1, y1, tunic_d)                     # shoulder seam

    for part in (LEG_R, LEG_L):
        for side in ("+x", "-x", "+z", "-z", "+y", "-y"):
            fill(c, *part[side], trouser, 4, seed + 40)
        for side in ("+x", "-x", "+z", "-z"):
            x0, y0, x1, y1 = part[side]
            rect(c, x0, y1 - 2, x1, y1, boot)                # boots, 2 px
        x0, y0, x1, y1 = part["+y"]
        rect(c, x0, y0, x1, y1, shade(trouser, -12))
    return c


TILES = {
    "wick": ["fur", "fur_white", "fur_dark", "collar", "nose", "eye", "paw"],
    "wooly": ["wool", "wool_dark", "skin", "hoof", "eye", "nose"],
    "pip": ["plumage", "plumage_dn", "comb", "beak", "leg", "eye"],
}
TILE_FACE = {"wick": (0, 32), "wooly": (32, 32), "pip": (48, 32)}
COL = {
    "fur": (138, 138, 144), "fur_white": (228, 228, 230), "fur_dark": (86, 86, 92),
    "collar": (176, 44, 40), "nose": (26, 26, 30), "eye": (22, 22, 26),
    "paw": (108, 108, 114),
    "wool": (240, 240, 238), "wool_dark": (206, 206, 202), "skin": (216, 192, 168),
    "hoof": (104, 100, 92),
    "plumage": (246, 246, 242), "plumage_dn": (216, 216, 212), "comb": (198, 44, 38),
    "beak": (232, 162, 44), "leg": (230, 150, 34),
}


def bestiary(name):
    c = blank()
    order = TILES[name]
    for i, mat in enumerate(order):
        x0, y0 = (i % 4) * 16, (i // 4) * 16
        base = COL[mat]
        amt = 10 if mat in ("wool", "wool_dark") else 5
        fill(c, x0, y0, x0 + 16, y0 + 16, base, amt, i)
        if mat in ("wool", "wool_dark"):
            for yy in range(0, 16, 4):
                for xx in range(0, 16, 4):
                    if (xx + yy) % 8 == 0:
                        rect(c, x0 + xx, y0 + yy, x0 + xx + 2, y0 + yy + 2,
                             shade(base, 12))
                    else:
                        rect(c, x0 + xx + 2, y0 + yy + 2, x0 + xx + 4, y0 + yy + 4,
                             shade(base, -14))
    fx, fy = TILE_FACE[name]
    if name == "wick":
        fill(c, fx, fy, fx + 16, fy + 16, COL["fur"], 5, 3)
        fill(c, fx, fy + 12, fx + 16, fy + 16, COL["fur_white"], 4, 4)   # muzzle
        for ex in (fx + 2, fx + 10):
            rect(c, ex, fy + 5, ex + 4, fy + 8, (240, 240, 240))
            rect(c, ex + 1, fy + 6, ex + 3, fy + 8, (32, 34, 40))
        rect(c, fx + 6, fy + 9, fx + 10, fy + 12, COL["nose"])           # nose
        rect(c, fx + 7, fy + 13, fx + 9, fy + 15, shade(COL["fur_dark"], -10))
    elif name == "wooly":
        fill(c, fx, fy, fx + 16, fy + 5, COL["wool"], 10, 5)             # fringe
        fill(c, fx, fy + 5, fx + 16, fy + 16, COL["skin"], 5, 6)
        for ex in (fx + 2, fx + 10):
            rect(c, ex, fy + 7, ex + 3, fy + 10, COL["eye"])
        rect(c, fx + 5, fy + 13, fx + 11, fy + 15, shade(COL["skin"], -40))
    else:
        fill(c, fx, fy, fx + 16, fy + 16, COL["plumage"], 5, 7)
        for ex in (fx + 3, fx + 9):
            rect(c, ex, fy + 4, ex + 2, fy + 7, COL["eye"])
        rect(c, fx + 6, fy + 8, fx + 10, fy + 12, COL["beak"])
    return c


def write_png(path, c):
    raw = b"".join(b"\x00" + bytes(v for px in row for v in px) for row in c)
    def chunk(tag, body):
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    open(path, "wb").write(png)


PEOPLE = {
    # a night-shift guard in a blue tunic, a stubble beard, an olive cap
    "bo": dict(skin=(214, 160, 116), hair=(58, 40, 28), tunic=(52, 78, 128),
               tunic_d=(36, 56, 96), trouser=(58, 52, 48), boot=(34, 30, 28),
               cap=(96, 112, 58), cap_d=(70, 84, 42), beard=True, seed=3),
    # the second guard: a woman, red jacket, dark hair
    "nan": dict(skin=(224, 176, 138), hair=(46, 32, 26), tunic=(148, 48, 46),
                tunic_d=(112, 34, 34), trouser=(48, 46, 56), boot=(32, 30, 32),
                cap=(150, 74, 40), cap_d=(112, 54, 30), beard=False, seed=11),
}

if __name__ == "__main__":
    out = os.path.join("film", "skins")
    os.makedirs(out, exist_ok=True)
    for n, spec in PEOPLE.items():
        write_png(os.path.join(out, n + ".png"), person(n, **spec))
    for n in TILES:
        write_png(os.path.join(out, n + ".png"), bestiary(n))
    print("[skins] %d skins -> %s" % (len(PEOPLE) + len(TILES), out))
