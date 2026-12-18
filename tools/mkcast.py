#!/usr/bin/env python3
"""The cast, generated from code as a rig of exact-size boxes.

    python3 tools/mkcast.py luanti/skit

Why boxes and not a mesh: Luanti scales OBJ meshes in ways that made the
characters come out ~1/16 of their authored size.  A "cube" visual is exactly
1 node, scaled by visual_size, so every limb here is a guaranteed size in
blocks - no magic factors.

Output
  cast.lua        the authoritative model: joints (pivots) + boxes + material
  cast.png        64x64 pixel-art atlas, 4x4 cells of 16 px
  models/*.obj    archive copy of each character as one mesh
  cast.bbmodel    Blockbench file of the knight

Coordinates: Blockbench pixels (16 px = 1 block), y up, feet at y = 0,
every character authored facing -Z.  A box is (name, joint, from, to, material).
"""
import json
import os
import struct
import sys
import uuid
import zlib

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

# pivot of every joint, in pixels, in character space (feet at 0)
JOINTS = {
    "body":  (0, 16, 0),
    "head":  (0, 24, 0),
    "arm_l": (-4, 24, 0),
    "arm_r": (4, 24, 0),
    "leg_l": (-2, 12, 0),
    "leg_r": (2, 12, 0),
}

KNIGHT = [
    ("head", "head", (-4, 24, -4), (4, 31, 4), "skin"),
    ("helm", "head", (-5, 25, -5), (5, 32, 5), "steel"),
    ("helm_top", "head", (-5.4, 31.6, -5.4), (5.4, 33, 5.4), "steel_dark"),
    ("visor", "head", (-3.6, 27.2, -5.6), (3.6, 28.6, -4.8), "void"),
    ("crest", "head", (-1, 32.6, -1), (1, 35, 4), "red"),
    ("torso", "body", (-4, 12, -2), (4, 24, 2), "steel"),
    ("tabard", "body", (-4.3, 12, -2.4), (4.3, 21, -2), "red"),
    ("tabard_cross", "body", (-1, 13, -2.6), (1, 19, -2.3), "gold"),
    ("belt", "body", (-4.4, 11.4, -2.4), (4.4, 12.6, 2.4), "gold"),
    ("arm_l", "arm_l", (-8, 12, -2), (-4, 24, 2), "steel_dark"),
    ("glove_l", "arm_l", (-8.2, 10.4, -2.2), (-3.8, 12.2, 2.2), "steel"),
    ("arm_r", "arm_r", (4, 12, -2), (8, 24, 2), "steel_dark"),
    ("glove_r", "arm_r", (3.8, 10.4, -2.2), (8.2, 12.2, 2.2), "steel"),
    ("blade", "arm_r", (9.2, 5, -0.7), (10.4, 19, 0.7), "steel"),
    ("blade_edge", "arm_r", (9.9, 5, -0.9), (10.6, 19, 0.9), "steel_dark"),
    ("guard", "arm_r", (8, 18.6, -1.4), (11.6, 20, 1.4), "gold"),
    ("grip", "arm_r", (9.4, 20, -0.5), (10.2, 23, 0.5), "wood"),
    ("pommel", "arm_r", (9.2, 23, -0.7), (10.4, 24, 0.7), "gold"),
    ("leg_l", "leg_l", (-4, 0, -2), (0, 12, 2), "steel_dark"),
    ("boot_l", "leg_l", (-4.2, -0.2, -2.4), (0.2, 2.4, 2.4), "wood"),
    ("leg_r", "leg_r", (0, 0, -2), (4, 12, 2), "steel_dark"),
    ("boot_r", "leg_r", (-0.2, -0.2, -2.4), (4.2, 2.4, 2.4), "wood"),
    ("shield", "body", (4.6, 8, -5.2), (5.8, 21, -4.2), "red"),
    ("shield_rim", "body", (4.4, 7.6, -5.4), (6, 21.4, -5), "gold"),
    ("shield_cross_v", "body", (4.7, 10, -5.55), (5.7, 19, -5.25), "gold"),
    ("shield_cross_h", "body", (4.7, 13.6, -5.55), (5.7, 15.4, -5.25), "gold"),
]

MAGE = [
    ("robe", "body", (-5, 0, -4), (5, 15, 4), "purple"),
    ("robe_hem", "body", (-5.3, -0.2, -4.3), (5.3, 2, 4.3), "gold"),
    ("robe_band", "body", (-5.1, 12, -4.1), (5.1, 14, 4.1), "purple_dark"),
    ("torso", "body", (-4, 15, -2), (4, 25, 2), "purple_dark"),
    ("belt", "body", (-4.3, 16, -2.3), (4.3, 18, 2.3), "gold"),
    ("head", "head", (-3.5, 25, -3.5), (3.5, 32, 3.5), "skin"),
    ("beard", "head", (-3.4, 25, -4), (3.4, 28.5, -3.3), "white"),
    ("hat_brim", "head", (-6, 32, -6), (6, 33.6, 6), "purple"),
    ("hat_cone_a", "head", (-4, 33.6, -4), (4, 37, 4), "purple"),
    ("hat_cone_b", "head", (-2, 37, -2), (2, 40, 2), "purple_dark"),
    ("arm_l", "arm_l", (-7, 15, -2), (-4, 25, 2), "purple_dark"),
    ("hand_l", "arm_l", (-7.2, 13.4, -2.2), (-3.8, 15.4, 2.2), "skin"),
    ("arm_r", "arm_r", (4, 15, -2), (7, 25, 2), "purple_dark"),
    ("hand_r", "arm_r", (3.8, 13.4, -2.2), (7.2, 15.4, 2.2), "skin"),
    ("staff", "arm_r", (7.6, 0, -0.9), (8.8, 33, 0.9), "wood"),
    ("staff_orb", "arm_r", (7, 33, -1.5), (9.4, 35.4, 1.5), "gold"),
    ("staff_ring", "arm_r", (7.3, 31.4, -1.2), (9.1, 33, 1.2), "steel"),
]

ARCHER = [
    ("leg_l", "leg_l", (-3.6, 0, -2), (-0.4, 12, 2), "leather"),
    ("boot_l", "leg_l", (-3.8, -0.2, -2.4), (-0.1, 2.4, 2.4), "green_dark"),
    ("leg_r", "leg_r", (0.4, 0, -2), (3.6, 12, 2), "leather"),
    ("boot_r", "leg_r", (0.1, -0.2, -2.4), (3.8, 2.4, 2.4), "green_dark"),
    ("tunic", "body", (-4.2, 12, -2.2), (4.2, 24, 2.2), "green"),
    ("belt", "body", (-4.4, 15, -2.4), (4.4, 16.6, 2.4), "leather"),
    ("quiver", "body", (-3.2, 18, 2.2), (0.6, 26, 4), "leather"),
    ("quiver_lip", "body", (-3.2, 26, 2.2), (0.6, 26.8, 4), "wood"),
    ("head", "head", (-3.4, 24, -3.4), (3.4, 31, 3.4), "skin"),
    ("hood", "head", (-4.4, 25.4, -4.4), (4.4, 33, 4.4), "green_dark"),
    ("hood_shadow", "head", (-3.6, 25.4, -4.7), (3.6, 28.4, -4.3), "void"),
    ("arm_l", "arm_l", (-7, 12, -2), (-4.2, 24, 2), "green"),
    ("glove_l", "arm_l", (-7.2, 10.4, -2.2), (-3.9, 12.4, 2.2), "leather"),
    ("arm_r", "arm_r", (4.2, 12, -2), (7, 24, 2), "green"),
    ("glove_r", "arm_r", (3.9, 10.4, -2.2), (7.2, 12.4, 2.2), "leather"),
    ("bow", "arm_l", (-8.4, 5, -0.6), (-7.6, 23, 0.6), "wood"),
    ("bow_tip", "arm_l", (-8.4, 23, -0.6), (-7.6, 25, 0.6), "wood"),
    ("bow_string", "arm_l", (-8.2, 6, -0.2), (-7.9, 23, 0.2), "white"),
]

CAPTAIN = [
    ("leg_l", "leg_l", (-4, 0, -2), (0, 13, 2), "steel_dark"),
    ("boot_l", "leg_l", (-4.2, -0.2, -2.4), (0.2, 2.4, 2.4), "wood"),
    ("leg_r", "leg_r", (0, 0, -2), (4, 13, 2), "steel_dark"),
    ("boot_r", "leg_r", (-0.2, -0.2, -2.4), (4.2, 2.4, 2.4), "wood"),
    ("cloak", "body", (-5.2, 2, 1.8), (5.2, 26, 3.4), "red"),
    ("torso", "body", (-4.2, 13, -2.2), (4.2, 25, 2.2), "blue"),
    ("tabard", "body", (-4.4, 13, -2.6), (4.4, 23, -2.2), "red"),
    ("cross_v", "body", (-0.8, 15, -2.9), (0.8, 21, -2.5), "gold"),
    ("cross_h", "body", (-2.6, 17.4, -2.9), (2.6, 19.2, -2.5), "gold"),
    ("belt", "body", (-4.5, 13, -2.5), (4.5, 15, 2.5), "gold"),
    ("arm_l", "arm_l", (-7.4, 13, -2), (-4.2, 25, 2), "steel"),
    ("glove_l", "arm_l", (-7.6, 11.4, -2.2), (-4, 13.4, 2.2), "gold"),
    ("arm_r", "arm_r", (4.2, 13, -2), (7.4, 25, 2), "steel"),
    ("glove_r", "arm_r", (4, 11.4, -2.2), (7.6, 13.4, 2.2), "gold"),
    ("head", "head", (-3.6, 25, -3.6), (3.6, 32, 3.6), "skin"),
    ("beard", "head", (-3.4, 25, -4.1), (3.4, 29, -3.4), "white"),
    ("hair", "head", (-4, 29.6, -4.2), (4, 32.2, -3.6), "white"),
    ("crown", "head", (-4, 31.8, -4), (4, 33.6, 4), "gold"),
    ("crown_gem", "head", (-1, 33.6, -1.2), (1, 34.8, 1.2), "red"),
]

CAST = {"knight": KNIGHT, "mage": MAGE, "archer": ARCHER, "captain": CAPTAIN}


# ---------------------------------------------------------------- texture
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


def build_cell(base, salt):
    """one 16x16 tile: pixel-art noise plus edge shading"""
    px = bytearray(CELL * CELL * 3)
    rng = 0x2F6E2B1 ^ salt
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
            o = (y * CELL + x) * 3
            px[o:o + 3] = bytes(col)
    return px


def write_png(path, width, height, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + bytes(rgb[y * width * 3:(y + 1) * width * 3])
                   for y in range(height))
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n"
                 + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(raw, 9))
                 + chunk(b"IEND", b""))


# -------------------------------------------------------------------- obj
FACES = [((0, 3, 2, 1), (0, -1, 0)), ((4, 5, 6, 7), (0, 1, 0)),
         ((0, 1, 5, 4), (0, 0, -1)), ((2, 3, 7, 6), (0, 0, 1)),
         ((3, 0, 4, 7), (-1, 0, 0)), ((1, 2, 6, 5), (1, 0, 0))]


def write_obj(path, boxes, label):
    verts, uvs, norms, tris = [], [], [], []

    def vt(cell, corner):
        cx, cy = MATS[cell][1]
        uvs.append(((cx + (CELL - 1) * corner[0]) / ATLAS,
                    1.0 - (cy + (CELL - 1) * corner[1]) / ATLAS))
        return len(uvs)

    for name, joint, frm, to, mat in boxes:
        corners = [(frm[0], frm[1], frm[2]), (to[0], frm[1], frm[2]),
                   (to[0], frm[1], to[2]), (frm[0], frm[1], to[2]),
                   (frm[0], to[1], frm[2]), (to[0], to[1], frm[2]),
                   (to[0], to[1], to[2]), (frm[0], to[1], to[2])]
        base = len(verts)
        for c in corners:
            verts.append((c[0] / 16.0, c[1] / 16.0, c[2] / 16.0))
        for quad, n in FACES:
            norms.append(n)
            ni = len(norms)
            qi = [vt(mat, k) for k in [(0, 1), (1, 1), (1, 0), (0, 0)]]
            a, b, c_, d = [base + i + 1 for i in quad]
            tris.append((a, qi[0], ni, b, qi[1], ni, c_, qi[2], ni))
            tris.append((a, qi[0], ni, c_, qi[2], ni, d, qi[3], ni))
    with open(path, "w", encoding="ascii") as fh:
        fh.write("# %s - generated from code\n" % label)
        fh.write("o %s\n" % label)
        for x, y, z in verts:
            fh.write("v %.5f %.5f %.5f\n" % (x, y, z))
        for u, v in uvs:
            fh.write("vt %.5f %.5f\n" % (u, v))
        for x, y, z in norms:
            fh.write("vn %.5f %.5f %.5f\n" % (x, y, z))
        for t in tris:
            fh.write("f %d/%d/%d %d/%d/%d %d/%d/%d\n" % t)


def write_bbmodel(path, boxes, label):
    elements = []
    for name, joint, frm, to, mat in boxes:
        cx, cy = MATS[mat][1]
        elements.append({
            "name": name, "from": list(frm), "to": list(to),
            "origin": list(JOINTS[joint]), "uuid": str(uuid.uuid4()),
            "faces": {f: {"uv": [cx, cy, CELL, CELL], "texture": 0}
                      for f in ("north", "east", "south", "west", "up", "down")},
            "type": "cube"})
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"meta": {"format_version": "4.5", "model_format": "java_block",
                            "box_uv": False},
                   "name": label, "geometry_name": label,
                   "resolution": {"width": ATLAS, "height": ATLAS},
                   "elements": elements,
                   "outliner": [e["uuid"] for e in elements],
                   "textures": ["cast.png"]}, fh, indent=1)


# -------------------------------------------------------------------- lua
def lua_cast():
    lines = ["-- generated by tools/mkcast.py - the cast of the film",
             "-- sizes are exact blocks: 1 unit = 1/16 block (Blockbench pixels)",
             "return {"]
    for cid in ("knight", "mage", "archer", "captain"):
        boxes = CAST[cid]
        top = max(b[3][1] for b in boxes) / 16.0
        bottom = min(b[2][1] for b in boxes) / 16.0
        lines.append('  {id = "%s", height = %.3f, foot = %.3f, joints = {' % (cid, top, bottom))
        for j, (px, py, pz) in JOINTS.items():
            lines.append("    %s = {%.4f, %.4f, %.4f}," % (j, px / 16.0, py / 16.0, pz / 16.0))
        lines.append("  }, parts = {")
        for name, joint, frm, to, mat in boxes:
            lines.append('    {j = "%s", m = "%s", a = {%.4f, %.4f, %.4f}, b = {%.4f, %.4f, %.4f}},'
                         % (joint, mat, frm[0] / 16.0, frm[1] / 16.0, frm[2] / 16.0,
                            to[0] / 16.0, to[1] / 16.0, to[2] / 16.0))
        lines.append("  }},")
    lines.append("}")
    return "\n".join(lines) + "\n"


def check():
    bad = []
    for cid, boxes in CAST.items():
        seen = set()
        for name, joint, frm, to, mat in boxes:
            if name in seen:
                bad.append("%s: duplicate %s" % (cid, name))
            seen.add(name)
            if joint not in JOINTS:
                bad.append("%s.%s: unknown joint %s" % (cid, name, joint))
            if mat not in MATS:
                bad.append("%s.%s: unknown material %s" % (cid, name, mat))
            if any(b <= a for a, b in zip(frm, to)):
                bad.append("%s.%s: empty box" % (cid, name))
        if not any(b[1] == "head" for b in boxes):
            bad.append("%s: no head" % cid)
    if bad:
        for b in bad:
            print("  FAIL:", b)
        raise SystemExit(1)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "luanti/skit"
    os.makedirs(os.path.join(out, "models"), exist_ok=True)
    os.makedirs(os.path.join(out, "textures"), exist_ok=True)
    check()

    print("[cast] %d characters, %d boxes total"
          % (len(CAST), sum(len(b) for b in CAST.values())))
    for cid, boxes in CAST.items():
        xs = [c for b in boxes for c in (b[2][0], b[3][0])]
        ys = [c for b in boxes for c in (b[2][1], b[3][1])]
        zs = [c for b in boxes for c in (b[2][2], b[3][2])]
        print("  %-8s %2d boxes  %.2f x %.2f x %.2f blocks  feet %.2f"
              % (cid, len(boxes), (max(xs) - min(xs)) / 16, (max(ys) - min(ys)) / 16,
                 (max(zs) - min(zs)) / 16, min(ys) / 16))

    write_png(os.path.join(out, "textures", "cast.png"), ATLAS, ATLAS, build_atlas())
    for i, (name, (base, _)) in enumerate(sorted(MATS.items())):
        write_png(os.path.join(out, "textures", name + ".png"), CELL, CELL,
                  build_cell(base, i * 7919))
    for cid, boxes in CAST.items():
        write_obj(os.path.join(out, "models", cid + ".obj"), boxes, cid)
    write_bbmodel(os.path.join(out, "cast.bbmodel"), KNIGHT, "knight")
    with open(os.path.join(out, "cast.lua"), "w", encoding="utf-8") as fh:
        fh.write(lua_cast())
    print("[cast] wrote cast.lua, cast.png, models/, cast.bbmodel")


if __name__ == "__main__":
    main()
