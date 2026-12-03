"""구운 이미지 검사 여섯을 **한 프로세스**에서 돌린다 — `build.patched()` 를 한 번만 만든다.

  python3 games/ss-ed3/tools/check_built.py

`check_coverage` · `check_build_discs` · `check_codearea` · `check_no_loss` · `check_changed_files` ·
`check_orig_copies` 는 각자 단독으로도 돈다(`built.patched` 가 프로세스 안 캐시라 단독이면 그냥 한 번 만든다).
이 입구는 게이트가 쓴다 — 하나라도 실패하면 1. 단계마다 걸린 초를 ⏱ 로 찍는다.
"""

import contextlib
import io
import sys
import time

import check_build_discs
import check_changed_files
import check_codearea
import check_coverage
import check_no_loss
import check_orig_copies

# (이름, main, 인자, 보여 줄 마지막 줄 수 — 0 이면 전부)
STEPS = [
    ("구워 둔 이미지가 지금 소스의 것인가 (두 장 대조)", check_build_discs.main, [], 0),
    ("코드 예약 칸", check_codearea.main, [], 3),
    ("글 소실 없음 (구운 이미지를 되풀어 문안과 대조)", check_no_loss.main, [], 3),
    ("원판 대비 바뀐 파일 감사", check_changed_files.main, [], 0),
    ("원판 사본 잔존 감사", check_orig_copies.main, [], 0),
    (
        "구운 이미지에 일본어가 남았나 (출처 대장 · 가나 잔존 · 사전 열쇠)",
        check_coverage.main,
        ["--check"],
        16,
    ),
]


def run_step(main, args):
    buf = io.StringIO()
    old = sys.argv
    sys.argv = [old[0], *args]
    try:
        with contextlib.redirect_stdout(buf):
            try:
                rc = main()
            except SystemExit as e:
                rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    finally:
        sys.argv = old
    return rc or 0, buf.getvalue()


def main():
    fail = 0
    for name, fn, args, tail in STEPS:
        t = time.time()
        rc, out = run_step(fn, args)
        lines = out.rstrip("\n").split("\n") if out.strip() else []
        if tail:
            lines = lines[-tail:]
        print(f"  ▸ {name}")
        for ln in lines:
            print(f"     {ln}")
        print(f"     ⏱ {time.time() - t:.0f}초 · rc {rc}")
        fail |= rc != 0
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
