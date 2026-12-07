"""알선소 의뢰 게시판 행 수 게이트 — 116건의 요약·본문 줄이 상세 창 폭(16열 192px)을 넘어 글자 단위로 접히지 않는가.

넘으면 엔진이 줄을 두 행으로 접어 보상 줄을 덮거나 다음 쪽으로 밀어낸다(11-06 실측). 낱말을 줄여야만 드는 의뢰는 마스터 판정 전이라
`board_rows_baseline.json` 에 목록으로 둔다 — **목록에 없는 의뢰가 새로 넘치거나 목록 의뢰가 늘면 실패**(래칫), 판정으로 줄면 `--freeze`.
    python3 tools/check_board_rows.py [--freeze] [--list]
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board_text as B
import common

BASELINE = os.path.join(common.ROOT, "board_rows_baseline.json")


# 이름과 「씨」 를 한 줄에 못 두는 의뢰 — 4줄(줄당 16칸) 안에 낱말이 정확히 안 들어찬다(의뢰 41: 45자+공백 15 = 60칸, 줄 끝 맞춤이 불가). 문안을 줄이는 판정(마스터) 전까지의 예외.
SSI_EXC = {41}
# 목록 제목이 10칸을 넘는 의뢰 — 정본 이름 「마수 조련사의 지팡이」(11칸)를 줄이려면 이름 검사 예외(마스터 승인)가 필요하다(의뢰 124).
LIST_EXC = {124}
LIST_COLS = 10  # 목록 창(왼쪽) 제목 칸 수 — 12-03 실화면(의뢰 124 「마수 조련사의 지팡」 에서 잘림)
VERB_END = ("다", "요", "오", "까", ".", "!", "?")


def summary_form(board):
    """요약 줄(주황)은 명사형으로 끝나야 한다(마스터 11-06) — 동사·서술 종결(다·요·마침표…)이면 위반."""
    bad = []
    for q, a1, a2, _b in board.quests():
        t = board.texts(a1, a2)[0]
        if t.endswith(VERB_END):
            bad.append((q, t))
    return bad


def main():
    board = B.Board()
    form = summary_form(board)
    for q, t in form:
        print(f"  🔴 요약이 명사형이 아님 — 의뢰 {q}: 「{t}」")
    if form:
        return 1
    total = len(board.quests())
    # 분모 — 의뢰 표 원본의 의뢰 수와 검사기가 센 수가 같아야 한다(옛 `a1 <= 560` 이 117~124 를 통째로 빠뜨린 채 116/124 를 「전부」로 쟀다 — 12-03)
    if total != B.N_QUESTS:
        print(f"  🔴 검사기가 센 의뢰 {total} ≠ 원판 의뢰 표 {B.N_QUESTS} — 거르는 조건이 의뢰를 빠뜨린다")
        return 1
    dup = []  # 이웃 줄 끝·머리의 같은 어절 — 조각 이음에서 낱말이 두 번 찍힌 것(「앤디 / 앤디 씨를」 · 「급히 급히」)
    for q, a1, a2, _b in board.quests():
        t = board.final(q, a1, a2)
        for k in range(len(t) - 1):
            x, y = t[k].split(), t[k + 1].split()
            if x and y and x[-1] == y[0] and len(x[-1]) > 1:
                dup.append((q, t[k], t[k + 1]))
        for k, ln in enumerate(t):
            w = ln.split()
            if any(w[i] == w[i + 1] for i in range(len(w) - 1)):
                dup.append((q, ln, ""))
    for q, x, y in dup:
        print(f"  🔴 같은 낱말이 겹쳐 찍혔다 — 의뢰 {q}: 「{x}」 / 「{y}」")
    if dup:
        return 1
    long_t = [(q, board.slot(a1 - 1)[2]) for q, a1, _a2, _b in board.quests() if len(board.slot(a1 - 1)[2]) > LIST_COLS and q not in LIST_EXC]
    bb = [(q, board.final(q, a1, a2)) for q, a1, a2, _b in board.quests() if B.bad_break(board.final(q, a1, a2)[1:]) and q not in SSI_EXC]
    for q, tt in bb:
        print(f"  🔴 줄 머리가 「씨」 — 이름과 떨어졌다: 의뢰 {q} {tt}")
    if bb:
        return 1
    for q, x in long_t:  # 목록 창 제목 칸(10칸) — 넘으면 오른쪽이 가려진다(「마수 조련사의 지팡…」)
        print(f"  🔴 목록 제목이 {LIST_COLS}칸을 넘는다 — 의뢰 {q}: 「{x}」")
    if long_t:
        return 1
    bad = B.violations(board)
    qs = sorted({q for q, _w in bad})
    total = len(board.quests())
    if "--freeze" in sys.argv:
        with open(BASELINE, "w", encoding="utf-8") as f:
            json.dump({"limit_px": B.LIMIT, "quests": qs}, f, indent=1)
            f.write("\n")
        print(f"기준선을 {len(qs)}건으로 박았다")
        return 0
    with open(BASELINE, encoding="utf-8") as f:
        base = set(json.load(f)["quests"])
    new = [q for q in qs if q not in base]
    print(
        f"게시판 의뢰문 줄 폭 — 의뢰 {total}건 중 폭({B.LIMIT}px)을 넘는 것 {len(qs)} · 마스터 판정 대기(기준선) {len(base)}"
        + (f" · 🔴 새로 넘침 {len(new)}" if new else "")
    )
    if "--list" in sys.argv or new:
        for q, w in bad:
            print(f"  {'🔴 ' if q in new else '· '}의뢰 {q}: {w}")
    if len(qs) < len(base) and not new:
        print("  ↓ 줄었다 — `--freeze` 로 기준선을 내린다(래칫)")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main())
