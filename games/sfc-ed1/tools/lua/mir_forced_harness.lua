local function E(n) local v=os.getenv(n); if v=="" then return nil end return v end
-- 시나리오 재생 + OAM/VRAM/PPU 덤프. 환경: MR_OUT MR_SRM MR_SCRIPT("f:key:len;…") MR_SHOTS("f,…") MR_DUMPS("f,…") MR_MAXF
local OUT=E("MR_OUT"); local f=0
local LOG=io.open(OUT.."/log.txt","a"); local function log(s) LOG:write(s.."\n"); LOG:flush() end
local sched={}
for a,k,d in string.gmatch(E("MR_SCRIPT") or "","(%d+):(%w+):(%d+)") do sched[#sched+1]={tonumber(a),k,tonumber(d)} end
local function set(s) local r={} for v in (s or ""):gmatch("%d+") do r[tonumber(v)]=true end return r end
local SH,DM=set(E("MR_SHOTS")),set(E("MR_DUMPS"))
local MAXF=tonumber(E("MR_MAXF") or "6000")
local srmdone=false
emu.addEventCallback(function()
  if not srmdone and f>=5 then srmdone=true
    local fh=io.open(E("MR_SRM"),"rb"); local d=fh:read("a"); fh:close()
    for i=1,#d do emu.write(i-1,d:byte(i),emu.memType.snesSaveRam) end
    emu.reset(); log("srm "..#d)
  end
end, emu.eventType.endFrame)
emu.addEventCallback(function()
  local b={}
  for _,s in ipairs(sched) do if f>=s[1] and f<s[1]+s[3] then b[s[2]]=true end end
  emu.setInput(b,0)
end, emu.eventType.inputPolled)
local function dumpmem(mt,n,name) local t={} for i=0,n-1 do t[#t+1]=string.char(emu.read(i,mt,false)) end local h=io.open(OUT.."/"..name,"wb"); h:write(table.concat(t)); h:close() end
emu.addEventCallback(function()
  f=f+1
  if SH[f] then local h=io.open(OUT.."/s"..f..".png","wb"); h:write(emu.takeScreenshot()); h:close() end
  if DM[f] then
    dumpmem(emu.memType.snesSpriteRam,544,"oam"..f..".bin"); dumpmem(emu.memType.snesCgRam,512,"cgram"..f..".bin")
    dumpmem(emu.memType.snesVideoRam,65536,"vram"..f..".bin")
    dumpmem(emu.memType.snesWorkRam,0x2000,"wram"..f..".bin")
    local st=emu.getState(); local ks={}
    for k,v in pairs(st) do if k:find("ppu") and (k:find("layer") or k:find("Layer") or k:find("bgMode") or k:find("Chr") or k:find("tilemap") or k:find("Tilemap") or k:find("obj") or k:find("mainScreen") or k:find("subScreen") or k:find("window") or k:find("Window") or k:find("scroll")or k:find("colorMath")) then ks[#ks+1]=k.."="..tostring(v) end end
    table.sort(ks); log("PPU f="..f.." "..table.concat(ks," "))
  end
  if f>=MAXF then log("DONE"); emu.stop(0) end
end, emu.eventType.endFrame)


local WRG=E("MR_WRG")  -- "lo-hi" 16진 범위: 그 범위에 쓰인 주소 집합을 끝에 덤프(미사용 칸 찾기)
local WRSET={}
if WRG then
  local lo,hi=WRG:match("(%x+)-(%x+)"); lo=tonumber(lo,16); hi=tonumber(hi,16)
  emu.addMemoryCallback(function(addr,v) if f>1500 then WRSET[addr]=(WRSET[addr] or 0)+1 end end, emu.callbackType.write, lo, hi, emu.cpuType.snes, emu.memType.snesWorkRam)
  emu.addEventCallback(function()
    if f%300==0 or f>=MAXF-3 then
      local h=io.open(OUT.."/wrset.txt","w"); for a=lo,hi do h:write(string.format("%04X %d\n",a,WRSET[a] or 0)) end h:close()
    end
  end, emu.eventType.endFrame)
end

local RSF=tonumber(E("MR_RESETF") or "0")  -- 그 프레임에 에뮬 리셋(WRAM 은 남는다)
if RSF>0 then emu.addEventCallback(function() if f==RSF then emu.reset(); log("RESET f="..f) end end, emu.eventType.endFrame) end

-- MR_FSKIP="N:addr_go:addr_fin": 강제 건너뛰기 시험 — NMI 훅 `d_go` 에 들어올 때 프레임 번호가 N 의 배수가 아니면 PC 를 `d_fin` 으로 돌린다(마스터 에뮬에서 「V≥250 건너뛰기」가 자주 걸리는 상황 흉내)
local FS=E("MR_FSKIP")
if FS then
  local n,ga,fa=FS:match("(%d+):(%x+):(%x+)"); n=tonumber(n); ga=tonumber(ga,16); fa=tonumber(fa,16)
  local cnt=0
  emu.addMemoryCallback(function()
    if f<1500 then return end
    cnt=cnt+1
    if cnt%n~=0 then local st=emu.getState(); st["cpu.pc"]=fa&0xFFFF; emu.setState(st) end
  end, emu.callbackType.exec, ga, ga, emu.cpuType.snes)
end


local BG=E("MR_BGM")  -- 곡 재생 루틴 $00:A523 호출마다 A·$1915·호출 복귀 주소·맵 번호를 로그
if BG then
  emu.addMemoryCallback(function()
    local st=emu.getState(); local sp=st["cpu.sp"]
    local lo=emu.read(sp+1,emu.memType.snesMemory,false) ; local hi=emu.read(sp+2,emu.memType.snesMemory,false); local bk=emu.read(sp+3,emu.memType.snesMemory,false)
    log(string.format("BGM f=%d A=%02X cur=%02X map=%02X ret=%02X:%02X%02X",f,st["cpu.a"]&0xFF,emu.read(0x1915,emu.memType.snesWorkRam,false),emu.read(0x1231,emu.memType.snesWorkRam,false),bk,hi,lo))
  end, emu.callbackType.exec, 0xA523, 0xA523, emu.cpuType.snes)
end

if E("MR_BGM") then
  emu.addMemoryCallback(function(addr,v) local st=emu.getState(); log(string.format("W146A f=%d v=%02X PC=%02X:%04X map=%02X",f,v,st["cpu.k"] or 0,st["cpu.pc"] or 0,emu.read(0x1231,emu.memType.snesWorkRam,false))) end, emu.callbackType.write, 0x146A, 0x146A, emu.cpuType.snes, emu.memType.snesWorkRam)
end

local SL=E("MR_SLOW")  -- "ad,ad,...": 그 24비트 주소(jsl 로 불리는 루틴 머리)에 처음 들어올 때마다 엔진 프레임 기다리기 `$00:A63E`(A=1)를 먼저 끼운다 — 그리기 루틴 사이에 NMI 가 끼는 마스터 에뮬 상황을 강제
if SL then
  local inj={}
  for a in SL:gmatch("%x+") do
    local ad=tonumber(a,16)
    emu.addMemoryCallback(function()
      if f<1500 then return end
      if inj[ad] then inj[ad]=false return end
      inj[ad]=true
      local st=emu.getState(); local sp=st["cpu.sp"]
      local bk=(ad>>16)&0xFF; local r=(ad-1)&0xFFFF
      emu.write(sp,bk,emu.memType.snesMemory); emu.write(sp-1,(r>>8)&0xFF,emu.memType.snesMemory); emu.write(sp-2,r&0xFF,emu.memType.snesMemory)
      st["cpu.sp"]=sp-3; st["cpu.k"]=0; st["cpu.pc"]=0xA63E; st["cpu.a"]=(st["cpu.a"]&0xFF00)|1
      emu.setState(st)
    end, emu.callbackType.exec, ad, ad, emu.cpuType.snes)
  end
end
local CN=E("MR_CNT")  -- "주소,주소": 그 PC 를 실행한 횟수를 500프레임마다 로그
if CN then
  local cnts={}; local order={}
  for a in CN:gmatch("%x+") do local ad=tonumber(a,16); order[#order+1]=ad; cnts[ad]=0
    emu.addMemoryCallback(function() cnts[ad]=cnts[ad]+1 end, emu.callbackType.exec, ad, ad, emu.cpuType.snes) end
  emu.addEventCallback(function() if f%500==0 and f>0 then local t={} for _,ad in ipairs(order) do t[#t+1]=string.format("%06X=%d",ad,cnts[ad]); cnts[ad]=0 end log("CNT f="..f.." "..table.concat(t," ")) end end, emu.eventType.endFrame)
end
local WW=E("MR_WW")
if WW then
  for a in WW:gmatch("%x+") do
    local ad=tonumber(a,16)
    emu.addMemoryCallback(function(addr,v)
      local st=emu.getState()
      log(string.format("W f=%d %04X=%02X PC=%02X:%04X",f,addr,v,st["cpu.k"] or 0,st["cpu.pc"] or 0))
    end, emu.callbackType.write, ad, ad, emu.cpuType.snes, emu.memType.snesWorkRam)
  end
end
local XL=E("MR_XL")
if XL then
  for a in XL:gmatch("%x+") do
    local ad=tonumber(a,16)
    emu.addMemoryCallback(function()
      local q=emu.getState(); local sp=q["cpu.sp"]; local t={}
      for i=1,12 do t[#t+1]=string.format("%02X",emu.read(sp+i,emu.memType.snesMemory,false)) end
      log(string.format("X f=%d scan=%s id=%02X %06X A=%04X X=%04X Y=%04X sp=%04X stack %s",f,tostring(q["ppu.scanline"]),emu.read(0x0F4F,emu.memType.snesWorkRam,false),ad,q["cpu.a"] or 0,q["cpu.x"] or 0,q["cpu.y"] or 0,sp,table.concat(t," ")))
    end, emu.callbackType.exec, ad, ad, emu.cpuType.snes)
  end
end
local IW=E("MR_INIDISP")
if IW then
  local a0,a1=IW:match("(%d+),(%d+)")
  emu.addMemoryCallback(function(addr,v)
    if f<tonumber(a0) or f>tonumber(a1) then return end
    local st=emu.getState()
    log(string.format("INI f=%d v=%02X scan=%s cyc=%s PC=%02X:%04X",f,v,tostring(st["ppu.scanline"]),tostring(st["ppu.cycle"]),st["cpu.k"] or 0,st["cpu.pc"] or 0))
  end, emu.callbackType.write, 0x2100, 0x2100, emu.cpuType.snes)
end
local DMA=E("MR_DMA")
if DMA then
  local a0,a1=DMA:match("(%d+),(%d+)")
  emu.addMemoryCallback(function(addr,v)
    if f<tonumber(a0) or f>tonumber(a1) then return end
    local st=emu.getState()
    local function r(x) return emu.read(x,emu.memType.snesMemory,false) end
    for ch=0,7 do if (v>>ch)&1==1 then
      local b=0x4300+ch*16
      log(string.format("DMA f=%d scan=%s ch%d ctl=%02X dest=21%02X src=%02X:%02X%02X size=%02X%02X vram=%02X%02X PC=%02X:%04X",f,tostring(st["ppu.scanline"]),ch,r(b),r(b+1),r(b+4),r(b+3),r(b+2),r(b+6),r(b+5),r(0x2117) ,r(0x2116) ,st["cpu.k"] or 0,st["cpu.pc"] or 0))
    end end
  end, emu.callbackType.write, 0x420B, 0x420B, emu.cpuType.snes)
end
local VW=E("MR_VADDR")
if VW then
  local a0,a1=VW:match("(%d+),(%d+)")
  local cnt=0; local last=nil
  emu.addMemoryCallback(function(addr,v)
    if f<tonumber(a0) or f>tonumber(a1) then return end
    local st=emu.getState()
    log(string.format("VA f=%d scan=%s %04X=%02X PC=%02X:%04X",f,tostring(st["ppu.scanline"]),addr,v,st["cpu.k"] or 0,st["cpu.pc"] or 0))
  end, emu.callbackType.write, 0x2116, 0x2117, emu.cpuType.snes)
  local n=0
  emu.addMemoryCallback(function(addr,v)
    if f<tonumber(a0) or f>tonumber(a1) then return end
    n=n+1
  end, emu.callbackType.write, 0x2118, 0x2119, emu.cpuType.snes)
  emu.addEventCallback(function() if f>=tonumber(a0) and f<=tonumber(a1) then log("VWN f="..f.." writes="..n); n=0 end end, emu.eventType.endFrame)
end
local XP=E("MR_XPOKE")  -- "주소hex:wram=값,wram=값"
if XP then
  local ad,rest=XP:match("(%x+):(.+)")
  local a=tonumber(ad,16)
  emu.addMemoryCallback(function()
    for w,v in rest:gmatch("(%x+)=(%x+)") do emu.write(tonumber(w,16),tonumber(v,16),emu.memType.snesWorkRam,false) end
    log("XPOKE f="..f)
  end, emu.callbackType.exec, a, a, emu.cpuType.snes)
end
local PK={}; log("MRPK="..tostring(E("MR_POKES")))
for fr,rest in (E("MR_POKES") or ""):gmatch("(%d+):([^;]+)") do PK[#PK+1]={tonumber(fr),rest,false} end
emu.addEventCallback(function()
  for _,p in ipairs(PK) do
    if not p[3] and f>=p[1] then p[3]=true
      for w,v in p[2]:gmatch("(%x+)=(%x+)") do emu.write(tonumber(w,16),tonumber(v,16),emu.memType.snesWorkRam,false) end
      log("POKE f="..f.." "..p[2])
    end
  end
end, emu.eventType.endFrame)
-- MR_SCAN="x0,x1,xs,y0,y1,ys,start,period" : 필드 좌표 격자 훑기 — 매 period 프레임마다 목적지 기록 $19C9~ 을 (x,y) 로 채워 `$02:F7F8` 로 뛴 뒤 period-5 프레임에 화면 찍기
local SC=E("MR_SCAN")
if SC then
  local x0,x1,xs,y0,y1,ys,st0,per=SC:match("(%d+),(%d+),(%d+),(%d+),(%d+),(%d+),(%d+),(%d+)")
  x0,x1,xs,y0,y1,ys,st0,per=tonumber(x0),tonumber(x1),tonumber(xs),tonumber(y0),tonumber(y1),tonumber(ys),tonumber(st0),tonumber(per)
  local jobs={}
  for y=y0,y1,ys do for x=x0,x1,xs do jobs[#jobs+1]={x,y} end end
  local WM=emu.memType.snesWorkRam
  local function rd(a) return emu.read(a,WM,false) end
  local function wr(a,v) emu.write(a,v,WM) end
  local cur=0
  emu.addMemoryCallback(function()
    if f<st0 then return end
    local k=(f-st0)//per
    if (f-st0)%per~=0 and (f-st0)%per~=1 then return end
    if (f-st0)%per==1 then return end
    if k+1>#jobs or k+1<=cur then return end
    cur=k+1
    local x,y=jobs[cur][1],jobs[cur][2]
    wr(0x11FD,rd(0x11FD)|0x80); wr(0x11C9,rd(0x11C9)|0x02)
    local pairs_={{0x1467,0x19C9},{0x1468,0x19CA},{0x1231,0x19CB}}
    for _,p in ipairs(pairs_) do wr(p[2],rd(p[1])) end
    wr(0x19CC,x&255); wr(0x19CD,x>>8); wr(0x19CE,y&255); wr(0x19CF,y>>8)
    wr(0x19D0,rd(0x124A)&3)
    for i=0,3 do wr(0x19D1+i,rd(0x1232+i)) end
    wr(0x19D5,rd(0x146A)); wr(0x19D6,rd(0x1469))
    local s=emu.getState(); s["cpu.pc"]=0xF7F8; s["cpu.k"]=0x02; s["cpu.ps"]=(s["cpu.ps"] or 0)|0x30
    emu.setState(s)
    log(string.format("SCAN job=%d x=%d y=%d f=%d",cur,x,y,f))
  end, emu.callbackType.exec, 0x00A9E0, 0x00A9E0, emu.cpuType.snes)
  emu.addEventCallback(function()
    if f<st0 or cur==0 then return end
    if (f-st0)%per==per-6 and cur>=1 then
      local j=jobs[cur]
      local h=io.open(string.format("%s/g_%03d_%03d.png",OUT,j[1],j[2]),"wb"); h:write(emu.takeScreenshot()); h:close()
    end
  end, emu.eventType.endFrame)
end
