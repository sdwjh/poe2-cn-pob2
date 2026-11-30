local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({ GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua", GAME_DIR .. "/lua/?.lua", package.path or "" }, ";")
local function LM(nm)
	local cands = { nm, nm .. ".lua" }
	for _, c in ipairs(cands) do
		local f = loadfile(c)
		if f then return f() end
	end
	error("cannot open " .. tostring(nm))
end
local json = require("dkjson")
local tree = LM("TreeData/0_5/tree")
local out = { classes = {}, ascendancyToClass = {} }
for classId, classData in pairs(tree.classes or {}) do
	local cname = classData.name
	out.classes[tostring(classId)] = cname
	for _ascId, asc in pairs(classData.ascendancies or {}) do
		if asc.name then out.ascendancyToClass[asc.name] = cname end
	end
end
io.stdout:write(json.encode(out), "\n")
io.stdout:flush()
