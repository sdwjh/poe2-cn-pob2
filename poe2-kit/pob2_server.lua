local GAME_DIR = (arg and arg[1]) or "."
package.path = table.concat({
	GAME_DIR .. "/?.lua", GAME_DIR .. "/?/init.lua",
	GAME_DIR .. "/lua/?.lua", GAME_DIR .. "/lua/?/init.lua",
	package.path or "",
}, ";")
package.cpath = table.concat({ GAME_DIR .. "/?.dll", package.cpath or "" }, ";")

local _RAW_STDOUT, _RAW_STDERR = io.stdout, io.stderr
local _S, _E = io.stdout, io.stderr
function print(...)
	local t = {}
	for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end
	_RAW_STDERR:write(table.concat(t, "\t"), "\n")
	_RAW_STDERR:flush()
end

dofile("_SimpleGraphic.def.lua")

-- HeadlessWrapper 提供但 _SimpleGraphic.def.lua 没有的
function GetVirtualScreenSize() return 1920, 1080 end

local orig_require = require
function require(name)
	if name == "lcurl.safe" or name == "lcurl" then return nil end
	return orig_require(name)
end

-- _SimpleGraphic.def.lua 的 LoadModule/PLoadModule 是空桩，必须自己实现
local function _pob_loadfile(nm)
	local cands = { nm, nm .. ".lua" }
	for _, c in ipairs(cands) do
		local f = loadfile(c)
		if f then return f end
	end
	return nil, "cannot open " .. tostring(nm)
end
function LoadModule(nm, ...)
	local f, e = _pob_loadfile(nm)
	if not f then
		error("LoadModule() error loading '" .. tostring(nm) .. "': " .. tostring(e))
	end
	-- 树版本：角色数据来自哪个树版本就用哪个。
	-- PoB2 默认用最新树（1.0 起是 1_0），但 1.0 之前采集的角色数据落在旧树上，
	-- 不钉住版本的话天赋节点会全部落空（表现为 155 个 hash 落位失败）。
	if nm == "GameVersions" then
		local _res = { f(...) }
		local _tv = os.getenv("POB2_TREE_VERSION")
		if _tv and _tv ~= "" and treeVersionList then
			for _i = 1, #treeVersionList do
				if treeVersionList[_i] == _tv then
					latestTreeVersion = _tv
					break
				end
			end
		end
		return unpack(_res)
	end
	return f(...)
end
function PLoadModule(nm, ...)
	local f, e = _pob_loadfile(nm)
	if f then return PCall(f, ...) end
	error("PLoadModule() error loading '" .. tostring(nm) .. "': " .. tostring(e))
end

__callbackTable__ = __callbackTable__ or {}
function runCallback(name, ...)
	if __callbackTable__[name] then return __callbackTable__[name](...)
	elseif __mainObject__ and __mainObject__[name] then return __mainObject__[name](__mainObject__, ...) end
end

dofile("Launch.lua")
__mainObject__.continuousIntegrationMode = os.getenv("CI")
runCallback("OnInit")
runCallback("OnFrame")
build = __mainObject__.main.modes["BUILD"]


local json = require("dkjson")
local function readAll(path) local f=io.open(path,"rb") if not f then return nil end local t=f:read("*a") f:close() return t end
local chardata = json.decode(readAll((arg and arg[2]) or ""))
local adapter = dofile((arg and arg[4]) or "pob2_adapter.lua")
adapter.apply(build, chardata)
build.importTab:ImportItemsAndSkills(chardata)
build.importTab:ImportPassiveTreeAndJewels(chardata)
for _s, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then local itm = build.itemsTab.items[slot.selItemId]; if itm and itm.armourData then itm:BuildModList() end end
end
adapter.allocTree(build, chardata)
build.buildFlag = true; runCallback("OnFrame")
build.calcsTab:BuildOutput()
local gd = build.data.gems
local function gname(gem)
	if not gem then return "?" end
	if gem.nameSpec and gem.nameSpec ~= "" then return gem.nameSpec end
	if gem.gemId and gd[gem.gemId] then
		local sk = build.data.skills[gd[gem.gemId].grantedEffectId]
		return (sk and sk.name) or gd[gem.gemId].name
	end
	return "?"
end

--  常驻服务：文件 IPC（不改编宿主）
--   请求 POB2_REQ（JSON）-> 处理 -> 响应 POB2_REQ+".resp"（+ ".done" 标记）
local REQ = os.getenv("POB2_REQ") or ""
local RESP = REQ .. ".resp"
local _ok_ffi, _ffi = pcall(require, "ffi")
if _ok_ffi then pcall(function() _ffi.cdef[[void Sleep(unsigned int ms);]] end) end
local function sleepMs(ms)
	if _ok_ffi then pcall(function() _ffi.C.Sleep(ms) end)
	else os.execute("ping -n 1 127.0.0.1 > nul") end
end
local function writeResp(obj)
	local f = io.open(RESP, "w")
	if not f then return end
	f:write(json.encode(obj))
	f:close()
	local d = io.open(REQ .. ".done", "w")
	if d then d:write("1") d:close() end
end

-- 换辅助宝石（PoB2 原生：改 gemList + ProcessSocketGroup）
local function setSupport(group, index, oldName, newName)
	local sg = build.skillsTab.socketGroupList[group]
	if not sg then return nil, "没有技能组 " .. tostring(group) end
	local grantedEffect = nil
	for _k, _sk in pairs(build.data.skills or {}) do
		if _sk and _sk.name == newName then grantedEffect = _sk break end
	end
	if not grantedEffect then return nil, "PoB2 里没有技能 " .. tostring(newName) end
	local newId = build.data.gemForSkill and build.data.gemForSkill[grantedEffect] or grantedEffect.id
	if type(newId) == "table" then newId = newId.id or newId.gameId end
	if not newId then return nil, "技能没有对应宝石" end
	local g = nil
	for _k, _gg in ipairs(sg.gemList or {}) do
		if _gg and oldName and _gg.nameSpec == oldName then g = _gg break end
	end
	if not g and index ~= nil then g = sg.gemList[(tonumber(index) or 0) + 2] end
	if not g then return nil, "组 " .. tostring(group) .. " 里没有辅助宝石 " .. tostring(oldName) end
	local oldId, oldSkill, oldName2 = g.gemId, g.skillId, g.nameSpec
	g.gemId = newId
	g.skillId = nil
	g.nameSpec = newName
	build.skillsTab:ProcessSocketGroup(sg)
	return { sg = sg, g = g, oldId = oldId, oldSkill = oldSkill, oldName = oldName2 }
end

local function restoreSupport(st)
	if not st then return end
	st.g.gemId = st.oldId
	st.g.skillId = st.oldSkill
	st.g.nameSpec = st.oldName
	build.skillsTab:ProcessSocketGroup(st.sg)
end

-- 找 unique 对象（PoB2 自己的库：变体状态正确）
local uniqDB = main.uniqueDB and main.uniqueDB.list or {}
local function findUnique(name, base)
	if not name then return nil end
	local item = uniqDB[name .. ", " .. (base or "")]
	if item then return item end
	for _k, _vv in pairs(uniqDB) do
		if _k:sub(1, #name) == name and _k:sub(#name + 1, #name + 2) == ", " then return _vv end
	end
	return nil
end

--  快路径：calcFunc override（PoB2 的「虚拟换装」；比 BuildOutput 快 89 倍，数值一致）
local calcs = require("Modules.Calcs")
local calcFunc, calcBase = calcs.getMiscCalculator(build)
local function rd(o, s) return data.powerStatList.GetFromOutput(o, { stat = s }) end

-- 扫一组（只扫指定的组；变体只影响它那个组）
local function scanGroups(rows, ovr, groups)
	local _gs = nil
	if groups and #groups > 0 then
		_gs = {}
		for _k, _g in ipairs(groups) do _gs[tonumber(_g)] = true end
	end
	for gi = 1, #(build.skillsTab.socketGroupList or {}) do
		if _gs and not _gs[gi] then goto continueGroup end
		local g = build.skillsTab.socketGroupList[gi]
		if not g then goto continueGroup end
		local nm = gname(g.gemList and g.gemList[1])
		for _, useSet2 in ipairs({false, true}) do
			-- 1.0 起武器组是数值型（activeItemSet.weaponSet = 1/2/3），之前是布尔
			build.itemsTab.activeItemSet.weaponSet = useSet2 and 2 or 1
			build.itemsTab.activeItemSet.useSecondWeaponSet = useSet2
			build.mainSocketGroup = gi
			local _args = { mainSocketGroup = gi }
			if ovr and ovr[1] and ovr[2] then
				_args.repSlotName = ovr[1]
				_args.repItem = ovr[2]
			end
			--  与批量路径完全一致（只传两个参数）：传第三个 {} 会走
			--   PoB2 的 fastEnv 增量路径（要 cachedPlayerDB），那条极慢
			local ok, o = pcall(calcFunc, _args, true)
			if ok and o then
				rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2,
					ws = useSet2 and 2 or 1, dps = rd(o, "TotalDPS") or 0,
					hit = rd(o, "AverageDamage") or 0, spd = rd(o, "Speed") or 0,
					crit = rd(o, "CritChance") or 0 }
			else
				rows[#rows+1] = { gi = gi, skill = nm, useSet2 = useSet2,
					ws = useSet2 and 2 or 1, dps = -1 }
			end
		end
		::continueGroup::
	end
end

local function handle(req)
	local cmd = req.cmd or ""
	if cmd == "ping" then return { ok = true, pong = true } end
	if cmd == "reload" then
		local raw = readAll(req.char)
		local cd = raw and json.decode(raw) or nil
		if not cd then return { ok = false, error = "读不到 char_data" } end
		chardata = cd
		adapter.apply(build, cd)
		build.importTab:ImportItemsAndSkills(cd)
		--  与批量路径一致：只有 needs_tree 才重导天赋与珠宝
		--   （每次都重导会让天赋状态不同 -> 数值不可信，实测差 16%~94%）
		if req.needs_tree then
			build.importTab:ImportPassiveTreeAndJewels(cd)
			adapter.allocTree(build, cd)
		end
		build.calcsTab:BuildOutput()
		return { ok = true, reloaded = true }
	end
	-- ★ 打开 PoB2 的条件配置项（★ 条件型辅助石需要它才能算出收益）
	if cmd == "setconfig" then
		local ct = build.configTab
		if not ct then return { ok = false, error = "没有配置页" } end
		local input = ct.configSets[ct.activeConfigSetId].input
		local applied = {}
		for _, item in ipairs(req.settings or {}) do
			local v = item.value
			if type(v) == "string" then
				if v == "true" then v = true
				elseif v == "false" then v = false
				elseif tonumber(v) then v = tonumber(v) end
			end
			input[item.var] = v
			applied[item.var] = v
		end
		ct:BuildModList()
		return { ok = true, applied = applied }
	end

	if cmd == "scan" then
		local rows = {}
		local ok = true
		local msg = ""
		local _ovr = nil
		local _op = req.op
		if _op then
			if _op.op == "equip" then
				local _it = nil
				if _op.unique then
					_it = findUnique(_op.unique, _op.base)
				elseif _op.raw and _op.raw ~= "" then
					_it = new("Item"):Item(_op.raw)
					build.itemsTab:AddItem(_it, true)
				end
				if _it then _ovr = { _op.slot, _it } end
			elseif _op.op == "setsupport" then
				local _st, _serr = setSupport(_op.group, _op.index, _op.old, _op.new)
				if not _st then ok = false msg = _serr end
				APPLY_STATE = { kind = "support", st = _st }
			end
		end
		if ok then
			local _sok, _serr = pcall(scanGroups, rows, _ovr, req.groups)
			if not _sok then return { ok = false, error = "scanGroups: " .. tostring(_serr), groups_type = type(req.groups) } end
		end
		if APPLY_STATE and APPLY_STATE.kind == "support" then restoreSupport(APPLY_STATE.st) end
		APPLY_STATE = nil
		return { ok = ok, message = msg, rows = rows }
	end
	return { ok = false, error = "未知命令 " .. tostring(cmd) }
end

--  就绪标记（Python 侧等它再发请求）
local readyf = io.open(REQ .. ".ready", "w")
if readyf then readyf:write("1") readyf:close() end
print("[server] 就绪 req=" .. REQ)
local _idle = 0
while true do
	local f = io.open(REQ, "r")
	if f then
		local content = f:read("*a")
		f:close()
		os.remove(REQ)
		--  pcall：Python 侧可能已删掉 .done（文件不存在时 os.remove 会抛错 -> 服务死掉）
		pcall(os.remove, REQ .. ".done")
		local req = json.decode(content)
		local resp = { ok = false, error = "请求不是合法 JSON" }
		if req then resp = handle(req) end
		writeResp(resp)
		_idle = 0
	else
		_idle = _idle + 1
		if _idle > 36000 then print("[server] 空闲退出") break end
		sleepMs(10)
	end
end
