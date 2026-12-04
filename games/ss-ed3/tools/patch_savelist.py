"""세이브/로드 목록(`LOAD FILE`) — **한글이 숫자보다 1px 낮게**(마스터 12-02 「파일목록 한글 1px 낮추기」, 「세이브 목록만」).

🔴 한글을 내리는 첫 안은 한글 글리프 밑 한 행(「없」의 받침 ㅄ)이 줄 높이(12행) 밖으로 나가 **잘렸다**(관리자 12-02 지적). ⇒ 한글은 그대로 두고 **반각(번호 `1,` · LV 숫자)을 1px 올린다** — 상대 차이는 같고(한글이 1px 낮음) 숫자 위쪽은 비어 있어 안 잘린다.

목록 줄 구조(0x06028xxx): 한 줄을 `DRAW`(0x060417AC) 두 번 — ① `번호, 이름` 문자열(첫 호출 풀 리터럴 `0x060284B4`) ② LV 숫자(풀 리터럴 `0x06028550`).
`DRAW` 는 글자마다 전각이면 `0x060414AC`(풀 리터럴 `0x060418A0`) · 반각이면 `0x06041258` 로 그린다 — 화면 줄 폭 `r6`(=64B) 이 곧 한 줄 높이.
⇒ ① 호출만 감싸 깃발을 켜고(`DRAW` 가 돌아오면 끈다 — PR 을 바꿔 끝에 끼어든다), 반각 글리프 함수 앞에 「깃발이 켜져 있으면 목적지 −= 줄 폭」 껍데기를 둔다.
   LV 숫자 호출은 x 오프셋을 −64B 해서 같이 올린다. 다른 창은 깃발이 꺼져 있어 안 바뀐다.
"""

import re
import struct

import codearea as CA
from subtitle_stub import Asm

BASE = 0x06004000
LIT_GEN = 0x0601F954  # GENSTR 의 DRAW 풀 리터럴(대상 이름 칸·말풍선 라벨)
LIT_NAME = 0x060284B4  # 이름 줄 DRAW 호출의 풀 리터럴(= DRAW)
LIT_CACHE = 0x06020104  # 창 문자열을 캐시 버퍼에 미리 그리는 함수의 DRAW 풀 리터럴
LIT_COUNT = 0x06028550  # 같은 함수의 둘째 DRAW(개수·LV 숫자) 풀 리터럴
LIT_FULL = 0x060418A0  # DRAW 안 **전각** 글리프 호출 풀 리터럴(= 0x060414AC)
DRAW, FULL = 0x060417AC, 0x060414AC
import os

#   🔴 세이브 목록 정렬 변형(마스터 12-02 「가 나 캡쳐로 비교」): `digits`(나: 번호·LV 숫자만 1px↑, 이름 그대로 — 원판과 행이 같다 · **제품 기본**, 마스터 12-02 「원판위치로 하자」) · `names`(가: 지명만 1px↓ — 시험용 `ED_SAVELIST_VARIANT=names`)
VARIANT = os.environ.get("ED_SAVELIST_VARIANT", "digits")
LIT_HALF = 0x060418A8  # DRAW 안 **반각** 글리프 호출 풀 리터럴(= 0x06041258)
HALF = 0x06041258
EMPTY_CODE = 0xFFFF9F4D  # 「없음」 줄 판별 — 이름 문자열 3번째 바이트 쌍이 내린 「없」 코드(9F4D, mov.w 부호 확장)면 빈 칸 줄. 🔴 12-03 실측: 이 문자열은 원문 `nothing` 열쇠가 아니라 **내린 판**으로 들어가 있다(9F4D)


def clear_row11(a, nbytes):
    """🔴 12-03 마스터 「바닥 1px 에 기본 글자 잔상」(나무방패·세이브 7번) — 글자를 한 줄 올려 그리면 글리프 12행이 칸의 −1~10행에 쓰이고 **12째 행(원 위치 11행)은 안 덮인다**: 앞서 그 칸에
    그려진 글자의 아랫행이 그대로 남아 화면 맨 아랫줄에 비친다(실화면: 올림 스텁을 꺼 보면 사라진다). 올리기 전에 원 위치 11행(`r4 + 11 × r6`)의 글리프 폭(`nbytes` 바이트, 4bpp)을 0 으로 지운다.
    r1·r2 만 쓴다(r4~r7 은 그대로)."""
    a.mov(2, 6)
    a.shll2(2)
    a.shll(2)  # ×8
    for _ in range(3):
        a.addr(2, 6)  # ×11
    a.addr(2, 4)  # r2 = r4 + 11 × r6
    a.movi(1, 0)
    for k in range(nbytes):
        a._e(0x2000 | (2 << 8) | (1 << 4))  # mov.b r1,@r2
        if k + 1 < nbytes:
            a.add(2, 1)


def build():
    org = CA.SAVL
    # 1 패스로 라벨 위치를 얻고, 2 패스에서 AFTER 값을 채운다
    def make(after):
        a = Asm(org + 12)
        #   🔴 이 DRAW 호출(`0x06028446`)은 **목록 줄 공용**이다 — 도구·무기·장식·장비·독서 목록 이름과 상태 창 라벨도 여기로 나온다(12-02 실측 PR=0x0602844A).
        #   ⇒ 문자열로 가른다: 「번호.」 로 시작하면 세이브 목록(이름만 1행↓ · 「없음」 줄은 그대로), 아니면 그 밖의 목록(한글 1행↑ — 원판 자리).
        a.movb_at(1, 6)  # r1 = 첫 바이트
        a.movi(3, 0x31)
        a.sub(1, 3)  # r1 -= '1'
        a.movi(3, 8)
        a.cmp_hs(1, 3)  # T = r1 >= 8 (부호 없음) → 1~8 번이 아님
        a.bt("raise")
        a.mov(1, 6)
        a.add(1, 1)
        a.movb_at(1, 1)  # r1 = 둘째 바이트
        #   번호 뒤 점 — 형식 문자열의 점은 전용 칸 0x7F 로 바꿔 부르지만(아래 `patch`), 기록 메뉴의 목록 줄은 보통 마침표(0x2E)로 온다(호출 시점 문자열 실측) — 둘 다 세이브 줄이다
        a.movi(3, 0x7F)
        a.cmp_eq(3, 1)
        a.bt("dot")
        a.movi(3, 0x2E)
        a.cmp_eq(3, 1)
        a.bf("raise")
        a.movl_pc(2, "DOT")  # 보통 마침표로 온 줄 — 전용 점 칸(0x7F, 2×2·원판 행)으로 바꿔 넘긴다: 타이틀 LOAD FILE 목록과 같은 점
        a.mov(1, 6)
        a.add(1, 1)
        a._e(0x2120)  # mov.b r2,@r1
        a.label("dot")
        a.mov(1, 6)
        a.add(1, 2)
        a.movw_at(1, 1)  # r1 = 이름 첫 글자 코드(번호·쉼표 뒤)
        a.movl_pc(2, "EMPTY")
        a.cmp_eq(2, 1)
        a.bf("lower")
        a.movi(3, 5 if VARIANT == "digits" else 3)  # 「없음」 줄 — 깃발 5: 번호 숫자(반각)·「없음」(내린 글리프) 둘 다 1px↑ = 지명과 같은 상대 위치(마스터 12-03 · 원판 「nothing」 도 번호보다 1px 위)
        a.bra("set")
        a.nop()
        a.label("lower")
        a.movi(3, 4 if VARIANT == "digits" else 1)
        a.bra("set")
        a.nop()
        a.label("raise")
        a.movi(3, 2)
        a.label("set")
        a.movl_pc(1, "MODE")
        a.movl_to(1, 3)  # 이 줄의 종류 — 개수 DRAW(stubC)가 읽는다
        a.movi(2, 3)
        a.cmp_eq(2, 3)
        a.bf("flag")
        a.movl_pc(1, "DRAW")
        a.jmp(1)
        a.nop()
        a.label("flag")
        a.movl_pc(1, "FLAG")
        a.movl_to(1, 3)
        a.movl_pc(1, "SAV")
        a._e(0x002A | (2 << 8))
        a.movl_to(1, 2)
        a.movl_pc(2, "AFTER")
        a._e(0x402A | (2 << 8))
        a.movl_pc(1, "DRAW")
        a.jmp(1)
        a.nop()
        a.label("after")
        a.movl_pc(1, "FLAG")
        a.movi(2, 0)
        a.movl_to(1, 2)
        a.movl_pc(1, "SAV")
        a.movl_at(1, 1)
        a.jmp(1)
        a.nop()
        a.label("stubC")  # 개수 DRAW(0x06028522 의 풀 리터럴): 세이브 목록이 아니면 한 줄 위로 — 원판 자리
        a.movl_pc(1, "MODE")
        a.movl_at(1, 1)
        a.movi(2, 2)
        a.cmp_eq(2, 1)
        #   🔴 12-03(마스터 「영문·숫자 가운데 정렬 되돌려보자」 시안2): 반각 숫자는 `ASCII.FON` 이 이미 원판 자리라 **개수·LV 숫자를 더 올리지 않는다**(예전엔 `ASCII_DY=1` 로 내린 걸 여기서 되올렸다).
        a.bra("cgo")
        a.nop()
        a.label("craise")
        a.add(4, -64)
        a.label("cgo")
        a.movl_pc(1, "DRAW")
        a.jmp(1)
        a.nop()
        #   🔴 상태 창 **숫자 도안** 13(문자열 0x0602489C~0x060248CC): 창이 열릴 때 캐시 버퍼에 미리 그리는 함수(DRAW 풀 0x06020104)의 도착 주소를 한 줄(= 이 호출의 폭 r5 바이트) 올린다.
        #   라벨은 문자열을 기본 글리프로 내보내 올렸다(`reinsert_sys.NORMAL_KEYS`). 숫자는 전역 ASCII 글리프라 이 호출 한정으로만 올린다.
        a.label("stubE")
        for k, (lo, hi) in enumerate((("RLO", "RHI"), ("RLO2", "RHI2"))):
            a.mov(1, 6)
            a.movl_pc(2, lo)
            a.cmp_hs(1, 2)  # T = r6 >= lo
            a.bf(f"enext{k}")
            a.movl_pc(2, hi)
            a.cmp_hs(2, 1)  # T = hi >= r6
            a.bf(f"enext{k}")
            a.sub(4, 5)  # r4 -= r5
            a.bra("ego")
            a.nop()
            a.label(f"enext{k}")
        a.label("ego")
        a.movl_pc(1, "DRAW")
        a.jmp(1)
        a.nop()
        #   전투 대상 이름 칸: GENSTR(0x0601F8E4)이 부르는 DRAW(풀 0x0601F954). 몬스터 이름은 내린 판 글리프라 칸 안 위 2 / 아래 1 인데 파티 이름(기본 판 — 파티 구조
        #   0x06094B48~, 이름은 +0x28 · 70B 간격)은 한 줄 위다 → 파티 이름만 한 줄 아래로(칸 그림 안쪽 14행 안이다). 같은 함수의 다른 호출(말풍선 라벨 등)은 문자열이 다른 곳이라 그대로
        a.label("stubF")
        a.mov(1, 6)
        a.movl_pc(2, "PLO")
        a.cmp_hs(1, 2)
        a.bf("fgo")
        a.movl_pc(2, "PHI")
        a.cmp_hs(2, 1)
        a.bf("fgo")
        a.addr(4, 5)  # r4 += r5 (줄 바이트 = 폭)
        a.label("fgo")
        a.movl_pc(1, "DRAW")
        a.jmp(1)
        a.nop()
        a.label("stubB")
        a.movl_pc(1, "FLAG")
        a.movl_at(1, 1)
        a.tst(1, 1)
        a.bt("go")
        if VARIANT == "digits":  # 깃발 2(그 밖의 목록)·5(빈 칸 「없음」)만 위로 — 세이브 이름(깃발 4)은 한글을 그대로 둔다
            a.movi(2, 2)
            a.cmp_eq(2, 1)
            a.bt("braise")
            a.movi(2, 5)
            a.cmp_eq(2, 1)
            a.bf("go")
            a.label("braise")
            clear_row11(a, 6)  # 올려 그리면 칸의 12째 행을 안 덮는다 — 낡은 아랫행(잔상)을 먼저 지운다
            a.sub(4, 6)
        else:
            a.movi(2, 1)
            a.cmp_eq(2, 1)  # T = (깃발 == 1) — 세이브 이름: 아래로
            a.bf("up")
            a.addr(4, 6)  # add r6,r4 — 전각(한글) 한 줄 아래로
            a.bra("go")
            a.nop()
            a.label("up")
            a.sub(4, 6)  # sub r6,r4 — 목록 이름·상태 라벨: 한 줄 위로(원판 자리)
        a.label("go")
        a.movl_pc(1, "FULL")
        a.jmp(1)
        a.nop()
        #   ㉯ 반각 글리프(번호 「1.」·LV 가 아닌 이름 줄 안의 ASCII) — 깃발 4(세이브 줄)이면 한 줄 위로
        a.label("stubH")
        a.movl_pc(1, "FLAG")
        a.movl_at(1, 1)
        a.movi(2, 4)
        a.cmp_eq(2, 1)
        a.bt("hraise")
        a.movi(2, 5)
        a.cmp_eq(2, 1)
        a.bf("hgo")
        a.label("hraise")
        clear_row11(a, 3)
        a.sub(4, 6)
        a.label("hgo")
        a.movl_pc(1, "HALF")
        a.jmp(1)
        a.nop()
        blob, _ = a.resolve({"RLO": 0x0602489C, "RHI": 0x060248CF, "RLO2": 0x06028CB8, "RHI2": 0x06028CBF, "DOT": 0x7F, "PLO": 0x06094B48, "PHI": 0x06094D77, "FLAG": org, "SAV": org + 4, "MODE": org + 8, "AFTER": after, "DRAW": DRAW, "FULL": FULL, "HALF": HALF, "EMPTY": EMPTY_CODE})
        return a, blob

    a, _ = make(0)
    after, stub_b, stub_c = a.lbl["after"], a.lbl["stubB"], a.lbl["stubC"]
    a, blob = make(after)
    blob = struct.pack(">III", 0, 0, 0) + blob
    assert len(blob) <= CA.SAVL_ROOM, (len(blob), CA.SAVL_ROOM)
    return org + 12, stub_b, stub_c, a.lbl['stubE'], a.lbl['stubF'], a.lbl['stubH'], blob


def patch(data):
    out = bytearray(data)
    stub_a, stub_b, stub_c, stub_e, stub_f, stub_h, blob = build()
    for lit, orig in ((LIT_NAME, DRAW), (LIT_COUNT, DRAW), (LIT_FULL, FULL), (LIT_CACHE, DRAW), (LIT_GEN, DRAW), (LIT_HALF, HALF)):
        o = lit - BASE
        assert out[o : o + 4] == struct.pack(">I", orig), f"{lit:#x} 가 예상과 다르다"
    CA.put(out, BASE, CA.SAVL, blob)
    out[LIT_NAME - BASE : LIT_NAME - BASE + 4] = struct.pack(">I", stub_a)
    out[LIT_FULL - BASE : LIT_FULL - BASE + 4] = struct.pack(">I", stub_b)
    out[LIT_COUNT - BASE : LIT_COUNT - BASE + 4] = struct.pack(">I", stub_c)
    #   🔴 반각 글리프 올림(`stub_h` — 번호·이름 줄 안 ASCII)과 상태 창 숫자 도안 올림(`stub_e`)도 같은 이유로 **걸지 않는다**(12-03 시안2). 스텁 코드는 남겨 두되 리터럴을 안 돌린다.
    out[LIT_GEN - BASE : LIT_GEN - BASE + 4] = struct.pack(">I", stub_f)  # 대상 이름 칸 — 몬스터·파티 이름 모두 위 2 / 아래 1(마스터 12-04, 장 제목·말풍선과 같은 규칙)
    #   🔴 12-03 마스터 「원판과 숫자와 마침표가 다른것 같은데」 — 번호 뒤 점을 원판 2×2 마침표 칸(0x7F, `build_font.bake_punct`)으로: 형식 문자열 `%c.%s`·`%c.없음` 의 점 둘
    hits = [m for m in re.finditer(rb"%c\.", bytes(out))]
    assert len(hits) == 2, [hex(m.start()) for m in hits]  # 목록 줄 형식 둘뿐이어야 한다(다른 `%c.` 가 생기면 멈춘다)
    for m in hits:
        out[m.start() + 2] = 0x7F
    return bytes(out)
