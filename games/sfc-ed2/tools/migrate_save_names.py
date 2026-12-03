"""세이브(.srm)의 파티 이름 글자 코드를 현 빌드의 고정 색인(`textmap/pinned.json`)으로 다시 쓴다 — 고정 전 빌드에서 만든 세이브용.

세이브 슬롯 = SRAM `0x15 + 슬롯×0x50C`, 이름 네 칸은 슬롯 안 `+0x43B + 0x40×i`(글자 2바이트씩 · 8바이트로 채워 + `06`), 끝 1바이트 = −(앞 0x50B 바이트 합) 체크섬.
사용: python3 migrate_save_names.py <in.srm> <out.srm>   (이름은 아트라스·란도·플로라·신디 순 — `$C1:9257` 표와 같다)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kr  # noqa: E402

NAMES = ["아트라스", "란도", "플로라", "신디"]


def migrate(d: bytearray) -> int:
    pin = kr.load("pinned")["codes"]
    n = 0
    for s in range(3):
        a = 0x15 + s * 0x50C
        blk = d[a : a + 0x50B]
        if (-sum(blk)) & 255 != d[a + 0x50B]:
            continue  # 비어 있거나 깨진 슬롯은 안 건드린다
        for i, nm in enumerate(NAMES):
            o = a + 0x43B + 0x40 * i
            if d[o + 8] != 0x06:  # 이름 칸 = 8바이트(남는 자리는 `16` 채움) + `06`
                continue
            for j, ch in enumerate(nm):
                code = 0x8000 | pin[ch]
                d[o + 2 * j : o + 2 * j + 2] = code.to_bytes(2, "big")
            n += 1
        d[a + 0x50B] = (-sum(d[a : a + 0x50B])) & 255
    return n


if __name__ == "__main__":
    d = bytearray(Path(sys.argv[1]).read_bytes())
    print("이름 칸", migrate(d))
    Path(sys.argv[2]).write_bytes(d)
