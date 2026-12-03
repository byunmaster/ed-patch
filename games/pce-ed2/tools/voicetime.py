"""음성 자동 진행 창의 시간 맞춤(마스터 11-27 「원판 시각에 맞추되 글자가 출력되는 속도를 시각에 맞춰서 빠르게 조정」).

창(메시지 한 줄) 길이는 엔진이 정한다 — 글자는 프레임마다 `$2C07/16` 개(`10 3d` = 속도 d), 멈춤 `11 3a 3b` 는 대기. 실측(11-27, 마스터 슬롯 1 알현 장면 14창, 원판·한글 같은 입력):
  창 길이 ≈ 상수 + 글자 수 × 1.23 × 16/속도 + 7.0 × 멈춤 첫 인자 + 1.18 × 멈춤 둘째 인자(숫자일 때)   (오차 약 21프레임 — 그래서 아래 보정표로 닫는다)
한글은 글자 수가 원문과 달라 창마다 길거나 짧다(평균 22프레임, 최대 65). 같은 줄의 **원문과의 시간 차**를 모델로 재서
  ① 한글이 길면 속도 숫자(`10 33`의 3)를 올려 줄이고 ② 짧으면 끝 멈춤 `11 3a 3b` 를 더해 원문 창 길이에 맞춘다(느리게 늘려 맞추지 않는다).
대상 줄과 잔여 보정(프레임)은 `data/voice_timing.tsv`(열쇠 `rel:덩이:줄` + 탭 + 보정 프레임) — 시험 칸에서 같은 측정으로 재서 이 표로 닫는다.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import font
import jptext

TSV = Path(__file__).resolve().parents[1] / "data" / "voice_timing.tsv"
A_G, B1, B2 = 1.23, 7.0, 1.18
SPEEDS = (3, 4, 5, 6, 7, 8)  # 한글이 길 때 올려 가는 속도(3 = 원문 기준)
BASE = 3

_TABLE: dict[str, float] | None = None


def table() -> dict[str, float]:
    global _TABLE
    if _TABLE is None:
        _TABLE = {}
        if TSV.exists():
            for ln in TSV.read_text(encoding="utf-8").splitlines():
                if ln.strip() and not ln.startswith("#"):
                    k, _, v = ln.partition("\t")
                    _TABLE[k.strip()] = float(v) if v.strip() else 0.0
    return _TABLE


def _walk(line: bytes, jp: bool):
    """(종류, 값, 위치) — g 글자 · s 속도(숫자) · p 멈춤(첫, 둘째 숫자 또는 None)."""
    i = 0
    while i < len(line):
        b = line[i]
        if b == 0x10 and i + 1 < len(line):
            yield "s", line[i + 1] - 0x30, i
            i += 2
            continue
        if b == 0x11 and i + 2 < len(line):
            v = line[i + 2] - 0x30
            yield "p", (line[i + 1] - 0x30, v if 0 <= v <= 9 else 0), i
            i += 3
            continue
        if b < 0x20:
            i += 1 + jptext.ARGS.get(b, 0)
            continue
        if jp and (0x81 <= b <= 0x9F or 0xE0 <= b <= 0xFC):
            yield "g", 1, i
            i += 2
        elif (not jp) and font.LEAD0 <= b < font.LEAD0 + font.MAX_LEADS + 1 and i + 1 < len(line):
            yield "g", 1, i
            i += 2
        else:
            yield "g", 1, i
            i += 1


def duration(line: bytes, jp: bool, speed: int | None = None) -> float:
    """모델 시간(프레임, 상수 제외). `speed` = 기본 속도(3) 구간을 이 값으로 바꿔 잰다."""
    s, t = BASE, 0.0
    for k, v, _i in _walk(line, jp):
        if k == "s":
            s = v
        elif k == "g":
            sv = speed if (speed and s == BASE) else s
            if sv > 0:
                t += A_G * 16 / sv
        else:
            t += B1 * v[0] + B2 * v[1]
    return t


def fit(key: str, orig: bytes, new: bytes) -> bytes:
    """표에 있는 줄만 — 한글 줄(`new`)의 속도·끝 멈춤을 원문 줄(`orig`) 시간에 맞춘다."""
    tab = table()
    if key not in tab:
        return new
    target = duration(orig, True) + tab[key]  # 보정 프레임(+ 면 한글을 더 길게)
    chosen = BASE
    for sp in SPEEDS:
        chosen = sp
        if duration(new, False, sp) <= target + 3:
            break
    # 속도 숫자 교체(속도 3 구간만 — `10 30`(즉시)·다른 값은 그대로)
    buf = bytearray(new)
    for k, v, i in list(_walk(new, False)):
        if k == "s" and v == BASE:
            buf[i + 1] = 0x30 + chosen
    new = bytes(buf)
    pad = target - duration(new, False)
    if pad < 1.5:
        return new
    # 멈춤 개수 게이트(`check_pauses` — 원판 줄마다 `11` 개수 같음)를 지키려 새 멈춤을 더하지 않고 **줄의 마지막 멈춤 인자를 늘린다**(첫 인자 7프레임 · 둘째 1.18프레임 단위, 각 0~9)
    last = None
    for k, v, i in _walk(new, False):
        if k == "p":
            last = (i, v)
    if last is None:
        if not any(k == "p" for k, _v, _i in _walk(orig, True)):
            return new  # 원문에 멈춤이 없는 줄에 새 멈춤을 만들지 않는다(멈춤 개수 게이트 `check_pauses`)
        d1, d2 = min(((abs(pad - (B1 * a + B2 * b)), a, b) for a in range(10) for b in range(10)))[1:]
        return new + bytes([0x11, 0x30 + d1, 0x30 + d2])
    i, (a0, b0) = last
    want = B1 * a0 + B2 * b0 + pad
    d1, d2 = min(((abs(want - (B1 * a + B2 * b)), a, b) for a in range(10) for b in range(10)))[1:]
    buf = bytearray(new)
    buf[i + 1], buf[i + 2] = 0x30 + d1, 0x30 + d2
    return bytes(buf)


__all__ = ["fit", "duration", "table"]
