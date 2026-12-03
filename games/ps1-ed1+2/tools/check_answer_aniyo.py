#!/usr/bin/env python3
"""**대답 자리의 「아니오」 0 게이트** — 공통 번역 규칙 3-11 (마스터 12-03: 표준은 「아니요」).

대답·선택지는 「아니요」. 서술어 「~이/가 아니오(나)」(하오체)는 맞는 말이라 둔다.
기계 판정: 문자열/줄 맨 앞 · 문장부호·따옴표·제어문자 뒤에 오는 「아니오」 = 대답 자리 → 실패.
(문장 중간 「나는 범인이 아니오」 꼴은 서술어로 본다.)

python3 tools/check_answer_aniyo.py      # 위반이 있으면 종료 코드 1
"""

import glob
import json
import os
import re
import sys

G = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ANSWER = re.compile(r"(?:^|\n|[「『\"(%}.!?…~,] ?|%c)아니오(?![가-힣])")
ANY = re.compile(r"아니오")


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def main():
    files = glob.glob(os.path.join(G, "script", "*.json")) + glob.glob(
        os.path.join(G, "textmap", "*.json")
    )
    files += glob.glob(os.path.join(G, "hotfix", "script", "*.json"))
    bad, kept = [], 0
    for f in sorted(files):
        for s in strings(json.load(open(f, encoding="utf-8"))):
            if not ANY.search(s):
                continue
            if ANSWER.search(s):
                bad.append((os.path.basename(f), s[:60]))
            else:
                kept += 1
    for b in bad:
        print("  ❌ 대답 자리 아니오 →", *b)
    print(f"  대답 자리 「아니오」 {len(bad)}건 · 서술어로 유지 {kept}건")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
