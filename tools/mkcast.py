#!/usr/bin/env python3
"""The cast of the film, generated from code.

    python3 tools/mkcast.py luanti/skit

Writes, all from plain box lists (no hand modelling, no external assets):
  models/<char>.obj     rigid mesh for the Luanti engine (units = blocks)
  textures/cast.png     64x64 pixel-art atlas shared by every character
  cast.bbmodel          Blockbench file of the knight, for hand editing
  cast.lua              mesh name + real height per character (read by init.lua)

Box coordinates are Blockbench units (1 unit = 1/16 block), y up, feet at y=0.
Every model is authored facing -Z (its face looks down -Z).
"""
import json
import os
import struct
import sys
import uuid
import zlib

# ------------------------------------------------------------------ materials
# 16 cells of 16x16 in a 64x64 atlas
MATS = {
    "steel":       ((150, 160, 176), (0, 0)),
    "steel_dark":  ((92, 102, 118), (16, 0)),
    "gold":        ((224, 178, 58), (32, 0)),
    "red":         ((176, 52, 47), (48, 0)),
    "red_dark":    ((122, 32, 30), (0, 16)),
    "skin":        ((222, 178, 140), (16, 16)),
    "wood":        ((110, 80, 50), (32, 16)),
    "void":        ((28, 30, 36), (48, 16)),
    "purple":      ((104, 68, 158), (0, 32)),
    "purple_dark": ((70, 44, 116), (16, 32)),
    "green":       ((74, 124, 66), (32, 32)),
    "green_dark":  ((46, 84, 44), (48, 32)),
    "leather":     ((132, 92, 56), (0, 48)),
    "blue":        ((58, 84, 156), (16, 48)),
    "white":       ((226, 226, 228), (32, 48)),
    "grey":        ((120, 120, 128), (48, 48)),
}
ATLAS = 64
CELL = 16

# ---------------------------------------------------------------- the cast
KNIGHT = [
    ("head",           (-4.0, 24.0, -4.0), (4.0, 31.0, 4.0), "skin"),
    ("helm",           (-5.0, 25.0, -5.0), (5.0, 32.0, 5.0), "steel"),
    ("helm_top",       (-5.4, 31.6, -5.4), (5.4, 33.0, 5.4), "steel_dark"),
    ("visor",          (-3.6, 27.2, -5.6), (3.6, 28.6, -4.8), "void"),
    ("crest",          (-1.0, 32.6, -1.0), (1.0, 35.0, 4.0), "red"),
    ("torso",          (-4.0, 12.0, -2.0), (4.0, 24.0, 2.0), "steel"),
    ("tabard",         (-4.3, 12.0, -2.4), (4.3, 21.0, -2.0), "red"),
    ("tabard_cross",   (-1.0, 13.0, -2.6), (1.0, 19.0, -2.3), "gold"),
    ("belt",           (-4.4, 11.4, -2.4), (4.4, 12.6, 2.4), "gold"),
    ("arm_l",          (-8.0, 12.0, -2.0), (-4.0, 24.0, 2.0), "steel_dark"),
    ("arm_r",          (4.0, 12.0, -2.0), (8.0, 24.0, 2.0), "steel_dark"),
    ("glove_l",        (-8.2, 10.4, -2.2), (-3.8, 12.2, 2.2), "steel"),
    ("glove_r",        (3.8, 10.4, -2.2), (8.2, 12.2, 2.2), "steel"),
    ("leg_l",          (-4.0, 0.0, -2.0), (0.0, 12.0, 2.0), "steel_dark"),
    ("leg_r",          (0.0, 0.0, -2.0), (4.0, 12.0, 2.0), "steel_dark"),
    ("boot_l",         (-4.2, -0.2, -2.4), (0.2, 2.4, 2.4), "wood"),
    ("boot_r",         (-0.2, -0.2, -2.4), (4.2, 2.4, 2.4), "wood"),
    ("blade",          (9.2, 5.0, -0.7), (10.4, 19.0, 0.7), "steel"),
    ("blade_edge",     (9.9, 5.0, -0.9), (10.6, 19.0, 0.9), "steel_dark"),
    ("guard",          (8.0, 18.6, -1.4), (11.6, 20.0, 1.4), "gold"),
    ("grip",           (9.4, 20.0, -0.5), (10.2, 23.0, 0.5), "wood"),
    ("pommel",         (9.2, 23.0, -0.7), (10.4, 24.0, 0.7), "gold"),
    ("shield",         (4.6, 8.0, -5.2), (5.8, 21.0, -4.2), "red"),
    ("shield_rim",     (4.4, 7.6, -5.4), (6.0, 21.4, -5.0), "gold"),
    ("shield_cross_v", (4.7, 10.0, -5.55), (5.7, 19.0, -5.25), "gold"),
    ("shield_cross_h", (4.7, 13.6, -5.55), (5.7, 15.4, -5.25), "gold"),
]

MAGE = [
    ("robe",         (-5.0, 0.0, -4.0), (5.0, 15.0, 4.0), "purple"),
    ("robe_hem",     (-5.3, -0.2, -4.3), (5.3, 2.0, 4.3), "gold"),
    ("robe_band",    (-5.1, 12.0, -4.1), (5.1, 14.0, 4.1), "purple_dark"),
    ("torso",        (-4.0, 15.0, -2.0), (4.0, 25.0, 2.0), "purple_dark"),
    ("belt",         (-4.3, 16.0, -2.3), (4.3, 18.0, 2.3), "gold"),
    ("head",         (-3.5, 25.0, -3.5), (3.5, 32.0, 3.5), "skin"),
    ("beard",        (-3.4, 25.0, -4.0), (3.4, 28.5, -3.3), "white"),
    ("hat_brim",     (-6.0, 32.0, -6.0), (6.0, 33.6, 6.0), "purple"),
    ("hat_cone_a",   (-4.0, 33.6, -4.0), (4.0, 37.0, 4.0), "purple"),
    ("hat_cone_b",   (-2.0, 37.0, -2.0), (2.0, 40.0, 2.0), "purple_dark"),
    ("arm_l",        (-7.0, 15.0, -2.0), (-4.0, 25.0, 2.0), "purple_dark"),
    ("arm_r",        (4.0, 15.0, -2.0), (7.0, 25.0, 2.0), "purple_dark"),
    ("hand_l",       (-7.2, 13.4, -2.2), (-3.8, 15.4, 2.2), "skin"),
    ("hand_r",       (3.8, 13.4, -2.2), (7.2, 15.4, 2.2), "skin"),
    ("staff",        (7.6, 0.0, -0.9), (8.8, 33.0, 0.9), "wood"),
    ("staff_orb",    (7.0, 33.0, -1.5), (9.4, 35.4, 1.5), "gold"),
    ("staff_ring",   (7.3, 31.4, -1.2), (9.1, 33.0, 1.2), "steel"),
]

ARCHER = [
    ("leg_l",       (-3.6, 0.0, -2.0), (-0.4, 12.0, 2.0), "leather"),
    ("leg_r",       (0.4, 0.0, -2.0), (3.6, 12.0, 2.0), "leather"),
    ("boot_l",      (-3.8, -0.2, -2.4), (-0.1, 2.4, 2.4), "green_dark"),
    ("boot_r",      (0.1, -0.2, -2.4), (3.8, 2.4, 2.4), "green_dark"),
    ("tunic",       (-4.2, 12.0, -2.2), (4.2, 24.0, 2.2), "green"),
    ("belt",        (-4.4, 15.0, -2.4), (4.4, 16.6, 2.4), "leather"),
    ("quiver",      (-3.2, 18.0, 2.2), (0.6, 26.0, 4.0), "leather"),
    ("quiver_lip",  (-3.2, 26.0, 2.2), (0.6, 26.8, 4.0), "wood"),
    ("head",        (-3.4, 24.0, -3.4), (3.4, 31.0, 3.4), "skin"),
    ("hood",        (-4.4, 25.4, -4.4), (4.4, 33.0, 4.4), "green_dark"),
    ("hood_shadow", (-3.6, 25.4, -4.7), (3.6, 28.4, -4.3), "void"),
    ("arm_l",       (-7.0, 12.0, -2.0), (-4.2, 24.0, 2.0), "green"),
    ("arm_r",       (4.2, 12.0, -2.0), (7.0, 24.0, 2.0), "green"),
    ("glove_l",     (-7.2, 10.4, -2.2), (-3.9, 12.4, 2.2), "leather"),
    ("glove_r",     (3.9, 10.4, -2.2), (7.2, 12.4, 2.2), "leather"),
    ("bow",         (-8.4, 5.0, -0.6), (-7.6, 23.0, 0.6), "wood"),
    ("bow_tip",     (-8.4, 23.0, -0.6), (-7.6, 25.0, 0.6), "wood"),
    ("bow_string",  (-8.2, 6.0, -0.2), (-7.9, 23.0, 0.2), "white"),
]

CAPTAIN = [
    ("leg_l",      (-4.0, 0.0, -2.0), (0.0, 13.0, 2.0), "steel_dark"),
    ("leg_r",      (0.0, 0.0, -2.0), (4.0, 13.0, 2.0), "steel_dark"),
    ("boot_l",     (-4.2, -0.2, -2.4), (0.2, 2.4, 2.4), "wood"),
    ("boot_r",     (-0.2, -0.2, -2.4), (4.2, 2.4, 2.4), "wood"),
    ("cloak",      (-5.2, 2.0, 1.8), (5.2, 26.0, 3.4), "red"),
    ("torso",      (-4.2, 13.0, -2.2), (4.2, 25.0, 2.2), "blue"),
    ("tabard",     (-4.4, 13.0, -2.6), (4.4, 23.0, -2.2), "red"),
    ("cross_v",    (-0.8, 15.0, -2.9), (0.8, 21.0, -2.5), "gold"),
    ("cross_h",    (-2.6, 17.4, -2.9), (2.6, 19.2, -2.5), "gold"),
    ("belt",       (-4.5, 13.0, -2.5), (4.5, 15.0, 2.5), "gold"),
    ("arm_l",      (-7.4, 13.0, -2.0), (-4.2, 25.0, 2.0), "steel"),
    ("arm_r",      (4.2, 13.0, -2.0), (7.4, 25.0, 2.0), "steel"),
    ("glove_l",    (-7.6, 11.4, -2.2), (-4.0, 13.4, 2.2), "gold"),
    ("glove_r",    (4.0, 11.4, -2.2), (7.6, 13.4, 2.2), "gold"),
    ("head",       (-3.6, 25.0, -3.6), (3.6, 32.0, 3.6), "skin"),
    ("beard",      (-3.4, 25.0, -4.1), (3.4, 29.0, -3.4), "white"),
    ("hair",       (-4.0, 29.6, -4.2), (4.0, 32.2, -3.6), "white"),
    ("crown",      (-4.0, 31.8, -4.0), (4.0, 33.6, 4.0), "gold"),
    ("crown_gem",  (-1.0, 33.6, -1.2), (1.0, 34.8, 1.2), "red"),
]

CAST = {
    "knight": KNIGHT,
    "mage": MAGE,
    "archer": ARCHER,
    "captain": CAPTAIN,
}


# -------------------------------------------------------------------- texture
def build_atlas():
    px = bytearray(ATLAS * ATLAS * 3)
    for i in range(ATLAS * ATLAS):
        px[i * 3:i * 3 + 3] = bytes((120, 130, 146))
    for name, (base, (cx, cy)) in MATS.items():
        rng = 0x2F6E2B1
        for y in range(CELL):
            for x in range(CELL):
                rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
                n = (rng >> 16) % 5 - 2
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


# ------------------------------------------------------------------------ obj
FACES = [
    ((0, 3, 2, 1), (0, -1, 0)),
    ((4, 5, 6, 7), (0, 1, 0)),
    ((0, 1, 5, 4), (0, 0, -1)),
    ((2, 3, 7, 6), (0, 0, 1)),
    ((3, 0, 4, 7), (-1, 0, 0)),
    ((1, 2, 6, 5), (1, 0, 0)),
]


def write_obj(path, boxes, label):
    verts, uvs, norms, tris = [], [], [], []

    def vt_index(cell, corner):
        cx, cy = MATS[cell][1]
        u = (cx + (CELL - 1) * corner[0]) / ATLAS
        v = 1.0 - (cy + (CELL - 1) * corner[1]) / ATLAS
        uvs.append((u, v))
        return len(uvs)

    for name, frm, to, mat in boxes:
        x0, y0, z0 = frm
        x1, y1, z1 = to
        corners = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
                   (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
        base = len(verts)
        for c in corners:
            verts.append((c[0] / 16.0, c[1] / 16.0, c[2] / 16.0))
        for quad, n in FACES:
            norms.append(n)
            ni = len(norms)
            uv_corners = [(0, 1), (1, 1), (1, 0), (0, 0)]
            qi = [vt_index(mat, uv_corners[k]) for k in range(4)]
            a, b, c_, d = [base + i + 1 for i in quad]
            tris.append((a, qi[0], ni, b, qi[1], ni, c_, qi[2], ni))
            tris.append((a, qi[0], ni, c_, qi[2], ni, d, qi[3], ni))

    with open(path, "w", encoding="ascii") as fh:
        fh.write("# vidcrit %s - generated from code, do not edit by hand\n" % label)
        fh.write("o %s\n" % label)
        for x, y, z in verts:
            fh.write("v %.5f %.5f %.5f\n" % (x, y, z))
        for u, v in uvs:
            fh.write("vt %.5f %.5f\n" % (u, v))
        for x, y, z in norms:
            fh.write("vn %.5f %.5f %.5f\n" % (x, y, z))
        for t in tris:
            fh.write("f %d/%d/%d %d/%d/%d %d/%d/%d\n" % t)
    return len(verts), len(tris)


# -------------------------------------------------------------------- bbmodel
def write_bbmodel(path, boxes, label):
    elements, outliner = [], []
    for name, frm, to, mat in boxes:
        cx, cy = MATS[mat][1]
        faces = {f: {"uv": [cx, cy, CELL, CELL], "texture": 0}
                 for f in ("north", "east", "south", "west", "up", "down")}
        elements.append({"name": name, "from": list(frm), "to": list(to),
                         "origin": [0, 0, 0], "uuid": str(uuid.uuid4()),
                         "faces": faces, "type": "cube"})
        outliner.append(elements[-1]["uuid"])
    model = {
        "meta": {"format_version": "4.5", "model_format": "java_block",
                 "box_uv": False},
        "name": label,
        "geometry_name": label,
        "resolution": {"width": ATLAS, "height": ATLAS},
        "elements": elements,
        "outliner": [{"name": label, "origin": [0, 0, 0],
                      "uuid": str(uuid.uuid4()), "children": outliner}],
        "textures": ["cast.png"],
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(model, fh, indent=1)


# ---------------------------------------------------------------------- check
def measure(boxes):
    xs = [c for _, f, t, _ in boxes for c in (f[0], t[0])]
    ys = [c for _, f, t, _ in boxes for c in (f[1], t[1])]
    zs = [c for _, f, t, _ in boxes for c in (f[2], t[2])]
    return (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), min(ys))


def check(name, boxes):
    bad = []
    seen = set()
    for bname, frm, to, mat in boxes:
        if bname in seen:
            bad.append("%s: duplicate box %s" % (name, bname))
        seen.add(bname)
        if any(b <= a for a, b in zip(frm, to)):
            bad.append("%s.%s: empty volume" % (name, bname))
        if mat not in MATS:
            bad.append("%s.%s: unknown material %s" % (name, bname, mat))
        if min(frm[1], to[1]) < -2:
            bad.append("%s.%s: below ground" % (name, bname))
    if bad:
        for b in bad:
            print("  FAIL:", b)
        raise SystemExit(1)
    w, h, d, feet = measure(boxes)
    return w / 16.0, h / 16.0, d / 16.0, feet / 16.0


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "luanti/skit"
    os.makedirs(os.path.join(out, "models"), exist_ok=True)
    os.makedirs(os.path.join(out, "textures"), exist_ok=True)

    print("[cast] checking %d characters" % len(CAST))
    dims = {}
    for name, boxes in CAST.items():
        w, h, d, feet = check(name, boxes)
        dims[name] = h
        print("  %-8s %2d boxes  %.2f x %.2f x %.2f blocks  feet y=%.2f"
              % (name, len(boxes), w, h, d, feet))

    print("[cast] atlas")
    write_png(os.path.join(out, "textures", "cast.png"), ATLAS, ATLAS, build_atlas())

    print("[cast] meshes")
    for name, boxes in CAST.items():
        nv, nt = write_obj(os.path.join(out, "models", name + ".obj"), boxes, name)
        print("  %-8s %4d verts %4d tris  %7d bytes"
              % (name, nv, nt,
                 os.path.getsize(os.path.join(out, "models", name + ".obj"))))

    print("[cast] blockbench")
    write_bbmodel(os.path.join(out, "cast.bbmodel"), KNIGHT, "knight")

    # the engine reads this: mesh file + the model's real height in blocks.
    # Luanti normalises a mesh into a unit box, so visual_size must equal the
    # authored height for the character to come out life size.
    lines = ["-- generated by tools/mkcast.py - do not edit", "return {"]
    for name in sorted(CAST):
        lines.append('    {id = "%s", mesh = "%s.obj", height = %.3f},'
                     % (name, name, dims[name]))
    lines.append("}")
    with open(os.path.join(out, "cast.lua"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("[cast] cast.lua written")


if __name__ == "__main__":
    main()
