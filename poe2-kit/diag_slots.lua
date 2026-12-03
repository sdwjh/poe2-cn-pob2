-- 诊断：导入后哪些槽位没拿到物品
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
local function readAll(path) local f = io.open(path, "rb"); if not f then return nil end local t = f:read("*a"); f:close(); return t end
__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...) if __callbackTable__[name] then return __callbackTable__[name](...) end if __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end end
dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit"); runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]
local json = require("dkjson")
local chardata = json.decode(readAll((arg and arg[2]) or ""))
local adapter = dofile((arg and arg[4]) or "pob2_adapter.lua")
adapter.apply(build, chardata)
build.importTab:ImportItemsAndSkills(chardata)
local out = { slots = {}, items = {} }
-- 1) 每个槽位选中的物品
for name, slot in pairs(build.itemsTab.slots or {}) do
	local id = slot.selItemId
	local it = (id and id ~= 0) and build.itemsTab.items[id] or nil
	out.slots[#out.slots+1] = { name = name, id = id or 0,
		itemName = it and it.name or nil, baseName = it and it.baseName or nil,
		title = it and it.title or nil, type = it and it.type or nil,
		rarity = it and it.rarity or nil }
end
-- 2) char_data 里我们给的 equipment
for _, e in ipairs(chardata.equipment or {}) do
	out.items[#out.items+1] = { inv = e.inventoryId, name = e.name, typeLine = e.typeLine, frameType = e.frameType }
end
_RAW_STDOUT:write(json.encode(out) .. "\n"); _RAW_STDOUT:flush()