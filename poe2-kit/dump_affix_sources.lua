-- 枚举层数据导出：宝石 / 辅助宝石 / 天赋节点 / 升华节点 / 涂油可缩放性
-- 输出 JSON，由 build_affix_sources.py 落盘成版本绑定的数据文件。
-- 全部取自 PoB2 自己的数据，★ 不做任何推算。
--
-- 技能标签（skillTypes）不在这里导出：Data/Skills/*.lua 的注册函数依赖
-- 宿主环境（SkillType / ModFlag / bit 全局），★ 改由 Python 侧按行解析
-- 同一批文件（结构规整，skillTypes 恒在单行），★ 口径一致。
local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({ GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua", GAME_DIR .. "/lua/?.lua", package.path }, ";")

local function LM(nm)
	local cands = { nm, nm .. ".lua" }
	for _, c in ipairs(cands) do
		local f = loadfile(c)
		if f then return f() end
	end
	error("cannot open " .. tostring(nm))
end

local json = require("dkjson")

local out = { gems = {}, supports = {}, nodes = {}, scalable = {} }

-- 宝石与辅助宝石
local gems = LM("Data/Gems")
for key, g in pairs(gems) do
	if type(g) == "table" and g.name then
		local tagList = {}
		if type(g.tags) == "table" then
			for k, v in pairs(g.tags) do
				if v then tagList[#tagList+1] = tostring(k) end
			end
			table.sort(tagList)
		end
		local rec = { name = g.name, baseTypeName = g.baseTypeName,
			gemType = g.gemType, tags = tagList, tagString = g.tagString,
			grantedEffectId = g.grantedEffectId, gameId = g.gameId,
			variantId = g.variantId, Tier = g.Tier,
			-- 属性需求（PoB2 导入辅助石时会校验，★ 不足则整颗被跳过）
			reqStr = g.reqStr, reqDex = g.reqDex, reqInt = g.reqInt }
		if g.gemType == "Support" then out.supports[key] = rec else out.gems[key] = rec end
	end
end

-- 天赋树节点（含升华节点与珠宝插槽）
local ver = os.getenv("POB2_TREE_VERSION") or "1_0"
local tree = LM("TreeData/" .. ver .. "/tree")
for id, nd in pairs(tree.nodes or {}) do
	if type(nd) == "table" then
		local stats = {}
		if type(nd.stats) == "table" then
			for _, s in ipairs(nd.stats) do
				if type(s) == "string" then stats[#stats+1] = s end
			end
		end
		out.nodes[tostring(id)] = { name = nd.name, stats = stats,
			ascendancy = nd.ascendancyName,
			isJewelSocket = nd.isJewelSocket and true or false,
			isNotable = nd.isNotable and true or false,
			group = nd.group, orbit = nd.orbit, orbitIndex = nd.orbitIndex,
			stringId = nd.stringId }
	end
end
out.tree_version = ver

-- 涂油可缩放性：★ 哪些词缀能被涂油放大
local okc, scal = pcall(LM, "Data/ModScalability")
if okc and type(scal) == "table" then
	for text, forms in pairs(scal) do
		if type(forms) == "table" then
			for _, f in ipairs(forms) do
				if type(f) == "table" and f.isScalable then
					out.scalable[text] = true
					break
				end
			end
		end
	end
end

local outFile = arg and arg[2]
if not outFile then error("usage: dump_affix_sources.lua <game_dir> <out.json>") end
local fh = assert(io.open(outFile, "wb"))
fh:write(json.encode(out))
fh:close()

local function count(t) local n = 0 for _ in pairs(t) do n = n + 1 end return n end
io.stdout:write("dumped gems=" .. count(out.gems)
	.. " supports=" .. count(out.supports)
	.. " nodes=" .. count(out.nodes)
	.. " scalable=" .. count(out.scalable)
	.. " tree=" .. tostring(out.tree_version) .. "\n")
io.stdout:flush()
