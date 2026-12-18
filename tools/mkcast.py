#!/usr/bin/env python3
"""The cast of "The Egg That Wasn't Hers", generated from code as box rigs.

    python3 tools/mkcast.py luanti/skit

Every character is a list of boxes plus a set of joints (pivots).  Each box
becomes ONE "cube" entity in the engine, so a box is exactly as big as it is
authored here - nothing is scaled by the renderer.

Authored in Blockbench pixels: 16 px = 1 block, feet at y = 0, facing -Z.
Humans use the vanilla player rig (head 8x8x8, body 8x12x4, arms/legs 4x12x4,
32 px = 2 blocks) with the 1 px overlay layer that the game uses for hats,
hoods and hair.  The animals are built the same way - cubes, in px.

Joints are named by ROLE, and the engine animates by role:

    body head neck jaw arm_l arm_r leg_l leg_r fleg_l fleg_r
    wing_l wing_r tail tail2

so a chicken wing, a dragon wing and a human arm all flap/swing from the same
code path.

Output
  cast.lua         joints + boxes per character (+ material, front face)
  textures/*.png   16x16 flat tiles + a face tile per head
  models/*.obj     archive copy for Blockbench / other engines
  cast.bbmodel     Blockbench file of Mira
"""
import json
import math
import os
import struct
import sys
import uuid
import zlib

# ------------------------------------------------------------------  palette
MATS = {
    # humans
    "skin":        (222, 178, 140),
    "skin_dark":   (188, 142, 108),
    "hair":        (150, 104, 52),
    "hair_dark":   (108, 72, 38),
    "white_hair":  (232, 232, 236),
    "tunic":       (86, 124, 74),
    "linen":       (226, 220, 200),
    "leather":     (132, 92, 56),
    "trousers":    (78, 64, 52),
    "robe":        (66, 92, 78),
    "robe_dark":   (46, 66, 56),
    "wood":        (110, 80, 50),
    "gold":        (224, 178, 58),
    "lantern":     (238, 196, 96),
    # the hen
    "plumage":     (240, 234, 216),
    "plumage_up":  (252, 248, 238),
    "plumage_dn":  (214, 198, 168),
    "comb":        (198, 44, 44),
    "beak":        (232, 178, 58),
    "leg_yellow":  (214, 150, 46),
    # the dragon
    "scale":       (150, 44, 40),
    "scale_dark":  (104, 30, 30),
    "belly":       (206, 150, 64),
    "horn":        (44, 40, 48),
    "membrane":    (172, 70, 54),
    "tooth":       (236, 232, 214),
    "eye_gold":    (246, 196, 66),
}
FACES = {"face_mira", "face_rowan", "face_hen", "face_dragon"}
CELL = 16


def bx(name, joint, mat, a, b, face=None):
    return (name, joint, mat, tuple(a), tuple(b), face)


# -------------------------------------------------------------------  MIRA
MIRA = dict(scale=1.0, joints={
    "body": (0, 12, 0), "head": (0, 24, 0),
    "arm_l": (-4, 23, 0), "arm_r": (4, 23, 0),
    "leg_l": (-2, 12, 0), "leg_r": (2, 12, 0),
}, boxes=[
    bx("head", "head", "skin", (-4, 24, -4), (4, 32, 4), "face_mira"),
    bx("hair_top", "head", "hair", (-4.3, 31.4, -4.3), (4.3, 32.6, 4.3)),
    bx("hair_back", "head", "hair", (-4.2, 24.2, 2.5), (4.2, 32.4, 4.3)),
    bx("hair_l", "head", "hair", (-4.3, 25.4, -4.3), (-3.5, 32.4, 4.2)),
    bx("hair_r", "head", "hair", (3.5, 25.4, -4.3), (4.3, 32.4, 4.2)),
    bx("plait", "head", "hair_dark", (-1.2, 25.0, 4.2), (1.2, 30.6, 6.6)),
    bx("plait_tip", "head", "hair", (-1.5, 23.4, 4.4), (1.5, 25.2, 6.9)),
    bx("neck", "head", "skin_dark", (-1.6, 23.0, -1.8), (1.6, 24.6, 1.8)),
    bx("tunic", "body", "tunic", (-4, 12.4, -2.6), (4, 24, 2.3)),
    bx("collar", "body", "linen", (-4.1, 22.6, -2.7), (4.1, 24.1, 2.4)),
    bx("apron", "body", "linen", (-3, 10.4, -3.0), (3, 18.6, -2.4)),
    bx("belt", "body", "leather", (-4.2, 12.4, -2.8), (4.2, 13.6, 2.5)),
    bx("pouch", "body", "leather", (-4.4, 9.8, -1.6), (-2.9, 12.6, 1.2)),
    bx("arm_l", "arm_l", "tunic", (-8, 11.6, -2), (-4, 23, 2)),
    bx("hand_l", "arm_l", "skin", (-8.3, 10.2, -2.3), (-3.9, 11.8, 2.3)),
    bx("arm_r", "arm_r", "tunic", (4, 11.6, -2), (8, 23, 2)),
    bx("hand_r", "arm_r", "skin", (3.9, 10.2, -2.3), (8.3, 11.8, 2.3)),
    bx("leg_l", "leg_l", "trousers", (-4, 0.6, -2), (0, 12.6, 2)),
    bx("boot_l", "leg_l", "leather", (-4.2, -0.2, -2.4), (0.2, 3.8, 2.4)),
    bx("leg_r", "leg_r", "trousers", (0, 0.6, -2), (4, 12.6, 2)),
    bx("boot_r", "leg_r", "leather", (-0.2, -0.2, -2.4), (4.2, 3.8, 2.4)),
])

# ------------------------------------------------------------------  ROWAN
ROWAN = dict(scale=1.0, joints={
    "body": (0, 12, 0), "head": (0, 24, 0),
    "arm_l": (-4, 23, 0), "arm_r": (4, 23, 0),
}, boxes=[
    bx("head", "head", "skin", (-4, 24, -4), (4, 32, 4), "face_rowan"),
    bx("beard", "head", "white_hair", (-3.7, 23.2, -4.7), (3.7, 28.2, -3.5)),
    bx("brow", "head", "white_hair", (-3.6, 29.6, -4.4), (3.6, 30.4, -3.7)),
    bx("hood_top", "head", "robe_dark", (-4.4, 31.6, -4.5), (4.4, 32.9, 4.5)),
    bx("hood_back", "head", "robe_dark", (-4.4, 24.4, 3.4), (4.4, 32.6, 4.6)),
    bx("hood_l", "head", "robe_dark", (-4.4, 25.2, -4.4), (-3.6, 32.6, 4.4)),
    bx("hood_r", "head", "robe_dark", (3.6, 25.2, -4.4), (4.4, 32.6, 4.4)),
    bx("robe", "body", "robe", (-4.6, 3.0, -3.2), (4.6, 24, 3.2)),
    bx("robe_low", "body", "robe_dark", (-5.4, 0.0, -3.8), (5.4, 3.4, 3.8)),
    bx("sash", "body", "leather", (-4.7, 14.4, -3.3), (4.7, 16.2, 3.3)),
    bx("band", "body", "gold", (-4.7, 15.9, -3.35), (4.7, 16.5, 3.35)),
    bx("sleeve_l", "arm_l", "robe", (-8.2, 11.4, -2.2), (-4, 23, 2.2)),
    bx("hand_l", "arm_l", "skin_dark", (-8.4, 10.0, -2.4), (-4, 11.6, 2.4)),
    bx("hook", "arm_l", "wood", (-7.2, 9.4, -0.6), (-5.2, 10.2, 0.6)),
    bx("lantern", "arm_l", "lantern", (-7.9, 4.6, -1.5), (-4.7, 9.0, 1.5)),
    bx("lantern_cap", "arm_l", "horn", (-8.1, 8.8, -1.7), (-4.5, 9.6, 1.7)),
    bx("sleeve_r", "arm_r", "robe", (4, 11.4, -2.2), (8.2, 23, 2.2)),
    bx("hand_r", "arm_r", "skin_dark", (4, 10.0, -2.4), (8.4, 11.6, 2.4)),
    bx("staff", "arm_r", "wood", (5.8, -0.4, -0.8), (7.2, 38.4, 0.8)),
    bx("staff_top", "arm_r", "eye_gold", (5.5, 38.2, -1.1), (7.5, 40.6, 1.1)),
    bx("staff_ring", "arm_r", "gold", (5.5, 36.6, -1.0), (7.5, 38.2, 1.0)),
])

# ------------------------------------------------------------------  HEN
HEN = dict(scale=1.0, joints={
    "body": (0, 7.4, 0), "head": (0, 11.0, 0),
    "wing_l": (-3.0, 9.4, 0), "wing_r": (3.0, 9.4, 0),
    "tail": (0, 9.4, 4.0), "leg_l": (-1.2, 4.6, 0), "leg_r": (1.2, 4.6, 0),
}, boxes=[
    bx("body", "body", "plumage", (-3.0, 4.6, -4.0), (3.0, 10.6, 4.0)),
    bx("breast", "body", "plumage_up", (-2.6, 5.0, -5.4), (2.6, 10.0, -3.2)),
    bx("back", "body", "plumage_dn", (-2.4, 9.6, 2.6), (2.4, 11.6, 5.0)),
    bx("head", "head", "plumage", (-1.9, 11.0, -3.6), (1.9, 14.6, 0.8), "face_hen"),
    bx("beak", "head", "beak", (-1.0, 11.9, -5.0), (1.0, 12.9, -3.6)),
    bx("comb_a", "head", "comb", (-0.9, 14.6, -2.8), (0.9, 16.2, -1.0)),
    bx("comb_b", "head", "comb", (-0.7, 14.4, -0.9), (0.7, 15.6, 0.2)),
    bx("wattle", "head", "comb", (-0.6, 10.4, -4.4), (0.6, 11.9, -3.4)),
    bx("wing_l", "wing_l", "plumage_dn", (-4.5, 6.0, -2.8), (-3.0, 9.7, 2.8)),
    bx("wingtip_l", "wing_l", "plumage", (-4.7, 5.4, -1.4), (-3.2, 7.2, 2.2)),
    bx("wing_r", "wing_r", "plumage_dn", (3.0, 6.0, -2.8), (4.5, 9.7, 2.8)),
    bx("wingtip_r", "wing_r", "plumage", (3.2, 5.4, -1.4), (4.7, 7.2, 2.2)),
    bx("tail_a", "tail", "plumage_dn", (-1.7, 9.8, 4.0), (1.7, 12.0, 7.6)),
    bx("tail_b", "tail", "plumage", (-0.8, 12.0, 4.4), (0.8, 14.4, 7.0)),
    bx("tail_c", "tail", "plumage_dn", (-1.2, 8.0, 4.6), (1.2, 10.0, 6.8)),
    bx("leg_l", "leg_l", "leg_yellow", (-1.9, 0.0, -0.9), (-0.6, 4.8, 0.9)),
    bx("foot_l", "leg_l", "leg_yellow", (-2.2, 0.0, -2.4), (-0.3, 0.8, 1.1)),
    bx("leg_r", "leg_r", "leg_yellow", (0.6, 0.0, -0.9), (1.9, 4.8, 0.9)),
    bx("foot_r", "leg_r", "leg_yellow", (0.3, 0.0, -2.4), (2.2, 0.8, 1.1)),
])

# ------------------------------------------------------------------  DRAGON
def dragon(scale):
    return dict(scale=scale, joints={
        "body": (0, 24, 0), "neck": (0, 34, -9), "head": (0, 34, -21),
        "jaw": (0, 36.5, -30), "wing_l": (-6, 33, -4), "wing_r": (6, 33, -4),
        "tail": (0, 26, 9), "tail2": (0, 25, 20),
        "leg_l": (-5, 22, 4), "leg_r": (5, 22, 4),
        "fleg_l": (-5, 20, -7), "fleg_r": (5, 20, -7),
    }, boxes=[
        bx("torso", "body", "scale", (-7, 22, -10), (7, 37, 10)),
        bx("belly", "body", "belly", (-5.4, 19.8, -11), (5.4, 30, 9)),
        bx("spine_a", "body", "horn", (-1.1, 36.6, -7.0), (1.1, 42.2, -5.0)),
        bx("spine_b", "body", "horn", (-1.1, 37.0, -1.0), (1.1, 42.8, 1.0)),
        bx("spine_c", "body", "horn", (-1.0, 36.2, 5.0), (1.0, 41.4, 7.0)),
        bx("neck", "neck", "scale", (-4.0, 30, -21), (4.0, 42, -8)),
        bx("neck_plate", "neck", "belly", (-2.6, 28.4, -20), (2.6, 35, -9)),
        bx("head", "head", "scale", (-4.6, 35.6, -31.6), (4.6, 44, -20), "face_dragon"),
        bx("snout", "head", "scale", (-3.0, 36.2, -38.4), (3.0, 41.2, -31.2)),
        bx("snout_top", "head", "scale_dark", (-2.2, 41.0, -37.4), (2.2, 42.4, -32.6)),
        bx("horn_l", "head", "horn", (-3.8, 43.4, -28.6), (-2.0, 48.4, -25.6)),
        bx("horn_r", "head", "horn", (2.0, 43.4, -28.6), (3.8, 48.4, -25.6)),
        bx("brow_l", "head", "scale_dark", (-3.4, 42.4, -31.4), (-1.2, 43.9, -28.4)),
        bx("brow_r", "head", "scale_dark", (1.2, 42.4, -31.4), (3.4, 43.9, -28.4)),
        bx("cheek_l", "head", "scale_dark", (-4.8, 36.4, -29.5), (-3.6, 40.4, -25.5)),
        bx("cheek_r", "head", "scale_dark", (3.6, 36.4, -29.5), (4.8, 40.4, -25.5)),
        bx("jaw", "jaw", "scale_dark", (-2.7, 33.8, -37.2), (2.7, 36.6, -29.6)),
        bx("tooth_l", "jaw", "tooth", (-2.3, 36.4, -36.0), (-1.4, 37.3, -30.4)),
        bx("tooth_r", "jaw", "tooth", (1.4, 36.4, -36.0), (2.3, 37.3, -30.4)),
        bx("upper_tooth", "head", "tooth", (-1.6, 35.2, -35.4), (1.6, 36.4, -30.6)),
        # wings: upper arm + membrane, folded by rotating on Z
        bx("wingarm_l", "wing_l", "scale_dark", (-15.5, 31.6, -7.0), (-6.2, 35.4, 1.6)),
        bx("wing_l", "wing_l", "membrane", (-26.5, 27.6, -8.6), (-15.0, 34.6, 4.6)),
        bx("wingclaw_l", "wing_l", "horn", (-17.6, 34.0, -8.0), (-15.0, 36.2, -5.4)),
        bx("wingarm_r", "wing_r", "scale_dark", (6.2, 31.6, -7.0), (15.5, 35.4, 1.6)),
        bx("wing_r", "wing_r", "membrane", (15.0, 27.6, -8.6), (26.5, 34.6, 4.6)),
        bx("wingclaw_r", "wing_r", "horn", (15.0, 34.0, -8.0), (17.6, 36.2, -5.4)),
        # tail
        bx("tail_a", "tail", "scale", (-4.2, 21, 9), (4.2, 31, 20)),
        bx("tail_b", "tail2", "scale", (-2.8, 19, 20), (2.8, 27, 30)),
        bx("tail_tip", "tail2", "scale_dark", (-1.9, 17.4, 30), (1.9, 23.4, 36.4)),
        bx("tail_spike", "tail2", "horn", (-0.9, 23.2, 31), (0.9, 28.4, 33.4)),
        # hind legs
        bx("thigh_l", "leg_l", "scale_dark", (-9.6, 11, 0), (-1.6, 24, 9.4)),
        bx("shin_l", "leg_l", "scale", (-10.4, 0, -1.4), (-2.6, 12, 9.0)),
        bx("claw_l", "leg_l", "horn", (-11.2, 0, -5.4), (-2.0, 2.0, 0.2)),
        bx("thigh_r", "leg_r", "scale_dark", (1.6, 11, 0), (9.6, 24, 9.4)),
        bx("shin_r", "leg_r", "scale", (2.6, 0, -1.4), (10.4, 12, 9.0)),
        bx("claw_r", "leg_r", "horn", (2.0, 0, -5.4), (11.2, 2.0, 0.2)),
        # front legs
        bx("farm_l", "fleg_l", "scale", (-8.6, 9, -12), (-2.8, 22, -4.4)),
        bx("fpaw_l", "fleg_l", "scale_dark", (-9.4, 0, -14), (-2.2, 9.4, -4.0)),
        bx("fclaw_l", "fleg_l", "horn", (-9.8, 0, -17.6), (-1.8, 1.8, -13.4)),
        bx("farm_r", "fleg_r", "scale", (2.8, 9, -12), (8.6, 22, -4.4)),
        bx("fpaw_r", "fleg_r", "scale_dark", (2.2, 0, -14), (9.4, 9.4, -4.0)),
        bx("fclaw_r", "fleg_r", "horn", (1.8, 0, -17.6), (9.8, 1.8, -13.4)),
    ])


CAST = {
    "mira":      MIRA,
    "rowan":     ROWAN,
    "bramble":   HEN,
    "ember":     dragon(1.50),   # adult
    "spark":     dragon(0.38),   # the hatchling
}
ORDER = ["mira", "rowan", "bramble", "ember", "spark"]


# --------------------------------------------------------------------- tiles
def build_flat(base, seed):
    px = bytearray(CELL * CELL * 3)
    for y in range(CELL):
        for x in range(CELL):
            n = ((x * 7 + y * 13 + seed) % 5) - 2
            k = (y * CELL + x) * 3
            for c in range(3):
                px[k + c] = max(0, min(255, base[c] + n * 3))
    return px


def build_face(kind):
    px = build_flat((222, 178, 140) if kind != "face_hen" else MATS["plumage"], 11)
    def put(x, y, c):
        k = (y * CELL + x) * 3
        px[k], px[k + 1], px[k + 2] = c
    def fill(x0, y0, x1, y1, c):
        for y in range(y0, y1):
            for x in range(x0, x1):
                put(x, y, c)
    if kind == "face_mira":
        fill(0, 0, 16, 3, MATS["hair"])
        fill(2, 5, 6, 8, (250, 248, 244)); fill(10, 5, 14, 8, (250, 248, 244))
        fill(3, 6, 5, 8, (46, 84, 92)); fill(11, 6, 13, 8, (46, 84, 92))
        fill(3, 6, 4, 7, (18, 18, 22)); fill(11, 6, 12, 7, (18, 18, 22))
        fill(5, 4, 11, 5, MATS["hair_dark"])
        fill(7, 10, 9, 12, (198, 138, 120))
        fill(5, 13, 11, 14, (176, 92, 84))
        fill(1, 8, 2, 11, (206, 150, 122)); fill(14, 8, 15, 11, (206, 150, 122))
    if kind == "face_rowan":
        fill(0, 0, 16, 4, MATS["white_hair"])
        fill(2, 6, 6, 8, (238, 236, 230)); fill(10, 6, 14, 8, (238, 236, 230))
        fill(3, 6, 5, 8, (58, 62, 72)); fill(11, 6, 13, 8, (58, 62, 72))
        fill(4, 4, 6, 5, MATS["white_hair"]); fill(10, 4, 12, 5, MATS["white_hair"])
        fill(6, 10, 10, 12, (176, 118, 100))
        fill(3, 13, 13, 15, MATS["white_hair"])
        fill(1, 11, 2, 13, (188, 140, 110)); fill(14, 11, 15, 13, (188, 140, 110))
    if kind == "face_hen":
        fill(0, 0, 16, 2, MATS["plumage_dn"])
        fill(3, 5, 6, 8, (250, 240, 210)); fill(10, 5, 13, 8, (250, 240, 210))
        fill(4, 6, 5, 8, (30, 28, 26)); fill(11, 6, 12, 8, (30, 28, 26))
        fill(6, 12, 10, 13, MATS["beak"])
    if kind == "face_dragon":
        fill(0, 0, 16, 16, MATS["scale"])
        fill(1, 4, 7, 9, MATS["eye_gold"]); fill(9, 4, 15, 9, MATS["eye_gold"])
        fill(2, 5, 3, 9, (28, 20, 16)); fill(13, 5, 14, 9, (28, 20, 16))
        fill(1, 9, 7, 10, MATS["scale_dark"]); fill(9, 9, 15, 10, MATS["scale_dark"])
        fill(6, 12, 10, 15, MATS["scale_dark"])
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


# ----------------------------------------------------------------------- obj
OBJ_FACES = [((0, 3, 2, 1), (0, -1, 0)), ((4, 5, 6, 7), (0, 1, 0)),
             ((0, 1, 5, 4), (0, 0, -1)), ((2, 3, 7, 6), (0, 0, 1)),
             ((3, 0, 4, 7), (-1, 0, 0)), ((1, 2, 6, 5), (1, 0, 0))]


def write_obj(path, boxes, scale, label):
    lines = ["# %s - generated from code by tools/mkcast.py" % label,
             "o %s" % label]
    verts, faces = [], []
    for name, joint, mat, frm, to, face in boxes:
        corners = [(frm[0], frm[1], frm[2]), (to[0], frm[1], frm[2]),
                   (to[0], frm[1], to[2]), (frm[0], frm[1], to[2]),
                   (frm[0], to[1], frm[2]), (to[0], to[1], frm[2]),
                   (to[0], to[1], to[2]), (frm[0], to[1], to[2])]
        base = len(verts)
        for c in corners:
            verts.append([c[0] / 16.0 * scale, c[1] / 16.0 * scale,
                          c[2] / 16.0 * scale])
        lines.append("g %s" % name)
        for quad, n in OBJ_FACES:
            faces.append(([base + k + 1 for k in quad], n))
    for v in verts:
        lines.append("v %.5f %.5f %.5f" % tuple(v))
    for f, n in faces:
        lines.append("f " + " ".join(str(i) for i in f))
    with open(path, "w", encoding="ascii") as fh:
        fh.write("\n".join(lines) + "\n")


def write_bbmodel(path, ch, label):
    scale = ch["scale"]
    elements = []
    for name, joint, mat, frm, to, face in ch["boxes"]:
        elements.append({
            "name": name,
            "from": [round(c / 16.0 * scale, 4) for c in frm],
            "to": [round(c / 16.0 * scale, 4) for c in to],
            "origin": [round(c / 16.0 * scale, 4) for c in ch["joints"][joint]],
            "uuid": str(uuid.uuid4()),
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


# ----------------------------------------------------------------------- lua
def lua_cast():
    out = ["-- generated by tools/mkcast.py - the cast of \"The Egg That Wasn't Hers\"",
           "-- 16 px = 1 block, feet at y = 0, facing -Z.  Joints are named by role.",
           "return {"]
    for cid in ORDER:
        ch = CAST[cid]
        s = ch["scale"]
        top = max(b[4][1] for b in ch["boxes"]) * s / 16.0
        out.append('  {id = "%s", height = %.3f, scale = %.2f, joints = {' % (cid, top, s))
        for j, p in ch["joints"].items():
            out.append("    %s = {%.4f, %.4f, %.4f},"
                       % (j, p[0] * s / 16.0, p[1] * s / 16.0, p[2] * s / 16.0))
        out.append("  }, parts = {")
        for name, joint, mat, frm, to, face in ch["boxes"]:
            out.append('    {n = "%s", j = "%s", m = "%s", f = %s,'
                       % (name, joint, mat, ('"%s"' % face) if face else "nil"))
            out.append("     a = {%.4f, %.4f, %.4f}, b = {%.4f, %.4f, %.4f}},"
                       % tuple([c * s / 16.0 for c in frm] + [c * s / 16.0 for c in to]))
        out.append("  }},")
    out.append("}")
    return "\n".join(out) + "\n"


# -------------------------------------------------------------------- checks
def check():
    bad = []
    for cid, ch in CAST.items():
        seen = set()
        for name, joint, mat, frm, to, face in ch["boxes"]:
            if name in seen:
                bad.append("%s: duplicate box %s" % (cid, name))
            seen.add(name)
            if joint not in ch["joints"]:
                bad.append("%s.%s: unknown joint %s" % (cid, name, joint))
            if mat not in MATS:
                bad.append("%s.%s: unknown material %s" % (cid, name, mat))
            if face and face not in FACES:
                bad.append("%s.%s: unknown face %s" % (cid, name, face))
            if any(b <= a for a, b in zip(frm, to)):
                bad.append("%s.%s: empty box" % (cid, name))
        # every joint must carry at least one box, or it is dead weight
        for j in ch["joints"]:
            if not [b for b in ch["boxes"] if b[1] == j]:
                bad.append("%s: joint %s has no boxes" % (cid, j))
        # feet on the ground
        low = min(b[3][1] for b in ch["boxes"])
        if low < -0.5:
            bad.append("%s: nothing may hang below y=0 (found %.1f)" % (cid, low))
    if bad:
        for b in bad:
            print("  FAIL:", b)
        raise SystemExit(1)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "luanti/skit"
    os.makedirs(os.path.join(out, "models"), exist_ok=True)
    os.makedirs(os.path.join(out, "textures"), exist_ok=True)
    check()

    total = sum(len(c["boxes"]) for c in CAST.values())
    print("[cast] %d characters, %d boxes" % (len(CAST), total))
    for cid in ORDER:
        ch = CAST[cid]
        s = ch["scale"]
        ys = [c for b in ch["boxes"] for c in (b[3][1], b[4][1])]
        xs = [c for b in ch["boxes"] for c in (b[3][0], b[4][0])]
        print("  %-8s %2d boxes  %2d joints  height %.2f blocks  width %.2f"
              % (cid, len(ch["boxes"]), len(ch["joints"]),
                 (max(ys) - min(ys)) * s / 16, (max(xs) - min(xs)) * s / 16))

    tdir = os.path.join(out, "textures")
    for i, (name, base) in enumerate(sorted(MATS.items())):
        write_png(os.path.join(tdir, name + ".png"), CELL, CELL, build_flat(base, i * 7919))
    for kind in sorted(FACES):
        write_png(os.path.join(tdir, kind + ".png"), CELL, CELL, build_face(kind))
    atlas = bytearray(CELL * 4 * CELL * 4 * 3)
    for i, (name, base) in enumerate(sorted(MATS.items())[:16]):
        cell = build_flat(base, i * 7919)
        cx, cy = (i % 4) * CELL, (i // 4) * CELL
        for y in range(CELL):
            o = ((cy + y) * CELL * 4 + cx) * 3
            atlas[o:o + CELL * 3] = cell[y * CELL * 3:(y + 1) * CELL * 3]
    write_png(os.path.join(tdir, "cast.png"), CELL * 4, CELL * 4, atlas)

    for cid in ORDER:
        write_obj(os.path.join(out, "models", cid + ".obj"),
                  CAST[cid]["boxes"], CAST[cid]["scale"], cid)
    write_bbmodel(os.path.join(out, "cast.bbmodel"), MIRA, "mira")
    with open(os.path.join(out, "cast.lua"), "w", encoding="utf-8") as fh:
        fh.write(lua_cast())
    print("[cast] wrote cast.lua, %d tiles, models/, cast.bbmodel"
          % (len(MATS) + len(FACES)))


if __name__ == "__main__":
    main()
