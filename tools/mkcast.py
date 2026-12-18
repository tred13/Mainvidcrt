#!/usr/bin/env python3
"""The cast, generated from code as a Minecraft-proportioned box rig.

    python3 tools/mkcast.py luanti/skit

Proportions follow the vanilla player model exactly (Minecraft Wiki, Skin):
    head 8x8x8, body 8x12x4, arms 4x12x4, legs 4x12x4, 32 px tall = 2 blocks,
    and the overlay layer (helmet, hood, crown) is one pixel larger than the
    head it covers - that is how the game draws hats and armour.

Every character is a list of boxes.  Each box becomes one "cube" entity in the
engine, so sizes are exact blocks and never scaled by the engine.

Output
  cast.lua        joints (pivots) + boxes (+ material and optional face material)
  textures/*.png  16x16 flat tiles, plus a 16x16 face for every head
  models/*.obj    archive copy (Blockbench / other engines)
  cast.bbmodel    Blockbench file of the knight

A box is (name, joint, from, to, material, front_material or None).
Coordinates in Blockbench pixels (16 px = 1 block), y up, feet at 0,
every character authored facing -Z.
"""
import json
import os
import struct
import sys
import uuid
import zlib

# --------------------------------------------------------------- materials
MATS = {
    "steel":       (150, 160, 176),
    "steel_dark":  (92, 102, 118),
    "gold":        (224, 178, 58),
    "red":         (176, 52, 47),
    "red_dark":    (122, 32, 30),
    "skin":        (222, 178, 140),
    "wood":        (110, 80, 50),
    "void":        (28, 30, 36),
    "purple":      (104, 68, 158),
    "purple_dark": (70, 44, 116),
    "green":       (74, 124, 66),
    "green_dark":  (46, 84, 44),
    "leather":     (132, 92, 56),
    "blue":        (58, 84, 156),
    "white":       (226, 226, 228),
    "grey":        (120, 120, 128),
}
FACES = {"face_knight", "face_mage", "face_archer", "face_captain"}
CELL = 16

# vanilla player rig: pivots in pixels above the feet
JOINTS = {
    "body":  (0, 16, 0),
    "head":  (0, 24, 0),
    "arm_l": (-4, 24, 0),
    "arm_r": (4, 24, 0),
    "leg_l": (-2, 12, 0),
    "leg_r": (2, 12, 0),
}

# ---------------------------------------------------------------- the cast
KNIGHT = [
    # head: helmet shell, one pixel proud of the head, visor on the front face
    ("head",     "head",  (-4, 24, -4), (4, 32, 4), "skin", None),
    ("helm",     "head",  (-5, 23, -5), (5, 32.8, 5), "steel", "face_knight"),
    ("helm_top", "head",  (-3.5, 32.8, -3.5), (3.5, 33.8, 3.5), "steel_dark", None),
    ("crest",    "head",  (-0.6, 33.8, -1), (0.6, 35.4, 3.6), "red", None),
    # body
    ("torso",    "body",  (-4, 12, -2), (4, 24, 2), "steel", None),
    ("tabard",   "body",  (-4.4, 12, -2.6), (4.4, 21, -2), "red", None),
    ("cross_v",  "body",  (-1, 13, -2.8), (1, 19, -2.5), "gold", None),
    ("cross_h",  "body",  (-2.6, 15, -2.8), (2.6, 16.8, -2.5), "gold", None),
    ("belt",     "body",  (-4.5, 11.4, -2.5), (4.5, 12.8, 2.5), "gold", None),
    # arms
    ("arm_l",    "arm_l", (-8, 12, -2), (-4, 24, 2), "steel_dark", None),
    ("glove_l",  "arm_l", (-8.2, 10.2, -2.2), (-3.8, 12.2, 2.2), "steel", None),
    ("arm_r",    "arm_r", (4, 12, -2), (8, 24, 2), "steel_dark", None),
    ("glove_r",  "arm_r", (3.8, 10.2, -2.2), (8.2, 12.2, 2.2), "steel", None),
    # sword held upright in the right hand
    ("grip",     "arm_r", (5.3, 11, -0.6), (6.3, 15, 0.6), "wood", None),
    ("guard",    "arm_r", (4.6, 15, -1.4), (7, 16.2, 1.4), "gold", None),
    ("blade",    "arm_r", (5.4, 16.2, -0.6), (6.2, 27, 0.6), "steel", None),
    ("blade_tip","arm_r", (5.4, 27, -0.5), (6.2, 28.4, 0.5), "steel_dark", None),
    ("pommel",   "arm_r", (5.3, 10, -0.6), (6.3, 11, 0.6), "gold", None),
    # legs
    ("leg_l",    "leg_l", (-4, 0, -2), (0, 12, 2), "steel_dark", None),
    ("boot_l",   "leg_l", (-4.2, -0.2, -2.4), (0.2, 2.4, 2.4), "wood", None),
    ("leg_r",    "leg_r", (0, 0, -2), (4, 12, 2), "steel_dark", None),
    ("boot_r",   "leg_r", (-0.2, -0.2, -2.4), (4.2, 2.4, 2.4), "wood", None),
    # kite shield strapped outside the left arm
    ("shield",   "arm_l", (-9, 9, -3.2), (-8.4, 22, 1.2), "red", None),
    ("shield_rim", "arm_l", (-9.1, 8.6, -3.4), (-8.3, 22.4, 1.4), "gold", None),
]

MAGE = [
    ("robe",     "body",  (-5, 0, -4), (5, 13, 4), "purple", None),
    ("robe_hem", "body",  (-5.3, -0.2, -4.3), (5.3, 2, 4.3), "gold", None),
    ("torso",    "body",  (-4, 12, -2), (4, 24, 2), "purple_dark", None),
    ("belt",     "body",  (-4.3, 15, -2.3), (4.3, 17, 2.3), "gold", None),
    ("staff",    "body",  (4.8, 0, -0.5), (5.6, 26, 0.3), "wood", None),
    ("orb",      "body",  (4.4, 26, -0.9), (6, 28.4, 0.7), "gold", None),
    ("head",     "head",  (-4, 24, -4), (4, 32, 4), "skin", "face_mage"),
    ("beard",    "head",  (-3.6, 24.4, -4.6), (3.6, 27, -3.9), "white", None),
    ("hat_brim", "head",  (-6, 31.4, -6), (6, 32.8, 6), "purple", None),
    ("hat_cone", "head",  (-3.2, 32.8, -3.2), (3.2, 37.4, 3.2), "purple_dark", None),
    ("hat_tip",  "head",  (-1.6, 37.4, -1.6), (1.6, 39.6, 1.6), "purple", None),
    ("arm_l",    "arm_l", (-8, 12, -2), (-4, 24, 2), "purple_dark", None),
    ("hand_l",   "arm_l", (-8.2, 10.2, -2.2), (-3.8, 12.2, 2.2), "skin", None),
    ("arm_r",    "arm_r", (4, 12, -2), (8, 24, 2), "purple_dark", None),
    ("hand_r",   "arm_r", (3.8, 10.2, -2.2), (8.2, 12.2, 2.2), "skin", None),
]

ARCHER = [
    ("leg_l",    "leg_l", (-4, 0, -2), (0, 12, 2), "leather", None),
    ("boot_l",   "leg_l", (-4.2, -0.2, -2.4), (0.2, 2.4, 2.4), "green_dark", None),
    ("leg_r",    "leg_r", (0, 0, -2), (4, 12, 2), "leather", None),
    ("boot_r",   "leg_r", (-0.2, -0.2, -2.4), (4.2, 2.4, 2.4), "green_dark", None),
    ("tunic",    "body",  (-4, 12, -2), (4, 24, 2), "green", None),
    ("belt",     "body",  (-4.3, 15, -2.3), (4.3, 16.6, 2.3), "leather", None),
    ("quiver",   "body",  (-2.4, 17, 2), (0.4, 25, 3.8), "leather", None),
    ("quiver_lip", "body", (-2.4, 25, 2), (0.4, 25.8, 3.8), "wood", None),
    ("head",     "head",  (-4, 24, -4), (4, 32, 4), "skin", "face_archer"),
    ("hood",     "head",  (-5, 23, -5), (5, 33, 5), "green_dark", "face_archer"),
    ("arm_l",    "arm_l", (-8, 12, -2), (-4, 24, 2), "green", None),
    ("glove_l",  "arm_l", (-8.2, 10.2, -2.2), (-3.8, 12.2, 2.2), "leather", None),
    ("arm_r",    "arm_r", (4, 12, -2), (8, 24, 2), "green", None),
    ("glove_r",  "arm_r", (3.8, 10.2, -2.2), (8.2, 12.2, 2.2), "leather", None),
    ("bow",      "arm_l", (-9.2, 4, -0.8), (-8.6, 22, 0.8), "wood", None),
    ("bow_tip",  "arm_l", (-9.2, 22, -0.8), (-8.6, 23.6, 0.8), "wood", None),
    ("bow_str",  "arm_l", (-9, 5, -0.3), (-8.8, 22, 0.3), "white", None),
]

CAPTAIN = [
    ("leg_l",    "leg_l", (-4, 0, -2), (0, 13, 2), "steel_dark", None),
    ("boot_l",   "leg_l", (-4.2, -0.2, -2.4), (0.2, 2.4, 2.4), "wood", None),
    ("leg_r",    "leg_r", (0, 0, -2), (4, 13, 2), "steel_dark", None),
    ("boot_r",   "leg_r", (-0.2, -0.2, -2.4), (4.2, 2.4, 2.4), "wood", None),
    ("cloak",    "body",  (-5, 3, 2), (5, 25, 2.6), "red", None),
    ("torso",    "body",  (-4, 12, -2), (4, 24, 2), "blue", None),
    ("tabard",   "body",  (-4.4, 12, -2.6), (4.4, 22, -2), "red", None),
    ("cross_v",  "body",  (-1, 13, -2.8), (1, 19, -2.5), "gold", None),
    ("cross_h",  "body",  (-2.6, 15, -2.8), (2.6, 16.8, -2.5), "gold", None),
    ("belt",     "body",  (-4.5, 12, -2.5), (4.5, 13.6, 2.5), "gold", None),
    ("head",     "head",  (-4, 24, -4), (4, 32, 4), "skin", "face_captain"),
    ("beard",    "head",  (-3.6, 24.2, -4.5), (3.6, 27.4, -3.9), "white", None),
    ("hair",     "head",  (-4.2, 30, -4.5), (4.2, 32, -3.9), "white", None),
    ("crown",    "head",  (-4.6, 31.6, -4.6), (4.6, 33.4, 4.6), "gold", None),
    ("crown_gem", "head", (-1, 33.4, -1.2), (1, 34.6, 1.2), "red", None),
    ("arm_l",    "arm_l", (-8, 12, -2), (-4, 24, 2), "steel", None),
    ("glove_l",  "arm_l", (-8.2, 10.2, -2.2), (-3.8, 12.2, 2.2), "gold", None),
    ("arm_r",    "arm_r", (4, 12, -2), (8, 24, 2), "steel", None),
    ("glove_r",  "arm_r", (3.8, 10.2, -2.2), (8.2, 12.2, 2.2), "gold", None),
]

CAST = {"knight": KNIGHT, "mage": MAGE, "archer": ARCHER, "captain": CAPTAIN}


# ------------------------------------------------------------------ texture
def tile(px, base, salt, x0, y0, w, h):
    rng = 0x2F6E2B1 ^ salt
    for y in range(h):
        for x in range(w):
            rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
            n = (rng >> 16) % 5 - 2
            shade = 22 if y == 0 else (-26 if y == h - 1 else 0)
            if x in (0, w - 1):
                shade -= 12
            col = tuple(max(0, min(255, c + shade + n)) for c in base)
            o = ((y0 + y) * CELL + x0 + x) * 3
            px[o:o + 3] = bytes(col)


def build_flat(base, salt):
    px = bytearray(CELL * CELL * 3)
    tile(px, base, salt, 0, 0, CELL, CELL)
    return px


def build_face(kind):
    """a vanilla-style 8x8 face drawn into a 16x16 tile"""
    px = bytearray(CELL * CELL * 3)

    def put(x, y, col):
        o = (y * CELL + x) * 3
        px[o:o + 3] = bytes(col)

    if kind == "face_knight":
        tile(px, (52, 58, 70), 991, 0, 0, CELL, CELL)
        for y in range(5, 11):
            for x in range(2, 14):
                put(x, y, (18, 18, 22))
        for x in range(4, 12):
            put(x, 7, (255, 214, 120))
            put(x, 8, (255, 240, 180))
        for x in range(6, 10):
            for y in range(11, 14):
                put(x, y, (30, 32, 38))
        return px

    skin = (222, 178, 140)
    tile(px, skin, 733, 0, 0, CELL, CELL)
    eye = (38, 40, 52)
    for x in (4, 5, 10, 11):
        for y in (6, 7):
            put(x, y, eye)
    for x in range(6, 10):
        put(x, 11, (150, 96, 74))
    if kind in ("face_mage", "face_captain"):
        for y in range(10, 16):
            for x in range(2, 14):
                put(x, y, (226, 226, 228))
        for x in range(6, 10):
            put(x, 10, (200, 200, 205))
    if kind == "face_archer":
        for y in range(4, 9):
            for x in range(2, 14):
                put(x, y, (24, 34, 24))
        for x in (4, 5, 10, 11):
            for y in (6, 7):
                put(x, y, (188, 226, 160))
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
OBJ_FACES = [((0, 3, 2, 1), (0, -1, 0)), ((4, 5, 6, 7), (0, 1, 0)),
             ((0, 1, 5, 4), (0, 0, -1)), ((2, 3, 7, 6), (0, 0, 1)),
             ((3, 0, 4, 7), (-1, 0, 0)), ((1, 2, 6, 5), (1, 0, 0))]


def write_obj(path, boxes, label):
    verts, uvs, norms, tris = [], [], [], []
    rows = []
    for i, (name, joint, frm, to, mat, fm) in enumerate(boxes):
        rows.append((frm, to, mat, fm, i))
    for frm, to, mat, fm, i in rows:
        corners = [(frm[0], frm[1], frm[2]), (to[0], frm[1], frm[2]),
                   (to[0], frm[1], to[2]), (frm[0], frm[1], to[2]),
                   (frm[0], to[1], frm[2]), (to[0], to[1], frm[2]),
                   (to[0], to[1], to[2]), (frm[0], to[1], to[2])]
        base = len(verts)
        for c in corners:
            verts.append((c[0] / 16.0, c[1] / 16.0, c[2] / 16.0))
        for quad, n in OBJ_FACES:
            norms.append(n)
            ni = len(norms)
            uvs.extend([(0.0, 0.0)] * 4)
            qi = [len(uvs) - 3, len(uvs) - 2, len(uvs) - 1, len(uvs)]
            a, b, c_, d = [base + k + 1 for k in quad]
            tris.append((a, qi[0], ni, b, qi[1], ni, c_, qi[2], ni))
            tris.append((a, qi[0], ni, c_, qi[2], ni, d, qi[3], ni))
    with open(path, "w", encoding="ascii") as fh:
        fh.write("# %s - generated from code\n o %s\n" % (label, label))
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
    for name, joint, frm, to, mat, fm in boxes:
        elements.append({
            "name": name, "from": list(frm), "to": list(to),
            "origin": list(JOINTS[joint]), "uuid": str(uuid.uuid4()),
            "faces": {f: {"uv": [0, 0, 16, 16], "texture": 0}
                      for f in ("north", "east", "south", "west", "up", "down")},
            "type": "cube"})
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"meta": {"format_version": "4.5", "model_format": "java_block",
                            "box_uv": False},
                   "name": label, "geometry_name": label,
                   "resolution": {"width": 16, "height": 16},
                   "elements": elements,
                   "outliner": [e["uuid"] for e in elements],
                   "textures": ["cast.png"]}, fh, indent=1)


# --------------------------------------------------------------------- lua
def lua_cast():
    out = ["-- generated by tools/mkcast.py - the cast of the film",
           "-- vanilla player proportions: 16 px = 1 block, feet at y = 0, facing -Z",
           "return {"]
    for cid in ("knight", "mage", "archer", "captain"):
        boxes = CAST[cid]
        top = max(b[3][1] for b in boxes) / 16.0
        out.append('  {id = "%s", height = %.3f, joints = {' % (cid, top))
        for j, (px_, py, pz) in JOINTS.items():
            out.append("    %s = {%.4f, %.4f, %.4f},"
                       % (j, px_ / 16.0, py / 16.0, pz / 16.0))
        out.append("  }, parts = {")
        for name, joint, frm, to, mat, fm in boxes:
            out.append('    {n = "%s", j = "%s", m = "%s", f = %s,'
                       % (name, joint, mat, ('"%s"' % fm) if fm else "nil"))
            out.append("     a = {%.4f, %.4f, %.4f}, b = {%.4f, %.4f, %.4f}},"
                       % (frm[0] / 16.0, frm[1] / 16.0, frm[2] / 16.0,
                          to[0] / 16.0, to[1] / 16.0, to[2] / 16.0))
        out.append("  }},")
    out.append("}")
    return "\n".join(out) + "\n"


# -------------------------------------------------------------------- checks
def check():
    bad = []
    for cid, boxes in CAST.items():
        seen = set()
        for name, joint, frm, to, mat, fm in boxes:
            if name in seen:
                bad.append("%s: duplicate box %s" % (cid, name))
            seen.add(name)
            if joint not in JOINTS:
                bad.append("%s.%s: unknown joint %s" % (cid, name, joint))
            if mat not in MATS:
                bad.append("%s.%s: unknown material %s" % (cid, name, mat))
            if fm and fm not in FACES:
                bad.append("%s.%s: unknown face %s" % (cid, name, fm))
            if any(b <= a for a, b in zip(frm, to)):
                bad.append("%s.%s: empty box" % (cid, name))
        # vanilla checks: head 8 wide, body 8x12x4, limbs 4x12x4
        head = [b for b in boxes if b[1] == "head" and b[0] in ("head", "helm", "hood")]
        if head:
            f, t = head[0][2], head[0][3]
            if abs((t[0] - f[0]) - 8) > 2.2 or abs((t[1] - f[1]) - 8) > 0.01:
                bad.append("%s: head is not 8x8x8" % cid)
    if bad:
        for b in bad:
            print("  FAIL:", b)
        raise SystemExit(1)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "luanti/skit"
    os.makedirs(os.path.join(out, "models"), exist_ok=True)
    os.makedirs(os.path.join(out, "textures"), exist_ok=True)
    check()

    print("[cast] %d characters, %d boxes (vanilla player proportions)"
          % (len(CAST), sum(len(b) for b in CAST.values())))
    for cid, boxes in CAST.items():
        ys = [c for b in boxes for c in (b[2][1], b[3][1])]
        xs = [c for b in boxes for c in (b[2][0], b[3][0])]
        print("  %-8s %2d boxes  height %.2f blocks  width %.2f"
              % (cid, len(boxes), (max(ys) - min(ys)) / 16, (max(xs) - min(xs)) / 16))

    tdir = os.path.join(out, "textures")
    for i, (name, base) in enumerate(sorted(MATS.items())):
        write_png(os.path.join(tdir, name + ".png"), CELL, CELL, build_flat(base, i * 7919))
    for kind in sorted(FACES):
        write_png(os.path.join(tdir, kind + ".png"), CELL, CELL, build_face(kind))
    # the atlas is only an archive/preview, the engine uses the tiles above
    atlas = bytearray(CELL * 4 * CELL * 4 * 3)
    for i, (name, base) in enumerate(sorted(MATS.items())):
        cell = build_flat(base, i * 7919)
        cx, cy = (i % 4) * CELL, (i // 4) * CELL
        for y in range(CELL):
            src = cell[y * CELL * 3:(y + 1) * CELL * 3]
            o = ((cy + y) * CELL * 4 + cx) * 3
            atlas[o:o + CELL * 3] = src
    write_png(os.path.join(tdir, "cast.png"), CELL * 4, CELL * 4, atlas)

    for cid, boxes in CAST.items():
        write_obj(os.path.join(out, "models", cid + ".obj"), boxes, cid)
    write_bbmodel(os.path.join(out, "cast.bbmodel"), KNIGHT, "knight")
    with open(os.path.join(out, "cast.lua"), "w", encoding="utf-8") as fh:
        fh.write(lua_cast())
    print("[cast] wrote cast.lua, %d tiles, models/, cast.bbmodel"
          % (len(MATS) + len(FACES)))


if __name__ == "__main__":
    main()
