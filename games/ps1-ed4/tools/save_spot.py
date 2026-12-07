"""세이브·스테이트에서 주인공이 서 있는 곳(맵·x,y,z·방향)을 읽어 한 줄씩 낸다 — 마스터가 보낸 워프 지점 입력 도구.

  python3 games/ps1-ed4/tools/save_spot.py card <파일.mcr> [페이지[:칸] …]   # 메모리카드: 불러오기 목록의 페이지(0~14)·칸(0 위 · 1 아래, 기본 0)으로 에뮬을 띄워 RAM 에서 읽는다(제품 롬 필요). 페이지 하나에 기록 둘(블록 하나에 둘)
  python3 games/ps1-ed4/tools/save_spot.py state <파일.mednafen> …     # mednafen 스테이트(gz): 풀어서 2MB 주 RAM 을 찾아 읽는다(에뮬 불필요)

출력(탭): 파일 · 슬롯 · 맵 · x · y · z · 방향(0 위 · 1 오른쪽 · 2 아래 · 3 왼쪽) — 워프 표(`qa_warp_places.json`)·서는 자리(`qa_spots.json`)에 옮길 값.
메모리카드 세이브에는 위치가 평문으로 없어(맵 이름과 문 인자만) 에뮬로 로드해서 읽는다.
"""

import gzip
import os
import re
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = 0x801EFCA0  # 맵 이름(ASCII 7자)
HERO = 0x800924E0  # 주인공 개체(+6 x · +8 y · +0xA z · +0x32 방향)
DIRS = ["위", "오른쪽", "아래", "왼쪽"]


def from_ram(ram_at):
    nm = bytes(ram_at(NAME, 7)).decode("ascii", "replace")
    x, y, z = struct.unpack("<3h", ram_at(HERO + 6, 6))
    d = struct.unpack("<H", ram_at(HERO + 0x32, 2))[0]
    return nm, x, y, z, d


def row(src, slot, v):
    nm, x, y, z, d = v
    dn = DIRS[d] if 0 <= d < 4 else f"?{d}"
    print(f"{os.path.basename(src)}\t{slot}\t{nm}\t{x}\t{y}\t{z}\t{d}({dn})")


def boot(e_mod, cue, tmp, page, entry):
    """`replay.boot` 와 같은 길 — 페이지(목록 아래로 `page` 번) 고른 뒤 칸이 1 이면 아래로 한 번 더 눌러 둘째 기록을 고른다."""
    H = e_mod.H
    e = H.Emu(cue, card=tmp)
    for _ in range(14):
        e.press("circle", 8, 82)
    e.run(300)
    e.press("down", 8, 30)
    e.press("circle", 8, 60)
    for k in range(2, 14):
        e.run(60)
        if k == 3:
            e.press("circle", 8, 30)
        if k == 5:
            for _ in range(page):
                e.press("down", 8, 20)
            e.press("circle", 8, 30)
        if k == 6 and entry:
            e.press("down", 8, 30)
        if k in (7, 9):
            e.press("circle", 8, 30)
    for _ in range(3):
        e.press("circle", 8, 30)
        e.run(200)
    return e


def card(path, slots):
    root = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
    sys.path.insert(0, HERE)
    import dialog_harness  # noqa: F401
    import replay as R

    cue = os.path.join(
        root, "games", "ps1-ed4", "work", "build", "ps1-ed4", "Eiyuu Densetsu IV (KR).cue"
    )
    for s in slots:
        page, _, ent = str(s).partition(":")
        page, ent = int(page), int(ent or 0)
        tmp = f"/tmp/save_spot_{os.getpid()}_{page}_{ent}.mcr"
        shutil.copy(path, tmp)
        try:
            e = boot(R, cue, tmp, page, ent)
            e.run(60)
            row(path, f"{page}:{ent}", from_ram(e.peek))
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)


def state(path):
    with gzip.open(path, "rb") as f:
        raw = f.read()
    best = None
    for m in re.finditer(rb"[A-G][RTSG]\d{5}\x00", raw):
        base = m.start() - (NAME - 0x80000000)
        if base < 0 or base + 0x200000 > len(raw):
            continue
        h = base + (HERO - 0x80000000)
        x, y, z = struct.unpack("<3h", raw[h + 6 : h + 12])
        d = struct.unpack("<H", raw[h + 0x32 : h + 0x34])[0]
        if 0 <= x < 1024 and 0 <= y < 512 and 0 <= z < 64 and d < 4:
            best = base
            break
    if best is None:
        print(f"{os.path.basename(path)}\t-\t(주 RAM 못 찾음)")
        return
    row(
        path, "-", from_ram(lambda a, n: raw[best + (a - 0x80000000) : best + (a - 0x80000000) + n])
    )


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("card", "state"):
        sys.exit(__doc__)
    if sys.argv[1] == "card":
        card(sys.argv[2], sys.argv[3:] or ["0", "0:1"])
    else:
        for p in sys.argv[2:]:
            state(p)
