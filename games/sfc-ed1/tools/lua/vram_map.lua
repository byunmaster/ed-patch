-- VRAM 지도(12-01, 잔상 근본안 ①): 장면별로 VRAM 이 **실제로 써진** 곳(쓰기 콜백)과 PPU 가 가리키는 곳(BG 글자·타일맵·OBJ 기준)을 센다.
--   「스냅샷에서 0 이 아닌 곳」은 지난 장면의 찌꺼기를 못 가르므로, **부팅 뒤 한 번도 안 써진 구역**이 확실한 빈칸이다.
-- 환경: VM_SRM(2048B .srm, 없으면 새 게임) · VM_SLOT(1|2) · VM_MAXF · VM_SEED · VM_SCRIPT(0 = 입력 없음, 1 = 필드 메뉴 무작위) · VM_PLAIN(1 = 부팅 입력 없이 전부 방치)
-- ⚠ VM_POLL=1 을 같이 준다(지도는 lib.lua → vram_poll.lua 가 만든다). 산출: log.txt — `PPU f=…` 주기 · `MAP f=…` 256B 단위 쓰기 횟수 비트맵(256칸, `.`=0 `x`=1+) · 끝에 `FINAL`
local L = dofile(os.getenv("LUA_DIR") .. "/lib.lua")
local MAXF = tonumber(os.getenv("VM_MAXF") or "20000")
local SEED = tonumber(os.getenv("VM_SEED") or "1")
local SLOT = tonumber(os.getenv("VM_SLOT") or "2")
local SRM = os.getenv("VM_SRM")
local srmdone = false
emu.addEventCallback(function()
  if SRM and not srmdone and L.f >= 5 then
    srmdone = true
    local fh = io.open(SRM, "rb"); local data = fh:read("a"); fh:close()
    for i = 1, #data do emu.write(i - 1, string.byte(data, i), emu.memType.snesSaveRam) end
    emu.reset()
  end
end, emu.eventType.endFrame)
local sched = {}
local t = 6
local function press(k, d, wait) sched[#sched + 1] = { t, k, d }; t = t + d + wait end
if os.getenv("VM_PLAIN") ~= "1" then
  t = t + 200
  press("start", 8, 200)
  if SRM then
    press("a", 8, 500); if SLOT == 2 then press("down", 6, 60) end
    press("a", 8, 250); if SLOT == 2 then press("down", 6, 60) end
    press("a", 8, 700); press("a", 8, 700); press("a", 8, 800); press("a", 8, 800)
  else
    press("start", 8, 200); press("a", 8, 300)
    for _ = 1, 70 do press("a", 6, 70) end
  end
end
local rs = SEED
local function rnd(n) rs = (rs * 1103515245 + 12345) % 2147483648; return (rs >> 8) % n end
if os.getenv("VM_SCRIPT") == "1" then
  local keys = { "up", "down", "left", "right", "a", "a", "b" }
  while t < MAXF - 400 do
    press("b", 6, 40)
    for _ = 1, 4 + rnd(10) do press(keys[1 + rnd(#keys)], 5, 12 + rnd(40)) end
    for _ = 1, 6 do press("b", 5, 25) end
  end
end
if os.getenv("VM_SCRIPT") == "2" then -- 무작위 걷기(전투·던전·상점 문 따위에 닿는다)
  local dirs = { "up", "down", "left", "right" }
  while t < MAXF - 400 do
    local d = dirs[1 + rnd(4)]
    press(d, 20 + rnd(60), 2)
    if rnd(6) == 0 then press("a", 6, 40) end
  end
end
emu.addEventCallback(function()
  local b = {}
  for _, s in ipairs(sched) do if L.f >= s[1] and L.f < s[1] + s[3] then b[s[2]] = true end end
  emu.setInput(b, 0)
end, emu.eventType.inputPolled)
emu.addEventCallback(function() if L.f >= MAXF then L.log('FINAL'); emu.stop(0) end end, emu.eventType.endFrame)
