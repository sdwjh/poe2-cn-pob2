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
    -- ★ rawLines 是 PoB2 解析后的**原始文本行**（Item.lua:484 self.rawLines = {}），
    --   拼起来就是这件 unique 的完整物品文本（含词缀）—— 直接用 PoB2 自己的数据，
    --   不用正则去猜 Data/Uniques/*.lua 的源码（Special/Generated.lua 是代码构造的，抓不到）。
    local _rl = {}
    for _i = 1, #(item.rawLines or {}) do
      local _l = item.rawLines[_i]
      if _l ~= nil and _l ~= "" then _rl[#_rl+1] = tostring(_l) end
    end
    local _raw = table.concat(_rl, "\n")
    -- ★ 补 Rarity 行：Special/Generated.lua 构造的 unique（Heart of the Well 等）
    --   的 rawLines 里没有 Rarity，PoB2 的 Item(raw) 需要它来定 rarity。
    if _raw:sub(1, 8) ~= "Rarity: " then _raw = "Rarity: UNIQUE\n" .. _raw end
    out.uniques[#out.uniques+1] = { key = key, name = pure, base = base, raw = _raw };
  end
end
table.sort(out.uniques, function(a, b) return a.name < b.name end)
_RAW_STDOUT:write(json.encode(out) .. "\n")
_RAW_STDOUT:flush()