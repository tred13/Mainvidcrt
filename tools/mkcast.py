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
    "fur":         (128, 116, 104),
    "fur_dark":    (86, 78, 72),
    "fur_light":   (168, 156, 142),
    "wolf_eye":    (222, 196, 90),
    "nose":        (38, 34, 36),
    "tooth":       (238, 234, 220),
    "wool":        (238, 236, 228),
    "wool_dark":   (208, 204, 192),
    "sheep_skin":  (216, 196, 180),
    "sheep_eye":   (36, 34, 40),
    "hoof":        (60, 56, 52),
    "plumage":     (240, 234, 216),
    "plumage_up":  (252, 248, 238),
    "plumage_dn":  (214, 198, 168),
    "comb":        (198, 44, 44),
    "beak":        (232, 178, 58),
    "leg_yellow":  (214, 150, 46),
    "iron":        (92, 96, 104),
    "iron_dark":   (58, 62, 70),
    "iron_light":  (140, 146, 156),
    "hay":         (196, 164, 78),
    "hay_dark":    (150, 122, 52),
    "rope":        (176, 150, 104),
    "wood":        (110, 80, 50),
    "dirt":        (110, 84, 58),
    # a wolf is grey-white with a red collar; a guard is a person in cloth
    "fur_white":   (228, 226, 220),
    "fur_grey":    (172, 172, 168),
    "collar":      (178, 48, 44),
    "collar_dk":   (128, 34, 32),
    "skin":        (206, 164, 126),
    "skin_dk":     (170, 130, 96),
    "hair_brown":  (64, 48, 34),
    "hair_gold":   (198, 160, 92),
    "tunic_blue":  (56, 96, 146),
    "tunic_blue_d": (36, 66, 106),
    "tunic_green": (86, 122, 76),
    "tunic_green_d": (56, 86, 52),
    "leather":     (112, 78, 46),
    "trouser":     (72, 64, 58),
    "boot":        (54, 46, 42),
    "cap":         (44, 56, 70),
    "cap_dk":      (28, 36, 46),
    "eye_white":   (246, 246, 242),
    "pupil":       (34, 30, 28),
    "mouth":       (122, 72, 66),
}
FACES = {"face_wick", "face_wooly", "face_pip", "face_bo", "face_nan"}
CELL = 16


def bx(name, joint, mat, a, b, face=None):
    return (name, joint, mat, tuple(a), tuple(b), face)


# ---------------------------------------------------------------  WICK, wolf
# The vanilla wolf, in its own proportions: short legs, a long low body, a big
# blocky head with a small muzzle, upright ears and the red collar.  Total
# height 20.5 px (1.28 blocks), and no fangs - a dog, not a monster.
WICK = dict(scale=1.0, joints={
    "body": (0, 8, 0), "neck": (0, 10, -7), "head": (0, 14, -12),
    "jaw": (0, 12, -17), "tail": (0, 9, 7),
    "fleg_l": (-2, 5, -5), "fleg_r": (2, 5, -5),
    "leg_l": (-2, 5, 5), "leg_r": (2, 5, 5),
}, boxes=[
    bx("torso", "body", "fur_grey", (-4, 5, -7), (4, 11, 7)),
    bx("belly", "body", "fur_white", (-3.6, 5, -6), (3.6, 7.6, 7)),
    bx("back", "body", "fur", (-4, 10, -6), (4, 11.6, 6)),
    bx("collar", "neck", "collar", (-4.6, 10.2, -8.6), (4.6, 13.2, -6.4)),
    bx("collar_tag", "neck", "collar_dk", (-1.2, 9.2, -8.8), (1.2, 11.4, -7.6)),
    bx("head", "head", "fur_grey", (-4.5, 11, -15), (4.5, 17, -9), "face_wick"),
    bx("cheek_l", "head", "fur_white", (-4.5, 11, -15), (-2.6, 14.6, -9.4)),
    bx("cheek_r", "head", "fur_white", (2.6, 11, -15), (4.5, 14.6, -9.4)),
    bx("muzzle", "head", "fur_white", (-2, 11.6, -19), (2, 14.6, -15)),
    bx("nose", "head", "nose", (-1.4, 13.2, -19.8), (1.4, 14.8, -18.6)),
    bx("ear_l", "head", "fur", (-4.2, 17, -13.4), (-1.4, 20.6, -10.2)),
    bx("ear_l_in", "head", "fur_white", (-3.7, 17.2, -13), (-2.2, 19.6, -11)),
    bx("ear_r", "head", "fur", (1.4, 17, -13.4), (4.2, 20.6, -10.2)),
    bx("ear_r_in", "head", "fur_white", (2.2, 17.2, -13), (3.7, 19.6, -11)),
    bx("jaw", "jaw", "fur_white", (-1.8, 10.6, -18.6), (1.8, 12.2, -15)),
    bx("tail", "tail", "fur", (-1.6, 7, 7), (1.6, 12.4, 15)),
    bx("tail_tip", "tail", "fur_white", (-1.4, 8.4, 15), (1.4, 13.2, 17.4)),
    bx("fleg_l", "fleg_l", "fur", (-3.6, 0.6, -6.6), (-0.6, 5.6, -2.6)),
    bx("fpaw_l", "fleg_l", "fur_white", (-3.8, 0, -7), (-0.4, 1.4, -2.2)),
    bx("fleg_r", "fleg_r", "fur", (0.6, 0.6, -6.6), (3.6, 5.6, -2.6)),
    bx("fpaw_r", "fleg_r", "fur_white", (0.4, 0, -7), (3.8, 1.4, -2.2)),
    bx("leg_l", "leg_l", "fur", (-3.6, 0.6, 2.6), (-0.6, 5.6, 6.6)),
    bx("paw_l", "leg_l", "fur_white", (-3.8, 0, 2.2), (-0.4, 1.4, 7)),
    bx("leg_r", "leg_r", "fur", (0.6, 0.6, 2.6), (3.6, 5.6, 6.6)),
    bx("paw_r", "leg_r", "fur_white", (0.4, 0, 2.2), (3.8, 1.4, 7)),
])

# -------------------------------------------------------------  BO, the guard
# The vanilla player rig, exactly: head 8x8x8, body 8x12x4, arms and legs
# 4x12x4, 32 px from boot sole to the top of the head = 2 blocks.
def human(tunic, tunic_d, hair, cap, face):
    return dict(scale=1.0, joints={
        "body": (0, 12, 0), "head": (0, 24, 0),
        "arm_l": (-6, 22, 0), "arm_r": (6, 22, 0),
        "leg_l": (-2, 12, 0), "leg_r": (2, 12, 0),
    }, boxes=[
        bx("torso", "body", tunic, (-4, 12, -2), (4, 24, 2)),
        bx("chest", "body", tunic_d, (-3.2, 19, -2.2), (3.2, 23, -1.2)),
        bx("belt", "body", "leather", (-4.3, 13.4, -2.3), (4.3, 15.4, 2.3)),
        bx("buckle", "body", "iron_light", (-1.2, 13.6, -2.6), (1.2, 15.2, -2.2)),
        bx("hips", "body", "trouser", (-4, 10.4, -2), (4, 13.4, 2)),
        bx("neck", "head", "skin_dk", (-1.6, 23.2, -1.6), (1.6, 24.6, 1.6)),
        bx("head", "head", "skin", (-4, 24, -4), (4, 32, 4), face),
        bx("hair_back", "head", hair, (-4.2, 25, -4.4), (4.2, 31, -2.8)),
        bx("cap", "head", cap, (-4.4, 30.8, -4.4), (4.4, 33.2, 4.4)),
        bx("brim", "head", "cap_dk", (-4.6, 30.2, -6.4), (4.6, 31.2, -4.2)),
        bx("arm_la", "arm_l", tunic, (-8, 12, -2), (-4, 22.6, 2)),
        bx("hand_l", "arm_l", "skin", (-8.2, 9.6, -2.2), (-3.8, 12.4, 2.2)),
        bx("arm_ra", "arm_r", tunic, (4, 12, -2), (8, 22.6, 2)),
        bx("hand_r", "arm_r", "skin", (3.8, 9.6, -2.2), (8.2, 12.4, 2.2)),
        bx("leg_ll", "leg_l", "trouser", (-4, 2.6, -2), (0, 12, 2)),
        bx("boot_l", "leg_l", "boot", (-4.2, 0, -2.2), (0.2, 3, 2.2)),
        bx("leg_rr", "leg_r", "trouser", (0, 2.6, -2), (4, 12, 2)),
        bx("boot_r", "leg_r", "boot", (-0.2, 0, -2.2), (4.2, 3, 2.2)),
    ])


BO = human("tunic_blue", "tunic_blue_d", "hair_brown", "cap", "face_bo")
NAN = human("tunic_green", "tunic_green_d", "hair_gold", "cap_dk", "face_nan")

# --------------------------------------------------------------  WOOLY, sheep
WOOLY = dict(scale=1.0, joints={
    "body": (0, 16, 0), "head": (0, 18, -10), "jaw": (0, 15, -16),
    "tail": (0, 17, 10),
    "fleg_l": (-2, 12, -6), "fleg_r": (2, 12, -6),
    "leg_l": (-2, 12, 5), "leg_r": (2, 12, 5),
}, boxes=[
    bx("fleece", "body", "wool", (-5.2, 10, -10), (5.2, 22, 10)),
    bx("fleece_top", "body", "wool_dark", (-4.4, 21.6, -9), (4.4, 24, 9)),
    bx("fleece_bottom", "body", "wool_dark", (-4.6, 9.4, -9), (4.6, 11.4, 9)),
    bx("neck_wool", "body", "wool", (-4.0, 15, -12), (4.0, 22, -9)),
    bx("head", "head", "sheep_skin", (-2.8, 13, -18), (2.8, 20, -11), "face_wooly"),
    bx("skull", "head", "wool", (-3.0, 19, -17), (3.0, 21.6, -11.4)),
    bx("muzzle", "head", "sheep_skin", (-1.8, 13.6, -20.4), (1.8, 16.6, -17.8)),
    bx("ear_l", "head", "sheep_skin", (-4.2, 17.4, -14), (-2.6, 19, -12.4)),
    bx("ear_r", "head", "sheep_skin", (2.6, 17.4, -14), (4.2, 19, -12.4)),
    bx("jaw", "jaw", "sheep_skin", (-1.7, 12.2, -19.8), (1.7, 13.8, -17.6)),
    bx("tail", "tail", "wool", (-1.4, 15, 10), (1.4, 18.4, 12.6)),
    bx("fleg_l", "fleg_l", "sheep_skin", (-3.2, 0, -8), (-1.4, 11, -4.4)),
    bx("fhoof_l", "fleg_l", "hoof", (-3.4, 0, -8.4), (-1.2, 1.6, -4)),
    bx("fleg_r", "fleg_r", "sheep_skin", (1.4, 0, -8), (3.2, 11, -4.4)),
    bx("fhoof_r", "fleg_r", "hoof", (1.2, 0, -8.4), (3.4, 1.6, -4)),
    bx("leg_l", "leg_l", "sheep_skin", (-3.2, 0, 3), (-1.4, 11, 6.6)),
    bx("hoof_l", "leg_l", "hoof", (-3.4, 0, 2.6), (-1.2, 1.6, 7)),
    bx("leg_r", "leg_r", "sheep_skin", (1.4, 0, 3), (3.2, 11, 6.6)),
    bx("hoof_r", "leg_r", "hoof", (1.2, 0, 2.6), (3.4, 1.6, 7)),
])

# -------------------------------------------------------------  PIP, chicken
PIP = dict(scale=1.0, joints={
    "body": (0, 7.4, 0), "head": (0, 11.0, 0),
    "wing_l": (-3.0, 9.4, 0), "wing_r": (3.0, 9.4, 0),
    "tail": (0, 9.4, 4.0), "leg_l": (-1.2, 4.6, 0), "leg_r": (1.2, 4.6, 0),
}, boxes=[
    bx("body", "body", "plumage", (-3.0, 4.6, -4.0), (3.0, 10.6, 4.0)),
    bx("breast", "body", "plumage_up", (-2.6, 5.0, -5.4), (2.6, 10.0, -3.2)),
    bx("back", "body", "plumage_dn", (-2.4, 9.6, 2.6), (2.4, 11.6, 5.0)),
    bx("head", "head", "plumage", (-1.9, 11.0, -3.6), (1.9, 14.6, 0.8), "face_pip"),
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
    bx("leg_l", "leg_l", "leg_yellow", (-1.9, 0.0, -0.9), (-0.6, 4.8, 0.9)),
    bx("foot_l", "leg_l", "leg_yellow", (-2.2, 0.0, -2.4), (-0.3, 0.8, 1.1)),
    bx("leg_r", "leg_r", "leg_yellow", (0.6, 0.0, -0.9), (1.9, 4.8, 0.9)),
    bx("foot_r", "leg_r", "leg_yellow", (0.3, 0.0, -2.4), (2.2, 0.8, 1.1)),
])

# -------------------------------------------------------------  the props
ANVIL = dict(scale=1.0, joints={"body": (0, 3.5, 0)}, boxes=[
    bx("base", "body", "iron_dark", (-3.4, 0, -2.4), (3.4, 1.8, 2.4)),
    bx("waist", "body", "iron_dark", (-1.6, 1.8, -1.6), (1.6, 4.0, 1.6)),
    bx("body", "body", "iron", (-4.0, 4.0, -2.6), (4.0, 6.6, 2.6)),
    bx("face", "body", "iron_light", (-4.6, 6.6, -2.8), (4.6, 7.6, 2.8)),
    bx("horn", "body", "iron", (-6.4, 4.6, -1.2), (-4.0, 6.4, 1.2)),
])

BALE = dict(scale=1.0, joints={"body": (0, 12, 0)}, boxes=[
    bx("hay", "body", "hay", (-12, 0, -12), (12, 24, 12)),
    bx("band_a", "body", "hay_dark", (-12.4, 5, -12.4), (12.4, 7, 12.4)),
    bx("band_b", "body", "hay_dark", (-12.4, 16, -12.4), (12.4, 18, 12.4)),
])

NET = dict(scale=1.0, joints={"body": (0, 1, 0)}, boxes=[
    bx("net_a", "body", "rope", (-16, 0, -16), (0, 2, 0)),
    bx("net_b", "body", "rope", (0, 0, -16), (16, 2, 0)),
    bx("net_c", "body", "rope", (-16, 0, 0), (0, 2, 16)),
    bx("net_d", "body", "rope", (0, 0, 0), (16, 2, 16)),
])

PLANK = dict(scale=1.0, joints={"body": (0, 2, 0)}, boxes=[
    bx("plank", "body", "wood", (-14, 0, -4), (14, 4, 4)),
])

CAST = {
    "wick":  WICK,
    "bo":    BO,
    "nan":   NAN,
    "wooly": WOOLY,
    "pip":   PIP,
    "anvil": ANVIL,
    "bale":  BALE,
    "net":   NET,
    "plank": PLANK,
}
ORDER = ["wick", "bo", "nan", "wooly", "pip", "anvil", "bale", "net", "plank"]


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
    base = {"face_bo": MATS["skin"], "face_nan": MATS["skin"],
            "face_wick": MATS["fur_grey"], "face_wooly": MATS["sheep_skin"],
            "face_pip": MATS["plumage"]}[kind]
    px = build_flat(base, 11)

    def put(x, y, c):
        k = (y * CELL + x) * 3
        px[k], px[k + 1], px[k + 2] = c

    def fill(x0, y0, x1, y1, c):
        for y in range(y0, y1):
            for x in range(x0, x1):
                put(x, y, c)

    if kind == "face_wick":
        # a dog's face: two wide-set eyes, a dark muzzle patch low on the face
        fill(3, 5, 7, 9, MATS["eye_white"])
        fill(4, 6, 6, 9, MATS["pupil"])
        fill(9, 5, 13, 9, MATS["eye_white"])
        fill(10, 6, 12, 9, MATS["pupil"])
        fill(5, 11, 11, 14, MATS["nose"])
        fill(3, 4, 7, 5, MATS["fur_white"])
        fill(9, 4, 13, 5, MATS["fur_white"])
        fill(1, 10, 3, 13, MATS["fur_white"])
        fill(13, 10, 15, 13, MATS["fur_white"])
    if kind in ("face_bo", "face_nan"):
        # a person: two eyes with pupils, brows, and a flat mouth
        fill(2, 5, 7, 9, MATS["eye_white"])
        fill(3, 6, 6, 9, MATS["pupil"])
        fill(9, 5, 14, 9, MATS["eye_white"])
        fill(10, 6, 13, 9, MATS["pupil"])
        fill(2, 3, 7, 5, MATS["hair_brown"] if kind == "face_bo" else MATS["hair_gold"])
        fill(9, 3, 14, 5, MATS["hair_brown"] if kind == "face_bo" else MATS["hair_gold"])
        fill(5, 12, 11, 13, MATS["mouth"])
        fill(6, 14, 10, 15, MATS["skin_dk"])
        fill(0, 0, 16, 2, MATS["cap_dk"])
    if kind == "face_wooly":
        fill(0, 0, 16, 2, MATS["wool"])
        fill(2, 5, 6, 10, (250, 250, 248))
        fill(10, 5, 14, 10, (250, 250, 248))
        fill(3, 6, 6, 10, MATS["sheep_eye"])
        fill(10, 6, 13, 10, MATS["sheep_eye"])
        fill(4, 7, 5, 9, (250, 250, 248))
        fill(11, 7, 12, 9, (250, 250, 248))
        fill(6, 12, 10, 14, MATS["hoof"])
        fill(7, 14, 9, 15, MATS["hoof"])
        fill(0, 3, 3, 6, MATS["wool"])
        fill(13, 3, 16, 6, MATS["wool"])
    if kind == "face_pip":
        fill(0, 0, 16, 2, MATS["plumage_dn"])
        fill(3, 5, 6, 8, (250, 240, 210))
        fill(10, 5, 13, 8, (250, 240, 210))
        fill(4, 6, 5, 8, (30, 28, 26))
        fill(11, 6, 12, 8, (30, 28, 26))
        fill(6, 12, 10, 13, MATS["beak"])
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
    write_bbmodel(os.path.join(out, "cast.bbmodel"), WICK, "wick")
    with open(os.path.join(out, "cast.lua"), "w", encoding="utf-8") as fh:
        fh.write(lua_cast())
    print("[cast] wrote cast.lua, %d tiles, models/, cast.bbmodel"
          % (len(MATS) + len(FACES)))


if __name__ == "__main__":
    main()
