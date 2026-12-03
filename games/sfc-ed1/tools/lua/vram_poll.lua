-- VRAM 쓰기 지도 부품(12-01): 다른 검수 스크립트가 맨 위에서 `dofile(LUA_DIR.."/vram_poll.lua")(L)` 한 줄로 켠다(환경 VM_POLL=1 일 때만).
--   20프레임마다 VRAM 을 읽어 바뀐 256B 칸을 센다 → log.txt 에 600프레임마다 `MAP`·`PPU`, 끝(VM_MAXF)에 `FINAL all`.
return function(L)
  local VRAM = emu.memType.snesVideoRam
  local MAXF = tonumber(os.getenv("VM_MAXF") or "0")
  local touched, all, prev = {}, {}, {}
  for g = 0, 255 do touched[g] = 0; all[g] = 0 end
  local function poll()
    for g = 0, 255 do
      local base, ch = g * 256, false
      for i = 0, 255 do
        local v = emu.read(base + i, VRAM, false)
        if prev[base + i] ~= v then if prev[base + i] ~= nil then ch = true end; prev[base + i] = v end
      end
      if ch then touched[g] = touched[g] + 1; all[g] = all[g] + 1 end
    end
  end
  local refs = {} -- 16B 단위(타일 하나 = 2bpp 16B) 중 타일맵·스프라이트가 **가리킨** 것(찌꺼기와 쓰임을 가른다)
  local function sample_refs()
    local st = emu.getState()
    local function g(k) return st[k] end
    for bg = 0, 3 do
      local tm, chr = g("ppu.layers[" .. bg .. "].tilemapAddress"), g("ppu.layers[" .. bg .. "].chrAddress")
      if tm and chr then
        for i = 0, 1023 do
          local a = tm * 2 + i * 2
          if a < 0xFFFF then
            local w = emu.read(a, VRAM, false) | (emu.read(a + 1, VRAM, false) << 8)
            local t = (chr * 2 + (w & 0x3FF) * 16) & 0xFFFF
            refs[t >> 4] = true
          end
        end
      end
    end
    local ob = g("ppu.oamBaseAddress")
    if ob then
      for i = 0, 127 do
        local tl = emu.read(i * 4 + 2, emu.memType.snesSpriteRam, false)
        local at = emu.read(i * 4 + 3, emu.memType.snesSpriteRam, false)
        local nm = at & 1
        local t = (ob * 2 + tl * 32 + nm * 0x2000) & 0xFFFF
        refs[t >> 4] = true; refs[(t >> 4) + 1] = true
      end
    end
  end
  local SLOTB = {} -- 슬롯 글리프 타일의 VRAM 바이트 주소(VM_SLOTB, 쉼표) — 층마다 **자기** 글자 기준점으로 타일 번호를 환산한다
  for t in string.gmatch(os.getenv("VM_SLOTB") or "", "%d+") do SLOTB[tonumber(t)] = true end
  local bgref = { {}, {}, {}, {} } -- 층마다 가리킨 타일 번호(누적)
  local function bgstat()
    local st, o = emu.getState(), {}
    for bg = 0, 3 do
      local tm, chr = st["ppu.layers[" .. bg .. "].tilemapAddress"], st["ppu.layers[" .. bg .. "].chrAddress"]
      local inslot, other, seen = 0, 0, {}
      for i = 0, 1023 do
        local a = tm * 2 + i * 2
        local w = emu.read(a, VRAM, false) | (emu.read(a + 1, VRAM, false) << 8)
        local t = w & 0x3FF
        if t ~= 0 then
          local ad = (chr * 2 + t * 16) & 0xFFFF
          if SLOTB[ad] then inslot = inslot + 1 else other = other + 1 end
          seen[t] = true; bgref[bg + 1][t] = true
        end
      end
      local n = 0 for _ in pairs(seen) do n = n + 1 end
      o[#o + 1] = string.format("bg%d chr=%X tm=%X slotTiles=%d other=%d distinct=%d", bg + 1, chr * 2, tm * 2, inslot, other, n)
    end
    return table.concat(o, " | ")
  end
  local function bgrefs()
    local o = {}
    for bg = 1, 4 do
      local t = {} for k in pairs(bgref[bg]) do t[#t + 1] = k end table.sort(t)
      o[#o + 1] = "BGREF" .. bg .. " " .. table.concat(t, ",")
    end
    return o
  end
  local function refmap() local s = {} for u = 0, 4095 do s[#s + 1] = refs[u] and "x" or "." end return table.concat(s) end
  if os.getenv("VM_WWATCH") == "1" then -- WRAM `$7E:48FA~$51FF` 에 **쓰기가 한 번이라도 있었나**(훅 변수 구간 741B 뒤에 더 쓸 자리가 있나)
    local wrote = {}
    emu.addMemoryCallback(function(a) wrote[a & 0xFFFF] = true end, emu.callbackType.write, 0x7E48FA, 0x7E51FF)
    emu.addEventCallback(function()
      if L.f % 3000 == 0 and L.f > 0 then
        local run, s0, out = 0, nil, {}
        for a = 0x48FA, 0x51FF do
          if not wrote[a] then if not s0 then s0 = a end else if s0 then out[#out + 1] = string.format("%04X-%04X", s0, a - 1); s0 = nil end end
        end
        if s0 then out[#out + 1] = string.format("%04X-%04X", s0, 0x51FF) end
        L.log("WFREE f=" .. L.f .. " " .. table.concat(out, " "))
      end
    end, emu.eventType.endFrame)
  end
  local function bitmap(m) local s = {} for g = 0, 255 do s[#s + 1] = (m[g] > 0) and "x" or "." end return table.concat(s) end
  local function ppu()
    local o = {}
    for k, v in pairs(emu.getState()) do
      local kk = tostring(k)
      if kk:find("ppu%.bgMode") or kk:find("chrAddress") or kk:find("tilemapAddress") or kk:find("oamBaseAddress") or kk:find("largeTiles") or kk:find("objectSize") or kk:find("mainScreenLayers") then o[#o + 1] = kk .. "=" .. tostring(v) end
    end
    table.sort(o); return table.concat(o, " ")
  end
  -- VRAM DMA(채널 켜는 `$420B` 쓰기): 목적지 워드(`$2116/17` 마지막 쓴 값)·길이·원본 주소·방향을 기록한다. `$2118/19` 직접 쓰기는 갯수만.
  local vaddr, direct = 0, 0
  emu.addMemoryCallback(function(a, v) end, emu.callbackType.write, 0x2116, 0x2116)
  local lastlo, lasthi = 0, 0
  emu.addMemoryCallback(function(a, v) lastlo = v end, emu.callbackType.write, 0x2116, 0x2116)
  emu.addMemoryCallback(function(a, v) lasthi = v end, emu.callbackType.write, 0x2117, 0x2117)
  emu.addMemoryCallback(function(a, v) direct = direct + 1 end, emu.callbackType.write, 0x2118, 0x2119)
  local dmaseen = {}
  emu.addMemoryCallback(function(a, v)
    for ch = 0, 7 do
      if (v >> ch) & 1 == 1 then
        local base = 0x4300 + ch * 16
        local function r(x) return emu.read(x, emu.memType.snesMemory, false) end
        local bb = r(base + 1)
        if bb == 0x18 or bb == 0x19 then
          local sz = r(base + 5) | (r(base + 6) << 8); if sz == 0 then sz = 0x10000 end
          local src = (r(base + 4) << 16) | (r(base + 3) << 8) | r(base + 2)
          local key = string.format("w%04X len%04X src%06X", (lasthi << 8) | lastlo, sz, src)
          if not dmaseen[key] then dmaseen[key] = true; local st = emu.getState()
            L.log(string.format("DMA f=%d vramword=%04X len=%04X src=%06X mode=%02X pc=%02X:%04X", L.f, (lasthi << 8) | lastlo, sz, src, r(base), st["cpu.k"] or 0, st["cpu.pc"] or 0)) end
        end
      end
    end
  end, emu.callbackType.write, 0x420B, 0x420B)
  emu.addEventCallback(function()
    if L.f % 20 == 0 then poll() end
    if L.f % 120 == 0 then sample_refs() end
    if L.f > 0 and L.f % 300 == 0 then L.log(string.format("BGSTAT f=%d %s", L.f, bgstat())) end
    if L.f > 0 and L.f % 600 == 0 then
      L.log(string.format("PPU f=%d %s", L.f, ppu())); L.log(string.format("MAP f=%d win %s", L.f, bitmap(touched))); L.log(string.format("ALLMAP f=%d %s", L.f, bitmap(all))); L.log(string.format("REFS f=%d %s", L.f, refmap())); for _, l in ipairs(bgrefs()) do L.log(l) end
      for g = 0, 255 do touched[g] = 0 end
    end
    if MAXF > 0 and L.f >= MAXF then L.log("FINAL all " .. bitmap(all)); L.log("FINALPPU " .. ppu()) end
  end, emu.eventType.endFrame)
end
