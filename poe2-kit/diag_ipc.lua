local ok, ffi = pcall(require, "ffi")
print("ffi 可用: " .. tostring(ok))
if ok then
    local okc, C = pcall(function() return ffi.C end)
    print("ffi.C 可用: " .. tostring(okc))
    if okc then
        pcall(function()
            ffi.cdef[[void Sleep(unsigned int ms);]]
            local t0 = os.clock()
            C.Sleep(50)
            print("Sleep(50) 后 os.clock 差 = " .. string.format("%.3f", os.clock() - t0))
        end)
    end
end
-- 文件轮询测试
local REQ = os.getenv("TEST_REQ") or ""
print("REQ=" .. REQ)
local n = 0
while n < 3 do
    local f = io.open(REQ, "r")
    if f then
        local c = f:read("*a"); f:close()
        os.remove(REQ)
        print("收到请求: " .. c)
        local o = io.open(REQ .. ".resp", "w")
        o:write("ok:" .. c); o:close()
        n = n + 1
    else
        if ok and ffi.C then pcall(function() C.Sleep(20) end) end
    end
end
print("轮询结束")
