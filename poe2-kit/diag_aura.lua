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
	if f then return f(...) end
	error("LoadModule() error loading '" .. tostring(nm) .. "': " .. tostring(e))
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
local out = { groups = {}, active = {} }
local function readAll(path) local f=io.open(path,"rb") if not f then return nil end local t=f:read("*a"); f:close(); return t end
local chardata = json.decode(readAll((arg and arg[2]) or ""))
local adapter = dofile((arg and arg[4]) or "pob2_adapter.lua")
adapter.apply(build, chardata)
build.importTab:ImportItemsAndSkills(chardata)
build.importTab:ImportPassiveTreeAndJewels(chardata)
for _s, slot in pairs(build.itemsTab.slots or {}) do
	if slot.selItemId and slot.selItemId ~= 0 then local itm = build.itemsTab.items[slot.selItemId]; if itm and itm.armourData then itm:BuildModList() end end
end
local n = adapter.allocTree(build, chardata)
-- socket groups
for gi, g in ipairs(build.skillsTab.socketGroupList or {}) do
	local names = {}
	for _, gem in ipairs(g.gemList or {}) do
		names[#names+1] = (gem.grantedEffect and gem.grantedEffect.name or gem.name or "?") .. (gem.support and "(S)" or "")
	end
	out.groups[#out.groups+1] = { i = gi, gems = table.concat(names, " + ") }
end
build.mainSocketGroup = tonumber((arg and arg[3]) or "") or 1
build.buildFlag = true; runCallback("OnFrame")
build.calcsTab:BuildOutput()
local env = build.calcsTab.mainEnv
local json = require("dkjson")
local out = { auras = {}, facts = {} }
-- 1) 每个技能组里的光环技能实例
for gi, g in ipairs(build.skillsTab.socketGroupList or {}) do
    for _, gem in ipairs(g.gemList or {}) do
        local gn = (gem.nameSpec or gem.name or (gem.grantedEffect and gem.grantedEffect.name) or "")
        if gn:find("Purity") or gn:find("Herald") then
            local rec = { group = gi, name = gn, level = gem.level, quality = gem.quality }
            -- 技能表：该等级对应的 stat 值
            local ge = gem.grantedEffect
            if ge and ge.levels and gem.level then
                local lv = ge.levels[gem.level]
                rec.statAtLevel = (type(lv) == "table") and tostring(lv[1]) or tostring(lv)
            end
            -- 技能自己给的抗性 mod（statSet 里）
            local ss = gem.skillModList and gem.skillModList.mods
            local ms = {}
            for _, m in ipairs(ss or {}) do
                if m.name and (m.name:find("Resist") or m.name:find("Elemental")) then
                    ms[#ms+1] = tostring(m.type) .. " " .. tostring(m.value) .. " " .. tostring(m.name)
                        .. " [" .. tostring(m.source or "") .. "]"
                end
            end
            rec.mods = table.concat(ms, " | ")
            -- activeEffect 的 statSetCalcs
            local sc = {}
            if gem.activeEffect and gem.activeEffect.statSetCalcs then
                for k, v in pairs(gem.activeEffect.statSetCalcs) do
                    if type(v) == "number" or type(v) == "string" then sc[k] = tostring(v) end
                end
            end
            rec.statCalcs = sc
            out.auras[#out.auras+1] = rec
        end
    end
end
-- 1b) 直接读 PoB2 技能表：Purity of Fire 的 levels 表（stat 值随等级）
for sid, eff in pairs(build.data.gems or {}) do
    if (eff.name or "") == "Purity of Fire" or (eff.baseTypeName or "") == "Purity of Fire" then
        local lv = {}
        for k, v in pairs(eff.levels or {}) do
            if k == 1 or k == 18 or k == 19 or k == 20 or k == 21 then
                lv[#lv+1] = tostring(k) .. "=>" .. tostring((type(v) == "table") and v[1] or v)
            end
        end
        local q = {}
        if eff.qualityStats and eff.qualityStats[1] then
            q[1] = tostring(eff.qualityStats[1][1]) .. " x" .. tostring(eff.qualityStats[1][2])
        end
        out.auras[#out.auras+1] = { skillId = sid, levels = table.concat(lv, ", "),
            qualityStat = table.concat(q, ",") }
    end
end
-- 1c) 逐组计算，读出 activeEffect.level（PoB2 认定的技能有效等级）
for gi = 1, #(build.skillsTab.socketGroupList or {}) do
    build.mainSocketGroup = gi
    build.buildFlag = true
    runCallback("OnFrame")
    build.calcsTab:BuildOutput()
    local e2 = build.calcsTab.mainEnv
    if e2 and e2.player then
        for _, s in ipairs(e2.player.activeSkillList or {}) do
            local nm = (s.grantedEffect and s.grantedEffect.name) or s.name or "?"
            if nm:find("Purity") or nm:find("Herald") then
                report.auraSkills[#report.auraSkills+1] = {
                    group = gi, name = nm,
                    level = s.level, effectLevel = s.activeEffect and s.activeEffect.level,
                    quality = s.quality, baseName = s.grantedEffect and s.grantedEffect.baseTypeName }
            end
        end
    end
end
-- 2) 玩家 modDB 里光环给的抗性 mod（全部字段）
if env.modDB and env.modDB.mods then
    for nm, ml in pairs(env.modDB.mods) do
        if type(ml) == "table" then
            for i = 1, #ml do
                local m = ml[i]
                local src = tostring(m and m.source or "")
                if src:find("PurityOfFire") or src:find("Herald") then
                    local f = {}
                    for k, v in pairs(m) do
                        if type(v) == "string" or type(v) == "number" or type(v) == "boolean" then
                            f[k] = tostring(v)
                        end
                    end
                    out.facts[#out.facts+1] = f
                end
            end
        end
    end
end
-- 3) modDB 里所有与技能等级相关的 mod（name 含 Level / GemProperty / SupportedGemProperty）
if env.modDB and env.modDB.mods then
    for nm, ml in pairs(env.modDB.mods) do
        if type(ml) == "table" and (nm:find("Level") or nm:find("GemProperty")) then
            for i = 1, #ml do
                local m = ml[i]
                local f = { name = nm, type = m.type, value = tostring(m.value),
                    source = tostring(m.source or "") }
                if type(m.value) == "table" then
                    for k, v in pairs(m.value) do
                        if type(v) ~= "table" then f["v." .. k] = tostring(v) end
                    end
                end
                out.facts[#out.facts+1] = f
            end
        end
    end
end
-- 4) PoB2 实际分配的节点类型统计（看有没有 Mastery 需要 mastery_effects 才能分配）
if build.spec and build.spec.allocNodes then
    local ty = {}
    local mast = {}
    for id, node in pairs(build.spec.allocNodes) do
        local t = tostring(node.type or "Normal")
        ty[t] = (ty[t] or 0) + 1
        if t == "Mastery" then mast[#mast+1] = tostring(id) .. ":" .. tostring(node.dn or "?") end
    end
    out.allocTypes = ty
    out.masteryNodes = mast
end
-- 5) 直接问 PoB2 的 ModParser：这几句英文分别解析成什么
do
    local _ml = rawget(_G, "modLib")
    if _ml and _ml.parseMod then
        local _tests = {
            "78% increased Evasion Rating",
            "78% increased Energy Shield",
            "78% increased Evasion and Energy Shield",
            "44% increased Global Armour, Evasion and Energy Shield",
        }
        local _res = {}
        for _, _line in ipairs(_tests) do
            local _mods, _extra = _ml.parseMod(_line)
            local _names = {}
            for _, _m in ipairs(_mods or {}) do
                _names[#_names+1] = tostring(_m.type) .. ":" .. tostring(_m.name) .. "=" .. tostring(_m.value)
            end
            _res[#_res+1] = { line = _line, extra = tostring(_extra or ""), mods = table.concat(_names, " | ") }
        end
        out.parseTests = _res
    end
end
io.stdout:write(json.encode(out), "\n") io.stdout:flush()
