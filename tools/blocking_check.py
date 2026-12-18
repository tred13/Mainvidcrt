#!/usr/bin/env python3
"""Local pre-flight for the film: walk the blocking in maths and report the
smallest gap between any two bodies, before spending a CI run on it.

    python3 tools/blocking_check.py luanti/skit/cast.lua

This is a mirror of the engine's own check (luanti/skit/init.lua):
pose(t)  ->  joint angles  ->  world AABB per box  ->  gap between bodies.
Scenery is not covered here; the engine checks that too, and refuses to write
the take marker if anything intersects.
"""
import math
import re
import sys

MARGIN = 0.25
DUR = 68.0
STEP = 0.25


def smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def rot(v, x=0.0, y=0.0, z=0.0):
    """extrinsic Z-X-Y, the same order the engine uses for set_rotation"""
    cz, sz = math.cos(z), math.sin(z)
    v = (v[0] * cz - v[1] * sz, v[0] * sz + v[1] * cz, v[2])
    cx, sx = math.cos(x), math.sin(x)
    v = (v[0], v[1] * cx - v[2] * sx, v[1] * sx + v[2] * cx)
    cy, sy = math.cos(y), math.sin(y)
    return (v[0] * cy + v[2] * sy, v[1], -v[0] * sy + v[2] * cy)


def parse_cast(path):
    text = open(path).read()
    chars = {}
    for block in re.split(r'\{id = "', text)[1:]:
        cid = block.split('"')[0]
        joints = {}
        jblock = block.split("joints = {")[1].split("}, parts = {")[0]
        for name, a, b, c in re.findall(r"(\w+) = \{(-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\}", jblock):
            joints[name] = (float(a), float(b), float(c))
        parts = []
        for m in re.finditer(
                r'\{n = "(\w+)", j = "(\w+)", m = "\w+", f = (?:\w+|"\w+"),\s*'
                r'a = \{(-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\}, '
                r'b = \{(-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\}', block):
            n, j, ax, ay, az, bx, by, bz = m.groups()
            a = (float(ax), float(ay), float(az))
            b = (float(bx), float(by), float(bz))
            piv = joints[j]
            centre = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)
            half = ((b[0] - a[0]) / 2, (b[1] - a[1]) / 2, (b[2] - a[2]) / 2)
            parts.append(dict(
                n=n, j=j, half=half,
                rel=(centre[0] - piv[0], centre[1] - piv[1], centre[2] - piv[2]),
                pivot=piv))
        height = float(re.search(r"height = ([\d.]+)", block).group(1))
        chars[cid] = dict(joints=joints, parts=parts, height=height)
    if not chars:
        raise SystemExit("no characters found in " + path)
    return chars


def parse_block(path):
    text = open(path).read()
    blk = text.split("local BLOCK = {")[1].split("\n}\n")[0]
    blk = blk.replace("HIDDEN_Y", "-40.0")
    out = {}
    for m in re.finditer(r"\n    (\w+) = \{\n(.*?)\n    \},", blk, re.S):
        rows = []
        for r in re.finditer(r"\{\s*(-?[\d.]+),\s*(-?[\d.]+),\s*(-?[\d.]+),"
                             r"\s*(-?[\d.]+),\s*(-?[\d.]+)\}", m.group(2)):
            rows.append(tuple(float(g) for g in r.groups()))
        out[m.group(1)] = rows
    return out


def parse_lines(path):
    out = []
    for m in re.finditer(r'\{id = "(\w+)", who = "(\w+)", t0 = ([\d.]+), t1 = ([\d.]+)\}', open(path).read()):
        out.append((m.group(2), float(m.group(3)), float(m.group(4))))
    return out


def actor_pos(keys, t):
    if t <= keys[0][0]:
        k = keys[0]
        return k[1], k[2], k[3], math.radians(k[4])
    if t >= keys[-1][0]:
        k = keys[-1]
        return k[1], k[2], k[3], math.radians(k[4])
    for a, b in zip(keys, keys[1:]):
        if a[0] <= t <= b[0]:
            u = smooth((t - a[0]) / max(1e-3, b[0] - a[0]))
            return (a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u,
                    a[3] + (b[3] - a[3]) * u,
                    math.radians(a[4] + (b[4] - a[4]) * u))
    k = keys[0]
    return k[1], k[2], k[3], math.radians(k[4])


def speed_at(keys, t):
    x0, z0, y0, _ = actor_pos(keys, t - 0.12)
    x1, z1, y1, _ = actor_pos(keys, t + 0.12)
    return math.sqrt((x1 - x0) ** 2 + (z1 - z0) ** 2 + (y1 - y0) ** 2) / 0.24


def pose(cid, joints, keys, lines, t):
    jp = {}

    def add(j, x=0.0, z=0.0):
        px, pz = jp.get(j, (0.0, 0.0))
        jp[j] = (px + x, pz + z)

    sp = speed_at(keys, t)
    walking = sp > 0.25
    line = any(w == cid and t >= a - 0.10 and t <= b + 0.10 for w, a, b in lines)
    bob = 0.0
    if "leg_l" in joints and "leg_r" in joints:
        amp = 0.62 if walking else 0.03
        f = (5.6 + sp * 0.9) if walking else 1.1
        sw = math.sin(t * f)
        add("leg_l", amp * sw)
        add("leg_r", -amp * sw)
        if "fleg_l" in joints and "fleg_r" in joints:
            add("fleg_l", -0.5 * amp * sw)
            add("fleg_r", 0.5 * amp * sw)
        if walking:
            bob = 0.035 * abs(sw)
    if "arm_l" in joints and "arm_r" in joints:
        if walking:
            sw = math.sin(t * (5.6 + sp * 0.9))
            add("arm_l", -0.55 * sw)
            add("arm_r", 0.55 * sw)
        else:
            idle = math.sin(t * 1.15) * 0.05
            add("arm_l", idle)
            add("arm_r", -idle)
        if line:
            add("arm_l", -0.35 + 0.18 * math.sin(t * 5.1) * (1.0 if cid == "rowan" else 0.7))
    if "head" in joints:
        nod = (0.085 * math.sin(t * 5.6) + 0.05) if line else 0.0
        add("head", math.sin(t * 0.83 + 1.2) * 0.05 + nod)
    if "neck" in joints:
        add("neck", math.sin(t * 0.71) * 0.035 + (0.04 if line else 0.0))
    if "jaw" in joints:
        add("jaw", (0.16 + 0.14 * abs(math.sin(t * 9.4))) if line else 0.0)
    if "wing_l" in joints and "wing_r" in joints:
        fold, flap = 0.0, 0.03 * math.sin(t * 1.3)
        if cid == "bramble":
            fold = 0.42
            burst = 0.0
            if 21.5 < t < 24.2:
                burst = 0.55 * abs(math.sin(t * 9.0))
            if t > 55.0:
                burst = 0.30 * abs(math.sin(t * 5.0))
            flap += burst
        elif cid in ("ember", "spark"):
            spread = smooth((t - 56.0) / 2.2)
            fold = 1.22 * (1.0 - spread) - 0.05
            if t > 58.0:
                flap = (0.30 + 0.25 * smooth((t - 58.0) / 6.0)) * math.sin((t - 58.0) * 7.2)
        add("wing_l", 0.0, fold + flap)
        add("wing_r", 0.0, -(fold + flap))
    if "tail" in joints:
        add("tail", math.sin(t * 0.77 + 0.4) * 0.10, math.sin(t * 0.52) * 0.05)
    if "tail2" in joints:
        add("tail2", math.sin(t * 0.77 - 0.2) * 0.12, math.sin(t * 0.61) * 0.06)
    return jp, bob, line


def aabb(ch, keys, lines, t):
    jp, bob, _ = pose(ch["id"], ch["joints"], keys, lines, t)
    ax, az, ay, yaw = actor_pos(keys, t)
    mn = [1e9] * 3
    mx = [-1e9] * 3
    for p in ch["parts"]:
        jx, jz = jp.get(p["j"], (0.0, 0.0))
        rel = rot(p["rel"], jx, 0.0, jz)
        loc = (p["pivot"][0] + rel[0], p["pivot"][1] + rel[1], p["pivot"][2] + rel[2])
        w = rot(loc, 0.0, yaw, 0.0)
        c = (ax + w[0], ay + bob + w[1], az + w[2])
        e = [0.0, 0.0, 0.0]
        for k in range(3):
            axis = tuple(1.0 if i == k else 0.0 for i in range(3))
            col = rot(axis, jx, yaw, jz)
            h = p["half"][k]
            for i in range(3):
                e[i] += abs(col[i]) * h
        for i in range(3):
            mn[i] = min(mn[i], c[i] - e[i])
            mx[i] = max(mx[i], c[i] + e[i])
    return mn, mx, ay


def props():
    """mirror of build_set() in luanti/skit/init.lua: only the clutter the
    engine registers for the clearance check (the hen may sit on the egg)"""
    out = []

    def add(dx, dy, dz, skip=()):
        out.append(([dx, dy, dz], [dx + 1, dy + 1, dz + 1], set(skip)))

    for dx in range(0, 2):
        for dz in range(0, 2):
            add(dx, 0, dz, ("bramble",))
            add(dx, 1, dz, ("bramble",))
    add(2, 0, -3, ("bramble",))
    add(-7, 0, 3); add(-7, 1, 3); add(-8, 0, 3)
    add(5, 0, 4); add(5, 1, 4); add(6, 0, 4); add(6, 0, 5)
    for dx in range(8, 11):
        for dz in range(-6, -3):
            if dx in (8, 10) or dz in (-6, -4):
                add(dx, 0, dz)
    for dx in range(7, 12):
        for dz in range(-7, -2):
            add(dx, 3, dz)
    for dx in (-8, -7, -6):
        for dz in (-6, -4):
            add(dx, 0, dz)
    add(-8, 0, -5); add(-6, 0, -5)
    add(-7, 1, -5); add(-7, 2, -5); add(-7, 3, -5)
    for dy in range(0, 4):
        add(-4, dy, -11)
        add(7, dy, -9)
    for tx, tz in ((-11, -4), (10, -10)):
        for dy in range(0, 4):
            add(tx, dy, tz)
        for dx in range(-1, 2):
            for dz in range(-1, 2):
                for dy in (4, 5):
                    add(tx + dx, dy, tz + dz)
    return out


def gap(a, b):
    return max(max(b[0][i] - a[1][i], a[0][i] - b[1][i]) for i in range(3))


def main():
    cast_path = sys.argv[1] if len(sys.argv) > 1 else "luanti/skit/cast.lua"
    chars = parse_cast(cast_path)
    block = parse_block("luanti/skit/init.lua")
    lines = parse_lines("luanti/skit/lines.lua")
    for cid in block:
        if cid not in chars:
            raise SystemExit("blocking for unknown character " + cid)
        chars[cid]["id"] = cid
    ids = [c for c in sorted(block) if c in chars]
    print("[check] characters:", ", ".join(ids))
    print("[check] %d boxes, %d lines of dialogue, %d s of film"
          % (sum(len(chars[c]["parts"]) for c in ids), len(lines), int(DUR)))

    scenery = props()
    print("[check] %d pieces of scenery registered" % len(scenery))
    worst, worst_at, clashes = 99.0, 0.0, 0
    steps = int(DUR / STEP)
    for s in range(steps + 1):
        t = s * STEP
        boxes = {}
        hidden = {}
        for c in ids:
            mn, mx, ay = aabb(chars[c], block[c], lines, t)
            boxes[c] = (mn, mx)
            hidden[c] = ay < -5.0
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if hidden[a] and hidden[b]:
                    continue
                g = gap(boxes[a], boxes[b])
                if g < MARGIN:
                    clashes += 1
                    if clashes <= 10:
                        print("[check] CLASH %s/%s t=%.2f gap=%.2f" % (a, b, t, g))
                if g < worst:
                    worst, worst_at = g, t
        for i, a in enumerate(ids):
            if boxes[a][0][1] < -5:
                continue
            for pmin, pmax, skip in scenery:
                if a in skip:
                    continue
                g = gap(boxes[a], (pmin, pmax))
                if g < MARGIN:
                    clashes += 1
                    if clashes <= 10:
                        print("[check] CLASH %s/scenery t=%.2f gap=%.2f at %s"
                              % (a, t, g, pmin))
                if g < worst:
                    worst, worst_at = g, t
    print("[check] tightest gap %.2f blocks at t=%.2f, clashes=%d" % (worst, worst_at, clashes))
    if clashes:
        print("[check] FAIL - spread the blocking (scenery is checked in the engine)")
        return 1
    print("[check] OK - nothing intersects (scenery is checked in the engine)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
