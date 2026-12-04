"""책 전 쪽 실화면 순회 — 헤드리스 새턴(`ss_headless`)으로 디버그 BOOK TEST 를 열어 책 40권의 쪽을 끝까지 찍는다.

    sh scripts/capture.sh python3 games/ss-ed3/tools/book_sweep.py <이미지.cue> <세이브.bkr> <출력폴더> [--books 8,13]

길: 세이브 이어하기 → 디버그 메뉴(x+y+z) → 오른쪽 열 둘째 「책 읽기」(옛 이름 BOOK TEST — 오른쪽 열 둘째 줄) → 책 목록(4열 × 10행). 책마다 목록 상태로 되돌린 뒤 연다.
쪽 넘김은 `c`, 같은 화면이 되풀이되면 끝(▶ 없음). 산출 `<출력>/BNN-pPP.png`. 🔴 상태는 내비게이션용이다 — 문안은 이 캡처로만 본다.
"""

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ss_headless as H


def main():
    cue, bkr, out = sys.argv[1:4]
    books = range(40)
    if "--books" in sys.argv:
        books = [int(x) for x in sys.argv[sys.argv.index("--books") + 1].split(",")]
    os.makedirs(out, exist_ok=True)
    core = os.path.join(H.CACHE, "beetle-saturn", "src", "mednafen_saturn_libretro.so")
    h = H.Harness(core, cue, out, bkr=bkr)
    h.run(3200)
    for b, hold, after in (
        ("start", 10, 300),
        ("c", 10, 600),
        ("c", 10, 200),
        ("c", 10, 200),
        ("c", 10, 500),
    ):
        h.press(b, hold, after)
    h.shot("_field")
    h.press("x+y+z", 10, 90)
    h.press("right", 8, 20)
    h.press("down", 8, 20)
    h.press("c", 8, 90)
    h.shot("_list")
    base = h.snap()
    for n in books:
        h.restore(base)
        for _ in range(n // 4):
            h.press("down", 8, 20)
        for _ in range(n % 4):
            h.press("right", 8, 20)
        seen = None
        for p in range(40):
            h.press("c", 8, 200)
            sig = hashlib.sha1(h.frame.tobytes()).hexdigest()
            if sig == seen:
                break
            seen = sig
            h.shot(f"B{n:02d}-p{p:02d}")
        print(f"B{n:02d}: {p} 쪽", flush=True)


if __name__ == "__main__":
    main()
