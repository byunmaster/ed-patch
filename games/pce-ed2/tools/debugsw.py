"""디버그 메뉴 살리기(마스터 10-21 판정 19 A, 「디버그모드는 일단 살려보고 싶긴해」) — 원판에 숨어 있는 개발자 메뉴(WARP·LVL·GOLD·ITEM·MAGIC·PATH·ENTRY·MASK·ENCNT·SPOT·ABC·VISUAL)를
제품 롬의 **시스템 메뉴 「기타」 다섯째 항목 「디버그」**로 연다(마스터 11-25 「기본메뉴에 넣고 셀렉트 길게는 빼자」 — 11-07 「셀렉트 길게」 제스처를 대체). 필드에서 SELECT 는 원판대로(눌러 퀵메뉴).

열기: 필드 메뉴(II) → 기타 → 디버그. 닫기는 메뉴의 방식(II).

원판에는 PCE I 의 `LDA $FFF5; CMP #$38` 같은 숨은 다섯째 항목 자리가 없다(`$FFF5` 참조 0건) — 항목을 **새로 더한다**(11-25 라이브 패치 실험으로 확정):
① 항목 수·커서 순환은 「기타」 창 문자열의 줄 수에서 자동이다(커서 설정 `LDY #$02` 는 항목 수가 아니다). 창 높이는 문자열 머리 `18 82 86 87 89` 의 마지막 바이트 = `125 + 3×줄수`(4줄 0x89 · 주 메뉴 6줄 0x8F) — 5줄 = 0x8C.
   문자열 +1줄(`0D 01 디버그`)과 머리 고침은 `systext`(`kita_with_debug`)가 한다.
② 선택 처리 — 뱅크 0x6A `+0x1B8` `CLC; ADC #$06; BRA $6156`(기타 항목 번호 1~4 → 표 `$617A` 인덱스 7~10)를 `JMP stub` 로 돌린다. 표의 인덱스 11~14 는 다른 용도의 핸들러라 5번째(A=5 → 11)는 충돌한다 —
   본체(뱅크 0x68 `+0x14A3`, 고정 뱅크) = `A==5` 면 `SMB4 $80; JMP $60AD`(메뉴 입구), 아니면 원래 `CLC; ADC #$06; JMP $6156`.
③ 뱅크 0x6A `$60AD` `BBR7 $86,$609B`(개발기 게이트 검사) → NOP×3 — 게이트 없이 메뉴로 들어간다. 뱅크 0x6A `$609E` `TST #$04,$26E5`(RUN 을 쥐는 동안의 개발자 SELECT 검사)는 죽여 둔다 —
   게이트를 풀었으니 안 죽이면 RUN+SELECT 가 메뉴를 연다(원판은 게이트에 막혀 무반응).
④ 뱅크 0x6F `$6902` `BBS7 $86,$690D`(전투 중 II 를 눌렀을 때 디버그 「전투 설정」 창(승리·패배·도망 강제)으로 가는 분기) → `JMP $7F3A`. 본체(뱅크 0x6F `+0x1F3A` 빈 칸 13B) =
   `$2228` 의 RUN(bit3)이 눌려 있으면 `JMP $690D`(디버그 창), 아니면 `JMP $6905`(원래 일반 전투 설정 창). 즉 전투 중 **RUN 을 쥔 채 II** 가 디버그 전투 설정 창이다.
⑤ **창은 둘이다**(마스터 11-30 「기본 + 고급 옵션」): 기본 창(제목 상자 「디버그」 + 8줄 — 고속이동 · 벽통과 · 전투없음 · 레벨 UP · 소지금 1만 증가 · 워프 · 아이템 · 고급 옵션, 시스템 설정 창과 같은 넓은 박스 커서 종류 0x0F)과, 「고급 옵션」을 고르면 열리는 **원판 창 그대로**(영문 라벨 · 「>」 커서 · 출입구/겹침/SPOT/VISUAL/주문서/좌표).
   같은 선택 루프(뱅크 0x69 `$73EF~`)를 모드 표지(뱅크 0x68 1B)로 갈라 쓴다 — 그리기 · 선택 · 선택 처리 · 토글 다시 그리기 · 닫기를 `build_code` 가 만든 분기 본체가 모드별로 부른다. 고급 창에서 II = 기본 창으로, 기본 창에서 II = 디버그 끝.
   「벽통과」·「전투없음」은 원판 비트(PATH·ENCNT)가 꺼져야 통과·조우 없음이라 **뒤집어** ON/OFF 를 그린다(BASIC_ROW_INV). 영문·숫자는 창 안에서 위첨자처럼 떠서 전각(ＵＰ · １)으로 쓴다.
시험 하네스는 `pcehl` 로 「II → 아래 5번 → I(기타) → 아래 4번 → I(디버그)」(`debugmode.open_via_kita`)로 들어간다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import layout

STUB_BANK, STUB_OFF, STUB_LEN = (
    0x68,
    0x14A3,
    32,
)  # 뱅크 0x68 고정 뱅크 — 글리프 풀 영 칸 앞(`layout.GAME_SCRATCH` 바로 뒤)에서 32B 를 뗀다. 본체 25B + 진입 초기화 7B
STUB_ADDR = 0x4000 + STUB_OFF
KEY = (0x6A, 0x09E)  # `$609E` TST #$04,$26E5 — RUN 을 쥐는 동안의 개발자 SELECT 검사. 11-07: 이 검사를 죽인다(둘째 바이트 04 → 00 이라 늘 0) — 안 그러면 RUN+SELECT 가 1초 보호 없이 메뉴를 연다
KEY_ORIG = bytes.fromhex("9304e526")
KITA_SITE = (0x6A, 0x1B8)  # `$61B8 CLC; ADC #$06; BRA $6156` — 「기타」 창의 선택(1~4)을 핸들러 표 인덱스(7~10)로 바꾸는 5바이트
KITA_SITE_ORIG = bytes.fromhex("1869068099")
KITA_DEBUG_ITEM = 5  # 「기타」 다섯째 항목
KITA_HEIGHT = (0x89, 0x8B)  # 창 머리 마지막 바이트(높이 = 125 + 3×줄수; 5줄 0x8C 는 「디버그」 아래 여백이 남아 한 칸 줄임 — 마스터 11-28 「여백도 없도록」, 실측: 0x8C→0x8B 로 아래 테두리 140→132px, 글 바닥 127 과 5px = 위 여백과 같다) 4줄 → 5줄
KITA_HEAD = bytes.fromhex("188286878901")  # 「기타」 창 문자열 머리(`18` + 인자 4B) + 첫 줄 머리 `01`
KITA_LABEL = "디버그"
MENU_GATE = (0x6A, 0x0AD)  # `$60AD` BBR7 $86,$609B
MENU_GATE_ORIG = bytes.fromhex("7f86eb")
BATTLE_GATE = (0x6F, 0x902)  # `$6902` BBS7 $86,$690D
BATTLE_GATE_ORIG = bytes.fromhex("ff8608")
BATTLE_STUB = (0x6F, 0x1F3A, 13)  # 뱅크 0x6F 끝 0xFF 패딩 198B 의 앞쪽(layout.PADDING)
BATTLE_STUB_ADDR = 0x6000 + BATTLE_STUB[1]
BATTLE_WINDOW, BATTLE_NORMAL = 0x690D, 0x6905  # 디버그 전투 설정 창 · 원래 일반 창
OPEN = 0x60AD  # 메뉴 입구


def stub() -> bytes:
    """「기타」 창 선택 처리 본체(뱅크 0x68 고정 뱅크) — `CMP #5; BNE other; SMB4 $80; JMP $60AD; other: CLC; ADC #$06; JMP $6156`.
    `SMB4 $80` 은 메뉴 열림(필드 정지) 플래그 — 원판 RUN 개발 루프·퀵메뉴가 둘 다 세운다(마스터 11-09: 입구가 빠뜨려 적이 움직였다)."""
    code = bytes(
        [0xC9, KITA_DEBUG_ITEM, 0xD0, 0x0B, 0xC7, 0x80]
        + [0xEA, 0xEA, 0xC7, 0x86, 0xD7, 0x86]  # NOP·NOP·SMB4·SMB5 $86 — SPOT·VISUAL 을 켠 채로 연다(동굴 어둠은 SPOT·VISUAL, 11-29 실측). 🔴 PATH(SMB0)는 건드리지 않는다 — 열 때마다 켜면 벽통과를 켜 둔 채 창을 다시 열 때 OFF 로 돌아가 통과가 끊긴다(마스터 12-01 QA). 막간(디버그 마을 NPC)은 PATH+VISUAL(0x21)이 켜져 있어야 열린다 — 벽통과를 켠 채로는 안 열리니 막간을 볼 땐 벽통과를 끈다
        + [0x4C, OPEN & 0xFF, OPEN >> 8]
        + [0x18, 0x69, 0x06, 0x4C, 0x56, 0x61]
    )
    assert len(code) == 21, len(code)
    return code


def battle_stub() -> bytes:
    """`LDA $2228; AND #$08; BEQ no; JMP $690D; no: JMP $6905` — 13B(RUN 을 쥐면 디버그 창)."""
    code = bytes.fromhex("ad28222908f003") + bytes(
        [
            0x4C,
            BATTLE_WINDOW & 0xFF,
            BATTLE_WINDOW >> 8,
            0x4C,
            BATTLE_NORMAL & 0xFF,
            BATTLE_NORMAL >> 8,
        ]
    )
    assert len(code) == BATTLE_STUB[2], len(code)
    return code


# 🔴 마스터 11-30 — 디버그 창 = **기본 7줄만**(「고급 옵션」 없이, 판정 (라)): PCE I 과 같은 줄(고속이동 · 벽통과 · 전투없음 · 레벨 UP · 소지금 1만 증가 · 워프 · 아이템)을
# 제목 상자 「디버그」 + 시스템 설정 창의 넓은 박스 커서(종류 0x0F)로 그린다. 원판 디버그 창(영문 라벨 · ENTRY/MASK/SPOT/VISUAL 토글 · 주문서 · 좌표) 코드·문자열·표는 걷어 그 칸을 글리프 풀로 돌려준다.
# 같은 선택 루프(뱅크 0x69 `$73EF~`)의 그리기 · 선택 · 선택 처리 · 토글 다시 그리기 · 닫기를 `build_code` 가 만든 본체로 갈아끼운다.
# 입구가 `$86` 의 PATH · SPOT · VISUAL 을 켠 채 열므로(막간 재생 = PATH+VISUAL · 동굴 어둠 = SPOT+VISUAL) 토글 줄이 없어도 그 기능은 그대로다.
BASIC_ROWS = ("고속이동", "벽통과", "전투없음", "경험치 증가", "소지금 １만 증가", "워프", "아이템")
WIN_X = 0x82  # 창 머리 x(제목 상자와 같다). 0x85(시스템 창 본문 위치)로 옮겨 봤지만 커서가 창과 같이 움직여 왼쪽 틈은 0 그대로였다(12-01 실측) — 커서 왼쪽 틈은 창 x 로 못 바꾼다
WIN_W, WIN_H = 0x92, 0x8F  # 창 머리 너비·높이 인자 — 값 = 125 + 픽셀/4(한 줄 = 12px = 높이 3). 인자가 125 미만이면 화면 가득 파란 창이 뜬다(11-30 실측)
TITLE = "디버그"  # 제목 상자 — 시스템 설정 창(`$726C`)과 같은 꼴의 별도 창 문자열 `18 82 86 87 83 15 82 글자 14 00`, 본문 창은 그 바로 아래(y=9칸)
VALUE_X = 0x17  # ON/OFF 가 시작하는 x(4px 단위) — 원판 `$0F`
BASIC_KIND = 0x0F  # 시스템 선택 루틴 `$49C1` 의 종류 — 시스템 설정 창(나레이션·레벨업·BGM…)과 같은, 값 칸까지 줄 전체를 감싸는 넓은 박스(0x0D 는 필드 메뉴의 좁은 박스)
BASIC_ROW_Y = bytes.fromhex("010509")  # 토글 줄(SPEED PATH ENCNT)의 ON/OFF y(한글 줄 간격 4 단위)
BASIC_ROW_BITS = bytes.fromhex("400108")  # 그 줄들의 `$86` 비트
BASIC_ROW_INV = bytes.fromhex("000108")  # 값을 뒤집어 보이는 줄 — 원판 PATH·ENCNT 는 비트가 꺼져야 벽 통과·조우 없음이다(OFF = 통과·안 만남). 「벽통과 ON」 「전투없음 ON」 이 사실이 되게
SPEED_BIT = 0x40  # `$86` bit6 — 읽는 곳이 하나도 없던 비트(원판 전수 검색: BBR6/BBS6 $86 0건)
MENU_STR = (0x69, 0x1543, 105)  # 원판 창 문자열(걷는다)
DRAW_SITE = (0x69, 0x13EF, 6)  # `JSR $4ED5 / BIT $7543` — 창 문자열 그리기
DRAW_ORIG = bytes.fromhex("20d54e" "2c4375")
WARP_CLOSE_SITE = (0x69, 0x1439, 3)  # WARP 핸들러 머리 `JSR $491D`(창 닫기) — 제목까지 둘을 닫아야 한다
WARP_CLOSE_ORIG = bytes.fromhex("201d49")
ITEM_CANCEL_SITE = (0x69, 0x166D)  # ITEM 목록 취소 `$766C JMP $7436`(디버그 끝) 의 인자 — 창으로 돌아가게 `$73FE` 로(목록 앞의 창 닫기 호출을 뺐으니 창이 그대로 있다)
TOG_SITE = (0x69, 0x149C, 5)  # `$749C BSR $74A1 / JMP $73FE` — 토글 핸들러 공통 끝
TOG_ORIG = bytes.fromhex("44034cfe73")
SEL_SITE = (0x69, 0x13FE, 8)  # `LDA #$01 / JSR $49C1 / INC $284E,X`
SEL_ORIG = bytes.fromhex("a901" "20c149" "fe4e28")
SEL_MEM_SITE = (0x69, 0x140F)  # `$740E STA $73FF` 의 인자 — 커서 기억 자리(새 선택 본체 안으로)
DISP_SITE = (0x69, 0x1411, 3)  # `BMI $7433 / DEC`
DISP_ORIG = bytes.fromhex("3020" "3a")
# 죽는 원판 디버그 창 코드 — (오프셋, 길이, 처음 몇 바이트) 를 원판 바이트와 대조한 뒤 비운다(마스터 11-30 (라): 글리프 풀로 돌려준다)
DEAD_CODE = (
    (0x1414, 31, "208d49"),  # 선택 처리 `JSR $498D` + 원판 표 14 칸
    (0x1467, 39, "a90880"),  # ATRB A·B·C 핸들러 + VISUAL 토글
    (0x1492, 8, "a90280"),  # ENTRY · MASK 토글
    (0x14A1, 327, "458685"),  # 원판 ON/OFF 그리기 루프 · ATRB 글자 · ON/OFF 출력(`$74F0`) · 좌표 표시 루틴·문구 · 원판 창 문자열 · 토글 표 둘 · ON/OFF 문구(`$75B8`) · SPOT 토글 — `$14A1~$15E8` 한 덩이(ON/OFF 는 새 전각 문자열이 대신한다)
)
CODE = (0x69, 0x1DB4)  # 뱅크 0x69 FF 패딩 588B 의 앞 — 코드 → 표 → 기본 창 문자열 → 제목
CODE_ROOM = 0x78
BASIC_STR_ROOM = 0x58
SPEED_READ = (0x6A, 0x086)  # `$6086 BBR7 $86,$6091`(원판 개발기 고속 이동) — 오피코드만 BBR6(6F)로: SPEED 켬 + 필드 이동이면 `$31EA = $40`
SPEED_READ_ORIG = bytes.fromhex("7f8608")
MSG_GATE_SITE = 0x0ED6  # 뱅크 0x68 `$4ED6` — 메시지 출력 공통 진입 `PHY / PHA / TSX`(`$4ED1`·`$4ED5` 둘 다 여기로 온다)


ON_TEXT, OFF_TEXT = "ＯＮ", "ＯＦＦ"  # 시스템 메뉴 값(나레이션 ＯＮ 등)과 같은 전각 글자(마스터 11-30 「ON/OFF 는 시스템메뉴에서 쓰는 폰트로」, 규칙 1-4). 원판 디버그의 ASCII 반각은 쓰지 않는다


def onoff(enc) -> tuple[bytes, bytes]:
    """ON/OFF 값 문자열(원판 `$75B8`·`$75BD` 꼴 `05 글자 … 00`) — 뒤에 전각 빈칸(SJIS `8140`)을 붙여 이전 값(OFF 36px)의 셋째 글자를 덮는다 — ASCII 빈칸 `20`·글리프 빈칸 `60` 은 조각이 남았다(11-30 실측)."""
    return b"\x05" + enc(ON_TEXT) + b"\x81\x40" + b"\x00", b"\x05" + enc(OFF_TEXT) + b"\x00"


def rows_new(enc) -> list[bytes]:
    """기본 창 줄 이름(인코딩) — build.py 가 글자 수집 단계에서도 부른다(ON/OFF 글자도 같이 모은다)."""
    onoff(enc)
    return [enc(t) for t in BASIC_ROWS]


def basic_string(enc) -> bytes:
    body = b"".join(b"\x60\x01" + r + b"\x0d" for r in rows_new(enc))[:-1]  # 끝 줄 바꿈은 뺀다. 줄 머리 `60`(글리프 빈칸, 4px)이 커서 박스 x 를 4px 오른쪽으로 민다 — 줄 표지 `01` 의 위치가 박스 x 를 정한다(표지 앞에 ASCII 빈칸 `20` 은 8px 이라 시스템 창(틀→박스 4px)보다 넓다). 마스터 12-01 QA 「커서 왼쪽 패딩」
    # 머리 끝 `05` 는 원판 그대로. 🔴 `15 84`(시스템 창 머리)로 바꿨던 12-01 시도는 틀렸다 — 커서 틈은 안 바뀌고(실측: 틀 x=34·커서 박스 x=37 그대로) 글자가 빨개졌다(`15 pp` 는 글자색 지정: 84=빨강 · 81=흰색 · 80=안 보임, 마스터 12-01 QA)
    return bytes([0x18, WIN_X, 0x89, WIN_W, WIN_H, 0x05]) + body + b"\x00"  # y=0x89(9칸) — 제목 상자(y=6칸 · 높이 3칸) 바로 아래


def title_string(enc) -> bytes:
    return bytes.fromhex("188286" "8783" "1582") + enc(TITLE) + bytes.fromhex("1400")  # 시스템 설정 창 제목 상자와 같은 꼴(`$73D9`)


def build_code(org: int, strs: tuple[int, int, int, int], tabs: tuple[int, int, int]) -> tuple[bytes, dict]:
    """선택 루프 갈아끼움 본체(뱅크 0x69, 논리 주소). strs = (제목, 본문) 문자열 주소, tabs = (y표, 비트표, 뒤집기 표). → (바이트, 라벨)"""
    import asm

    a = asm.Asm(org)
    op = a.op
    title_s, basic_s, on_s, off_s = strs
    ytab, bits, inv = tabs

    def raw(*bs: int) -> None:
        a.data(bytes(bs))

    def bit_ptr(addr: int) -> None:
        raw(0x2C, addr & 0xFF, addr >> 8)  # BIT addr — 앞 `JSR $4ED5` 가 읽는 문자열 주소

    # 창 닫기 — 본문 + 제목 둘
    a.label("close")
    op("JSR", "abs", 0x491D)
    op("JMP", "abs", 0x491D)
    # 창 그리기 — `$73EF` 에서 옴. 그린 뒤 ON/OFF 줄까지 그려 선택(`$73FE`)으로
    a.label("draw")
    op("JSR", "abs", 0x4ED5)
    bit_ptr(title_s)
    op("JSR", "abs", 0x4ED5)
    bit_ptr(basic_s)
    op("BRA", "rel", "vals")
    # 토글 핸들러 공통 끝(`$749C` 에서 옴) — A = 비트. 비트를 뒤집고 ON/OFF 줄을 다시 그린다
    a.label("tog")
    op("EOR", "zp", 0x86)
    op("STA", "zp", 0x86)
    a.label("vals")  # ON/OFF 줄 — PATH·ENCNT 는 비트가 꺼져 있을 때 ON
    op("LDY", "imm", len(BASIC_ROW_Y) - 1)
    a.label("vals_loop")
    op("PHY")
    op("LDA", "absy", ytab)
    op("STA", "zp", 0x74)
    op("LDA", "imm", VALUE_X)
    op("STA", "zp", 0x73)
    op("LDA", "absy", bits)
    op("AND", "zp", 0x86)
    raw(0x59, inv & 0xFF, inv >> 8)  # EOR inv,Y — 뒤집는 줄
    op("JSR", "abs", "val")  # 첫 명령이 BEQ — 위 EOR 의 Z 를 그대로 쓴다
    op("PLY")
    op("DEY")
    op("BPL", "rel", "vals_loop")
    op("JMP", "abs", 0x73FE)
    a.label("val")  # 값 그리기 — Z 면 OFF · 아니면 ON(시스템 메뉴와 같은 전각 글자)
    op("BEQ", "rel", "val_off")
    op("JSR", "abs", 0x4ED5)
    bit_ptr(on_s)
    op("RTS")
    a.label("val_off")
    op("JSR", "abs", 0x4ED5)
    bit_ptr(off_s)
    op("RTS")
    # 선택 — `$73FE` 에서 옴. 버튼을 놓을 때까지 기다린 뒤(목록을 닫으며 쥔 II 가 취소로 한 번 더 읽히던 것 방지) 선택. 첫 `LDA #imm` 의 즉치가 커서 기억(`$740E` 가 쓴다)
    a.label("sel")
    op("JSR", "abs", 0x571E)
    op("LDA", "abs", 0x26E5)
    op("BNE", "rel", "sel")
    op("LDA", "imm", 1)
    a.labels["selmem"] = a.pc - 1
    op("LDY", "imm", BASIC_KIND)
    op("JSR", "abs", 0x49C1)
    op("JMP", "abs", 0x7406)
    # 선택 처리 — `$7411` 에서 옴(N 플래그 = 취소 → 디버그를 나간다)
    a.label("disp")
    op("BMI", "rel", "leave")
    op("DEC", "imp")
    op("JSR", "abs", 0x498D)
    for h in ("h_speed", 0x748E, 0x749A, 0x7612, 0x75E8, 0x7439, 0x764D):
        if isinstance(h, str):
            a.fix.append((len(a.out), h, "abs"))
            a.out += b"\0\0"
        else:
            a.out += h.to_bytes(2, "little")
    a.label("leave")
    op("JSR", "abs", "close")
    op("JMP", "abs", 0x4A6A)
    a.label("h_speed")
    op("LDA", "imm", SPEED_BIT)
    op("JMP", "abs", 0x749C)
    return a.bytes(), a.labels


QUIET_STUB_OFF, QUIET_STUB_LEN = 0x14C3, 20  # 뱅크 0x68 영 패딩(`layout.ZERO_PADDING` 192B 중 본체 32B 다음)
QUIET_ADDR = 0x4000 + QUIET_STUB_OFF
# 🔴 12-01 표지는 **작업 RAM 이 아니라 이 영 패딩 안의 한 바이트**(본체 18B 다음 +19, CD 램 뱅크라 쓸 수 있다)다. 옛 `$3110` 은 「늘 0」이라고 확인했지만 새 게임 도입 이벤트 중에 게임이 그 자리를 다른 값(0xF2)으로 써서
#   — 새 게임 직후 필드 메뉴가 창 없이 커서만 떴다(메시지 출력 진입이 「LVL! 중」으로 읽혀 통째로 건너뜀 · 마스터 12-01). 작업 RAM 칸은 정적·동적 확인이 모든 경로를 못 덮는다 — 우리 코드 칸이면 게임이 안 쓴다
QUIET = QUIET_ADDR + 19
LVL_OFF = 0x1612  # 뱅크 0x69 `$7612` LVL! 핸들러
LVL_ORIG = bytes.fromhex("202d4944112024482c8870201e57bdd42af0f84cef73")


def quiet_stub() -> bytes:
    """진입: 표지가 0 이면 원래 `PHY PHA TSX` 를 하고 `$4ED9` 로, 아니면 그냥 돌아간다(뒤따르는 `BIT 포인터` 는 무해).
    끝(+12): LVL 정리 — 표지 0 으로 하고 `JMP $73FE`(GOLD! 와 같은 끝 — `$73EF` 는 디버그 창 문자열을 다시 그린다)."""
    code = bytes([0xAD, QUIET & 0xFF, QUIET >> 8, 0xD0, 0x06, 0x5A, 0x48, 0xBA, 0x4C, 0xD9, 0x4E, 0x60])
    code += bytes([0x9C, QUIET & 0xFF, QUIET >> 8, 0x4C, 0xFE, 0x73])
    return code


LVL_MAIN_OFF = LVL_OFF + 6  # 핸들러(6B) 바로 뒤 — 옛 핸들러 꼬리 + `$7628` 루프 자리(0x1618~0x164C, 53B)
EXP_ST_OFF = 0x166F  # 옛 MAGIC(주문서) 목록 핸들러 자리(디버그 창에서 빠져 죽은 코드) — 저장 서브루틴 16B
EXP_ST_ORIG = bytes.fromhex("202d49")


def lvl_handler() -> bytes:
    """「경험치 증가」(마스터 12-02 — 전 기종 누적 방식): `JSR 쌓기` 뒤 곧바로 디버그 창으로 돌아간다(`JMP $73FE`). **레벨업 작업은 부르지 않는다** — 게임 원래 경로가 다음 전투 끝에 처리."""
    main = 0x6000 + LVL_MAIN_OFF
    tail = 0x6000 + EXP_TAIL_OFF
    return bytes([0x20, main & 0xFF, main >> 8, 0x4C, tail & 0xFF, tail >> 8])


EXP_TAIL_OFF = EXP_ST_OFF + 16  # 저장 서브루틴 바로 뒤(옛 MAGIC 핸들러 꼬리, 0x167F~0x1695 죽은 코드 23B) — HUD 다시 그리기 + 창으로 복귀


def exp_tail_code() -> bytes:
    """EXP 를 쓴 뒤 파티원마다(Y 0~3) HUD 줄 다시 그리기 — 먼 호출 `$4806` + `BIT $6575`(뱅크 0x6A, 전투 끝·레벨업에서 `LDY 멤버` 뒤 부르는 멤버 HUD 갱신) 뒤 `JMP $73FE`.
    (마스터 12-02 「경험치 증가 해도 경험치가 안 올라가는 것 같아」: RAM 값은 올랐지만 HUD 의 EP 칸이 안 갱신돼 그대로였다.)"""
    return bytes([0xC2, 0x5A, 0x20, 0x06, 0x48, 0x2C, 0x75, 0x65, 0x7A, 0xC8, 0xC0, 0x04, 0x90, 0xF3, 0x4C, 0xFE, 0x73])


def exp_store_code() -> bytes:
    """EXP(`$E806/$E80E/$E816,Y`) = `$00~$02`(성장표 결과) 쓰고 돌아간다."""
    return bytes([0xA5, 0x00, 0x99, 0x06, 0xE8, 0xA5, 0x01, 0x99, 0x0E, 0xE8, 0xA5, 0x02, 0x99, 0x16, 0xE8, 0x60])


def exp_stack_code() -> bytes:
    """멤버(Y 0~3)마다: V = 저장 레벨에서 시작해 **현재 EXP ≥ need(V) 인 동안 V+1**(상한 99), 처음 EXP < need(V) 인 V 의 need(V)(= V+1 레벨에 닿는 경험치)를 EXP 에 쓴다 —
    누르는 횟수만큼 레벨이 쌓인다(5번 = 5레벨 몫). need(V) = 뱅크 0x6A `$693D`(원판 성장표) 먼 호출 → `$00~$02`. 레벨업은 게임이 다음 전투 끝에 같은 작업(`$7088`)으로 처리
    (`$70A1` 에서 같은 멤버를 EXP 로 다시 판정하며 반복 = 다중 레벨업). 53B 안에 들어야 한다(`$164D` ITEM 핸들러 앞)."""
    st = 0x6000 + EXP_ST_OFF
    c = bytearray()
    lab = {}
    fix = []

    def L(n):
        lab[n] = len(c)

    def br(op, target):
        c.append(op)
        fix.append((len(c), target))
        c.append(0)

    c += bytes([0xC2])  # CLY
    L("m")
    c += bytes([0xB9, 0xBE, 0xE7])  # LDA $E7BE,Y (저장 레벨 = V 시작)
    L("v")
    c += bytes([0x48, 0x5A, 0x20, 0x06, 0x48, 0x2C, 0x3D, 0x69, 0x7A])  # PHA / PHY / JSR $4806 / BIT $693D / PLY
    c += bytes([0x38, 0xB9, 0x06, 0xE8, 0xE5, 0x00, 0xB9, 0x0E, 0xE8, 0xE5, 0x01, 0xB9, 0x16, 0xE8, 0xE5, 0x02])  # SEC / EXP-need(3B)
    br(0x90, "store")  # BCC store
    c += bytes([0x68, 0x1A, 0xC9, 0x63])  # PLA / INC / CMP #$63
    br(0x90, "v")  # BCC v
    br(0x80, "next")  # BRA next (V 가 상한이면 그대로)
    L("store")
    c += bytes([0x68, 0x20, st & 0xFF, st >> 8])  # PLA / JSR 저장
    L("next")
    c += bytes([0xC8, 0xC0, 0x04])  # INY / CPY #4
    br(0x90, "m")  # BCC m
    c += bytes([0x60])  # RTS
    for pos, t in fix:
        d = lab[t] - (pos + 1)
        assert -128 <= d <= 127, (t, d)
        c[pos] = d & 0xFF
    assert len(c) <= 0x164D - LVL_MAIN_OFF, len(c)
    return bytes(c)


GOLD_OFF = 0x15E8  # 뱅크 0x69 `$75E8` GOLD! 핸들러 앞부분(27B) — 원판은 `$E9A0~` 3B 를 3번 오른쪽 시프트(= 1000)해 `$332C~$332E` 에 둔다
GOLD_ORIG = bytes.fromhex("ada0e98d2c33ada1e98d2d33ada2e9a2034a6e2d336e2c33cad0f68d2e33")
GOLD_ADD = 10000  # 마스터 11-27 「소지금 증가량은 전 기종 +10000」


def gold_new() -> bytes:
    """`$332C/D/E` = 10000(24비트 리틀엔디언)을 직접 쓴다 — 시프트 고리는 걷고 NOP 으로 채운다. 끝 `STA $332E`(`$7603`)는 그대로 둔다."""
    code = bytes([0xA9, GOLD_ADD & 0xFF, 0x8D, 0x2C, 0x33, 0xA9, (GOLD_ADD >> 8) & 0xFF, 0x8D, 0x2D, 0x33, 0xA9, GOLD_ADD >> 16])
    tail = bytes([0x8D, 0x2E, 0x33])  # STA $332E
    return code + b"\xea" * (len(GOLD_ORIG) - len(code) - len(tail)) + tail


LIST_ITEM_OFF, LIST_MAGIC_OFF = 0x164D, 0x166F  # 뱅크 0x69 `$764D`·`$766F` — ITEM!·MAGIC! 핸들러(`JSR $492D` 로 시작)
ITEM_CB_SITE = (0x6A, 0xA13)  # `$6A13 JSR $6CE9` — 범용 목록 작업(`$69B3`)이 고른 뒤 부르는 「쓸 수 있나」 검사(원판 디버그 목록에선 늘 CLC → 고른 뒤 창을 닫고 호출자가 다시 연다)
ITEM_CB_ORIG = bytes.fromhex("20e96c")
ITEM_CB_OFF, ITEM_CB_LEN = 0x14D7, 22  # 뱅크 0x68 영 패딩(QUIET 본체 `0x14C3+20` 다음, lzring `0x14ED` 앞 22B) — 6A 뱅크 자유 칸은 이 단계에서 이미 다 찼다
ITEM_LIST_PARAM = 0x6CAA  # 디버그 ITEM! 목록의 인자 블록 주소(`$6CA3 LDX #$AA / LDY #$6C / JMP $69B3`) — 작업 안에서 `$8D/$8E` 로 보인다. MAGIC! 은 `$6CAC`
ITEM_GIVE = 0x6C01  # 아이템 지급(A=아이템 번호)
ITEM_LOOP = 0x69E3  # 목록 작업의 고르기 되풀이 자리(`LDA ($8D)`)


def item_cb_stub() -> bytes:
    """디버그 ITEM! 목록에서만: 고른 아이템을 목록 작업 안에서 지급하고 **창을 다시 그리지 않고** 고르기로 돌아간다(마스터 12-02 「새로 그리지 않고 추가만」).
    인자 블록 낮은 바이트(`$8D`) 가 `$AA` 인 목록 = 디버그 ITEM!(다른 목록은 `$FA`·`$EC`, MAGIC! 은 `$AC`) — 그 밖은 원판 `$6CE9` 로 넘긴다. 호출 자리 JSR 의 되돌아갈 주소 둘은 버린다."""
    give = ITEM_GIVE
    code = bytes([0x48, 0xA5, 0x8D, 0xC9, ITEM_LIST_PARAM & 0xFF, 0xD0, 0x09])  # PHA / LDA $8D / CMP #$AA / BNE other
    code += bytes([0x68, 0x20, give & 0xFF, give >> 8, 0x68, 0x68, 0x4C, ITEM_LOOP & 0xFF, ITEM_LOOP >> 8])  # PLA / JSR $6C01 / PLA / PLA / JMP $69E3
    code += bytes([0x68, 0x4C, 0xE9, 0x6C])  # other: PLA / JMP $6CE9
    return code


WALL_HEAD = (0x6D, 0x0985)  # `$6985 BBR0 $86,$6980`(PATH 꺼짐이면 걷기 판정 통째 건너뜀)
WALL_BNE = (0x6D, 0x0A28)  # `$6A27 BNE $6A33`(타일 막힘 → SEC)의 상대 거리 0A → 10 — 죽은 NOP 칸의 스텁으로. ⚠ `$6A26`(AND 인자)은 걷기 루틴이 실행 중에 덮어쓴다(`$69A6 STA $6A26`) — 거기를 건드리면 안 된다
WALL_STUB_AT = (0x6D, 0x0A39)  # `$6A39~$6A3F` NOP×7(`$6A37 BRA $6A40` 이 건너뛰는 죽은 칸)
WALL_STUB = bytes([0x0F, 0x86, 0xED, 0x4C, 0x33, 0x6A])  # (옛 12-01 꼴 — 시험이 원형 비교용으로 쓴다) BBR0 $86,$6A29(PATH 꺼짐 = 막힘 무시) / JMP $6A33(SEC·RTS)
WALL_EVENT_FLAG = 0x81  # bit0 = 이벤트(스크립트·대화) 진행 중 — 필드 0, 대화·자동 이동 중 1(12-03 실측, 걷기 루프가 `BBS0 $81` 로 기다린다)


WALL_NEW_AT = (0x6D, 0x1DC5)  # 새 스텁 12B — `layout.PADDING` 이 이 앞 12B 를 비워 둔다(문자열 이사가 뱅크 끝까지 채우므로 alloc 이 아니라 고정 칸)


def wall_stub(at: int) -> bytes:
    """벽통과 스텁 — 타일 막힘 분기(`$6A27 BNE`)가 오는 곳. 이벤트 진행 중(`$81` bit0)이면 PATH 와 상관없이 막힘 그대로(자동 이동이 벽에 부딪혀 방향을 바꾸는 방식이라 통과하면 꼬인다 — 마스터 12-03), 아니면 PATH 꺼짐 = 막힘 무시. `at` = 이 스텁의 뱅크 안 오프셋(주소 = 0x6000+at)."""
    base = 0x6000 + at
    blk = base + 9  # 아래 JMP $6A33 위치(BBS0 두 개 = 6B, JMP $6A29 = 3B 뒤)
    def bbs(zp, here):
        return bytes([0x8F, zp, (blk - (here + 3)) & 0xFF])
    return bbs(WALL_EVENT_FLAG, base) + bbs(0x86, base + 3) + bytes([0x4C, 0x29, 0x6A, 0x4C, 0x33, 0x6A])
SPEED_HELD = (0x6A, 0x089)  # `$6089 TST #$01,$2228 / BEQ $6091`(I 를 쥔 채일 때만) — NOP×6 로 SPEED 켬이면 늘 빠르게(마스터는 켜고 끄는 줄을 원한다)
SPEED_HELD_ORIG = bytes.fromhex("93012822f002")
MON_SPEED_READS = (  # 몬스터 이동(뱅크 0x6D)이 읽는 속도 — 원판은 `$31EA`(주인공 현재 속도; 평소 `$31E9` 와 같다) 를 읽어 추격 속도·이동 속도를 정한다.
    (0x6D, 0x062E),  # `$662D LDA $31EA / ASL …` 추격 속도(최대 $80)
    (0x6D, 0x080B),  # `$680A LDA $31EA / STA $29F0,X` 이동 속도
)  # SPEED 켬 = `$31EA=$40` 이라 몬스터까지 빨라졌다(마스터 11-28 「주인공만」) — 피연산자 하위 바이트 EA → E9(`$31E9` = 기본 속도 $20). SPEED 끔·원판 경로는 두 값이 같아 동작 불변.




TABS_OFF = CODE[1] + CODE_ROOM  # y표·비트표·뒤집기 표(3+3+3)
BASIC_STR_OFF = TABS_OFF + 9
TITLE_OFF = BASIC_STR_OFF + BASIC_STR_ROOM
TITLE_ROOM = 0x10
ONOFF_OFF = TITLE_OFF + TITLE_ROOM
ONOFF_ROOM = 0x14
END_OFF = ONOFF_OFF + ONOFF_ROOM
assert END_OFF <= 0x2000, hex(END_OFF)


def kita_with_debug(newb: bytes, enc) -> bytes:
    """번역된 「기타」 창 문자열(`18 82 86 78 89 01 …`)에 다섯째 줄 「디버그」를 더하고 창 높이(머리 마지막 바이트)를 5줄로 — `systext.plan` 이 부른다."""
    assert newb[:6] == KITA_HEAD and newb[4] == KITA_HEIGHT[0], newb[:8].hex()
    return newb[:4] + bytes([KITA_HEIGHT[1]]) + newb[5:] + b"\x0d\x01" + enc(KITA_LABEL)


def reserve(prog: layout.Prog) -> None:
    prog.reserve(STUB_BANK, STUB_OFF, STUB_LEN)
    prog.reserve(*BATTLE_STUB)
    prog.reserve(0x68, QUIET_STUB_OFF, QUIET_STUB_LEN)
    prog.reserve(0x68, ITEM_CB_OFF, ITEM_CB_LEN)
    prog.reserve(CODE[0], CODE[1], END_OFF - CODE[1])
    for off, n, head in DEAD_CODE:  # 원판 디버그 창 코드 — 시작 바이트가 기대와 다르면 멈춘다(자리를 잘못 잡으면 산 코드를 지운다)
        assert prog.o(0x69, off, len(head) // 2) == bytes.fromhex(head), f"죽는 원판 디버그 창 코드 시작 바이트가 다르다 69+{off:04X}"
        prog.vacate(0x69, off, n)


def install(prog: layout.Prog, enc) -> None:
    assert set(prog.o(STUB_BANK, STUB_OFF, STUB_LEN)) == {0}, "새 본체 자리가 영 칸이 아니다"
    for (b, o), orig in ((KEY, KEY_ORIG), (MENU_GATE, MENU_GATE_ORIG), (BATTLE_GATE, BATTLE_GATE_ORIG)):
        assert prog.o(b, o, len(orig)) == orig, f"디버그 자리 원본 바이트가 기대와 다르다 {b:02X}+{o:04X}"
    assert prog.o(*KITA_SITE, 5) == KITA_SITE_ORIG, "「기타」 선택 처리 원본 바이트가 기대와 다르다"
    prog.put(STUB_BANK, STUB_OFF, stub(), "디버그 항목 선택 본체(「기타」 다섯째) — 아니면 원래 처리")
    prog.put(KITA_SITE[0], KITA_SITE[1], bytes([0x4C, STUB_ADDR & 0xFF, STUB_ADDR >> 8, 0xEA, 0xEA]), "「기타」 창 선택 처리 → 디버그 본체로(JMP, 나머지 NOP)")
    prog.put(KEY[0], KEY[1] + 1, b"\x00", "RUN 개발 루프의 SELECT 검사 무력화(1초 보호 없는 열기 차단)")
    prog.put(MENU_GATE[0], MENU_GATE[1], bytes([0xEA, 0xEA, 0xEA]), "디버그 메뉴 입구의 개발기 게이트 검사 해제")
    assert set(prog.o(*BATTLE_STUB)) == {0xFF}, "전투 설정 본체 자리가 비어 있지 않다"
    prog.put(BATTLE_STUB[0], BATTLE_STUB[1], battle_stub(), "디버그 전투 설정 창 본체(RUN+II)")
    prog.put(BATTLE_GATE[0], BATTLE_GATE[1], bytes([0x4C, BATTLE_STUB_ADDR & 0xFF, BATTLE_STUB_ADDR >> 8]), "디버그 전투 설정 창 분기 — 개발기 게이트 대신 RUN 쥠으로(JMP $7F3A)")

    # ── 기본 창(원판 선택 루프를 갈아끼운다)
    old = prog.o(*MENU_STR)
    assert old[:6] == bytes.fromhex("188286" "8c8d05") and old[-1] == 0, old[:8].hex()
    assert set(prog.o(CODE[0], CODE[1], END_OFF - CODE[1])) == {0xFF}, "디버그 새 칸이 비어 있지 않다"
    bs = basic_string(enc)
    assert len(bs) <= BASIC_STR_ROOM, len(bs)
    bank = CODE[0]
    abs_ = lambda off: 0x6000 + off  # noqa: E731
    prog.put(bank, BASIC_STR_OFF, bs, "디버그 기본 창 문자열(한 줄 한 항목 · 시스템 창 꼴 — 마스터 11-30 (라) 기본 7줄만)")
    ts = title_string(enc)
    assert len(ts) <= TITLE_ROOM, len(ts)
    prog.put(bank, TITLE_OFF, ts, "디버그 기본 창 제목 상자 문자열(시스템 설정 창 제목과 같은 꼴 — 마스터 11-30)")
    on_b, off_b = onoff(enc)
    assert len(on_b) + len(off_b) <= ONOFF_ROOM, (len(on_b), len(off_b))
    prog.put(bank, ONOFF_OFF, on_b + off_b, "디버그 ON/OFF 값 문자열(시스템 메뉴와 같은 전각 글자 — 마스터 11-30)")
    tabs = (abs_(TABS_OFF), abs_(TABS_OFF + 3), abs_(TABS_OFF + 6))
    prog.put(bank, TABS_OFF, BASIC_ROW_Y, "디버그 기본 창 ON/OFF 줄 y 표")
    prog.put(bank, TABS_OFF + 3, BASIC_ROW_BITS, "디버그 기본 창 ON/OFF `$86` 비트 표")
    prog.put(bank, TABS_OFF + 6, BASIC_ROW_INV, "디버그 기본 창 ON/OFF 뒤집기 표(벽통과·전투없음)")
    code, labs = build_code(abs_(CODE[1]), (abs_(TITLE_OFF), abs_(BASIC_STR_OFF), abs_(ONOFF_OFF), abs_(ONOFF_OFF) + len(onoff(enc)[0])), tabs)
    assert len(code) <= CODE_ROOM, len(code)
    prog.put(bank, CODE[1], code, "디버그 선택 루프 갈아끼움 본체(제목 + 기본 7줄)")
    # 루프 자리 갈아끼우기
    assert prog.o(SEL_SITE[0], SEL_SITE[1], 8) == SEL_ORIG, "루프 선택 호출이 기대와 다르다"
    prog.put(bank, SEL_SITE[1], bytes([0x4C, labs["sel"] & 0xFF, labs["sel"] >> 8]) + b"\xea" * 5, "디버그 루프 선택 → 새 본체(JMP)")
    assert prog.o(bank, SEL_MEM_SITE[1], 2) == b"\xff\x73", "커서 기억 자리 인자가 기대와 다르다"
    prog.put(bank, SEL_MEM_SITE[1], labs["selmem"].to_bytes(2, "little"), "디버그 루프 커서 기억 → 새 선택 본체 안")
    assert prog.o(DISP_SITE[0], DISP_SITE[1], 3) == DISP_ORIG, "루프 선택 처리 분기가 기대와 다르다"
    prog.put(bank, DISP_SITE[1], bytes([0x4C, labs["disp"] & 0xFF, labs["disp"] >> 8]), "디버그 루프 선택 처리 → 새 본체(JMP)")
    assert prog.o(TOG_SITE[0], TOG_SITE[1], 5) == TOG_ORIG, "토글 핸들러 끝이 기대와 다르다"
    prog.put(bank, TOG_SITE[1], bytes([0x4C, labs["tog"] & 0xFF, labs["tog"] >> 8, 0xEA, 0xEA]), "디버그 토글 핸들러 끝 → 새 본체(JMP)")
    assert prog.o(DRAW_SITE[0], DRAW_SITE[1], 6) == DRAW_ORIG, "창 그리기 호출이 기대와 다르다"
    prog.put(bank, DRAW_SITE[1], bytes([0x4C, labs["draw"] & 0xFF, labs["draw"] >> 8]) + b"\xea" * 3, "디버그 창 그리기 → 새 본체(JMP)")
    assert prog.o(WARP_CLOSE_SITE[0], WARP_CLOSE_SITE[1], 3) == WARP_CLOSE_ORIG, "WARP 핸들러 머리가 기대와 다르다"
    prog.put(bank, WARP_CLOSE_SITE[1], bytes([0x20, labs["close"] & 0xFF, labs["close"] >> 8]), "디버그 WARP — 창 닫기를 제목 포함 둘로")

    # ── 필드·몬스터 속도(SPEED) · 목록 · 레벨 · 소지금 · 메시지 건너뛰기 — 이전 라운드와 같다
    assert prog.o(SPEED_READ[0], SPEED_READ[1], 3) == SPEED_READ_ORIG, "고속 이동 분기가 기대와 다르다"
    prog.put(SPEED_READ[0], SPEED_READ[1], b"\x6f", "필드 고속 이동 — 개발기 게이트 비트7 대신 SPEED 비트6(BBR7→BBR6)")
    for mb, mo in MON_SPEED_READS:
        assert prog.o(mb, mo - 1, 3) == bytes([0xAD, 0xEA, 0x31]), f"몬스터 속도 읽기가 기대와 다르다 {mb:02X}+{mo:04X}"
        prog.put(mb, mo, b"\xe9", "몬스터 이동 속도 — 주인공 현재 속도($31EA) 대신 기본 속도($31E9)를 읽게(SPEED 켬이 주인공만)")
    assert prog.o(*ITEM_CANCEL_SITE, 2) == bytes.fromhex("3674"), "ITEM 목록 취소 인자가 기대와 다르다"
    prog.put(*ITEM_CANCEL_SITE, bytes.fromhex("fe73"), "디버그 ITEM 목록 취소 → 창으로(디버그 끝이 아니라)")
    for off, nm in ((LIST_ITEM_OFF, "ITEM!"),):
        assert prog.o(0x69, off, 3) == bytes.fromhex("202d49"), f"{nm} 핸들러 머리가 기대와 다르다"
        prog.put(0x69, off, b"\xea\xea\xea", f"디버그 {nm} — 목록 앞 창 닫기 호출 제거")
    assert prog.o(*ITEM_CB_SITE, 3) == ITEM_CB_ORIG, "목록 작업의 검사 호출이 기대와 다르다"
    cb = item_cb_stub()
    assert len(cb) <= ITEM_CB_LEN and set(prog.o(0x68, ITEM_CB_OFF, ITEM_CB_LEN)) == {0}, "디버그 ITEM! 스텁 자리가 영 칸이 아니다"
    prog.put(0x68, ITEM_CB_OFF, cb, "디버그 ITEM! — 목록 안에서 지급하고 다시 그리지 않는 스텁(고정 뱅크)")
    prog.put(*ITEM_CB_SITE, bytes([0x20, (0x4000 + ITEM_CB_OFF) & 0xFF, (0x4000 + ITEM_CB_OFF) >> 8]), "목록 작업 검사 호출 → 디버그 ITEM! 스텁(JSR)")
    assert prog.o(0x68, MSG_GATE_SITE, 3) == bytes.fromhex("5a48ba"), "메시지 출력 진입이 기대와 다르다"
    assert set(prog.o(0x68, QUIET_STUB_OFF, QUIET_STUB_LEN)) == {0}, "메시지 건너뛰기 본체 자리가 영 칸이 아니다"
    prog.put(0x68, QUIET_STUB_OFF, quiet_stub(), "메시지 출력 건너뛰기 본체(LVL 중에만) + 레벨업 끝 정리")
    prog.put(0x68, MSG_GATE_SITE, bytes([0x4C, QUIET_ADDR & 0xFF, QUIET_ADDR >> 8]), "디버그 메시지 출력 진입 후킹 → 건너뛰기 검사(JMP)")
    assert prog.o(0x69, LVL_OFF, 22) == LVL_ORIG, "LVL! 핸들러가 기대와 다르다"
    lh = lvl_handler()
    xs = exp_stack_code()
    prog.put(0x69, LVL_OFF, lh, "디버그 「경험치 증가」 — 쌓기 호출 뒤 창으로(레벨업 작업 호출 없음 — 마스터 12-02 누적 방식)")
    prog.put(0x69, LVL_MAIN_OFF, xs, "디버그 「경험치 증가」 — EXP 를 레벨 몫으로 쌓는 루프(성장표 `$693D` 반복 호출)")
    assert prog.o(0x69, EXP_ST_OFF, 3) == EXP_ST_ORIG, "MAGIC 핸들러 자리가 기대와 다르다"
    prog.put(0x69, EXP_ST_OFF, exp_store_code(), "디버그 「경험치 증가」 — EXP 저장 서브루틴(옛 MAGIC 핸들러 자리)")
    prog.put(0x69, EXP_TAIL_OFF, exp_tail_code(), "디버그 「경험치 증가」 — HUD 다시 그리기 + 창 복귀")
    assert prog.o(0x69, GOLD_OFF, len(GOLD_ORIG)) == GOLD_ORIG, "GOLD! 핸들러가 기대와 다르다"
    prog.put(0x69, GOLD_OFF, gold_new(), "디버그 GOLD! — 증가량 +10000(마스터 11-27 전 기종 규칙)")
    assert prog.o(SPEED_HELD[0], SPEED_HELD[1], 6) == SPEED_HELD_ORIG, "고속 이동 I 쥠 검사가 기대와 다르다"
    prog.put(SPEED_HELD[0], SPEED_HELD[1], b"\xea" * 6, "필드 고속 이동 — I 쥠 검사 제거(SPEED 켬이면 늘)")
    # 벽통과(PATH 꺼짐): 원판은 걷기 판정 머리(`$6985 BBR0 $86 → CLC/RTS`)에서 전부 건너뛰어 지형뿐 아니라 NPC 접촉 등록(`$62D3/$6969`)까지 사라졌다
    # (12-01 실측: 루디아성 병사에 같은 입력으로 부딪히면 충돌 켬 = 대화, 벽통과 켬 = 대화 없음). 머리 건너뛰기를 없애고, 타일 막힘(`$6A25 AND #$08 / BNE $6A33`)만 PATH 꺼짐이면 무시한다.
    assert prog.o(*WALL_HEAD, 3) == bytes.fromhex("0f86f8"), "걷기 판정 머리 PATH 검사가 기대와 다르다"
    assert prog.o(*WALL_BNE, 1) == b"\x0a" and prog.o(*WALL_STUB_AT, 7) == b"\xea" * 7, "타일 막힘 분기·죽은 NOP 칸이 기대와 다르다"
    assert set(prog.o(*WALL_NEW_AT, 12)) == {0xFF}, "벽통과 새 스텁 칸이 0xFF 가 아니다"
    wall_at = WALL_NEW_AT[1]
    prog.put(0x6D, wall_at, wall_stub(wall_at), "벽통과 — 타일 막힘 무시 스텁(PATH 꺼짐·이벤트 진행 중이 아닐 때만), NPC 접촉은 그대로")
    prog.put(*WALL_STUB_AT, bytes([0x4C, wall_at & 0xFF, 0x60 | (wall_at >> 8)]), "벽통과 — 죽은 NOP 칸에서 새 스텁으로 점프")
    prog.put(*WALL_HEAD, b"\xea\xea\xea", "벽통과 — 걷기 판정 머리 건너뛰기 제거")
    prog.put(*WALL_BNE, b"\x10", "벽통과 — 타일 막힘 분기를 스텁으로")
