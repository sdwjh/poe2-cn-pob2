-- 导出 PoB2 的 unique 库（权威：name + 基底）。
-- 用法: python run_lua.py <engine> dump_unique_db.lua
local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({
	GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua",
	GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua",
	package.path or "",
}, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")
local _RAW_STDOUT = io.stdout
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
local json = require("dkjson")
local out = { uniques = {} }
local db = main.uniqueDB
if db and db.list then
  for key, item in pairs(db.list) do
    local base = item.baseName or ""
    local pure = key
    if base ~= "" and key:sub(-(#base + 2)) == ", " .. base then
      pure = key:sub(1, #key - (#base + 2))
    end
    out.uniques[#out.uniques+1] = { key = key, name = pure, base = base };
  end
end
table.sort(out.uniques, function(a, b) return a.name < b.name end)
_RAW_STDOUT:write(json.encode(out) .. "\n")
_RAW_STDOUT:flush()