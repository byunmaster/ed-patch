"""sfc-ed2 디버그 메뉴 — 필드 주메뉴 「기타」 맨 아래(「전투설정」 아래)에 「디버그」 한 줄 + 그 창(마스터 11-27 「디버그 시스템 메뉴 편입」).

마스터 11-27 정정: 창 항목은 PCE I(P·M·G·E·W·I)를 따르지 않고 **이 게임 원판에 숨어 있던 디버그 명령**(사쿠사쿠=술술 모드 · 오토매핑 · 매직 코드)을 그대로 살려 잇는다.
새 기능은 만들지 않았다 — 원판이 `$0B57`(비세이브 플래그)·`$137A`(명령 대기)에 쓰는 값을 메뉴가 대신 채울 뿐이다. 옛 키 입구(`debug_patch.py`, L+R+Select 1초)는 새 메뉴가 확실히 동작한 뒤 걷는다.

구조(`$C0:E66F` 기타 창 루프를 따른다 — 조사 11-26 `.local/work/board/sfc-ed2-kita-menu-survey-1126.md`):
 · 「기타」 창 블록(`$C0:D263`)을 6줄로 늘려(꼬리로 옮김, 즉치 포인터 4곳이 따라간다) 마지막 줄을 「디버그」로 한다.
 · 선택 분기(`$C0:E6B3`·`E6B8` 의 RTS 표 조회 2곳)를 새 표(뱅크 `$C0` 빈 자리, 워드 6개)로 돌리고, 6번째 칸은 트램펄린으로 확장 뱅크 `dbg_main` 에 닿는다.
 · `dbg_main` = 기타 창을 닫고(`$C0:8E95`) 디버그 창 블록을 읽어(`$C0:D6A7`) 원판 기타 창과 같은 길(`$C0:7BE7` 창 · `$C1:E271` 입력 루프)로 띄운다. 취소하면 기타 창을 다시 연다(`jmp $C0:E66F`, 커서 = 디버그 줄).
 · 켬/끔 줄은 블록을 두 벌(끔 · 켬) 두고, 켜진 줄만 읽은 뒤 WRAM 창 사본(`$7F:D428~`)에 덮어 그린다.
"""

import debug_patch as dp
import debug_hooks as dq


WX, WY = 7, 1  # 창 자리 = 기타 메뉴 오른쪽 · 메뉴와 HUD 사이(마스터 11-27 「아까 메뉴와 HUD 사이가 딱이었다」 — 시스템 창 자리로 옮겼다가 되돌림)
ENTRY_LABEL = "<1f>디버그"  # 기타 창 6번째 줄
# 디버그 창 줄 — (끔 꼴, 켬 꼴, 종류, 인자). 종류: `wr` = 세이브 밖 WRAM 한 칸이 MAGIC(`A5`)이면 켬(QA 훅이 읽는다) · `flag` = `$0B57` 마스크 · `act` = 누를 때마다 한 번 하는 동작
# 워프해방·아이템받기 줄은 마스터 11-27 「목록을 보여 주고 고르는 게 아니면 뺀다」로 뺐다(목록 UI 가 생기면 다시 넣는다 — 코드 갈래 warp·item 은 그대로 남아 있다). 순서: 벽통과 · 전투없음 · 술술모드 · 맵공개 → 경험치 ＵＰ → 소지금 1만 (고속이동은 마스터 11-28 로 뺐다 — 맵 렌더링이 못 따라 어긋남)
ROWS = [
    ("<1f>벽통과 ＯＦＦ", "<1f>벽통과 ＯＮ", "wr", dq.WALL),
    ("<1f>전투없음 ＯＦＦ", "<1f>전투없음 ＯＮ", "wr", dq.ENC),
    (
        "<1f>술술모드 ＯＦＦ",
        "<1f>술술모드 ＯＮ",
        "flag",
        0x30,
    ),  # 원판 사쿠사쿠 1·2 — 얻는 경험치·골드 2배 + 레벨업 성장 값 2배
    # 켜고 끄는 줄을 위에 모으고 실행형 줄은 그 아래(마스터 11-27 가이드)
    ("<1f>경험치 증가", "<1f>경험치 증가", "act", "exp"),
    ("<1f>소지금 증가", "<1f>소지금 증가", "act", "money"),  # 마스터 11-30 「SFC I 처럼 소지금 증가」(앞서 UP 전각 판정을 대체). 1만 원 단위는 그대로
    ("<1f>워프", "<1f>워프", "act", "go"),  # 12-02 즉시 워프 — 쪽 목록에서 고르면 날개 선택기 없이 그 목적지로(워프 개방과 상관없이)
    ("<1f>아이템", "<1f>아이템", "act", "item"),
]
PAGE_PREV, PAGE_NEXT = "<1f>이전 쪽", "<1f>다음 쪽"
ITEM_PER_PAGE = 7  # (마스터 12-01 「디버그창이 7줄이라 아이템목록도 7줄로」 — 종전 여섯 줄) 쪽마다 아이템 일곱 줄 + 「이전 쪽」·「다음 쪽」(마스터 11-28 「아이템/워프 목록도」 — SFC I 처럼 목록을 열어 둔 채 계속 고른다)
ITEM_N = 99  # 번호 1~99(이름 표 `$D4:CE60` 16B 칸 100 — 번호 0 은 없음)
ITEM_TAB = 0xD4CE60
TMPL = 0x7FF81A  # 경험치 증가 — 후보 레벨 임시
CUR2 = 0x7FF812  # 아이템 목록 쪽 번호
CUR3 = 0x7FF813  # 아이템 목록 커서
CUR4, CUR5 = 0x7FF814, 0x7FF815  # 번호 계산 임시 · 고른 번호
RF = 0x7FF816
IFL, LRK, IFL2 = 0x7FF817, 0x7FF818, 0x7FF819  # 아이템 목록 열림 표지(5A·A5 쌍) · ←→ 눌림(1=오른쪽 2=왼쪽) — 입력 루프 훅(`lr_stub`)이 쓴다  # 0 = 창을 새로 그린다 · 1 = 이미 떠 있는 창의 줄 글자만 다시 그린다(`$C0:D6EE`) — 마스터 11-29 「디버그창은 뭘 선택하더라도 창 자체가 다시 그려지지 않아야」
WARP_DEST: list[tuple[int, str]] = [
    (1, "엘아스타"),
    (2, "루디아"),
    (3, "크루즈"),
    (4, "베르가"),
    (5, "네리아"),
    (6, "론도"),
    (7, "랄파"),
    (8, "시리카"),
    (9, "마스쿤"),
    (10, "리젤"),
    (11, "요르도"),
    (12, "세리스"),
    (13, "낫슈"),
    (14, "세레"),
    (15, "스엘"),
    (16, "암다"),
    (17, "세달"),
    (18, "보아드해운"),
    (19, "루드라"),
    (20, "카울"),
    (21, "바즈눈"),
    (22, "리셸"),
    (23, "나슬"),
    (24, "파에토"),
    (25, "콜크스"),
    (36, "곶의동굴"),
    (37, "시련의동굴"),
    (38, "왕가의묘"),
    (39, "늑대의입"),
    (40, "나락의입"),
]  # (날개 선택기 목적지 번호 `$0130`, 이름) — 선택기 목록 A(`$C1:8B85`)의 순서·지명(정본 지명 표). 번호 26·27(에메·판가스)은 원판 도착 표(`$CA:6895`, 25항목)에 항목이 없어 곶의동굴 기록으로 읽힌다 — 목록에서 뺀다. 1~25 마을·성 + 36~40 동굴 = 30곳
CHARS = [ENTRY_LABEL, PAGE_PREV, PAGE_NEXT] + [t for r in ROWS for t in r[:2]] + [n for _, n in WARP_DEST]

TRAMP = 0xC0FED0  # `JML dbg_main` (4B) — 뱅크 $C0 빈 자리(전부 $FF, 제품 스텁 `$C0:FD60~FED0` 바로 뒤, `$C0:FF00` 앞)
TABLE = 0xC0FED4  # 새 RTS 표(워드 6개 = 12B)
TABLE_OLD = 0xC0E6BE  # 원판 표(워드 5개)
HOOK_HI = (0xC0E6B3, bytes.fromhex("BFBFE6C0"))  # lda $C0:E6BF,x — 상위 바이트
HOOK_LO = (0xC0E6B8, bytes.fromhex("BFBEE6C0"))  # lda $C0:E6BE,x — 하위 바이트
CUR = 0x7FF810  # 디버그 창 커서 기억(세이브 밖 WRAM)


def _lda_i(a, v):
    a.raw(0xA9, v)


def _sta(a, x):
    a.raw(0x8D, x & 255, x >> 8)


def _lda(a, x):
    a.raw(0xAD, x & 255, x >> 8)


def _se(a, n):
    if n == 3:
        return  # 선택(확인) 효과음은 입력 루프(`$C1:E34C` → SE 4)가 줄을 고르는 순간 이미 낸다 — 여기서 SE 3 을 더 내면 엉뚱한 소리가 겹친다(마스터 11-29 「효과음이 적절하지 않은 것」)
    _lda_i(a, n)
    _jsl(a, 0xC007A1)  # 소리


def _cond_on(a, kind, arg):
    """켜짐 판정 — 끝나면 Z=1 이 켜짐."""
    if kind == "wr":
        a.raw(0xAF, arg & 255, (arg >> 8) & 255, arg >> 16)  # lda long
        a.raw(0xC9, dq.MAGIC)
    else:
        _lda(a, 0x0B57)
        a.raw(0x29, arg)
        a.raw(0x49, arg)  # eor mask → 켜졌으면 0 (Z=1)


def _jsl(a, x):
    a.raw(0x22, x & 255, (x >> 8) & 255, x >> 16)


def _release(a, name):
    """눌린 버튼이 다 떼어질 때까지 한 프레임씩 기다린다(`jsl $C0:08E1` + `$0028|$0029` — 원판 전투설정 토글이 닫히기 전에 쓰는 그 기다림, `$C0:E6EE~E6F8`).
    입력 루프(`$C1:E271`)를 선택 직후 곧장 다시 부르면 아직 눌린 A 가 한 번 더 선택으로 읽혀 아이템이 둘씩 들어가고 효과음이 겹쳤다(마스터 11-29, 12프레임 누름으로 재현)."""
    a.label(name)
    _jsl(a, 0xC008E1)
    _lda(a, 0x0028)
    a.raw(0x0D, 0x29, 0x00)  # ora $0029
    a.br(0xD0, name)  # bne


def _list(a, p, ibase, isize, ipages, nitems, warp, wtab=0):
    """쪽 목록 UI(아이템·워프 이동 공용) — 라벨 접두 p. 고르면 warp 면 그 목적지로 이동, 아니면 빈 소지품 칸에 넣는다."""
    a.raw(0xE2, 0x30)
    _lda_i(a, 0)
    a.raw(0x8F, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)  # 첫 쪽부터
    a.raw(0x8F, CUR3 & 255, (CUR3 >> 8) & 255, CUR3 >> 16)  # 커서 맨 위
    a.raw(0x8F, RF & 255, (RF >> 8) & 255, RF >> 16)  # RF = 0 (A = 0) — 첫 쪽은 디버그 창을 닫고 새로 띄운다
    _lda_i(a, 0x5A)
    a.raw(0x8F, IFL & 255, (IFL >> 8) & 255, IFL >> 16)
    _lda_i(a, 0xA5)
    a.raw(0x8F, IFL2 & 255, (IFL2 >> 8) & 255, IFL2 >> 16)
    _lda_i(a, 0)
    a.raw(0x8F, LRK & 255, (LRK >> 8) & 255, LRK >> 16)
    a.label(p+"ipg")
    a.raw(0xAF, RF & 255, (RF >> 8) & 255, RF >> 16)
    a.br(0xD0, p+"ipn")
    _jsl(a, 0xC08E95)  # 앞 창(디버그 창)을 닫는다 — 쪽을 넘길 때(RF=1)는 닫지 않는다
    a.label(p+"ipn")
    a.raw(0xE2, 0x30)
    a.raw(0xAF, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)  # lda 쪽
    a.raw(0xAA)  # tax
    a.raw(0xC2, 0x20)  # rep #$20
    a.raw(0xA9, ibase & 255, (ibase >> 8) & 255)  # lda #base
    a.label(p+"ipl")
    a.raw(0xE0, 0x00)  # cpx #0
    a.br(0xF0, p+"ipd")
    a.raw(0x18, 0x69, isize & 255, (isize >> 8) & 255)  # clc / adc #size
    a.raw(0xCA)  # dex
    a.br(0x80, p+"ipl")
    a.label(p+"ipd")
    a.raw(0x8D, 0xA3, 0x00)  # sta $00A3 (16비트 = $A3/$A4)
    a.raw(0xE2, 0x30)
    _lda_i(a, ibase >> 16)
    a.raw(0x8D, 0xA5, 0x00)  # sta $00A5
    _jsl(a, 0xC0D6A7)
    _lda_i(a, WX)
    a.raw(0x8F, 0x28, 0xD4, 0x7F)
    _lda_i(a, WY)
    a.raw(0x8F, 0x29, 0xD4, 0x7F)
    a.raw(0xAF, RF & 255, (RF >> 8) & 255, RF >> 16)
    a.br(0xD0, p+"ipr")
    _jsl(a, dq.HIDE_FORCE_ADDR[0])
    _jsl(a, 0xC07BE7)
    a.br(0x80, p+"iloop")
    a.label(p+"ipr")
    _jsl(a, 0xC0D6EE)  # 쪽만 넘길 땐 틀은 그대로 두고 줄 글자만 바꾼다
    a.label(p+"iloop")
    _release(a, p+"rel2")
    _lda_i(a, 0x80)
    _sta(a, 0x1359)
    _sta(a, 0x135A)
    a.raw(0xAF, CUR3 & 255, (CUR3 >> 8) & 255, CUR3 >> 16)
    _jsl(a, 0xC1E271)
    a.raw(0x8F, CUR3 & 255, (CUR3 >> 8) & 255, CUR3 >> 16)
    a.raw(0xAF, LRK & 255, (LRK >> 8) & 255, LRK >> 16)
    a.br(0xF0, p+"nolr")
    a.raw(0xAA)  # tax — 방향(1=오른쪽 2=왼쪽)
    _lda_i(a, 0)
    a.raw(0x8F, LRK & 255, (LRK >> 8) & 255, LRK >> 16)
    a.raw(0xE0, 0x03)  # cpx #3 — 위로 한 줄 스크롤(맨 위 줄에서 ↑)
    a.br(0xD0, p+"nlu")
    a.brl(p+"ipscu")
    a.label(p+"nlu")
    a.raw(0xE0, 0x04)  # cpx #4 — 아래로 한 줄 스크롤(맨 아래 줄에서 ↓)
    a.br(0xD0, p+"nld")
    a.brl(p+"ipscd")
    a.label(p+"nld")
    a.raw(0x8A, 0x4A)  # txa / lsr a — 오른쪽이면 C=1
    a.br(0x90, p+"lrprev")
    a.brl(p+"ipnext")
    a.label(p+"lrprev")
    a.brl(p+"ipprev")
    a.label(p+"nolr")
    _lda(a, 0x1359)
    a.raw(0x89, 0x80)
    a.br(0xD0, p+"isel")
    _lda(a, 0x135A)
    a.raw(0x89, 0x80)
    a.br(0xF0, p+"isel")
    _lda_i(a, 0)
    a.raw(0x8F, IFL & 255, (IFL >> 8) & 255, IFL >> 16)  # 목록 닫힘 — ←→ 훅 끔
    a.brl("again")  # 취소 — 목록을 닫고 디버그 창으로
    a.label(p+"isel")
    a.brl(p+"iget")
    # 🔴 목록은 **창 스크롤**이다(마스터 11-30 「끝까지 가면 마지막 항목이 맨 끝 줄에 · 위아래 스크롤 · 루프 없음」) — CUR2 = 맨 위 줄의 번호(0 시작), 0 ~ ipages-1.
    #  ←→ 는 여섯 칸씩 끝에서 멈추고(돌지 않는다), 맨 위 줄 ↑ · 맨 아래 줄 ↓ 는 한 칸 스크롤한다. 움직였을 때만 커서 소리(SE 1, 엔진 커서 이동음)를 낸다.
    a.label(p+"ipprev")
    a.raw(0xAF, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)  # 이전 쪽(←) — 여섯 칸 위, 0 에서 멈춤
    a.br(0xD0, p+"ip_pv")
    a.brl(p+"ipf")  # 이미 맨 위 — 줄 글자를 다시 올려 커서 깜빡임·글자색을 되살린다(마스터 12-01: 끝에서 ↑ 하면 커서가 멎고 첫 항목이 회색으로 남았다)
    a.label(p+"ip_pv")
    a.raw(0x38, 0xE9, ITEM_PER_PAGE)  # sec / sbc #6
    a.br(0xB0, p+"ip_pvok")  # bcs
    _lda_i(a, 0)
    a.label(p+"ip_pvok")
    a.raw(0x8F, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)
    a.brl(p+"ipsnd")
    a.label(p+"ipnext")
    a.raw(0xAF, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)  # 다음 쪽(→) — 여섯 칸 아래, 맨 끝에서 멈춤
    a.raw(0xC9, ipages - 1)
    a.br(0x90, p+"ip_nx")  # bcc
    a.brl(p+"ipf")  # 이미 맨 끝(위와 같은 까닭으로 다시 그린다)
    a.label(p+"ip_nx")
    a.raw(0x18, 0x69, ITEM_PER_PAGE)  # clc / adc #6
    a.raw(0xC9, ipages - 1)
    a.br(0x90, p+"ip_nxok")  # bcc
    _lda_i(a, ipages - 1)
    a.label(p+"ip_nxok")
    a.raw(0x8F, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)
    a.brl(p+"ipsnd")
    a.label(p+"ipscu")
    a.raw(0xAF, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)  # ↑ 한 줄 스크롤
    a.br(0xD0, p+"ip_su")
    a.brl(p+"ipf")  # 맨 위 항목에서 ↑ — 다시 그려 커서를 되살린다
    a.label(p+"ip_su")
    a.raw(0x3A)  # dec a
    a.raw(0x8F, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)
    a.brl(p+"ipsnd")
    a.label(p+"ipscd")
    a.raw(0xAF, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)  # ↓ 한 줄 스크롤
    a.raw(0xC9, ipages - 1)
    a.br(0x90, p+"ip_sd")  # bcc
    a.brl(p+"ipf")  # 맨 끝 항목에서 ↓
    a.label(p+"ip_sd")
    a.raw(0x1A)  # inc a
    a.raw(0x8F, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)
    a.label(p+"ipsnd")
    _lda_i(a, 1)
    _jsl(a, 0xC007A1)  # 커서 이동음(엔진이 커서를 옮길 때 내는 SE 1)
    a.brl(p+"ipf")
    if warp:
        a.label(p + "iget")
        a.raw(0xAF, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)  # 맨 위 줄 번호(0 시작)
        a.raw(0x18, 0x6F, CUR3 & 255, (CUR3 >> 8) & 255, CUR3 >> 16)  # + 줄
        a.raw(0x1A)  # + 1 = 번호
        a.raw(0xC9, nitems + 1)
        a.br(0x90, p + "iok")  # bcc
        a.brl(p + "iloop")  # 끝 쪽의 빈 줄
        a.label(p + "iok")
        a.raw(0x3A, 0xAA)  # dec a / tax
        a.raw(0xBF, wtab & 255, (wtab >> 8) & 255, wtab >> 16)  # lda long,x — 목적지 번호(날개 선택기가 `$0130` 에 넣는 값)
        a.raw(0x8F, CUR5 & 255, (CUR5 >> 8) & 255, CUR5 >> 16)
        # 도착 핸들러가 `$0174` 비트0(마을 점령 상태)에서 `rtl` 로 빠지는 마을(크루즈 3·마스쿤 9·세리스 12·낫슈 13)은 원판 날개 목록에도 안 나오는 상태다 — 우리 진입은 돌아갈 곳이 없어 폭주(실제 4장 세이브 크루즈 12-02)하므로 거절하고 목록을 유지한다
        for _n in (3, 9, 12):
            a.raw(0xC9, _n)
            a.br(0xF0, p + "gk")
        a.raw(0xC9, 13)
        a.br(0xD0, p + "gq")
        a.label(p + "gk")
        _lda(a, 0x0174)
        a.raw(0x29, 0x01)
        a.br(0xF0, p + "gq")
        _se(a, 0x2C)
        a.brl(p + "iloop")
        a.label(p + "gq")
        _lda_i(a, 0)
        a.raw(0x8F, IFL & 255, (IFL >> 8) & 255, IFL >> 16)  # 목록 닫힘 — ←→ 훅 끔
        # 날개 선택기 직후 이음(`$C1:8429`)으로 들어간다 — 스택에 [고른 번호][`$0022`] 를 쌓는 것이 원판 사용 흐름과 같다(`$C1:8498` 이 번호를 `$0130` 에, `$C1:84E7` 이 `$0022` 를 되돌리고 `$C1:9847` 로 장면 이동). 메뉴 창도 이 길이 지운다
        # 화면을 먼저 어둡게 — 원판은 선택기(세계 지도)에서 페이드 아웃하며 나온다(밝기 그림자 `$00` 하위 4비트를 NMI 가 INIDISP 로 쓴다 — `$C0:1026`). 안 하면 메뉴 위에 빈 올리브색 바탕이 한 초 넘게 떠 있다가 검게 꺼졌다 다시 켜진다(12-02 마스터 「도착마을에서 화면이 한 번 깜빡」, 연속 프레임 대조). 한 프레임에 한 단계씩 0 까지
        a.label(p + "fo")
        _lda(a, 0x0000)
        a.raw(0x29, 0x0F)  # and #$0F
        a.br(0xF0, p + "fd")  # beq — 다 어두워짐
        a.raw(0xC6, 0x00)  # dec $00
        _lda_i(a, 1)
        _jsl(a, 0xC196E3)  # 한 프레임 기다림(원판 `jsl $C1:96E3`)
        a.br(0x80, p + "fo")
        a.label(p + "fd")
        _lda(a, 0x0022)
        a.raw(0x48)  # pha
        a.raw(0xAF, CUR5 & 255, (CUR5 >> 8) & 255, CUR5 >> 16)
        a.raw(0x48)  # pha
        a.raw(0x5C, 0x29, 0x84, 0xC1)  # jml $C1:8429
    else:
        a.label(p+"iget")
        a.raw(0xAF, CUR2 & 255, (CUR2 >> 8) & 255, CUR2 >> 16)  # 맨 위 줄 번호(0 시작)
        a.raw(0x18, 0x6F, CUR3 & 255, (CUR3 >> 8) & 255, CUR3 >> 16)  # + 줄
        a.raw(0x1A)  # + 1 = 번호
        a.raw(0xC9, ITEM_N + 1)
        a.br(0x90, p+"iok")  # bcc
        a.brl(p+"iloop")  # 끝 쪽의 빈 줄
        a.label(p+"iok")
        a.raw(0x8F, CUR5 & 255, (CUR5 >> 8) & 255, CUR5 >> 16)  # 번호
        a.raw(0xA2, 0x00)  # ldx #0
        a.label(p+"isc")
        a.raw(0xBD, 0x3D, 0x01)  # lda $013D,x
        a.br(0xF0, p+"iput")
        a.raw(0xE8, 0xE0, 0x1C)  # inx / cpx #28 — 소지품은 네 캐릭터 몫 28칸(`$013D~$0158`)이 한 줄로 이어진다. 7칸만 보면 첫 쪽이 차 있는 세이브에서 늘 「가득」으로 끝났다(마스터 11-29 「아이템 클릭해도 소지품에 추가되지 않아」)
        a.br(0xD0, p+"isc")
        _se(a, 0x2C)  # 가득 참 — 말없이 목록 유지(소리만)
        a.brl(p+"iloop")
        a.label(p+"iput")
        a.raw(0xAF, CUR5 & 255, (CUR5 >> 8) & 255, CUR5 >> 16)
        a.raw(0x9D, 0x3D, 0x01)  # sta $013D,x
        _se(a, 3)
        a.brl(p+"iloop")  # 목록은 다시 그리지 않는다
    a.label(p+"ipf")
    _lda_i(a, 1)
    a.raw(0x8F, RF & 255, (RF >> 8) & 255, RF >> 16)  # 쪽 넘김 — 창은 그대로
    a.brl(p+"ipg")


def code(
    blk: int, blk_on: int, stride: int, ipg: tuple[int, int, int] = (0, 0, 0), wpg: tuple[int, int, int, int] = (0, 0, 0, 0)
) -> bytes:
    """`dbg_main` — 기타 창 선택 분기에서 RTS 로 들어온다. blk/blk_on = 끔·켬 블록 주소."""
    ibase, isize, ipages = ipg
    wbase, wsize, wpages, wtab = wpg
    a = dp.Asm()
    a.raw(0xE2, 0x30)  # sep #$30
    _jsl(a, 0xC08E95)  # 기타 창을 닫는다(원판 전투설정 갈래도 이렇게 시작한다)
    a.br(0x80, "full0")  # bra
    a.label(
        "again"
    )  # 다른 창(아이템 목록)에서 돌아올 때 — 먼저 앞 창을 닫아 `$C0:7BE7` 이 저장해 둔 바탕을 되돌린다(안 그러면 다음에 저장되는 「바탕」이 이미 그려진 창이라 닫아도 글자가 남는다)
    _jsl(a, 0xC08E95)
    a.label("full0")
    _lda_i(a, 0)
    a.raw(0x8F, RF & 255, (RF >> 8) & 255, RF >> 16)  # RF = 0 — 창을 새로 그린다
    a.br(0x80, "redraw")
    a.label(
        "refresh"
    )  # 값이 바뀐 줄을 고른 뒤 — 창은 닫지도 다시 그리지도 않고 줄 글자만 다시 올린다(원판 전투설정 토글 `$C0:D042` 의 「이미 열려 있으면 `D6EE`」 갈래와 같다)
    _lda_i(a, 1)
    a.raw(0x8F, RF & 255, (RF >> 8) & 255, RF >> 16)
    a.label("redraw")
    for i, b in enumerate((blk & 255, (blk >> 8) & 255, blk >> 16)):
        _lda_i(a, b)
        _sta(a, 0xA3 + i)
    _jsl(a, 0xC0D6A7)  # 블록 → WRAM `$7F:D428~`
    # 켜진 줄은 켬 꼴로 덮는다
    for r, (_off, _on, kind, arg) in enumerate(ROWS):
        if kind == "act":
            continue
        _cond_on(a, kind, arg)
        a.br(0xD0, f"skip{r}")  # bne — 꺼짐
        a.raw(0xA2, 0x00)  # ldx #0
        a.label(f"cp{r}")
        src_ = blk_on + 5 + r * stride
        dst = 0x7FD428 + 5 + r * stride
        a.raw(0xBF, src_ & 255, (src_ >> 8) & 255, src_ >> 16)  # lda long,x
        a.raw(0x9F, dst & 255, (dst >> 8) & 255, dst >> 16)  # sta long,x
        a.raw(0xE8)  # inx
        a.raw(0xE0, stride)  # cpx #stride
        a.br(0xD0, f"cp{r}")  # bne
        a.label(f"skip{r}")
    _lda_i(a, WX)
    a.raw(0x8F, 0x28, 0xD4, 0x7F)  # sta $7F:D428 (x)
    _lda_i(a, WY)
    a.raw(0x8F, 0x29, 0xD4, 0x7F)  # sta $7F:D429 (y)
    a.raw(0xAF, RF & 255, (RF >> 8) & 255, RF >> 16)
    a.br(0xD0, "rf1")  # 줄 글자만 다시
    _jsl(a, dq.HIDE_FORCE_ADDR[0])  # 열린 동안 몬스터 심볼을 화면 밖으로(창 글자 가림 방지)
    _jsl(a, 0xC07BE7)  # 창 그리기
    a.br(0x80, "loop")
    a.label("rf1")
    _jsl(a, 0xC0D6EE)  # 줄 글자만 다시 그린다(틀·바탕은 그대로)
    a.label("loop")
    _release(a, "rel1")
    _lda_i(a, 0x80)
    _sta(a, 0x1359)
    _sta(a, 0x135A)
    a.raw(0xAF, CUR & 255, (CUR >> 8) & 255, CUR >> 16)  # lda CUR
    _jsl(a, 0xC1E271)  # 입력 루프 — A = 시작 커서, 돌아오면 A = 고른 줄
    a.raw(0x8F, CUR & 255, (CUR >> 8) & 255, CUR >> 16)  # sta CUR
    # 취소 판정 — 기타 창 루프(`$C0:E673~E67F`)와 같다: `$1359` 비트7 이 서 있으면 선택, 아니면 `$135A` 비트7 이 꺼져 있으면 선택, 그 밖엔 취소
    _lda(a, 0x1359)
    a.raw(0x89, 0x80)  # bit #$80
    a.br(0xD0, "sel")
    _lda(a, 0x135A)
    a.raw(0x89, 0x80)
    a.br(0xF0, "sel")
    # 취소 — 창을 닫고 기타 창으로(커서 = 디버그 줄)
    _jsl(a, 0xC08E95)
    _lda_i(a, 0x05)
    _sta(a, 0x0120)
    a.raw(0x5C, 0x6F, 0xE6, 0xC0)  # jml $C0:E66F
    a.label("sel")
    a.raw(0xAF, CUR & 255, (CUR >> 8) & 255, CUR >> 16)
    for r in range(len(ROWS)):
        a.raw(0xC9, r)  # cmp #r
        a.br(0xD0, f"n{r}")  # bne
        a.brl(f"do{r}")
        a.label(f"n{r}")
    a.brl("loop")
    for r, (_off, _on, kind, arg) in enumerate(ROWS):
        a.label(f"do{r}")
        if kind == "flag":
            _lda(a, 0x0B57)
            a.raw(0x49, arg)  # eor #mask
            _sta(a, 0x0B57)
            _se(a, 3)
        elif kind == "wr":
            a.raw(0xAF, arg & 255, (arg >> 8) & 255, arg >> 16)  # lda long
            a.raw(0xC9, dq.MAGIC)
            a.br(0xF0, f"w{r}")  # beq → 끔
            _lda_i(a, dq.MAGIC)
            a.br(0x80, f"ws{r}")
            a.label(f"w{r}")
            _lda_i(a, 0)
            a.label(f"ws{r}")
            a.raw(0x8F, arg & 255, (arg >> 8) & 255, arg >> 16)  # sta long
            _se(a, 3)  # 효과음은 A 를 망가뜨리니 켬·끔 판정(위)이 끝난 뒤에 — 앞에 두면 A≠0 이라 끌 때도 켬 속도가 남았다(11-27 「꺼도 안 꺼짐」)
        elif arg == "money":
            for ad, v in ((0x11F6, 0x10), (0x11F7, 0x27), (0x11F8, 0x00)):  # +10000 = 0x002710
                _lda_i(a, v)
                _sta(a, ad)
            _jsl(a, 0xC1220A)  # 소지금 += $11F6~F8
            _jsl(
                a, 0xC0BA85
            )  # 화면 오른쪽 아래 소지금(G) 다시 그리기 — 원판 소지금 증가 갈래(`$C0:EFE7`)가 220A 바로 뒤에 부른다
            _se(a, 3)
        elif arg == "exp":  # 경험치 UP — 다음 레벨에 필요한 경험치까지 채운다(`$C1:22E2` 가 A=레벨 로 `$11FA~FC` 에 그 값을 만든다 — 상태 창 「남은」 값이 쓰는 같은 표). 레벨업은 원판 시점(다음 전투 승리)에 일어난다
            a.raw(0xA2, 0x00)
            a.label("xl")
            a.raw(0xBD, 0x0B, 0x05)  # lda $050B,x
            a.raw(0x29, 0x80)
            a.br(0xD0, "xn")  # 비트7 = 없는 칸
            a.raw(0xBD, 0x0E, 0x05)  # lda $050E,x (레벨)
            a.raw(0xC9, 0x63)
            a.br(0xF0, "xn")  # 99 는 그대로
            # 🔴 누를 때마다 **다음 레벨치**를 더 쌓는다(마스터 12-02 「누를 때마다 다음 레벨 경험치로 · 누적」). `$0517~$0519` = 누적 EP, `$C1:22E2`(A=레벨 L) = 레벨 L+1 에 닿는 누적 EP 문턱 T(L).
            # L 을 지금 레벨부터 올려 가며 EP < T(L) 인 첫 L 에서 EP 를 T(L) 로 올린다(이미 T(L) 이상이면 L+1). 원판 레벨업 루프(`$C1:2A45~2A6F`)가 한 전투에 여러 레벨을 처리한다. 99 에서 멈춘다.
            a.label("xc")
            a.raw(0x8F, TMPL & 255, (TMPL >> 8) & 255, TMPL >> 16)  # sta TMPL (후보 레벨)
            a.raw(0xDA)  # phx
            _jsl(a, 0xC122E2)
            a.raw(0xFA)  # plx
            a.raw(0xBD, 0x19, 0x05, 0xCD, 0xFC, 0x11)  # lda $0519,x / cmp $11FC
            a.br(0x90, "xs")  # bcc → EP < T
            a.br(0xD0, "xh")  # bne → EP > T
            a.raw(0xBD, 0x18, 0x05, 0xCD, 0xFB, 0x11)
            a.br(0x90, "xs")
            a.br(0xD0, "xh")
            a.raw(0xBD, 0x17, 0x05, 0xCD, 0xFA, 0x11)
            a.br(0x90, "xs")
            a.label("xh")  # EP ≥ T(L) — 다음 레벨 후보
            a.raw(0xAF, TMPL & 255, (TMPL >> 8) & 255, TMPL >> 16)  # lda TMPL
            a.raw(0x1A, 0xC9, 0x63)  # inc a / cmp #99
            a.br(0xF0, "xn")  # 99 에 닿으면 더 올릴 게 없다
            a.br(0x80, "xc")
            a.label("xs")  # EP = T(L)
            for i, ad in enumerate((0x0517, 0x0518, 0x0519)):
                _lda(a, 0x11FA + i)
                a.raw(0x9D, ad & 255, ad >> 8)  # sta $05xx,x
            a.label("xn")
            a.raw(0x8A, 0x18, 0x69, 0x40, 0xAA)  # txa / clc / adc #$40 / tax
            a.raw(0xE0, 0x00)
            a.br(0xD0, "xl")
            # HUD 전체 다시 그리기(`$C0:BB2D`)는 부르지 않는다 — 메뉴가 열린 채 부르면 왼쪽 주메뉴 창·테두리를 지운다(마스터 11-28 실화면).
            # 그러나 HUD 「남다」(다음 레벨까지 남은 EP)는 파티 칸마다 그려지는 값이라 즉시 갱신해야 한다(마스터 11-28) → `BB2D` 가운데의 인물 칸 그리기(`$C0:B3ED`, `$1195` = 0x40×칸)만 넷 부른다. 앞(`$BCED`)·뒤(`$C0D6`)는 부르지 않는다
            a.raw(0xC2, 0x30)  # rep #$30
            a.raw(0x9C, 0x95, 0x11)  # stz $1195 (16비트)
            for _i in range(4):
                if _i:
                    a.raw(0xA9, 0x40, 0x00, 0x18, 0x6D, 0x95, 0x11, 0x8D, 0x95, 0x11)  # lda #$0040 / clc / adc $1195 / sta $1195
                _jsl(a, 0xC0B3ED)
            _jsl(a, 0xC0C0D6)  # BB2D 끝에서 인물 칸 뒤에 부르는 갱신(전송) 루틴 — 안 부르면 칸만 그려지고 화면이 안 바뀐다(시험 롬 test-sfc2 에서 확인)
            a.raw(0xE2, 0x30)  # sep #$30
            _se(a, 3)
        elif arg == "go":  # 워프 이동 — 쪽 목록에서 고른 목적지로 곧바로(날개 선택기 직후 이음으로 들어간다)
            _list(a, "w", wbase, wsize, wpages, len(WARP_DEST), True, wtab)
            continue
        else:  # 아이템 — 쪽 목록(여섯 줄 + 이전·다음 쪽). 고르면 빈 소지품 칸(`$013D~$0143`)에 넣고 목록은 그대로(B 로만 닫힘)
            _list(a, "i", ibase, isize, ipages, ITEM_N, False)
            continue
        a.brl("refresh" if kind in ("flag", "wr") else "loop")  # 값이 바뀌는 줄만 줄 글자를 다시 올리고, 값이 없는 실행형 줄(경험치·소지금·워프)은 창을 건드리지 않는다
    return a.done()


def _split_val(t: str):
    """「이름 ＯＮ」 → (이름, ＯＮ). 값이 없는 줄은 (줄, None)."""
    for v in ("ＯＦＦ", "ＯＮ"):
        if t.endswith(" " + v):
            return t[: -len(v) - 1], v
    return t, None


def rows_bytes(enc, rows: list[str]) -> list[bytes]:
    """켜고 끄는 값(ＯＮ/ＯＦＦ)을 줄 이름 길이와 상관없이 창 오른쪽 같은 열에 맞춘다 — 긴 값(ＯＦＦ) 끝을 창 안쪽 오른쪽에, 짧은 값(ＯＮ)은 같은 시작 x(마스터 11-27 「항상 오른쪽 정렬」→「시작 맞춤」) — 이름과 값 사이를 8px(`$20`)·4px(`$14`) 로 채워 모든 줄을 같은 px 폭에 맞춘다."""
    import ui

    # 기준 폭 = 두 꼴(끔·켬) 전부에서 이름 + 최소 틈 8px + 가장 긴 값(ＯＦＦ) 중 최대
    wmax = 0
    for r in ROWS:
        for t in r[:2]:
            n, v = _split_val(t)
            if v:
                wmax = max(wmax, ui.px_width(enc(n)) + 8 + ui.px_width(enc("ＯＦＦ")))
    for r in ROWS:  # 값 없는 줄이 더 넓으면 값 열도 그 폭에 맞춘다(값 끝 = 창 안쪽 오른쪽)
        for t in r[:2]:
            if _split_val(t)[1] is None:
                wmax = max(wmax, ui.px_width(enc(t)))
    out = []
    for t in rows:
        n, v = _split_val(t)
        if not v:
            out.append(enc(t))
            continue
        nb, vb = enc(n), enc(v)
        gap = wmax - ui.px_width(nb) - ui.px_width(enc("ＯＦＦ"))  # 값은 긴 값(ＯＦＦ) 기준 같은 시작 x — ＯＮ 은 같은 자리에서 시작(마스터 11-27 「시작 맞춤」)
        pad = b"\x20" * (gap // 8) + (b"\x14" if gap % 8 else b"")
        out.append(nb + pad + vb)
    return out


def block(enc, rows: list[str], stride: int, w: int = 0) -> bytes:
    """창 블록(`ui.py` 머리말 형식, x=7 y=1) — 줄은 stride 에 맞춰 공백으로 채운다."""
    import ui

    enc_rows = rows_bytes(enc, rows)
    w1 = max(
        w, -(-(max(ui.px_width(r) for r in enc_rows) + 4) // 8)
    )  # 원판 블록보다 한 칸 넓게 — 마지막 글자가 테두리에 안 닿게(11-27 실화면)
    for r in enc_rows:
        assert len(r) <= stride - 1, (len(r), stride)
    return bytes([WX, WY, w1, len(rows), stride]) + b"".join(
        r + b"\x20" * (stride - 1 - len(r)) + b"\x00" for r in enc_rows
    )


def build(rom, src, writes, far, enc):
    """`far` = Space, `enc(text) -> bytes`. 기타 창 블록을 늘리는 늘리는 일은 build 의 UI 단계가 한다(`grow`)."""
    import common

    def off(ad):
        return common.snes2off(ad)

    stride = max(len(b) for t in (0, 1) for b in rows_bytes(enc, [r[t] for r in ROWS])) + 1
    offb = block(enc, [r[0] for r in ROWS], stride)
    onb = block(enc, [r[1] for r in ROWS], stride, offb[2])
    offb = block(enc, [r[0] for r in ROWS], stride, onb[2])
    a_off = far.put(offb)
    a_on = far.put(onb)
    dq.HIDE_FORCE_ADDR[0] = far.put(dq.hide_sub(True))
    # 아이템 쪽 블록 — 이름은 빌드가 굽은 새 이름 표(`$D4:CE60`, 16B 칸: 앞 `80 00` 공백 쌍 + 이름 + 끝 토큰)에서 그대로 읽는다
    import ui

    to = off(ITEM_TAB)
    names = []
    for i in range(1, ITEM_N + 1):
        r = bytes(rom[to + 16 * i : to + 16 * i + 16])
        k = 0
        while r[k : k + 2] == b"\x80\x00":
            k += 2
        e = k
        while e < 16 and r[e] not in (0x06, 0x00):
            e += 1
        names.append(r[k:e])
    pages = ITEM_N - ITEM_PER_PAGE + 1  # 맨 위 줄 번호 0 ~ ITEM_N−6 — 창마다 블록 하나(마지막 창은 마지막 항목이 맨 끝 줄)
    names = [enc("<1f>") + n for n in names]  # 줄 머리 `<1f>` — 다른 줄과 같이 커서 자리를 비운다(없으면 커서 깜빡임 때 첫 글자가 커서 모양으로 바뀐다, 마스터 11-29 「청동검 첫 글자」)
    istride = max(len(n) for n in names) + 1
    ipx = max(ui.px_width(n) for n in names)
    iw = -(-(ipx + 4) // 8)
    pg = bytearray()
    for p in range(pages):
        rows_ = [names[p + j] for j in range(ITEM_PER_PAGE)]
        pg += bytes([WX, WY, iw, len(rows_), istride]) + b"".join(r + b"\x20" * (istride - 1 - len(r)) + b"\x00" for r in rows_)
    isize = 5 + ITEM_PER_PAGE * istride
    ibase = far.put(bytes(pg))
    assert (ibase & 0xFFFF) + len(pg) <= 0x10000, "아이템 창 블록이 뱅크 경계를 넘는다 — 포인터 계산은 한 뱅크 안이어야 한다"
    # 워프 이동 쪽 블록 — 이름은 이 파일의 목록(WARP_DEST)을 그대로 굽고, 목적지 번호 표는 따로 둔다
    wnames = [enc("<1f>") + enc(nm) for _, nm in WARP_DEST]
    wstride = max(len(n) for n in wnames) + 1
    ww = -(-(max(ui.px_width(n) for n in wnames) + 4) // 8)
    wpages = max(1, len(wnames) - ITEM_PER_PAGE + 1)
    wpg_ = bytearray()
    for p in range(wpages):
        rows_ = [wnames[min(p + j, len(wnames) - 1)] for j in range(ITEM_PER_PAGE)]
        wpg_ += bytes([WX, WY, ww, len(rows_), wstride]) + b"".join(r + b"\x20" * (wstride - 1 - len(r)) + b"\x00" for r in rows_)
    wsize = 5 + ITEM_PER_PAGE * wstride
    wbase = far.put(bytes(wpg_))
    assert (wbase & 0xFFFF) + len(wpg_) <= 0x10000, "워프 창 블록이 뱅크 경계를 넘는다"
    wtab = far.put(bytes(n for n, _ in WARP_DEST))
    c = far.put(code(a_off, a_on, stride, (ibase, isize, pages), (wbase, wsize, wpages, wtab)))
    old = bytes(src[off(TABLE_OLD) : off(TABLE_OLD) + 10])
    tab = old + ((TRAMP - 1) & 0xFFFF).to_bytes(2, "little")
    o = off(TRAMP)
    n = off(TABLE) + len(tab) - o
    assert set(src[o : o + n]) == {0xFF}, f"{TRAMP:06X} 가 빈 자리가 아니다"
    rom[o : o + 4] = bytes([0x5C, c & 255, (c >> 8) & 255, c >> 16])
    rom[off(TABLE) : off(TABLE) + len(tab)] = tab
    writes.append((o, o + 4))
    writes.append((off(TABLE), off(TABLE) + len(tab)))
    for ad, oldb in (HOOK_HI, HOOK_LO):
        o = off(ad)
        assert bytes(rom[o : o + 4]) == oldb, f"{ad:06X} 가 예상과 다르다"
        base = TABLE + (1 if ad == HOOK_HI[0] else 0)
        rom[o : o + 4] = bytes([0xBF, base & 255, (base >> 8) & 255, base >> 16])
        writes.append((o, o + 4))
    # QA 훅 셋(전투 무시 · 벽 뚫기) — `debug_qa` 의 스텁을 그대로 쓴다(이 창이 WRAM 켬 표지를 쓴다)
    # 🔴 전투없음은 몬스터를 숨기지 않는다(마스터 11-29 「맵에서 몬스터를 삭제하는게 아니라 전투진입이 안되는 방향으로」) — NMI 의 OAM 숨김 훅(`dq.OAM_HOOK`)을 걷었다.
    # 몬스터는 원판대로 보이고 움직이며, 접촉 판정(`enc_stub`·`enc2_stub`)에서 전투 진입만 막는다. NMI 안에서 액터 표를 훑던 비용이 맵 스크롤 전송을 밀어 월드맵 오른쪽 띠가 어긋났다(캡처 온리크).
    z, wl = far.put(dq.enc_stub()), far.put(dq.wall_stub())
    z2 = far.put(dq.enc2_stub())

    def poke(ad, old, new):
        o = off(ad)
        assert bytes(rom[o : o + len(old)]) == old, (
            f"디버그 메뉴 훅 자리 {ad:06X} 가 예상과 다르다: {bytes(rom[o : o + len(old)]).hex()}"
        )
        rom[o : o + len(new)] = new
        writes.append((o, o + len(new)))

    import os

    _off = set(os.environ.get("ED_DBGOFF", "").split(","))  # 🔴 시험 전용(몬스터 이동 이분법, 11-28) — 쉼표로 enc·enc2·wall 중 끌 훅. 제품 빌드는 비어 있다
    if _off - {""}:
        assert os.environ.get("ED_BUILD_TAG", "").startswith("test-"), "ED_DBGOFF 는 test-* 꼬리표로만"
    if "enc" not in _off:
        poke(
            dq.ENC_HOOK,
            dq.ENC_HOOK_OLD,
            bytes([0x5C, z & 255, (z >> 8) & 255, z >> 16]) + b"\xea\xea\xea",
        )
    if "enc2" not in _off:
        poke(dq.ENC2_HOOK, dq.ENC2_HOOK_OLD, bytes([0x5C, z2 & 255, (z2 >> 8) & 255, z2 >> 16]) + b"\xea\xea\xea")
    if "wall" not in _off:
        poke(dq.WALL_HOOK, dq.WALL_HOOK_OLD, dp.jsl(wl) + b"\xea\xea")
    # 입력 루프(`$C1:E35F`)의 방향키 처리 앞 — 아이템 목록이 열려 있으면(IFL=5A · IFL2=A5) ←→ 는 LRK=1·2, **맨 위 줄에서 ↑ 는 3 · 맨 아래 줄(줄 5)에서 ↓ 는 4** 로 돌려 목록이 한 칸 스크롤하게 한다
    # (엔진은 끝에서 커서만 멈춘다). `$1321` = 지금 커서 줄. 그 밖엔 원문 그대로.
    lr = bytes.fromhex(
        "AD071B 890C F03E"  # lda $1B07 / bit #$0C / beq LR
        "AF17F87F C95A D02F AF19F87F C9A5 D027"  # 목록이 안 열려 있으면 원문(normal)
        "AD071B 8908 F00F AD2113 D01B A903 8F18F87F 5CBDE3C1"  # ↑ — 줄 0 이면 LRK=3
        f"AD2113 C9{ITEM_PER_PAGE - 1:02X} D00A A904 8F18F87F 5CBDE3C1"  # ↓ — 맨 아래 줄이면 LRK=4
        "AD071B 5C69E3C1"  # normal: 원문 방향키 처리 — 🔴 **A 를 `$1B07` 로 되돌리고** 간다(위 비교가 A 에 `$7F:F817` 을 넣어 둔다 — 원문 E369 는 `pha` 로 A 를 쓰므로 A 가 어긋나면 모든 목록 창의 ↑↓ 가 먹통이었다, 마스터 11-30 「삭제 목록 커서 안 됨」)
        "AF17F87F C95A D017 AF19F87F C9A5 D00F AD071B 2903 F008 8F18F87F 5CBDE3C1 5CCFE2C1"  # LR: ←→ (원래 스텁)
    )
    assert len(lr) == 104, len(lr)
    ls = far.put(lr)
    poke(0xC1E364, bytes.fromhex("d0034ccfe2"), bytes([0x5C, ls & 255, (ls >> 8) & 255, ls >> 16, 0xEA]))
    return {"code": c, "off": a_off, "on": a_on, "stride": stride}
