#!/usr/bin/env python3
"""**제품 이미지가 실제로 굽는 줄** 전량을 되읽어 `lines-ed1.tsv` · `lines-ed2.tsv` 로 뽑는다 (qa 검수 재료, 마스터 12-04).

    python3 tools/dump_lines.py --out <폴더> [--image <빌드 이미지>]

🔴 **문안 원천은 빌드 산출물뿐이다.** 정본(JSON)·조판기 출력이 아니라 이미지 바이트를 포인터로 따라가 읽는다
(`patch_ui.verify_sys` 와 같은 길 — 옮겨 간 자리의 원문 잔재를 안 읽는다). 글자 코드 → 한글은 제품이 쓰는 글리프 계획의 역표.

열: 부류 · 열쇠 · 줄번호 · 줄(화면 그대로 — 공백·전각 공백 보존, 변수는 최대 꼴로 채움) · 폭(칸: 전각 1 · 반각 0.5) · 한도폭 · 한도줄 · 편 · 창 · 변수(원문에 있던 %s/%d) · 원문줄 · 원문폭
- 줄 = **엔진이 접은 뒤의 줄**(`typeset_scn.lines` — 정본). 창 = `%c` 로 나뉜 한 화면.
- ⚠ 한계: 시스템 메시지는 런타임에 **조각이 이어 붙은 뒤** 접히는데(행위자 조각 + 동작 조각), 여기선 조각 하나씩 접는다 — 조각 경계에서 어긋난 줄은 실화면(`ss_battle_sweep`)으로 확인한다.
- 0x08 = 쪽 끝(키 대기 뒤 다음 쪽) — 창으로 가른다.
- 이름 줄(`%c이름%c`)은 줄 0, 본문은 줄 1부터 — 창 한도 7행은 이름 포함.
"""

import argparse
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import common
import dump_scn
import dump_ui
import font
import patch_scn as S
import patch_ui as U
from typeset_scn import COLS, WIN_ROWS, lines as engine_lines, width as slot_w

VAR = re.compile(r"%[sd]")
FILL = {
    "%s": "가" * 8,
    "%d": "12345",
}  # 화면에 찍히는 최대 꼴로 채운다: 이름·아이템 최장 전각 8자(16B 칸) · 숫자 5자리 반각 — README 에 근거


def fill(t):
    return VAR.sub(lambda m: FILL[m.group()], t)


SPEAKER = re.compile(r"^%c(.*?)%c\n?", re.S)
SIGN = re.compile(r"(^|\n) {2,}\S")


def inv_map():
    m = json.load(open(os.path.join(common.GAME_DIR, "hangul_map_11kanji.json"), encoding="utf-8"))[
        "syllables"
    ]
    return {font.sjis_of_index(i): ch for ch, i in m.items()}


def w_of(s):
    return slot_w(VAR.sub("", s))


def classify_scn(jp, kr, path):
    if "MON" in path:
        return "시스템메시지"
    if SPEAKER.match(kr):
        return "대사"
    if SIGN.search(kr) or "『" in kr[:3] or kr.startswith("\n『"):
        return "안내판"
    nl = kr.count("\n")
    return "내레이션" if nl <= 5 else "읽을거리"


_CLOSE_B = {"。": b"\x81\x42", "、": b"\x81\x41", "？": b"\x81\x48", "！": b"\x81\x49", "）": b"\x81\x6a", "」": b"\x81\x76", "』": b"\x81\x78", "…": b"\x81\x63"}
_JOSA2 = {"은(는)": ("은", "는"), "이(가)": ("이", "가"), "을(를)": ("을", "를")}


def runtime_fold(text):
    """시스템 메시지 — 런타임 순서대로: 병기 접기(조사 훅) → prewrap(`msgwrap.wrap`, 어절 후퇴 포함(제품 기계어와 같음, 10-08 F3))."""
    import msgwrap
    from text.josa import batchim

    def pick(m):
        a, b = _JOSA2[m.group(0)]
        k = m.start()
        prev = text[k - 1] if k else ""
        bt = batchim(prev)
        return a if (bt or 0) else b

    t = re.sub("|".join(re.escape(j) for j in _JOSA2), pick, text)
    units = []
    for ch in t:
        if ch == "\n":
            units.append((ch, b"\n"))
        elif ch in _CLOSE_B:
            units.append((ch, _CLOSE_B[ch]))
        elif ord(ch) < 0x80 or "\uff61" <= ch <= "\uff9f":
            units.append((ch, ch.encode("cp932")))
        else:
            units.append((ch, b"\x88\x9f"))
    raw = b"".join(b for _c, b in units)
    out = msgwrap.wrap(raw, stop=None)
    src = iter([c for c, b in units if b not in (b"\n", b" ")])
    res, i = [], 0
    while i < len(out):
        c = out[i]
        if c in (0x0A, 0x20):
            res.append(chr(c)); i += 1
        elif c < 0x80 or 0xA1 <= c <= 0xDF:
            res.append(next(src)); i += 1
        else:
            res.append(next(src)); i += 2
    return "".join(res)


def rows_for_block(edition, cls, key, kr, jp):
    out = []
    vars_ = ",".join(VAR.findall(kr))
    if cls == "시스템메시지":
        kr = runtime_fold(fill(kr).replace("%c", ""))  # %c = 색 전환(폭 0)
    # 시스템 메시지는 위에서 이미 접었다(손 개행 = 접힌 줄)
    kr, jp = (kr if cls == "시스템메시지" else fill(kr)), (fill(jp) if jp is not None else None)
    # 화자 접두 `%c이름%c` 는 split 에서 빈 조각 + 이름 + 본문 으로 갈린다 — 한 창으로 다시 합친다
    m = SPEAKER.match(kr)
    spk = m.group(1) if m else None
    rest = kr[m.end() :] if m else kr
    bodies = [p for b in rest.split("%c") for p in (b.split("\x08") if b.count("\x08") else [b])]  # 0x08 = 쪽 끝(키 대기 뒤 다음 쪽)
    if bodies and bodies[-1] == "":
        bodies = bodies[:-1]
    jm = SPEAKER.match(jp) if jp else None
    jrest = jp[jm.end() :] if jm else (jp or "")
    jbodies = [b for b in jrest.split("%c")]
    if jbodies and jbodies[-1] == "":
        jbodies = jbodies[:-1]
    for wi, body in enumerate(bodies or [""]):
        ls = [spk] if (spk is not None and wi == 0) else []
        base = len(ls)
        # 손 개행이 낳은 줄 단위로 읽고, 엔진 접기를 적용한다(문단 개행만 우리가 넣는다)
        folded = []
        for para in body.split("\n"):
            folded += [para] if cls == "시스템메시지" else (engine_lines(para) or [""])
        ls += folded
        jl = (jbodies[wi] if wi < len(jbodies) else "").split("\n")
        jl = ([None] * base) + jl
        for li, line in enumerate(ls):
            jline = jl[li] if li < len(jl) else None
            out.append(
                (
                    cls,
                    key,
                    li,
                    line.replace("\t", " "),
                    f"{slot_w(line):g}",
                    COLS,
                    WIN_ROWS,
                    edition,
                    wi + 1,
                    vars_,
                    "" if jline is None else jline,
                    "" if jline is None else f"{slot_w(jline):g}",
                )
            )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--image", default=os.path.join(common.BUILD_DIR, os.path.basename(common.ORIG_BIN))
    )
    a = ap.parse_args()
    inv = inv_map()
    _f, mm = common.open_image(a.image)
    files = {p: (l, s) for p, l, s in common.iso_files(mm)}
    res = {"ED1": [], "ED2": []}
    stats = {"ED1": {}, "ED2": {}}

    def add(ed, cls, rowsx):
        res[ed] += rowsx
        stats[ed][cls] = stats[ed].get(cls, 0) + 1

    # ── 씬 파일(본편 블록)
    for path, lba, size in common.iso_files(mm):
        if not re.match(r"^/BIN/(ED1SCN|ED2SCN)\d+\.BIN$", path):
            continue
        ed = "ED1" if "ED1SCN" in path else "ED2"
        got = S.load(path)
        if not got:
            continue
        base, ents = got
        d = bytes(common.read_extent(mm, lba, size))
        seen = set()
        for e in ents:
            q = int(e["ptr_at"][0], 16)
            v = struct.unpack(">I", d[q : q + 4])[0] - base
            if v in seen:
                continue
            seen.add(v)
            j = v
            while j < len(d) and d[j] != 0:
                j += 1
            kr = U.decode(d[v:j], inv)
            key = f"{os.path.basename(path)[:-4]}#{e['entry_id']}@{e['file_offset']}"
            cls = classify_scn(e["text"], kr, path)
            add(ed, cls, rows_for_block(ed, cls, key, kr, e["text"]))

    # ── 시스템 메시지(본체 · 몬스터 파일)
    _f0, mm0 = common.open_image()  # 원문 매칭은 원판 이미지에서, 읽기는 제품 이미지에서
    sysm = U.sys_rows(mm0)
    cache = {}
    done = set()
    for path, lba, size, at, _span, pre, kr0, ptrs, jp in sysm:
        if path not in cache:
            cache[path] = bytes(common.read_extent(mm, *files[path]))
        d = cache[path]
        movable = ptrs and at not in U.PINNED_INPLACE.get(path, ())
        for qi, q in enumerate(ptrs if movable else [None]):
            v = int.from_bytes(d[q : q + 4], "big") - U.ptr_base(path) if movable else at
            if (path, v) in done:
                continue
            done.add((path, v))
            j = v + len(pre)
            while j < len(d) and d[j] != 0:
                j += 1
            kr = U.decode(d[v + len(pre) : j], inv)
            ed = "ED1" if path == "/ED.BIN" else "ED2"
            add(
                ed,
                "시스템메시지",
                rows_for_block(ed, "시스템메시지", f"{os.path.basename(path)}@0x{v:X}", kr, jp),
            )

    # ── 메뉴·HUD 고정폭 표
    for key, name, i, at, stride, jp, _kr in U.rows():
        path = dump_ui.FILES[key]
        if path not in cache:
            cache[path] = bytes(common.read_extent(mm, *files[path]))
        d = cache[path]
        raw = d[at : at + stride]
        z = raw.find(b"\0")
        raw = raw if z < 0 else raw[:z]
        kr = U.decode(raw, inv).rstrip(" ")
        ed = "ED1" if key == "ED" else "ED2"
        if kr:
            res[ed].append(
                (
                    "메뉴",
                    f"{name}[{i}]@0x{at:X}",
                    0,
                    kr,
                    f"{slot_w(kr):g}",
                    stride // 2,
                    1,
                    ed,
                    1,
                    "",
                    jp,
                    f"{slot_w(jp):g}",
                )
            )
            stats[ed]["메뉴"] = stats[ed].get("메뉴", 0) + 1
    mm.close()

    os.makedirs(a.out, exist_ok=True)
    head = [
        "부류",
        "열쇠",
        "줄번호",
        "줄",
        "폭",
        "한도폭",
        "한도줄",
        "편",
        "창",
        "변수",
        "원문줄",
        "원문폭",
    ]
    for ed, rs in res.items():
        with open(
            os.path.join(a.out, f"lines-{ed.lower()}.tsv"), "w", encoding="utf-8", newline=""
        ) as f:
            clean = lambda c: re.sub(r"[\r\n\v\f\u2028\u2029\t]", "⏎", str(c))  # noqa: E731
            f.write("\t".join(head) + "\n")
            for r in rs:
                f.write("\t".join(clean(c) for c in r) + "\n")
        print(ed, len(rs), "줄", stats[ed])
    json.dump(
        stats,
        open(os.path.join(a.out, "stats.json"), "w", encoding="utf-8"),
        ensure_ascii=False,
        indent=1,
    )


if __name__ == "__main__":
    main()
