--[[
  THE EGG THAT WASN'T HERS · a 68 second vertical short, shot inside a real
  VoxeLibre world.

  Bramble the hen sits on an egg that is far too big.  Mira, Rowan and the
  thing that hatches out of it carry the rest.

  Characters are rigs of exact-size boxes (see tools/mkcast.py): every box is
  one "cube" entity, so nothing is ever rescaled by the renderer.  Joints are
  named by role - head, neck, jaw, arm, leg, wing, tail - so a chicken wing,
  a dragon wing and a human arm all move from the same code path.

  The shoot checks itself, in maths, before it shoots:
    * FRAMING   - how much of the frame the subject of each shot fills
    * CLEARANCE - the smallest gap between any two bodies, and between a body
                  and the scenery.  A CLASH line fails the build, so no limb,
                  wing, tail or staff can pass through anything.
    * DIALOGUE  - every spoken line has a start and an end; jaws and heads are
                  driven from the same table the subtitles are cut from.
]]

local LOG = core.log
local US = core.get_us_time
local modpath = core.get_modpath("skit")
local CAST = dofile(modpath .. "/cast.lua")
local LINES = dofile(modpath .. "/lines.lua")

local DUR = 68.0
local FOV_CFG = 40.0
local PORTRAIT = 1.4
local TAN_HALF = math.tan(math.rad(FOV_CFG * PORTRAIT * 0.5))
local MARGIN = 0.25            -- blocks of air required around every body
local HIDDEN_Y = -40.0         -- where an actor waits between scenes

local function v3(x, y, z) return {x = x, y = y, z = z} end
local function lerp(a, b, u) return a + (b - a) * u end
local function smooth(u)
    u = math.max(0.0, math.min(1.0, u))
    return u * u * (3 - 2 * u)
end
local function face_yaw(dx, dz) return math.atan2(-dx, -dz) end
local function rad(d) return math.rad(d) end

local S = {
    origin = nil, t0 = nil, player = nil, built = false,
    actors = {}, props = {}, cal = nil, steps = 0,
    min_gap = 99, clash = 0, errors = 0,
}

-- ---------------------------------------------------------------- textures
local MATERIALS = {}
do
    local seen = {}
    local function add(m)
        if m and not seen[m] then seen[m] = true MATERIALS[#MATERIALS + 1] = m end
    end
    for _, c in ipairs(CAST) do
        for _, p in ipairs(c.parts) do add(p.m) add(p.f) end
    end
    table.sort(MATERIALS)
end
local TEX, DEFAULT_TEX = {}, "cast.png"
for _, m in ipairs(MATERIALS) do TEX[m] = m .. ".png" end

core.register_entity("skit:part", {
    initial_properties = {
        visual = "cube",
        textures = {DEFAULT_TEX, DEFAULT_TEX, DEFAULT_TEX,
                    DEFAULT_TEX, DEFAULT_TEX, DEFAULT_TEX},
        visual_size = {x = 1, y = 1, z = 1},
        physical = false,
        static_save = false,
        pointable = false,
        automatic_rotate = false,
        collisionbox = {-0.01, -0.01, -0.01, 0.01, 0.01, 0.01},
        selectionbox = {-0.01, -0.01, -0.01, 0.01, 0.01, 0.01},
    },
    on_activate = function(self)
        self.object:set_armor_groups({immortal = 1})
        self.object:set_properties({physical = false})
    end,
    get_staticdata = function() return "" end,
})

-- ------------------------------------------------------------------- the set
local function pick(list)
    for _, n in ipairs(list) do
        if core.registered_nodes[n] then return n end
    end
    return nil
end

local function find_surface(p)
    for y = p.y + 24, p.y - 24, -1 do
        local n = core.get_node(v3(p.x, y, p.z))
        if n and n.name ~= "air" and n.name ~= "ignore" then return y end
    end
    return p.y
end

local N = {}

local function build_set(player)
    local p = player:get_pos()
    local gy = find_surface(v3(math.floor(p.x), math.floor(p.y) + 2, math.floor(p.z)))
    local o = v3(math.floor(p.x), gy + 1, math.floor(p.z))
    S.origin = o
    LOG("action", "[skit] origin " .. core.pos_to_string(o))

    N.brick  = pick({"mcl_core:stonebrick", "mcl_core:stone"})
    N.cobble = pick({"mcl_core:cobble", "mcl_core:stone"})
    N.plank  = pick({"mcl_core:wood", "mcl_core:darkwood"})
    N.post   = pick({"mcl_core:tree", "mcl_core:darkwood", "mcl_core:wood"})
    N.leaf   = pick({"mcl_core:leaves", "mcl_core:darkleaves", "mcl_core:grass"})
    N.wool   = pick({"mcl_wool:red", "mcl_core:redwool", "mcl_core:stone"})
    N.eggshell = pick({"mcl_wool:white", "mcl_core:whitewool", "mcl_core:stone"})
    N.canvas = pick({"mcl_wool:yellow", "mcl_core:yellowwool", "mcl_core:stone"})
    N.torch  = pick({"mcl_torches:torch", "mcl_core:torch"})
    N.hay    = pick({"mcl_farming:hay_block", "mcl_core:wood"})
    N.grass  = pick({"mcl_core:dirt_with_grass", "mcl_core:dirt", "mcl_core:stone"})

    local pending = {}
    local function put(dx, dy, dz, name)
        if not name then return end
        local list = pending[name]
        if not list then list = {} pending[name] = list end
        list[#list + 1] = v3(o.x + dx, o.y + dy, o.z + dz)
    end
    local function flush()
        for name, list in pairs(pending) do
            local ok = pcall(function()
                if core.bulk_set_node then
                    core.bulk_set_node(list, {name = name})
                else
                    for _, q in ipairs(list) do core.set_node(q, {name = name}) end
                end
            end)
            if not ok then
                for _, q in ipairs(list) do pcall(core.set_node, q, {name = name}) end
            end
        end
        pending = {}
    end
    -- clutter gets an entry in S.props so the clearance check knows about it
    local function prop(dx, dy, dz, name, skip)
        put(dx, dy, dz, name)
        if name then
            S.props[#S.props + 1] = {min = {o.x + dx, o.y + dy, o.z + dz},
                                     max = {o.x + dx + 1, o.y + dy + 1, o.z + dz + 1},
                                     skip = skip}
        end
    end

    -- clear a stage 30 x 26 x 18
    for dx = -15, 15 do
        for dz = -14, 12 do
            for dy = 0, 17 do put(dx, dy, dz, "air") end
        end
    end
    flush()

    -- paving
    for dx = -14, 14 do
        for dz = -13, 11 do
            local name = N.grass
            if math.abs(dx) <= 5 and dz >= -9 and dz <= 4 then name = N.cobble end
            put(dx, -1, dz, name)
        end
    end
    flush()

    -- THE EGG: two blocks wide, two blocks tall, and far too big for a hen
    for dx = 0, 1 do
        for dz = 0, 1 do
            prop(dx, 0, dz, N.eggshell, {bramble = true})
            prop(dx, 1, dz, N.eggshell, {bramble = true})
        end
    end
    flush()

    -- the fence the hen ends up on
    prop(2, 0, -3, N.post, {bramble = true})
    for dx = 0, 4 do
        if dx ~= 2 then put(dx, 0, -3, N.post) end
    end
    for _, dx in ipairs({0, 4}) do put(dx, 1, -3, N.plank) end
    flush()

    -- hay, crates, stall, well, lamps, trees
    prop(-7, 0, 3, N.hay) prop(-7, 1, 3, N.hay) prop(-8, 0, 3, N.hay)
    prop(5, 0, 4, N.plank) prop(5, 1, 4, N.plank) prop(6, 0, 4, N.plank)
    prop(6, 0, 5, N.plank)
    for dx = 8, 10 do
        for dz = -6, -4 do
            if dx == 8 or dx == 10 or dz == -6 or dz == -4 then
                prop(dx, 0, dz, N.post)
            end
        end
    end
    for dx = 7, 11 do
        for dz = -7, -3 do prop(dx, 3, dz, N.canvas) end
    end
    prop(-8, 0, -6, N.cobble) prop(-7, 0, -6, N.cobble) prop(-6, 0, -6, N.cobble)
    prop(-8, 0, -5, N.cobble) prop(-6, 0, -5, N.cobble)
    prop(-8, 0, -4, N.cobble) prop(-7, 0, -4, N.cobble) prop(-6, 0, -4, N.cobble)
    prop(-7, 2, -5, N.post) prop(-7, 3, -5, N.canvas)
    prop(-4, 0, -11, N.post) prop(-4, 1, -11, N.post) prop(-4, 2, -11, N.post)
    prop(-4, 3, -11, N.torch)
    prop(7, 0, -9, N.post) prop(7, 1, -9, N.post) prop(7, 2, -9, N.post)
    prop(7, 3, -9, N.torch)
    for _, t in ipairs({{-11, -4}, {10, -10}}) do
        for dy = 0, 3 do prop(t[1], dy, t[2], N.post) end
        for dx = -1, 1 do
            for dz = -1, 1 do
                for dy = 4, 5 do prop(t[1] + dx, dy, t[2] + dz, N.leaf) end
            end
        end
    end
    flush()

    S.built = true
end

-- -------------------------------------------------------------------- acting
-- every actor: a list of keys {t, x, z, y, yaw(degrees)}; a jump is two keys
-- 0.05 s apart, so a cut hides the move and no frame is ever half way
local BLOCK = {
    mira = {
        {0.0,   -1.15, 3.60, 0, -37},
        {11.60, -1.15, 3.60, 0, -37},
        {11.65, -0.95, 3.60, 0, -89},
        {33.00, -0.95, 3.60, 0, -89},
        {33.05, -2.20, -5.40, 0, -18},
        {68.0,  -2.20, -5.40, 0, -18},
    },
    rowan = {
        {0.0,   6.00, -22.00, HIDDEN_Y, 0},
        {7.80,  6.00, -22.00, HIDDEN_Y, 0},
        {7.85,  3.60, 3.65, 0, 88},
        {11.00, 1.15, 3.55, 0, 91},
        {33.00, 1.15, 3.55, 0, 91},
        {33.05, 22.00, -26.00, HIDDEN_Y, 0},
        {68.0,  22.00, -26.00, HIDDEN_Y, 0},
    },
    bramble = {
        -- she never leaves the egg: she sits on it, and it hatches, and she
        -- sits on what is left of it while the sky takes him back
        {0.0,  1.00, 1.00, 2.00, 89},
        {68.0, 1.00, 1.00, 2.00, 89},
    },
    spark = {
        {0.0,   14.00, -24.00, HIDDEN_Y, 0},
        {21.50, 14.00, -24.00, HIDDEN_Y, 0},
        {21.55, 3.55, 2.10, 0, 78},
        {33.00, 3.55, 2.10, 0, 78},
        {33.05, 18.00, -30.00, HIDDEN_Y, 0},
        {68.0,  18.00, -30.00, HIDDEN_Y, 0},
    },
    ember = {
        {0.0,   -18.00, -20.00, HIDDEN_Y, 0},
        {33.00, -18.00, -20.00, HIDDEN_Y, 0},
        {33.05, 1.20, -9.00, 0.00, 126},
        {56.40, 1.20, -9.00, 0.00, 126},
        {58.20, 1.10, -10.20, 0.20, 138},
        {61.00, 1.00, -13.50, 3.40, 150},
        {68.00, -0.90, -21.50, 13.00, 160},
    },
}

local function count_joints(def)
    local n = 0
    for _ in pairs(def.joints) do n = n + 1 end
    return n
end

local function cast_def(id)
    for _, c in ipairs(CAST) do
        if c.id == id then return c end
    end
    return nil
end

local function spawn_cast()
    local o = S.origin
    for id, keys in pairs(BLOCK) do
        local def = cast_def(id)
        if def then
            local a = {id = id, def = def, keys = keys, parts = {}, yaw = 0.0,
                       speaking = nil}
            for _, p in ipairs(def.parts) do
                local centre = {(p.a[1] + p.b[1]) / 2, (p.a[2] + p.b[2]) / 2,
                                (p.a[3] + p.b[3]) / 2}
                local half = {(p.b[1] - p.a[1]) / 2, (p.b[2] - p.a[2]) / 2,
                              (p.b[3] - p.a[3]) / 2}
                local pivot = def.joints[p.j] or {0, 0, 0}
                local e = core.add_entity(v3(o.x + keys[1][2] + centre[1],
                                             o.y + keys[1][4] + centre[2],
                                             o.z + keys[1][3] + centre[3]), "skit:part")
                if e then
                    local tex = TEX[p.m] or DEFAULT_TEX
                    local front = p.f and (TEX[p.f] or tex) or tex
                    e:set_properties({
                        visual_size = {x = half[1] * 2, y = half[2] * 2, z = half[3] * 2},
                        textures = {tex, tex, tex, tex, tex, front},
                    })
                    a.parts[#a.parts + 1] = {
                        obj = e, joint = p.j,
                        rel = v3(centre[1] - pivot[1], centre[2] - pivot[2],
                                 centre[3] - pivot[3]),
                        pivot = v3(pivot[1], pivot[2], pivot[3]),
                        half = v3(half[1], half[2], half[3]),
                        last = v3(1e9, 1e9, 1e9), lastrot = nil,
                    }
                end
            end
            S.actors[#S.actors + 1] = a
            LOG("action", string.format("[skit] %s: %d boxes, %d joints, %.2f blocks tall",
                id, #a.parts, count_joints(def), def.height))
        end
    end
end

-- position of an actor at time t, from its keys
local function actor_pos(a, t)
    local k = a.keys
    if t <= k[1][1] then return k[1][2], k[1][3], k[1][4], rad(k[1][5]) end
    if t >= k[#k][1] then
        local e = k[#k]
        return e[2], e[3], e[4], rad(e[5])
    end
    for i = 1, #k - 1 do
        if t >= k[i][1] and t <= k[i + 1][1] then
            local A, B = k[i], k[i + 1]
            local u = smooth((t - A[1]) / math.max(1e-3, B[1] - A[1]))
            return lerp(A[2], B[2], u), lerp(A[3], B[3], u), lerp(A[4], B[4], u),
                   lerp(rad(A[5]), rad(B[5]), u)
        end
    end
    return k[1][2], k[1][3], k[1][4], rad(k[1][5])
end

local function speed_at(a, t)
    local x0, z0, y0 = actor_pos(a, t - 0.12)
    local x1, z1, y1 = actor_pos(a, t + 0.12)
    return math.sqrt((x1 - x0) ^ 2 + (z1 - z0) ^ 2 + (y1 - y0) ^ 2) / 0.24
end

local function speaking(a, t)
    for _, l in ipairs(LINES) do
        if l.who == a.id and t >= l.t0 - 0.10 and t <= l.t1 + 0.10 then return l end
    end
    return nil
end

-- joint angles at time t: {x = pitch, z = roll} per joint, plus a bob
local function pose(a, t)
    local jp = {}
    local function set(j, x, z) jp[j] = {x = (jp[j] and jp[j].x or 0) + x,
                                         z = (jp[j] and jp[j].z or 0) + z} end
    local def = a.def
    local y = def.joints
    local sp = speed_at(a, t)
    local walking = sp > 0.25
    local bob = 0.0
    local line = speaking(a, t)

    -- legs (and four-legged gaits)
    if y.leg_l and y.leg_r then
        local amp = walking and 0.62 or 0.03
        local f = walking and (5.6 + sp * 0.9) or 1.1
        local sw = math.sin(t * f)
        set("leg_l", amp * sw, 0)
        set("leg_r", -amp * sw, 0)
        if y.fleg_l and y.fleg_r then
            set("fleg_l", -0.5 * amp * sw, 0)
            set("fleg_r", 0.5 * amp * sw, 0)
        end
        if walking then bob = 0.035 * math.abs(sw) end
    end
    -- arms swing against the legs; humans only
    if y.arm_l and y.arm_r then
        if walking then
            local sw = math.sin(t * (5.6 + sp * 0.9))
            set("arm_l", -0.55 * sw * (0.62 / 0.62), 0)
            set("arm_r", 0.55 * sw, 0)
        else
            local idle = math.sin(t * 1.15) * 0.05
            set("arm_l", idle, 0)
            set("arm_r", -idle, 0)
        end
        if line then
            local g = 0.18 * math.sin(t * 5.1) * (a.id == "rowan" and 1.0 or 0.7)
            set("arm_l", -0.35 + g, -0.10)
        end
    end
    -- head: bob, look down at the egg, and nod while speaking
    if y.head then
        local nod = line and (0.085 * math.sin(t * 5.6) + 0.05) or 0
        local drift = math.sin(t * 0.83 + 1.2) * 0.05
        set("head", drift + nod, 0)
    end
    if y.neck then
        set("neck", math.sin(t * 0.71) * 0.035 + (line and 0.04 or 0), 0)
    end
    -- jaw: only opens while that character is speaking
    if y.jaw then
        local open = 0.0
        if line then open = 0.16 + 0.14 * math.abs(math.sin(t * 9.4)) end
        set("jaw", open, 0)
    end
    -- wings: folded, then a flutter, then (for the dragon) the take-off
    if y.wing_l and y.wing_r then
        local fold, flap = 0.0, 0.0
        local breathe = 0.03 * math.sin(t * 1.3)
        if a.id == "bramble" then
            fold = 0.42
            local burst = 0.0
            if t > 21.5 and t < 24.2 then burst = 0.55 * math.abs(math.sin(t * 9.0)) end
            if t > 55.0 then burst = 0.30 * math.abs(math.sin(t * 5.0)) end
            flap = breathe + burst
        elseif a.id == "ember" or a.id == "spark" then
            local spread = smooth((t - 56.0) / 2.2)
            fold = 1.22 * (1.0 - spread) - 0.05
            if t > 58.0 then
                flap = (0.30 + 0.25 * smooth((t - 58.0) / 6.0)) * math.sin((t - 58.0) * 7.2)
            else
                flap = breathe
            end
        end
        set("wing_l", 0.0, fold + flap)
        set("wing_r", 0.0, -(fold + flap))
    end
    -- tail
    if y.tail then
        set("tail", math.sin(t * 0.77 + 0.4) * 0.10, math.sin(t * 0.52) * 0.05)
    end
    if y.tail2 then
        set("tail2", math.sin(t * 0.77 - 0.2) * 0.12, math.sin(t * 0.61) * 0.06)
    end
    return jp, bob, line
end

-- world AABB of one actor at time t
local function actor_aabb(a, t)
    local jp, bob = pose(a, t)
    local o = S.origin
    local ax, az, ay, yaw = actor_pos(a, t)
    local base = v3(o.x + ax, o.y + ay + bob, o.z + az)
    local mn = {1e9, 1e9, 1e9}
    local mx = {-1e9, -1e9, -1e9}
    local centres = {}
    for i, part in ipairs(a.parts) do
        local j = jp[part.joint] or {x = 0, z = 0}
        local rel = vector.rotate(part.rel, {x = j.x, y = 0, z = j.z})
        local local_ = v3(part.pivot.x + rel.x, part.pivot.y + rel.y, part.pivot.z + rel.z)
        local w = vector.rotate(local_, {x = 0, y = yaw, z = 0})
        local c = v3(base.x + w.x, base.y + w.y, base.z + w.z)
        -- columns of R = Ry(yaw) * Rx(jx) * Rz(jz)
        local e = {0, 0, 0}
        for k = 1, 3 do
            local axis = v3(k == 1 and 1 or 0, k == 2 and 1 or 0, k == 3 and 1 or 0)
            local col = vector.rotate(axis, {x = j.x, y = yaw, z = j.z})
            local h = (k == 1 and part.half.x) or (k == 2 and part.half.y) or part.half.z
            e[1] = e[1] + math.abs(col.x) * h
            e[2] = e[2] + math.abs(col.y) * h
            e[3] = e[3] + math.abs(col.z) * h
        end
        centres[i] = {c = c, e = v3(e[1], e[2], e[3]), rot = {x = j.x, y = yaw, z = j.z}}
        if c.x - e[1] < mn[1] then mn[1] = c.x - e[1] end
        if c.y - e[2] < mn[2] then mn[2] = c.y - e[2] end
        if c.z - e[3] < mn[3] then mn[3] = c.z - e[3] end
        if c.x + e[1] > mx[1] then mx[1] = c.x + e[1] end
        if c.y + e[2] > mx[2] then mx[2] = c.y + e[2] end
        if c.z + e[3] > mx[3] then mx[3] = c.z + e[3] end
    end
    return {min = mn, max = mx}, centres, jp, base, yaw
end

local function gap(a, b)
    local best = -1e9
    for i = 1, 3 do
        local d = math.max(b.min[i] - a.max[i], a.min[i] - b.max[i])
        if d > best then best = d end
    end
    return best
end

local function is_hidden(a, t)
    local _, _, ay = actor_pos(a, t)
    return ay < -5.0
end

-- the pre-flight: walk the whole film in maths and find the tightest moment
local function clearance_report()
    local worst, worst_at = 99, nil
    local clashes = 0
    local order = {}
    for i, a in ipairs(S.actors) do order[i] = a end
    table.sort(order, function(p, q) return p.id < q.id end)
    for step = 0, math.floor(DUR * 4) do
        local t = step * 0.25
        local boxes, ids = {}, {}
        for i, a in ipairs(order) do
            boxes[i] = actor_aabb(a, t)
            ids[i] = a.id
        end
        for i = 1, #boxes do
            for j = i + 1, #boxes do
                if not (is_hidden(order[i], t) and is_hidden(order[j], t)) then
                    local g = gap(boxes[i], boxes[j])
                    if g < MARGIN then
                        clashes = clashes + 1
                        if clashes <= 8 then
                            LOG("action", string.format("[skit] CLASH %s/%s t=%.2f gap=%.2f",
                                ids[i], ids[j], t, g))
                        end
                    end
                    if g < worst then worst, worst_at = g, t end
                end
            end
            for _, pr in ipairs(S.props) do
                if not (pr.skip and pr.skip[order[i].id]) and not is_hidden(order[i], t) then
                    local g = gap(boxes[i], pr)
                    if g < MARGIN then
                        clashes = clashes + 1
                        if clashes <= 8 then
                            LOG("action", string.format(
                                "[skit] CLASH %s/scenery t=%.2f gap=%.2f at %d,%d,%d",
                                ids[i], t, g, pr.min[1] - S.origin.x,
                                pr.min[2] - S.origin.y, pr.min[3] - S.origin.z))
                        end
                    end
                    if g < worst then worst, worst_at = g, t end
                end
            end
        end
    end
    LOG("action", string.format("[skit] CLEARANCE min=%.2f at t=%.2f clashes=%d",
        worst, worst_at or 0, clashes))
    LOG("action", "[skit] clearance " .. (clashes == 0 and "OK" or "BAD"))
    return clashes == 0
end

-- ------------------------------------------------------------- the six shots
local SHOTS = {
    {t0 = 0.0, t1 = 11.6, subject = "bramble", cam = {
        {0.0,  off = {-0.30, 1.85, 3.20}, look = {1.05, 2.10, 1.00}},
        {11.2, off = {0.05, 1.82, 2.85}, look = {1.05, 2.15, 1.00}},
    }},
    {t0 = 11.6, t1 = 21.5, subject = "rowan", cam = {
        {11.6, off = {0.10, 1.65, 8.90}, look = {0.10, 1.55, 3.55}},
        {21.0, off = {0.10, 1.62, 8.20}, look = {0.10, 1.52, 3.55}},
    }},
    {t0 = 21.5, t1 = 33.0, subject = "spark", cam = {
        {21.5, off = {3.30, 0.85, 4.50}, look = {3.55, 1.00, 2.10}},
        {32.5, off = {3.45, 0.78, 4.05}, look = {3.55, 0.95, 2.10}},
    }},
    {t0 = 33.0, t1 = 44.0, subject = "ember", cam = {
        {33.0, off = {5.60, 2.00, -2.20}, look = {1.20, 2.50, -9.00}},
        {43.6, off = {5.20, 2.05, -2.90}, look = {1.20, 2.60, -9.00}},
    }},
    {t0 = 44.0, t1 = 56.5, subject = "ember", cam = {
        {44.0, off = {2.60, 1.80, -3.90}, look = {-1.60, 1.60, -6.30}},
        {56.2, off = {3.10, 1.95, -3.30}, look = {-1.20, 1.80, -6.60}},
    }},
    {t0 = 56.5, t1 = 68.0, subject = "ember", cam = {
        {56.5, off = {-3.40, 1.95, -1.80}, look = {0.80, 4.00, -10.00}},
        {62.0, off = {-3.00, 2.10, -2.60}, look = {0.60, 7.00, -13.50}},
        {68.0, off = {-2.60, 2.60, -3.60}, look = {0.50, 10.00, -18.00}},
    }},
}

local function shot_at(t)
    for _, s in ipairs(SHOTS) do
        if t >= s.t0 and t < s.t1 then return s end
    end
    return SHOTS[#SHOTS]
end

local function camera_at(t)
    local s = shot_at(t)
    local k = s.cam
    local a, b = k[1], k[#k]
    if t <= k[1][1] then
        a, b = k[1], k[1]
    elseif t >= k[#k][1] then
        a, b = k[#k], k[#k]
    else
        for i = 1, #k - 1 do
            if t >= k[i][1] and t <= k[i + 1][1] then a, b = k[i], k[i + 1] break end
        end
    end
    local u = (a == b) and 0.0 or smooth((t - a[1]) / math.max(1e-3, b[1] - a[1]))
    local o = S.origin
    return v3(o.x + lerp(a.off[1], b.off[1], u),
              o.y + lerp(a.off[2], b.off[2], u),
              o.z + lerp(a.off[3], b.off[3], u)),
           v3(o.x + lerp(a.look[1], b.look[1], u),
              o.y + lerp(a.look[2], b.look[2], u),
              o.z + lerp(a.look[3], b.look[3], u))
end

local function framing_report()
    local ok = true
    for _, s in ipairs(SHOTS) do
        local t = s.t0 + 0.6
        local cam = camera_at(t)
        local a, near = nil, nil
        for _, act in ipairs(S.actors) do
            if act.id == s.subject then a = act end
        end
        if a then
            local ax, az, ay = actor_pos(a, t)
            local o = S.origin
            local cx, cy, cz = o.x + ax, o.y + ay + a.def.height * 0.5, o.z + az
            local d = math.sqrt((cam.x - cx) ^ 2 + (cam.y - cy) ^ 2 + (cam.z - cz) ^ 2)
            local frac = a.def.height / (2 * math.max(0.4, d) * TAN_HALF)
            near = a.id
            local flag = (frac > 0.22 and frac < 1.15) and "ok" or "BAD"
            if flag == "BAD" then ok = false end
            LOG("action", string.format(
                "[skit] FRAMING t=%.1f shot=%s near=%s dist=%.2f frac=%.2f %s",
                t, s.subject, tostring(near), d, frac, flag))
        else
            ok = false
            LOG("action", "[skit] FRAMING shot=" .. s.subject .. " has no actor")
        end
    end
    LOG("action", "[skit] framing " .. (ok and "OK" or "BAD"))
    return ok
end

-- ------------------------------------------------------------------ the take
local function aim(player, pos, target)
    local dx, dy, dz = target.x - pos.x, target.y - pos.y, target.z - pos.z
    local horiz = math.max(1e-6, math.sqrt(dx * dx + dz * dz))

    if not S.cal then
        local cands = {{1, 1}, {-1, 1}, {1, -1}, {-1, -1}}
        local best, best_dot = cands[1], -2
        for _, c in ipairs(cands) do
            player:set_look_horizontal(math.atan2(c[1] * dx, c[2] * dz), true)
            local d = player:get_look_dir()
            if d then
                local dot = (d.x * dx + d.z * dz) / horiz
                if dot > best_dot then best, best_dot = c, dot end
            end
        end
        local sp, sp_dot = 1, -2
        for _, s in ipairs({1, -1}) do
            player:set_look_vertical(s * math.atan2(dy, horiz), true)
            local d = player:get_look_dir()
            if d then
                local len = math.max(1e-6, math.sqrt(dx * dx + dy * dy + dz * dz))
                local dot = (d.y * dy) / len
                if dot > sp_dot then sp, sp_dot = s, dot end
            end
        end
        S.cal = {x = best[1], z = best[2], p = sp}
        LOG("action", string.format("[skit] look convention yaw(%d,%d) pitch(%d)",
            S.cal.x, S.cal.z, S.cal.p))
    end

    local c = S.cal
    player:set_look_horizontal(math.atan2(c.x * dx, c.z * dz), true)
    player:set_look_vertical(c.p * math.atan2(dy, horiz), true)
end

local function start_timeline()
    S.t0 = US() / 1e6
    local f = io.open(core.get_worldpath() .. "/skit_t0", "w")
    if f then f:write(string.format("%.3f", S.t0)) f:close() end
    LOG("action", "[skit] T0 marker written - film running")
end

local today = 0
local function step(t, apply)
    local pos, target = camera_at(t)
    pcall(function()
        S.player:set_pos(pos)
        aim(S.player, pos, target)
    end)
    for _, a in ipairs(S.actors) do
        local _, centres, jp, base, yaw = actor_aabb(a, t)
        if apply and base.y > S.origin.y - 5.0 then
            for i, part in ipairs(a.parts) do
                local b = centres[i]
                local moved = math.abs(b.c.x - part.last.x) + math.abs(b.c.y - part.last.y)
                              + math.abs(b.c.z - part.last.z)
                if moved > 0.0015 or not part.lastrot then
                    part.last = b.c
                    part.lastrot = b.rot
                    pcall(function()
                        part.obj:set_pos(b.c)
                        part.obj:set_rotation(b.rot)
                    end)
                end
            end
        end
    end
    -- the light: morning for the first half, dusk for "six months later"
    local want = t < 33.0 and 0.32 or (t < 56.0 and 0.70 or 0.78)
    if want ~= today then
        today = want
        pcall(function() core.set_timeofday(want) end)
    end
end

core.register_globalstep(function(dtime)
    if not S.player or not S.built or not S.t0 then return end
    S.steps = S.steps + 1
    local t = US() / 1e6 - S.t0
    if t > DUR + 2.0 then return end
    local ok, err = pcall(step, t, true)
    if not ok then
        S.errors = S.errors + 1
        if S.errors < 4 then LOG("warning", "[skit] step error: " .. tostring(err)) end
    end
    if S.steps % 4 == 0 then
        pcall(function()
            S.player:hud_set_flags({hotbar = false, healthbar = false,
                                    crosshair = false, wielditem = false,
                                    breathbar = false, minimap = false, chat = false})
        end)
    end
end)

local function on_join(player)
    S.player = player
    pcall(function() player:set_physics_override({speed = 0, jump = 0, gravity = 0}) end)
    pcall(function() player:set_armor_groups({immortal = 1}) end)
    pcall(function()
        player:hud_set_flags({hotbar = false, healthbar = false, crosshair = false,
                              wielditem = false, breathbar = false, minimap = false,
                              chat = false})
    end)
    pcall(function() player:set_clouds({density = 0.35, thickness = 4}) end)
    pcall(function() core.set_timeofday(0.32) end)

    core.after(1.0, function()
        local ok, err = pcall(build_set, player)
        if not ok then LOG("warning", "[skit] build_set failed: " .. tostring(err)) end
        local ok2, err2 = pcall(spawn_cast)
        if not ok2 then LOG("warning", "[skit] cast failed: " .. tostring(err2)) end
        core.after(3.0, function()
            local o = S.origin
            pcall(function() player:set_pos(v3(o.x - 0.55, o.y + 1.75, o.z + 3.15)) end)
            local framed = framing_report()
            local clear = clearance_report()
            if framed and clear then
                core.after(1.5, start_timeline)
            else
                LOG("warning", "[skit] refusing to shoot: the shot would be wrong")
            end
        end)
    end)
end

core.register_on_joinplayer(on_join)
LOG("action", "[skit] film loaded, " .. #CAST .. " characters, " .. #LINES .. " lines")
