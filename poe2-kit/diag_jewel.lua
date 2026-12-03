-- 珠宝物品构造诊断
local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({ GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua", GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua", package.path or "" }, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")
local _R = io.stderr
function print(...) local t = {} for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end _R:write(table.concat(t, "\t"), "\n") end
dofile("_SimpleGraphic.def.lua")
function GetVirtualScreenSize() return 1920, 1080 end
local orig_require = require
function require(name) if name == "lcurl.safe" or name == "lcurl" then return nil end return orig_require(name) end
__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...) if __callbackTable__[name] then return __callbackTable__[name](...) end if __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end end
dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit"); runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]
local json = require("dkjson")
local out = { tests = {} }
local raws = {
  "Rarity: UNIQUE\nGrand Spectrum\nEmerald\nRadius: Small\nImplicits: 0\n2% increased Spirit per socketed Grand Spectrum",
  "Rarity: UNIQUE\nRitual Jewel\nDiamond\nRadius: Small\nImplicits: 0\nPassives in Radius of Resonance can be Allocated without being connected to your tree",
  "Rarity: RARE\nEmerald\nRadius: Small\nImplicits: 0\n+10 to Maximum Life",
  "Rarity: UNIQUE\nMegalomaniac\nDiamond\nRadius: Small\nImplicits: 0\n+1 to Level of all Rare Jewels",
}
for i, raw in ipairs(raws) do
  local ok, it = pcall(function() return new("Item"):Item(raw, "UNIQUE") end)
  local rec = { i = i, ok = ok }
  if ok and it then
    rec.name = it.name; rec.baseName = it.baseName; rec.type = it.type
    rec.rarity = it.rarity; rec.base = it.base and it.base.name or nil
  else
    rec.err = tostring(it)
  end
  out.tests[#out.tests+1] = rec
end
-- PoB2 的 unique 库里有哪些珠宝名
local uniq = {}
local db = main.uniqueDB
if db and db.list then
  for n in pairs(db.list) do if n:find("Jewel") or n:find("Spectrum") or n:find("Ritual") or n:find("Adorned") or n:find("Prism") or n:find("Delirium") or n:find("Apostate") or n:find("Voices") or n:find("Flesh") or n:find("Undying") or n:find("Split") or n:find("Megalomaniac") or n:find("Heart of the Well") or n:find("From Nothing") or n:find("Controlled") or n:find("Heroic") or n:find("Against") then uniq[#uniq+1] = n end
end
end
table.sort(uniq)
out.uniqueJewels = uniq
_R:write(json.encode(out) .. "\n")