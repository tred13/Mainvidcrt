--[[
  THE GUARDIAN  ·  a 24 second vertical short, shot inside a real VoxeLibre world

  Nothing on screen is an asset: the four characters are meshes generated from
  code by tools/mkcast.py, the keep is built from VoxeLibre nodes at run time,
  the camera is the player's eyes driven by a keyframe list, and the dialogue
  is buried in post by ffmpeg.  A marker file starts the CI recorder.
]]

local LOG = core.log
local US = core.get_us_time
local modpath = core.get_modpath("skit")
local CAST = dofile(modpath .. "/cast.lua")

local DUR = 24.0          -- seconds of film
local FLOOR = 0.0         -- the courtyard surface sits at the origin height

local function v3(x, y, z) return {x = x, y = y, z = z} end
local function lerp(a, b, u) return a + (b - a) * u end
local function smooth(u)
    u = math.max(0.0, math.min(1.0, u))
    return u * u * (3 - 2 * u)
end

-- models are authored facing -Z, so this is the yaw that points one at (dx,dz)
local function face_yaw(dx, dz) return math.atan2(-dx, -dz) end

local S = {
    origin = nil, t0 = nil, player = nil, built = false,
    actors = {}, cal = nil, logged = false, hud = 0,
}

-- ------------------------------------------------------------------- the cast
for _, c in ipairs(CAST) do
    core.register_entity("skit:" .. c.id, {
        initial_properties = {
            visual = "mesh",
            mesh = c.mesh,
            textures = {"cast.png"},
            -- Luanti normalises a mesh into a unit box; the model is authored
            -- `height` blocks tall, so visual_size = height brings it back
            visual_size = {x = c.height, y = c.height, z = c.height},
            collisionbox = {-0.45, 0.0, -0.45, 0.45, c.height, 0.45},
            physical = false,
            static_save = false,
            pointable = false,
            nametag = "",
        },
        on_activate = function(self)
            self.object:set_armor_groups({immortal = 1})
            self.object:set_properties({physical = false})
        end,
        get_staticdata = function() return "" end,
    })
end

-- -------------------------------------------------------------------- the set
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

local function hide_hud(player)
    pcall(function()
        player:hud_set_flags({hotbar = false, healthbar = false, crosshair = false,
                              wielditem = false, breathbar = false, minimap = false,
                              chat = false})
    end)
    pcall(function()
        local ids = {}
        for id in pairs(player:hud_get_all() or {}) do ids[#ids + 1] = id end
        for i = 1, #ids do player:hud_remove(ids[i]) end
    end)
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
    N.dark   = pick({"mcl_core:darkwood", "mcl_core:wood"})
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
    end

    -- 1. clear a courtyard in the terrain
    for dx = -11, 11 do
        for dz = -10, 9 do
            for dy = 0, 12 do put(dx, dy, dz, "air") end
        end
    end
    -- 2. paving: stone courtyard with a cobble path from the gate
    for dx = -10, 10 do
        for dz = -9, 5 do
            local name = N.brick
            if dx >= -1 and dx <= 1 and dz <= 5 then name = N.cobble end
            put(dx, -1, dz, name)
        end
    end
    -- 3. the keep wall, with a gate you can walk through
    for dx = -10, 10 do
        for dy = 0, 5 do
            local gate = (dx >= -1 and dx <= 1 and dy <= 3)
            if not gate then put(dx, dy, 6, N.brick) end
        end
    end
    -- battlements on the wall walk
    for dx = -10, 10, 2 do put(dx, 6, 6, N.brick) end
    -- 4. two towers, four blocks square, two proud of the wall
    for _, side in ipairs({-1, 1}) do
        for i = 0, 3 do
            for dz = 0, 3 do
                for dy = 0, 8 do
                    put(side * (7 + i), dy, 5 + dz, N.brick)
                end
            end
        end
        for i = 0, 3, 2 do
            for dz = 0, 3, 3 do put(side * (7 + i), 9, 5 + dz, N.brick) end
        end
        -- a hanging banner on the wall face
        for dx = 0, 1 do
            for dy = 2, 4 do put(side * (4 + dx), dy, 5, N.wool) end
        end
        put(side * 4, 3, 5, N.gold)
        -- torch on the paving in front of the wall
        put(side * 3, 0, 4, N.torch)
    end
    -- 5. a closed oak door behind the gate: the passage has depth
    for dx = -1, 1 do
        for dy = 0, 3 do put(dx, dy, 7, N.dark) end
    end
    -- 6. clutter: hay and crates against the wall
    put(-4, 0, 2, N.hay) put(-4, 1, 2, N.hay) put(-5, 0, 2, N.hay)
    put(4, 0, 2, N.plank) put(5, 0, 2, N.plank) put(4, 1, 2, N.plank)
    flush()

    S.built = true
end

-- --------------------------------------------------------------------- actors
-- p / faces are relative to the courtyard origin; y = 0 is the paving
local ACTORS = {
    {
        id = "knight",
        keys = {{t = 0.00, p = {0.0, 0.0, 5.4}}, {t = 7.20, p = {0.7, 0.0, 0.6}}},
        faces = {{t = 0.00, p = {0.0, 1.3, -8.0}},
                 {t = 7.40, p = {-2.6, 1.3, -1.8}},
                 {t = 17.60, p = {-0.3, 1.1, -7.0}}},
    },
    {
        id = "mage",
        p = {-2.6, 0.0, -1.8},
        faces = {{t = 0.00, p = {0.7, 1.4, 0.6}}},
        sway = 0.06,
    },
    {
        id = "captain",
        p = {3.0, 0.0, 2.6},
        faces = {{t = 0.00, p = {0.0, 1.4, -5.0}},
                 {t = 7.40, p = {0.7, 1.3, 0.6}}},
        sway = 0.04,
    },
    {
        id = "archer",
        p = {3.5, 6.0, 6.0},
        faces = {{t = 0.00, p = {0.0, 1.2, -4.0}}},
        sway = 0.05,
    },
}

-- returns the position at t and whether the actor is on the move (1) or not (0)
local function as_v(a) return {x = a[1], y = a[2], z = a[3]} end

local function path_at(keys, t)
    local first, last = keys[1], keys[#keys]
    if t <= first.t then return as_v(first.p), 0.0 end
    if t >= last.t then return as_v(last.p), 0.0 end
    for i = 1, #keys - 1 do
        local a, b = keys[i], keys[i + 1]
        if t >= a.t and t <= b.t then
            local u = smooth((t - a.t) / math.max(1e-3, b.t - a.t))
            return {x = lerp(a.p[1], b.p[1], u),
                    y = lerp(a.p[2], b.p[2], u),
                    z = lerp(a.p[3], b.p[3], u)}, 1.0
        end
    end
    return as_v(last.p), 0.0
end

local function face_at(list, t)
    local cur = list[1].p
    for _, k in ipairs(list) do
        if t >= k.t then cur = k.p end
    end
    return cur
end

local function spawn_cast()
    local o = S.origin
    for _, spec in ipairs(ACTORS) do
        local at = spec.keys and spec.keys[1].p or spec.p
        local e = core.add_entity(v3(o.x + at[1], o.y + at[2], o.z + at[3]),
                                  "skit:" .. spec.id)
        if e then
            S.actors[#S.actors + 1] = {spec = spec, obj = e}
            LOG("action", "[skit] spawned " .. spec.id)
        else
            LOG("warning", "[skit] could not spawn " .. spec.id)
        end
    end
end

-- --------------------------------------------------------------------- camera
-- each entry: offset from the courtyard centre and the point it looks at.
-- two entries with the same t are a cut.
local CAMERA = {
    {t = 0.00,  off = {0.20, 1.85, -8.20}, look = {0.00, 1.30, 2.00}},
    {t = 5.60,  off = {0.10, 1.70, -6.90}, look = {0.00, 1.25, 1.20}},
    {t = 5.60,  off = {2.60, 1.60, -4.40}, look = {-0.60, 1.20, -1.00}},  -- cut
    {t = 11.60, off = {2.30, 1.55, -3.90}, look = {-0.50, 1.15, -1.10}},
    {t = 11.60, off = {-1.30, 0.95, -3.20}, look = {0.50, 1.60, -0.30}},  -- cut
    {t = 17.60, off = {-1.10, 1.05, -2.90}, look = {0.55, 1.60, -0.30}},
    {t = 17.60, off = {-0.30, 1.50, -6.60}, look = {0.00, 1.30, 2.20}},   -- cut
    {t = 23.90, off = {-0.20, 3.10, -9.00}, look = {0.00, 1.20, 2.60}},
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

-- measure the look convention once, then reuse it (repeating it flickers)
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

    if not S.logged then
        S.logged = true
        local d = player:get_look_dir()
        LOG("action", string.format("[skit] aim dir %.2f %.2f %.2f", d.x, d.y, d.z))
    end
end

-- ----------------------------------------------------------------------- run
local function start_timeline()
    S.t0 = US() / 1e6
    local f = io.open(core.get_worldpath() .. "/skit_t0", "w")
    if f then f:write(string.format("%.3f", S.t0)) f:close() end
    LOG("action", "[skit] T0 marker written - film running")
end

local function step(t)
    if not S.player or not S.built or not S.t0 then return end
    local o = S.origin

    local pos, target = camera_at(t)
    pcall(function()
        S.player:set_pos(pos)
        aim(S.player, pos, target)
    end)

    for _, a in ipairs(S.actors) do
        local spec = a.spec
        local pp, moving = path_at(spec.keys or {{t = 0, p = spec.p}}, t)
        local fx, fy, fz = pp.x, pp.y, pp.z
        local look = face_at(spec.faces, t)
        local yaw
        if moving > 0.1 and spec.keys then
            -- walking: face the way we are going
            local dir = face_at({{t = 0, p = spec.keys[#spec.keys].p}}, 0)
            yaw = face_yaw(dir[1] - spec.keys[1].p[1], dir[3] - spec.keys[1].p[3])
        else
            yaw = face_yaw(look[1] - fx, look[3] - fz)
        end
        if spec.sway and not spec.keys then
            yaw = yaw + math.sin(t * 0.8) * (spec.sway or 0)
        end
        local bob = 0.0
        if moving > 0.1 and spec.keys then
            bob = 0.05 * math.abs(math.sin(t * 7.0))
        end
        pcall(function()
            a.obj:set_pos(v3(o.x + fx, o.y + fy + bob, o.z + fz))
            a.obj:set_yaw(yaw)
        end)
    end

    -- keep the light where the film wants it
    S.hud = S.hud + 1
    if S.hud % 40 == 0 then
        pcall(function() core.set_timeofday(0.30) end)
        pcall(function()
            S.player:hud_set_flags({hotbar = false, healthbar = false,
                                    crosshair = false, wielditem = false,
                                    breathbar = false, minimap = false, chat = false})
        end)
    end
    if t > DUR + 6 then
        pcall(function() S.player:set_pos(v3(o.x, o.y + 30, o.z)) end)
    end
end

core.register_globalstep(function(dtime)
    if not S.player or not S.built or not S.t0 then return end
    local t = US() / 1e6 - S.t0
    local ok, err = pcall(step, t)
    if not ok then
        S.errors = (S.errors or 0) + 1
        if S.errors < 3 then
            LOG("warning", "[skit] step error: " .. tostring(err))
        end
    end
end)

local function on_join(player)
    S.player = player
    pcall(function() player:set_physics_override({speed = 0, jump = 0, gravity = 0}) end)
    pcall(function() player:set_armor_groups({immortal = 1}) end)
    pcall(function() player:set_fov(55, false) end)
    hide_hud(player)
    pcall(function() player:set_clouds({density = 0.35, thickness = 4}) end)
    pcall(function() core.set_timeofday(0.30) end)

    core.after(1.0, function()
        local ok, err = pcall(build_set, player)
        if not ok then LOG("warning", "[skit] build_set failed: " .. tostring(err)) end
        local ok2, err2 = pcall(spawn_cast)
        if not ok2 then LOG("warning", "[skit] cast failed: " .. tostring(err2)) end
        core.after(4.0, function()
            local o = S.origin
            pcall(function() player:set_pos(v3(o.x, o.y + 1.85, o.z - 8.2)) end)
            core.after(2.5, start_timeline)
        end)
    end)
end

core.register_on_joinplayer(on_join)
LOG("action", "[skit] film loaded, " .. #CAST .. " characters")
