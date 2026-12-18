#!/usr/bin/env python3
"""Run the film's own pre-flight, in real Lua, without an engine.

    python3 tools/preflight_test.py

The engine refuses to shoot unless every frame of the film passes its own
checks.  That refusal costs a whole CI run to discover, so this stands up just
enough of the Luanti API (entities, a player, vector maths, the scheduler) to
run luanti/skit/init.lua for real and report exactly what the engine would say.
"""
import sys

import lupa

STUB = r"""
-- a very small slice of the Luanti API, enough to run init.lua's pre-flight
local logged = {}

math.atan2 = math.atan2 or function(y, x) return math.atan(y / x) end

CLOCK = 0
vector = {}
function vector.rotate(v, r)
    -- copied verbatim from Luanti's builtin/common/vector.lua
    local sinpitch, cospitch = math.sin(-(r.x or 0)), math.cos(r.x or 0)
    local sinyaw, cosyaw = math.sin(-(r.y or 0)), math.cos(r.y or 0)
    local sinroll, cosroll = math.sin(-(r.z or 0)), math.cos(r.z or 0)
    local m = {
        {sinyaw * sinpitch * sinroll + cosyaw * cosroll,
         sinyaw * sinpitch * cosroll - cosyaw * sinroll,
         sinyaw * cospitch},
        {cospitch * sinroll, cospitch * cosroll, -sinpitch},
        {cosyaw * sinpitch * sinroll - sinyaw * cosroll,
         cosyaw * sinpitch * cosroll + sinyaw * sinroll,
         cosyaw * cospitch},
    }
    return {x = m[1][1] * v.x + m[1][2] * v.y + m[1][3] * v.z,
            y = m[2][1] * v.x + m[2][2] * v.y + m[2][3] * v.z,
            z = m[3][1] * v.x + m[3][2] * v.y + m[3][3] * v.z}
end

local function noop() end
local after_queue = {}
local join_queue = {}

local obj = {}
obj.set_properties = noop
obj.set_pos = noop
obj.set_rotation = noop
obj.set_armor_groups = noop
obj.get_pos = function() return {x = 0, y = 64, z = 0} end

core = {
    log = function(level, msg) logged[#logged + 1] = tostring(msg) end,
    get_us_time = function() return CLOCK end,
    get_modpath = function() return "luanti/skit" end,
    get_worldpath = function() return "/tmp" end,
    pos_to_string = function(p) return string.format("(%d,%d,%d)", p.x, p.y, p.z) end,
    registered_nodes = {},
    register_entity = noop,
    register_globalstep = function(f) globalstep = f end,
    register_on_joinplayer = function(f) join_queue[#join_queue + 1] = f end,
    after = function(delay, f) after_queue[#after_queue + 1] = {delay, f} end,
    add_entity = function(pos, name) return obj end,
    set_node = noop,
    bulk_set_node = noop,
    get_node = function(p) return {name = "mcl_core:dirt_with_grass"} end,
    set_timeofday = noop,
    set_clouds = noop,
}

local player = {}
player.set_physics_override = noop
player.set_armor_groups = noop
player.hud_set_flags = noop
player.set_clouds = noop
player.set_fov = noop
player.get_pos = function() return {x = 0, y = 64, z = 0} end
player.get_properties = function() return {eye_height = 1.6} end
player.set_pos = noop
player.set_look_horizontal = noop
player.set_look_vertical = noop
player.get_look_dir = function() return {x = 0, y = 0, z = -1} end

function get_log() return table.concat(logged, "\n") end

function run_take(seconds)
    -- the whole film, at the rate the engine would run it
    local t0 = CLOCK
    local i = 0
    while i < seconds * 60 do
        CLOCK = t0 + (i * 1e6) / 60
        local ok, err = pcall(globalstep, 1 / 60)
        if not ok then logged[#logged + 1] = "ERROR " .. tostring(err) break end
        i = i + 1
    end
    return i
end

function run_preflight()
    for _, f in ipairs(join_queue) do f(player) end
    -- core.after is a chain: run the queued callbacks in the order they were
    -- scheduled, including any they schedule themselves
    local i = 1
    while i <= #after_queue and i < 40 do
        local job = after_queue[i]
        i = i + 1
        local ok, err = pcall(job[2])
        if not ok then logged[#logged + 1] = "ERROR " .. tostring(err) end
    end
    return table.concat(logged, "\n")
end
"""


def main():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(STUB)
    src = open("luanti/skit/init.lua").read()
    lua.execute(src)
    out = lua.globals().run_preflight()
    text = str(out)
    interesting = [l for l in text.splitlines()
                   if any(k in l for k in ("CLEARANCE", "FRAMING", "CLASH", "framing",
                                           "clearance", "ERROR", "refusing", "T0",
                                           "boxes", "loaded", "look convention"))]
    print("\n".join(interesting[-40:]))
    ok = ("framing OK" in text and "clearance OK" in text
          and "T0 marker" in text and "ERROR" not in text)
    print("\n[preflight] the engine would " + ("SHOOT" if ok else "REFUSE TO SHOOT"))

    # and now play the whole film through the engine's own per-frame code
    import time
    start = time.time()
    steps = lua.eval("(function() return run_take(76) end)")()
    took = time.time() - start
    after = str(lua.globals().get_log())
    errs = [l for l in after.splitlines() if "step error" in l or l.startswith("ERROR")]
    print("[take] %d engine steps in %.1f s (%.0f steps/s), %d errors"
          % (steps, took, steps / max(took, 1e-6), len(errs)))
    for e in errs[:4]:
        print("   ", e)
    return 0 if (ok and not errs) else 1


if __name__ == "__main__":
    sys.exit(main())
