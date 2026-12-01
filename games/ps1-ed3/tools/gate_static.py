"""게이트의 정적 전수 검사를 **한 프로세스**에서 돈다 — 같은 조판·같은 정본 읽기를 검사마다 다시 만들지 않으려고(마스터 11-27 「조판 공유」).

    python3 tools/gate_static.py            # 전부(게이트가 부른다)
    python3 tools/gate_static.py --list     # 단계 목록
    python3 tools/gate_static.py --only wrap_metrics,check_reflow

왜: `check_reflow`·`wrap_metrics`·`check_screen_rules`·`check_baked_layout`·`check_typeset_rules`·`check_member_budget` 가
각자 정본 전량(3만 5천 줄)을 읽고 **같은 창을 같은 입력으로 다시 조판**했다(프로세스마다 약 10~15초). 지금은 순수 함수 둘 —
`typeset.reflow`(입력이 같으면 결과가 같다) · `script.load_effective`(정본·화자 정본 읽기) — 만 **이 프로세스 안에서** 기억한다.
- 디스크 캐시가 아니다 → 낡은 결과를 재사용할 길이 없다(프로세스가 끝나면 사라진다). 입력 지문 문제 자체가 없다.
- 결과는 그대로 복사해 돌려준다(호출자가 고쳐도 기억본이 안 변한다).
- 각 검사는 **예전에 하나씩 부르던 것과 같은 코드·같은 인자**다(`runpy` 로 `__main__` 으로 돈다) — 출력·종료 코드가 같아야 한다.
  단계마다 걸린 시간을 찍는다(다음 점검용).
종료 코드: 하나라도 실패하면 1."""

import argparse
import contextlib
import copy
import io
import os
import runpy
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))

# (제목, 파일, 인자, 출력 꼬리 줄 수(0=전부)) — 게이트 순서 그대로. 제목은 예전 check.sh 의 단계 머리말이다.
STEPS = [
    ("조사 일치(F8)", "check_josa.py", ["--disc", "ed3"], 0),
    ("일본어 잔존(F7)", "check_jp_left.py", ["--disc", "ed3"], 0),
    ("창 단위 재조판 (어절 단위 · 한 줄 24글리프 · 띄어 쓴 정본 이름 한 줄 — 마스터 10-20)", "check_reflow.py", [], 0),
    ("줄·쪽 나눔 지표 (번역 규칙 2-16 — 래칫: 기준선보다 늘면 실패)", "wrap_metrics.py", ["--check"], 0),
    ("한 줄 문장(2-10) · 쉼표(2-13) 정적 전수 (래칫 — 마스터 11-03)", "check_screen_rules.py", ["--check"], 0),
    ("가운데 맞춤 전수(2-8) — 줄 끝 부호를 뺀 실제 픽셀 폭, 좌우 여백 차 1px (마스터 11-03)", "check_centered.py", [], 0),
    ("이름창≠본문 메아리(F4)", "check_name_echo.py", ["--disc", "ed3"], 0),
    ("조판 규칙(F3)", "check_typeset_rules.py", ["--disc", "ed3"], 0),
    ("변수 자리 간격", "check_var_spacing.py", [], 0),
    ("말투 경보(래칫 — 반말 줄 속 듣는 이 -시- · 원문 대비 길이 급감, 11-13)", "check_register_alarms.py", ["--disc", "ed3"], 0),
    ("문장부호 전수(1-1·1-3·2-12 — 전각 ！？ · ・ · 띄어 쓴 … · 원문 점 n→… round(n/3) · ！？ 순서, 11-13)", "check_punct.py", [], 0),
    ("구운 조판 전수 (첫 칸 공백 · 고아 부호 · 빈 줄 · 부호 앞뒤 공백 · 낱말 속 접힘 · 넘침 — 마스터 10-31)", "check_baked_layout.py", [], 0),
    ("번역 정본 (원문 지문 · 조판)", "script.py", ["--disc", "ed3", "--check"], 6),
    ("멤버 크기 예산 (번역이 든 아카이브가 제자리에서 재배치되나)", "check_member_budget.py", ["--disc", "ed3"], 4),
]


def install_memo():
    """순수 함수 둘을 이 프로세스 안에서만 기억한다."""
    import script
    import typeset

    raw_reflow = typeset.reflow
    seen = {}

    def reflow(texts, disc="ed3", cols=None, rule216=True, glue=()):
        key = (tuple(texts), disc, cols, rule216, tuple(glue))
        if key not in seen:
            # 🔴 `reflow` 는 부수 효과가 둘 있다 — `STATS` 증가 · `REJECTED` 추가(지표 검사기가 센다). 기억본은 그것도 되풀이해야
            #    단독 실행과 출력이 같다(처음엔 빠뜨려 「거부한 창」이 96 → 0 으로 나왔다).
            s0 = dict(typeset.STATS)
            r0 = len(typeset.REJECTED)
            res = raw_reflow(texts, disc, cols, rule216, glue)
            ds = {k: typeset.STATS[k] - s0[k] for k in s0}
            seen[key] = (res, ds, list(typeset.REJECTED[r0:]))
        else:
            _, ds, rej = seen[key]
            for k, v in ds.items():
                typeset.STATS[k] += v
            typeset.REJECTED.extend(rej)
        r = seen[key][0]
        return None if r is None else list(r)

    typeset.reflow = reflow

    raw_load = script.load_effective
    cache = {}

    def load_effective(disc):
        if disc not in cache:
            cache[disc] = raw_load(disc)
        return copy.deepcopy(cache[disc])

    script.load_effective = load_effective
    return seen, cache


def run_step(fname, args):
    """한 검사를 `python3 tools/<fname> <args>` 와 같게 돌린다. (rc, 출력)"""
    buf = io.StringIO()
    old_argv = sys.argv
    sys.argv = [os.path.join(HERE, fname)] + args
    rc = 0
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            runpy.run_path(os.path.join(HERE, fname), run_name="__main__")
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        except Exception:  # 검사가 터지면 실패 + 사유
            import traceback

            traceback.print_exc(file=buf)
            rc = 1
    sys.argv = old_argv
    return rc, buf.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--only", default="", help="쉼표로 구분한 검사 이름(파일 이름에서 .py 뺀 것)")
    a = ap.parse_args()
    if a.list:
        for t, f, args, _ in STEPS:
            print(f, *args, "—", t)
        return 0
    only = {x for x in a.only.split(",") if x}
    install_memo()
    fail = 0
    t_all = time.time()
    for title, fname, args, tail in STEPS:
        if only and fname[:-3] not in only:
            continue
        print(f"  ── {title}", flush=True)
        t0 = time.time()
        rc, out = run_step(fname, args)
        dt = time.time() - t0
        lines = out.rstrip("\n").split("\n") if out.strip() else []
        if tail and len(lines) > tail:
            # 🔴 꼬리가 잘라 낸 앞부분의 🔴 줄은 따로 올린다(게이트 공통 규칙)
            for ln in lines[: len(lines) - tail]:
                if "🔴" in ln:
                    print("   " + ln)
            lines = lines[-tail:]
        for ln in lines:
            print("   " + ln)
        print(f"   ⏱ {fname[:-3]} {dt:.1f}s" + ("" if rc == 0 else f" · 🔴 rc {rc}"), flush=True)
        if rc != 0:
            fail = 1
    print(f"   ⏱ 정적 전수 합계 {time.time() - t_all:.1f}s (한 프로세스)")
    return fail


if __name__ == "__main__":
    sys.exit(main())
