"""ED1 기타 메뉴 「디버그」 창 — 스텁 어셈블리 생성기 (patch_debug_menu.py 가 부른다).

설계(11-27): 기타 서브메뉴의 선택 분기(0x06042434)를 스텁으로 돌린다. 행 0~3 은 옛 점프표와 같은 곳으로 보내고,
행 4(디버그)는 `dbg_tick` 을 **매 프레임** 부른다(엔진이 깊이 3 에서 행 분기를 매 프레임 다시 돌기 때문). 틱이 패드를 직접 읽어
(엣지) 창을 그리고·토글하고·닫는다. 엔진 하이라이트는 커서 변수(구조체 +1·+14)를 따라가므로 그 변수만 맞춰 준다.
"""

import re

import josa
import patch_debug_qa as Q
import sh2


class QAsm(Q.QAsm):
    """디버그 창이 더 쓰는 명령."""

    def _not(self, s, d):
        self.emit(0x6007 | (sh2._n(d) << 8) | (sh2._n(s) << 4))

    def _mov_w(self, s, d):
        if d.startswith("@") and not d.startswith("@("):  # mov.w Rm,@Rn
            return self.emit(0x2001 | (sh2._n(d[1:]) << 8) | (sh2._n(s) << 4))
        return super()._mov_w(s, d)

    def _bsr(self, lab):
        self.fix.append((len(self.out), "bsr", lab))
        self.emit(0xB000)

    def _shlr16(self, d):
        self.emit(0x4029 | (sh2._n(d) << 8))

    def _shll(self, d):
        self.emit(0x4000 | (sh2._n(d) << 8))

    def _shll2(self, d):
        self.emit(0x4008 | (sh2._n(d) << 8))

    def _mov_b(self, s, d):
        if s.startswith("@(") and not s.startswith("@(r0,") and d == "r0":  # mov.b @(disp,Rm),r0
            disp, rm = s[2:-1].split(",")
            v = int(disp, 0)
            assert 0 <= v <= 15
            return self.emit(0x8400 | (sh2._n(rm) << 4) | v)
        return super()._mov_b(s, d)

    def _mov_l(self, s, d):
        if (
            s.startswith("@(") and not s.endswith(",pc)") and not s.startswith("@(r0,")
        ):  # mov.l @(disp,Rm),Rn
            disp, rm = s[2:-1].split(",")
            v = int(disp, 0)
            assert v % 4 == 0 and 0 <= v <= 60
            return self.emit(0x5000 | (sh2._n(d) << 8) | (sh2._n(rm) << 4) | (v // 4))
        if d.startswith("@(") and not d.startswith("@(r0,"):  # mov.l Rm,@(disp,Rn)
            disp, rn = d[2:-1].split(",")
            v = int(disp, 0)
            assert v % 4 == 0 and 0 <= v <= 60
            return self.emit(0x1000 | (sh2._n(rn) << 8) | (sh2._n(s) << 4) | (v // 4))
        return super()._mov_l(s, d)


def assemble(lines, base):
    a = QAsm()
    pend = []
    for ln in lines:
        ln = re.sub(r";.*$", "", ln).strip()
        if not ln:
            continue
        if ln.endswith(":"):
            a.label(ln[:-1])
        elif ln.startswith(".bytes"):  # 자료 바이트(코드 뒤 풀 앞에 두는 번호표 따위) — 짝수 길이로 놓는다
            hx = ln.split(None, 1)[1]
            a.out += bytes.fromhex(hx) + (b"\0" if len(hx) % 4 else b"")
        elif ln.startswith(".long"):
            _, name, val = ln.split(None, 2)
            pend.append((name, int(val, 0)))
        else:
            a.op(ln)
    for name, val in pend:
        a.long(name, val)
    code, body = a.link(base)
    return code, body, a.labels


def kr(s):
    """문안 → 글자코드(한글 2B · ASCII 1B) + NUL."""
    sc = josa.slot_codes()
    def one(c):
        if c.isascii():
            return bytes([ord(c)])
        if "\uff21" <= c <= "\uff3a":  # 전각 라틴(ＯＮ·ＯＦＦ·ＵＰ) — 시스템 창과 같은 SJIS 0x8260~ (마스터 11-28 「ON/OFF/UP 은 전각」)
            return (0x8260 + ord(c) - 0xFF21).to_bytes(2, "big")
        return sc[c].to_bytes(2, "big")

    return b"".join(one(c) for c in s) + b"\x00"


# ── 게임별 주소(ED.BIN = ED1 · ED2.BIN = ED2) ────────────────────────────────
# ED2 는 ED1 과 같은 코드가 위치만 다르다 — 11-28 함수 단위로 디스어셈블 대조(그리기 +−0x21F74 · 확인 +0x10EF4 · 선택 +0x1094C · 명령 매핑 +0x10F54 ·
# 명령 루프 +0x10EA0 · 개발용 구역 −0x11284). **다른 건 하나**: 선택 분기의 「창을 닫으며 깊이를 직접 돌렸다」 표지 레지스터(ED1 r11 · ED2 r13).
ADDR = {
    "/ED.BIN": dict(  # noqa: C408
        TEXT=0x0607D160,  # 글자 그리기(x, y, 문자열, 스타일 0x90, 스택 0x91) — 그리기 함수 0x06079CB4 와 같은 호출꼴
        WINDRAW=0x0607ADF0,  # 창(타일) 그리기(x, y, w, h) 타일 단위
        ERASE=0x0607C1BC,  # 창 지우기(글자 비트맵 + 타일) — 엔진이 취소할 때 부르는 것과 같다
        SUBDRAW=0x06079CB4,  # 기타 서브메뉴 그리기
        BASE=0x060B89E0,  # 메뉴 상태 구조체(+1·+14 커서 · +6 깊이)
        CMDEND=0x06042D82,
        C10=0x06042D28,  # 깊이 3 명령 매핑의 옛 목적지(끝 · 명령 10 · 8 · 1)
        R01=0x0604244C,
        DEF=0x060424B8,  # 옛 선택 분기 목적지
        ORIG12=0x060785A8,  # 명령 12 의 원래 처리기(풀 0x06040D88 의 원본 값 — 「사용」 아이템이 쓴다)
        HLW=0x06077B9A,  # 하이라이트 종류 1 의 폭 상수 `mov #10,r8`(0xE80A) — 창이 열려 있는 동안 13 으로(상자가 값 칸까지)
        HLK=0x06080C40,  # `mov #2,r4`(하이라이트 종류 2) — 기타 서브메뉴 갈래의 delay slot
        EXPT=0x06068FD0,  # 레벨별 다음 레벨 필요 누적 경험치 표(u32 42칸: 20·40·56·78·108…) — 11-27 정적 탐색
        POOL=0x06079D34,  # 그리기 함수 풀 — 줄 문자열 표 포인터
        POOL2=0x06080F54,  # 위쪽 라벨이 읽는 표 포인터(표 − 10)
        TABADDR=0x06074BA4,  # 기타 서브메뉴 줄 문자열 표(그리기 함수·위쪽 라벨이 읽는다)
        CF6=0x06041776,
        CFNO=0x06041B06,
        HUDG=0x06079664,
        HUDALL=0x060790EC,  # 필드 HUD 전체 다시 그리기(틀 0x06079124 + 소지금 + 지명) — 창을 지운 뒤 가려졌던 HUD 칸을 복구한다
        BAG=0x060BC490,  # 소지품 번호 바이트 20칸
        LVUP=0x06069464,  # 파티원 한 명 레벨업(r4 = 번호 0~3)
        LREC=0x060B8820,  # 파티 레코드(108B × 4) — 레벨업 함수는 작업 사본 LWORK 를 고친다(복사 들어갔다 나옴)
        LWORK=0x060B8CA0,
        LVCAP=40,
        WING=78,  # 워프의 날개(0x4E) — 쓰면 원판 워프 목록이 뜬다(방문 깃발 전부 켠 뒤)
        WALK=0x0602B430,  # 걷기 함수(필드 상태 0 처리기 0x0602D90E 가 부른다)
        HERO12=0x060B8A0C,  # 주인공 걷기 프레임 번호(걷기 함수가 호출마다 기본↔+16 으로 뒤집는다)
        PADPTR=0x0609CA1C,
        EVFLG=0x060ACA0D,  # 자동 이동·이벤트 걷기 중 = 1 (엔진의 조우 억제 판정 함수 0x0602D4C4 가 읽는다) — 고속 감싸개가 이 동안은 둘째 걸음을 건너뛴다
        PLACES=0x060AC762,  # 장소 이름표(14B 칸 × 번호 0~47)
        ACA05=0x060ACA05,  # 워프 목적지 장소 번호(0xFF = 없음) — 필드 상태 0 처리기가 받아 월드맵 장면으로 간다
        NAMES=0x060BE470,  # 아이템 이름표(32B × 번호, 앞 16B = 이름)
        IMAX=116,  # 아이템 번호 최대(이름표 117칸 0~116)
        OBJORIG=0x0603DCBC,
        OBJTAB=0x060BC5A0,
        WALLORIG=0x0602A9F4,  # 타일 충돌 해소기 원래 함수
        OFFX=0x060BF690,  # 맵 크기(카메라 한계에 쓰는 워드): 가로 시작·가로 칸 수·세로 시작·세로 칸 수 — 한 칸 8
        MAPW=0x060BF408,
        OFFY=0x060BF692,
        MAPH=0x060BF40A,
        OPEN=0x06074BD8, TAB=0x06074BA4,  # 디버그 창 상태·줄 표(patch_debug_menu.GAMES 와 같아야 한다 — 거기서 단언)
        TTLFN=0x0607A158, ROOTP=0x06080F50, ROOTQ=0x06080C84, ROOTO=0x060AC35E,  # 엔진이 왼쪽 위 제목에 쓰는 루트 라벨 표 포인터 리터럴(= 하이라이트 서브표 풀 −4)과 그 원래 값
        HLFN=0x06077AD8,  # 하이라이트 상자 그리기(r4 종류, r5 줄(0 기준), r6 1) — 엔진이 0x06080C38 에서 부르는 것
        FLAG="r11",
    ),
    "/ED2.BIN": dict(  # noqa: C408
        TEXT=0x06064554,
        WINDRAW=0x06058E08,
        ERASE=0x0605A1D0,
        SUBDRAW=0x06057D40,
        BASE=0x0609E3D0,
        CMDEND=0x06053CE2,
        C10=0x06053C7C,
        R01=0x06053398,
        DEF=0x06053404,
        ORIG12=0x0605B58C,
        HLW=0x0605AC62,
        HLK=0x0605C498,
        EXPT=0x0604324C,
        POOL=0x06057DC0,
        POOL2=0x0605C794,
        TABADDR=0x06063920,
        CF6=0x0605266A,
        CFNO=0x060529FA,
        HUDG=0x06057688,
        HUDALL=0x06057124,
        BAG=0x0609ECF0,
        LVUP=0x060436EC,
        LREC=0x0609E210,  # 파티 레코드(+2 = 레벨) — 작업 사본은 0x0609E690
        LWORK=0x0609E690,
        LVCAP=97,
        WING=45,
        WALK=0x0604F340,
        HERO12=0x0609E3FC,
        PADPTR=0x06082718,
        EVFLG=0x06091F3D,  # ED1 0x060ACA0D 의 짝(ACA05 + 8, 같은 자리 — NPC 자동 걷기 중 1, 끝나면 0 — 실측 11-30)
        PLACES=0x06091F41,
        ACA05=0x06091F35,
        NAMES=0x0609F870,
        IMAX=119,  # ED2 이름표 120칸(0~119) — 100 으로 잘려 있어 뒤쪽 주문책이 안 나왔다(12-02 마스터 「주문책이 프람·이그나·휼·사크타스 4개뿐」)
        OBJORIG=0x0602EE1C,
        OBJTAB=0x0609EE00,
        WALLORIG=0x0604E904,
        OFFX=0x060A0A90,
        MAPW=0x060A0880,
        OFFY=0x060A0A92,
        MAPH=0x060A0882,
        OPEN=0x06063954, TAB=0x06063920,
        TTLFN=0x060581E4, ROOTP=0x0605C790, ROOTQ=0x0605C4DC, ROOTO=0x06091932,
        HLFN=0x0605ABA0,
        FLAG="r13",
    ),
}
LOAD_BASE = 0x06028000
VAL_X = 188  # 값 열 시작 — ON/OFF 같은 x 에서 시작(마스터 11-27 「시작 맞춤」)

WIN = {"x": 11, "y": 2, "w": 16, "h": 13}  # 타일 — 시스템 창과 같은 크기(0x06079F04: 11,2,16,11 — HUD 를 조금 덮는다, 마스터 11-28)
SUB = {"x": 12, "y": 2, "w": 6, "h": 9}  # 기타 서브메뉴(5줄)
TEXT_X = 96
ROW_Y0 = 24
ROW_DY = 15

ROWS = [
    ("고속이동", "toggle", "speed_sites"),
    ("벽통과", "toggle", "wall_sites"),
    ("전투없음", "toggle", "enc_sites"),
    ("경험치 증가", "act", "exp"),
    ("소지금 1만 증가", "act", "gold"),
    ("워프", "act", "warp"),
    ("아이템", "act", "item"),
]


def _call(a, fn_label, regs):
    """`regs` = {r4: 즉치|라벨...} 로 인자를 놓고 부른다. 즉치는 -128..127 만."""
    for r, v in regs.items():
        a(f"mov #{v},{r}")
    a(f"mov.l @(L_{fn_label},pc),r0")
    a("jsr @r0")
    a("nop")


def stage_src(c, g):
    """스텁 어셈블리 줄 — (1) 깊이 3 명령 매핑 훅 `dbg_cmd`(행 4 → 명령 12) · (2) 명령 12 처리기 `dbg_tick`(r4 = 엔진의 버튼 코드:
    1 위 · 2 아래 · 16 확인 · 32 취소) · 그리기 · 값 · 동작 · 닫기. 줄 표(`ROWTAB`)로 돌려 코드를 줄인다.
    r0~r7 만 쓴다. 루프 카운터가 필요하면 r8~r9 를 저장해 쓴다."""
    N = len(ROWS)
    L = []
    a = L.append
    # ── 처리기(매 프레임, r4 = 버튼 코드) ──
    a("tk_go:")  # 들어올 때 r5 = 열림 구조체 · pr 저장됨(머리 `dbg_tick` 은 맨 끝 — 풀 가까이)
    a("tst r4,r4")
    a("bf armed_ok")
    a("mov #1,r0")
    a("mov.b r0,@(3,r5)  ; 키를 뗀 호출(코드 0) — 확인 키 재무장")
    a("armed_ok:")
    a("mov.b @r5,r0")
    a("tst r0,r0")
    a("bf ticking")
    a("mov #1,r0")
    a("mov.b r0,@r5  ; 열림")
    a("mov.b r0,@(1,r5)  ; 커서 = 1")
    a("mov.l @(L_BASE,pc),r1")
    a("mov.b r0,@(1,r1)")
    a("mov.b r0,@(14,r1)  ; 엔진 커서(하이라이트) = 1")
    a("mov.l @(L_TAB,pc),r2")
    a("add #50,r2")
    a("mov #-1,r3")
    a("mov.b r3,@r2  ; 지난 줄 = 없음(상자 지움 기준)")
    a("mov.l @(L_DRAW,pc),r0")
    a("jsr @r0")
    a("nop")
    a("lds.l @r15+,pr")
    a("rts")
    a("mov #0,r0")
    a("ticking:")
    a("mov.b @(2,r5),r0")
    a("tst r0,r0")
    a("bt tk_main")
    a("mov r4,r0")
    a("cmp/eq #16,r0")
    a("bt tk_main  ; 확인은 아래 무장 처리를 거쳐 동작(dbg_act)으로")
    a("add #100,r4  ; 목록 모드: 위·아래 = 101·102 → 별도 조각")
    a("mov.l @(L_ITEMX,pc),r0")
    a("jsr @r0")
    a("nop")
    a("bra tick_done")
    a("nop")
    a("tk_main:")
    a("mov r4,r0")
    a("cmp/eq #1,r0")
    a("bf not_u")
    a("mov.b @(1,r5),r0")
    a("extu.b r0,r7  ; 커서(1 기준)")
    a("mov #1,r0")
    a("cmp/hi r0,r7")
    a("bf tick_done")
    a("add #-1,r7")
    a("bra set_cur")
    a("nop")
    a("not_u:")
    a("cmp/eq #2,r0")
    a("bf not_d")
    a("mov.b @(1,r5),r0")
    a("extu.b r0,r7")
    a(f"mov #{N},r0")
    a("cmp/hs r0,r7")
    a("bt tick_done")
    a("add #1,r7")
    a("bra set_cur")
    a("nop")
    a("not_d:")
    a("cmp/eq #16,r0")
    a("bf tick_done")
    # 확인은 **눌린 순간**만 — 키를 뗀 호출(코드 0)이 한 번 있어야 다시 무장된다(키를 누른 채면 한 번만)
    a("mov.b @(3,r5),r0")
    a("tst r0,r0")
    a("bt tick_done  ; 무장 안 됨(누른 채)")
    a("mov #0,r0")
    a("mov.b r0,@(3,r5)")
    a("mov.b @(1,r5),r0")
    a("extu.b r0,r4  ; 커서(1 기준)")
    a("mov.l @(L_ACT,pc),r0")
    a("jsr @r0")
    a("nop")
    a("bra tick_done  ; 창 틀은 다시 그리지 않는다(마스터 11-29) — 토글 값 잔상은 값 문자열 끝 공백으로 막았다")
    a("nop")
    a("set_cur:")
    a("mov.l @(L_OPEN,pc),r5")
    a("mov r7,r0")
    a("mov.b r0,@(1,r5)  ; 커서(1 기준) — 고른 줄 상자는 엔진이 매 프레임 dbg_hl 로 그린다(원판 커서)")
    a("mov #5,r2")
    a("cmp/gt r2,r0")
    a("bf cl_ok")
    a("mov r2,r0  ; 엔진 커서는 5 까지(엔진 줄 표 한계) — 내 커서는 7 까지")
    a("cl_ok:")
    a("mov.l @(L_BASE,pc),r1")
    a("mov.b r0,@(1,r1)")
    a("add #14,r1")
    a("mov.b r0,@r1")
    a("tick_done:")
    a("lds.l @r15+,pr")
    a("rts")
    a("mov #0,r0  ; 엔진이 처리기 뒤 구조체 +2 에 쓰는 값 = 처리기 반환 r0(원판 `mov #1,r1` 자리를 `mov r0,r1` 으로 바꿨다 — r1 은 그 사이 엔진이 주소로 덮어 써서 처리기가 r1 에 남긴 값은 못 쓴다, 12-01 마스터 「창 제목·커서」) — 내 창은 0(깊이 3 의 루트 쪽 넓은 하이라이트 끔), 원래 처리기는 1(아래 tk_orig)")
    # ── 줄 문자열 표 교체(r4 = 새 표 주소) — 엔진이 그리기·위쪽 라벨에 풀 값을 따라 표[커서] 를 그린다 ──
    a("dbg_tab:")
    a("mov.l @(L_POOL,pc),r1")
    a("mov.l r4,@r1")
    a("add #-10,r4")
    a("mov.l @(L_POOL2,pc),r1")
    a("rts")
    a("mov.l r4,@r1")
    # ── 열기: 서브메뉴를 지우고 내 창과 줄을 그린다 ──
    a("dbg_draw:")
    a("sts.l pr,@-r15")
    a("mov.l r8,@-r15")
    a("mov.l r9,@-r15")
    a("mov.l @(L_HLON,pc),r0")
    a("mov.l @(L_HLK,pc),r1")
    a(
        "mov.w r0,@r1  ; 엔진 하이라이트 종류 2(폭 56px) → 1(x 93~185) — 창이 열려 있는 동안만(닫을 때 되돌림)"
    )
    a("mov.l @(L_HLWON,pc),r0")
    a("mov.l @(L_HLW,pc),r1")
    a("mov.w r0,@r1  ; 종류 1 상자 폭 10 → 13 칸(값 칸 ON/OFF 까지 — 다른 메뉴 커서처럼 줄 전체, 마스터 11-30) — 닫을 때 되돌림")
    a("mov.l @(L_TITLES,pc),r4")
    a("bsr dbg_tab")
    a("nop")
    a(f"mov #{SUB['x']},r4")
    a(f"mov #{SUB['y']},r5")
    a(f"mov #{SUB['w']},r6")
    a(f"mov #{SUB['h']},r7")
    a("mov.l @(L_ERASE,pc),r0")
    a("jsr @r0")
    a("nop")
    a("dbg_paint:")
    a(f"mov #{WIN['x']},r4")
    a(f"mov #{WIN['y']},r5")
    a(f"mov #{WIN['w']},r6")
    a(f"mov #{WIN['h']},r7")
    a("mov.l @(L_WINDRAW,pc),r0")
    a("jsr @r0")
    a("nop")
    a("dbg_rows:")
    a("mov.l @(L_ROWTAB,pc),r8  ; 줄 표(줄당 label ptr, 사이트 표 ptr)")
    a("mov #0,r9  ; 줄 번호")
    a("dl:")
    a("mov #-111,r0")
    a("mov.l r0,@-r15  ; 스택 인자 0x91")
    a("mov #-112,r7")
    a("mov r9,r2")
    a("bsr rowy")
    a("nop")
    a("mov.l @r8,r6  ; label")
    a("mov.l @(L_TEXT,pc),r0")
    a("jsr @r0")
    a(f"mov #{TEXT_X},r4")
    a("add #4,r15")
    a("mov r9,r4")
    a("mov.l @(L_VAL,pc),r0")
    a("jsr @r0")
    a("nop")
    a("add #8,r8")
    a("add #1,r9")
    a(f"mov #{N},r0")
    a("cmp/eq r0,r9")
    a("bf dl")
    a("mov.l @r15+,r9")
    a("mov.l @r15+,r8")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    # ── 줄 글자·값만 다시 쓴다(창 틀 그대로 — 아이템 목록에서 줄 화면으로 돌아갈 때) ──
    a("dbg_paintx:")
    a("sts.l pr,@-r15")
    a("mov.l r8,@-r15")
    a("mov.l r9,@-r15")
    a("bra dbg_paint")
    a("nop")
    a("dbg_rowsx:")
    a("sts.l pr,@-r15")
    a("mov.l r8,@-r15")
    a("mov.l r9,@-r15")
    a("bra dbg_rows")
    a("nop")
    # ── 값 그리기(r4 = 줄 번호 0 기준 — 토글 줄만, 사이트 표 ptr 이 0 이면 건너뜀) ──
    a(f"rowy:  ; r2 = 줄(0 기준) → r5 = y = {ROW_Y0} + {ROW_DY}*줄")
    a(f"mov #{ROW_Y0},r5")
    a("rl:")
    a("tst r2,r2")
    a("bt rend")
    a(f"add #{ROW_DY},r5")
    a("add #-1,r2")
    a("bra rl")
    a("nop")
    a("rend:")
    a("rts")
    a("nop")
    a("dbg_val:")
    a("sts.l pr,@-r15")
    a("mov.l @(L_ROWTAB,pc),r1")
    a("mov r4,r0")
    a("shll2 r0")
    a("shll r0")
    a("add r0,r1  ; ROWTAB + 8*줄")
    a("mov.l @(4,r1),r1  ; 사이트 표")
    a("tst r1,r1")
    a("bt vend")
    a("mov.l @(4,r1),r2  ; 첫 항목(k<<24 | 주소)")
    a("shll8 r2")
    a("shlr8 r2")
    a("mov.l @(L_06,pc),r0")
    a("or r0,r2  ; 첫 사이트 주소")
    a("mov.b @r2,r2")
    a("extu.b r2,r2")
    a("mov.l @r1,r3  ; 원본 바이트")
    a("cmp/eq r3,r2")
    a("bt voff")
    a("mov.l @(L_ON,pc),r6")
    a("bra vd")
    a("nop")
    a("voff:")
    a("mov.l @(L_OFF,pc),r6")
    a("vd:")
    a("mov r4,r2")
    a("bsr rowy")
    a("nop")
    a("mov #-111,r0")
    a("mov.l r0,@-r15")
    a("mov #-112,r7")
    a(f"mov #{VAL_X - 256},r4")
    a("extu.b r4,r4")
    a("mov.l @(L_TEXT,pc),r0")
    a("jsr @r0")
    a("nop")
    a("add #4,r15")
    a("vend:")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    # ── 동작(r4 = 커서 1 기준) ──
    a("dbg_act:")
    a("sts.l pr,@-r15")
    a("mov.l @(L_OPEN,pc),r1")
    a("mov.b @(2,r1),r0")
    a("tst r0,r0")
    a("bt act_m")
    a("mov #116,r4  ; 목록 모드 확인 = 고른 아이템 1개 지급")
    a("mov.l @(L_ITEMX,pc),r1")
    a("jsr @r1")
    a("nop")
    a("bra actend")
    a("nop")
    a("act_m:")
    a("mov r4,r0")
    a("cmp/eq #4,r0")
    a("bt act_exp")
    a("cmp/eq #5,r0")
    a("bt act_gold")
    a("cmp/eq #6,r0")
    a("bf act_i")
    a("mov.l @(L_FLAGS,pc),r1  ; 워프 줄 = 방문 깃발 전부 켬(원판 워프 목록이 전부 뜬다)")
    a(f"mov #{c.get('warp_n', 50)},r5")
    a("mov #1,r2")
    a("wl:")
    a("mov.b r2,@r1")
    a("add #1,r1")
    a("add #-1,r5")
    a("tst r5,r5")
    a("bf wl")
    a("mov #6,r4  ; 날개 지급(별도 조각)")
    a("mov.l @(L_ITEMX,pc),r1")
    a("jsr @r1")
    a("nop")
    a("bra actend")
    a("nop")
    a("act_i:")
    a("mov #5,r1")
    a("cmp/gt r1,r0")
    a("bf act_nx")
    a("mov.l @(L_ITEMX,pc),r1  ; 워프·아이템 줄 = 앞쪽 구역 뒤쪽 별도 조각(풀 도달 거리 때문). r4 = 줄")
    a("jsr @r1")
    a("nop")
    a("bra actend")
    a("nop")
    a("act_nx:")
    # 토글 줄(1~3): 사이트 표를 돈다
    a("mov.l @(L_ROWTAB,pc),r1")
    a("add #-1,r4")
    a("mov r4,r0")
    a("shll2 r0")
    a("shll r0")
    a("add r0,r1")
    a("mov.l @(4,r1),r5  ; 사이트 표: [원본 바이트] (k<<24 | 주소 하위 24비트)* 0")
    a("add #4,r5")
    a("tl:")
    a("mov.l @r5+,r3")
    a("tst r3,r3")
    a("bt tdone")
    a("mov r3,r1")
    a("shll8 r1")
    a("shlr8 r1")
    a("mov.l @(L_06,pc),r0")
    a("or r0,r1  ; 주소")
    a("shlr16 r3")
    a("shlr8 r3  ; k (0~255)")
    a("mov.b @r1,r2")
    a("sub r2,r3")
    a("mov.b r3,@r1")
    a("bra tl")
    a("nop")
    a("tdone:")
    a("mov.l @(L_VAL,pc),r0")
    a("jsr @r0")
    a("nop")
    a("bra actend")
    a("nop")
    a("act_exp:")
    a("mov.l @(L_XEXP,pc),r1  ; 경험치 UP = 다음 레벨 문턱까지만 채운다(STAT 꼬리 조각 — 레벨업은 다음 전투에서, 마스터 11-29)")
    a("jsr @r1")
    a("nop")
    a("mov.l @(L_HUDALL,pc),r0  ; HUD 파티 칸 다시 그리기(EP 즉시 반영) — 창을 덮으므로 창을 다시 칠한다")
    a("jsr @r0")
    a("nop")
    a("bsr dbg_paintx")
    a("nop")
    a("bra actend")
    a("nop")
    a("act_gold:")
    a("mov.l @(L_GOLD,pc),r1")
    a("mov.l @r1,r2")
    a("mov.l @(L_AGOLD,pc),r3")
    a("add r3,r2")
    a("mov.l @(L_GCAP,pc),r4")
    a("cmp/hi r4,r2")
    a("bf gold_ok  ; 상한(99,999,999 — 엔진이 HUD 에 쓰는 8자리) 넘치면 상한으로 자른다(마스터 11-28 PS1 IV 사례)")
    a("mov r4,r2")
    a("gold_ok:")
    a("mov.l r2,@r1")
    a("mov.l @(L_HUDG,pc),r0  ; 필드 HUD 소지금 다시 그리기(0x06079664)")
    a("jsr @r0")
    a("nop")
    a("actend:")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    # ── 닫기: 내 창을 지우고 서브메뉴로 돌아간다 ──
    a("dbg_close:")
    a("sts.l pr,@-r15")
    a("mov.l @(L_HLOFF,pc),r0")
    a("mov.l @(L_HLK,pc),r1")
    a("mov.w r0,@r1  ; 하이라이트 종류 되돌림")
    a("mov.l @(L_HLWOFF,pc),r0")
    a("mov.l @(L_HLW,pc),r1")
    a("mov.w r0,@r1  ; 상자 폭 되돌림")
    a("mov.l @(L_TAB,pc),r4")
    a("bsr dbg_tab")
    a("nop")
    a("mov.l @(L_OPEN,pc),r4")
    a("mov #0,r0")
    a("mov.b r0,@r4")
    a("add #-1,r4")
    a("mov.b r0,@r4  ; 명령 12 표지 해제")
    a("add #2,r4")
    a("mov #1,r0")
    a("mov.b r0,@r4  ; 창 커서 = 1 — 지난번 줄이 남으면 다시 열 때 엔진이 옛 줄 자리에 커서 상자를 그려 잔상이 남는다(마스터 12-02 「디버그 열면 커서 잔상」: 커서를 옮기고 닫았다 다시 열면 재현)")
    a(f"mov #{WIN['x']},r4")
    a(f"mov #{WIN['y']},r5")
    a(f"mov #{WIN['w']},r6")
    a(f"mov #{WIN['h']},r7")
    a("mov.l @(L_ERASE,pc),r0")
    a("jsr @r0")
    a("nop")
    a("mov.l @(L_BASE,pc),r1")
    a("mov #2,r0")
    a("mov.b r0,@(6,r1)  ; 깊이 = 2(서브메뉴)")
    a("mov #5,r0")
    a("mov.b r0,@(1,r1)")
    a("add #14,r1")
    a("mov.b r0,@r1  ; 커서 = 디버그 줄")
    a("mov.l @(L_OPEN,pc),r1")
    a("mov.b @(2,r1),r0")
    a("cmp/eq #64,r0")
    a("bf cl_sd")
    a("mov #0,r0")
    a("mov.b r0,@(2,r1)")
    a(f"mov #{SUB['x']},r4  ; 워프로 닫을 땐 서브메뉴를 다시 그리지 않고 지운다(메뉴가 통째로 닫힌다)")
    a(f"mov #{SUB['y']},r5")
    a(f"mov #{SUB['w']},r6")
    a(f"mov #{SUB['h']},r7")
    a("mov.l @(L_ERASE,pc),r0")
    a("jsr @r0")
    a("nop")
    a("bra cl_hud")
    a("nop")
    a("cl_sd:")
    a("mov.l @(L_SUBDRAW,pc),r0")
    a("jsr @r0")
    a("nop")
    a("cl_hud:")
    a("mov.l @(L_HUDALL,pc),r0  ; 창이 덮었던 HUD 첫 칸 복구(마스터 11-29 「HUD 첫 칸 이름 잘림」)")
    a("jsr @r0")
    a("nop")
    a("cl_end:")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    # ── 선택 분기 훅(0x06042434 에서 jmp) — r1 = 행(0 기준). 엔진은 깊이 3 에서 **취소 키**를 이 분기로 처리한다(11-27 실측:
    #    확인은 명령 매핑 쪽, 취소만 여기로 온다). 창이 열려 있으면 취소 = 닫기. ──
    a("dbg_sel:")
    a("mov.l @(L_OPEN,pc),r2")
    a("mov.b @r2,r0")
    a("tst r0,r0")
    a("bt s_norm")
    a("mov.b @(2,r2),r0")
    a("tst r0,r0")
    a("bt s_close")
    a("sts.l pr,@-r15")
    a("mov #120,r4  ; 목록 모드 취소 = 목록만 닫고 줄 화면으로")
    a("mov.l @(L_ITEMX,pc),r0")
    a("jsr @r0")
    a("nop")
    a("lds.l @r15+,pr")
    a(f"mov #1,{g['FLAG']}")
    a("bra to_def")
    a("nop")
    a("s_close:")
    a("sts.l pr,@-r15")
    a("mov.l @(L_CLOSE,pc),r0")
    a("jsr @r0")
    a("nop")
    a("lds.l @r15+,pr")
    a(f"mov #1,{g['FLAG']}  ; 창을 닫으며 깊이를 직접 2 로 돌렸다 — 엔진이 1 로 덮지 않게")
    a("bra to_def")
    a("nop")
    a("s_norm:")
    a("mov r1,r0")
    a("mov #3,r2")
    a("cmp/hi r2,r1")
    a("bt to_def")
    a("cmp/eq #3,r0")
    a("bt row3")
    a("cmp/eq #2,r0")
    a("bt row2")
    a("mov.l @(L_R01,pc),r0")
    a("jmp @r0")
    a("nop")
    a("row2:")
    a("mov.l @(L_R01,pc),r0")
    a("add #58,r0  ; R2 = R01 + 0x3A")
    a("jmp @r0")
    a("nop")
    a("row3:")
    a("mov.l @(L_R01,pc),r0")
    a("add #88,r0  ; R3 = R01 + 0x58")
    a("jmp @r0")
    a("nop")
    a("to_def:")
    a("mov.l @(L_DEF,pc),r0")
    a("jmp @r0")
    a("nop")
    # ── 확인 분기 훅(0x06041768 에서 jmp) — r2 = 커서(1 기준). 창이 열려 있으면 엔진의 확인 처리를 막고, 행 4(디버그)는 행 3(전투설정)의
    #    확인 처리를 탄다(깊이만 3 으로 올리고 명령 12 가 이어받는다). 나머지는 옛 점프표(0x06041776~)로 돌아간다. ──
    a("dbg_conf:")
    a("mov.l @(L_OPEN,pc),r0")
    a("mov.b @r0,r0")
    a("tst r0,r0")
    a("bf cf_no")
    a("add #-1,r2")
    a("mov #4,r1")
    a("cmp/hi r1,r2")
    a("bt cf_no")
    a("mov r2,r0")
    a("cmp/eq #4,r0")
    a("bf cf_ok")
    a("mov #3,r2")
    a("cf_ok:")
    a("mov r2,r1")
    a("mov.l @(L_CF6,pc),r0")
    a("jmp @r0")
    a("nop")
    a("cf_no:")
    a("mov.l @(L_CFNO,pc),r0")
    a("jmp @r0")
    a("nop")
    # ── 명령 매핑 훅(0x06042D10 에서 jmp) — r2 = 행(0 기준) ──
    a("dbg_cmd:")
    a("mov.l @(L_OPEN,pc),r0")
    a("mov.b @r0,r0")
    a("tst r0,r0")
    a("bf is12  ; 창이 열려 있으면 어느 줄이든 명령 12(커서가 줄 따라 움직여도 처리기가 유지된다)")
    a("mov r2,r0")
    a("cmp/eq #4,r0")
    a("bf not4")
    a("mov.l @(L_OPEN,pc),r3")
    a("mov #1,r0")
    a("add #-1,r3")
    a("mov.b r0,@r3  ; 디버그 줄이 매핑한 명령 12 — 표지(원래 처리기와 가른다). r3 은 바로 아래에서 12 로 덮인다")
    a("is12:")
    a("mov #12,r3")
    a("mov.l @(L_C10,pc),r0")
    a(f"add #{g['CMDEND'] - g['C10']},r0  ; CMDEND = C10 + 상수(ED1 0x5A · ED2 0x66)")
    a("jmp @r0")
    a("nop")
    a("not4:")
    a("cmp/eq #2,r0")
    a("bt c8")
    a("cmp/eq #3,r0")
    a("bt c1")
    a("mov.l @(L_C10,pc),r0")
    a("jmp @r0")
    a("nop")
    a("c8:")
    a("bra cgo")
    a("mov #4,r1  ; C8 = C10 + 4")
    a("c1:")
    a("mov #8,r1  ; C1 = C10 + 8")
    a("cgo:")
    a("mov.l @(L_C10,pc),r0")
    a("add r1,r0")
    a("jmp @r0")
    a("nop")
    # ── 명령 12 처리기 머리 — 🔴 명령 12 는 엔진이 요슈아의 거울·눈 같은 「사용」 아이템에도 쓴다(마스터 11-30: 쓰면 디버그 창이 뜨고 커서가 먹통).
    #    기타 메뉴의 디버그 줄이 매핑한 때만(표지 = 열림 −1, `dbg_cmd` 가 세움 · `dbg_close` 가 지움) 내 처리기, 아니면 원래 처리기로 ──
    a("dbg_tick:")
    a("mov.l @(L_OPEN,pc),r0  ; ⚠ r0 만 쓴다 — r5 를 건드리면 원래 처리기(요슈아의 거울)가 인자를 잘못 받아 매 프레임 커서 상자를 다시 그린다(12-01 마스터: 미니맵 위로 상자)")
    a("add #-1,r0")
    a("mov.b @r0,r0")
    a("tst r0,r0")
    a("bt tk_orig")
    a("mov.l @(L_OPEN,pc),r5")
    a("bra tk_go")
    a("sts.l pr,@-r15")
    a("tk_orig:")
    a("sts.l pr,@-r15")
    a("mov.l @(L_ORIG12,pc),r0")
    a("jsr @r0")
    a("nop")
    a("lds.l @r15+,pr")
    a("rts")
    a("mov #1,r0  ; 원판 값 그대로 — 요슈아의 거울·눈 처리기가 깊이 3 에서 기대하는 +2 = 1(12-01 마스터: 0 이면 커서 상자가 매 프레임 미니맵 위로 다시 그려짐)")
    return L


def exp_src(g):
    """경험치 증가 — 파티원마다 EP 를 **문턱 하나씩 쌓아 올린다**(누를 때마다 한 레벨 몫, 5번 = 다음 전투 뒤 5레벨 — 원판 전투 뒤 처리가 레벨업을 반복한다, 마스터 12-02. 처음엔 11-29 「다음 레벨까지만」). 문턱 = 레벨별 필요 경험치 표(u32)의 앞 `레벨`칸 합.
    표는 42칸(레벨 42 까지) — 그 위 레벨과 빈 칸(레벨 0)은 건드리지 않는다. STAT 꼬리에 놓는다."""
    L = []
    a = L.append
    a("x_exp:")
    a("mov.l r8,@-r15")
    a("mov.l r9,@-r15")
    a("mov.l @(L_LREC,pc),r8")
    a("mov #4,r9")
    a("xe_l:")
    a("mov.b @(2,r8),r0  ; 레벨 0 = 빈 칸(건드리지 않음). 레벨이 표(42칸)보다 높으면 EP 가 이미 표 합보다 커서 아래 비교가 아무것도 안 쓴다(ED2 Lv90 실측)")
    a("tst r0,r0")
    a("bt xe_n")
    a("mov.l @(L_EXPT,pc),r2")
    a("mov #0,r1")
    a("mov #42,r6")
    a("mov.l @(28,r8),r5  ; 현재 EP")
    a("xe_c:")
    a("mov.l @r2+,r4")
    a("add r4,r1  ; 표 앞 칸부터 누적 합(= 레벨 j 에서 j+1 로 가는 문턱)")
    a("cmp/hi r5,r1  ; 합 > EP 인 첫 문턱까지 올린다 — 누를 때마다 한 레벨 몫씩 쌓인다(전투 뒤 원판이 레벨업 루프로 한꺼번에 처리, 마스터 12-02)")
    a("bt xe_set")
    a("add #-1,r6")
    a("tst r6,r6")
    a("bf xe_c")
    a("bra xe_n  ; 표 끝(42칸)을 넘으면 그대로")
    a("nop")
    a("xe_set:")
    a("mov.l r1,@(28,r8)")
    a("xe_n:")
    a("mov #108,r0")
    a("add r0,r8")
    a("add #-1,r9")
    a("tst r9,r9")
    a("bf xe_l")
    a("mov.l @r15+,r9")
    a("mov.l @r15+,r8")
    a("rts")
    a("nop")
    return L


_PLSEQ = [0]


def _pl_sel(a):
    """r3 = 장소 번호표 포인터 — 장 바이트(CHAP)가 1(서장)이면 지하를 뺀 표(PLIDS1), 아니면 원판 표(PLIDS). 쓰는 레지스터 r0·r3 뿐."""
    _PLSEQ[0] += 1
    k = _PLSEQ[0]
    a("mov.l @(L_CHAP,pc),r3")
    a("mov.b @r3,r0")
    a("cmp/eq #1,r0")
    a("mov.l @(L_PLIDS,pc),r3")
    a(f"bf plsel{k}")
    a("mov.l @(L_PLIDS1,pc),r3")
    a(f"plsel{k}:")


def extra_src(c, g):
    """워프·아이템 조각(폰트 꼬리) — r4 = 명령: 6 워프(장소 목록 열기) · 7 아이템(목록 열기) · 101 위 · 102 아래 · 104 왼쪽(쪽 넘김) · 108 오른쪽 · 116 확인 · 120 취소.
    목록 모드 = 열림 상태 +2(비트 7 = 장소 목록, 아래 7비트 = 맨 위 줄의 위치(1 기준)) · +1(고른 줄 1~7). 목록은 7줄(창 끝까지).
    장소 목록 = 원판 워프의 날개 목록 꼴 — 이름표 번호표(`PLIDS`: 개수 + 번호들, 같은 이름이 붙은 둘째 줄은 뺀다)로 짠다."""
    _PLSEQ[0] = 0
    L = []
    a = L.append
    a("x_entry:")
    a("sts.l pr,@-r15")
    a("mov.l r8,@-r15")
    a("mov.l @(L_OPEN,pc),r8")
    a("mov r4,r0")
    a("cmp/eq #7,r0")
    a("bt x_open")
    a("cmp/eq #6,r0")
    a("bt x_wopen")
    for n, lab in ((101, "x_up"), (102, "x_down"), (104, "x_left"), (108, "x_right"), (116, "x_give"), (120, "x_exit")):
        a(f"cmp/eq #{n},r0")
        a(f"bf xn{n}")
        a(f"bra {lab}")
        a("nop")
        a(f"xn{n}:")
    a("bra x_end")
    a("nop")
    a("x_wopen:")
    a("bra x_op2")
    a("mov #-127,r0")
    a("x_open:")
    a("mov #1,r0")
    a("x_op2:")
    a("mov.b r0,@(2,r8)")
    a("mov #1,r0")
    a("mov.b r0,@(1,r8)")
    a("bra x_ls")
    a("nop")
    a("x_up:")
    a("mov.b @(1,r8),r0")
    a("mov r0,r1")
    a("mov #1,r2")
    a("cmp/hi r2,r1")
    a("bf xu_top")
    a("add #-1,r1")
    a("mov r1,r0")
    a("mov.b r0,@(1,r8)")
    a("bra x_ls")
    a("nop")
    a("xu_top:")
    a("mov.b @(2,r8),r0")
    a("and #127,r0")
    a("cmp/hi r2,r0")
    a("bf x_end")
    a("mov.b @(2,r8),r0")
    a("add #-1,r0")
    a("mov.b r0,@(2,r8)")
    a("bra x_ls")
    a("nop")
    a("x_down:")
    a("bsr x_abs")
    a("nop")
    a("bsr x_cnt")
    a("nop")
    a("cmp/hs r3,r2")
    a("bt x_end")
    a("mov #7,r3")
    a("cmp/hs r3,r1")
    a("bt xd_sc")
    a("add #1,r1")
    a("mov r1,r0")
    a("mov.b r0,@(1,r8)")
    a("bra x_ls")
    a("nop")
    a("xd_sc:")
    a("mov.b @(2,r8),r0")
    a("add #1,r0")
    a("mov.b r0,@(2,r8)")
    a("x_ls:")
    a("bsr x_list")
    a("nop")
    a("bra x_end")
    a("nop")
    # 쪽 넘김 ←: 맨 위 줄 −7(1 아래로는 안 내려간다)
    a("x_left:")
    a("mov.b @(2,r8),r0")
    a("and #127,r0")
    a("mov #8,r1")
    a("cmp/hi r1,r0")
    a("bf xl_1")
    a("add #-7,r0")
    a("bra xl_s")
    a("mov r0,r1")
    a("xl_1:")
    a("mov #1,r1")
    a("xl_s:")
    a("bsr x_setf")
    a("nop")
    a("bra x_ls")
    a("nop")
    # 쪽 넘김 →: 맨 위 줄 +7 — 마지막 쪽은 빈칸 없이(맨 위 줄 ≤ 개수−6, 마지막 항목이 맨 끝 줄), 마지막 쪽에서는 멈춘다(루프 없음 · 마스터 11-30)
    a("x_right:")
    a("bsr x_cnt")
    a("nop")
    a("mov.b @(2,r8),r0")
    a("and #127,r0")
    a("mov r0,r2")
    a("mov r3,r1")
    a("add #-6,r1")
    a("cmp/gt r2,r1")
    a("bf x_end")
    a("mov r2,r4")
    a("add #7,r4")
    a("cmp/gt r1,r4")
    a("bf xr_k")
    a("mov r1,r4")
    a("xr_k:")
    a("mov r4,r1")
    a("bsr x_setf")
    a("nop")
    a("bra x_ls")
    a("nop")
    # 맨 위 줄 = r1(모드 비트 7 은 그대로)
    a("x_setf:")
    a("mov.b @(2,r8),r0")
    a("and #128,r0")
    a("or r1,r0")
    a("rts")
    a("mov.b r0,@(2,r8)")
    # r3 = 목록 개수(아이템 번호 최대 · 장소 번호표 개수)
    a("x_cnt:")
    a("mov.b @(2,r8),r0")
    a("shll r0")
    a("bf xc_i")
    _pl_sel(a)
    a("mov.b @r3,r3")
    a("rts")
    a("extu.b r3,r3")
    a("xc_i:")
    a(f"rts")
    a(f"mov #{g['IMAX']},r3")
    # r1 = 고른 줄(1~7), r2 = 고른 위치(맨 위 줄 + 줄 − 1, 1 기준)
    a("x_abs:")
    a("mov.b @(1,r8),r0")
    a("mov r0,r1")
    a("mov.b @(2,r8),r0")
    a("and #127,r0")
    a("add r1,r0")
    a("add #-1,r0")
    a("rts")
    a("mov r0,r2")
    a("x_give:")
    a("bsr x_abs")
    a("nop")
    a("mov.b @(2,r8),r0")
    a("shll r0")
    a("bt x_gp")
    a("mov.l @(L_BAG,pc),r3")
    a("mov #20,r4")
    a("xg:")
    a("mov.b @r3,r0")
    a("tst r0,r0")
    a("bt xg_put")
    a("add #1,r3")
    a("add #-1,r4")
    a("tst r4,r4")
    a("bf xg")
    a("bra x_end")
    a("nop")
    a("xg_put:")
    a("mov r2,r0")
    a("mov.b r0,@r3")
    a("bra x_end")
    a("nop")
    # 장소: 번호 = 번호표[위치] → 워프 목적지 칸에 쓰고 창을 닫고 메뉴 깊이를 0 으로 — 원판 워프의 날개처럼 메뉴가 통째로 닫히며 필드가 곧바로 이동한다(마스터 11-29)
    a("x_gp:")
    _pl_sel(a)
    a("add r2,r3")
    a("mov.b @r3,r0")
    a("mov.l @(L_ACA05,pc),r3")
    a("mov.b r0,@r3")
    a("mov #64,r0")
    a("mov.b r0,@(2,r8)  ; 닫기 표지(서브메뉴를 지우고 끝낸다)")
    a("mov.l @(L_CLOSE,pc),r0")
    a("jsr @r0")
    a("nop")
    a("mov.l @(L_BASE,pc),r1")
    a("mov #0,r0")
    a("mov.b r0,@(6,r1)")
    a("bra x_end")
    a("nop")
    a("x_exit:")
    a("mov.b @(2,r8),r0")
    a("mov r0,r1")
    a("mov #0,r0")
    a("mov.b r0,@(2,r8)")
    a("mov #7,r0")
    a("shll r1")
    a("bf xe1")
    a("mov #6,r0")
    a("xe1:")
    a("mov.b r0,@(1,r8)")
    a("mov.l @(L_ROWSX,pc),r0")
    a("jsr @r0")
    a("nop")
    a("x_end:")
    a("mov.l @r15+,r8")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    a("x_list:")
    a("sts.l pr,@-r15")
    a("mov.l r9,@-r15")
    a("mov #0,r9")
    a("xl:")
    a("mov r9,r4")
    a("bsr x_row")
    a("nop")
    a("add #1,r9")
    a("mov #7,r0")
    a("cmp/eq r0,r9")
    a("bf xl")
    a("mov.l @r15+,r9")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    # 줄 하나(r4 = 0~6): 이름을 18B 로 공백 채워 쓰고, 값 칸은 공백으로 덮는다(글자 스타일은 늘 흰색 — 고른 줄은 원판 상자)
    a("x_row:")
    a("sts.l pr,@-r15")
    a("mov.l r9,@-r15")
    a("mov.l r11,@-r15")
    a("add #-24,r15")
    a("mov r15,r11")
    a("mov r4,r9")
    a("mov.b @(2,r8),r0")
    a("and #127,r0")
    a("add r9,r0")
    a("mov r0,r2")
    a("bsr x_cnt")
    a("nop")
    a("mov r11,r6")
    a("cmp/hi r3,r2")
    a("bt xr_pad0")
    a("mov.b @(2,r8),r0")
    a("shll r0")
    a("bt xr_pl")
    # 아이템: 번호 r2(1~), 이름 = 표 + 32 × 번호, 앞 16B
    a("mov #6,r4")
    a("mov #16,r1")
    a("mov r2,r0")
    a("shll2 r0")
    a("shll2 r0")
    a("shll r0")
    a("mov.l @(L_NAMES,pc),r3")
    a("bra xr_cp")
    a("add r0,r3")
    # 장소: 번호 = 번호표[위치], 이름 = 표 + 14 × 번호, 앞 12B
    a("xr_pl:")
    _pl_sel(a)
    a("add r2,r3")
    a("mov.b @r3,r0")
    a("extu.b r0,r0")
    a("mov r0,r3")
    a("shll2 r0")
    a("shll2 r0")
    a("shll r3")
    a("sub r3,r0")
    a("mov.l @(L_PLACES,pc),r3")
    a("add r0,r3")
    a("mov #10,r4")
    a("mov #12,r1")
    a("xr_cp:")
    a("mov.b @r3,r0")
    a("tst r0,r0")
    a("bt xr_pad")
    a("mov.b r0,@r6")
    a("add #1,r6")
    a("add #1,r3")
    a("add #-1,r1")
    a("tst r1,r1")
    a("bf xr_cp")
    a("xr_pad:")
    a("bra xr_sp2")
    a("mov r1,r2")
    a("xr_pad0:")
    a("mov #22,r2")
    a("mov #0,r4")
    a("xr_sp2:")
    a("bsr x_sp")
    a("add r4,r2")
    a("mov r9,r0")
    a("shll2 r0")
    a("shll2 r0")
    a("sub r9,r0")
    a(f"add #{ROW_Y0},r0")
    a("mov r0,r5")
    a("mov r11,r6")
    a("mov #-112,r7")
    a("bsr x_t")
    a(f"mov #{TEXT_X},r4")
    a("add #24,r15")
    a("mov.l @r15+,r11")
    a("mov.l @r15+,r9")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    a("x_t:")
    a("sts.l pr,@-r15")
    a("mov #-111,r0")
    a("mov.l r0,@-r15")
    a("mov.l @(L_TEXT,pc),r1")
    a("jsr @r1")
    a("nop")
    a("add #4,r15")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    a("x_sp:")
    a("mov #32,r0")
    a("xsl:")
    a("mov.b r0,@r6")
    a("add #1,r6")
    a("add #-1,r2")
    a("tst r2,r2")
    a("bf xsl")
    a("mov #0,r1")
    a("rts")
    a("mov.b r1,@r6")
    out = []
    for k, ln in enumerate(L):  # x_end 가 멀어 bt/bf 범위(±127 워드) 밖인 조건 분기는 반대 조건 + bra 로 바꾼다
        if ln in ("bt x_end", "bf x_end"):
            out += [("bf" if ln[1] == "t" else "bt") + f" xs{k}", "bra x_end", "nop", f"xs{k}:"]
        else:
            out.append(ln)
    return out


LW_BASE = 0x20298AF8  # /11ASCII.FON 꼬리 슬랙이 올라오는 LWRAM(캐시 안 거치는 미러) — 파일 +2808(4B 정렬)


def lw_src(g):
    """LWRAM 조각(벽통과 감싸개 · 물체 감싸개) — 게임별 사본. 본체 구역은 공간이 모자라 여기로 옮겼다."""
    L = []
    a = L.append
    # ── 하이라이트 함수 감싸개(풀 교체): 서브메뉴(종류 2)에서 줄이 바뀌어 5번째 줄(인덱스 4)이 걸리면 서브창을 다시 그려 이전 상자를 지운다
    #    (11-28 마스터 「전투설정에 커서가 남아있어」 — 엔진은 4줄까지만 지운다). 이전 줄은 탭 뒤 예비 바이트(+50)에 둔다. ──
    # ── 벽통과 감싸개: 타일 충돌 해소기(이동량 포인터를 벽에서 0 으로 깎는 함수)를 대신해 **맵 가장자리에서만** 이동량을 0 으로 한다.
    #    r5=x r6=y r7=&dx @r15=&dy. 범위 = [시작*8+4, (시작+칸수)*8-4] (원판 걷기가 서는 첫·끝 칸 — 출구 칸 포함). 반환 0(= 막힘 없음). ──
    a("dbg_wall:")
    a("mov.l @(L_EVFLG,pc),r1  ; 자동 이동·이벤트 걷기 중이면 벽통과를 건너뛰고 원래 타일 함수로 — 스크립트 이동이 벽에 부딪혀 방향을 바꾸는 방식이라 통과하면 경로가 꼬인다(마스터 12-03). 창 값은 그대로, 이벤트가 끝나면 자동 복귀")
    a("mov.b @r1,r0")
    a("tst r0,r0")
    a("bt wall_on")
    a("mov.l @(L_WALLORIG,pc),r0")
    a("jmp @r0")
    a("nop")
    a("wall_on:")
    # 원래 타일 함수를 **그대로 부른다**(출구·이벤트·맵 가장자리 처리가 그 안에 있다). 이동 목적지가 **맵 안**이면 이동량을 되돌리고 막힘 없음(0)을 돌려주고,
    # **맵 밖**(가장자리·출구)이면 원래 결과를 그대로 둔다 — 그래서 벽통과를 켠 채로도 출구로 나가고 맵 밖으로는 안 나간다.
    a("sts.l pr,@-r15")
    for r in ("r8", "r9", "r10", "r11", "r12", "r13", "r14"):
        a(f"mov.l {r},@-r15")
    a("mov.l @(32,r15),r10  ; &dy (진입 때 스택 인자)")
    a("mov.l r4,@-r15  ; 걷기 방향 — 목적지에 개체(NPC·상자·출입구)가 있나 물을 때 다시 쓴다")
    a("mov r7,r11  ; &dx")
    a("mov.l @r11,r8  ; 원래 dx")
    a("mov.l @r10,r9  ; 원래 dy")
    a("mov r5,r12  ; x")
    a("mov r6,r13  ; y")
    a("mov.l r10,@-r15")
    a("mov.l @(L_WALLORIG,pc),r0")
    a("jsr @r0")
    a("nop")
    a("add #4,r15")
    a("mov r0,r14  ; 원래 결과 — 걷기 함수는 0x8000 비트가 선 값만 사건(타일 이벤트·맵 이동)으로 쓴다(그 비트가 서면 그대로 돌려준다 — 12-01 「벽통과 켜면 맵 이동이 무시된다」)")
    a("mov r0,r1")
    a("shll16 r1  ; 비트 15 → 비트 31")
    a("shll r1  ; T = 비트 15")
    a("bt wout  ; 비트 15 가 섰다(부호 음수) = 사건. 0 이 아닌 다른 값은 지형이 막았다는 표시일 뿐이라 풀어 준다(12-02 마스터 「필드·마을 다 벽통과 안 됨」 — 어제는 0 이 아니면 전부 그대로 돌려줘 벽이 안 풀렸다)")
    for offs, size, co, dd in (("L_OFFX", "L_MAPW", "r12", "r8"), ("L_OFFY", "L_MAPH", "r13", "r9")):
        a(f"mov.l @({offs},pc),r1")
        a(f"mov.l @({size},pc),r2")
        a(f"mov {co},r3")
        a(f"add {dd},r3")
        a("bsr wbnd")
        a("nop")
        a("tst r7,r7")
        a("bf wout")
    # 목적지에 **개체**가 있으면(NPC·상자·표지판) 원판대로 막힌 채 둔다 — 벽통과는 지형 충돌만 무시한다(마스터 12-01). 원래 타일 함수는 개체에 막힐 때도 이동량만 0 으로 깎고 0 을 돌려줘
    # 지형 막힘과 겉모습이 같다 → 개체 조회 함수(원래 타일 함수가 부르는 것과 같은 인자: 목적지 x·y, 방향)로 따로 묻는다.
    a("mov.l @r15,r6  ; 방향")
    a("mov r12,r4")
    a("add r8,r4  ; 목적지 x")
    a("mov r13,r5")
    a("add r9,r5  ; 목적지 y")
    a("mov.l @(L_OBJORIG,pc),r0")
    a("jsr @r0")
    a("nop")
    a("tst r0,r0")
    a("bf wout")
    a("mov.l r8,@r11")
    a("mov.l r9,@r10")
    a("mov #0,r14")
    a("wout:")
    a("mov r14,r0")
    a("add #4,r15")
    for r in ("r14", "r13", "r12", "r11", "r10", "r9", "r8"):
        a(f"mov.l @r15+,{r}")
    a("lds.l @r15+,pr")
    a("rts")
    a("nop")
    # ── 고속이동 감싸개: 걷기 함수를 부르는 풀을 이것으로 바꾼다. 한 걸음 걷고(원판 그대로), 실제 방향 키를 누르고 있고 막히지 않았으면 한 걸음 더 —
    #    이벤트 자동 이동은 패드를 안 누르므로 한 걸음만(마스터 11-30 「고속은 입력 이동에만」). r4 = 패드 값(걷기 함수 인자) ──
    a("dbg_walk:")
    a("sts.l pr,@-r15")
    a("mov.l r8,@-r15")
    a("mov.l r9,@-r15")
    a("mov.l r4,@-r15")
    a("mov.l @(L_WALK,pc),r0")
    a("jsr @r0")
    a("nop")
    a("mov r0,r8  ; 결과(0 = 정상 이동) — 마지막에 그대로 돌려준다")
    a("tst r0,r0")
    a("bf dwk_end")
    a("mov.l @(L_EVFLG,pc),r1")
    a("mov.b @r1,r0  ; 자동 이동·이벤트 걷기 중이면 원판 속도(방향 키를 누르고 있어도) — 마스터 11-30 「이벤트 이동엔 고속 금지」")
    a("tst r0,r0")
    a("bf dwk_end")
    a("mov.l @(L_PADPTR,pc),r1")
    a("mov.l @r1,r1")
    a("mov.w @(2,r1),r0  ; 원시 버튼(눌림 = 0)")
    a("extu.w r0,r0")
    a("mov #-16,r2")
    a("shll8 r2")
    a("extu.w r2,r2  ; 0xF000 = 방향 키 넷")
    a("and r2,r0")
    a("cmp/eq r2,r0")
    a("bt dwk_end  ; 방향 키를 안 누름 = 스크립트 이동")
    a("mov.l @(L_HERO12,pc),r1")
    a("mov.b @r1,r9  ; 한 걸음 뒤 걷기 프레임 — 걷기 함수가 호출마다 기본↔+16 으로 뒤집어 두 번 부르면 제자리로 돌아온다(걷는 도트가 안 바뀐다)")
    a("mov.l @r15,r4")
    a("mov.l @(L_WALK,pc),r0")
    a("jsr @r0")
    a("nop")
    a("mov r0,r8")
    a("mov r9,r0")
    a("mov.l @(L_HERO12,pc),r1")
    a("mov.b r0,@r1  ; 한 틱에 한 번만 뒤집는다(원판 걷는 도트 속도 그대로 — 이동만 배가)")
    a("dwk_end:")
    a("add #4,r15")
    a("mov r8,r1")
    a("mov.l @r15+,r9")
    a("mov.l @r15+,r8")
    a("lds.l @r15+,pr")
    a("rts")
    a("mov r1,r0")
    # 한 축 경계 검사(r1 시작 워드 주소 · r2 칸 수 워드 주소 · r3 목적지) → r7 = 1 맵 밖 · 0 안
    a("wbnd:")
    a("mov.w @r1,r1")
    a("mov.w @r2,r2")
    a("add r1,r2")
    a("shll2 r1")
    a("add r1,r1")
    a("shll2 r2")
    a("add r2,r2")
    a("add #4,r1")
    a("add #-4,r2")
    a("cmp/ge r1,r3")
    a("bf wb_o")
    a("cmp/gt r2,r3")
    a("bt wb_o")
    a("rts")
    a("mov #0,r7")
    a("wb_o:")
    a("rts")
    a("mov #1,r7")
    # ── 물체 충돌 감싸개: **원래 결과를 그대로 돌려준다**(12-01 마스터 「벽통과 = 지형 충돌만 무시, 맵 이동·대화·조사는 원판대로」). 개체(NPC·출입구·월드맵 마을 표지·상자) 충돌 결과(0x2000|번호)가
    #    걷기 함수를 거쳐 대화·출입·조사를 일으킨다 — 11-29 판은 크루즈 출구 한 곳만 남기고 0 으로 해서 다른 마을 출구·NPC 대화·월드맵 입장이 전부 죽었다. 원래 함수로 꼬리 점프(pr 그대로). ──
    a("dbg_objw:")
    a("mov.l @(L_OBJORIG,pc),r1")
    a("jmp @r1")
    a("nop")
    return L


ST_BASE = 0x2029A500  # /STAT.DAT(5376B) 은 LWRAM 0x20299000 에 올라온다(ED.BIN 0x0607C5C6 근처 적재 코드) — 꼬리 +5376 이 여기


def place_ids(name, d0, skip=()):
    """장소 번호표(개수, 번호…) — 원판 워프의 날개 목록 꼴: 앞 줄과 같은 이름이 붙은 줄은 뺀다(ED1 루디아 둘·…, 원본 목록 짓는 함수가 하는 일).
    이름표는 원본(d0)에서 읽는다 — 끝 표지 칸(이름 첫 바이트 0)은 목록 끝."""
    g = ADDR[name]
    at = g["PLACES"] - LOAD_BASE
    ids = []
    prev = None
    for i in range(48):
        e = d0[at + 14 * i : at + 14 * i + 12]
        if not e[0]:
            break
        if e != prev and i not in skip:
            ids.append(i)
        prev = e
    return bytes([len(ids)] + ids)


LW_BLK = ("PLIDS", "PLIDS1", "CHAP", "BAG", "OPEN", "NAMES", "PLACES", "ACA05", "TEXT", "ROWSX", "CLOSE", "BASE", "IMAX")  # 게임별 상수 블록 순서(r13 기준 4B 칸)


def build_lw(base, games):
    """폰트 꼬리에 올라갈 워프·아이템 조각 **한 벌** — ED1·ED2 가 같은 코드를 쓰고(원래는 사본 둘, 11-30 합침 · 풀 값만 달랐다) 게임별 상수는 블록(r13 이 가리킨다).
    games = [(이름, c, open_addr, rowsx, close, plids, plids1, chap), …](둘). → (바이트, {이름: {라벨: 주소}}) — 라벨 `x_entry` = 그 게임 진입 스텁."""
    import re

    src = extra_src(games[0][1], ADDR[games[0][0]])  # 두 게임 코드가 같다 — 값(IMAX)만 블록으로 뺐다
    for n, _c, *_r in games[1:]:
        assert [re.sub(r"0x[0-9A-Fa-f]+|\d+", "N", x) for x in extra_src(_c, ADDR[n])] == [re.sub(r"0x[0-9A-Fa-f]+|\d+", "N", x) for x in src]
    idx = {k: i for i, k in enumerate(LW_BLK)}
    out = []
    for ln in src:
        ln = re.sub(r"@\(L_([A-Z0-9]+),pc\)", lambda m: f"@({4 * idx[m.group(1)]},r13)", ln)
        if ln.strip() == f'mov #{ADDR[games[0][0]]["IMAX"]},r3':
            ln = f"mov.l @({4 * idx['IMAX']},r13),r3"
        out.append(ln)
    text = "\n".join(out)
    assert "(L_" not in text, "풀 참조가 남았다"
    # x_end: 마지막 pop 을 r13 복원으로(진입 스텁이 r13 을 저장한다)
    lines = []
    k = 0
    while k < len(out):
        ln = out[k]
        if ln.strip() == "x_end:":
            lines += ["x_end:", "mov.l @r15+,r8", "lds.l @r15+,pr", "rts", "mov.l @r15+,r13"]
            assert out[k + 1 : k + 5] == ["mov.l @r15+,r8", "lds.l @r15+,pr", "rts", "nop"], out[k + 1 : k + 5]
            k += 5
            continue
        lines.append(ln)
        k += 1
    for gi, (n, c, open_addr, rowsx, close, plids, plids1, chap) in enumerate(games):
        if plids1:  # 서장용 번호표(지하 뺀 것)는 꼬리 조각 안에 둔다 — 앞쪽 구역이 빠듯하다
            lines += [f"pl1_{gi}:", ".bytes " + plids1.hex()]
    for gi, (n, c, open_addr, rowsx, close, plids, plids1, chap) in enumerate(games):
        lines += [
            f"x_enter{gi}:",
            "mov.l r13,@-r15",
            f"mov.l @(L_BLK{gi},pc),r13",
            "bra x_entry",
            "nop",
        ]
    label_vals = {}
    for _ in range(2):
        pool = []
        for gi, (n, c, open_addr, rowsx, close, plids, plids1, chap) in enumerate(games):
            g = ADDR[n]
            vals = {"PLIDS": plids, "PLIDS1": label_vals.get(f"pl1_{gi}", 0) if plids1 else plids, "CHAP": chap, "BAG": g["BAG"], "OPEN": open_addr, "NAMES": g["NAMES"], "PLACES": g["PLACES"], "ACA05": g["ACA05"], "TEXT": g["TEXT"], "ROWSX": rowsx, "CLOSE": close, "BASE": g["BASE"], "IMAX": g["IMAX"]}
            pool += [f".long BV{gi}_{k} 0x{vals[k]:08X}" for k in LW_BLK]
        pool_pos = label_vals.get("_pool", 0)
        for gi in range(len(games)):
            pool.append(f".long L_BLK{gi} 0x{pool_pos + gi * 4 * len(LW_BLK):08X}")
        code, body, labels = assemble(lines + pool, base)
        label_vals = {k: base + v for k, v in labels.items()}
        label_vals["_pool"] = base + body
    res = {n: {"x_entry": label_vals[f"x_enter{gi}"]} for gi, (n, *_r) in enumerate(games)}
    return code, res


def place_ids(name, d0, skip=()):
    """장소 번호표(개수, 번호…) — 원판 워프의 날개 목록 꼴: 앞 줄과 같은 이름이 붙은 줄은 뺀다(ED1 루디아 둘·…, 원본 목록 짓는 함수가 하는 일).
    이름표는 원본(d0)에서 읽는다 — 끝 표지 칸(이름 첫 바이트 0)은 목록 끝."""
    g = ADDR[name]
    at = g["PLACES"] - LOAD_BASE
    ids = []
    prev = None
    for i in range(48):
        e = d0[at + 14 * i : at + 14 * i + 12]
        if not e[0]:
            break
        if e != prev and i not in skip:
            ids.append(i)
        prev = e
    return bytes([len(ids)] + ids)


def hl_src():
    """하이라이트 함수 감싸개 + 루트 라벨 표 교체 — 폰트 꼬리(게임별 한 조각, 자체 풀)에 놓는다. 본체 단계 코드는 pc 상대 풀 범위(255워드)가 차서 못 늘린다."""
    L = []
    a = L.append
    a("dbg_hl:")
    a("mov.l @(L_HOPEN,pc),r1")
    a("mov.b @r1,r0")
    a("mov.l @(L_ROOTP,pc),r2")
    a("tst r0,r0")
    a("bt hlr_cl")
    a("mov.l @(L_HTTL,pc),r3  ; 열린 동안: 왼쪽 위 제목이 읽는 루트 라벨 표를 「디버그」 표로")
    a("bra hlr_chk")
    a("nop")
    a("hlr_cl:")
    a("mov.l @(L_ROOTO,pc),r3  ; 닫힌 동안: 원래 표")
    a("hlr_chk:")
    a("mov.l @r2,r0")
    a("cmp/eq r3,r0")
    a("bt hlr_end")
    a("mov.l r3,@r2")
    a("mov.l @(L_ROOTQ,pc),r2  ; 리터럴이 둘 — 다른 그리기 함수가 같은 표를 읽는다")
    a("mov.l r3,@r2")
    a("mov.l r1,@-r15")
    a("mov.l r4,@-r15")
    a("mov.l r5,@-r15")
    a("mov.l r6,@-r15")
    a("sts.l pr,@-r15")
    a("mov r3,r4")
    a("add #60,r4  ; 표 포인터 + 10×루트 커서(기타 = 6) = 라벨 주소")
    a("mov.l @(L_TTLFN,pc),r0  ; 제목 그리기 함수를 직접 부른다 — 엔진의 +2 변화로 다시 그리게 하면 고정 줄 커서 상자 잔상이 남는다(마스터 12-02)")
    a("jsr @r0")
    a("nop")
    a("lds.l @r15+,pr")
    a("mov.l @r15+,r6")
    a("mov.l @r15+,r5")
    a("mov.l @r15+,r4")
    a("mov.l @r15+,r1")
    a("hlr_end:")
    a("mov.b @r1,r0")
    a("tst r0,r0")
    a("bt hl_norm")
    # 창이 열려 있으면 **내 커서**(열림 +1, 1 기준)로 원판 상자를 그린다 — 지난 줄 상자는 모드 2(지움)로 지워 창 안 다시 그리기가 없고(마스터 11-29),
    # 같은 줄이면 엔진이 매 프레임 부르는 대로 그려 깜빡임도 원판 그대로다. 지난 줄은 탭 뒤 예비 바이트(+50) — 0xFF = 없음.
    a("mov.b @(1,r1),r0")
    a("add #-1,r0")
    a("mov r0,r5  ; 새 줄(0 기준)")
    a("mov.l @(L_HTAB,pc),r2")
    a("mov #50,r0")
    a("add r0,r2")
    a("mov.b @r2,r3  ; 지난 줄(0xFF = 없음 → 부호 확장돼 −1) — extu 를 생략해 코드 4B 를 줄였다(12-02 제목 틱 반환 6B 몫, pc 상대 풀 범위)")
    a("cmp/eq r3,r5")
    a("bt hl_go2")
    a("mov r5,r0")
    a("mov.b r0,@r2")
    a("mov r3,r0")
    a("cmp/eq #-1,r0")
    a("bt hl_go2")
    a("mov.l r4,@-r15")
    a("mov.l r5,@-r15")
    a("mov.l r6,@-r15")
    a("sts.l pr,@-r15")
    a("mov r3,r5")
    a("mov #2,r6")
    a("mov.l @(L_HHLFN,pc),r0")
    a("jsr @r0")
    a("nop")
    a("lds.l @r15+,pr")
    a("mov.l @r15+,r6")
    a("mov.l @r15+,r5")
    a("mov.l @r15+,r4")
    a("hl_go2:")
    a("mov.l @(L_HHLFN,pc),r0")
    a("jmp @r0")
    a("nop")
    a("hl_norm:")
    a("mov.l r4,@-r15")
    a("mov.l r5,@-r15")
    a("mov.l r6,@-r15")
    a("sts.l pr,@-r15")
    a("mov r4,r0")
    a("cmp/eq #2,r0")
    a("bf hl_go")
    a("mov.l @(L_HTAB,pc),r1")
    a("mov #50,r0")
    a("add r0,r1")
    a("mov.b @r1,r2")
    a("extu.b r2,r2")
    a("cmp/eq r2,r5")
    a("bt hl_go")
    a("mov r5,r0")
    a("mov.b r0,@r1")
    a("cmp/eq #4,r0")
    a("bt hl_redraw")
    a("mov r2,r0")
    a("cmp/eq #4,r0")
    a("bf hl_go")
    a("hl_redraw:")
    a("mov.l @(L_HSUB,pc),r0")
    a("jsr @r0")
    a("nop")
    a("hl_go:")
    a("lds.l @r15+,pr")
    a("mov.l @r15+,r6")
    a("mov.l @r15+,r5")
    a("mov.l @r15+,r4")
    a("mov.l @(L_HHLFN,pc),r0")
    a("jmp @r0")
    a("nop")
    return L


def build_hl(name, base):
    """(바이트, {라벨: 절대 주소}) — `base`(4B 정렬)에 놓일 하이라이트 감싸개 조각."""
    g = ADDR[name]
    ttl = [0]
    for _ in range(2):  # 제목 표 주소(코드 안 라벨)를 풀에 넣어야 해서 두 번 짠다 — 길이는 같다
        lines = hl_src() + [
            "x_ttl:",
            ".bytes " + kr("디버그").ljust(10, b"\0").hex(),
            f".long L_HOPEN 0x{g['OPEN']:08X}",
            f".long L_HTAB 0x{g['TAB']:08X}",
            f".long L_HHLFN 0x{g['HLFN']:08X}",
            f".long L_HSUB 0x{g['SUBDRAW']:08X}",
            f".long L_ROOTP 0x{g['ROOTP']:08X}",
            f".long L_ROOTQ 0x{g['ROOTQ']:08X}",
            f".long L_TTLFN 0x{g['TTLFN']:08X}",
            f".long L_ROOTO 0x{g['ROOTO']:08X}",
            f".long L_HTTL 0x{ttl[0]:08X}",
        ]
        code, _body, labels = assemble(lines, base)
        ttl[0] = base + labels["x_ttl"] - 60  # 엔진은 표 포인터 + 10×루트 커서(기타 = 6)로 읽는다 — 한 칸(10B)짜리 표를 6칸 앞에 걸어 둔다
    return code, {k: base + v for k, v in labels.items()}


def build_st(name, base):
    """(바이트, {라벨: 절대 주소}) — STAT.DAT 꼬리에 올라갈 벽통과·물체 감싸개 한 벌."""
    g = ADDR[name]
    lines = lw_src(g) + exp_src(g) + [
        f".long L_EXPT 0x{g['EXPT']:08X}",
        f".long L_LREC 0x{g['LREC']:08X}",
        f".long L_HERO12 0x{g['HERO12']:08X}",
        f".long L_WALK 0x{g['WALK']:08X}",
        f".long L_PADPTR 0x{g['PADPTR']:08X}",
        f".long L_EVFLG 0x{g['EVFLG']:08X}",
        f".long L_OFFX 0x{g['OFFX']:08X}",
        f".long L_MAPW 0x{g['MAPW']:08X}",
        f".long L_OFFY 0x{g['OFFY']:08X}",
        f".long L_MAPH 0x{g['MAPH']:08X}",
        f".long L_WALLORIG 0x{g['WALLORIG']:08X}",
        f".long L_OBJORIG 0x{g['OBJORIG']:08X}",
        f".long L_OBJTAB 0x{g['OBJTAB']:08X}",
        ".long L_X7F4 0x000007F4",
    ]
    code, _body, labels = assemble(lines, base)
    return code, {k: base + v for k, v in labels.items()}


def _s8(v):
    return v - 256 if v >= 128 else v


def data_blob(c, d0, base, orig_tab):
    """데이터(줄 문자열 · 줄 표 · 사이트 표) — (바이트, 라벨 → 주소). `base` 에 놓인다."""
    out = bytearray()
    addr = {}
    for i, r in enumerate(ROWS):
        addr[f"S{i}"] = base + len(out)
        lb = kr(r[0])[:-1]
        out += lb + b" " * max(0, 15 - len(lb)) + b"\0"  # 15B 로 공백 채움(96~186px — 값 칸 188 을 안 건드리는 한계) — 아이템 목록 글자 위에 다시 쓸 때 잔상을 덮는다
    addr["ON"] = base + len(out)
    out += kr("ＯＮ  ")  # 뒤 반각 공백 둘 = 전각 한 칸: OFF→ON 때 남던 마지막 F 를 덮는다(전각 공백 0x8140 은 그려지지 않아 못 덮는다, 11-29 ED2 실측)
    addr["OFF"] = base + len(out)
    out += kr("ＯＦＦ")
    while len(out) % 4:
        out += b"\0"
    sites = {}
    for i, (_n, kind, key) in enumerate(ROWS):
        if kind != "toggle":
            continue
        sites[i] = base + len(out)
        out += d0[c[key][0][0] - LOAD_BASE].to_bytes(
            4, "big"
        )  # 첫 사이트의 원본 바이트(켬/끔 판별)
        for aa, k in c[key]:
            out += (((k & 0xFF) << 24) | (aa & 0xFFFFFF)).to_bytes(
                4, "big"
            )  # k 를 윗 바이트에(주소 윗 바이트는 늘 0x06)
        out += bytes(4)
    while len(out) % 4:
        out += b"\0"
    addr["PARTY"] = base + len(out)
    for pa in c["party"]:
        out += pa.to_bytes(4, "big")
    out += bytes(4)
    addr["ROWTAB"] = base + len(out)
    for i in range(len(ROWS)):
        out += addr[f"S{i}"].to_bytes(4, "big") + sites.get(i, 0).to_bytes(4, "big")

    addr["PLIDS"] = base + len(out)
    out += c["plids"]
    while len(out) % 4:
        out += b"\0"
    addr["TITLES"] = base + len(out)
    for t in ("디버그",) * 6:  # 제목 표 — 줄마다 다른 이름이던 것을 모두 「디버그」로(창 제목은 고른 메뉴 이름, 12-02)
        out += kr(t).ljust(10, b"\0")
    while len(out) % 4:
        out += b"\0"
    return bytes(out), addr


def build(name, c, d0, base, open_addr, data_addrs, extra_addr=0, xexp_addr=0):
    """(바이트, 라벨 → 절대 주소) — 2패스(풀 값에 라벨 주소가 든다)."""
    g = ADDR[name]
    label_vals = {}
    for _ in range(2):
        lines = stage_src(c, g)
        lines += [
            f".long L_OPEN 0x{open_addr:08X}",
            f".long L_CFNO 0x{g['CFNO']:08X}",
            f".long L_CF6 0x{g['CF6']:08X}",
            f".long L_C10 0x{g['C10']:08X}",
            f".long L_CLOSE 0x{label_vals.get('dbg_close', 0):08X}",
            f".long L_EXPT 0x{g['EXPT']:08X}",
            f".long L_R01 0x{g['R01']:08X}",
            f".long L_DEF 0x{g['DEF']:08X}",
            f".long L_TAB 0x{g['TABADDR']:08X}",
            f".long L_TITLES 0x{data_addrs['TITLES']:08X}",
            f".long L_POOL 0x{g['POOL']:08X}",
            f".long L_POOL2 0x{g['POOL2']:08X}",
            f".long L_DRAW 0x{label_vals.get('dbg_draw', 0):08X}",
            f".long L_HLFN 0x{g['HLFN']:08X}",
            f".long L_ACT 0x{label_vals.get('dbg_act', 0):08X}",
            f".long L_VAL 0x{label_vals.get('dbg_val', 0):08X}",
            f".long L_BASE 0x{g['BASE']:08X}",

            f".long L_ERASE 0x{g['ERASE']:08X}",
            f".long L_WINDRAW 0x{g['WINDRAW']:08X}",
            f".long L_TEXT 0x{g['TEXT']:08X}",
            f".long L_SUBDRAW 0x{g['SUBDRAW']:08X}",
            f".long L_ON 0x{data_addrs['ON']:08X}",
            f".long L_OFF 0x{data_addrs['OFF']:08X}",
            f".long L_ROWTAB 0x{data_addrs['ROWTAB']:08X}",
            f".long L_GOLD 0x{c['gold']:08X}",
            f".long L_AGOLD {c['add_gold']}",
            ".long L_GCAP 99999999",
            ".long L_06 0x06000000",
            f".long L_HUDG 0x{g['HUDG']:08X}",
            f".long L_HUDALL 0x{g['HUDALL']:08X}",
            f".long L_HLK 0x{g['HLK']:08X}",
            f".long L_ORIG12 0x{g['ORIG12']:08X}",
            f".long L_HLW 0x{g['HLW']:08X}",
            ".long L_HLWON 0x0000E80F",
            ".long L_HLWOFF 0x0000E80A",
            ".long L_HLON 0x0000E401",
            ".long L_HLOFF 0x0000E402",
            f".long L_PARTY 0x{data_addrs['PARTY']:08X}",
            f".long L_ITEMX 0x{extra_addr:08X}",
            f".long L_XEXP 0x{xexp_addr:08X}",
            f".long L_FLAGS 0x{c['warp_flags']:08X}",
        ]
        # 풀 항목을 **처음 쓰는 순서**로 놓는다 — pc 상대 로드는 255워드 안이라, 코드 앞쪽이 쓰는 값이 풀 앞에 와야 닿는다
        nl = len(stage_src(c, g))
        code_lines, pool_lines = lines[:nl], lines[nl:]
        text = "\n".join(code_lines)

        def first_use(pl):
            nm = pl.split()[1]
            i = text.find(f"({nm},")
            return i if i >= 0 else len(text)

        pool_lines.sort(key=first_use)
        code, body, labels = assemble(code_lines + pool_lines, base)
        label_vals = {k: base + v for k, v in labels.items()}
    return code, body, label_vals
