"""래칫 예외 — 창 하나를 사유와 함께 허용한다(`ratchet_exceptions.json`, 관리자 12-05).

기준선 숫자를 손으로 올리면 다른 창이 나빠져도 같이 덮인다(게이트 우회). 대신 「이 창은 고친 결과 자체가 지표에 걸린다」를 창 번호 + 사유로
적어 두고, 그 창이 지표에 잡혀 있을 때만 셈에서 뺀다 — `copyright:ok` 와 같은 꼴. 창이 더는 안 잡히면 그 줄은 아무 일도 안 한다(지워도 된다).
"""

import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ratchet_exceptions.json")


def load(tool):
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as f:
        doc = json.load(f)
    return doc.get(tool, {})


def apply(tool, counts, where_by_key):
    """counts(지표별 수)에서 예외 창을 빼고 뺀 창 수를 돌려준다. where_by_key = {지표: [자리 문자열…]}."""
    n = 0
    for key, rows in load(tool).items():
        have = set(where_by_key.get(key, ()))
        for row in rows:
            if not row.get("why"):
                raise SystemExit(f"🔴 래칫 예외 {tool}:{key} {row.get('where')} — 사유(why)가 없다")
            if row["where"] in have and counts.get(key, 0) > 0:
                counts[key] -= 1
                n += 1
    return n
