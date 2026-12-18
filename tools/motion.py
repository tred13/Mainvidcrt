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

DUR = 75.0
HZ = 30
G = -26.0
DT = 1.0 / 240.0
REST = 0.16

# ------------------------------------------------------------------ the place
HOLE = dict(x0=-1.0, x1=1.0, z0=-2.0, z1=0.0, floor=-1.0)
FENCE_Z = 5.00
PULLEY = dict(x=-3.60, z=0.40, y=3.00)
ANVIL_LEVER_Y = 2.30
ANVIL_HIGH_Y = 2.60
BALE_R = 0.75


def in_hole(x, z):
    return HOLE["x0"] <= x <= HOLE["x1"] and HOLE["z0"] <= z <= HOLE["z1"]


def ground_level(b, t):
    """the highest thing under this body right now"""
    g = 0.0
    if in_hole(b.x, b.z):
        g = HOLE["floor"]
    if b.name == "anvil":
        # after the first drop it is lying on a flattened wolf
        if t > 29.60 and abs(b.x - WICK_FLAT[0]) < 0.9 and abs(b.z - WICK_FLAT[1]) < 1.5:
            g = 0.52
        if t > 59.00 and abs(b.x - WICK_FLAT[0]) < 0.9 and abs(b.z - WICK_FLAT[1]) < 1.5:
            g = 0.52
    return g


WICK_FLAT = (-3.60, 0.40)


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
                k = max(0.0, 1.0 - (0.13 * DT) / sp)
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
    wick = Body("wick", -1.2, 0, -4.6, yaw=math.radians(180))
    wooly = Body("wooly", 1.60, 0, 3.20, yaw=math.radians(200))
    pip = Body("pip", 4.40, 0, 3.60, yaw=math.radians(-160))
    anvil = Body("anvil", PULLEY["x"] + 0.08, ANVIL_LEVER_Y, PULLEY["z"], heavy=True)
    bale = Body("bale", -1.90, 0, 3.40)
    bodies = [wick, wooly, pip, anvil, bale]
    anvil.held = True
    anvil.gx, anvil.gy, anvil.gz = PULLEY["x"] + 0.08, ANVIL_LEVER_Y, PULLEY["z"]

    ev = [
        # ---------------------------------------------------------- 1. the creep
        (0.0,  lambda: wick.walk_to(-1.30, -2.55, 0.55)),
        (5.90, lambda: (wick.stop(), wick.face(196), setattr(wick, "state", 0))),
        # ---------------------------------------------------------- 2. the hole
        (11.40, lambda: wick.walk_to(-1.90, 0.85, 1.35)),
        (13.10, lambda: wick.walk_to(0.35, 1.05, 1.10)),
        (13.90, lambda: (wick.stop(), wick.face(0), setattr(wick, "state", 4))),
        (15.40, lambda: (wick.walk_to(0.40, -0.62, 1.1), wick.face(180))),
        (17.00, lambda: wick.face(194)),
        (25.40, lambda: (wick.jump(0.0, 8.80, 2.10), wick.face(180))),
        # -------------------------------------------------------- 3. the anvil
        (26.60, lambda: wick.walk_to(-3.60, 0.40, 1.9)),
        (28.90, lambda: (wick.stop(), wick.face(45), setattr(wick, "state", 4))),
        (29.58, lambda: (wick.lie(), wick.face(45))),
        (29.62, lambda: setattr(anvil, "held", False)),
        # --------------------------------------------------------- 4. the hay
        (33.60, lambda: wick.getup()),
        (33.90, lambda: wick.walk_to(-1.90, 0.65, 1.7)),
        (36.60, lambda: (wick.stop(), wick.face(0), setattr(wick, "state", 5))),
        (38.40, lambda: (setattr(bale, "free", True), setattr(bale, "vz", 1.70),
                         setattr(bale, "vx", 0.0))),
        (40.15, lambda: (wick.jump(5.10, 2.90, 0.60),
                         setattr(wick, "spin", -4.5), wick.face(10))),
        (40.60, lambda: (setattr(wick, "spin", 0.0), wick.lie(), wick.face(0))),
        # -------------------------------------------------------- 5. the pulley
        (44.00, lambda: wick.getup()),
        (44.50, lambda: wick.walk_to(-3.60, 0.40, 1.7)),
        (47.00, lambda: (wick.stop(), wick.face(45), setattr(wick, "state", 5),
                         anvil.hold(PULLEY["x"] + 0.05, ANVIL_HIGH_Y, PULLEY["z"]))),
        (52.00, lambda: setattr(wick, "state", 4)),
        (57.50, lambda: setattr(anvil, "held", False)),
        (58.10, lambda: (wick.lie(), wick.face(45))),
        # ------------------------------------------------------------ wooly
        (18.00, lambda: wooly.walk_to(2.60, 1.20, 1.7)),
        (19.60, lambda: wooly.walk_to(2.30, -1.20, 1.7)),
        (21.30, lambda: (wooly.stop(), wooly.face(250), setattr(wooly, "state", 0))),
        (23.20, lambda: wooly.walk_to(3.10, 2.60, 1.4)),
        (25.30, lambda: (wooly.stop(), wooly.face(255), setattr(wooly, "state", 6))),
        (33.30, lambda: (setattr(wooly, "state", 0), wooly.walk_to(2.90, 3.10, 1.2))),
        (35.20, lambda: (wooly.stop(), wooly.face(210), setattr(wooly, "state", 6))),
        (42.70, lambda: (setattr(wooly, "state", 0), wooly.walk_to(2.30, 0.60, 1.3))),
        (44.80, lambda: (wooly.stop(), wooly.face(250), setattr(wooly, "state", 6))),
        (53.50, lambda: (setattr(wooly, "state", 0), wooly.walk_to(1.20, 1.30, 1.1))),
        (55.00, lambda: wooly.walk_to(0.10, 0.60, 1.0)),
        (56.50, lambda: (wooly.stop(), wooly.face(300))),
        (60.50, lambda: (wooly.walk_to(0.60, 2.20, 1.0), setattr(wooly, "state", 6))),
        # ------------------------------------------------------------- pip
        (0.0,  lambda: setattr(pip, "state", 0)),
        (12.0, lambda: (pip.face(-120), setattr(pip, "state", 6))),
        (26.0, lambda: (pip.face(-60), setattr(pip, "state", 0))),
    ]
    ev.sort(key=lambda e: e[0])
    return bodies, ev


def main():
    bodies, ev = build()
    frames = {b.name: [] for b in bodies}
    steps = int(DUR * HZ) + 1
    t = 0.0
    last = -1
    while True:
        for e in ev:
            if e[0] <= t + 1e-9:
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
    with open("luanti/skit/motion.lua", "w") as fh:
        fh.write("\n".join(out) + "\n")

    print("[motion] %d frames x %d actors" % (steps, len(bodies)))
    bad = 0
    for b in bodies:
        fr = frames[b.name]
        ys = [f[1] for f in fr]
        print("  %-6s x %6.2f..%6.2f  z %6.2f..%6.2f  y %5.2f..%5.2f"
              % (b.name, min(f[0] for f in fr), max(f[0] for f in fr),
                 min(f[2] for f in fr), max(f[2] for f in fr), min(ys), max(ys)))
        for i, f in enumerate(fr):
            tt = i / HZ
            b.x, b.z = f[0], f[2]
            g = ground_level(b, tt)
            if f[1] < g - 0.08 and not (b.name == "anvil" and f[7] == 0 and tt < 30.4):
                bad += 1
                if bad < 8:
                    print("  BELOW FLOOR %s t=%.2f y=%.2f floor=%.2f"
                          % (b.name, tt, f[1], g))
    print("[motion] bodies below their floor: %d" % bad)
    # a jump may never lift a body further than v^2/2g - report the arcs
    for e in ("wick",):
        fr = frames[e]
        air = [i / HZ for i, f in enumerate(fr) if f[7] == 2]
        if air:
            runs, start = [], air[0]
            for a, b_ in zip(air, air[1:]):
                if b_ - a > 0.1:
                    runs.append((start, a))
                    start = b_
            runs.append((start, air[-1]))
            print("  %s airborne: %s" % (e, ", ".join("%.1f-%.1f" % r for r in runs)))
    print("[motion] wrote luanti/skit/motion.lua")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
