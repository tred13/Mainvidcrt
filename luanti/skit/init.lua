--[[
  DINNER, EVENTUALLY - a 75 second vertical short, shot inside a real
  VoxeLibre world.

  A wolf explains, at length, how he is going to eat a sheep.  He digs a hole
  and falls in it.  He stands under an anvil and bites the rope.  He pushes a
  bale of hay and it comes back.  He hauls the anvil up a pulley and then
  stands underneath it again.  The sheep eats grass throughout.

  Nothing here is animated by hand:

    tools/motion.py   a physics simulation (gravity 26, restitution, contact,
                      rope tension) sampled at 30 Hz -> motion.lua.  Every
                      position in the film obeys it; there are no teleports.
    tools/camera.py   solves each frame of each shot, then projects all eight
                      corners of every subject back into the frame and refuses
                      any shot that would cut a body.
    tools/scenery.py  the set, one block at a time; the camera department uses
                      the same list to be sure nothing is between lens and actor.

  Characters are rigs of exact-size boxes: every box is one "cube" entity, so
  the renderer never rescales anything.  Joints are named by role (head, jaw,
  leg, wing, tail), and the same code poses a wolf, a sheep and a chicken.
]]

local LOG = core.log
local US = core.get_us_time
local modpath = core.get_modpath("skit")
local MOT = dofile(modpath .. "/motion.lua")
local CAM = dofile(modpath .. "/camera.lua")
local SET = dofile(modpath .. "/scenery.lua")
local CAST = dofile(modpath .. "/cast.lua")
local LINES = dofile(modpath .. "/lines.lua")

local DUR = MOT.dur
local HZ = MOT.hz
local NF = MOT.n
local MARGIN = 0.02            -- blocks of air we insist on between bodies
local FOV = 40.0
local PORTRAIT = 1.4
local TAN_V = math.tan(CAM.vfov * 0.5)
local TAN_H = math.tan(CAM.hfov * 0.5)

local function v3(x, y, z) return {x = x, y = y, z = z} end
local function rad(d) return math.rad(d) end

local S = {
    origin = nil, t0 = nil, player = nil, built = false,
    actors = {}, props = {}, cal = nil, steps = 0,
    worst_gap = 99, clashes = 0, clip = 0, clip_worst = 0, errors = 0,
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

local KIND = {
    hay = {"mcl_farming:hay_block", "mcl_core:hay_block", "mcl_core:wood"},
    post = {"mcl_core:tree", "mcl_core:wood"},
    fence = {"mcl_core:tree", "mcl_core:wood"},
    rail = {"mcl_core:wood", "mcl_core:tree"},
    bush = {"mcl_core:leaves", "mcl_core:darkleaves", "mcl_core:grass"},
    flower = {"mcl_flowers:dandelion", "mcl_core:grass"},
    tuft = {"mcl_flowers:tallgrass", "mcl_flowers:dandelion", "mcl_core:grass"},
    dirt = {"mcl_core:dirt", "mcl_core:dirt_with_grass"},
    dug = {"air"},
    grass = {"mcl_core:dirt_with_grass", "mcl_core:dirt", "mcl_core:stone"},
}

local function build_set(player)
    local p = player:get_pos()
    local gy = find_surface(v3(math.floor(p.x), math.floor(p.y) + 2, math.floor(p.z)))
    local o = v3(math.floor(p.x), gy + 1, math.floor(p.z))
    S.origin = o
    LOG("action", "[skit] origin " .. core.pos_to_string(o))

    for k, list in pairs(KIND) do N[k] = pick(list) end
    N.grass = N.grass or pick({"mcl_core:stone"})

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

    local g = SET.ground
    for dx = g.x0 - 1, g.x1 + 1 do
        for dz = g.z0 - 1, g.z1 + 1 do
            for dy = 0, 16 do put(dx, dy, dz, "air") end
        end
    end
    flush()
    for dx = g.x0, g.x1 do
        for dz = g.z0, g.z1 do put(dx, -1, dz, N.grass) end
    end
    flush()
    for _, n in ipairs(SET.nodes) do
        local kind = n[1]
        put(n[2], n[3], n[4], N[kind] or N.grass)
        if kind ~= "dug" and kind ~= "flower" and kind ~= "tuft" and kind ~= "dirt" then
            S.props[#S.props + 1] = {
                min = {o.x + n[2], o.y + n[3], o.z + n[4]},
                max = {o.x + n[2] + 1, o.y + n[3] + 1, o.z + n[4] + 1},
            }
        end
    end
    flush()
    S.built = true
end

-- ------------------------------------------------------------------- players
local function cast_def(id)
    for _, c in ipairs(CAST) do
        if c.id == id then return c end
    end
    return nil
end

local function spawn_box(pos, size, tex, face)
    local e = core.add_entity(pos, "skit:part")
    if not e then return nil end
    local t = TEX[tex] or DEFAULT_TEX
    e:set_properties({
        visual_size = {x = size[1] * 2, y = size[2] * 2, z = size[3] * 2},
        textures = {t, t, t, t, t, (face and TEX[face]) or t},
    })
    return e
end

local ACTORS = {"wick", "wooly", "pip", "anvil", "bale"}

local function spawn_cast()
    local o = S.origin
    for _, id in ipairs(ACTORS) do
        local def = cast_def(id)
        local tab = MOT.actors[id]
        if def and tab then
            local a = {id = id, def = def, tab = tab, parts = {}, last = nil}
            for _, p in ipairs(def.parts) do
                local centre = {(p.a[1] + p.b[1]) / 2, (p.a[2] + p.b[2]) / 2,
                                (p.a[3] + p.b[3]) / 2}
                local half = {(p.b[1] - p.a[1]) / 2, (p.b[2] - p.a[2]) / 2,
                              (p.b[3] - p.a[3]) / 2}
                local pivot = def.joints[p.j] or {0, 0, 0}
                local e = spawn_box(v3(o.x + tab[1], o.y + tab[2], o.z + tab[3]),
                                    half, p.m, p.f)
                if e then
                    a.parts[#a.parts + 1] = {
                        obj = e, joint = p.j,
                        rel = v3(centre[1] - pivot[1], centre[2] - pivot[2],
                                 centre[3] - pivot[3]),
                        pivot = v3(pivot[1], pivot[2], pivot[3]),
                        half = v3(half[1], half[2], half[3]),
                        vidsize = {x = half[1] * 2, y = half[2] * 2, z = half[3] * 2},
                        last = v3(1e9, 1e9, 1e9), lastrot = nil,
                    }
                end
            end
            S.actors[#S.actors + 1] = a
            LOG("action", string.format("[skit] %s: %d boxes, %.2f blocks tall",
                id, #a.parts, def.height))
        end
    end
    -- the two thin props that are not part of anybody: the arm and the rope
    S.props_ent = {
        post = spawn_box(v3(o.x - 3.60, o.y + 1.55, o.z + 1.60), {0.09, 1.60, 0.09},
                         "hay_dark"),
        beam = spawn_box(v3(o.x - 3.60, o.y + 3.02, o.z + 1.00), {0.09, 0.09, 0.62},
                         "hay_dark"),
        rope = spawn_box(v3(o.x - 3.60, o.y + 2.6, o.z + 0.40), {0.05, 0.30, 0.05},
                         "linen"),
    }
end

-- --------------------------------------------------------------------- pose
local function line_at(id, t)
    for _, l in ipairs(LINES) do
        if l.who == id and t >= l.t0 - 0.08 and t <= l.t1 + 0.08 then return l end
    end
    return nil
end

-- joint angles for a state, plus lip sync from the same table the subtitles
-- and the voices are cut from
local function pose_of(a, t, st)
    local jp = {}
    local function set(j, x, z)
        if not jp[j] then jp[j] = {x = 0, z = 0} end
        jp[j].x = jp[j].x + (x or 0)
        jp[j].z = jp[j].z + (z or 0)
    end
    local y = a.def.joints
    local line = line_at(a.id, t)
    local walk = (st == 1)
    local air = (st == 2)
    local lie = (st == 3)
    local bite = (st == 4)
    local strain = (st == 5)
    local graze = (st == 6)

    if not lie then
        local amp = walk and 0.55 or (air and 0.30 or 0.04)
        local f = 7.4
        local sw = math.sin(t * f)
        if y.leg_l then set("leg_l", amp * sw) end
        if y.leg_r then set("leg_r", -amp * sw) end
        if y.fleg_l then set("fleg_l", -0.55 * amp * sw - (air and 0.55 or 0)) end
        if y.fleg_r then set("fleg_r", 0.55 * amp * sw - (air and 0.55 or 0)) end
    else
        if y.leg_l then set("leg_l", 0.10) end
        if y.leg_r then set("leg_r", -0.10) end
        if y.fleg_l then set("fleg_l", 0.16) end
        if y.fleg_r then set("fleg_r", -0.16) end
    end

    if graze and y.head then
        set("head", 0.55 + 0.07 * math.sin(t * 2.1))
    elseif lie and y.head then
        set("head", -0.32)
    elseif strain and y.head then
        set("head", 0.16 + 0.03 * math.sin(t * 13.0))
    elseif y.head then
        local nod = line and (0.075 * math.sin(t * 5.6) + 0.04) or 0
        set("head", 0.05 * math.sin(t * 0.83) + nod)
    end
    if y.neck then
        set("neck", 0.04 * math.sin(t * 0.71) + (line and 0.03 or 0))
    end
    if y.jaw then
        local open = 0.0
        if line then open = 0.15 + 0.13 * math.abs(math.sin(t * 9.4)) end
        if bite then open = math.max(open, 0.20 + 0.16 * math.abs(math.sin(t * 11.0))) end
        if strain then open = math.max(open, 0.10 + 0.10 * math.abs(math.sin(t * 6.0))) end
        set("jaw", open)
    end
    if y.wing_l then set("wing_l", 0, 0.05 * math.sin(t * 1.7)) end
    if y.wing_r then set("wing_r", 0, -0.05 * math.sin(t * 1.7)) end
    if y.tail then
        set("tail", math.sin(t * 0.77 + 0.4) * 0.10, math.sin(t * 0.52) * 0.05)
    end
    return jp
end

-- world placement of every box of one actor at frame i
local function pose_actor(a, i, rest)
    local tab = a.tab
    local base = (i - 1) * 8
    local x, y, z = tab[base + 1], tab[base + 2], tab[base + 3]
    local yaw, pitch, roll = tab[base + 4], tab[base + 5], tab[base + 6]
    local hidden = tab[base + 7] == 1
    local st = tab[base + 8]
    local o = S.origin
    local t = (i - 1) / HZ
    -- the pre-flight checks the rest pose, exactly like tools/camera.py, so
    -- the two gates can never disagree about the same frame
    local jp = rest and {} or pose_of(a, t, st)
    local mn, mx = {1e9, 1e9, 1e9}, {-1e9, -1e9, -1e9}
    local out = {}
    for k, part in ipairs(a.parts) do
        local j = jp[part.joint] or {x = 0, z = 0}
        local rel = vector.rotate(part.rel, {x = j.x, y = 0, z = j.z})
        local loc = v3(part.pivot.x + rel.x, part.pivot.y + rel.y,
                       part.pivot.z + rel.z)
        local w = vector.rotate(loc, {x = pitch, y = yaw, z = roll})
        local c = v3(o.x + x + w.x, o.y + y + w.y, o.z + z + w.z)
        local rot = {x = pitch + j.x, y = yaw, z = roll + j.z}
        local e = {0, 0, 0}
        for ax = 1, 3 do
            local axis = v3(ax == 1 and 1 or 0, ax == 2 and 1 or 0, ax == 3 and 1 or 0)
            local col = vector.rotate(axis, rot)
            local h = (ax == 1 and part.half.x) or (ax == 2 and part.half.y) or part.half.z
            e[1] = e[1] + math.abs(col.x) * h
            e[2] = e[2] + math.abs(col.y) * h
            e[3] = e[3] + math.abs(col.z) * h
        end
        out[k] = {c = c, e = e, rot = rot}
        if not hidden then
            local lo = {c.x - e[1], c.y - e[2], c.z - e[3]}
            local hi = {c.x + e[1], c.y + e[2], c.z + e[3]}
            for q = 1, 3 do
                if lo[q] < mn[q] then mn[q] = lo[q] end
                if hi[q] > mx[q] then mx[q] = hi[q] end
            end
        end
    end
    return {parts = out, min = mn, max = mx, hidden = hidden, state = st,
            pos = v3(o.x + x, o.y + y, o.z + z), yaw = yaw}
end

local function gap(a, b)
    local best = -1e9
    for i = 1, 3 do
        local d = math.max(b.min[i] - a.max[i], a.min[i] - b.max[i])
        if d > best then best = d end
    end
    return best
end

-- ------------------------------------------------------------------ the lens
local function frame_at(t)
    local i = math.floor(t * HZ) + 1
    if i < 1 then i = 1 end
    if i > NF then i = NF end
    return i
end

local function camera_at(t)
    local i = frame_at(t)
    local b = (i - 1) * 7
    local o = S.origin
    local f = CAM.frames
    return v3(o.x + f[b + 1], o.y + f[b + 2], o.z + f[b + 3]),
           v3(o.x + f[b + 4], o.y + f[b + 5], o.z + f[b + 6])
end

local function project(pos, target, p)
    local fwd = {target.x - pos.x, target.y - pos.y, target.z - pos.z}
    local n = math.sqrt(fwd[1] ^ 2 + fwd[2] ^ 2 + fwd[3] ^ 2)
    if n < 1e-6 then return 0, 0 end
    fwd = {fwd[1] / n, fwd[2] / n, fwd[3] / n}
    -- right = fwd x up(0,1,0) = (-fz, 0, fx)
    local right = {-fwd[3], 0, fwd[1]}
    local rn = math.sqrt(right[1] ^ 2 + right[3] ^ 2) or 1e-9
    right = {right[1] / rn, 0, right[3] / rn}
    local up = {right[2] * fwd[3] - right[3] * fwd[2],
                right[3] * fwd[1] - right[1] * fwd[3],
                right[1] * fwd[2] - right[2] * fwd[1]}
    local v = {p.x - pos.x, p.y - pos.y, p.z - pos.z}
    local zc = v[1] * fwd[1] + v[2] * fwd[2] + v[3] * fwd[3]
    if zc < 0.05 then return 9, 9 end
    local xc = v[1] * right[1] + v[2] * right[2] + v[3] * right[3]
    local yc = v[1] * up[1] + v[2] * up[2] + v[3] * up[3]
    return xc / (zc * TAN_H), yc / (zc * TAN_V)
end

-- the pre-flight: the whole film, in maths, before a single frame is shot
local function preflight()
    local worst, worst_at, bad_frames = 99, 0, 0
    local clip_worst = 0
    local order = {}
    for i, a in ipairs(S.actors) do order[i] = a end
    table.sort(order, function(p, q) return p.id < q.id end)
    -- contacts that are the joke: the anvil lands on him, the bale sweeps him
    local ALLOW = {["anvil|wick"] = {0.0, 999.0}, ["wick|bale"] = {39.6, 43.6}}
    for i = 1, NF, 3 do
        local t = (i - 1) / HZ
        local boxes = {}
        for k, a in ipairs(order) do boxes[k] = pose_actor(a, i, true) end
        -- bodies never sink into one another
        for p = 1, #boxes do
            for q = p + 1, #boxes do
                if not (boxes[p].hidden or boxes[q].hidden) then
                    local key = order[p].id .. "|" .. order[q].id
                    local allow = ALLOW[key] or ALLOW[order[q].id .. "|" .. order[p].id]
                    local skip = allow and t >= allow[1] and t <= allow[2]
                    local g = gap(boxes[p], boxes[q])
                    if not skip then
                        if g < MARGIN then
                            bad_frames = bad_frames + 1
                            if S.clashes < 6 then
                                S.clashes = S.clashes + 1
                                LOG("action", string.format("[skit] CLASH %s/%s t=%.2f gap=%.2f",
                                    order[p].id, order[q].id, t, g))
                            end
                        end
                        if g < worst then worst, worst_at = g, t end
                    end
                end
            end
            for _, pr in ipairs(S.props) do
                -- the bale is meant to hit the haystack: that is what bounces it
                local hay = order[p].id == "bale" and t > 38.4 and t < 39.4
                -- and the floor of the pit is ground, not scenery
                if not boxes[p].hidden and not hay then
                    local g = gap(boxes[p], pr)
                    if g < MARGIN then
                        bad_frames = bad_frames + 1
                        if S.clashes < 10 then
                            S.clashes = S.clashes + 1
                            LOG("action", string.format("[skit] CLASH %s/scenery t=%.2f gap=%.2f",
                                order[p].id, t, g))
                        end
                    end
                end
            end
        end
        -- and every subject is inside the frame, projected corner by corner
        local cam, tgt = camera_at(t)
        for _, shot in ipairs(CAM.shots) do
            if t >= shot.t0 and t < shot.t1 then
                for _, id in ipairs(shot.subjects) do
                    for _, a in ipairs(S.actors) do
                        if a.id == id then
                            local b = boxes[1]
                            for k, aa in ipairs(order) do
                                if aa.id == id then b = boxes[k] end
                            end
                            if b and not b.hidden then
                                for corner = 1, 8 do
                                    local p = v3(
                                        (corner % 2 == 1) and b.min[1] or b.max[1],
                                        (math.floor(corner / 2) % 2 == 1) and b.min[2] or b.max[2],
                                        (corner > 4) and b.min[3] or b.max[3])
                                    local nx, ny = project(cam, tgt, p)
                                    local w = math.max(math.abs(nx), math.abs(ny))
                                    if w > clip_worst then clip_worst = w end
                                    if w > 1.0 then
                                        S.clip = S.clip + 1
                                        if S.clip < 7 then
                                            LOG("action", string.format(
                                                "[skit] FRAMING %s t=%.2f corner %d at %.3f",
                                                id, t, corner, w))
                                        end
                                    end
                                end
                            end
                        end
                    end
                end
            end
        end
    end
    LOG("action", string.format("[skit] CLEARANCE min=%.2f at t=%.2f clashes=%d",
        worst, worst_at, bad_frames))
    LOG("action", string.format("[skit] FRAMING worst corner=%.3f of frame, %d outside",
        clip_worst, S.clip))
    LOG("action", "[skit] framing " .. (S.clip == 0 and "OK" or "BAD"))
    LOG("action", "[skit] clearance " .. (bad_frames == 0 and "OK" or "BAD"))
    return S.clip == 0 and bad_frames == 0
end

-- ------------------------------------------------------------------ the take
-- Luanti's look convention is calibrated once, on the spot, instead of assumed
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

local eye = 1.6

local function step(t, apply)
    local pos, target = camera_at(t)
    if apply then
        pcall(function()
            -- the camera sits at pos: the engine adds the eye height itself,
            -- so take it back off before handing the position over
            S.player:set_pos(v3(pos.x, pos.y - eye, pos.z))
            aim(S.player, pos, target)
        end)
        local i = frame_at(t)
        for _, a in ipairs(S.actors) do
            local p = pose_actor(a, i)
            for k, part in ipairs(a.parts) do
                local b = p.parts[k]
                local moved = math.abs(b.c.x - part.last.x) + math.abs(b.c.y - part.last.y)
                              + math.abs(b.c.z - part.last.z)
                if moved > 0.0008 or not part.lastrot then
                    part.last = b.c
                    part.lastrot = b.rot
                    pcall(function()
                        part.obj:set_pos(b.c)
                        part.obj:set_rotation(b.rot)
                    end)
                end
            end
        end
        -- the rope: from the arm down to the anvil, while it holds the weight
        local anvil = nil
        for _, a in ipairs(S.actors) do if a.id == "anvil" then anvil = a end end
        local rope = S.props_ent and S.props_ent.rope
        if rope and anvil then
            local ap = pose_actor(anvil, i)
            local holding = (t < 29.58) or (t > 46.9 and t < 58.98)
            local top = S.origin.y + 2.93
            local low = ap.pos.y + 0.20
            if holding and low < top - 0.1 then
                local h = top - low
                rope:set_properties({visual_size = {x = 0.07, y = h, z = 0.07}})
                rope:set_pos(v3(ap.pos.x, low + h * 0.5, ap.pos.z))
            else
                rope:set_properties({visual_size = {x = 0.001, y = 0.001, z = 0.001}})
                rope:set_pos(v3(S.origin.x, S.origin.y - 30.0, S.origin.z))
            end
        end
    end
end

core.register_globalstep(function(dtime)
    if not S.player or not S.built or not S.t0 then return end
    S.steps = S.steps + 1
    local t = US() / 1e6 - S.t0
    if t > DUR + 1.0 then return end
    local ok, err = pcall(step, math.max(0.0, t), true)
    if not ok then
        S.errors = S.errors + 1
        if S.errors < 4 then LOG("warning", "[skit] step error: " .. tostring(err)) end
    end
    if S.steps % 5 == 0 then
        pcall(function()
            S.player:hud_set_flags({hotbar = false, healthbar = false,
                                    crosshair = false, wielditem = false,
                                    breathbar = false, minimap = false, chat = false})
        end)
    end
end)

local function on_join(player)
    S.player = player
    pcall(function() eye = player:get_properties().eye_height or 1.6 end)
    pcall(function() player:set_physics_override({speed = 0, jump = 0, gravity = 0}) end)
    pcall(function() player:set_armor_groups({immortal = 1}) end)
    pcall(function()
        player:hud_set_flags({hotbar = false, healthbar = false, crosshair = false,
                              wielditem = false, breathbar = false, minimap = false,
                              chat = false})
    end)
    pcall(function() player:set_clouds({density = 0.22, thickness = 3}) end)
    pcall(function() core.set_timeofday(0.31) end)
    pcall(function() player:set_fov(FOV, false, 0) end)

    core.after(1.0, function()
        local ok, err = pcall(build_set, player)
        if not ok then LOG("warning", "[skit] build_set failed: " .. tostring(err)) end
        local ok2, err2 = pcall(spawn_cast)
        if not ok2 then LOG("warning", "[skit] cast failed: " .. tostring(err2)) end
        core.after(2.0, function()
            local good = false
            local ok3, err3 = pcall(function() good = preflight() end)
            if not ok3 then
                LOG("warning", "[skit] pre-flight failed: " .. tostring(err3))
            end
            if good then
                core.after(1.0, start_timeline)
            else
                LOG("warning", "[skit] refusing to shoot: the film would be wrong")
            end
        end)
    end)
end

core.register_on_joinplayer(on_join)
LOG("action", string.format("[skit] loaded: %.1f s, %d frames, %d characters, %d lines, eye %.2f",
    DUR, NF, #CAST, #LINES, eye))
