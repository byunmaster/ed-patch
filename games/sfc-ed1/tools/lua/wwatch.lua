-- 쓰기 감시(12-01): WRAM `$7E:F080~F3AF` 에 **누가 쓰나**(PC) — 롬 KR 빌드에서만 나오는 쓰기를 특정한다.
-- 환경: GC_SRM(2048B 세이브) · GC_SLOT(1|2) · WW_LO/WW_HI(기본 7EF080/7EF3AF) · WW_MAXF · WW_KEYS("up:60 a:6 ..." 필드 도착 뒤 입력, 프레임 단위 `키:누른프레임:뒤 대기`)
-- 산출: log.txt — `W pc=<뱅크:주소> addr=<..> val=<..> f=<프레임>` 한 PC 당 첫 세 번만.
local L = dofile(os.getenv("LUA_DIR") .. "/lib.lua")
local MAXF = tonumber(os.getenv("WW_MAXF") or "9000")
local SLOT = tonumber(os.getenv("GC_SLOT") or "2")
local SRM = os.getenv("GC_SRM")
local srmdone = false
emu.addEventCallback(function()
  if SRM and not srmdone and L.f >= 5 then
    srmdone = true
    local fh = io.open(SRM, "rb"); local data = fh:read("a"); fh:close()
    for i = 1, #data do emu.write(i - 1, string.byte(data, i), emu.memType.snesSaveRam) end
    emu.reset(); L.log("SRM written, reset f=" .. L.f)
  end
end, emu.eventType.endFrame)
local sched, t = {}, 6
local function press(k, d, wait) sched[#sched + 1] = { t, k, d }; t = t + d + wait end
t = t + 200
press("start", 8, 200); press("a", 8, 500)
if SLOT == 2 then press("down", 6, 60) end
press("a", 8, 250)
if SLOT == 2 then press("down", 6, 60) end
press("a", 8, 700); press("a", 8, 700); press("a", 8, 800); press("a", 8, 800)
local FIELD_AT = t
L.log("FIELD_AT=" .. t)
for tok in (os.getenv("WW_KEYS") or ""):gmatch("%S+") do
  local k, d, w = tok:match("^(%a+):(%d+):?(%d*)$")
  press(k, tonumber(d), tonumber(w ~= "" and w or "20"))
end
emu.addEventCallback(function()
  local b = {}
  for _, s in ipairs(sched) do if L.f >= s[1] and L.f < s[1] + s[3] then b[s[2]] = true end end
  emu.setInput(b, 0)
end, emu.eventType.inputPolled)
local seen = {}
local lo = tonumber(os.getenv("WW_LO") or "0x7EF080"); local hi = tonumber(os.getenv("WW_HI") or "0x7EF3AF")
local armed = false
emu.addMemoryCallback(function(a, v)
  if not armed then return end
  local s = emu.getState()
  local pc = ((s["cpu.k"] or 0) << 16) | (s["cpu.pc"] or 0)
  seen[pc] = (seen[pc] or 0) + 1
  if seen[pc] <= 3 then L.log(string.format("W pc=%06X addr=%06X val=%02X f=%d", pc, a, v, L.f)) end
end, emu.callbackType.write, lo, hi)
emu.addEventCallback(function()
  if L.f == FIELD_AT then armed = true; L.log("ARMED f=" .. L.f) end
  if L.f >= MAXF then
    local n = 0 for _ in pairs(seen) do n = n + 1 end
    L.log("SUM distinct_pc=" .. n); L.shot(os.getenv("BT_OUT") .. "/end.png"); emu.stop(0)
  end
end, emu.eventType.endFrame)
