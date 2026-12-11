-- Lag Spike Lore director: reads <world>/scene.json and plays it. The client's player is the camera:
-- invisible and attached to a camera entity that glides between shots. Actors are character-model
-- entities. Every action prints "MARK <name>" so the recorder knows where the payoff happens.
local wp = minetest.get_worldpath()
local f = io.open(wp .. "/scene.json", "r")
local scene = f and minetest.parse_json(f:read("*a")) or {events = {}}
if f then f:close() end
local actors, cam, player = {}, nil, nil
local function V(t) return {x = t[1], y = t[2], z = t[3]} end
local function mark(s) minetest.log("action", "MARK " .. s) end
local ANIM = {stand = {x = 0, y = 79}, walk = {x = 168, y = 187}, mine = {x = 189, y = 198},
  lay = {x = 162, y = 166}, sit = {x = 81, y = 160}, walk_mine = {x = 200, y = 219}}

minetest.register_entity("director:actor", {
  initial_properties = {visual = "mesh", mesh = "character.b3d", textures = {"character.png"},
    collisionbox = {-0.3, 0.0, -0.3, 0.3, 1.7, 0.3}, physical = true, collide_with_objects = false,
    stepheight = 0.6, makes_footstep_sound = true, nametag = "", nametag_color = "#FFFFFF"},
  on_activate = function(self) self.object:set_acceleration({x = 0, y = -9.81, z = 0})
    self.object:set_armor_groups({immortal = 1}) end,
  on_blast = function(self)  -- a readable cartoon arc instead of the engine's 60 m/s knockback
    if self.flying or self.immune then return false, false, {} end
    self.flying = true; self.fly_t = 0; mark("blast_hit")
    local o = self.object; local p = o:get_pos(); local c = self.blast_from or {x = 0, y = p.y, z = 0}
    local d = vector.subtract(p, c); d.y = 0
    if vector.length(d) < 0.1 then d = {x = 0, y = 0, z = -1} end
    d = vector.multiply(vector.normalize(d), self.launch_h or 5)
    o:set_velocity({x = d.x, y = self.launch_v or 13, z = d.z})
    return false, false, {}
  end,
  on_step = function(self, dtime)
    local o = self.object
    if self.target then
      local p = o:get_pos(); local d = vector.subtract(self.target, p); d.y = 0
      local dist = vector.length(d)
      if dist < 0.15 then self.target = nil; o:set_velocity({x = 0, y = o:get_velocity().y, z = 0})
        o:set_animation(ANIM.stand, 30)
      else local v = vector.multiply(vector.normalize(d), self.speed or 2)
        o:set_velocity({x = v.x, y = o:get_velocity().y, z = v.z}); o:set_yaw(math.atan2(-d.x, d.z)) end
    end
    if self.flying then  -- spin while airborne, then flop
      o:set_yaw(o:get_yaw() + dtime * 12)
      local v = o:get_velocity()
      if math.abs(v.y) < 0.05 and (self.prev_vy or 0) < -1 and (self.fly_t or 0) > 0.4 then
        self.flying = false; o:set_animation(ANIM.lay, 30); o:set_yaw(self.land_yaw or o:get_yaw())
        o:set_velocity({x = 0, y = 0, z = 0}); mark("landed") end
      self.prev_vy = v.y
      self.fly_t = (self.fly_t or 0) + dtime
    end
  end,
})

minetest.register_entity("director:cam", {
  initial_properties = {visual = "sprite", textures = {"blank.png"}, visual_size = {x = 0, y = 0},
    physical = false, pointable = false, static_save = false},
  on_activate = function(self) self.object:set_armor_groups({immortal = 1}) end,
  on_blast = function() return false, false, {} end,   -- explosions must never take the camera out
  on_step = function(self, dtime)
    local s = self.shot; if not s then return end
    s.t = math.min(s.t + dtime, s.dur)
    local k = s.dur > 0 and s.t / s.dur or 1; k = k * k * (3 - 2 * k)  -- ease in-out
    local pos
    if s.follow and actors[s.follow] then pos = vector.add(actors[s.follow]:get_pos(), s.offset)
    else pos = vector.add(s.from, vector.multiply(vector.subtract(s.to, s.from), k)) end
    self.object:move_to(pos, true)
    local tgt = s.look_at
    if s.look_actor and actors[s.look_actor] then tgt = vector.add(actors[s.look_actor]:get_pos(), {x = 0, y = 1, z = 0}) end
    if tgt and player then
      local d = vector.subtract(tgt, vector.add(pos, {x = 0, y = 1.5, z = 0}))
      player:set_look_horizontal(math.atan2(-d.x, d.z))
      player:set_look_vertical(-math.atan2(d.y, math.sqrt(d.x * d.x + d.z * d.z)))
    end
    if s.shake and s.shake > 0 and player then
      player:set_look_vertical(player:get_look_vertical() + (math.random() - 0.5) * s.shake)
      s.shake = s.shake * 0.92
    end
  end,
})

local function box(a, b, node)
  for x = math.min(a[1], b[1]), math.max(a[1], b[1]) do
  for y = math.min(a[2], b[2]), math.max(a[2], b[2]) do
  for z = math.min(a[3], b[3]), math.max(a[3], b[3]) do minetest.set_node({x = x, y = y, z = z}, {name = node}) end end end
end

local DO = {}
function DO.ground(e)  -- grass floor with dirt under it and clear sky above (one VoxelManip write)
  local r = e.radius or 30; local g = e.y or 8
  local vm = minetest.get_voxel_manip()
  local p1, p2 = vm:read_from_map({x = -r, y = g - 3, z = -r}, {x = r, y = g + 25, z = r})
  local area = VoxelArea:new({MinEdge = p1, MaxEdge = p2})
  local data = vm:get_data()
  local dirt, top, air = minetest.get_content_id("default:dirt"),
    minetest.get_content_id(e.node or "default:dirt_with_grass"), minetest.get_content_id("air")
  for z = -r, r do for x = -r, r do
    for y = g - 3, g + 25 do
      data[area:index(x, y, z)] = (y < g) and dirt or (y == g) and top or air
    end end end
  vm:set_data(data); vm:calc_lighting(); vm:write_to_map(true)
end
function DO.trees(e)  -- apple / pine trees at the given spots
  for _, t in ipairs(e.at or {}) do
    local p = V(t)
    if e.kind == "pine" then default.grow_new_pine_tree(p) else default.grow_new_apple_tree(p) end
  end
end
function DO.fov(e) if player then player:set_fov(e.value or 0, false, e.dur or 0) end end
function DO.fill(e) box(e.from, e.to, e.node) end
function DO.node(e) minetest.set_node(V(e.at), {name = e.node}) end
function DO.house(e)  -- hollow box with a roof and a door gap on the -z side
  local a, s, h = e.at, e.size or 5, e.height or 4
  local m, roof = e.node or "default:wood", e.roof or "default:cobble"
  for x = 0, s - 1 do for y = 0, h - 1 do for z = 0, s - 1 do
    if x == 0 or z == 0 or x == s - 1 or z == s - 1 then
      local door = (z == 0 and x == math.floor(s / 2) and y < 2)
      local window = (y == 2 and (x == 0 or x == s - 1) and z == math.floor(s / 2))
      local n = door and "air" or window and "default:glass" or m
      minetest.set_node({x = a[1] + x, y = a[2] + y, z = a[3] + z}, {name = n}) end end end end
  for x = -1, s do for z = -1, s do minetest.set_node({x = a[1] + x, y = a[2] + h, z = a[3] + z}, {name = roof}) end end
end
function DO.actor(e)
  local o = minetest.add_entity(V(e.at), "director:actor"); actors[e.id] = o
  o:set_properties({nametag = e.nametag or "", textures = {e.skin or "character.png"}})
  o:set_yaw(e.yaw or 0); o:set_animation(ANIM[e.anim or "stand"], 30)
  o:get_luaentity().immune = e.immune
end
function DO.walk(e) local o = actors[e.id]; if not o then return end
  local l = o:get_luaentity(); l.target = V(e.to); l.speed = e.speed or 2; o:set_animation(ANIM.walk, 30) end
function DO.anim(e) local o = actors[e.id]; if o then o:set_animation(ANIM[e.anim] or ANIM.stand, e.speed or 30) end end
function DO.face(e) local o = actors[e.id]; if o then o:set_yaw(e.yaw or 0) end end
function DO.jump(e) local o = actors[e.id]; if o then local v = o:get_velocity(); v.y = e.power or 6; o:set_velocity(v) end end
function DO.push(e) local o = actors[e.id]; if o then o:set_velocity(V(e.vel)) end end
function DO.nametag(e) local o = actors[e.id]; if o then o:set_properties({nametag = e.text or ""}) end end
function DO.tnt(e)  -- lit TNT, explodes after fuse seconds
  local p = V(e.at); minetest.set_node(p, {name = "tnt:tnt_burning"})
  minetest.get_node_timer(p):start(e.fuse or 4)
end
function DO.boom(e)
  for _, o in pairs(actors) do local l = o:get_luaentity(); if l then l.blast_from = V(e.at)
    l.launch_v = e.launch_v; l.launch_h = e.launch_h end end
  tnt.boom(V(e.at), {radius = e.radius or 3, damage_radius = (e.radius or 3) * 2,
  explode_center = true, ignore_protection = true, ignore_on_blast = false}) end
function DO.remove(e) local o = actors[e.id]; if o then o:remove(); actors[e.id] = nil end end
function DO.camera(e)
  cam:get_luaentity().shot = {t = 0, dur = e.dur or 0, from = V(e.from or e.to), to = V(e.to or e.from),
    look_at = e.look_at and V(e.look_at), look_actor = e.look_actor, follow = e.follow,
    offset = e.offset and V(e.offset) or {x = 0, y = 2, z = -5}, shake = e.shake}
  if (e.dur or 0) == 0 then cam:set_pos(V(e.from or e.to)) end
end
function DO.shake(e) local s = cam:get_luaentity().shot; if s then s.shake = e.amount or 0.15 end end
function DO.time(e) minetest.set_timeofday(e.value or 0.5) end
function DO.reset(e)  -- new shot: remove actors, rebuild a clean field, set the time of day
  for id, o in pairs(actors) do o:remove(); actors[id] = nil end
  for _, o in ipairs(minetest.get_objects_inside_radius({x = 0, y = 10, z = 0}, 60)) do
    if not o:is_player() then local l = o:get_luaentity()
      if l and l.name ~= "director:cam" then o:remove() end end
  end
  DO.ground({y = 7, radius = e.radius or 34, node = e.node})
  if e.time then minetest.set_timeofday(e.time) end
end
function DO.crowd(e)  -- a grid of actors all facing -z (towards a camera placed at -z)
  local n, gap, at = e.n or 5, e.gap or 2, e.at or {0, 8, 4}
  for i = 0, (e.rows or 3) - 1 do for j = 0, n - 1 do
    local id = "crowd" .. i .. "_" .. j
    DO.actor({id = id, at = {at[1] + (j - (n - 1) / 2) * gap, at[2], at[3] + i * gap}, yaw = math.pi,
      skin = e.skin, immune = true})
  end end
end
function DO.finish() mark("end"); minetest.request_shutdown("done", false, 0) end

local function play(e)
  local fn = DO[e["do"]]
  if fn then local ok, err = pcall(fn, e); if not ok then minetest.log("error", "DIRECTOR ERROR " .. tostring(err)) end end
  if e.mark then mark(e.mark) end
end

local function run()
  minetest.set_timeofday(scene.time or 0.5)
  for _, e in ipairs(scene.events or {}) do  -- the set (t < 0.5) is built right away, in order
    if (e.t or 0) < 0.5 then play(e) end
  end
  -- events that share a time run in the order written (one timer per time; the engine's timers
  -- don't keep insertion order)
  local groups, order = {}, {}
  for _, e in ipairs(scene.events or {}) do
    local t = e.t or 0
    if t >= 0.5 then
      if not groups[t] then groups[t] = {}; table.insert(order, t) end
      table.insert(groups[t], e)
    end
  end
  for _, t in ipairs(order) do
    local g = groups[t]
    minetest.after(t, function() for _, e in ipairs(g) do play(e) end end)
  end
end

minetest.register_on_joinplayer(function(p)
  player = p
  p:hud_set_flags({hotbar = false, healthbar = false, crosshair = false, wielditem = false,
    breathbar = false, minimap = false, minimap_radar = false, chat = false})
  p:set_properties({visual_size = {x = 0, y = 0}, textures = {"blank.png"}, makes_footstep_sound = false})
  p:set_physics_override({gravity = 0, speed = 0, jump = 0})
  p:set_fov(scene.fov or 58, false, 0)  -- tighter than the default 72: actors read on a phone
  p:set_nametag_attributes({text = " ", color = {a = 0, r = 0, g = 0, b = 0}})
  local c = scene.events[1] and scene.events[1].from or {0, 12, -10}
  local area = scene.area or 32
  minetest.emerge_area({x = -area, y = -10, z = -area}, {x = area, y = 40, z = area}, function(_, _, left)
    if left > 0 then return end
    cam = minetest.add_entity(V(c), "director:cam")
    p:set_pos(V(c)); p:set_attach(cam, "", {x = 0, y = 0, z = 0}, {x = 0, y = 0, z = 0})
    minetest.after(1.0, function() mark("start"); run() end)
  end)
end)
