"""책 검사기 — 원판 JP 책 파일과 우리 빌드의 책 파일을 **측정**해 쪽(줄)마다 통과/실패를 낸다(마스터 12-03 「책검사 이런식이면 처음부터」).

    python3 games/ss-ed3/tools/book_audit.py --kr <빌드 Disc1 .bin> --out <폴더>      # audit.tsv · summary.md
    python3 games/ss-ed3/tools/book_audit.py --kr <...> --control                      # 양성 대조만(일부러 1칸 민 줄을 잡나)

측정(눈이 아니라 수치):
  ① 가운데 — 원판에서 앞 여백 ≥2 인 **한 줄 문단**(제목쪽·「제N권」·지명 목록)의 **잉크 가운데(또는 오른쪽 끝) px** 를 원판 줄과 견준다. 허용 ±4px(칸 단위 한계).
  ② 글자 간격 — 한 낱말 안 **이웃 한글 글자 잉크 틈(px)**. 원판 가나·한자 이웃 틈의 94% 가 ≤3px 라 **>3px 면 실패**(벌어짐).
  ③ 문단 꼴 — 원판의 줄 구조와 같은 꼴인가: 원판 빈 줄(스페이서)은 빈 줄 그대로 · 원판 첫 줄이 닫는 따옴표로 끝나면 우리 첫 줄도 닫는 따옴표로 끝나야 한다 · 앞 여백 ≥2 줄은 우리도 앞 여백이 있다.
  ④ 잘림·넘침 — 줄 바이트가 칸(원판 줄 바이트)과 같고 전각 짝이 맞는가. (쪽 넘김 ▶·화면 잘림은 실화면 순회가 잰다)
측정기 검증: 화면 실측과 대조(책08 제목쪽 원판 237.0 · 옛 우리 줄 240.5·236.5·228.5 ↔ 계산 ≤0.5px) + `--control`(양성 대조).
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import itertools

import book as B
import book_center as BC
import book_layout as P
import common as C
import font as F
import hangul_map as H
import strtab as S

IND = B.INDENT
TOL_CENTER = 4.0
MAX_GAP = 3
CLOSERS = ("』", "」", "｣")


def kr_decoder():
    """책 줄 바이트 → 글자. 책 글리프 칸은 **SJIS 코드 → 칸 번호 → 음절**로 바로 푼다(코덱에 없는 구역의 칸이 많다)."""
    by_code = {bytes(F.sjis_of_index(i)): ch for ch, i in H.load_book().items()}

    def dec(raw):
        out = []
        for i in range(0, len(raw) - 1, 2):
            two = bytes(raw[i : i + 2])
            if two in by_code:
                out.append(by_code[two])
                continue
            try:
                out.append(two.decode("shift_jis"))
            except UnicodeDecodeError:
                out.append(two.decode("cp932", "replace"))
        return "".join(out)

    return dec


def uniform_page(flat, n):
    """한 줄 걸러 쓴 쪽(빈 줄이 줄 간격인 쪽)인가 — 앞뒤로 「글·빈·글·빈」이 이어지면 그렇다."""
    lo = max(n - 4, 0)
    seg = flat[lo : n + 5]
    blanks = sum(1 for x in seg if not x)
    return blanks >= len(seg) // 2


def files(kr_bin):
    jp = C.open_disc(1)
    kr = C.Disc(kr_bin, user_off=C.USER_OFF)
    return jp, kr


def lines_of(disc, stem):
    """`(파일 bytes, 쪽 목록, 쪽별 줄 bytes)`"""
    fs = {n: (l, s) for n, l, s in disc.files()}
    b = disc.read_extent(*fs[f"/SYSTEM/{stem}.BIN"])
    pgs = P.pages(b)
    return b, pgs, [P.lines(b, g) for g in pgs]


def audit(kr_bin, shift_control=False):
    """빌드 이미지의 책 파일이 **재삽입기 산출과 바이트까지 같은지** 먼저 보고(같으면 배치 계획 = 롬에 든 줄), 그 줄들을 잰다."""
    import reinsert_book as R

    jpd, krd = files(kr_bin)
    hg = H.load_book()
    dec = kr_decoder()
    rows = []
    with jpd, krd:
        jfs = {n: (l, s) for n, l, s in jpd.files()}
        kfs = {n: (l, s) for n, l, s in krd.files()}
        for i in range(40):
            stem = f"BOOK{i:02d}"
            nm = f"/SYSTEM/{stem}.BIN"
            tbl = R.table(stem)
            if nm not in jfs or not tbl:
                continue
            jb = jpd.read_extent(*jfs[nm])
            kb = krd.read_extent(*kfs[nm])
            want = R.patch(jb, stem, tbl, hg)[0]
            #   책 그림·표지 패치가 같은 파일의 다른 구역을 고치므로 **글 구역**(첫 쪽 표 ~ 마지막 쪽 끝)과 머리만 견준다
            jpg = P.pages(jb)
            lo, hi = jpg[0]["at"], jpg[-1]["end"]
            same = kb[lo:hi] == want[lo:hi] and kb[:lo] == want[:lo]
            rows.append(
                (
                    stem,
                    "-",
                    "④롬=재삽입 산출",
                    "같음",
                    "같음" if same else "다름",
                    "통과" if same else "실패",
                )
            )
            kpg = P.pages(kb)
            #   ③ 문장 한가운데 빈 줄 · 서술 끝에 붙은 대사 첫머리 — **롬의 줄만 보고** 잰다(줄 번호가 아니라 글 내용 기준, qa 12-03 C2·C5·C6)
            flat = [dec(l).strip(IND) for g in kpg for l in P.lines(kb, g)]
            jflat = [S.text_of(l).strip(IND) for g in jpg for l in P.lines(jb, g)]
            #   원판에서 k 번째 빈 줄 앞 줄이 문장 끝이 아니면(시·한 줄 걸러 쓴 쪽) 우리도 그 꼴이어도 된다 — 빈 줄 차례로 짝짓는다
            jb_mid = [
                bool(jflat[n_ - 1]) and jflat[n_ - 1][-1] not in "。！？…・』＞】〜）"
                for n_, t in enumerate(jflat)
                if not t and n_ > 0
            ]
            kb_n = 0
            for n_, t in enumerate(flat):
                if not t and n_ > 0:
                    jmid = jb_mid[kb_n] if kb_n < len(jb_mid) else False
                    kb_n += 1
                    if n_ < len(flat) - 1 and flat[n_ - 1] and flat[n_ + 1]:
                        prev = flat[n_ - 1]
                        okb = (
                            prev[-1] in "．！？…｣＞】〜＇）"
                            or BC.width(prev) <= 8
                            or uniform_page(flat, n_)
                        )
                        verdict = (
                            "통과"
                            if okb
                            else ("통과(원판도 문장 가운데 빈 줄)" if jmid else "실패")
                        )
                        rows.append(
                            (
                                stem,
                                f"줄{n_}",
                                "③빈 줄 앞이 문장 끝",
                                "문장 끝·표제",
                                prev[-8:],
                                verdict,
                            )
                        )
                for m_ in re.finditer("[．！？…｣](｢|【|＜)", t):
                    rest = t[m_.end() :]
                    close = min((rest.find(c) for c in "｣】＞" if c in rest), default=-1)
                    #   닫는 따옴표 바로 뒤가 한글(조사)이면 낱말 인용(「은단검」은 …)이다 — 대사·표제가 아니다
                    if close >= 0 and close + 1 < len(rest) and "가" <= rest[close + 1] <= "힣":
                        continue
                    rows.append(
                        (
                            stem,
                            f"줄{n_}",
                            "③대사·표제 새 줄",
                            "새 줄에서 시작",
                            t[max(m_.start() - 4, 0) : m_.end() + 4],
                            "실패",
                        )
                    )
            if not same:
                continue

            #   ③ 빈 줄 — 원판 빈 줄(전각 공백뿐인 줄)은 우리도 빈 줄(마스터 12-03 「책은 원본이 빈줄이면 같이 맞추자」). 글 줄 사이에 놓인 차례까지 견준다:
            #     빈 줄을 `/`, 글 줄 묶음을 `T` 로 줄여 쓴 꼴이 같아야 한다(글 줄 수는 달라도 된다)
            def shape(buf, pgl):
                out = ""
                for g in pgl:
                    for l in P.lines(buf, g):
                        c = "/" if not l.replace(b"\x81\x40", b"") else "T"
                        if c == "/" or not out.endswith("T"):
                            out += c
                return out

            sj, sk = shape(jb, jpg), shape(kb, kpg)
            rows.append(
                (
                    stem,
                    "-",
                    "③빈 줄",
                    f"빈 줄 {sj.count('/')}",
                    f"빈 줄 {sk.count('/')}",
                    "통과" if sj == sk else "실패",
                )
            )
            for n, g in enumerate(kpg):
                ls = P.lines(kb, g)
                okn = len(ls) <= R.PAGE_LINES
                rows.append(
                    (
                        stem,
                        f"쪽{n}",
                        "④쪽 줄 수",
                        f"≤{R.PAGE_LINES}",
                        len(ls),
                        "통과" if okn else "실패",
                    )
                )
                for k, l in enumerate(ls):
                    wd = BC.width(dec(l).rstrip(IND))
                    okw = wd <= 13 and len(l) % 2 == 0
                    rows.append(
                        (
                            stem,
                            f"쪽{n}줄{k}",
                            "④줄폭",
                            "≤12칸(끝 부호 걸친 줄 13)",
                            wd,
                            "통과" if okw else "실패",
                        )
                    )
            for pi, _at, jrows, krows, ktext in R.LAYOUTS.get(stem, ()):
                # ② 글자 간격
                for k, t in enumerate(krows):
                    for w in t.split(IND):
                        for a, b in itertools.pairwise(w):
                            if "가" <= a <= "힣" and "가" <= b <= "힣":
                                sa, sb = BC._kr_span(a), BC._kr_span(b)
                                gap = (8 + sb[0]) - sa[1] - 1
                                rows.append(
                                    (
                                        stem,
                                        f"문단{pi}줄{k}",
                                        "②간격",
                                        f"≤{MAX_GAP}",
                                        f"{a}{b}={gap}px",
                                        "통과" if gap <= MAX_GAP else "실패",
                                    )
                                )
                jp0 = jrows[0]
                lead = len(jp0) - len(jp0.lstrip(IND))
                ink = len(jp0.strip(IND))
                # ① 가운데(원판에서 앞 여백 ≥2 인 한 줄 문단)
                title = jp0.strip(IND).startswith("＜") and jp0.strip(IND).endswith("＞")
                if len(jrows) == 1 and (lead >= 2 or title) and ink:
                    wantpx = BC.ink_px(jp0.rstrip(IND), "jp")
                    kline = krows[0].rstrip(IND)
                    if shift_control:
                        kline = IND + kline
                    got = BC.ink_px(kline, "kr")
                    if wantpx and got:
                        right = lead + ink >= BC.PAGE_COLS and not title
                        err = (
                            (got[1] - wantpx[1])
                            if right
                            else ((got[0] + got[1]) - (wantpx[0] + wantpx[1])) / 2
                        )
                        verdict = "통과" if abs(err) <= TOL_CENTER else f"실패({err:+.1f}px)"
                        if abs(err) > TOL_CENTER:
                            klead = len(kline) - len(kline.lstrip(IND))
                            if (err < 0 and got[1] + BC.ADV > BC.PAGE_PX - 1) or (
                                err > 0 and klead == 0
                            ):
                                verdict = f"한도({err:+.1f}px — 줄이 쪽 폭을 채워 더 못 민다)"
                        rows.append(
                            (
                                stem,
                                f"문단{pi}",
                                "①가운데" + ("(끝맞춤)" if right else ""),
                                f"{(wantpx[0] + wantpx[1]) / 2}",
                                f"{(got[0] + got[1]) / 2}",
                                verdict,
                            )
                        )
                # ③ 문단 꼴 — 읽기 불편한 배치만 실패로: 대사 끝줄에 서술이 딸림 · 낱말 중간 개행 · 한 글자만 남은 줄 · 빈 줄
                if (
                    len(jrows) >= 2
                    and jp0.rstrip(IND).endswith(CLOSERS[:2])
                    and any(c in "".join(krows) for c in "｣」")
                ):
                    #   닫는 따옴표가 든 첫 줄이 그 따옴표로 끝나야 한다(대사가 길어 두 줄에 걸치는 건 괜찮다 — 서술이 딸려 붙지만 않으면)
                    qrow = next(t for t in krows if any(c in t for c in "｣」"))
                    ok3 = qrow.rstrip(IND).endswith(CLOSERS)
                    rows.append(
                        (
                            stem,
                            f"문단{pi}",
                            "③대사줄",
                            "닫는 따옴표 줄은 따옴표로 끝",
                            qrow[:12],
                            "통과" if ok3 else "실패",
                        )
                    )
                cuts = B.word_cuts(ktext, krows) if len(krows) > 1 else 0
                rows.append(
                    (stem, f"문단{pi}", "③낱말 중간 개행", 0, cuts, "통과" if cuts == 0 else "실패")
                )
                #   어절 하나가 2자 이하(부호 빼고)로 홀로 남은 줄 — 문단 첫 줄·한 줄 문단은 뺀다(관리자 12-03 「때，」)
                lone = [
                    k
                    for k, t in enumerate(krows)
                    if k > 0
                    and ktext.count("|") + 1 != len(krows)
                    and IND not in t.strip(IND)
                    and 0 < len("".join(c for c in t if c not in "．，…！？｣」＇）" + IND)) <= 2
                ]
                rows.append(
                    (
                        stem,
                        f"문단{pi}",
                        "③홀로 남은 짧은 줄",
                        0,
                        len(lone),
                        "통과" if not lone else "실패",
                    )
                )
                if len(krows) != len(jrows):
                    rows.append(
                        (
                            stem,
                            f"문단{pi}",
                            "③줄 수",
                            len(jrows),
                            len(krows),
                            "통과(개행 허용 — 칸 부족)"
                            if len(krows) > len(jrows)
                            else "통과(줄 줄임 — 어절 채움)",
                        )
                    )
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kr", required=True)
    ap.add_argument("--out")
    ap.add_argument("--control", action="store_true")
    a = ap.parse_args()
    if a.control:
        good = audit(a.kr)
        bad = audit(a.kr, shift_control=True)
        g = sum(1 for r in good if r[2].startswith("①") and not str(r[5]).startswith("통과"))
        b = sum(1 for r in bad if r[2].startswith("①") and not str(r[5]).startswith("통과"))
        print(
            f"양성 대조: ①가운데 실패 — 그대로 {g} · 일부러 한 칸 민 판 {b} (민 판이 훨씬 많아야 한다)"
        )
        return
    rows = audit(a.kr)
    import collections

    cnt = collections.Counter()
    for r in rows:
        cnt[
            (
                r[2],
                "통과"
                if str(r[5]).startswith("통과")
                else ("한도" if str(r[5]).startswith("한도") else "실패"),
            )
        ] += 1
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "audit.tsv"), "w", encoding="utf-8") as f:
            f.write("책\t줄/문단\t항목\t원판값\tKR값\t판정\n")
            for r in rows:
                f.write("\t".join(str(x) for x in r) + "\n")
        with open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8") as f:
            f.write("| 항목 | 통과 | 한도(이유 기재) | 실패 |\n|---|---|---|---|\n")
            f.writelines(
                f"| {k} | {cnt[(k, '통과')]} | {cnt[(k, '한도')]} | {cnt[(k, '실패')]} |\n"
                for k in sorted({k for k, _ in cnt})
            )
    for k in sorted({k for k, _ in cnt}):
        print(k, "통과", cnt[(k, "통과")], "한도", cnt[(k, "한도")], "실패", cnt[(k, "실패")])


if __name__ == "__main__":
    main()
