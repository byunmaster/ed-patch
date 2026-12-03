#!/usr/bin/env python3
"""SFC II 타이틀 「삭제」 목록 커서 비교(snes9x 코어): 같은 입력(짧은 탭·길게)을 제품·원판 JP 에 넣고 화면이 움직였는지(변화 해시)를 줄세운다.

    python3 s9x_cursor.py <core.so> <rom.sfc> [save.srm]  →  단계별 `STEP <이름> changed=0|1 hash=<앞 8자>` — 두 롬의 changed 열이 같으면 웹플레이어 입력 문제, 다르면 우리 결함.
"""
import ctypes as C
import hashlib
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


core, rom = sys.argv[1:3]
srm = sys.argv[3] if len(sys.argv) > 3 else None
lib = C.CDLL(core)
keep, held, frame = [], set(), {"h": b""}


def env(cmd, data):
    cmd &= 0xFFFF
    if cmd in (9, 31):
        p = C.c_char_p(b"/tmp"); keep.append(p)
        C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(p, C.c_void_p)
        return True
    return cmd == 10


def vid(data, w, h, pitch):
    if data:
        raw = C.string_at(data, pitch * h)
        frame["h"] = hashlib.sha1(raw).hexdigest()[:8]
        frame["raw"], frame["wh"], frame["pitch"] = raw, (w, h), pitch


cb = [_ENV(env), _VID(vid), _AUS(lambda *a: None), _AUD(lambda *a: a[1]), _POLL(lambda: None),
      _INP(lambda port, dev, idx, i: 1 if (port == 0 and dev == 1 and i < 12 and i in held) else 0)]
lib.retro_set_environment(cb[0]); lib.retro_init()
lib.retro_set_video_refresh(cb[1]); lib.retro_set_audio_sample(cb[2]); lib.retro_set_audio_sample_batch(cb[3])
lib.retro_set_input_poll(cb[4]); lib.retro_set_input_state(cb[5])
data = open(rom, "rb").read()
buf = C.create_string_buffer(data, len(data))
gi = _GI(rom.encode(), C.cast(buf, C.c_void_p), len(data), None)
assert lib.retro_load_game(C.byref(gi))
lib.retro_get_memory_data.restype = C.c_void_p
lib.retro_get_memory_size.restype = C.c_size_t
WRAMP = lib.retro_get_memory_data(2)
if srm:
    sv = open(srm, "rb").read(); sram = lib.retro_get_memory_data(0)
    C.memmove(sram, sv, min(len(sv), lib.retro_get_memory_size(0)))
    lib.retro_reset()


def run(n, keys=()):
    held.clear(); held.update(BTN[k] for k in keys)
    for _ in range(n):
        lib.retro_run()
    held.clear()


last = [None]


def step(name, n, keys=(), settle=30):
    run(n, keys); run(settle)
    h = frame["h"]
    print(f"STEP {name:28s} changed={int(h != last[0])} hash={h}")
    last[0] = h


def snap():
    return bytes((C.c_ubyte * 0x2000).from_address(WRAMP))


run(500)
run(8, ["start"]); run(250)
run(40, ["down"]); run(30); run(40, ["down"]); run(30)
run(6, ["a"]); run(200)  # 삭제 목록
a0 = snap(); run(10); a1 = snap(); run(10); a2 = snap()
noise = {i for i in range(len(a0)) if a0[i] != a1[i] or a1[i] != a2[i]}
before = snap()
run(30, ["down"]); run(40)
after = snap()
cand = [i for i in range(len(before)) if before[i] != after[i] and i not in noise and i < 0x1800]
print("CAND", [(hex(i), before[i], after[i]) for i in cand][:20])
pick = [i for i in cand if before[i] <= 3 and after[i] == before[i] + 1 and after[i] <= 3]
print("PICK", [hex(i) for i in pick])
def rowsig():
    """프레임을 2프레임 간격으로 24프레임 표본해 행(슬롯 줄)마다 밝기 변동이 큰 줄 = 깜빡이는 커서 줄."""
    w, h = frame["wh"]
    ys = [(134, 150), (150, 166), (166, 182)]
    import statistics
    series = [[] for _ in ys]
    for _ in range(12):
        run(2)
        raw, pitch = frame["raw"], frame["pitch"]
        for k, (y0, y1) in enumerate(ys):
            tot = 0
            for y in range(y0, y1, 2):
                row = raw[y * pitch: y * pitch + 2 * 128]
                tot += sum(row[0::2]) + sum(row[1::2])
            series[k].append(tot)
    sd = [statistics.pstdev(x) for x in series]
    return sd.index(max(sd)), [int(x) for x in sd]


Wm = (C.c_ubyte * 0x20000).from_address(WRAMP)
print("IFL", hex(Wm[0x1F817]), hex(Wm[0x1F819]), "1321=", Wm[0x1321], "1B07=", hex(Wm[0x1B07]))
print("ROW0", rowsig())
for L in (3, 4, 6, 8, 12, 16):
    rows = []
    for k in range(6):
        run(L, ["down" if k % 2 == 0 else "up"]); run(16)
        rows.append(rowsig()[0])
    print(f"TAP {L:2d}f cursor rows (down,up,down,up..): {rows}")
