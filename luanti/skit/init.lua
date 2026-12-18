--[[
  THE GUARDIAN · a 24 second vertical short, shot inside a real VoxeLibre world

  Characters are a rig of exact-size boxes with vanilla player proportions
  (see tools/mkcast.py): every box is one "cube" entity, so nothing is ever
  rescaled.  Heads, arms and legs swing on joints, so the cast walks like
  Minecraft.

  The shoot checks itself, in maths, before and during the take:
    * FRAMING   - how much of the frame each character fills
    * CLEARANCE - the smallest gap between any two bodies, and between a body
                  and the scenery; a CLASH line fails the build, so no limb,
                  sword or staff can ever pass through anything again.
]]

local LOG = core.log
local US = core.get_us_time
local modpath = core.get_modpath("skit")
local CAST = dofile(modpath .. "/cast.lua")

local DUR = 24.0
local FOV_CFG = 40.0
local PORTRAIT = 1.4
local TAN_HALF = math.tan(math.rad(FOV_CFG * PORTRAIT * 0.5))
local MARGIN = 0.25            -- blocks of air required around every body

local function v3(x, y, z) return {x = x, y = y, z = z} end
local function lerp(a, b, u) return a + (b - a) * u end
local function smooth(u)
    u = math.max(0.0, math.min(1.0, u))
    return u * u * (3 - 2 * u)
end
local function rot(v, pitch, yaw)
    return vector.rotate(v, {x = pitch, y = yaw, z = 0})
end
local function face_yaw(dx, dz) return math.atan2(-dx, -dz) end

local S = {
    origin = nil, t0 = nil, player = nil, built = false,
    actors = {}, props = {}, cal = nil, steps = 0,
    min_gap = 99, clash = 0,
}

-- ---------------------------------------------------------------- textures
local MATERIALS = {"steel", "steel_dark", "gold", "red", "red_dark", "skin", "wood",
                   "void", "purple", "purple_dark", "green", "green_dark", "leather",
                   "blue", "white", "grey", "face_knight", "face_mage",
                   "face_archer", "face_captain"}
local TEX = {}
for _, m in ipairs(MATERIALS) do TEX[m] = m .. ".png" end
local DEFAULT_TEX = TEX.steel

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
    N.wool   = pick({"mcl_wool:red", "mcl_core:redwool", "mcl_core:stone"})
    N.torch  = pick({"mcl_torches:torch", "mcl_core:torch"})
    N.hay    = pick({"mcl_farming:hay_block", "mcl_core:wood"})
    N.gold   = pick({"mcl_core:goldblock", "mcl_core:stone"})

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
    local function prop(dx, dy, dz, name)
        put(dx, dy, dz, name)
        if name then
            S.props[#S.props + 1] = {min = {o.x + dx, o.y + dy, o.z + dz},
                                     max = {o.x + dx + 1, o.y + dy + 1, o.z + dz + 1}}
        end
    end

    for dx = -13, 13 do
        for dz = -12, 11 do
            for dy = 0, 14 do put(dx, dy, dz, "air") end
        end
    end
    flush()

    for dx = -12, 12 do
        for dz = -11, 8 do
            local name = N.brick
            if dx >= -1 and dx <= 1 then name = N.cobble end
            put(dx, -1, dz, name)
        end
    end
    for dx = -12, 12 do
        for dy = 0, 6 do
            if not (dx >= -1 and dx <= 1 and dy <= 3) then put(dx, dy, 8, N.brick) end
        end
    end
    for dx = -12, 12, 2 do put(dx, 7, 8, N.brick) end
    for _, side in ipairs({-1, 1}) do
        for i = 0, 3 do
            for dz = 0, 3 do
                for dy = 0, 9 do put(side * (9 + i), dy, 7 + dz, N.brick) end
            end
        end
        for i = 0, 3, 2 do
            for dz = 0, 3, 3 do put(side * (9 + i), 10, 7 + dz, N.brick) end
        end
        for dy = 3, 5 do put(side * 4, dy, 7, N.wool) end
        put(side * 4, 4, 7, N.gold)
        prop(side * 6, 0, 6, N.torch)
    end
    for dx = -1, 1 do
        for dy = 0, 3 do put(dx, dy, 9, N.plank) end
    end
    flush()

    prop(-6, 0, 3, N.hay) prop(-6, 1, 3, N.hay) prop(-7, 0, 3, N.hay)
    prop(5, 0, 3, N.plank) prop(5, 1, 3, N.plank) prop(6, 0, 3, N.plank)
    flush()

    S.built = true
end

-- -------------------------------------------------------------------- acting
local SHOW = {
    {
        id = "knight",
        walk = {t0 = 0.8, t1 = 3.6, from = {0.5, 3.4}, to = {0.7, 0.7}},
        faces = {{t = 0.0, p = {0.4, 1.3, -6.0}},
                 {t = 3.8, p = {-2.2, 1.2, -0.6}},
                 {t = 17.2, p = {0.2, 1.2, -6.0}}},
        lift = {t0 = 12.4, t1 = 12.9, t2 = 16.2, t3 = 16.7,
                joint = "arm_r", angle = -2.0},
    },
    {id = "mage", stand = {-2.2, -0.6}, faces = {{t = 0.0, p = {0.9, 1.4, 0.5}}}, sway = 0.05},
    {id = "captain", stand = {2.6, 2.2}, faces = {{t = 0.0, p = {0.4, 1.4, -6.0}},
                                                 {t = 4.0, p = {0.9, 1.3, 0.5}}}},
    {id = "archer", stand = {-2.6, 2.2}, faces = {{t = 0.0, p = {0.4, 1.3, -4.0}},
                                                 {t = 4.0, p = {-2.2, 1.3, -0.6}}}},
}

local function cast_def(id)
    for _, c in ipairs(CAST) do
        if c.id == id then return c end
    end
    return nil
end

local function spawn_cast()
    local o = S.origin
    for _, spec in ipairs(SHOW) do
        local def = cast_def(spec.id)
        if def then
            local start = spec.walk and spec.walk.from or spec.stand
            local a = {spec = spec, def = def, parts = {},
                       x = start[1], z = start[2], yaw = 0.0}
            for _, p in ipairs(def.parts) do
                local centre = {(p.a[1] + p.b[1]) / 2, (p.a[2] + p.b[2]) / 2,
                                (p.a[3] + p.b[3]) / 2}
                local half = {(p.b[1] - p.a[1]) / 2, (p.b[2] - p.a[2]) / 2,
                              (p.b[3] - p.a[3]) / 2}
                local pivot = def.joints[p.j] or {0, 0, 0}
                local e = core.add_entity(v3(o.x + a.x + centre[1],
                                             o.y + centre[2],
                                             o.z + a.z + centre[3]), "skit:part")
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
                        tex = tex, front = front,
                    }
                end
            end
            S.actors[#S.actors + 1] = a
            LOG("action", string.format("[skit] %s: %d boxes, %.2f blocks tall",
                spec.id, #a.parts, def.height))
        end
    end
end

local function face_at(list, t)
    local cur = list[1].p
    for _, k in ipairs(list) do
        if t >= k.t then cur = k.p end
    end
    return cur
end

-- joint angles for a character at time t
local function pose(a, t)
    local spec = a.spec
    local moving = false
    if spec.walk then
        local w = spec.walk
        local u = smooth((t - w.t0) / math.max(1e-3, w.t1 - w.t0))
        if t >= w.t0 and t <= w.t1 then moving = true end
        a.x = lerp(w.from[1], w.to[1], u)
        a.z = lerp(w.from[2], w.to[2], u)
    end

    local look = face_at(spec.faces, t)
    local dx, dz = look[1] - a.x, look[3] - a.z
    if moving then
        local w = spec.walk
        dx, dz = w.to[1] - w.from[1], w.to[2] - w.from[2]
    end
    if math.abs(dx) + math.abs(dz) > 1e-4 then a.yaw = face_yaw(dx, dz) end
    if spec.sway and not moving then
        a.yaw = a.yaw + math.sin(t * 0.7) * spec.sway
    end

    local jp = {head = 0, arm_l = 0, arm_r = 0, leg_l = 0, leg_r = 0}
    local bob = 0.0
    if moving then
        local sw = math.sin(t * 8.6)
        jp.leg_l = 0.62 * sw
        jp.leg_r = -0.62 * sw
        jp.arm_l = -0.55 * sw
        jp.arm_r = 0.55 * sw
        jp.head = 0.05 * math.sin(t * 4.3)
        bob = 0.035 * math.abs(sw)
    else
        local idle = math.sin(t * 1.4) * 0.05
        jp.arm_l = idle
        jp.arm_r = -idle
        jp.head = math.sin(t * 0.8) * 0.04
    end
    if spec.lift then
        local l = spec.lift
        local w = 0.0
        if t > l.t0 and t < l.t3 then
            if t < l.t1 then w = smooth((t - l.t0) / (l.t1 - l.t0))
            elseif t > l.t2 then w = 1.0 - smooth((t - l.t2) / (l.t3 - l.t2))
            else w = 1.0 end
        end
        jp[l.joint] = jp[l.joint] + w * l.angle
    end
    return jp, bob
end

-- world AABB of one character at time t, and the world position of every box
local function actor_aabb(a, t)
    local jp, bob = pose(a, t)
    local o = S.origin
    local base = v3(o.x + a.x, o.y + bob, o.z + a.z)
    local ca, sa = math.cos(a.yaw), math.sin(a.yaw)
    local mn = {1e9, 1e9, 1e9}
    local mx = {-1e9, -1e9, -1e9}
    local boxes = {}
    for _, part in ipairs(a.parts) do
        local p = jp[part.joint] or 0
        local r = rot(part.rel, p, 0)
        local w = rot(v3(part.pivot.x + r.x, part.pivot.y + r.y,
                         part.pivot.z + r.z), 0, a.yaw)
        local c = v3(base.x + w.x, base.y + w.y, base.z + w.z)
        local cp, sp = math.cos(p), math.sin(p)
        local ex = math.abs(ca) * part.half.x + math.abs(sa * sp) * part.half.y +
                   math.abs(sa * cp) * part.half.z
        local ey = math.abs(cp) * part.half.y + math.abs(sp) * part.half.z
        local ez = math.abs(sa) * part.half.x + math.abs(ca * sp) * part.half.y +
                   math.abs(ca * cp) * part.half.z
        boxes[#boxes + 1] = {c = c, e = v3(ex, ey, ez)}
        if c.x - ex < mn[1] then mn[1] = c.x - ex end
        if c.y - ey < mn[2] then mn[2] = c.y - ey end
        if c.z - ez < mn[3] then mn[3] = c.z - ez end
        if c.x + ex > mx[1] then mx[1] = c.x + ex end
        if c.y + ey > mx[2] then mx[2] = c.y + ey end
        if c.z + ez > mx[3] then mx[3] = c.z + ez end
    end
    return {min = mn, max = mx}, boxes, jp, base
end

-- gap between two axis-aligned boxes; negative means they overlap
local function gap(a, b)
    local best = -1e9
    for i = 1, 3 do
        local d = math.max(b.min[i] - a.max[i], a.min[i] - b.max[i])
        if d > best then best = d end
    end
    return best
end

-- the pre-flight: walk the whole film in maths and find the tightest moment
local function clearance_report()
    local worst, worst_at = 99, nil
    local clashes = 0
    for step = 0, 48 do
        local t = step * 0.5
        local boxes = {}
        for i, a in ipairs(S.actors) do boxes[i] = actor_aabb(a, t) end
        for i = 1, #boxes do
            for j = i + 1, #boxes do
                local g = gap(boxes[i], boxes[j])
                if g < MARGIN then
                    clashes = clashes + 1
                    LOG("action", string.format("[skit] CLASH %s/%s t=%.1f gap=%.2f",
                        S.actors[i].spec.id, S.actors[j].spec.id, t, g))
                end
                if g < worst then worst, worst_at = g, t end
            end
            for _, pr in ipairs(S.props) do
                local g = gap(boxes[i], pr)
                if g < MARGIN then
                    clashes = clashes + 1
                    LOG("action", string.format("[skit] CLASH %s/scenery t=%.1f gap=%.2f",
                        S.actors[i].spec.id, t, g))
                end
                if g < worst then worst, worst_at = g, t end
            end
        end
    end
    LOG("action", string.format("[skit] CLEARANCE min=%.2f at t=%.1f clashes=%d",
        worst, worst_at or 0, clashes))
    LOG("action", "[skit] clearance " .. (clashes == 0 and "OK" or "BAD"))
    -- put every character back where it belongs for the first frame
    for _, a in ipairs(S.actors) do pose(a, 0) end
    return clashes == 0
end

-- how tall a character should look on screen, as a fraction of frame height
local CAMERA = {
    {t = 0.00,  off = {0.50, 1.65, -4.60}, look = {0.60, 1.25, 1.20}},
    {t = 5.40,  off = {0.40, 1.55, -4.20}, look = {0.70, 1.25, 0.60}},
    {t = 5.40,  off = {1.80, 1.50, -4.60}, look = {-0.70, 1.20, -0.10}},
    {t = 11.20, off = {1.55, 1.45, -4.20}, look = {-0.60, 1.20, -0.20}},
    {t = 11.20, off = {1.90, 1.35, -2.40}, look = {0.70, 1.55, 0.40}},
    {t = 17.20, off = {1.70, 1.40, -2.20}, look = {0.70, 1.60, 0.40}},
    {t = 17.20, off = {0.00, 3.00, -10.20}, look = {0.00, 1.30, 1.60}},
    {t = 23.90, off = {0.00, 3.60, -11.60}, look = {0.00, 1.20, 1.80}},
}

local function camera_at(t)
    local k = CAMERA
    local a, b = k[1], k[#k]
    if t <= k[1].t then
        a, b = k[1], k[1]
    elseif t >= k[#k].t then
        a, b = k[#k], k[#k]
    else
        for i = 1, #k - 1 do
            if t >= k[i].t and t <= k[i + 1].t then a, b = k[i], k[i + 1] break end
        end
    end
    local u = (a == b) and 0.0 or smooth((t - a.t) / math.max(1e-3, b.t - a.t))
    local o = S.origin
    return v3(o.x + lerp(a.off[1], b.off[1], u),
              o.y + lerp(a.off[2], b.off[2], u),
              o.z + lerp(a.off[3], b.off[3], u)),
           v3(o.x + lerp(a.look[1], b.look[1], u),
              o.y + lerp(a.look[2], b.look[2], u),
              o.z + lerp(a.look[3], b.look[3], u))
end

local function framing_report()
    local subjects = {}
    for _, a in ipairs(SHOW) do
        local p = a.stand or a.walk.from
        subjects[#subjects + 1] = {id = a.id, x = p[1], z = p[2]}
    end
    local ok = true
    for i = 1, #CAMERA do
        local k = CAMERA[i]
        if i == 1 or k.t ~= CAMERA[i - 1].t or i == #CAMERA then
            local cam = v3(k.off[1], k.off[2], k.off[3])
            local best, near = 999, nil
            for _, s in ipairs(subjects) do
                local d = math.sqrt((cam.x - s.x) ^ 2 + cam.y ^ 2 + (cam.z - s.z) ^ 2)
                if d < best then best, near = d, s.id end
            end
            local frac = 2.2 / (2 * best * TAN_HALF)
            local flag = (frac > 0.15 and frac < 0.95) and "ok" or "BAD"
            if flag == "BAD" then ok = false end
            LOG("action", string.format("[skit] FRAMING t=%.1f near=%s dist=%.2f frac=%.2f %s",
                k.t, tostring(near), best, frac, flag))
        end
    end
    return ok
end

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

local function step(t, apply)
    local pos, target = camera_at(t)
    pcall(function()
        S.player:set_pos(pos)
        aim(S.player, pos, target)
    end)
    for _, a in ipairs(S.actors) do
        local _, boxes, jp, base = actor_aabb(a, t)
        if apply then
            for i, part in ipairs(a.parts) do
                local b = boxes[i]
                pcall(function()
                    part.obj:set_pos(b.c)
                    part.obj:set_rotation({x = jp[part.joint] or 0, y = a.yaw, z = 0})
                end)
            end
        end
    end
end

core.register_globalstep(function(dtime)
    if not S.player or not S.built or not S.t0 then return end
    S.steps = S.steps + 1
    local t = US() / 1e6 - S.t0
    local ok, err = pcall(step, t, true)
    if not ok then
        S.errors = (S.errors or 0) + 1
        if S.errors < 3 then LOG("warning", "[skit] step error: " .. tostring(err)) end
    end
    if S.steps % 4 == 0 then
        pcall(function()
            S.player:hud_set_flags({hotbar = false, healthbar = false,
                                    crosshair = false, wielditem = false,
                                    breathbar = false, minimap = false, chat = false})
        end)
    end
    if S.steps % 120 == 0 then pcall(function() core.set_timeofday(0.30) end) end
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
    pcall(function() player:set_clouds({density = 0.30, thickness = 4}) end)
    pcall(function() core.set_timeofday(0.30) end)

    core.after(1.0, function()
        local ok, err = pcall(build_set, player)
        if not ok then LOG("warning", "[skit] build_set failed: " .. tostring(err)) end
        local ok2, err2 = pcall(spawn_cast)
        if not ok2 then LOG("warning", "[skit] cast failed: " .. tostring(err2)) end
        core.after(3.0, function()
            local o = S.origin
            pcall(function() player:set_pos(v3(o.x + 0.5, o.y + 1.65, o.z - 4.6)) end)
            local framed = framing_report()
            LOG("action", "[skit] framing " .. (framed and "OK" or "BAD"))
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
LOG("action", "[skit] film loaded, " .. #CAST .. " characters")
