#!/usr/bin/env python3
"""잔상 검사기의 snes9x(libretro) 판 — `ghost_check.lua`(Mesen2)와 **같은 불변식·같은 입력 대본**을 다른 코어 타이밍으로 돌린다.

    python3 ghost_check_s9x.py <core.so> <rom.sfc> <ghost_cfg.lua> <save.srm> <seed> <maxf> [slot=2]

슬롯마다 오너 표의 글리프 32B ↔ VRAM 의 그 슬롯 타일 둘을 비교하고 3번 연속 어긋난 슬롯만 센다(큐 대기 슬롯은 제외). 로그는 stdout.
웹플레이어(EmulatorJS, snes9x 계열)에서만 나던 깨짐의 1순위 후보 — 코어 타이밍 차 — 를 가르려는 것이다(마스터·관리자 11-30).
"""

import ctypes as C
import re
import sys

BTN = {"b": 0, "y": 1, "select": 2, "start": 3, "up": 4, "down": 5, "left": 6, "right": 7, "a": 8, "x": 9, "l": 10, "r": 11}
_ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
_VID = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
_AUD = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
_AUS = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
_POLL = C.CFUNCTYPE(None)
_INP = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class _GI(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]


def load_cfg(p):
    txt = open(p).read()
    return {k: int(v) for k, v in re.findall(r"(\w+) = (\d+)", txt)}


def main():
    core, rom, cfgp, srm, seed, maxf = sys.argv[1:7]
    slot = int(sys.argv[7]) if len(sys.argv) > 7 else 2
    seed, maxf = int(seed), int(maxf)
    cfg = load_cfg(cfgp)
    lib = C.CDLL(core)
    keep = []
    held = set()

    def env(cmd, data):
        cmd &= 0xFFFF
        if cmd in (9, 31):
            p = C.c_char_p(b"/tmp")
            keep.append(p)
            C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(p, C.c_void_p)
            return True
        if cmd == 10:
            return True
        return False

    cb = [_ENV(env), _VID(lambda *a: None), _AUS(lambda *a: None), _AUD(lambda *a: a[1]), _POLL(lambda: None),
          _INP(lambda port, dev, idx, i: 1 if (port == 0 and dev == 1 and i < 12 and i in held) else 0)]
    lib.retro_set_environment(cb[0])
    lib.retro_init()
    lib.retro_set_video_refresh(cb[1])
    lib.retro_set_audio_sample(cb[2])
    lib.retro_set_audio_sample_batch(cb[3])
    lib.retro_set_input_poll(cb[4])
    lib.retro_set_input_state(cb[5])
    data = open(rom, "rb").read()
    buf = C.create_string_buffer(data, len(data))
    gi = _GI(rom.encode(), C.cast(buf, C.c_void_p), len(data), None)
    assert lib.retro_load_game(C.byref(gi)), "load_game 실패"
    lib.retro_get_memory_data.restype = C.c_void_p
    lib.retro_get_memory_size.restype = C.c_size_t
    sram = lib.retro_get_memory_data(0)
    ssz = lib.retro_get_memory_size(0)
    wram = lib.retro_get_memory_data(2)
    vram = lib.retro_get_memory_data(3)
    sv = open(srm, "rb").read()
    C.memmove(sram, sv, min(len(sv), ssz))
    lib.retro_reset()
    W = (C.c_ubyte * 0x20000).from_address(wram)
    V = (C.c_ubyte * 0x10000).from_address(vram)
    R = data[512:] if len(data) % 1024 == 512 else data

    # 입력 대본(ghost_check.lua 와 같은 LCG·같은 순서)
    sched = []
    t = [6]

    def press(k, d, wait):
        sched.append((t[0], k, d))
        t[0] += d + wait

    t[0] += 200
    press("start", 8, 200); press("a", 8, 500)
    if slot == 2:
        press("down", 6, 60)
    press("a", 8, 250)
    if slot == 2:
        press("down", 6, 60)
    press("a", 8, 700); press("a", 8, 700); press("a", 8, 800); press("a", 8, 800)
    field = t[0]
    rs = [seed]

    def rnd(n):
        rs[0] = (rs[0] * 1103515245 + 12345) % 2147483648
        return (rs[0] >> 8) % n

    keys = ["up", "down", "left", "right", "a", "a", "b"]
    while t[0] < maxf - 400:
        press("b", 6, 40)
        for _ in range(4 + rnd(10)):
            press(keys[rnd(len(keys))], 5, 12 + rnd(40))
        for _ in range(6):
            press("b", 5, 25)

    def goff(i):
        return cfg["G1"] + i * 32 if i < 1024 else cfg["G2"] + (i - 1024) * 32

    streak, flagged = {}, set()
    nbad = maxpend = full = 0
    ptr = 0
    for f in range(1, maxf + 1):
        held.clear()
        while ptr < len(sched) and sched[ptr][0] + sched[ptr][2] <= f:
            ptr += 1
        for s in sched[ptr: ptr + 3]:
            if s[0] <= f < s[0] + s[2]:
                held.add(BTN[s[1]])
        lib.retro_run()
        if f > field and f % 5 == 0:
            h, tl = W[cfg["V_HEAD"]], W[cfg["V_TAIL"]]
            p = (h - tl) % cfg["QN"]
            pend = set()
            i = tl
            while i != h:
                pend.add(W[cfg["Q_SLOT"] + i]); i = (i + 1) % cfg["QN"]
            maxpend = max(maxpend, p)
            if p >= cfg["QN"] - 1:
                full += 1
            n = 0
            for s in range(cfg["NSLOT"]):
                o = W[cfg["OWNER_LO"] + s] | (W[cfg["OWNER_HI"] + s] << 8)
                if o >= cfg["NGLYPH"]:
                    continue
                code = R[cfg["CODE"] + s]
                va = (R[cfg["VLO"] + s] | (R[cfg["VHI"] + s] << 8)) * 2
                g = goff(o)
                n += 1
                diff = sum(V[va + i] != R[g + i] for i in range(16)) + sum(V[va + 0x100 + i] != R[g + 16 + i] for i in range(16))
                if diff and code not in pend and s not in pend:
                    streak[s] = streak.get(s, 0) + 1
                    if streak[s] >= 3 and s not in flagged:
                        flagged.add(s); nbad += 1
                        print(f"BAD f={f} slot={s} owner={o} diff={diff} win={W[0x0F4F]:02X} vnext={W[cfg['V_NEXT']]} pend={p}", flush=True)
                else:
                    streak[s] = 0
                    if s in flagged and not diff:
                        flagged.discard(s); print(f"HEAL f={f} slot={s}", flush=True)
            if (f // 5) % 400 == 1:
                print(f"CHK f={f} n={n} maxpend={maxpend} full={full} win={W[0x0F4F]:02X}", flush=True)
    print(f"SUM f={maxf} bad_total={nbad} maxpend={maxpend} full={full}")
    print("DONE")


main()
