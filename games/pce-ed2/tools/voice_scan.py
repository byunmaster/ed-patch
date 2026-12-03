"""장면 스크립트의 음성 명령 정적 검색(12-02) — 알현 BP 로 확정한 꼴을 패키지 원본 전수에서 찾는다.

음성 명령 = 스크립트 5바이트 `41 sLo sHi lLo lHi`(뱅크 0x6E `$71BC` 핸들러 — `$3A0C` IPL `AD_CPLAY` 래퍼, 재생율 14 = 16kHz 니블 = 8000B/s):
  시작 섹터 = 음성 영역 시작(rel 16384)+2+2+s, 길이 = l 섹터(최소 32) → 길이(초) = l×2048/8000. 알현(386) 실측: `41 e2 01 15 02` = 시작 482, 길이 533섹터(≈136초), 한 스트림.
창 = `35 0c a1 NN 35 12 31 85 TT` 묶음(NN = 덩이 안 줄 번호, TT = 창 사이 대기). 한 음성 명령 뒤 이 묶음이 이어지는 줄이 그 음성 구간의 창이다.

    python3 voice_scan.py [rel ...]
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

RELS = (258, 386, 514, 642, 770, 898, 1026, 1154, 1282, 1410, 1538, 1666, 1794, 1922, 2050, 2178, 2306, 2434, 2562, 2690)
WIN = re.compile(rb"\xa1(.)\x35\x12", re.S)
RATE_BPS = 8000  # 재생율 14 → 32000/(16-14)=16000 니블/초 = 8000 바이트/초


def scan(rel: int):
    d = common.track_data(rel, 128)
    ops = []
    for i in range(len(d) - 5):
        if d[i] != 0x41:
            continue
        s = d[i + 1] | d[i + 2] << 8
        ln = d[i + 3] | d[i + 4] << 8
        if not (0 < s < 0x4000 and 0x20 <= ln <= 0x400):
            continue
        if WIN.search(d, i + 5, i + 5 + 60):
            ops.append((i, s, ln))
    out = []
    for k, (i, s, ln) in enumerate(ops):
        end = ops[k + 1][0] if k + 1 < len(ops) else i + 1200
        wins = []
        last = i + 5
        for m in WIN.finditer(d, i + 5, min(end, i + 1500)):
            if m.start() - last > 70:  # 창 묶음이 끊기면 음성 구간 끝
                break
            wins.append(m.group(1)[0])
            last = m.end()
        out.append((i, s, ln, ln * 2048 / RATE_BPS, wins))
    return out


if __name__ == "__main__":
    rels = [int(x) for x in sys.argv[1:]] or RELS
    for rel in rels:
        for i, s, ln, sec, wins in scan(rel):
            print(f"{rel} @0x{i:05x} start={s} len={ln}sec={sec:.1f}s 창 {len(wins)}개 줄 {wins[:24]}")
