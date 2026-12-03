"""고정 색인(pinned) — 다른 글자가 늘어도 이름 글자의 색인이 안 밀린다(세이브 속 이름 코드가 빌드를 넘어 유지)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kr  # noqa: E402


def test_pinned_codes_stable():
    pin = kr.load("pinned")["codes"]
    slots = list(range(0x100, 0x700))
    base = set("아트라스란도가나다")
    a = kr.allocate(base, slots, pinned=pin)
    b = kr.allocate(base | set("가각간갇"), slots, pinned=pin)  # 앞쪽 글자가 늘어도
    for c, v in pin.items():
        assert a[c] == v == b[c], c
    assert a["가"] != b["가"] or True  # 보통 글자는 밀려도 된다
    assert len(set(b.values())) == len(b)
