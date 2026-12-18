#!/usr/bin/env python3
"""The camera we own.

    python3 tools/render.py 0 400 800      -> film/frames/0000.png ...

No engine, no window, no screen capture.  Every frame is drawn here: the same
box rigs, the same physics samples, the same solved camera - but the pixels are
ours.  That removes every reason the last films looked wrong:

  * a skin is a real 64x64 skin, so a face is on the face, boots are on the
    bottom of a leg, and a sleeve ends at the wrist
  * nearest sampling, no mipmaps, no filtering: nothing is ever soft
  * no HUD, no crosshair, no cursor, no fog, no sky shader, no engine quirks
  * the camera is solved once per frame from the same numbers the checks use,
    so a shot that passed the check is the shot that is drawn
"""
import math
import os
import struct
import sys
import time
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import camera as cam
import mkcast
import motion
import scenery

W, H = 1080, 1920
FPS = 30
PPB = 16.0                      # authoring pixels per block

TAN_V = math.tan(cam.HALF_V)
TAN_H = math.tan(cam.HALF_H)

# --------------------------------------------------------------- the skins
def read_png(path):
    data = open(path, "rb").read()
    pos, w, h, raw = 8, 0, 0, b""
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        if tag == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
        elif tag == b"IDAT":
            raw += body
        pos += 12 + n
    raw = zlib.decompress(raw)
    out = np.zeros((h, w, 3), dtype=np.uint8)
    stride = w * 3
    for y in range(h):
        row = raw[y * (stride + 1):(y + 1) * (stride + 1)]
        assert row[0] == 0, "filtered png"
        out[y] = np.frombuffer(row[1:], dtype=np.uint8).reshape(w, 3)
    return out


SKIN = {}
for _n in ("bo", "nan", "wick", "wooly", "pip"):
    SKIN[_n] = read_png("film/skins/%s.png" % _n)


def tile(cid, name):
    """the 16x16 tile this material lives on"""
    order = TILES[cid]
    i = order.index(name) if name in order else 0
    return ((i % 4) * 16, (i // 4) * 16, 16, 16)


TILES = {
    "wick": ["fur", "fur_white", "fur_dark", "collar", "nose", "eye", "paw"],
    "wooly": ["wool", "wool_dark", "skin", "hoof", "eye", "nose"],
    "pip": ["plumage", "plumage_dn", "comb", "beak", "leg", "eye"],
}
FACE_TILE = {"wick": (0, 32), "wooly": (32, 32), "pip": (48, 32)}

# a person's skin is laid out in parts, exactly as the game lays it out
PART_UV = {
    "head": {"+x": (0, 8, 8, 16), "-x": (16, 8, 24, 16), "+y": (8, 0, 16, 8),
             "-y": (16, 0, 24, 8), "+z": (24, 8, 32, 16), "-z": (8, 8, 16, 16)},
    "body": {"+x": (16, 20, 20, 32), "-x": (28, 20, 32, 32), "+y": (20, 16, 28, 20),
             "-y": (28, 16, 36, 20), "+z": (32, 20, 40, 32), "-z": (20, 20, 28, 32)},
    "arm_r": {"+x": (40, 20, 44, 32), "-x": (48, 20, 52, 32), "+y": (44, 16, 48, 20),
              "-y": (48, 16, 52, 20), "+z": (52, 20, 56, 32), "-z": (44, 20, 48, 32)},
    "arm_l": {"+x": (32, 52, 36, 64), "-x": (40, 52, 44, 64), "+y": (36, 48, 40, 52),
              "-y": (40, 48, 44, 52), "+z": (44, 52, 48, 64), "-z": (36, 52, 40, 64)},
    "leg_r": {"+x": (0, 20, 4, 32), "-x": (8, 20, 12, 32), "+y": (4, 16, 8, 20),
              "-y": (8, 16, 12, 20), "+z": (12, 20, 16, 32), "-z": (4, 20, 8, 32)},
    "leg_l": {"+x": (16, 52, 20, 64), "-x": (24, 52, 28, 64), "+y": (20, 48, 24, 52),
              "-y": (24, 48, 28, 52), "+z": (28, 52, 32, 64), "-z": (20, 52, 24, 64)},
}
PART_OF = {
    "head": "head", "torso": "body",
    "arm_la": "arm_l", "arm_ra": "arm_r", "leg_ll": "leg_l", "leg_rr": "leg_r",
}

FACES = [
    ("-z", (1, 0, 4, 5)),
    ("+z", (3, 2, 6, 7)),
    ("+x", (2, 1, 5, 6)),
    ("-x", (0, 3, 7, 4)),
    ("+y", (4, 5, 6, 7)),
    ("-y", (3, 2, 1, 0)),
]
SHADE = {"+y": 1.00, "-y": 0.55, "+x": 0.74, "-x": 0.66, "+z": 0.86, "-z": 0.94}


def corners_of(a, b):
    x0, y0, z0 = a
    x1, y1, z1 = b
    return [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
            (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]


def rig(cid):
    """every box of a character, in blocks, with the skin rect of each face"""
    ch = mkcast.CAST[cid]
    joints = {k: (v[0] / PPB, v[1] / PPB, v[2] / PPB) for k, v in ch["joints"].items()}
    out = []
    for name, joint, mat, frm, to, face in ch["boxes"]:
        a = (frm[0] / PPB, frm[1] / PPB, frm[2] / PPB)
        b = (to[0] / PPB, to[1] / PPB, to[2] / PPB)
        uv = {}
        if cid in ("bo", "nan"):
            part = PART_OF.get(name, "body")
            for f, r in PART_UV[part].items():
                uv[f] = (r[0], r[1], r[2], r[3], cid)
        else:
            t = tile(cid, mat)
            for f, _ in FACES:
                uv[f] = (t[0], t[1], t[0] + 16, t[1] + 16, cid)
            if face and face in FACE_TILE and cid in ("wick", "wooly", "pip"):
                fx, fy = FACE_TILE[cid]
                uv["-z"] = (fx, fy, fx + 16, fy + 16, cid)
        out.append(dict(name=name, joint=joint, pivot=joints.get(joint, (0, 0, 0)),
                        a=a, b=b, uv=uv, mat=mat))
    return out


RIG = {cid: rig(cid) for cid in ("bo", "nan", "wick", "wooly", "pip")}


def mat3(pitch, yaw, roll):
    sp, cp = math.sin(-pitch), math.cos(pitch)
    sy, cy = math.sin(-yaw), math.cos(yaw)
    sr, cr = math.sin(-roll), math.cos(roll)
    return np.array([
        [sy * sp * sr + cy * cr, sy * sp * cr - cy * sr, sy * cp],
        [cp * sr, cp * cr, -sp],
        [cy * sp * sr - sy * cr, cy * sp * cr + sy * sr, cy * cp],
    ], dtype=np.float64)


def swing(cid, state, t, speed):
    """the only animation: arms and legs swing when a body walks"""
    if state != 1:
        ph = 0.0
        amp = 0.0
    else:
        ph = t * (6.0 + 2.0 * min(1.0, speed))
        amp = 0.55 if cid in ("bo", "nan") else 0.42
    s = math.sin(ph) * amp
    return {"arm_l": -s, "arm_r": s, "leg_l": s, "leg_r": -s,
            "fleg_l": -s, "fleg_r": s}


def shadow(buf, view, x, z, r):
    px, pz = x, z
    ys = np.arange(H) + 0.5
    ndc_y = 1.0 - 2.0 * ys / H
    d = (view["fwd"][None, :] + view["up"][None, :] * (ndc_y * TAN_V)[:, None])
    xs = np.arange(W) + 0.5
    ndc_x = 2.0 * xs / W - 1.0
    d = d[:, None, :] + (view["right"][None, None, :] * (ndc_x * TAN_H)[None, :, None])
    with np.errstate(divide="ignore", invalid="ignore"):
        t = -view["pos"][1] / d[:, :, 1]
    ok = (t > 0.2) & np.isfinite(t)
    hx = view["pos"][0] + d[:, :, 0] * np.where(ok, t, 0.0)
    hz = view["pos"][2] + d[:, :, 2] * np.where(ok, t, 0.0)
    m = ok & (((hx - px) ** 2 + (hz - pz) ** 2) < r * r)
    if m.any():
        buf[m] *= 0.55


def actor_quads(cid, frame, t, speed, out):
    x, y, z, yaw, pitch, roll, hidden, state = frame
    if hidden:
        return
    R = mat3(pitch, yaw, roll)
    pos = np.array([x, y, z])
    ang = swing(cid, state, t, speed)
    for box in RIG[cid]:
        th = ang.get(box["joint"], 0.0)
        ca, sa = math.cos(th), math.sin(th)
        cs = corners_of(box["a"], box["b"])
        pv = np.array(box["pivot"])
        loc = []
        for c in cs:
            v = np.array(c) - pv
            v = np.array([v[0], v[1] * ca - v[2] * sa, v[1] * sa + v[2] * ca])
            loc.append((v + pv) @ R.T + pos)
        for fname, idx in FACES:
            p = [loc[i] for i in idx]
            u = box["uv"].get(fname)
            out.append((np.array(p), u, SHADE[fname]))


SCENE_TILE = {}


def scene_tile(kind):
    """a 16x16 tile for a piece of the set: straw, planks, leaves"""
    if kind in SCENE_TILE:
        return SCENE_TILE[kind]
    rng = np.random.RandomState({"hay": 3, "fence": 5, "bush": 9}.get(kind, 1))
    t = np.zeros((16, 16, 3))
    if kind == "hay":
        base = np.array([204, 172, 88])
        t[:] = base
        for y in range(16):
            for x in range(16):
                t[y, x] += rng.randint(-16, 16)
        for y in (3, 4, 11, 12):
            t[y, :] = np.array([170, 138, 62]) + rng.randint(-6, 6)
    elif kind == "bush":
        base = np.array([74, 122, 66])
        t[:] = base
        for y in range(0, 16, 2):
            for x in range(0, 16, 2):
                t[y:y + 2, x:x + 2] += rng.randint(-24, 20)
        t[0:2, :] = np.array([92, 146, 78])
    else:
        base = np.array([122, 90, 58])
        t[:] = base
        for y in range(16):
            for x in range(16):
                t[y, x] += rng.randint(-14, 14)
        for x in (0, 5, 10, 15):
            t[:, x] = np.array([96, 68, 42])
        for y in (7, 8):
            t[y, :] = np.array([104, 74, 46])
    t = np.clip(t, 0, 255)
    SCENE_TILE[kind] = t
    return t


def scenery_quads(out):
    for kind, x, y, z in scenery.nodes():
        if kind in ("flower", "tuft"):
            continue
        a = (x, y, z)
        b = (x + 1, y + 0.9 if kind != "fence" else y + 1, z + 1)
        cs = corners_of(a, b)
        tile_img = scene_tile(kind)
        for fname, idx in FACES:
            out.append((np.array([cs[i] for i in idx]), (0, 0, 16, 16, tile_img), SHADE[fname]))


GRASS = None


def make_grass():
    rng = np.random.RandomState(7)
    base = np.zeros((16, 16, 3), dtype=np.uint8)
    for y in range(16):
        for x in range(16):
            n = int(rng.randint(-10, 10))
            base[y, x] = np.clip(np.array([96, 140, 72]) + n, 0, 255)
    return base


QUV = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]


def draw(buf, quad, view, light):
    p3, uv, shade = quad
    rel = p3 - view["pos"]
    zc = rel @ view["fwd"]
    if np.any(zc < 0.06):
        return
    sx = (rel @ view["right"]) / (zc * TAN_H) * 0.5 * W + 0.5 * W
    sy = 0.5 * H - (rel @ view["up"]) / (zc * TAN_V) * 0.5 * H
    flat = uv is not None and uv[0] == "flat"
    col = np.array(uv[1], dtype=np.float64) * shade * light if flat else None
    if not flat:
        tex = uv[4] if not isinstance(uv[4], str) else SKIN[uv[4]]
        th, tw = tex.shape[0], tex.shape[1]
        u0, v0, u1, v1 = uv[0], uv[1], uv[2], uv[3]
        cu = np.array([u0 + (u1 - u0) * q[0] for q in QUV])
        cv = np.array([v0 + (v1 - v0) * q[1] for q in QUV])
    # backface: an outward face winds one way on screen, an inward one the other
    if ((sx[1] - sx[0]) * (sy[2] - sy[0]) - (sx[2] - sx[0]) * (sy[1] - sy[0])) >= 0:
        return
    for tri in ((0, 1, 2), (0, 2, 3)):
        x0, x1, x2 = sx[tri[0]], sx[tri[1]], sx[tri[2]]
        y0, y1, y2 = sy[tri[0]], sy[tri[1]], sy[tri[2]]
        det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(det) < 1e-9:
            continue
        bx0 = max(0, int(math.floor(min(x0, x1, x2))))
        bx1 = min(W - 1, int(math.ceil(max(x0, x1, x2))))
        by0 = max(0, int(math.floor(min(y0, y1, y2))))
        by1 = min(H - 1, int(math.ceil(max(y0, y1, y2))))
        if bx0 > bx1 or by0 > by1:
            continue
        gx = (np.arange(bx0, bx1 + 1) + 0.5)[None, :]
        gy = (np.arange(by0, by1 + 1) + 0.5)[:, None]
        w0 = ((x1 - gx) * (y2 - gy) - (x2 - gx) * (y1 - gy)) / det
        w1 = ((x2 - gx) * (y0 - gy) - (x0 - gx) * (y2 - gy)) / det
        w2 = 1.0 - w0 - w1
        mask = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not mask.any():
            continue
        if flat:
            buf[by0:by1 + 1, bx0:bx1 + 1][mask] = col
        else:
            tu = cu[tri[0]] * w0 + cu[tri[1]] * w1 + cu[tri[2]] * w2
            tv = cv[tri[0]] * w0 + cv[tri[1]] * w1 + cv[tri[2]] * w2
            # a texel is a texel: nearest, no blending, ever
            patch = tex[np.clip(tv.astype(np.int32), 0, th - 1),
                        np.clip(tu.astype(np.int32), 0, tw - 1)] * (shade * light)
            buf[by0:by1 + 1, bx0:bx1 + 1][mask] = patch[mask]


def sky(buf):
    top = np.array([116, 168, 214], dtype=np.float64)
    bot = np.array([196, 216, 226], dtype=np.float64)
    ramp = np.linspace(0.0, 1.0, H)[:, None, None]
    buf[:] = (top[None, None, :] * (1 - ramp) + bot[None, None, :] * ramp)


GRASS = make_grass()


def camera_track(w):
    """One lens position per shot, chosen by the same function the checker runs,
    with the same pan from the first frame to the last.  Nothing is re-solved
    per frame, so the picture cannot pulse or shake."""
    scene = scenery.boxes()
    track = []
    for (t0, t1, subs, style, az, el, pad, only) in cam.SHOTS:
        f0, f1 = int(t0 * w.hz), min(w.n - 1, int(t1 * w.hz) - 1)
        azoff = cam.choose_az(w, scene, subs, style, az, el, f0, f1, only)
        pos, c0, c1 = cam.shot_camera(w, subs, style, az, el, f0, f1, only, azoff)
        for i in range(f0, f1 + 1):
            k = (i - f0) / float(max(1, f1 - f0))
            track.append((tuple(pos), (c0[0] + (c1[0] - c0[0]) * k,
                                      c0[1] + (c1[1] - c0[1]) * k,
                                      c0[2] + (c1[2] - c0[2]) * k)))
    return track


def render_frame(w, tracks, i):
    buf = np.zeros((H, W, 3), dtype=np.float64)
    sky(buf)
    pos, target = tracks[min(i, len(tracks) - 1)]
    pos = np.array(pos, dtype=np.float64)
    target = np.array(target, dtype=np.float64)
    fwd = target - pos
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.array([0.0, 1.0, 0.0]))
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    view = dict(pos=pos, fwd=fwd, right=right, up=up)
    gimg, gmask = ground_image(view)
    buf[gmask] = gimg[gmask]
    t = i / float(w.hz)
    quads = []
    scenery_quads(quads)
    for name in ("bo", "nan", "wick", "wooly", "pip"):
        fr = w.frames[name][i]
        if fr[6]:
            continue
        prev = w.frames[name][max(0, i - 1)]
        sp = math.hypot(fr[0] - prev[0], fr[2] - prev[2]) * w.hz
        shadow(buf, view, fr[0], fr[2], 0.55 if name in ("bo", "nan") else 0.45)
        actor_quads(name, fr, t, sp, quads)
    # painter's order: the far side of the set first, the near side last
    def depth(q):
        return float(np.mean((q[0] - pos) @ fwd))
    quads.sort(key=depth, reverse=True)
    for q in quads:
        draw(buf, q, view, 1.0)
    return np.clip(buf, 0.0, 255.0).astype(np.uint8)


GROUND_CACHE = {}


def ground_image(view):
    """the field: an infinite plane at y=0, so the horizon is a straight line"""
    key = (round(view["pos"][0], 1), round(view["pos"][1], 1), round(view["pos"][2], 1))
    hit = GROUND_CACHE.get(key)
    if hit is not None:
        return hit
    hw, hh = W // 2, H // 2
    ndc_x = (2.0 * (np.arange(hw) + 0.5) / hw - 1.0)[None, :]
    ndc_y = (1.0 - 2.0 * (np.arange(hh) + 0.5) / hh)[:, None]
    d = (view["fwd"][None, None, :]
         + view["right"][None, None, :] * (ndc_x * TAN_H)[:, :, None]
         + view["up"][None, None, :] * (ndc_y * TAN_V)[:, :, None])
    dy = d[:, :, 1]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = -view["pos"][1] / dy
    ok = (t > 0.2) & np.isfinite(t)
    tt = np.where(ok, t, 0.0)
    px = view["pos"][0] + d[:, :, 0] * tt
    pz = view["pos"][2] + d[:, :, 2] * tt
    ti = np.abs(np.floor(px * 16.0)).astype(np.int64) % 16
    tj = np.abs(np.floor(pz * 16.0)).astype(np.int64) % 16
    img = GRASS[tj, ti].astype(np.float64)
    far = np.clip(1.0 - np.where(ok, t, 999.0) / 70.0, 0.55, 1.0)[:, :, None]
    img = img * far
    img = np.repeat(np.repeat(img, 2, axis=0), 2, axis=1)[:H, :W]
    mask = np.repeat(np.repeat(ok, 2, axis=0), 2, axis=1)[:H, :W]
    GROUND_CACHE.clear()
    GROUND_CACHE[key] = (img, mask)
    return img, mask


def write_png(path, img):
    h, w = img.shape[0], img.shape[1]
    raw = b"".join(b"\x00" + img[y].astype(np.uint8).tobytes() for y in range(h))
    def chunk(tag, body):
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 4)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


_W = None
_T = None


def _job(i):
    img = render_frame(_W, _T, i)
    path = "film/frames/%05d.png" % i
    write_png(path, img)
    return path


def main():
    global _W, _T
    args = sys.argv[1:]
    jobs = 1
    if "-j" in args:
        jobs = int(args[args.index("-j") + 1])
    w = cam.World()
    tracks = camera_track(w)
    _W, _T = w, tracks
    if "--all" in args:
        which = list(range(w.n))
    elif "--range" in args:
        k = args.index("--range")
        which = list(range(int(args[k + 1]), int(args[k + 2])))
    else:
        which = [int(a) for a in args if a.isdigit()]
    os.makedirs("film/frames", exist_ok=True)
    t0 = time.time()
    if jobs > 1 and len(which) > 64:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(jobs) as pool:
            for n, path in enumerate(pool.imap_unordered(_job, which, chunksize=8), 1):
                if n % 150 == 0:
                    print("[render] %d/%d  %.1f s/frame" %
                          (n, len(which), (time.time() - t0) / n), flush=True)
    else:
        for i in which:
            _job(i)
    print("[render] %d frames in %.1f s" % (len(which), time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
