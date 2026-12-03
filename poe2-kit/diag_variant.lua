-- 诊断：换装后装备的词缀行数（验证变体过滤是否生效）
local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({ GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua", GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua", package.path or "" }, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")
local _RAW_STDOUT, _RAW_STDERR = io.stdout, io.stderr
function print(...) local t = {} for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end _RAW_STDERR:write(table.concat(t, "\t"), "\n") end
dofile("_SimpleGraphic.def.lua")
function GetVirtualScreenSize() return 1920, 1080 end
local orig_require = require
function require(name) if name == "lcurl.safe" or name == "lcurl" then return nil end return orig_require(name) end
local function readAll(path) local f = io.open(path, "rb"); if not f then return nil end local t = f:read("*a"); f:close(); return t end
__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...) if __callbackTable__[name] then return __callbackTable__[name](...) end if __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end end
dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit"); runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]
local json = require("dkjson")
local out = { tests = {} }
-- 1) 当前 Body Armour（Loreweave）
do
  local slot = build.itemsTab.slots["Body Armour"]
  local id = slot and slot.selItemId
  local it = id and id ~= 0 and build.itemsTab.items[id]
  if it then
    out.tests[#out.tests+1] = { who = "当前 Body Armour", name = it.name,
      explicit = #it.explicitModLines or 0, implicit = #it.implicitModLines or 0,
      hasAlt = it.hasAltVariant, selVar = it.selectedVariant, selBase = it.selectedBaseVariant }
  end
end
-- 2) 候选：The Coming Calamity
local plan = json.decode(readAll((arg and arg[5]) or "")) or {}
for _, c in ipairs(plan.cands or {}) do
  local it = new("Item"):Item(c.raw, "UNIQUE")
  if it then
    it:BuildModList()
    out.tests[#out.tests+1] = { who = "候选 " .. tostring(c.cn), name = it.name,
      explicit = #it.explicitModLines or 0, implicit = #it.implicitModLines or 0,
      hasAlt = it.hasAltVariant, selVar = it.selectedVariant, selBase = it.selectedBaseVariant,
      rawLines = #(it.rawLines or {}) }
  end
end
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()
