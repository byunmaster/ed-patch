-- 잔상 검사기(11-30 밤, 관리자 승인 설계 1단계) — **롬을 안 바꾸고** 불변식을 잰다: 슬롯마다 오너 표가 말하는 글리프(`owner`)와 VRAM 의 실제 글자 모양이 같은가.
--   owner[s] = 글리프 색인 → 롬 글리프 뱅크 32B(위 타일 16B + 아래 16B) ↔ VRAM 의 그 슬롯 타일 둘. 다르면 **표와 VRAM 이 어긋난 것**(= 「한 번 나오면 계속」 후보).
--   큐에 아직 대기 중인 슬롯은 건너뛰고, 3번 연속(15프레임) 같은 어긋남이 이어질 때만 센다. 큐 상태(머리-꼬리)의 최댓값·가득 참도 센다.
-- 환경: GC_CFG(`ghost_cfg.py` 산출 lua) · GC_SRM(2048B .srm) · GC_SLOT(1|2, 기본 2) · GC_SEED · GC_MAXF · GC_SCRIPT(1이면 무작위 창 열고닫기, 기본 1) · BT_OUT
-- 산출: log.txt — `CHK f=<프레임> n=<검사 슬롯 수> bad=<어긋난 슬롯 수>` 주기 요약 · `BAD f s owner win vnext` 어긋남 시작 · `SUM` 끝 요약 · shots/bad_<프레임>.png
local L = dofile(os.getenv("LUA_DIR") .. "/lib.lua")
local C = dofile(os.getenv("GC_CFG"))
local MAXF = tonumber(os.getenv("GC_MAXF") or "20000")
local SEED = tonumber(os.getenv("GC_SEED") or "1")
local SLOT = tonumber(os.getenv("GC_SLOT") or "2")
local PRG, VRAM = emu.memType.snesPrgRom, emu.memType.snesVideoRam
local function prg(a) return emu.read(a, PRG, false) end
local function vr(a) return emu.read(a, VRAM, false) end

-- ── 세이브 쓰고 리셋 ──
local SRM = os.getenv("GC_SRM")
local srmdone = false
local F0 = 6
emu.addEventCallback(function()
  if SRM and not srmdone and L.f >= 5 then
    srmdone = true
    local fh = io.open(SRM, "rb"); local data = fh:read("a"); fh:close()
    for i = 1, #data do emu.write(i - 1, string.byte(data, i), emu.memType.snesSaveRam) end
    emu.reset(); L.log("SRM written, reset f=" .. L.f)
  end
end, emu.eventType.endFrame)

-- ── 입력 대본: 부팅(제목→이어하기→슬롯) 뒤 무작위 창 열고닫기 ──
local sched = {}
local t = F0
local function press(k, d, wait) sched[#sched + 1] = { t, k, d }; t = t + d + wait end
t = t + 200
press("start", 8, 200); press("a", 8, 500)
if SLOT == 2 then press("down", 6, 60) end
press("a", 8, 250)
if SLOT == 2 then press("down", 6, 60) end
press("a", 8, 700); press("a", 8, 700); press("a", 8, 800); press("a", 8, 800)
local FIELD = t
local rs = SEED
local function rnd(n) rs = (rs * 1103515245 + 12345) % 2147483648; return (rs >> 8) % n end
if os.getenv("GC_SCRIPT") == "2" then -- 무작위 걷기 + 가끔 필드 메뉴(전투·장면 전환 뒤 어긋남을 본다 — 12-01)
  local dirs = { "up", "down", "left", "right" }
  while t < MAXF - 400 do
    press(dirs[1 + rnd(4)], 20 + rnd(60), 2)
    if rnd(8) == 0 then press("a", 6, 40) end
    if rnd(30) == 0 then
      press("b", 6, 40)
      for _ = 1, 3 + rnd(6) do press(({ "up", "down", "a", "b" })[1 + rnd(4)], 5, 12 + rnd(30)) end
      for _ = 1, 6 do press("b", 5, 25) end
    end
  end
elseif os.getenv("GC_SCRIPT") ~= "0" then
  local keys = { "up", "down", "left", "right", "a", "a", "b" }
  while t < MAXF - 400 do
    press("b", 6, 40) -- 필드 메뉴 열기
    for _ = 1, 4 + rnd(10) do press(keys[1 + rnd(#keys)], 5, 12 + rnd(40)) end
    for _ = 1, 6 do press("b", 5, 25) end -- 닫기
  end
end
emu.addEventCallback(function()
  local b = {}
  for _, s in ipairs(sched) do if L.f >= s[1] and L.f < s[1] + s[3] then b[s[2]] = true end end
  emu.setInput(b, 0)
end, emu.eventType.inputPolled)

-- ── 검사 ──
local function glyph_off(idx)
  if idx < 1024 then return C.G1 + idx * 32 end
  return C.G2 + (idx - 1024) * 32
end
local streak, flagged = {}, {}
local nbad_total, maxpend, fullq, nchk = 0, 0, 0, 0
local function pending_slots()
  local h, tl = L.rd(C.V_HEAD), L.rd(C.V_TAIL)
  local p, set = (h - tl) % C.QN, {}
  local i = tl
  while i ~= h do set[L.rd(C.Q_SLOT + i)] = true; i = (i + 1) % C.QN end
  return p, set
end
local function check()
  if C.V_CTX and L.rd(C.V_CTX) ~= 0 then return end -- 오프닝·엔딩 크롤(컨텍스트≠0)은 글리프가 다른 패턴 베이스에 올라가 인게임 주소로 재면 거짓 불일치다
  local p, pend = pending_slots()
  if p > maxpend then maxpend = p end
  if p >= C.QN - 1 then fullq = fullq + 1 end
  local n, bad = 0, 0
  for s = 0, C.NSLOT - 1 do
    local o = L.rd(C.OWNER_LO + s) | (L.rd(C.OWNER_HI + s) << 8)
    if o < C.NGLYPH then
      local code = prg(C.CODE + s)
      local va = (prg(C.VLO + s) | (prg(C.VHI + s) << 8)) * 2
      n = n + 1
      local diff = 0
      local g = glyph_off(o)
      for i = 0, 15 do
        if vr(va + i) ~= prg(g + i) then diff = diff + 1 end
        if vr(va + 0x100 + i) ~= prg(g + 16 + i) then diff = diff + 1 end
      end
      if diff > 0 and not pend[code] and not pend[s] then
        bad = bad + 1
        streak[s] = (streak[s] or 0) + 1
        if streak[s] >= 3 and not flagged[s] then
          flagged[s] = true; nbad_total = nbad_total + 1
          L.log(string.format("BAD f=%d slot=%d owner=%d diff=%d win=%02X vnext=%d pend=%d", L.f, s, o, diff, L.rd(0x0F4F), L.rd(C.V_NEXT), p))
          if nbad_total <= 6 then L.shot(L.OUT .. "/shots/bad_" .. L.f .. ".png") end
        end
      else
        streak[s] = 0
        if flagged[s] and diff == 0 then flagged[s] = nil; L.log(string.format("HEAL f=%d slot=%d", L.f, s)) end
      end
    end
  end
  nchk = nchk + 1
  if nchk % 40 == 1 then L.log(string.format("CHK f=%d n=%d bad=%d maxpend=%d full=%d win=%02X", L.f, n, bad, maxpend, fullq, L.rd(0x0F4F))) end
end
-- ── 화면 참조 검사(둘째 불변식, 11-30 밤 추가) ── 잔상의 본체는 「오너 표 ≠ VRAM」이 아니라 **화면 타일맵이 가리키는 슬롯의 주인이 그 칸을 쓴 뒤 바뀌는 것**이다.
--   BG1·BG2 타일맵(워드 0·$400)의 칸이 슬롯 타일(위 타일 t = ($VLO-$1000)/8)을 가리키는 동안 그 슬롯의 오너가 처음 본 값에서 **바뀌면**, 같은 타일 워드가 15프레임(타일맵이 새 글자로 덮일 틈)
--   넘게 그대로 남아 있는 경우만 STALE 로 센다.
local T2S = {}
for s = 0, C.NSLOT - 1 do
  local vw = prg(C.VLO + s) | (prg(C.VHI + s) << 8)
  local t = (vw - 0x1000) // 8
  if t >= 0 and t < 1024 then T2S[t] = s; T2S[t + 16] = s end
end
local seen, stale_flag, nstale = {}, {}, 0
local function screen_check()
  if C.V_CTX and L.rd(C.V_CTX) ~= 0 then return end
  for layer = 0, 1 do
    local base = layer * 0x800 -- 바이트 주소(워드 0·$400)
    for cell = 0, 1023 do
      local a = base + cell * 2
      local w = vr(a) | (vr(a + 1) << 8)
      local t = w & 0x3FF
      local s = T2S[t]
      local key = layer * 1024 + cell
      if s then
        local o = L.rd(C.OWNER_LO + s) | (L.rd(C.OWNER_HI + s) << 8)
        local rec = seen[key]
        if rec == nil or rec.w ~= w then
          seen[key] = { w = w, o = o, f = L.f, flagged = false }
        elseif rec.o ~= o and o ~= 0xFFFF and rec.o ~= 0xFFFF and not rec.flagged and L.f - rec.f > 15 then
          rec.flagged = true; nstale = nstale + 1
          local lv = (C.LIVE and (L.rd(C.LIVE + (s >> 3)) & (1 << (s & 7))) ~= 0) and 1 or 0
          L.log(string.format("STALE f=%d layer=%d cell=%d slot=%d owner_was=%d owner_now=%d win=%02X vnext=%d live=%d age=%d", L.f, layer, cell, s, rec.o, o, L.rd(0x0F4F), L.rd(C.V_NEXT), lv, L.f - rec.f))
          if nstale <= 6 then L.shot(L.OUT .. "/shots/stale_" .. L.f .. ".png") end
        end
      else
        seen[key] = nil
      end
    end
  end
end
-- 진단(GC_WTRACE=1): LIVE 비트가 켜진 슬롯의 오너가 **바뀌는 순간**의 PC·모드·프레임을 남긴다 — 화면 기준 보호를 누가 어기나
if os.getenv("GC_WTRACE") == "1" and C.LIVE then
  local nlog = 0
  emu.addMemoryCallback(function(a, v)
    local s = (a & 0xFFFF) - C.OWNER_LO
    if s < 0 or s >= C.NSLOT then return end
    if (L.rd(C.LIVE + (s >> 3)) & (1 << (s & 7))) ~= 0 and nlog < 60 then
      nlog = nlog + 1
      local st = emu.getState()
      local pc, np = 0, 0
      for i = 0, 18 do local b = L.rd(C.LIVE + i); while b > 0 do pc = pc + (b & 1); b = b >> 1 end end
      for i = 0, C.NSLOT - 1 do if L.rd(C.OWNER_LO + 2 * C.NSLOT + i) ~= 0 then np = np + 1 end end
      L.log(string.format("OWNW f=%d slot=%d val=%02X pc=%02X:%04X lm=%d win=%02X livecnt=%d pinned=%d", L.f, s, v, (st["cpu.k"] or 0), (st["cpu.pc"] or 0), L.rd(C.V_LM or 0), L.rd(0x0F4F), pc, np))
    end
  end, emu.callbackType.write, 0x7E0000 + C.OWNER_LO, 0x7E0000 + C.OWNER_LO + C.NSLOT - 1)
end
-- 양성 대조(GC_CTL=프레임): 그 프레임에 화면이 가리키는 첫 슬롯의 오너를 다른 값으로 바꾼다 → STALE 이 떠야 한다(검출기가 살아 있다는 증거).
local SHOTWIN, nshotw = nil, 0 -- GC_SHOTWIN="03,0C,12": 그 창 id 가 열려 있을 때 450프레임마다 캡처(전/후 시트용)
if os.getenv("GC_SHOTWIN") then SHOTWIN = {} for h in string.gmatch(os.getenv("GC_SHOTWIN"), "%x+") do SHOTWIN[tonumber(h, 16)] = true end end
local CTL, ctl_done = tonumber(os.getenv("GC_CTL") or ""), false
emu.addEventCallback(function()
  if CTL and not ctl_done and L.f >= CTL then
    for key, rec in pairs(seen) do
      local t = rec.w & 0x3FF
      local s = T2S[t]
      if s and rec.o ~= 0xFFFF then
        ctl_done = true
        L.wr(C.OWNER_LO + s, (rec.o + 1) & 255); L.wr(C.OWNER_HI + s, ((rec.o + 1) >> 8) & 255)
        L.log(string.format("CTL f=%d poked slot=%d owner %d -> %d", L.f, s, rec.o, rec.o + 1)); break
      end
    end
  end
  if SHOTWIN and L.f > FIELD and L.f % 450 == 0 and nshotw < 40 and SHOTWIN[L.rd(0x0F4F)] then
    nshotw = nshotw + 1; L.shot(string.format("%s/shots/win%02X_f%d.png", L.OUT, L.rd(0x0F4F), L.f))
  end
  if L.f > FIELD and L.f % 5 == 0 then check() end
  if L.f > FIELD and L.f % 10 == 0 then screen_check() end
  if L.f == MAXF then
    L.log(string.format("SUM f=%d bad_total=%d stale=%d maxpend=%d full=%d", L.f, nbad_total, nstale, maxpend, fullq))
    L.log("DONE"); emu.stop()
  end
end, emu.eventType.endFrame)
L.log("START field_at=" .. FIELD)
