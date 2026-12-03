"""章間 한글 글자 찍는 속도 맞춤(마스터 12-01 「원판이 찍는 시간에 맞춰 한글도 그 시간에 다 뿌려지게 속도 조절」).

해석기(`$575A`)는 글자마다 `$69`(=`{fNN}` 속도) 프레임을 기다린다 → 글자 찍는 시간 C = Σ(글자 수 × 그 시점 속도).
메시지마다 원판 C 에 한글 C 가 가장 가깝도록 `{fNN}` 값을 정한다(대기 `{wNN}` 은 11-28 마스터 편집값 그대로 둔다).
  · 속도 표기가 있는 메시지: 모든 값을 같은 배율로 곱해 반올림(최소 1) — 가장 가까운 배율을 고른다.
  · 없는 메시지: 문안 맨 앞(첫 `/` 뒤)에 `{fNN}` 을 넣는다 — 앞 메시지의 속도가 이어지지 않게 늘 명시한다.
사용: `python3 tools/kanma_speed.py` = 변경 목록만 · `--apply` = data/kanma_ko.tsv 에 반영.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import kanma

START_SPEED = 7  # 패키지 시작 시 `$69`(막간2 실측 7)
_F = re.compile(r"\{f([0-9a-fA-F]{2})\}")


def jp_C(m: bytes, s: int) -> tuple[int, int]:
    """원판 메시지의 글자 찍는 시간(프레임)과 끝 속도."""
    C = i = 0
    while i < len(m):
        b = m[i]
        if b == 0x15:
            s = m[i + 1]
            i += 2
        elif b == 0x0C:
            i += 2
        elif b == 0x17:
            q = m.index(b"\x18", i)
            C += ((q - i - 1) // 2) * s
            i = q + 1
        elif b >= 0x20:
            C += s
            i += 2
        else:
            i += 1
    return C, s


def ko_C(spk: str, text: str, s: int) -> tuple[int, int]:
    C = len(spk) * s
    for tok in kanma.tokenize(text):
        if tok[0] == "f":
            s = tok[1]
        elif tok[0] in ("g", "sp", "ds", "dg"):
            C += s
    return C, s


def with_speeds(text: str, scale: float | None, s0: int) -> str:
    if _F.search(text):
        return _F.sub(lambda m: f"{{f{max(1, round(int(m.group(1), 16) * scale)):02x}}}", text)
    ins = f"{{f{s0:02x}}}"
    return ins + text[1:] if False else (text[0] + ins + text[1:] if text.startswith("/") else ins + text)


def fit(spk: str, text: str, target: int, s_in: int) -> str:
    best = None
    if _F.search(text):
        cands = [(k / 100, None) for k in range(20, 400)]
    else:
        cands = [(None, s) for s in range(1, 40)]
    for scale, s0 in cands:
        t = with_speeds(text, scale, s0)
        c, _ = ko_C(spk, t, s_in)
        d = abs(c - target)
        key = (d, abs(scale - 1) if scale else 0)
        if best is None or key < best[0]:
            best = (key, t)
    return best[1]


def main(apply: bool) -> None:
    ko = kanma.load_ko()
    out = {}
    tot0 = tot1 = totj = 0
    for n in kanma.PKGS:
        pkg = common.track_data(kanma.pkg_rel(n), 130)
        sj = sk = START_SPEED
        for off, m in kanma.messages(pkg, n):
            k = f"{n}:{off:#x}"
            if k not in ko:
                continue
            spk, text = ko[k]
            cj, sj = jp_C(m, sj)
            c0, _ = ko_C(spk, text, sk)
            new = fit(spk, text, cj, sk)
            c1, sk = ko_C(spk, new, sk)
            out[k] = new
            tot0 += abs(c0 - cj)
            tot1 += abs(c1 - cj)
            totj += cj
    print(f"메시지 {len(out)} · 원판 C 합 {totj} · 쪽별 |한글−원판| 합 {tot0} → {tot1}")
    if not apply:
        return
    lines = common.GAME_DIR.joinpath("data", "kanma_ko.tsv").read_text(encoding="utf-8").split("\n")
    res = []
    for ln in lines:
        p = ln.split("\t")
        if len(p) >= 3 and p[0] in out:
            p[2] = out[p[0]]
            ln = "\t".join(p)
        res.append(ln)
    kanma.DATA.write_text("\n".join(res), encoding="utf-8")


if __name__ == "__main__":
    main("--apply" in sys.argv)
