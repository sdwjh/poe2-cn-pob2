-- 复现 ImportTab else 分支的基底匹配
local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({ GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua", GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua", package.path or "" }, ";")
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
local tls = { "Secured Wraps", "Unset Ring", "Soaring Spear", "Runeforged Daggerfoot Shoes",
	"Akoyan Spear", "Solar Amulet", "Ancestral Tiara", "Golden Charm", "Utility Belt",
	"Ornate Ringmail", "Gargantuan Mana Flask", "Gargantuan Life Flask", "Silver Charm", "Thawing Charm", "Shrine Sceptre" }
local out = { tests = {}, baseCount = 0 }
for _ in pairs(data.itemBases) do out.baseCount = out.baseCount + 1 end
for _, tl in ipairs(tls) do
	local hit = nil
	for baseName, baseData in pairs(data.itemBases) do
		local s, e = tl:find(baseName, 1, true)
		if s then hit = baseName; break end
	end
	local exact = (data.itemBases[tl] ~= nil)
	out.tests[#out.tests+1] = { typeLine = tl, matched = hit, exactBase = exact, baseExists = hit and (data.itemBases[hit] ~= nil) }
end
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()