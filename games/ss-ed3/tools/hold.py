"""마스터 OK 전 제품 롬에서 뺄 것 — `hold_for_master.json` (true = 뺀다). 시험 빌드는 환경변수 `ED_HOLD_RELEASE=savelist,bookpages` 로 풀어 굽고,
거꾸로 `ED_HOLD_FORCE=raise1px` 로 넣은 것을 빼서(비교 화면용) 굽는다."""

import json
import os

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hold_for_master.json")
with open(_P, encoding="utf-8") as _f:
    _D = json.load(_f)


def held(name):
    if name in os.environ.get("ED_HOLD_RELEASE", "").split(","):
        return False
    if name in os.environ.get("ED_HOLD_FORCE", "").split(","):
        return True
    return bool(_D.get(name))
