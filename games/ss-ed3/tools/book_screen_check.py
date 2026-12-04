"""책 실화면 대조 — `book_sweep.py` 가 찍은 쪽 캡처에서 **줄마다 잉크 좌우 끝**을 재서, 빌드 이미지의 책 파일로 계산한 값과 견준다.

    python3 games/ss-ed3/tools/book_screen_check.py <KR Disc1 .bin> <캡처 폴더> <출력 폴더>

계산(`book_center.ink_px`)이 화면과 같은지 **전 책·전 줄**로 확인하는 장치다 — 계산만으로 「통과」라 하지 않기 위해(12-03).
화면 기하(실측 책08): 줄 k 의 윗선 y = 42 + 12k · 글 시작 x = 왼쪽 쪽 49 / 오른쪽 쪽 185 · 한 글자 8px. 캡처 p01 = 오른쪽에 첫 쪽, 그 뒤로 왼·오 두 쪽씩.
잰 것: ① 줄 잉크 좌우 끝이 계산과 ±1px ② 글이 있어야 할 줄에 잉크가 있고 빈 줄엔 없나(줄 수·잘림) ③ 잉크가 쪽 글 구역 밖으로 안 나갔나(넘침).
"""

import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import book_audit as A
import book_center as BC
import book_layout as P
import common as C

Y0, PITCH, X_L, X_R = 42, 12, 49, 185
INKS = ((80, 72, 48), (120, 112, 88), (0, 0, 0))
AREA = {"L": (40, 160), "R": (176, 300)}


def ink_mask(path):
    im = np.array(Image.open(path).convert("RGB")).astype(int)
    m = np.zeros(im.shape[:2], bool)
    for c in INKS:
        m |= (im == c).all(2)
    return m


def measure(mask, side, k):
    x0, x1 = AREA[side]
    band = mask[Y0 + PITCH * k - 1 : Y0 + PITCH * k + 11, x0:x1]
    cols = [x0 + x for x in range(band.shape[1]) if band[:, x].any()]
    return (cols[0], cols[-1]) if cols else None


def main():
    kr_bin, shots, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    dec = A.kr_decoder()
    rows = []
    with C.Disc(kr_bin, user_off=C.USER_OFF) as d:
        fs = {n: (l, s) for n, l, s in d.files()}
        for i in range(40):
            stem = f"BOOK{i:02d}"
            b = d.read_extent(*fs[f"/SYSTEM/{stem}.BIN"])
            pgs = P.pages(b)
            if not pgs:
                continue
            texts = [[dec(x) for x in P.lines(b, g)] for g in pgs]

            def score(mask, side, lines):
                res = []
                ox = X_L if side == "L" else X_R
                for k in range(13):
                    want = BC.ink_px(lines[k].rstrip("　"), "kr") if k < len(lines) else None
                    got = measure(mask, side, k)
                    if want is None and got is None:
                        continue
                    w = None if want is None else (ox + want[0], ox + want[1])
                    ok = (
                        w is not None
                        and got is not None
                        and abs(w[0] - got[0]) <= 1
                        and abs(w[1] - got[1]) <= 1
                    )
                    res.append((k, w, got, ok))
                return res

            #   캡처의 쪽마다 **가장 잘 맞는 파일 쪽**을 찾는다(그림 쪽이 끼는 책은 차례가 밀린다) — 쓴 쪽은 다시 안 쓴다
            used = set()
            caps = sorted(
                f for f in os.listdir(shots) if f.startswith(f"B{i:02d}-p") and f[5:7] != "00"
            )
            for f in caps:
                mask = ink_mask(os.path.join(shots, f))
                for side in "LR":
                    if not any(measure(mask, side, k) for k in range(13)):
                        continue
                    best = None
                    for n, lines in enumerate(texts):
                        if n in used:
                            continue
                        r = score(mask, side, lines)
                        good = sum(1 for x in r if x[3])
                        if r and (best is None or good - (len(r) - good) > best[0]):
                            best = (good - (len(r) - good), n, r)
                    if best is None or best[0] <= 0:
                        rows.append(
                            (stem, f[4:7], side, "-", "맞는 글 쪽 없음(그림 쪽?)", "", "그림")
                        )
                        continue
                    used.add(best[1])
                    for k, w, got, ok in best[2]:
                        rows.append(
                            (
                                stem,
                                f[4:7],
                                side,
                                f"쪽{best[1]}줄{k}",
                                w,
                                got,
                                "통과" if ok else "실패",
                            )
                        )
            for n in range(len(texts)):
                if n not in used and any(t.strip("　") for t in texts[n]):
                    rows.append((stem, "-", "-", f"쪽{n}", "화면에서 못 찾음", "", "실패"))
    bad = [r for r in rows if r[6] == "실패"]
    pics = [r for r in rows if r[6] == "그림"]
    with open(os.path.join(out, "screen-check.tsv"), "w", encoding="utf-8") as f:
        f.write("책\t캡처\t쪽\t줄\t계산(좌,우 px)\t화면(좌,우 px)\t판정\n")
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")
    print(
        f"줄 {len(rows) - len(pics)} · 통과 {len(rows) - len(bad) - len(pics)} · 실패 {len(bad)} · 글 없는(그림) 쪽 {len(pics)}: {sorted({r[0] + r[1] + r[2] for r in pics})}"
    )
    for r in bad[:25]:
        print("  ", r)


if __name__ == "__main__":
    main()
