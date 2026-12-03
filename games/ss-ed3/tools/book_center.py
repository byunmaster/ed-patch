"""책 줄의 **화면 잉크 폭** 계산 — 가운데 정렬을 칸 수가 아니라 실제 잉크(출력 화소)로 맞춘다.

🔴 12-03(마스터 「중앙정렬 애프터도 제대로 안됐는데?」): 칸 수 기준으로 앞 여백을 정했더니 글리프의 좌우 여백(제각각)과 반각/전각 부호 폭 때문에
책08 제목쪽이 「+4 · 0 · −8」px 어긋났다(원판 세 줄 잉크 가운데 236.5·237.0·236.5). 한 글자는 화면에서 8px 전진(입력 12열 → 출력 8화소)이고, 글자 잉크는 그 8px 안에서 왼쪽 여백 l ~ 오른쪽 r 에 있다.
줄 잉크 구간 = [앞 여백칸×8 + 첫 글자 l , (끝칸)×8 + 끝 글자 r]. 원판 줄은 원판 글리프(`KANJI12.FON`)로, 우리 줄은 책 글리프(`build_font.book_cell`/손질본)로 같은 엔진 규칙(2·c0+c1, c1+2·c2)에 태워 잰다.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_font as BF
import font as F
import numpy as np

ADV = 8  # 한 글자(전각 칸) 화면 전진 px
PAGE_COLS = 12
PAGE_PX = 96  # 쪽 본문 폭(12자) — 원판 줄 칸은 제목 줄에서 이보다 좁다(실측 8~10자)
_cache = {}


def _out(cell):
    o = np.zeros((F.ROWS, 8), int)
    for r in range(F.ROWS):
        for g in range(4):
            c0, c1, c2 = (int(x) for x in cell[r, 3 * g : 3 * g + 3])
            o[r, 2 * g], o[r, 2 * g + 1] = 2 * c0 + c1, c1 + 2 * c2
    return o


def _span(cell):
    o = _out(cell)
    cols = [c for c in range(8) if (o[:, c] > 0).any()]
    return (cols[0], cols[-1]) if cols else None


def _jp_font():
    if "jp" not in _cache:
        _cache["jp"] = F.load(1)[0]
    return _cache["jp"]


def _jp_span(ch):
    i = F.jis_index(ch)
    if i is None:
        return None
    return _span(F.unpack(_jp_font(), i))


def _kr_span(ch):
    from hangul_map import load_book

    if "bdf" not in _cache:
        import fonts

        _cache["bdf"] = fonts.galmuri(BF.BOOK_FONT)
        _cache["tuned"] = BF.tuned_cells()
        _cache["book"] = load_book()
    if "가" <= ch <= "힣":
        return _span(BF.book_cell(_cache["bdf"], ch, _cache["tuned"]))
    if ch in HALF:  # 반각 따옴표 — 우리 글꼴의 전용 칸(칸 왼쪽 6열만 잉크)
        if "krfont" not in _cache:
            _cache["krfont"] = bytes(BF.build(1)[0])
        import patch_book_half as PH

        return _span(F.unpack(_cache["krfont"], PH.SLOTS[HALF.index(ch)]))
    return _jp_span(ch)  # 부호·숫자·공백 — 원판 전각 글리프 그대로(`FULLWIDTH` 로 전각이 된 글자)


HALF = "＇｢｣"  # 책 화면에서 4px 만 전진하는 글자(`patch_book_half` — 글리프는 칸 왼쪽 반만 잉크)


def adv(ch, side):
    return ADV // 2 if side == "kr" and ch in HALF else ADV


def width(text):
    """우리 줄의 화면 폭(전각 칸 단위, 반각 따옴표는 0.5)."""
    return sum(0.5 if ch in HALF else 1 for ch in text)


def ink_px(text, side):
    """줄 텍스트(앞 여백 포함, 전각) → `(왼 끝 px, 오른 끝 px)` — 잉크가 없으면 None. `side` = 'jp' | 'kr'."""
    span = _jp_span if side == "jp" else _kr_span
    lo = hi = None
    x = 0
    for ch in text:
        s = span(ch)
        if s is not None:
            a, b = x + s[0], x + s[1]
            lo = a if lo is None else min(lo, a)
            hi = b if hi is None else max(hi, b)
        x += adv(ch, side)
    return (lo, hi) if lo is not None else None
