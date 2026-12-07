"""아이템 설명 표(실행파일 0x705D4, 234줄) 검사 — 화면에서만 틀리는 세 가지(12-03 설명 검수 실측).

① 줄 길이 ≤ 24 코드 — 설명창 엔진이 25째 글자에서 줄을 접는다(「…쓸 수 없습/니다.」 낱말 속 접힘).
② 한 창에 뜨는 줄 묶음의 글자 합 ≤ 63 — 창 하나가 그리는 글자 수에 한도가 있어(4줄 창이 63글자째에서 끊김, 실측) 넘치면 **맨 끝 글자(마침표·낱말 끝)가 잘린다**
   (「…사라진다」 끝 「.」 실종, 「…효과가」 로 끊김).
④ 루게이 편지 설명창 12줄 = 대본 편지 본문 두 곳(AT02100·AT02200C — 머리글자 암호).
③ 「의뢰인:」「배달처:」「명:」 라벨 콜론 뒤 한 칸 띄움(줄마다 있고 없고가 갈렸다).
묶음은 원판 실행파일의 설명 항목 표(0x80081B50, 103항목 — 아이템·퀘스트 변수·플래그·시작 줄)와 줄 제어 표(0x80081E88)에서 읽는다 — 줄 번호는 설명 표 항목 번호.

    python3 tools/check_item_desc.py
"""

import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common
import exetab

BASE = 0x705D4
MAX_LINE = 24
MAX_WINDOW = 63
SPELL_BASE = 0x6E250
SPELL_PX = 282
ENT_RAM, COL_RAM, N_ENT = 0x80081B50, 0x80081E88, 0x67  # 설명 항목 표(8B: 아이템·변수값·플래그 비트·시작 줄) · 줄 제어 표(1B: 0xFF 끝 · 하위 4비트 1 줄 이음 · 2 쪽 넘김)


def groups(exe):
    """한 창(쪽)에 같이 뜨는 줄 묶음 — 항목 표의 시작 줄부터 제어 표가 0xFF 가 될 때까지, 쪽 넘김(하위 4비트 2)에서 끊는다."""
    off = lambda ram: ram - 0x80010000 + 0x800  # noqa: E731
    col = off(COL_RAM)
    out = set()
    for i in range(N_ENT):
        start = struct.unpack_from("<H", exe, off(ENT_RAM) + 8 * i + 6)[0]
        page, k = [], start
        while k < 234:
            page.append(k)
            c = exe[col + k]
            if c == 0xFF:
                break
            if c & 0xF == 2:
                out.add(tuple(page))
                page = []
            k += 1
        if page:
            out.add(tuple(page))
    return sorted(out)



def lines(exe=None, base=BASE):
    exe = exe or bytes(common.read_file(common.EXE_PATH, common.orig_bin()))
    n = struct.unpack_from("<H", exe, base)[0] // 2
    ents = struct.unpack_from(f"<{n}H", exe, base)
    starts = {base + x for x in ents}
    kr = {}
    for d, key in ((json.load(open(os.path.join(HERE, "..", "ui_frag_ed4.json"), encoding="utf-8"))["rows"], None),
                   (json.load(open(os.path.join(HERE, "..", "ui_ed4.json"), encoding="utf-8"))["strings"], None)):
        for k, v in d.items():
            if "kr" in v:
                kr[int(k, 16)] = v["kr"]
    out = []
    for i, x in enumerate(ents):
        pcs = exetab.unit_at(exe, base + x, starts)
        out.append((i, "".join(kr.get(o, "") for o, _c, _t in pcs)))
    return out


def main():
    exe = bytes(common.read_file(common.EXE_PATH, common.orig_bin()))
    GROUPS = groups(exe)
    ls = lines(exe)
    bad = []
    for i, t in ls:
        if len(t) > MAX_LINE:
            bad.append(f"줄 {i}: {len(t)}코드 > {MAX_LINE} — {t}")
        if re.search(r"(의뢰인|배달처|명):\S", t):
            bad.append(f"줄 {i}: 라벨 콜론 뒤 공백 없음 — {t}")
    txt = dict(ls)
    for g in GROUPS:
        tot = sum(len(txt[i]) for i in g)
        if tot > MAX_WINDOW:
            bad.append(f"줄 묶음 {g}: 글자 합 {tot} > {MAX_WINDOW} — 창이 끝 글자를 자른다")
    # ④ 루게이 편지 — 설명창 12줄(줄 83~94)은 대본 편지 본문(AT02100 조각 136~147)과 같은 글이어야 한다(머리글자 세로 읽기 암호 — 게임 대사가 읽기를 시킨다, 마스터 12-03)
    for mem, base0 in (("A_SC000.DAT__AT02100.BIN.json", 136), ("A_SC000.DAT__AT02200C.BIN.json", 60)):  # 같은 편지 세 곳 — 설명창 · 오울 대사 · 정보상 대사
        sp = os.path.join(HERE, "..", "script", mem)
        if os.path.exists(sp):
            seg = json.load(open(sp, encoding="utf-8"))["segments"]
            for k in range(12):
                want = seg[str(base0 + k)]["kr"]
                if txt[83 + k].strip() != want.strip():
                    bad.append(f"줄 {83 + k}: 대본 편지({mem[14:-9]} {base0 + k})와 다르다 — 「{txt[83 + k]}」 ≠ 「{want}」 (암호 머리글자가 깨진다)")
    # ⑤ 퍼즐 쪽지(줄 224~227) — 기아 정보상 대사(CT02000M 39·40)와 같은 숫자·글자(숫자 짝 암호 — 한글로 풀려야 한다, 마스터 12-03)
    sp = os.path.join(HERE, "..", "script", "C_SC200.DAT__CT02000M.BIN.json")
    if os.path.exists(sp):
        seg = json.load(open(sp, encoding="utf-8"))["segments"]
        letters = txt[225].replace(" ", "")  # 숫자 줄(224)은 원판 그대로라 정본 키가 없다
        if letters != seg["40"]["kr"].replace(" ", ""):
            bad.append(f"줄 225 쪽지 글자 「{letters}」 ≠ 정보상 대사 「{seg['40']['kr']}」")
    # ⑥ 마법 설명(표 0x6E250 줄 4~32) — 한 줄 창이라 줄바꿈 없이 282px(24열×12−6) 에서 **잘린다**(「…완전히」 로 끝나던 줄 25, 실화면 12-03). 마침표·쉼표·!·? 6px · 공백은 12px(이 창은 반각 훅 밖)
    px = lambda s: sum(6 if c in ".,!?" else 12 for c in s)  # noqa: E731 — 공백은 반각이 아니라 12px(실측 12-03: 공백 6px 로 쟀더니 한 줄이 더 잘렸다)
    for i, t in lines(exe, SPELL_BASE):
        if 4 <= i <= 32 and i not in (20, 21) and px(t) > SPELL_PX:
            bad.append(f"마법 설명 줄 {i}: {px(t)}px > {SPELL_PX} — 창이 끝을 자른다 — {t}")
    for b in bad:
        print("🔴", b)
    print(f"아이템 설명 {len(ls)}줄 · 묶음 {len(GROUPS)} · 어긋남 {len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
