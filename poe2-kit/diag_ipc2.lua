local REQ = os.getenv("POB2_REQ")
print("REQ = " .. tostring(REQ))
local n = 0
while n < 100 do
    local f = io.open(REQ, "r")
    if f then
        print("读到请求（第 " .. n .. " 次轮询）")
        local c = f:read("*a"); f:close()
        os.remove(REQ)
        print("内容长度 " .. #c)
        break
    end
    n = n + 1
    local ok, ffi = pcall(require, "ffi")
    if ok then pcall(function() ffi.cdef[[void Sleep(unsigned int ms);]]; ffi.C.Sleep(100) end) end
end
print("轮询结束 n=" .. n)
