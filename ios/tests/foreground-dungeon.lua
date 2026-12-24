-- Host-only fixture. Record typed calls, never engine bytes or game data.
-- Run the selected shipped modules unchanged, skipping unrelated marker types.
local wanted = {
  ["dlua/point.lua"]=true, ["dlua/fnwrap.lua"]=true, ["dlua/util.lua"]=true,
  ["dlua/dungeon.lua"]=true, ["dlua/luamark.lua"]=true,
  ["dlua/lm_pdesc.lua"]=true, ["dlua/lm_1way.lua"]=true,
  ["dlua/lm_props.lua"]=true, ["dlua/lm_trove.lua"]=true
}
local loaded = {}
function crawl_require(name)
  if loaded[name] then return end
  if not wanted[name] then
    assert(name:match("^dlua/lm_[a-z_]+%.lua$"), name)
    return
  end
  loaded[name] = true
  assert(loadfile("dat/" .. name, "t"))()
end

local input = 0
local function unexpected_input()
  input = input + 1
  error("fixture input requested")
end
crawl = {getch=unexpected_input, yesno=unexpected_input}
dgn = {max_bounds=function() return 80, 70 end,
       max_monsters=function() return 600 end}
crawl_require("dlua/dungeon.lua")
crawl_require("dlua/luamark.lua")
for name in pairs(wanted) do assert(loaded[name], name) end

local function stream() return {pos=1} end
local function emit(th, kind, v)
  local t = type(v)
  assert(t == "string" or t == "number" or t == "boolean")
  th[#th+1] = {kind, v}
end
local function take(th, kind)
  local entry = assert(th[th.pos], "read past recorded output")
  assert(entry[1] == kind)
  th.pos = th.pos + 1
  return entry[2]
end
file = {
  marshall=function(th, n) assert(type(n) == "number"); emit(th,"count",n) end,
  marshall_meta=function(th, v) emit(th,"meta",v) end,
  unmarshall_number=function(th) return take(th,"count") end,
  unmarshall_meta=function(th) return take(th,"meta") end
}

local th = stream()
dgn.persist = {branch="D", depths={[1]=3, [2]=7}, empty={}}
dgn_save_data(th)
dgn.persist = {}
dgn_load_data(th)
assert(th.pos == #th+1)
assert(dgn.persist.branch == "D" and dgn.persist.depths[1] == 3)
assert(dgn.persist.depths[2] == 7 and next(dgn.persist.empty) == nil)

-- Mirror the Lua calls in map_lua_marker::write, not its native framing.
local token = {}
local function marker_write(m, out)
  local class = dlua_marker_reader_name(m, "read")
  assert(type(class) == "string")
  dlua_marker_method(m, "write", token, out)
  return class
end
local function round_trip(m, expected)
  local out = stream()
  local name = marker_write(m, out)
  assert(name == expected)
  local restored = dlua_marker_read(name, token, out)
  assert(restored.CLASS == expected and out.pos == #out+1)
  return restored
end
local props = round_trip(props_marker({label="test", nested={score=7}}),
                         "PropertiesDescriptor")
assert(props.props.label == "test" and props.props.nested.score == 7)
local trove = setmetatable({props={floor="floor"},
                            toll={type="item", item={quantity=2}}}, TroveMarker)
local read_trove = round_trip(trove, "TroveMarker")
assert(read_trove.props.floor == "floor" and read_trove.toll.item.quantity == 2)

-- Use a single key so the failing position is independent of hash order.
-- An ordinary function is invalid here. It must never be invoked.
local function partial(writer)
  local out = stream()
  local ok, why = pcall(writer, out)
  assert(not ok and tostring(why):find("Cannot marshall function", 1, true),
         tostring(why))
  assert(#out == 1 and take(out, "count") == 1)
  return #out
end
dgn.persist = {bad=unexpected_input}
local d_calls = partial(dgn_save_data)
local m_calls = partial(function(out)
  marker_write(props_marker({bad=unexpected_input}), out)
end)
assert(input == 0)
-- This hand-made control proves that the dispatcher reaches write and that
-- a prompt would be counted. No shipped marker was observed asking for input.
local probe = props_marker({})
probe.write = function() crawl.yesno() end
local ok, err = pcall(marker_write, probe, stream())
assert(not ok and tostring(err):find("fixture input requested", 1, true))
assert(input == 1)
print(("PASS dungeon, properties and trove round trips, zero input, " ..
       "calls before invalid function errors (dungeon=%d, marker=%d), " ..
       "one synthetic prompt control"):format(d_calls, m_calls))
