--[[
  vidcrit · crusader knight, shot inside a real VoxeLibre world.

  Everything on screen is the engine's own rendering:
    * the character is models/crusader.obj + textures/crusader.png, generated
      from code by tools/mkcharacter.py (no hand modelling)
    * the set is built from VoxeLibre nodes at run time
    * the camera is the player's eyes, driven by a keyframe list
  A marker file tells the CI recorder when the take starts.
]]

local LOG = core.log
local US = core.get_us_time

local function v3(x, y, z) return {x = x, y = y, z = z} end
local function lerp(a, b, u) return a + (b - a) * u end
local function smooth(u)
    u = math.max(0.0, math.min(1.0, u))
    return u * u * (3 - 2 * u)
end
local function clamp01(u) return math.max(0.0, math.min(1.0, u)) end

-- Luanti yaw convention, measured in world: dir.x = -sin(yaw), dir.z = cos(yaw)
local function yaw_to(dx, dz) return math.atan2(-dx, dz) end

local S = {
    origin = nil, t0 = nil, player = nil, built = false,
    knight = nil, cal = nil, logged = false,
}

-- ------------------------------------------------------------------ the cast
core.register_entity("skit:knight", {
    initial_properties = {
        visual = "mesh",
        mesh = "crusader.obj",
        textures = {"crusader.png"},
        visual_size = {x = 2.2, y = 2.2, z = 2.2},   -- model is 2.2 blocks tall
        collisionbox = {-0.45, 0.0, -0.45, 0.45, 2.2, 0.45},
        physical = false,
        static_save = false,
        pointable = false,
        -- the OBJ already stands with its feet on the entity origin
        nametag = "",
    },
    on_activate = function(self)
        self.object:set_armor_groups({immortal = 1})
        self.object:set_properties({physical = false})
    end,
    on_step = function() end,
    get_staticdata = function() return "" end,
})

-- ------------------------------------------------------------------ the set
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

    N.grass = pick({"mcl_core:dirt_with_grass", "mcl_core:grass_block"}) or "mcl_core:dirt"
    N.plank = pick({"mcl_core:wood", "mcl_core:bamboo_plank"}) or "mcl_core:wood"
    N.log   = pick({"mcl_core:tree", "mcl_core:darktree"}) or N.plank
    N.stone = pick({"mcl_core:stonebrick", "mcl_core:stone"}) or N.plank

    local function set(dx, dy, dz, name)
        if name then
            pcall(core.set_node, v3(o.x + dx, o.y + dy, o.z + dz), {name = name})
        end
    end

    -- clearing
    for dx = -10, 10 do
        for dz = -10, 10 do
            core.set_node(v3(o.x + dx, o.y - 1, o.z + dz), {name = N.grass})
            for dy = 0, 8 do
                core.set_node(v3(o.x + dx, o.y + dy, o.z + dz), {name = "air"})
            end
        end
    end

    -- deck: 5 x 5, two courses, surface at o.y + 1
    for dx = -2, 2 do
        for dz = -2, 2 do
            set(dx, 0, dz, N.plank)
            set(dx, -1, dz, N.plank)
        end
    end
    -- backdrop two blocks behind the knight line
    for dx = -3, 3 do
        for dy = 1, 3 do
            set(dx, dy, 2, N.plank)
        end
        set(dx, 4, 2, N.log)
    end
    set(-4, 1, 2, N.log)
    set(4, 1, 2, N.log)
    -- a one-block stone cube: a ruler for checking the knight's height on camera
    set(2, 1, -1, N.stone)

    S.built = true
end

local function spawn_knight()
    local o = S.origin
    local e = core.add_entity(v3(o.x, o.y + 1.0, o.z), "skit:knight")
    if not e then
        LOG("warning", "[skit] knight entity failed to spawn")
        return
    end
    LOG("action", "[skit] knight spawned")
    S.knight = e
end

-- ------------------------------------------------------------------ camera
-- shot list: offset from the deck centre, and where to look
local CAMERA = {
    {t = 0.00, off = {-1.60, 1.60, -5.20}, look = {0.00, 1.15, 0.00}},
    {t = 1.55, off = {-1.50, 1.55, -5.00}, look = {0.00, 1.15, 0.00}},
    {t = 1.60, off = {-1.90, 1.45, -3.20}, look = {0.00, 1.25, 0.00}},  -- cut: closer
    {t = 4.40, off = {-1.70, 1.48, -3.00}, look = {0.00, 1.30, 0.00}},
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
    local mx, my, mz = o.x, o.y + 1.0, o.z
    return v3(mx + lerp(a.off[1], b.off[1], u),
              my + lerp(a.off[2], b.off[2], u),
              mz + lerp(a.off[3], b.off[3], u)),
           v3(mx + lerp(a.look[1], b.look[1], u),
              my + lerp(a.look[2], b.look[2], u),
              mz + lerp(a.look[3], b.look[3], u))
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

-- ------------------------------------------------------------------- run
local function start_timeline()
    S.t0 = US() / 1e6
    local path = core.get_worldpath() .. "/skit_t0"
    local f = io.open(path, "w")
    if f then f:write(tostring(S.t0)) f:close() end
    LOG("action", "[skit] T0 marker written")
end

core.register_globalstep(function(dtime)
    if not S.player or not S.built or not S.t0 then return end
    local t = US() / 1e6 - S.t0

    local pos, target = camera_at(t)
    pcall(function()
        S.player:set_pos(pos)
        aim(S.player, pos, target)
    end)

    -- the knight turns slowly so the whole model reads on camera
    if S.knight and S.knight:get_pos() then
        local o = S.origin
        local yaw = yaw_to(pos.x - o.x, pos.z - o.z) + 0.35 * smooth(t / 4.4)
        pcall(function()
            S.knight:set_yaw(yaw)
            S.knight:set_pos(v3(o.x, o.y + 1.0, o.z))
        end)
    end

    S.hud = (S.hud or 0) + 1
    if S.hud % 10 == 0 then
        pcall(function()
            S.player:hud_set_flags({hotbar = false, healthbar = false,
                                    crosshair = false, wielditem = false,
                                    breathbar = false, minimap = false, chat = false})
        end)
    end
    if S.hud == 4 or S.hud == 40 or S.hud == 150 then hide_hud(S.player) end
end)

local function on_join(player)
    S.player = player
    pcall(function() player:set_physics_override({speed = 0, jump = 0, gravity = 0}) end)
    pcall(function() player:set_armor_groups({immortal = 1}) end)
    pcall(function() player:set_fov(66, false) end)
    hide_hud(player)
    pcall(function() player:set_clouds({density = 0.25, thickness = 3}) end)
    pcall(function() core.set_timeofday(0.26) end)

    core.after(1.0, function()
        local ok, err = pcall(build_set, player)
        if not ok then LOG("warning", "[skit] build_set failed: " .. tostring(err)) end
        local ok2, err2 = pcall(spawn_knight)
        if not ok2 then LOG("warning", "[skit] spawn failed: " .. tostring(err2)) end
        core.after(2.5, function()
            pcall(function()
                player:set_pos(v3(S.origin.x - 2.4, S.origin.y + 2.85, S.origin.z - 5.6))
            end)
            core.after(2.0, start_timeline)
        end)
    end)
end

core.register_on_joinplayer(on_join)
LOG("action", "[skit] loaded")
