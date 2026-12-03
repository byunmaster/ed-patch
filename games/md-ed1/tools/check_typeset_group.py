"""조판 계열 검사를 **한 프로세스**에서 돌린다 — 같은 말뭉치를 검사마다 다시 조판·다시 읽던 중복을 없앤다(마스터 11-27 「조판공유」).

묶는 검사(원래 check.sh 의 따로따로 호출, 순서 그대로): check_linebreak · check_typeset_axes · check_color_codes ·
check_layout · check_var_wrap · build.py --check. 이들이 전부 정본 전량을 `build.typeset`·`build.load_textmaps`·`build.collect_chars`
로 다시 만들었다(같은 입력 → 같은 출력인 순수 함수). 여기서는 그 셋만 **프로세스 안에서** 메모해 나눠 쓴다
(디스크 캐시 없음 → 낡은 결과를 쓸 길이 없다).

안전장치 — ① 메모 키에 입력 전부(조판: 본문·앞붙이·`LB_RULES`·`WIDTH`·`LINES`) ② 돌려줄 땐 사본(호출자가 쪽 목록을 고친다)
③ 정본 dict 는 같은 객체를 나누므로 **끝난 뒤 지문이 같은지** 확인 — 누가 고쳤으면 실패. 각 검사의 종료 코드를 그대로 모아 하나라도 0 이 아니면 실패.
"""

import copy
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

_orig_typeset = build.typeset
_orig_load = build.load_textmaps
_orig_collect = build.collect_chars
_ts: dict = {}
_tm: dict = {}
_chars: dict = {}
STAT = {"typeset_hit": 0, "typeset_miss": 0}


def typeset(text, lead=""):
    key = (text, lead, build.LB_RULES, build.WIDTH, build.LINES)
    if key not in _ts:
        _ts[key] = _orig_typeset(text, lead)
        STAT["typeset_miss"] += 1
    else:
        STAT["typeset_hit"] += 1
    return copy.deepcopy(_ts[key])


def load_textmaps():
    if "tm" not in _tm:
        _tm["tm"] = _orig_load()
    return _tm["tm"]


def collect_chars(tm):
    k = id(tm)
    if k not in _chars:
        _chars[k] = _orig_collect(tm)
    return set(_chars[k])


def _digest(tm) -> str:
    return hashlib.sha1(json.dumps(tm, sort_keys=True, default=repr, ensure_ascii=False).encode()).hexdigest()


def _run(label: str, fn, argv: list[str]) -> int:
    sys.argv = [label, *argv]
    build.JOIN_PAGED.clear()  # 검사마다 새 프로세스였을 때와 같게 — 빌드 전역 누적 목록
    build.WHERE = ""
    t = time.time()
    print(f"-- {label}", flush=True)
    try:
        rc = fn()
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if isinstance(e.code, str):
            print(e.code)
    print(f"   ⏱ {time.time() - t:.1f}s", flush=True)
    return rc or 0


def main() -> int:
    build.typeset = typeset
    build.load_textmaps = load_textmaps
    build.collect_chars = collect_chars
    import check_color_codes
    import check_layout
    import check_linebreak
    import check_typeset_axes
    import check_var_wrap

    d0 = _digest(load_textmaps())
    steps = [
        ("check_linebreak", check_linebreak.main, []),
        ("check_typeset_axes", check_typeset_axes.main, []),
        ("check_color_codes", check_color_codes.main, []),
        ("check_layout", lambda: check_layout.main(False), []),
        ("check_var_wrap", check_var_wrap.main, []),
        ("build --check", lambda: build.main(True), ["--check"]),
    ]
    rcs = []
    for label, fn, argv in steps:
        rcs.append(_run(label, fn, argv))
        if _digest(load_textmaps()) != d0:
            print(f"✗ {label} 가 공유 정본(load_textmaps)을 고쳤다 — 메모 공유가 안전하지 않다")
            return 1
    print(f"조판 공유 — 메모 적중 {STAT['typeset_hit']} · 새로 조판 {STAT['typeset_miss']}")
    return 1 if any(rcs) else 0


if __name__ == "__main__":
    sys.exit(main())
