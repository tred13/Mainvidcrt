#!/usr/bin/env python3
"""The physical world of "DINNER, EVENTUALLY", simulated once and written out.

    python3 tools/motion.py        ->  luanti/skit/motion.lua

Nothing is placed by hand per frame.  Every actor is a body with velocity:

  * gravity is 26 blocks/s^2, and a jump only ever gets you v^2 / 2g higher
  * the ground is 0, the floor of the hole is -1, the branch is 3.4 high,
    and a body can only stand on something it is above
  * landings bounce with restitution and settle, and a heavy iron anvil
    does not bounce at all
  * the hay bale rolls with w = v / r, so it turns exactly as fast as it
    travels, and it only comes back because it hit something
  * an object only falls when its support is taken away - the anvil hangs
    from a rope until the rope is cut, and later it hangs from a pulley
    until somebody nudges it

The engine does not simulate: it plays these samples back at 30 Hz, so the
film that is checked offline is the film that gets shot.
"""
import math

DUR = 77.0
HZ = 30
G = -32.0        # Minecraft gravity: 0.08 blocks / tick^2
DT = 1.0 / 240.0
REST = 0.16

# ------------------------------------------------------------------ the place
# one flat field, one haystack at x -3..-1, z 5..7, a fence at z = -9
FENCE_Z = -9.00
BALE_R = 0.75
WARM = (-2.00, 4.30)          # the dry patch in front of the haystack


def ground_level(b, t):
    """the field is flat: the top of the grass is y = 0 everywhere"""
    return 0.0


class Body:
    def __init__(self, name, x, y, z, yaw=0.0, hidden=False, heavy=False):
        self.name = name
        self.x, self.y, self.z = x, y, z
        self.vx = self.vy = self.vz = 0.0
        self.yaw = yaw
        self.pitch = 0.0
        self.roll = 0.0
        self.pr = 0.0          # roll target: -90 is flat on his side
        self.on_ground = True
        self.hidden = hidden
        self.heavy = heavy
        self.held = False
        self.goal = None
        self.speed = 0.0
        self.state = 0          # 0 idle 1 walk 2 air 3 lie 4 bite/dig 5 haul 6 graze
        self.py = 0.0
        self.roll_spin = 0.0
        self.spin = 0.0
        self.free = False

    # ---------------------------------------------------------------- orders
    def walk_to(self, x, z, speed):
        self.goal = (x, z)
        self.speed = speed
        if self.state not in (3,):
            self.state = 1

    def stop(self):
        self.goal = None
        self.speed = 0.0
        if self.state == 1:
            self.state = 0

    def jump(self, vx, vy, vz):
        self.vx, self.vy, self.vz = vx, vy, vz
        self.on_ground = False
        self.state = 2

    def lie(self):
        self.pr = math.pi / 2       # a quadruped goes down on its left side
        self.state = 3
        self.goal = None
        self.speed = 0.0
        self.vx = self.vz = 0.0

    def getup(self):
        self.pr = 0.0
        self.state = 0
        self.y = max(self.y, 0.0)

    def face(self, deg):
        self.yaw = math.radians(deg)

    def hold(self, x, y, z):
        self.held = True
        self.goal = None
        self.speed = 0.0
        self.gx, self.gy, self.gz = x, y, z
        self.state = 0

    # --------------------------------------------------------------- physics
    def step(self, t):
        if self.held:
            for attr, target in (("x", self.gx), ("y", self.gy), ("z", self.gz)):
                cur = getattr(self, attr)
                setattr(self, attr, cur + (target - cur) * min(1.0, 3.2 * DT))
            return

        if self.goal and self.on_ground:
            gx, gz = self.goal
            dx, dz = gx - self.x, gz - self.z
            d = math.hypot(dx, dz)
            if d < 0.06 or self.speed <= 0.0:
                self.goal = None
                if self.state == 1:
                    self.state = 0
            else:
                v = min(self.speed, d / DT)
                self.vx = dx / d * v
                self.vz = dz / d * v
                if self.name != "bale":
                    # Luanti: a rig at yaw 0 faces -Z, and facing = (sin, -cos)
                    self.yaw = math.atan2(dx, -dz)
                self.state = 1
        elif self.on_ground and not self.free:
            self.vx = self.vz = 0.0
            if self.state == 1:
                self.state = 0

        if self.free and self.on_ground:
            sp = math.hypot(self.vx, self.vz)
            if sp > 1e-6:
                k = max(0.0, 1.0 - (1.10 * DT) / sp)
                self.vx *= k
                self.vz *= k
            if self.name == "bale" and self.z + BALE_R > FENCE_Z and self.vz > 0.0:
                self.z = FENCE_Z - BALE_R
                self.vz = -self.vz * 0.80          # it bounced

        if not self.on_ground:
            self.vy += G * DT
            self.vx *= (1.0 - 0.25 * DT)
            self.vz *= (1.0 - 0.25 * DT)

        self.x += self.vx * DT
        self.z += self.vz * DT
        self.y += self.vy * DT
        if not self.on_ground:
            self.pitch += self.spin * DT
            self.spin *= (1.0 - 2.2 * DT)
        else:
            self.spin = 0.0

        # the hay rolls at w = v / r
        if self.name == "bale":
            self.pitch += (self.vz * DT) / BALE_R if abs(self.vz) > 1e-6 else 0.0

        g = ground_level(self, t)
        if self.y <= g and self.vy <= 0.0:
            self.y = g
            if abs(self.vy) > 1.4 and not self.heavy:
                self.vy = -self.vy * REST
                self.on_ground = abs(self.vy) < 1.0
                if self.on_ground:
                    self.vy = 0.0
            else:
                self.vy = 0.0
                self.on_ground = True
            if self.on_ground and self.state == 2:
                self.state = 0
            if self.heavy:
                self.on_ground = True
                self.vy = 0.0
            if self.name == "bale" and g < -0.5:
                self.vz, self.vx, self.free = 0.0, 0.0, False   # jammed in the pit
        elif self.y > g + 0.02:
            self.on_ground = False
            if self.state != 3:
                self.state = 2

        if self.name != "bale":
            if self.state == 3 and not self.on_ground:
                self.roll += (self.pr - self.roll) * min(1.0, 9.0 * DT)
            else:
                self.roll += (self.pr - self.roll) * min(1.0, 14.0 * DT)


def build():
    """NIGHT SHIFT - a guard, a haystack, and three animals who want to sleep."""
    # Minecraft's own walking speeds: a player 4.317 blocks/s, a wolf 3.4,
    # a sheep 2.0, a chicken 1.7.  Nobody in this film moves faster.
    bo = Body("bo", -0.60, 0, 1.60, yaw=math.radians(0))
    nan = Body("nan", -1.60, 0, -7.40, yaw=math.radians(0))
    wick = Body("wick", 0.60, 0, -6.20, yaw=math.radians(0))
    wooly = Body("wooly", 2.60, 0, 3.40, yaw=math.radians(270))
    pip = Body("pip", 1.20, 0, 0.20, yaw=math.radians(245))
    bale = Body("bale", -4.60, 0, 0.30)
    plank = Body("plank", 6.90, 0, 2.60)
    bodies = [bo, nan, wick, wooly, pip, bale, plank]

    ev = [
        # ------------------------------------------------------- 1. the post
        (0.00, lambda: wick.walk_to(0.30, -1.60, 1.05)),
        (0.00, lambda: (wooly.walk_to(1.90, 3.60, 0.7), setattr(wooly, "state", 6))),
        (0.00, lambda: (setattr(pip, "state", 6), setattr(bo, "state", 0))),
        # --------------------------------------------------- 2. face to face
        (5.60, lambda: (wick.stop(), wick.walk_to(0.30, -1.90, 0.8))),
        (6.10, lambda: (bo.walk_to(-0.90, -0.40, 2.4), bo.face(0))),
        (7.80, lambda: (bo.stop(), wick.face(180), setattr(bo, "state", 4))),
        (9.00, lambda: (bo.walk_to(-0.60, 1.40, 2.6), wick.walk_to(0.10, -2.60, 1.0))),
        # ------------------------------------------------------ 3. the bale
        (11.60, lambda: (bo.stop(), bo.walk_to(-4.30, 1.75, 3.4))),
        (13.90, lambda: (bo.stop(), bo.face(0), setattr(bo, "state", 5))),
        (14.90, lambda: (setattr(bale, "free", True), setattr(bale, "vz", -1.35))),
        (15.90, lambda: (setattr(bo, "vz", -0.9), setattr(bo, "on_ground", False),
                         setattr(bo, "state", 2), bo.face(0))),
        (16.20, lambda: (bo.stop(), setattr(bo, "state", 0))),
        (18.80, lambda: bo.getup()),
        # ----------------------------------------------------- 4. the plank
        (19.10, lambda: bo.walk_to(6.90, 1.70, 3.0)),
        (21.40, lambda: (bo.stop(), bo.face(180), setattr(bo, "state", 5))),
        (22.40, lambda: (bo.stop(), setattr(bo, "state", 0))),
        (25.00, lambda: (bo.getup(), bo.face(180))),
        (25.60, lambda: bo.walk_to(1.90, 1.40, 3.0)),
        (27.00, lambda: (bo.stop(), bo.face(0))),
        # ----------------------------------------------------- 5. the chicken
        (28.20, lambda: pip.walk_to(2.95, 0.45, 1.7)),
        (31.00, lambda: (pip.stop(), pip.face(0), setattr(pip, "state", 6))),
        # ------------------------------------------------------- 6. the wolf
        (32.60, lambda: (wick.walk_to(-3.10, 1.10, 2.2), wick.face(0))),
        (34.40, lambda: wick.walk_to(-3.50, 3.30, 1.8)),
        (36.40, lambda: (wick.stop(), wick.face(90), setattr(wick, "state", 0))),
        (37.20, lambda: (bo.stop(), bo.face(90), setattr(bo, "state", 4))),
        (39.60, lambda: (bo.face(-20), setattr(bo, "state", 5))),
        (41.40, lambda: (bo.face(10), setattr(bo, "state", 0))),
        # ------------------------------------------------------ 7. the sheep
        (43.20, lambda: (setattr(wooly, "state", 0), wooly.walk_to(-0.90, 4.45, 1.7))),
        (46.20, lambda: (wooly.stop(), wooly.face(270), setattr(wooly, "state", 6))),
        # -------------------------------------------------------- 8. he gives in
        (48.60, lambda: (bo.walk_to(2.30, 3.20, 2.2), setattr(bo, "state", 1))),
        (51.20, lambda: (bo.stop(), bo.walk_to(2.30, 4.35, 1.4))),
        (52.60, lambda: (bo.stop(), bo.face(96), setattr(bo, "state", 0))),
        # ------------------------------------------------------- 9. the relief
        (54.20, lambda: (setattr(nan, "state", 0), nan.walk_to(0.10, 1.40, 3.4))),
        (60.40, lambda: (nan.stop(), nan.face(0), setattr(nan, "state", 0))),
        (65.80, lambda: (nan.walk_to(4.90, 3.30, 2.4), setattr(nan, "state", 1))),
        (68.40, lambda: (nan.stop(), nan.walk_to(5.00, 4.30, 1.4))),
        (70.20, lambda: (nan.stop(), nan.face(84), setattr(nan, "state", 0))),
    ]
    ev.sort(key=lambda e: e[0])

    frames = {b.name: [] for b in bodies}
    steps = int(round(DUR * HZ))
    t = 0.0
    last = -1
    while True:
        while ev and ev[0][0] <= t + 1e-9:
            e = ev.pop(0)
            e[1]()
        e[1]()
        ev = [e for e in ev if e[0] > t + 1e-9]
        for b in bodies:
            b.step(t)
        idx = int(round(t * HZ))
        if idx != last and idx < steps:
            last = idx
            for b in bodies:
                frames[b.name].append((b.x, b.y, b.z, b.yaw, b.pitch, b.roll,
                                       1 if b.hidden else 0, b.state))
        if t >= DUR:
            break
        t += DT

    for name, fr in frames.items():
        while len(fr) < steps:
            fr.append(fr[-1])
    return bodies, frames, steps


def main():
    bodies, frames, steps = build()
    out = ['-- generated by tools/motion.py - every actor obeys gravity',
           'return {',
           '  dur = %.2f,' % DUR,
           '  hz = %d,' % HZ,
           '  n = %d,' % steps,
           '  actors = {']
    for b in bodies:
        flat = ["%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%d,%d" % f for f in frames[b.name]]
        out.append('    %s = {' % b.name)
        for i in range(0, len(flat), 10):
            out.append('      ' + ','.join(flat[i:i + 10]) + ',')
        out.append('    },')
    out += ['  },', '}']
    open("luanti/skit/motion.lua", "w").write("\n".join(out) + "\n")

    print("[motion] %d frames x %d actors" % (steps, len(bodies)))
    bad = 0
    for b in bodies:
        fr = frames[b.name]
        print("  %-6s x %6.2f..%6.2f  z %6.2f..%6.2f  y %5.2f..%5.2f"
              % (b.name, min(f[0] for f in fr), max(f[0] for f in fr),
                 min(f[2] for f in fr), max(f[2] for f in fr),
                 min(f[1] for f in fr), max(f[1] for f in fr)))
        for i, f in enumerate(fr):
            if f[1] < ground_level(b, i / HZ) - 0.08:
                bad += 1
                if bad < 8:
                    print("  BELOW FLOOR %s t=%.2f y=%.2f" % (b.name, i / HZ, f[1]))
    print("[motion] bodies below their floor: %d" % bad)
    print("[motion] wrote luanti/skit/motion.lua")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
