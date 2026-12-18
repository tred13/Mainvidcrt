#!/usr/bin/env python3
"""Crusader Knight, generated from code.

    python3 tools/mkcharacter.py luanti/skit

Writes three things, all from the same box list:
  models/crusader.obj    rigid mesh for the Luanti engine (units = blocks)
  textures/crusader.png  64x64 pixel-art atlas (stdlib PNG writer, no Pillow)
  crusader.bbmodel       Blockbench file (java_block format) for hand editing

Box coordinates are in Blockbench units (1 unit = 1/16 block), y up, feet at y=0.
"""
import json
import math
import os
import struct
import sys
import uuid
import zlib

# ----------------------------------------------------------------- materials
MATS = {
    "steel":      ((150, 160, 176), (0, 0)),
    "steel_dark": ((92, 102, 118), (16, 0)),
    "gold":       ((224, 178, 58), (32, 0)),
    "red":        ((176, 52, 47), (48, 0)),
    "red_dark":   ((122, 32, 30), (0, 16)),
    "skin":       ((222, 178, 140), (16, 16)),
    "wood":       ((110, 80, 50), (32, 16)),
    "void":       ((28, 30, 36), (48, 16)),
}
ATLAS = 64
CELL = 16

# --------------------------------------------------------------- the model
# (name, from, to, material) — x0<x1, y0<y1, z0<z1
BOXES = [
    ("head",        (-4.0, 24.0, -4.0), (4.0, 31.0, 4.0), "skin"),
    ("helm",        (-5.0, 25.0, -5.0), (5.0, 32.0, 5.0), "steel"),
    ("helm_top",    (-5.4, 31.6, -5.4), (5.4, 33.0, 5.4), "steel_dark"),
    ("visor",       (-3.6, 27.2, -5.6), (3.6, 28.6, -4.8), "void"),
    ("crest",       (-1.0, 32.6, -1.0), (1.0, 35.0, 4.0), "red"),
    ("torso",       (-4.0, 12.0, -2.0), (4.0, 24.0, 2.0), "steel"),
    ("tabard",      (-4.3, 12.0, -2.4), (4.3, 21.0, -2.0), "red"),
    ("tabard_cross", (-1.0, 13.0, -2.6), (1.0, 19.0, -2.3), "gold"),
    ("belt",        (-4.4, 11.4, -2.4), (4.4, 12.6, 2.4), "gold"),
    ("arm_l",       (-8.0, 12.0, -2.0), (-4.0, 24.0, 2.0), "steel_dark"),
    ("arm_r",       (4.0, 12.0, -2.0), (8.0, 24.0, 2.0), "steel_dark"),
    ("glove_l",     (-8.2, 10.4, -2.2), (-3.8, 12.2, 2.2), "steel"),
    ("glove_r",     (3.8, 10.4, -2.2), (8.2, 12.2, 2.2), "steel"),
    ("leg_l",       (-4.0, 0.0, -2.0), (0.0, 12.0, 2.0), "steel_dark"),
    ("leg_r",       (0.0, 0.0, -2.0), (4.0, 12.0, 2.0), "steel_dark"),
    ("boot_l",      (-4.2, -0.2, -2.4), (0.2, 2.4, 2.4), "wood"),
    ("boot_r",      (-0.2, -0.2, -2.4), (4.2, 2.4, 2.4), "wood"),
    ("blade",       (9.2, 5.0, -0.7), (10.4, 19.0, 0.7), "steel"),
    ("blade_edge",  (9.9, 5.0, -0.9), (10.6, 19.0, 0.9), "steel_dark"),
    ("guard",       (8.0, 18.6, -1.4), (11.6, 20.0, 1.4), "gold"),
    ("grip",        (9.4, 20.0, -0.5), (10.2, 23.0, 0.5), "wood"),
    ("pommel",      (9.2, 23.0, -0.7), (10.4, 24.0, 0.7), "gold"),
    ("shield",      (4.6, 8.0, -5.2), (5.8, 21.0, -4.2), "red"),
    ("shield_rim",  (4.4, 7.6, -5.4), (6.0, 21.4, -5.0), "gold"),
    ("shield_cross_v", (4.7, 10.0, -5.55), (5.7, 19.0, -5.25), "gold"),
    ("shield_cross_h", (4.7, 13.6, -5.55), (5.7, 15.4, -5.25), "gold"),
]


# ------------------------------------------------------------------- texture
def build_atlas():
    px = bytearray(ATLAS * ATLAS * 3)
    # background: mid steel so any stray UV looks like metal
    for i in range(ATLAS * ATLAS):
        px[i * 3:i * 3 + 3] = bytes((120, 130, 146))
    for name, (base, (cx, cy)) in MATS.items():
        rng = 0x2F6E2B1  # fixed seed => identical texture every run
        for y in range(CELL):
            for x in range(CELL):
                rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
                n = (rng >> 16) % 5 - 2          # -2..+2 pixel-art noise
                shade = 0
                if y == 0:
                    shade = 22
                elif y == CELL - 1:
                    shade = -26
                elif y in (1, CELL - 2):
                    shade = 8 if y == 1 else -10
                if x in (0, CELL - 1):
                    shade -= 14
                col = tuple(max(0, min(255, c + shade + n)) for c in base)
                o = ((cy + y) * ATLAS + cx + x) * 3
                px[o:o + 3] = bytes(col)
    return px


def write_png(path, width, height, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + bytes(rgb[y * width * 3:(y + 1) * width * 3])
                   for y in range(height))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


# ----------------------------------------------------------------------- obj
# unit cube corner order: 0..3 bottom (y0), 4..7 top (y1)
FACES = [
    ((0, 3, 2, 1), (0, -1, 0)),   # bottom
    ((4, 5, 6, 7), (0, 1, 0)),    # top
    ((0, 1, 5, 4), (0, 0, -1)),   # north
    ((2, 3, 7, 6), (0, 0, 1)),    # south
    ((3, 0, 4, 7), (-1, 0, 0)),   # west
    ((1, 2, 6, 5), (1, 0, 0)),    # east
]


def write_obj(path):
    verts, uvs, norms, tris = [], [], [], []
    def v_index(p):
        verts.append(p)
        return len(verts)
    def vt_index(cell, corner):
        cx, cy = MATS[cell][1]
        # corners: (0,0) (1,0) (1,1) (0,1) of the cell, in image space
        u = (cx + (CELL - 1) * corner[0]) / ATLAS
        v = 1.0 - (cy + (CELL - 1) * corner[1]) / ATLAS
        uvs.append((u, v))
        return len(uvs)
    def vn_index(n):
        norms.append(n)
        return len(norms)

    for name, frm, to, mat in BOXES:
        x0, y0, z0 = frm
        x1, y1, z1 = to
        corners = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
                   (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
        base = len(verts)
        for c in corners:                      # 1/16 unit -> blocks
            v_index((c[0] / 16.0, c[1] / 16.0, c[2] / 16.0))
        for quad, n in FACES:
            ni = vn_index(n)
            uv_corners = [(0, 1), (1, 1), (1, 0), (0, 0)]   # w,h -> flipped v
            qi = [vt_index(mat, uv_corners[k]) for k in range(4)]
            a, b, c_, d = [base + i + 1 for i in quad]
            tris.append((a, qi[0], ni, b, qi[1], ni, c_, qi[2], ni))
            tris.append((a, qi[0], ni, c_, qi[2], ni, d, qi[3], ni))

    with open(path, "w", encoding="ascii") as fh:
        fh.write("# vidcrit crusader knight - generated, do not edit by hand\n")
        fh.write("o crusader\n")
        for x, y, z in verts:
            fh.write("v %.5f %.5f %.5f\n" % (x, y, z))
        for u, v in uvs:
            fh.write("vt %.5f %.5f\n" % (u, v))
        for x, y, z in norms:
            fh.write("vn %.5f %.5f %.5f\n" % (x, y, z))
        for t in tris:
            fh.write("f %d/%d/%d %d/%d/%d %d/%d/%d\n" % t)
    return len(verts), len(tris)


# ------------------------------------------------------------------- bbmodel
def write_bbmodel(path):
    elements, outliner = [], []
    for name, frm, to, mat in BOXES:
        cx, cy = MATS[mat][1]
        faces = {f: {"uv": [cx, cy, CELL, CELL], "texture": 0}
                 for f in ("north", "east", "south", "west", "up", "down")}
        elements.append({
            "name": name, "from": list(frm), "to": list(to),
            "origin": [0, 0, 0], "uuid": str(uuid.uuid4()),
            "faces": faces, "type": "cube",
        })
        outliner.append(elements[-1]["uuid"])
    model = {
        "meta": {"format_version": "4.5", "model_format": "java_block",
                 "box_uv": False},
        "name": "Crusader Knight",
        "geometry_name": "crusader",
        "resolution": {"width": ATLAS, "height": ATLAS},
        "elements": elements,
        "outliner": [{"name": "knight", "origin": [0, 0, 0],
                      "uuid": str(uuid.uuid4()), "children": outliner}],
        "textures": ["crusader.png"],
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(model, fh, indent=1)


def check():
    """Structural self-test — no rendering, just maths."""
    bad = []
    for name, frm, to, mat in BOXES:
        if any(b <= a for a, b in zip(frm, to)):
            bad.append(f"{name}: empty volume")
        if mat not in MATS:
            bad.append(f"{name}: unknown material {mat}")
        cx, cy = MATS[mat][1]
        if cx < 0 or cy < 0 or cx + CELL > ATLAS or cy + CELL > ATLAS:
            bad.append(f"{name}: uv outside atlas")
    xs = [c for _, f, t, _ in BOXES for c in (f[0], t[0])]
    ys = [c for _, f, t, _ in BOXES for c in (f[1], t[1])]
    zs = [c for _, f, t, _ in BOXES for c in (f[2], t[2])]
    print(f"  boxes      : {len(BOXES)}")
    print(f"  size (px)  : {max(xs)-min(xs):.1f} x {max(ys)-min(ys):.1f} x {max(zs)-min(zs):.1f}")
    print(f"  size (blk) : {(max(xs)-min(xs))/16:.2f} x {(max(ys)-min(ys))/16:.2f} x {(max(zs)-min(zs))/16:.2f}")
    print(f"  feet at y  : {min(ys)/16:.3f} blocks")
    if bad:
        for b in bad:
            print("  FAIL:", b)
        raise SystemExit(1)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "luanti/skit"
    os.makedirs(os.path.join(out, "models"), exist_ok=True)
    os.makedirs(os.path.join(out, "textures"), exist_ok=True)
    print("[knight] checking")
    check()
    print("[knight] atlas")
    write_png(os.path.join(out, "textures", "crusader.png"), ATLAS, ATLAS, build_atlas())
    print("[knight] mesh")
    nv, nt = write_obj(os.path.join(out, "models", "crusader.obj"))
    print(f"  obj        : {nv} verts, {nt} tris")
    print("[knight] blockbench")
    write_bbmodel(os.path.join(out, "crusader.bbmodel"))
    for p in ("models/crusader.obj", "textures/crusader.png", "crusader.bbmodel"):
        full = os.path.join(out, p)
        print(f"  {p:<26} {os.path.getsize(full):>8} bytes")


if __name__ == "__main__":
    main()
