"""ED4 인게임 폰트 — 글리프 읽기·쓰기. 구조는 공용(`shared.ps1.glyph`), 여기엔 **ED4 레이아웃**과 한글 글리프 뽑기만 둔다.

`SLPS_015.40` 의 `0x800164F0` 이 코드를 읽어 `글리프 = 0x80070BD4 + 코드 × 18` 로 그린다(디스어셈블 확정).
🔴 **저장 규약(ED4)**: 열 짝 교환 **없음** · 글자 몸통 **1~11행**(ED3 은 교환 있음·0~10행 — ED3 규약으로 ED4 를 읽으면 글자가 그럭저럭 보이는 채로 틀린다).
🔴 **폰트의 끝도 코드에 적혀 있다** — 렌더러 전개표(`0x800793F4`)가 배열 바로 뒤라 `(표 − 베이스) // 18 = 1936` 이 칸 수다.
   그 뒤는 전개표·문자열·아이콘 픽셀 같은 **살아 있는 자료**다 — 거기에 한글을 구우면 대사창 전체가 색색 잡음이 된다.
"""

from shared import fonts
from shared.ps1 import glyph

LAYOUT = glyph.ED4
GLYPH_BYTES = glyph.GLYPH_BYTES
ROWS = CELL = glyph.ROWS
HANGUL_W = 11  # Galmuri11 의 폭
TOP = LAYOUT.top


def font_off():
    """폰트 배열의 **파일** 오프셋."""
    return LAYOUT.off()


def font_slots():
    """폰트 칸 수(= 마지막 글리프 색인 + 1)."""
    return LAYOUT.slots()


def read_glyph(exe, code):
    """(12,12) 0/1 — 화면에 나오는 그대로."""
    return glyph.read_glyph(exe, code, LAYOUT)


def write_glyph(buf, code, bits):
    """bytearray 안의 글리프 하나를 덮어쓴다(저장 규약으로 되돌려서). 폰트 밖 칸이면 실패."""
    glyph.write_glyph(buf, code, bits, LAYOUT)


def u_orig_style():
    """원판 활자 꼴 「Ｕ」 — 세로 획 3·8열 1~8행 + 아래 획 9행 4~7열(12×12 0/1)."""
    import numpy as np

    g = np.zeros((ROWS, ROWS), dtype=np.uint8)
    g[1:9, 3] = 1
    g[1:9, 8] = 1
    g[9, 4:8] = 1
    return g


_VALUE_ROWS = {  # 디버그 ＯＮ/ＯＦＦ 값 글자 — 원판 Ｏ(0x31)·Ｆ(0x28)·Ｎ(0x30) 활자를 **오른쪽으로 3칸** 민 꼴(원판 글자는 칸 오른쪽에 3열 빈 여백이 있어 값 끝이 커서 상자에서 떠 보였다, 마스터 11-28)
    "ｏ": (
        "....###.....",
        "...#...#....",
        "..#.....#...",
        "..#.....#...",
        "..#.....#...",
        "..#.....#...",
        "..#.....#...",
        "...#...#....",
        "....###.....",
    ),
    "ｆ": (
        "...######...",
        "...#........",
        "...#........",
        "...#........",
        "...#####....",
        "...#........",
        "...#........",
        "...#........",
        "...#........",
    ),
    "ｎ": (
        "..#....#....",
        "..##...#....",
        "..##...#....",
        "..#.#..#....",
        "..#..#.#....",
        "..#..#.#....",
        "..#...##....",
        "..#...##....",
        "..#....#....",
    ),
}
VALUE_SHIFT = 3


def value_glyph(ch):
    """원판 활자를 VALUE_SHIFT 열 오른쪽으로 민 12×12(0/1) — 원판 글리프 비트는 `read_glyph` 로 읽어 대조한 값(세로 1~9행)."""
    import numpy as np

    g = np.zeros((ROWS, ROWS), dtype=np.uint8)
    top = 1
    for r, line in enumerate(_VALUE_ROWS[ch]):
        for c, v in enumerate(line):
            if v == "#":
                g[top + r, c + VALUE_SHIFT] = 1
    return g


def hangul_glyph(ch, dy=fonts.GALMURI11_DY):
    """한글 한 글자 → (12,12) 0/1. Galmuri11 BDF 에서 무손실로 뽑는다(TTF 렌더는 머신마다 달라 비결정적)."""
    if (
        ch == "Ｕ"
    ):  # 디버그 「ＵＰ」 전용 추가 글리프 — 원판 Ｐ(코드 0x32, 3~8열·1~9행·획 1px)와 같은 꼴로 그린다(마스터 11-28 확정 도안, ps1-ed3 와 같은 비트)
        return u_orig_style()
    if ch in _VALUE_ROWS:
        return value_glyph(ch)
    if (
        ch == "…"
    ):  # Galmuri 의 `…` 는 점이 가운데 행이다(일본식) — 한국식 바닥 행으로 다시 만든다(공통 번역 규칙 「…」, 마스터 10-08·10-25)
        return ellipsis_glyph(dy)
    return fonts.galmuri("Galmuri11").bits(ch, dy=dy, rows=ROWS, width=HANGUL_W)


ELLIPSIS_DOT_STEP = 4  # 점 사이 간격(px)

# 🔴 **한 글자를 두 칸에 반씩 나눈 전용 글리프**(마스터 판정 2026-09-27 · ps1-ed3 의 필드 메뉴 「시 스 템」, ED4 10-25 「시스템을 ED3 처럼 둘로 나눠 그려서」).
#    메뉴는 코드당 12px 고정이고 공백도 12px 라 「시 스 템」(5코드·60px)이 4칸 창을 넘는다 — 가운데 글자를 반 칸(6px) 밀어 두 칸에 걸쳐 굽는다:
#    [시][스◐][◑스][템] = 4코드·48px. ⚠ 도트는 새로 안 그린다 — 그 글자의 Galmuri11 글리프를 그대로 잘라 옮긴다.
#    사용 영역 문자라 문안·배정·굽기가 한글과 같은 길을 탄다(`hangul.bake` 가 먼저 본다).
SPLIT = {"\ue010": ("스", "L"), "\ue011": ("스", "R")}
SPLIT_SHIFT = CELL // 2  # 반 칸


def split_glyph(ch):
    """나눈 글리프의 한쪽 → (12,12) 0/1. 원 글자를 24px 띠의 6px 자리에 놓고 왼쪽(L)·오른쪽(R) 12px 를 잘라 낸다."""
    import numpy as np

    base, side = SPLIT[ch]
    g = np.asarray(hangul_glyph(base), dtype=np.uint8)
    strip = np.zeros((ROWS, 2 * CELL), dtype=np.uint8)
    strip[:, SPLIT_SHIFT : SPLIT_SHIFT + g.shape[1]] = g
    return strip[:, :CELL] if side == "L" else strip[:, CELL:]


def ellipsis_glyph(dy=fonts.GALMURI11_DY):
    """「…」 — 우리 마침표(`half_glyph(".")` — 2px 점, 바닥 행)를 4px 간격으로 셋 찍은 전각 칸 글리프."""
    import numpy as np

    g = np.asarray(
        half_glyph("."), dtype=np.uint8
    )  # 마침표와 같은 모양·크기의 점(마스터 11-15 「…의 점을 마침표와 같게」, 번역 규칙 1-3)
    out = np.zeros_like(g)
    for k in range(3):
        sh = k * ELLIPSIS_DOT_STEP
        out[:, sh:] |= g[:, : g.shape[1] - sh]
    return out


HALF_W = 6  # 반각 칸 폭(px) — 훅(`halfwidth.py`)이 잉크가 왼쪽 6px 안에 든다고 가정한다


# 「」·『』 반각(마스터 도안 B·B2판 10-26, 다시 그리지 않는다) — 12×12 한 판에 여는 쪽(0~5열)·닫는 쪽(6~11열). 대사의 「」『』 는 인코딩 때 이 사설 글자로 바뀐다.
KAGI_HALF = {
    "\ue020": (0, 0),
    "\ue021": (0, 6),
    "\ue022": (1, 0),
    "\ue023": (1, 6),
}  # 글자 → (도안 번호, 시작 열)
KAGI_ROWS = (
    (
        "####........",
        "#...........",
        "#...........",
        "#...........",
        "#........#..",
        "#........#..",
        "#........#..",
        ".........#..",
        ".........#..",
        ".........#..",
        "......####..",
        "............",
    ),
    (  # 『』 반각(마스터 도안 B2판 v2 10-27 — 가로 5칸)
        "#####.......",
        "#...#.......",
        "#.###.......",
        "#.#.........",
        "#.#.....###.",
        "#.#.....#.#.",
        "###.....#.#.",
        "........#.#.",
        "......###.#.",
        "......#...#.",
        "......#####.",
        "............",
    ),
)


def kagi_glyph(ch):
    """「」 반각 → (12,12) 0/1. 도안의 해당 6열을 왼쪽 6px 에 둔다."""
    import numpy as np

    k, x0 = KAGI_HALF[ch]
    out = np.zeros((ROWS, CELL), dtype=np.uint8)
    for y, row in enumerate(KAGI_ROWS[k]):
        for x in range(HALF_W):
            out[y, x] = row[x0 + x] == "#"
    return out


# 반각 부호 — 원판 전각 글리프의 잉크를 그대로 쓰고 좌우 빈 칸만 덜어 6px 칸에 둔다(마스터 11-13 「원본 부호 모양 살리기」·11-14 확정).
# ( 원판 코드: ! 7 · ? 6 · ( 12 · ) 13 · : 5 · " 11 ). 정렬 `auto` = 잉크 쪽 여백을 따라가고, `left` = 왼쪽 맞춤.
HALF_FROM_ORIG = {
    "!": (7, "auto"),
    "?": (6, "auto"),
    "(": (12, "auto"),
    ")": (13, "auto"),
    ":": (5, "auto"),
    '"': (11, "left"),
}

# 원판에 없거나 한국식으로 다시 그린 것(1px 획, 몸통 1~9행). `.` = 원판 「?」「!」 의 점과 같은 꼴(2×1px · 9행 — 마스터 11-16 「원판의 ? ! 에 맞춰서 마침표를 그리는게 맞다」, 원판 코드 6·7 실측),
# `,` = 같은 점 머리 + 왼쪽 아래 꼬리(꼬리 그대로), `…`(ellipsis_glyph)는 이 `.` 를 석 점 복사,
# `-` = 원판 － 를 5px 로(6px 칸에 7px 이 안 든다), `' ; + / *` 는 원판 결로 새로 그린 도안.
HALF_HAND = {
    ".": ["", "", "", "", "", "", "", "", "", ".##"],
    ",": ["", "", "", "", "", "", "", "", "", ".##", ".#"],
    "'": ["..##", "...#", "..#."],
    "-": ["", "", "", "", "", "#####"],
    ";": ["", "", "..##", "", "", "", "", ".##", ".#", "#"],
    "+": ["", "", "", "..#", "..#", "#####", "..#", "..#"],
    "/": ["", ".....#", ".....#", "....#.", "...#..", "..#...", ".#....", "#.....", "#....."],
    "*": ["", "", "..#", "#.#.#", ".###.", "#.#.#", "..#"],
}

_ORIG_EXE = []


def _orig_glyph(code):
    if not _ORIG_EXE:
        import common  # 「원본이 어땠는가」는 originals 에서 읽는다(제자리 갱신본을 다시 읽으면 비멱등)

        _ORIG_EXE.append(bytes(common.read_file(common.EXE_PATH)))
    return read_glyph(_ORIG_EXE[0], code)


def _trim_place(g, mode):
    """잉크의 좌우 빈 칸을 덜어 6px 칸 안에 놓는다."""
    import numpy as np

    xs = np.where(g.any(axis=0))[0]
    lo, hi = int(xs.min()), int(xs.max())
    w = hi - lo + 1
    if w > HALF_W:
        raise ValueError(f"반각 칸(6px)보다 넓다: {w}px")
    lm, rm = lo, CELL - 1 - hi
    if w == HALF_W:
        nl = 0
    elif mode == "left":
        nl = min(lm, HALF_W - w)
    elif lm < rm - 1:
        nl = min(lm, HALF_W - w)
    elif rm < lm - 1:
        nl = max(0, HALF_W - w - rm)
    else:
        nl = (HALF_W - w) // 2
    out = np.zeros((ROWS, CELL), dtype=np.uint8)
    out[:, nl : nl + w] = g[:, lo : hi + 1]
    return out


def half_glyph(ch):
    """반각 한 글자 → (12,12) 0/1, 잉크는 왼쪽 6px 안. 부호는 원판 잉크/손 도안, 그 밖(숫자·영문)은 Galmuri11 **Condensed**(잉크 ≤5px — 보통 Galmuri11 의 숫자는 7px 라 6px 칸에 안 든다)."""
    import numpy as np

    if ch in KAGI_HALF:
        return kagi_glyph(ch)
    if ch in HALF_FROM_ORIG:
        code, mode = HALF_FROM_ORIG[ch]
        return _trim_place(np.asarray(_orig_glyph(code), dtype=np.uint8), mode)
    if ch in HALF_HAND:
        out = np.zeros((ROWS, CELL), dtype=np.uint8)
        for y, row in enumerate(HALF_HAND[ch]):
            for x, c in enumerate(row):
                if c == "#":
                    out[y, x] = 1
        return out
    bits = fonts.galmuri("Galmuri11-Condensed").bits(
        ch, dy=fonts.GALMURI11_DY, rows=ROWS, width=HALF_W
    )
    out = np.zeros((ROWS, CELL), dtype=bits.dtype)
    out[:, :HALF_W] = bits
    return out
