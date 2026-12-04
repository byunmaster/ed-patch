"""대답·선택지 「아니오」 0 — 표준은 「아니요」다(공통 번역 규칙 3-11, 마스터 12-03).

    python3 games/ss-ed3/tools/check_aniyo.py --check     # 대답 자리의 「아니오」가 있으면 rc 1
    python3 games/ss-ed3/tools/check_aniyo.py --control   # 양성 대조(일부러 넣은 대답 「아니오」를 잡나 · 서술어는 안 잡나)

⚠ 서술어 「~이/가 아니오」(하오체 — 「부서진 것이 아니오.」)는 맞는 말이라 그대로 둔다. 가르는 법: 「아니오」 바로 앞(공백·개행·제어 문자를 건너뛴) 글자가
조사 「이·가·은·는·도·만」이면 서술어, 문장 머리(문안 시작 · 부호·따옴표 뒤)면 대답이다. 그 밖은 사람이 보게 「의심」으로 실패시킨다.
"""

import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "script")
PARTICLES = "이가은는도만"


def classify(text):
    """문안 하나 → `[(자리, 판정, 앞뒤 문맥)]` — 판정 = 서술어 | 대답 | 의심."""
    out = []
    for m in re.finditer("아니오", text):
        head = re.sub(r"[\s\x00-\x1f|　]+$", "", text[: m.start()])
        prev = head[-1:] if head else ""
        if prev and prev in PARTICLES:
            kind = "서술어"
        elif prev == "" or prev in ".!?…,「」｢｣『』\"'()·~":
            kind = "대답"
        else:
            kind = "의심"
        out.append((m.start(), kind, text[max(m.start() - 12, 0) : m.end() + 6].replace("\n", "/")))
    return out


def strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            if not str(k).startswith("_"):
                yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)


def scan():
    rows = []
    for p in sorted(glob.glob(os.path.join(SCRIPT, "**", "*.json"), recursive=True)):
        for s in strings(json.load(open(p, encoding="utf-8"))):
            for at, kind, ctx in classify(s):
                rows.append((os.path.relpath(p, SCRIPT), kind, ctx))
    return rows


def main():
    if "--control" in sys.argv:
        got = [k for _, k, _ in classify("아니오, 됐습니다.")] + [k for _, k, _ in classify("그건\n부서진 것이 아니오.")] + [k for _, k, _ in classify("「아니오」")]
        ok = got == ["대답", "서술어", "대답"]
        print("양성 대조", "✅" if ok else "❌", got)
        sys.exit(0 if ok else 1)
    rows = scan()
    bad = [r for r in rows if r[1] != "서술어"]
    print(f"  「아니오」 {len(rows)} 곳 — 서술어(유지) {len(rows) - len(bad)} · 대답/의심 {len(bad)}")
    for r in bad[:20]:
        print(f"     ❌ {r[0]}: [{r[1]}] {r[2]}")
    if not bad:
        print("  ✅ 대답 자리의 「아니오」 없음")
    sys.exit(1 if bad and "--check" in sys.argv else 0)


if __name__ == "__main__":
    main()
