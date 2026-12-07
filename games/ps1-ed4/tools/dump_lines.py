"""화면에 나가는 최종 줄 전량 덤프 — qa 개행 재검수 재료(마스터 12-04 「다른게임도 다시 검수해」).

    python3 tools/dump_lines.py <출력폴더>        # lines.tsv 를 쓴다

열(탭, 이 이름 그대로): 부류 · 열쇠 · 줄번호 · 줄 · 폭 · 한도폭 · 한도줄 · 원문
  · 대본(대사·내레이션·읽을거리) = **빌드가 쓰는 그 함수**(`script_kr.page_plan`)가 쪽마다 짠 조각 문안을 엔진이 접는 24칸 단위로 자른 줄.
    줄 글은 공백(전각 포함)을 지우지 않는다. 폭 = 글자 수(칸, 공백·부호 한 칸), 한도 = 24칸(조각 안 24칸째에서 엔진이 접음) · 쪽 3줄.
  · 설명(아이템·마법) = 실행파일 설명 표(0x705D4·0x6E250)의 구운 문안, 창 묶음은 원판 항목 표·줄 제어 표 그대로.
  · 의뢰 게시판 = `Board.final` (4줄 안 줄 + 서명 + 원판 오른쪽 맞춤 채움 공백 포함).
  · 메뉴·시스템 = 그 밖의 UI 문자열 한 줄씩.
원문 열 = 원판 같은 조각의 코드 수(칸 수) 또는 원판 줄 목록(게시판).
"""

import glob
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
import board_text as B
import build
import check_item_desc as CI
import common
import reinsert
import script_kr
import typeset

READ_WORDS = ("편지", "쪽지", "일기", "고문서", "두루마리", "비석", "비문", "안내판", "푯말", "현판", "쓰여", "적혀")


def script_rows(out):
    members = build.identity_gate({})
    rows_all = script_kr.load_all()
    n_win = 0
    for key, rows in rows_all.items():
        mem = members[key]
        texts, _ = script_kr.page_plan(mem, rows)
        segs = reinsert.member_segments(mem)
        for msg in typeset.windows(mem):
            for pg in msg:
                if not pg or any(i not in texts for i in pg if rows.get(i, {}).get("kr")):
                    continue
                n_win += 1
                body = " ".join(texts.get(i, "") for i in pg)
                cls = "읽을거리" if any(w in body for w in READ_WORDS) else "대본"
                ln = 0
                orig = "+".join(str(len(segs[i])) for i in pg)
                for i in pg:
                    t = texts.get(i, "")
                    for k in range(0, max(len(t), 1), typeset.COLS):
                        ln += 1
                        s = t[k : k + typeset.COLS]
                        out.append((cls, f"{key[0]}/{os.path.basename(key[1].replace(chr(92), chr(47)))}#{pg[0]}", ln, s, len(s), typeset.COLS, typeset.PAGE_LINES, f"코드 {orig}"))
    return n_win


def desc_rows(out):
    exe = bytes(common.read_file(common.EXE_PATH, common.orig_bin()))
    ls = dict(CI.lines(exe))
    groups = CI.groups(exe)
    seen = set()
    for g in groups:
        for n, i in enumerate(g, 1):
            seen.add(i)
            out.append(("설명(아이템)", f"항목표창@{g[0]}", n, ls[i], len(ls[i]), 24, len(g), f"표 줄 {i}"))
    for i, t in CI.lines(exe, CI.SPELL_BASE):
        if 4 <= i <= 32:
            out.append(("설명(마법)", f"마법표@{i}", 1, t, len(t), 24, 1, "한 줄 창 282px"))
    return len(groups)


def board_rows(out):
    b = B.Board()
    for q, a1, a2, _r in b.quests():
        t = b.final(q, a1, a2)
        out.append(("게시판", f"의뢰{q}", 0, b.slot(a1 - 1)[2], len(b.slot(a1 - 1)[2]), 10, 1, "목록 제목"))
        for k, x in enumerate(t):
            out.append(("게시판", f"의뢰{q}", k + 1 if k else 1, x, len(x), 16, 5, "요약" if k == 0 else "본문"))
    return len(b.quests())


def ui_rows(out, skip):
    import uitext

    orig = bytes(common.read_file(common.EXE_PATH, common.orig_bin()))
    jp_n = {o: len(s["codes"]) for o, s in uitext.sites(orig).items()}
    ui = json.load(open(os.path.join(HERE, "..", "ui_ed4.json"), encoding="utf-8"))["strings"]
    fr = json.load(open(os.path.join(HERE, "..", "ui_frag_ed4.json"), encoding="utf-8"))["rows"]
    n = 0
    for src in (ui, fr):
        for off, v in src.items():
            if "kr" not in v or int(off, 16) in skip:
                continue
            t = v["kr"]
            n += 1
            lim = jp_n.get(int(off, 16), v.get("n", 0) or 0)
            out.append(("메뉴·시스템", f"UI@{off}", 1, t, len(t), lim, 1, f"원판 코드 {lim}"))
    return n


def main():
    dst = sys.argv[1]
    os.makedirs(dst, exist_ok=True)
    out = []
    ns = script_rows(out)
    nd = desc_rows(out)
    nb = board_rows(out)
    # 설명·게시판 표 문자열은 위에서 다뤘으니 UI 줄 목록에서 뺀다(설명 표·의뢰 문자열 표 주소대)
    import exetab

    exe = bytes(common.read_file(common.EXE_PATH, common.orig_bin()))
    skip = set()
    for base in (CI.BASE, CI.SPELL_BASE):
        n = struct.unpack_from("<H", exe, base)[0] // 2
        ents = struct.unpack_from(f"<{n}H", exe, base)
        starts = {base + x for x in ents}
        for x in ents:
            skip |= {o for o, _c, _t in exetab.unit_at(exe, base + x, starts)}
    b = B.Board()
    for q, a1, a2, _r in b.quests():
        for k in range(-1, a2 + 1):
            skip.add(b.slot(a1 + k)[0])
    nu = ui_rows(out, skip)
    with open(os.path.join(dst, "lines.tsv"), "w", encoding="utf-8") as f:
        f.write("부류\t열쇠\t줄번호\t줄\t폭\t한도폭\t한도줄\t원문\n")
        for r in out:
            f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in r) + "\n")
    cnt = {}
    for r in out:
        cnt[r[0]] = cnt.get(r[0], 0) + 1
    members = build.identity_gate({})
    n_orig = 0
    for m in members.values():
        try:
            n_orig += sum(len(msg) for msg in typeset.windows(m))
        except (TypeError, KeyError, ValueError):
            pass  # 문자열 없는 이벤트 멤버(풀 규격)
    sha = sys.argv[2] if len(sys.argv) > 2 else "(미지정)"
    with open(os.path.join(dst, "README.md"), "w", encoding="utf-8") as f:
        f.write(f"""# ps1-ed4 lines.tsv — 화면에 나가는 최종 줄 (12-04, qa 개행 재검수 재료)

- 제품 롬 sha1: `{sha}` — 줄은 이 롬을 굽는 같은 코드·정본에서 뽑았다(대본 = `script_kr.page_plan` 쪽 조판 결과, 설명·UI = 정본 문안, 구운 되읽기 게이트 통과본). 옛 표·시험 문안 아님.
- 열: 부류·열쇠·줄번호·줄·폭·한도폭·한도줄·원문(탭). 줄 글은 공백(전각 포함)을 지우지 않았다.
- 한 롬에 이 한 편(ED4 『주홍빛 물방울』). 

## 분모 (원판 블록 수와 대조)
| 부류 | 화면 단위 | 수 | 줄 수 |
|---|---|---|---|
| 대본(대사·내레이션·읽을거리) | 창(쪽) — 원판 `typeset.windows` 쪽 수 {n_orig} 중 번역 조판된 쪽 | {ns} | {cnt.get('대본', 0) + cnt.get('읽을거리', 0)} (읽을거리 후보 {cnt.get('읽을거리', 0)}줄: 편지·쪽지·일기·고문서·비문·안내판 낱말이 든 쪽) |
| 설명(아이템) | 창 묶음(원판 항목 표 103항목·줄 제어 표 기준) | {nd} | {cnt.get('설명(아이템)', 0)} |
| 설명(마법) | 한 줄 창 | {cnt.get('설명(마법)', 0)} | {cnt.get('설명(마법)', 0)} |
| 알선소 게시판 | 의뢰 | {nb}/124 | {cnt.get('게시판', 0)} |
| 메뉴·시스템 | UI 문자열 한 줄씩(번역된 것) | {nu} | {nu} |

## 폭 세는 법·창 한도 (부류별)
- **대본**: 폭 = 글자 수(칸). 공백·부호도 한 칸이고 이 게임 대사창은 반각 훅이 서서 반각 글자(ASCII 부호·숫자 일부)는 화면에서 6px — `typeset.px_width` 가 픽셀로 세고, 줄 한도 = 24칸(288px), 쪽당 3줄. 엔진은 조각 안 24칸째에서 줄을 접고(낱말 인식 없음) 쪽이 차면 ▼.
- **설명(아이템)**: 한 줄 한도 24코드(25째에서 접힘), 창 하나의 글자 합 ≤ 63(4줄 창이 63글자째에서 끊김), 한도줄 열 = 그 창 묶음의 줄 수.
- **설명(마법)**: 한 줄 창, 한도 ≈ 25칸(282px = 24열×12−6; 공백도 12px, `.,!?` 만 6px), 줄바꿈 없음.
- **알선소 게시판**: 상세 창 줄 폭 16칸(192px, 공백·부호도 한 칸), 본문 최대 4줄 + 보상 줄(행 5), 목록 제목 10칸. 「게시판」 줄 중 앞의 공백은 원판의 오른쪽 맞춤 채움(0 워드 5~14개)이라 폭에 센다.
- **메뉴·시스템**: 한도폭 = 원판 같은 자리의 코드 수(칸). 가로 메뉴는 칸 수대로 그려지고, 반각 훅 대상 표는 표별.
- **숫자·이름 변수 자리**: 대본 정본에는 자리표시가 0건이다. 숫자는 원판 수 연산(0xEEEE 하위 상위)이 값의 자릿수만큼(1~5자리) 반각 폭으로 그리고, 연산 값은 원판 그대로(게이트 `check_reloc_refs` ③). 이름(화자·지명)은 글자 문자열이라 줄 글에 그대로 들어 있다.
""")
    print(f"대본 창 {ns} · 설명 창묶음 {nd} · 의뢰 {nb} · UI 줄 {nu}")
    print(cnt)


if __name__ == "__main__":
    main()
