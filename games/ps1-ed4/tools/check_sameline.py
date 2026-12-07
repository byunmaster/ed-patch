"""같은 줄 이음 조각의 누적 폭 게이트(12-05 정적 전수) — **실제로 굽는 문안**(`script_kr.page_plan`)을 스트림 바이트 순서대로 엔진처럼 놓고(`sameline`) 센다.

    python3 tools/check_sameline.py [list]

축(0 이어야 한다): 낱말 속 접힘(줄 끝·다음 줄 머리가 둘 다 글자 · 닫는 부호가 줄 머리) · 접힌 줄 머리 공백 · 앞 조각(문장 끝·한글 끝)과 다음 조각이 공백 없이 붙음 · 줄 안 긴 공백.
끼움(이름·수)이 낀 줄은 폭을 모르니 안 센다. 이름 목록 스트림(조각 넷 이상·문장 부호 없음 — 조각마다 화면 다른 자리에 그린다)은 `sameline.is_list` 가 뺀다.
양성 대조(`selftest`)가 가짜 스트림에서 세 축을 잡는지 먼저 확인한다.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
import build
import sameline
import script_kr
import typeset


def scan():
    members = build.identity_gate({})
    found = []
    for key, rows in script_kr.load_all().items():
        mem = members[key]
        out, _ = script_kr.page_plan(mem, rows)
        for st in typeset.message_streams(mem):
            for kind, n in sameline.problems(mem, st, out):
                rws, _t, _f = sameline._lines(mem, st, out)
                prev = "".join(c for c, _v, _k in rws[n - 1]) if n else ""
                cur = "".join(c for c, _v, _k in rws[n])
                found.append((kind, key[1], st["p0"], prev, cur))
    return found


def selftest():
    mem = bytearray(64)
    # 두 출력이 연산 없이 같은 줄로 이어지는 가짜 스트림
    st = {"p0": 0, "prints": [(10, 0), (13, 1)]}
    mem[12] = 0x0F
    assert ("join", 0) in sameline.problems(mem, st, {0: "가나다.", 1: "라마"})
    assert any(k == "word" for k, _ in sameline.problems(mem, st, {0: "가" * 20, 1: "나다라마바"}))
    assert any(k == "head" for k, _ in sameline.problems(mem, st, {0: "가" * 24, 1: " 나다"}))
    assert not sameline.problems(mem, st, {0: "가나다. ", 1: "라마"})
    assert any(k == "gap" for k, _ in sameline.problems(mem, st, {0: "가나   다. ", 1: "라마"}))


def main():
    selftest()
    found = scan()
    by = {}
    for f in found:
        by.setdefault(f[0], []).append(f)
    names = {
        "word": "낱말 속 접힘",
        "head": "접힌 줄 머리 공백",
        "join": "앞 조각과 공백 없이 붙음",
        "gap": "줄 안 긴 공백",
    }
    for k in ("word", "head", "join", "gap"):
        lst = by.get(k, [])
        print(f"  {names[k]}: {len(lst)}")
        for _k, m, p0, a, b in lst[: (99 if "list" in sys.argv else 5)]:
            print(f"     {m}@{p0} {a!r} / {b!r}")
    if found:
        print("🔴 같은 줄 이음 조판 결함", len(found))
        sys.exit(1)
    print("✅ 같은 줄 이음 조판 결함 0 (양성 대조 통과)")


if __name__ == "__main__":
    main()
