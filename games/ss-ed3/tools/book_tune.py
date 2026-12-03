"""책 글리프 **손질본** 생성기 — `book_glyph_tune.json`(정본)을 만든다. 빌드는 JSON 만 읽는다(`build_font.book_cell`).

    python3 games/ss-ed3/tools/book_tune.py            # 만들어 쓴다 + 전/후 8배 시트(--sheet <경로>)

🔴 왜 손질하나(마스터 12-03 「뭉치는 글자 손질 응 다듬어줘」): 책 엔진이 3열 묶음 (c0,c1,c2)을 두 화소 (2·c0+c1, c1+2·c2) 로 더한다(`build_font` 머리말).
   그래서 ㅐ·ㅔ 처럼 세로획 둘이 이웃하면 **출력에서 진한 회색 두 화소가 붙어 한 덩이**가 되고(「때」), 가로획이 겹친 받침(ㅁ·ㄹ·ㅌ·ㅍ)은 검정 2×2 덩어리가 된다(「흘」「물」).
   손질은 **출력 화소(8열 × 12행, 값 0~3)** 로 그린다. 한 묶음의 두 화소가 낼 수 있는 쌍은 (0,0)(2,0)(0,2)(1,1)(3,1)(1,3)(2,2)(3,3) 여덟뿐이라 그 안에서만 그린다(`book_cell` 이 검사).
   · 손도안(`HAND`): 「때」「떼」 — ㄸ 둘을 세로획 사이 한 화소씩 띄우고, ㅐ·ㅔ 세로획 둘 사이에도 한 화소를 비웠다(ㅐ: 가로획이 둘을 잇는다).
   · 톤 다운(`tone`): 검정 2×2 덩어리가 4 개 이상인 글자(`BLOB_MIN`)만 — 글자 안 **둘째·넷째 검정 가로획**(맨 위·맨 아래 줄은 빼고)을 진한 회색으로 낮춘다. 낮춘 줄이 위 규칙 안에서 못 그려지면 그대로 둔다.
   값은 정본이다 — 글자를 더하거나 뺄 땐 이 파일을 고쳐 다시 만든다.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_font as BF
import common as C
import fonts
import numpy as np

TUNE_PATH = os.path.join(C.GAME_DIR, "book_glyph_tune.json")
REAL = {(0, 0), (2, 0), (0, 2), (1, 1), (3, 1), (1, 3), (2, 2), (3, 3)}
BLOB_MIN = 4

_TTAE = ["33330202"] + ["20200202"] * 3 + ["20201333"] + ["20200202"] * 3 + ["33330202"]
HAND = {
    "때": _TTAE,
    "떼": _TTAE[:4] + ["20202202"] + _TTAE[5:],  # ㅔ — 가로획 대신 첫 세로획 왼쪽에 짧은 꼬리
}


def out_of(cell):
    o = np.zeros((12, 8), int)
    for r in range(12):
        for g in range(4):
            c0, c1, c2 = (int(x) for x in cell[r, 3 * g : 3 * g + 3])
            o[r, 2 * g], o[r, 2 * g + 1] = 2 * c0 + c1, c1 + 2 * c2
    return o


def realizable(row):
    return all((int(row[2 * g]), int(row[2 * g + 1])) in REAL for g in range(4))


def blobs(o):
    return sum(1 for r in range(11) for c in range(7) if (o[r : r + 2, c : c + 2] == 3).all())


def tone(o):
    o = o.copy()
    ink = [r for r in range(12) if o[r].any()]
    top, bot = ink[0], ink[-1]
    bars = [r for r in ink if (o[r] == 3).sum() >= 4]
    for k, r in enumerate(bars):
        if k % 2 == 1 and r not in (top, bot):
            new = o[r].copy()
            new[new == 3] = 2
            if realizable(new):
                o[r] = new
    return o


def rows_of(o):
    return ["".join(str(int(v)) for v in row) for row in o]


def build():
    with open(os.path.join(C.GAME_DIR, "book_map.json"), encoding="utf-8") as f:
        chars = json.load(f)["chars"]
    bdf = fonts.galmuri(BF.BOOK_FONT)
    glyphs, kinds = {}, {}
    for ch in chars:
        if ch in HAND:
            glyphs[ch] = HAND[ch] + ["0" * 8] * (12 - len(HAND[ch]))
            kinds[ch] = "손도안"
            continue
        o = out_of(BF.auto_cell(bdf, ch))
        if blobs(o) >= BLOB_MIN:
            t = tone(o)
            if (t != o).any():
                glyphs[ch] = rows_of(t)
                kinds[ch] = "톤 다운"
    return glyphs, kinds


def main():
    glyphs, kinds = build()
    doc = {
        "_doc": "책 글리프 손질본(출력 화소 8열×12행, 값 0~3: 0 종이 · 1 787058 · 2 504830 · 3 000000). 🔴 정본 — `tools/book_tune.py` 가 만든다(머리말 참조). 빌드는 이 파일만 읽는다.",
        "kinds": kinds,
        "glyphs": glyphs,
    }
    with open(TUNE_PATH, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f"✅ 손질 {len(glyphs)}자 (손도안 {sum(1 for v in kinds.values() if v == '손도안')} · 톤 다운 {sum(1 for v in kinds.values() if v == '톤 다운')}) → {TUNE_PATH}")
    print("  ", "".join(glyphs))


if __name__ == "__main__":
    main()
