#!/usr/bin/env python3
"""Pre-flight for the blocking: no body may ever pass through another body or
through the scenery.  Mirrors the maths in luanti/skit/init.lua so a bad
placement is caught here, in a second, instead of after a 13 minute shoot.

    python3 tools/blocking_check.py luanti/skit/cast.lua
"""
import math
import re
import sys

MARGIN = 0.25


def parse_cast(path):
    src = open(path, encoding="utf-8").read()
    chars = {}
    for blk in re.finditer(r'\{id = "(\w+)", height = ([\d.]+), joints = \{(.*?)\n  \},'
                           r' parts = \{(.*?)\n  \}\},', src, re.S):
        cid, h, joints_s, parts_s = blk.groups()
        joints = {m.group(1): [float(m.group(i)) for i in (2, 3, 4)]
                  for m in re.finditer(r'(\w+) = \{([-\d.]+), ([-\d.]+), ([-\d.]+)\}', joints_s)}
        parts = []
        for m in re.finditer(r'\{n = "(\w+)", j = "(\w+)", m = "\w+", f = (?:nil|"\w+"),\s*'
                             r'a = \{([-\d.]+), ([-\d.]+), ([-\d.]+)\}, '
                             r'b = \{([-\d.]+), ([-\d.]+), ([-\d.]+)\}\}', parts_s):
            parts.append((m.group(1), m.group(2),
                          [float(m.group(i)) for i in (3, 4, 5)],
                          [float(m.group(i)) for i in (6, 7, 8)]))
        chars[cid] = {"h": float(h), "joints": joints, "parts": parts}
    return chars


def smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    return a + (b - a) * u


def rotx(v, p):
    c, s = math.cos(p), math.sin(p)
    return [v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c]


def roty(v, a):
    c, s = math.cos(a), math.sin(a)
    return [v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c]


def pose(a, t):
    spec = a["spec"]
    moving = False
    if spec.get("walk"):
        w = spec["walk"]
        u = smooth((t - w["t0"]) / max(1e-3, w["t1"] - w["t0"]))
        moving = w["t0"] <= t <= w["t1"]
        a["x"] = lerp(w["from"][0], w["to"][0], u)
        a["z"] = lerp(w["from"][1], w["to"][1], u)
    look = spec["faces"][0][1]
    for k in spec["faces"]:
        if t >= k[0]:
            look = k[1]
    dx, dz = look[0] - a["x"], look[2] - a["z"]
    if moving:
        w = spec["walk"]
        dx, dz = w["to"][0] - w["from"][0], w["to"][1] - w["from"][1]
    if abs(dx) + abs(dz) > 1e-4:
        a["yaw"] = math.atan2(-dx, -dz)
    if spec.get("sway") and not moving:
        a["yaw"] += math.sin(t * 0.7) * spec["sway"]
    jp = {"head": 0.0, "arm_l": 0.0, "arm_r": 0.0, "leg_l": 0.0, "leg_r": 0.0}
    bob = 0.0
    if moving:
        sw = math.sin(t * 8.6)
        jp["leg_l"] = 0.62 * sw
        jp["leg_r"] = -0.62 * sw
        jp["arm_l"] = -0.55 * sw
        jp["arm_r"] = 0.55 * sw
        jp["head"] = 0.05 * math.sin(t * 4.3)
        bob = 0.035 * abs(sw)
    else:
        idle = math.sin(t * 1.4) * 0.05
        jp["arm_l"] = idle
        jp["arm_r"] = -idle
        jp["head"] = math.sin(t * 0.8) * 0.04
    lift = spec.get("lift")
    if lift:
        w = 0.0
        if lift["t0"] < t < lift["t3"]:
            if t < lift["t1"]:
                w = smooth((t - lift["t0"]) / (lift["t1"] - lift["t0"]))
            elif t > lift["t2"]:
                w = 1.0 - smooth((t - lift["t2"]) / (lift["t3"] - lift["t2"]))
            else:
                w = 1.0
        jp[lift["joint"]] += w * lift["angle"]
    return jp, bob


def aabb(actor, cast, t):
    cid = actor["spec"]["id"]
    c = cast[cid]
    jp, bob = pose(actor, t)
    x, z = actor["x"], actor["z"]
    ca, sa = math.cos(actor["yaw"]), math.sin(actor["yaw"])
    mn = [1e9] * 3
    mx = [-1e9] * 3
    for _n, j, a, b in c["parts"]:
        ctr = [(a[i] + b[i]) / 2.0 for i in range(3)]
        h = [(b[i] - a[i]) / 2.0 for i in range(3)]
        pv = c["joints"][j]
        p = jp.get(j, 0.0)
        r = rotx([ctr[i] - pv[i] for i in range(3)], p)
        w = roty([pv[i] + r[i] for i in range(3)], actor["yaw"])
        wc = [x + w[0], bob + w[1], z + w[2]]
        cp, sp = math.cos(p), math.sin(p)
        ext = [abs(ca) * h[0] + abs(sa * sp) * h[1] + abs(sa * cp) * h[2],
               abs(cp) * h[1] + abs(sp) * h[2],
               abs(sa) * h[0] + abs(ca * sp) * h[1] + abs(ca * cp) * h[2]]
        for i in range(3):
            mn[i] = min(mn[i], wc[i] - ext[i])
            mx[i] = max(mx[i], wc[i] + ext[i])
    return mn, mx


def gap(A, B):
    return max(max(B[0][i] - A[1][i], A[0][i] - B[1][i]) for i in range(3))


# ------------------------------------------------------------------ blocking
SHOW = [
    {"id": "knight", "walk": {"t0": 0.8, "t1": 3.6, "from": [0.5, 3.4], "to": [0.7, 0.7]},
     "faces": [[0.0, [0.4, 1.3, -6.0]], [3.8, [-2.2, 1.2, -0.6]], [17.2, [0.2, 1.2, -6.0]]],
     "lift": {"t0": 12.4, "t1": 12.9, "t2": 16.2, "t3": 16.7, "joint": "arm_r", "angle": -2.0}},
    {"id": "mage", "stand": [-2.2, -0.6], "faces": [[0.0, [0.9, 1.4, 0.5]]], "sway": 0.05},
    {"id": "captain", "stand": [2.6, 2.2],
     "faces": [[0.0, [0.4, 1.4, -6.0]], [4.0, [0.9, 1.3, 0.5]]]},
    {"id": "archer", "stand": [-2.6, 2.2],
     "faces": [[0.0, [0.4, 1.3, -4.0]], [4.0, [-2.2, 1.3, -0.6]]]},
]
# scenery the clearance check knows about (world coords, origin at the courtyard)
PROPS = []
for (dx, dz, dy) in [(-6, 3, 0), (-6, 3, 1), (-7, 3, 0), (5, 3, 0), (5, 3, 1), (6, 3, 0),
                     (-6, 6, 0), (6, 6, 0)]:
    PROPS.append(([dx, dy, dz], [dx + 1, dy + 1, dz + 1]))


def main():
    cast = parse_cast(sys.argv[1] if len(sys.argv) > 1 else "luanti/skit/cast.lua")
    actors = []
    for spec in SHOW:
        start = spec["walk"]["from"] if spec.get("walk") else spec["stand"]
        actors.append({"spec": spec, "x": start[0], "z": start[1], "yaw": 0.0})
    worst, at, bad = 99.0, 0.0, 0
    t = 0.0
    while t <= 24.001:
        boxes = [aabb(a, cast, t) for a in actors]
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                g = gap(boxes[i], boxes[j])
                if g < worst:
                    worst, at = g, t
                if g < MARGIN:
                    bad += 1
                    print("  CLASH %s/%s t=%.2f gap=%.2f"
                          % (SHOW[i]["id"], SHOW[j]["id"], t, g))
            for pr in PROPS:
                g = gap(boxes[i], (pr[0], pr[1]))
                if g < worst:
                    worst, at = g, t
                if g < MARGIN:
                    bad += 1
                    print("  CLASH %s/scenery t=%.2f gap=%.2f" % (SHOW[i]["id"], t, g))
        t += 0.25
    print("min gap %.2f at t=%.2f   clashes=%d   %s"
          % (worst, at, bad, "OK" if bad == 0 else "BAD"))
    raise SystemExit(0 if bad == 0 else 1)


if __name__ == "__main__":
    main()
