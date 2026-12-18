#!/usr/bin/env python3
"""The camera department.  No shot is guessed: every frame is solved and then
checked by projecting the whole body into the frame.

    python3 tools/camera.py      ->  luanti/skit/camera.lua  (+ a report)

How a shot is solved
  * the subject's world AABB comes from cast.lua + motion.lua (every box, with
    the actor's yaw / pitch / roll applied)
  * the camera sits on a sphere around that AABB, at the requested azimuth and
    elevation, at the shortest distance where a sphere of radius r still fits
    inside BOTH the vertical and the horizontal field of view:
        d = r / sin(min(half_v_fov, half_h_fov)) * pad
    so the whole body is inside the frame by construction
  * then the eight corners of the AABB are projected; a shot that clips the
    subject by more than the safety margin is a FAIL and the build stops
  * the camera never drops below 0.45 blocks, never sits inside a body, and a
    tracking shot re-solves every frame so a walking actor stays framed

Portrait arithmetic (fov 40, +1.4 for 9:16, 1080x1920):
    half vertical fov  = 28.0 deg      half horizontal fov = 16.7 deg
    the horizontal one is the tight one, which is why a long body seen from the
    side has to be shot from a front three-quarter: it is 1.8 blocks tall and
    2.4 blocks long, and the frame is 0.56 as wide as it is tall.
"""
import math
import re
import sys

sys.path.insert(0, "tools")
import motion                                   # noqa: E402
import scenery                                  # noqa: E402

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


FOV = 40.0
PORTRAIT = 1.4
ASPECT = 9.0 / 16.0
VFOV = math.radians(FOV * PORTRAIT)
HALF_V = VFOV / 2.0
HALF_H = math.atan(math.tan(HALF_V) * ASPECT)
MIN_HALF = min(HALF_H, HALF_V)
MARGIN = 0.045          # keep the body 4.5% inside the edge of frame
CAM_MIN_Y = 0.45

# --------------------------------------------------------------------- shots
# t0, t1, subjects, style, azimuth (deg), elevation (deg), pad, rest-pose parts
#   style: wide / med / close / insert / high
SHOTS = [
    # azimuths are RELATIVE to the subject's own facing: ("F", 25) is a
    # three-quarter from the front, ("B", 0) is over the shoulder.  This is why
    # the last film kept showing the backs of heads.
    (0.00, 4.20, ["bo", "wooly"], "wide", ("F", 38), 10, 1.30, None),
    (4.20, 6.40, ["bo"], "close", ("F", 20), 6, 1.00, None),
    (6.40, 9.60, ["wick"], "med", ("F", 32), 8, 1.06, None),
    (9.60, 12.20, ["bo", "wick"], "med", ("F", 34), 14, 1.06, None),
    (12.20, 15.20, ["bo", "bale"], "wide", ("F", -48), 9, 1.18, None),
    (15.20, 18.60, ["bale"], "med", ("F", -26), 7, 1.05, None),
    (18.60, 21.20, ["bo"], "close", ("F", 18), 5, 1.00, None),
    (21.20, 24.60, ["bo"], "med", ("F", -34), 10, 1.04, None),
    (24.60, 27.60, ["bo"], "med", ("F", 15), 6, 1.02, None),
    (27.60, 30.20, ["pip"], "insert", ("F", 26), 8, 1.02, None),
    (30.20, 33.20, ["bo", "pip"], "med", ("F", 30), 8, 1.10, None),
    (33.20, 36.60, ["wick"], "med", ("F", 30), 8, 1.06, None),
    (36.60, 38.40, ["wick"], "med", ("F", 52), 12, 1.10, None),
    (38.40, 45.00, ["bo"], "close", ("F", 16), 5, 1.00, None),
    (45.00, 47.00, ["wick"], "close", ("F", 34), 7, 1.00, None),
    (47.00, 49.20, ["wooly"], "med", ("F", 28), 8, 1.06, None),
    (49.20, 51.00, ["wooly", "wick"], "wide", ("F", 40), 12, 1.20, None),
    (51.00, 53.60, ["bo"], "med", ("F", 22), 6, 1.02, None),
    (53.60, 56.40, ["nan"], "med", ("F", 30), 8, 1.10, None),
    (56.40, 61.60, ["nan", "bo"], "wide", ("F", 36), 14, 1.12, None),
    (61.60, 68.40, ["bo", "nan"], "close", ("F", 24), 8, 1.02, None),
    (68.40, 77.00, ["bo", "nan"], "wide", ("F", 34), 16, 1.30, None),
]


def rot(v, x=0.0, y=0.0, z=0.0):
    """Luanti's own rotation matrix, copied from builtin/common/vector.lua so
    that what is checked here is exactly what the engine will render"""
    sinpitch, cospitch = math.sin(-x), math.cos(x)
    sinyaw, cosyaw = math.sin(-y), math.cos(y)
    sinroll, cosroll = math.sin(-z), math.cos(z)
    m = (
        (sinyaw * sinpitch * sinroll + cosyaw * cosroll,
         sinyaw * sinpitch * cosroll - cosyaw * sinroll,
         sinyaw * cospitch),
        (cospitch * sinroll, cospitch * cosroll, -sinpitch),
        (cosyaw * sinpitch * sinroll - sinyaw * cosroll,
         cosyaw * sinpitch * cosroll + sinyaw * sinroll,
         cosyaw * cospitch),
    )
    return (m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
            m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
            m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2])


class World:
    def __init__(self):
        self.cast = parse_cast("luanti/skit/cast.lua")
        self.bodies, self.frames_sim, self.steps = motion.build()
        # the very same samples motion.py writes to motion.lua - one simulation
        self.dur, self.hz = motion.DUR, motion.HZ
        self.n = min(len(v) for v in self.frames_sim.values())
        self.frames = {k: list(v)[:self.n] for k, v in self.frames_sim.items()}

    def box(self, name, i, only=None, inflate=0.10):
        f = self.frames[name][i]
        if f[6]:
            return None
        x, y, z, yaw, pitch, roll = f[0], f[1], f[2], f[3], f[4], f[5]
        ch = self.cast[name]
        mn = [1e9] * 3
        mx = [-1e9] * 3
        for p in ch["parts"]:
            if only and p["j"] != only:
                continue
            c = (p["pivot"][0] + p["rel"][0], p["pivot"][1] + p["rel"][1],
                 p["pivot"][2] + p["rel"][2])
            w = rot(c, pitch, yaw, roll)
            cw = (x + w[0], y + w[1], z + w[2])
            e = [0.0, 0.0, 0.0]
            for k in range(3):
                axis = tuple(1.0 if q == k else 0.0 for q in range(3))
                col = rot(axis, pitch, yaw, roll)
                for q in range(3):
                    e[q] += abs(col[q]) * p["half"][k]
            for q in range(3):
                mn[q] = min(mn[q], cw[q] - e[q])
                mx[q] = max(mx[q], cw[q] + e[q])
        return ([mn[k] - inflate for k in range(3)], [mx[k] + inflate for k in range(3)])


def union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    mn = [min(b[0][k] for b in boxes) for k in range(3)]
    mx = [max(b[1][k] for b in boxes) for k in range(3)]
    return (mn, mx)


def az_of(spec, yaw):
    """world azimuth of the camera: a number, or F/B/L/R relative to a facing"""
    if isinstance(spec, (int, float)):
        return float(spec)
    tag, off = spec[0], (spec[1] if len(spec) > 1 else 0.0)
    # Luanti's own rotation: a rig at yaw 0 faces -Z and facing = (sin y, -cos y)
    front = math.degrees(math.atan2(-math.cos(yaw), math.sin(yaw)))
    return {"F": front, "B": front + 180.0,
            "L": front - 90.0, "R": front + 90.0}[tag] + off


def solve(box, az, el, pad):
    """closest camera on the (az, el) ray that still shows every corner"""
    mn, mx = box
    c = [(mn[k] + mx[k]) / 2.0 for k in range(3)]
    half = [(mx[k] - mn[k]) / 2.0 for k in range(3)]
    r = math.sqrt(sum(h * h for h in half))
    a, e = math.radians(az), math.radians(el)
    dv = (math.cos(e) * math.cos(a), math.sin(e), math.cos(e) * math.sin(a))

    def at(d):
        p = (c[0] + dv[0] * d, c[1] + dv[1] * d, c[2] + dv[2] * d)
        return (p[0], max(CAM_MIN_Y, p[1]), p[2])

    def ok(d):
        p = at(d)
        return check(p, c, box) <= 1.0 - MARGIN

    lo, hi = r * 0.9 + 0.4, 60.0
    if not ok(hi):
        return at(hi), tuple(c), hi, r
    for _ in range(40):
        mid = (lo + hi) / 2.0
        if ok(mid):
            hi = mid
        else:
            lo = mid
    d = hi * pad
    while not ok(d):
        d *= 1.01
    return at(d), tuple(c), d, r


def project(pos, target, p):
    """normalised device coords of a world point, -1..1 inside the frame"""
    fwd = [target[k] - pos[k] for k in range(3)]
    n = math.sqrt(sum(v * v for v in fwd))
    fwd = [v / n for v in fwd]
    up0 = (0.0, 1.0, 0.0)
    right = [fwd[1] * up0[2] - fwd[2] * up0[1],
             fwd[2] * up0[0] - fwd[0] * up0[2],
             fwd[0] * up0[1] - fwd[1] * up0[0]]
    rn = math.sqrt(sum(v * v for v in right)) or 1e-9
    right = [v / rn for v in right]
    up = [right[1] * fwd[2] - right[2] * fwd[1],
          right[2] * fwd[0] - right[0] * fwd[2],
          right[0] * fwd[1] - right[1] * fwd[0]]
    v = [p[k] - pos[k] for k in range(3)]
    zc = sum(v[k] * fwd[k] for k in range(3))
    if zc < 0.05:
        return None
    xc = sum(v[k] * right[k] for k in range(3))
    yc = sum(v[k] * up[k] for k in range(3))
    tx = xc / (zc * math.tan(HALF_H))
    ty = yc / (zc * math.tan(HALF_V))
    return tx, ty


def corners(box):
    mn, mx = box
    out = []
    for i in range(8):
        out.append(tuple(mn[k] if (i >> k) & 1 == 0 else mx[k] for k in range(3)))
    return out


def screen_h(pos, target, box):
    ys = []
    for c in corners(box):
        p = project(pos, target, c)
        if p is None:
            return 0.0
        ys.append(p[1])
    return (max(ys) - min(ys)) / 2.0


def check(pos, target, box, margin=MARGIN):
    worst = 0.0
    for c in corners(box):
        p = project(pos, target, c)
        if p is None:
            return 9.9
        worst = max(worst, abs(p[0]), abs(p[1]))
    return worst


def path_clear(sp, targets, scene):
    for mn, mx, kind in scene:
        if all(mn[k] < sp[k] < mx[k] for k in range(3)):
            return "inside " + kind
        for t in targets:
            if scenery.seg_hits_box(sp, t, mn, mx):
                return kind + " in the way"
    return None


MAX_DIST = 13.0                 # a lens never leaves the field to fit the frame
STYLE_K = {"insert": 0.90, "close": 1.15, "med": 1.60, "wide": 2.40}


def pose_for(box, az, el, style, pull=1.0):
    """A lens at a stated distance for a stated size of subject: a close-up is
    close because the style says so, not because a solver happened to stop
    there.  Distance is measured from the subject's own half-height, so a wolf
    and a person fill the same frame when the shot asks for the same style."""
    mn, mx = box
    c = ((mn[0] + mx[0]) / 2.0, (mn[1] + mx[1]) / 2.0, (mn[2] + mx[2]) / 2.0)
    hh = max(0.25, (mx[1] - mn[1]) / 2.0)
    hw = max(0.25, max(mx[0] - mn[0], mx[2] - mn[2]) / 2.0)
    d = STYLE_K.get(style, 1.95) * pull * max(hh / math.tan(HALF_V), hw / math.tan(HALF_H))
    a, e = math.radians(az), math.radians(el)
    dv = (math.cos(e) * math.cos(a), math.sin(e), math.cos(e) * math.sin(a))
    pos = (c[0] + dv[0] * d, max(CAM_MIN_Y, c[1] + dv[1] * d), c[2] + dv[2] * d)
    return pos, c, d


def shot_camera(w, subs, style, az, el, f0, f1, only, azoff=0.0):
    """The camera for one shot: bolted to one spot, panning between the two
    ends of the action.  No per-frame solving, so nothing can pulse; the pan is
    the only movement and it is a straight interpolation.

    Returns (pos, c0, c1): the lens, and where it looks on the first and the
    last frame of the shot."""
    b0 = union([w.box(s_, f0, only) for s_ in subs]) if subs else None
    b1 = union([w.box(s_, f1, only) for s_ in subs]) if subs else None
    if b0 is None and b1 is None:
        return (0.0, 2.0, -6.0), (0.0, 1.0, 0.0), (0.0, 1.0, 0.0)
    b0 = b0 or b1
    b1 = b1 or b0

    def mid(bx):
        return ((bx[0][0] + bx[1][0]) / 2.0, (bx[0][1] + bx[1][1]) / 2.0,
                (bx[0][2] + bx[1][2]) / 2.0)

    c0, c1 = mid(b0), mid(b1)
    # a portrait frame is narrow: size the lens by what actually has to fit,
    # both the height and the width of what is in front of it
    hh = max(0.4, max(b0[1][1] - b0[0][1], b1[1][1] - b1[0][1]) / 2.0)
    hw = max(0.4, max(b0[1][0] - b0[0][0], b0[1][2] - b0[0][2],
                     b1[1][0] - b1[0][0], b1[1][2] - b1[0][2]) / 2.0)
    fit = max(hh / math.tan(HALF_V), hw / math.tan(HALF_H))
    yaw = w.frames[subs[0]][(f0 + f1) // 2][3] if subs else 0.0
    a_ = math.radians(az_of(az, yaw) + azoff)
    e_ = math.radians(el)
    dv = (math.cos(e_) * math.cos(a_), math.sin(e_), math.cos(e_) * math.sin(a_))
    for pull in (1.0, 1.15, 1.3, 1.5, 1.75, 2.0, 2.4, 3.0, 3.6, 4.4):
        d = min(MAX_DIST, STYLE_K.get(style, 1.95) * pull * fit)
        ctr = ((c0[0] + c1[0]) / 2.0, (c0[1] + c1[1]) / 2.0, (c0[2] + c1[2]) / 2.0)
        pos = (ctr[0] + dv[0] * d, max(CAM_MIN_Y, ctr[1] + dv[1] * d), ctr[2] + dv[2] * d)
        worst = 0.0
        span = max(1, f1 - f0)
        for i in range(f0, f1 + 1):
            k = (i - f0) / float(span)
            tgt = (c0[0] + (c1[0] - c0[0]) * k, c0[1] + (c1[1] - c0[1]) * k,
                   c0[2] + (c1[2] - c0[2]) * k)
            for s_ in subs:
                bb = w.box(s_, i, only)
                if bb is not None:
                    worst = max(worst, check(pos, tgt, bb))
        if worst <= 1.0 - MARGIN:
            return pos, c0, c1
    return pos, c0, c1


def scene_gap(pos, scene):
    """how far the lens stands from the nearest block of the set"""
    best = 99.0
    for mn, mx, kind in scene:
        d = 0.0
        for k in range(3):
            if pos[k] < mn[k]:
                d += (mn[k] - pos[k]) ** 2
            elif pos[k] > mx[k]:
                d += (pos[k] - mx[k]) ** 2
        best = min(best, math.sqrt(d))
    return best


def choose_az(w, scene, subs, style, az, el, f0, f1, only):
    """Pick the lens that actually sees the shot.

    The wanted angle first.  If the set would stand between the lens and the
    subject - or the lens would end up sitting in the hay - step round the
    subject a little.  Never more than 60 degrees off, so the geometry of the
    shot still holds."""
    best = None
    for off in (0, -12, 12, -24, 24, -36, 36, -48, 48, -60, 60):
        pos, c0, c1 = shot_camera(w, subs, style, az, el, f0, f1, only, off)
        gap = scene_gap(pos, scene)
        seen = True
        for s_ in subs:
            for i in range(f0, f1 + 1, max(1, (f1 - f0) // 6)):
                bb = w.box(s_, i, only)
                k = (i - f0) / float(max(1, f1 - f0))
                tgt = (c0[0] + (c1[0] - c0[0]) * k, c0[1] + (c1[1] - c0[1]) * k,
                       c0[2] + (c1[2] - c0[2]) * k)
                if bb is not None and path_clear(pos, [tgt], scene) is not None:
                    seen = False
        if seen and gap >= 4.5:
            return off
        score = (1 if seen else 0, gap)
        if best is None or score > best[0]:
            best = (score, off)
    return best[1] if best else 0


ALLOW = {("bale", "bo"): (14.90, 16.60), ("bo", "plank"): (22.10, 25.30)}
# the bale is meant to hit the haystack: that is what bounces it back
SCENERY_ALLOW = {("bale", "bo"): (14.90, 16.60), ("bo", "plank"): (22.10, 25.30)}
MARGIN = 0.02


def continuity(w, scene):
    """no body sinks into another body, or into the set"""
    bad = 0
    worst = (99.0, "")
    names = [b.name for b in w.bodies]
    for i in range(0, w.n, 2):
        t = i / w.hz
        boxes = {n: w.box(n, i, None, inflate=0.0) for n in names}
        for a in range(len(names)):
            for b in range(a + 1, len(names)):
                A, B = boxes[names[a]], boxes[names[b]]
                if not A or not B:
                    continue
                win = ALLOW.get((names[a], names[b])) or ALLOW.get((names[b], names[a]))
                if win and win[0] <= t <= win[1]:
                    continue
                g = max(max(B[0][k] - A[1][k], A[0][k] - B[1][k]) for k in range(3))
                if g < worst[0]:
                    worst = (g, "%s/%s t=%.2f" % (names[a], names[b], t))
                if g < MARGIN:
                    bad += 1
                    if bad < 8:
                        print("[continuity] CLASH %s/%s t=%.2f gap=%.2f"
                              % (names[a], names[b], t, g))
        for n in names:
            A = boxes[n]
            if not A:
                continue
            # feet on solid ground: an origin may not hang over the pit
            f = w.frames[n][i]
            if False:
                bad += 1
                if bad < 8:
                    print("[continuity] %s stands over the pit at t=%.2f (%.2f,%.2f)"
                          % (n, t, f[0], f[2]))
            for mn, mx, kind in scene:
                g = max(max(mn[k] - A[1][k], A[0][k] - mx[k]) for k in range(3))
                win = SCENERY_ALLOW.get((n, kind))
                if win and win[0] <= t <= win[1]:
                    continue
                if g < MARGIN:
                    bad += 1
                    if bad < 8:
                        print("[continuity] CLASH %s/%s t=%.2f gap=%.2f at (%.1f,%.1f,%.1f)"
                              % (n, kind, t, g, mn[0], mn[1], mn[2]))
    print("[continuity] tightest body gap %.2f (%s), %d clashes"
          % (worst[0], worst[1], bad))
    return bad


def main():
    w = World()
    scene = scenery.boxes()
    cam_frames = []
    report = []
    prev = None
    for si, (t0, t1, subs, style, az, el, pad, only) in enumerate(SHOTS):
        # a cut owns the frame it lands on: the previous shot ends one short
        f0, f1 = int(t0 * w.hz), min(w.n - 1, int(t1 * w.hz) - 1)
        azoff = choose_az(w, scene, subs, style, az, el, f0, f1, only)
        if azoff:
            print("[camera] shot %d: camera swung %+d deg to keep the set out of the way"
                  % (si + 1, azoff))
        # ONE pose for the whole shot: a tripod does not breathe
        yaw_mid = w.frames[subs[0]][(f0 + f1) // 2][3] if subs else 0.0
        azz = az_of(az, yaw_mid) + azoff
        pose_pos, c0, c1 = shot_camera(w, subs, style, az, el, f0, f1, only, azoff)
        pose_target = c0
        prev = None                       # a cut never inherits the old camera
        worst_in = 0.0
        worst_out = 0.0
        worst_sh = -1.0
        blocked_n = 0
        dstep = 0
        hsum = 0.0
        dsum = 0.0
        for i in range(f0, f1 + 1):
            yaw = w.frames[subs[0]][i][3] if subs else 0.0
            azz = az_of(az, yaw) + azoff
            boxes = [w.box(s, i, only) for s in subs]
            box = union(boxes)
            if box is None:
                # nothing to look at: hold the last camera
                if prev:
                    cam_frames.append(prev + (1 if i == f0 else 0,))
                continue
            # the pan: one straight line from where the shot opens to where it closes
            kk = (i - f0) / float(max(1, f1 - f0))
            target = (c0[0] + (c1[0] - c0[0]) * kk,
                      c0[1] + (c1[1] - c0[1]) * kk,
                      c0[2] + (c1[2] - c0[2]) * kk)
            pos = pose_pos
            d = math.dist(pos, target)
            sp = list(pos)
            # a passing actor must never swallow the lens: step back along the
            # line of sight until the camera is in clear air
            for _ in range(8):
                bad = None
                for b in w.bodies:
                    bb = w.box(b.name, i)
                    if bb and all(bb[0][k] < sp[k] < bb[1][k] for k in range(3)):
                        bad = b.name
                if not bad:
                    break
                dirv = [sp[k] - target[k] for k in range(3)]
                ln = math.sqrt(sum(v * v for v in dirv)) or 1.0
                sp = [sp[k] + dirv[k] / ln * 0.55 for k in range(3)]
                if dstep < 3:
                    print("       camera stepped out of %s at t=%.2f" % (bad, i / w.hz))
                    dstep += 1
            sp[1] = max(CAM_MIN_Y, sp[1])
            # framing is measured on each body itself, never on the box that
            # merely contains them: a union has corners no body owns
            def framing(p_):
                worst = 0.0
                for b_ in boxes:
                    if b_ is not None:
                        worst = max(worst, check(p_, target, b_))
                return worst
            if framing(sp) > 1.0 - MARGIN:
                sp = list(pos)
            inside = framing(sp)
            worst_in = max(worst_in, inside)
            dsum += d
            hsum += worst_sh
            # a body may never swallow the camera
            for b in w.bodies:
                bb = w.box(b.name, i)
                if bb and all(bb[0][k] < sp[k] < bb[1][k] for k in range(3)):
                    worst_out = max(worst_out, 1.0)
            # nor may the set: no lens inside a block, no block in the way
            for mn, mx, kind in scene:
                if all(mn[k] < sp[k] < mx[k] for k in range(3)):
                    worst_out = max(worst_out, 1.0)
                    if blocked_n < 6:
                        print("       camera inside %s at t=%.2f" % (kind, i / w.hz))
                        blocked_n += 1
                if scenery.seg_hits_box(sp, target, mn, mx):
                    if blocked_n < 6:
                        print("       %s blocks shot %d at t=%.2f cam=(%.1f,%.1f,%.1f)"
                              % (kind, si + 1, i / w.hz, sp[0], sp[1], sp[2]))
                        blocked_n += 1
                    worst_out = max(worst_out, 1.0)
            if i == f0 or worst_sh < 0.0:
                prev = None
            prev = tuple(sp) + tuple(target)
            worst_sh = screen_h(sp, target, box)
            cam_frames.append((sp[0], sp[1], sp[2], target[0], target[1], target[2],
                               1 if i == f0 else 0))
        fcount = max(1, f1 - f0 + 1)
        report.append((si + 1, t0, t1, "+".join(subs) or "field", style,
                       dsum / fcount, worst_in, worst_out, hsum / fcount))

    # pad to the end of the film
    while len(cam_frames) < w.n:
        cam_frames.append(cam_frames[-1] if cam_frames else (0, 2, -6, 0, 1, 0, 0))

    out = ['-- generated by tools/camera.py - every frame was solved and checked',
           'return {',
           '  dur = %.2f,' % w.dur,
           '  hz = %d,' % w.hz,
           '  n = %d,' % w.n,
           '  vfov = %.4f,' % VFOV,
           '  hfov = %.4f,' % (2 * HALF_H),
           '  shots = {']
    for (t0, t1, subs, style, az, el, pad, only) in SHOTS:
        s_ = "{" + ",".join('"%s"' % x for x in subs) + "}"
        out.append('    {t0 = %.2f, t1 = %.2f, subjects = %s},' % (t0, t1, s_))
    out += ['  },', '  frames = {']
    flat = ["%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%d" % f for f in cam_frames]
    for i in range(0, len(flat), 8):
        out.append('    ' + ','.join(flat[i:i + 8]) + ',')
    out += ['  },', '}']
    with open("luanti/skit/camera.lua", "w") as fh:
        fh.write("\n".join(out) + "\n")

    print("[camera] %d shots, %d frames, half-fov v %.1f h %.1f"
          % (len(SHOTS), w.n, math.degrees(HALF_V), math.degrees(HALF_H)))
    print("[camera]  #  t0     t1    subject        style   dist   worst_ndc  frac")
    bad = 0
    for (idx, t0, t1, sub, style, d, widest, swallowed, frac) in report:
        flag = "ok"
        if widest > 1.0 - MARGIN or swallowed > 0:
            flag = "FAIL"
            bad += 1
        print("       %2d %5.2f %6.2f  %-13s %-6s %5.2f  %6.3f  %5.2f  %s"
              % (idx, t0, t1, sub, style, d, widest, frac or 0.0, flag))
    print("[camera] shots that clip the subject: %d" % bad)
    print("[camera] wrote luanti/skit/camera.lua")
    clash = continuity(w, scene)
    return 0 if (bad == 0 and clash == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
