"""조판 검사 셋(`typeset.py --check` · `linemetrics.py --check` · `check_typeset_axes.py`)을 **한 프로세스**에서 돌려 `typeset.wrap` 결과를 나눠 쓴다
(마스터 11-27 「조판공유」). 셋이 같은 문안 전량을 같은 조판기에 따로 태워 wrap 만 약 150초를 세 번 썼다.

공유는 **프로세스 안 메모**뿐이다(디스크에 남기지 않으니 낡은 결과가 재사용될 길이 없다). 키 = (원문 · rules · 후보 폭 표 · 사전 · `PROTECT_FF` · `ONELINE`·`LINERULES`·
`NOUNPHRASE`) — wrap 이 읽는 전역을 전부 넣었고, 값에는 부수효과인 `LAST_SPANS` 를 같이 담아 되돌린다. 검사마다 종료 코드를 따로 모아 하나라도 실패면 실패한다.

  python3 tools/check_typeset_all.py            # 셋 다
  python3 tools/check_typeset_all.py --no-memo  # 메모 끔(대조용 — 결과가 같아야 한다)
"""

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_typeset_axes  # noqa: E402
import linemetrics  # noqa: E402
import typeset  # noqa: E402

_SIG: dict[int, tuple] = {}
STATS = {"hit": 0, "miss": 0}


def _sig(d: dict) -> tuple:
    """dict 내용 지문 — 같은 객체는 한 번만 센다(객체를 쥐고 있어 id 재사용이 없다)."""
    k = id(d)
    if k not in _SIG:
        _SIG[k] = (d, hash(frozenset(d.items())), len(d))
    return _SIG[k][1:]


def install() -> None:
    orig = typeset.wrap
    memo: dict[tuple, tuple[str, list]] = {}

    def wrap(kr, dm, maxlen, rules=False):
        key = (kr, rules, _sig(dm), _sig(maxlen), typeset.PROTECT_FF, typeset.ONELINE, typeset.LINERULES, typeset.NOUNPHRASE)
        hit = memo.get(key)
        if hit is not None:
            STATS["hit"] += 1
            typeset.LAST_SPANS = list(hit[1])
            return hit[0]
        STATS["miss"] += 1
        res = orig(kr, dm, maxlen, rules)
        memo[key] = (res, list(typeset.LAST_SPANS))
        return res

    typeset.wrap = wrap  # 같은 모듈 안의 `wrap(...)` 호출도 이 이름을 본다(전역 조회)


STEPS = [
    ("typeset --check", typeset.main, ["--check"]),
    ("linemetrics --check", linemetrics.main, ["--check", "--show", "0"]),
    ("check_typeset_axes", check_typeset_axes.main, []),
]


def main() -> None:
    memo_on = "--no-memo" not in sys.argv[1:]
    if memo_on:
        install()
    bad = []
    for name, fn, argv in STEPS:
        sys.argv = [name, *argv]
        # 검사 사이의 누수를 끊는다 — `check_all` 이 `PROTECT_FF`·`LAST_SPANS` 를 마지막 조각 값으로 남겨, 다음 검사의 양성 대조(`window_issues`)가 그 값을 읽고 틀어졌다(실측 11-27)
        typeset.PROTECT_FF, typeset.LAST_SPANS = frozenset(), []
        t = time.time()
        try:
            fn()
        except SystemExit as e:
            if e.code not in (None, 0):
                print(f"❌ {name}: {e.code}", flush=True)
                bad.append(name)
        print(f"  ⏱ {name} {time.time() - t:.1f}s", flush=True)
    print(f"  조판 메모 {'적중 %d · 계산 %d' % (STATS['hit'], STATS['miss']) if memo_on else '꺼짐'}")
    if bad:
        raise SystemExit(f"🔴 조판 검사 실패: {', '.join(bad)}")


if __name__ == "__main__":
    main()
