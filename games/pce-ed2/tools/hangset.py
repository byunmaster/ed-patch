"""줄 끝에서 폭 4px 로만 세는 부호 집합 — 조판기(`typeset.HANG`) · 엔진 줄 끝 검사(`hangpunct`) · 어절 선판정(`wrap`) · 칸 자르기(`clippunct`)가 같은 집합을 쓴다.

마스터 12-02: `. ,` 는 칸 오른쪽 4px 를 안 칠한다(잉크가 왼쪽 4px 안). `?` 는 도안이 8px 가득이라 4px 에 안 담겨 한 어절 앞에서 꺾는다(해설 문안엔 `?` 가 없다).
`!` 는 잉크 3~4열이라 4px 로 자르면 한 열을 잃는다 — 시험 빌드로 둘 다 찍어 마스터께 보인다(`ED_BANG=clip|wrap`, 기본 wrap).
"""

import os

BANG = os.environ.get("ED_BANG", "wrap")
assert BANG in ("clip", "wrap")
HANG = os.environ.get("ED_HANG") or ".," + ("!" if BANG == "clip" else "")  # ED_HANG: 시험 빌드 전용(옛 집합 재현)
