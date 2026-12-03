"""디버그 「S」(이동 속도) — 필드 걷기 속도 토글(마스터 11-27 「pce ed1 디버그에 맨밑에 빈 영역 있어서 이동속도 넣어봐도 될듯」).

걷기 속도는 필드 틱마다 `$82DD`(뱅크 0x6B)가 `$7C/$7D`(8.8 고정소수 — 한 틱에 가는 픽셀)에 표 `$8304`
(`[0200, 01AB, 0100]`, 색인 `$C050`; 이벤트 스크립트 걷기(`$CF39 ≠ 0`)는 항상 색인 1)에서 읽어 넣는다.
엔티티 이동(뱅크 0x6A `$7F7E`)이 이 값을 진행량에 더해 8 이 되면 한 칸을 간다 — 기본 01AB 은 5틱/칸, 0400 은 2틱/칸.
🔴 `$7C/$7D` 는 모든 엔티티(NPC·몬스터 포함)가 같이 쓴다 — 켜면 필드의 움직임이 통째로 빨라진다.

개입(제품 기본 — `ED_DEBUG_SPEED=0` 이면 이전 제품 바이트와 같다. 걷기 속도는 디버그 창 S 를 켜야만 바뀐다):
  · 표 읽기 열 바이트(`$82EA~$82F3`)를 뱅크 0x70 FF 패딩의 스텁 far call 로 바꾼다 — 스텁이 같은 표를 읽되
    **플래그(`SPEED`)가 켜졌고 스크립트 걷기가 아닐 때만** 0400 을 넣는다(꺼짐 = 원판과 같은 값, 스크립트 걷기 불변).
  · 디버그 창 일곱째 줄(맨 아래 빈 줄) — 행 수 6→7(`$FC`) · 라벨 문자열에 「Ｓ」 한 줄 추가(뱅크 0x6D 꼬리로 옮김) ·
    커서 위치 표 일곱째 칸(뱅크 0x6D 꼬리) · 값 줄 그리기(빈 값 넷을 고리로 줄여 번 자리에 일곱째 값을 넣는다 — 원판 `$65DB` 재사용) ·
    I 누름 처리(`$6507~$6517` → 뱅크 0x69 꼬리 far call, 일곱째 줄이면 플래그만 뒤집고 창을 다시 그린다).
플래그는 `$3EA0`(원판 코드가 안 읽고 안 쓰는 칸 — `$3E80~$3EEF` 정적 검색: `$3E95·$3EB9·$3EBD` 만 참조), 켬 = `5A`.
"""

import os

ENABLED = (
    os.environ.get("ED_DEBUG_SPEED", "1") != "0"
)  # 제품 기본 켬(마스터 11-27 「제품판으로 디버그」). 끄려면 ED_DEBUG_SPEED=0
SPEED = 0x3EA0
KEY = 0x5A
FAST_HI = 0x04  # 0400 = 4px/틱 → 2틱/칸(기본 01AB 은 5틱/칸 — 약 2.5배)

SITE_BANK, SITE_OFF = 0x6B, 0x02EA
SITE_OLD = bytes.fromhex("b90483857cb90583857d")
STUB_BANK, STUB_OFF = (
    0x70,
    0x1E88,
)  # 뱅크 0x70 FF 패딩(원판 FF · 빌드 뒤에도 비어 있다) — MPR3 창 `$7E88`
STUB_ORG = 0x6000 + STUB_OFF
TOG_BANK, TOG_OFF = 0x69, 0x1FC8  # 뱅크 0x69 꼬리 FF 56B — far call n=1 로 MPR3 `$7FC8`
TOG_ORG = 0x6000 + TOG_OFF
TOG_SITE_OFF = 0x0507  # 뱅크 0x6E `$6507`
TOG_OLD = bytes.fromhex("a5f82901f00baca537a90159a63799a637")
COUNT_OFF = 0x04F4  # 뱅크 0x6E `$64F4` — `LDA #$06 / STA $FC`(행 수)의 즉치
CURPTR_OFF = 0x04EC  # 뱅크 0x6E `$64EC` · `$64F0` — 커서 위치 표 포인터 즉치 둘(`LDA #$B0 / STA $FA / LDA #$95 / STA $FB`)
LABPTR_OFF = 0x0570  # 뱅크 0x6E `$6570` · `$6574` — 라벨 문자열 포인터 즉치 둘(`LDA #$E3 / STA $10 / LDA #$BF / STA $11`)
ROWS_OFF, ROWS_END = 0x0583, 0x05D7  # 뱅크 0x6E — 값 줄 그리기 여섯(P·M·G·E·W·I, 84B)
ROWS_OLD = bytes.fromhex(
    "ada63785f8a9b685fea99685ff20db65"
    "ada73785f8a9b685fea99685ff20db65" + "64f8a9e985fea99785ff20db65" * 4
)
CUR_TAB = bytes.fromhex(
    "2c482c582c682c782c882c982ca8"
)  # 원판 6칸 표(`$95B0`) + 일곱째 칸 — 화면 순서 7줄(S 가 색인 0)
TAIL_LEN = 14 if ENABLED else 0  # 뱅크 0x6D 꼬리: 커서 표 7칸(2B×7)
LAB_BANK, LAB_OFF = (
    0x77,
    0x1FE3,
)  # 원판 라벨 줄 여섯(18B) + Gold 증가량(4B, 뒤 FF 7B) — 일곱 줄(21B) + Gold(4B, `+0x1FF8`)로 다시 배치한다
GOLD_NEW_OFF = 0x1FF8
GOLD_PTR_OFF = (
    0x027E  # 뱅크 0x70 — `LDA #$F5 / STA $FA / LDA #$BF / STA $FB`(Gold 상수 포인터 하위)
)


def labels7() -> bytes:
    import common

    d = common.track_data(34 + (0x77 - 0x68) * 4, 4)
    orig = d[0x1FE3:0x1FF5]  # 원판 라벨 줄 여섯(전각 Ｐ Ｍ Ｇ Ｅ Ｗ Ｉ + 00)
    assert orig == bytes.fromhex("826f00826c00826600826400827600826800"), orig.hex()
    return bytes.fromhex("827200") + orig  # 「Ｓ」 가 맨 위 줄, 뒤에 원판 Ｐ Ｍ Ｇ Ｅ Ｗ Ｉ


PLAYER_HI = 0xD5  # 영 페이지 `$D5` — 원판 코드가 직접 참조하지 않는 유일한 칸(전수 스캔 · `$D4,X` 형 색인 접근은 있어 시험으로 확인한다). 주인공 이동만 읽는 속도 상위 바이트
PLAYER_HI_SITES = (0x1F9A, 0x1FAB, 0x1FC4, 0x1FD5, 0x1FE5)  # 뱅크 0x6A `$7F7E`(조작 엔티티 이동 — 호출부 하나뿐)의 `SBC/ADC $7D` 다섯 곳의 피연산자
PLAYER_HI_BANK = 0x6A


def stub() -> bytes:
    """`$82DD` 의 표 읽기 대신 부르는 far call 대상(뱅크 0x70 `$7E88`) — `$7C/$7D` 는 늘 원판 값, **`$D5`(주인공 이동이 읽는 상위 바이트)만** S 켬이면 두 배.
    🔴 마스터 11-28 「주인공만」 — 뱅크 6A 꼬리 FF 에 스텁을 두고 호출부를 바꾼 첫 시도(e670ef4cb)는 워프(맵 적재)를 깼다(그 칸을 런타임이 쓴다).
    그래서 코드 한 바이트도 안 더하고 `$7F7E` 안의 `$7D` 읽기 다섯 곳을 `$D5` 로 돌린다. 하위 `$7C` 는 공유(01AB → 03AB 약 2.2배, 0200 → 0400, 0100 → 0200)."""
    import hook

    a = hook.Asm(STUB_ORG)
    op = a.op
    op("LDA", "abs", 0xCF39)  # 스크립트 걷기면 원판 그대로(색인 1)
    op("BNE", "rel", "scr")
    op("LDA", "abs", 0xC050)
    op("ASL")
    op("TAY")
    a.label("look")
    op("LDA", "absy", "tbl")
    op("STA", "zp", 0x7C)
    op("LDA", "absy", "tbl1")
    op("STA", "zp", 0x7D)
    op("STA", "zp", PLAYER_HI)
    op("LDA", "abs", 0xCF39)
    op("BNE", "rel", "done")
    op("LDA", "abs", SPEED)
    op("CMP", "imm", KEY)
    op("BNE", "rel", "done")
    op("LDA", "zp", 0x7D)
    op("ASL")
    op("STA", "zp", PLAYER_HI)
    op("LDA", "zp", 0x7C)
    op("BEQ", "rel", "done")
    op("INC", "zp", PLAYER_HI)
    a.label("done")
    op("RTS")
    a.label("scr")
    op("LDY", "imm", 2)
    op("BRA", "rel", "look")
    a.label("tbl")
    a.data(bytes.fromhex("00"))
    a.label("tbl1")
    a.data(
        bytes.fromhex("02ab010001")
    )  # 표 [0200, 01AB, 0100] — `tbl`·`tbl1` 은 같은 표의 하위·상위 바이트 자리(`tbl,Y` · `tbl+1,Y`)
    return a.bytes()


def tog_code() -> bytes:
    """원판 `$6507~$6517`(I 누름 → 행 값 뒤집기) 대신 부른다. 커서 색인 `$37A5` = 화면 순서(0 = S, 1 = P … 6 = I).
    원판 분기·토글은 원판 색인(P=0 … I=5)이라 **Y 를 한 칸 내려** 돌려준다(S 는 여기서 끝낸다). C=1 이면 S 줄을 처리했다(부른 쪽이 창 다시 그리기로 간다)."""
    import hook

    a = hook.Asm(TOG_ORG)
    op = a.op
    op("LDY", "abs", 0x37A5)
    op("BNE", "rel", "nrm")
    op("LDA", "zp", 0xF8)  # S 줄 — I 가 아니면 아무것도 안 한다(Y=0 → 원판 P 칸의 빈 처리)
    op("AND", "imm", 1)
    op("BEQ", "rel", "ret")
    op("LDA", "imm", KEY)  # 지금 켜짐이면 0, 아니면 KEY
    op("CMP", "abs", SPEED)
    op("BNE", "rel", "st")
    op("LDA", "imm", 0)
    a.label("st")
    op("STA", "abs", SPEED)
    op("SEC")
    op("RTS")
    a.label("nrm")
    a.out += bytes([0x88])  # DEY — 원판 색인
    op("LDA", "zp", 0xF8)
    op("AND", "imm", 1)
    op("BEQ", "rel", "ret")  # I 가 아니면 값을 안 건드린다(원판 `BEQ $6518`)
    op("LDA", "imm", 1)
    a.out += bytes([0x59, 0xA6, 0x37])  # EOR $37A6,Y(어셈블러 표에 없는 꼴)
    op("STA", "absy", 0x37A6)
    a.label("ret")
    op("CLC")
    op("RTS")
    return a.bytes()


def rows_code() -> bytes:
    """`$6583~$65D6`(84B) 대체 — 값 줄을 화면 순서(S · P · M · 빈 넷)로 그린다. 커서 색인은 그대로(P=0 … I=5, S=6)라 토글·분기기는 안 바뀐다."""
    import hook

    a = hook.Asm(0x6000 + ROWS_OFF)
    op = a.op

    def ptr(lo, hi):
        for z, v in ((0xFE, lo), (0xFF, hi)):
            op("LDA", "imm", v)
            op("STA", "zp", z)

    # 맨 위 줄 S: F8 = (SPEED == KEY) ? 1 : 0 → 값 문자열 `$96B6 + 7·F8`(ＯＦＦ · ＯＮ, 원판 P·M 행과 같다)
    op("LDA", "abs", SPEED)
    op("EOR", "imm", KEY)
    op("CMP", "imm", 1)
    op("LDA", "imm", 0)
    a.out += bytes([0x2A])  # ROL A
    op("EOR", "imm", 1)
    op("STA", "zp", 0xF8)
    ptr(0xB6, 0x96)
    op("JSR", "abs", 0x65DB)
    for addr in (0x37A6, 0x37A7):  # P · M — 원판과 같다
        op("LDA", "abs", addr)
        op("STA", "zp", 0xF8)
        ptr(0xB6, 0x96)
        op("JSR", "abs", 0x65DB)
    op("LDA", "imm", 4)  # G · E · W · I — 빈 값 문자열 `$97E9`
    a.label("lp")
    op("PHA")
    op("STZ", "zp", 0xF8)
    ptr(0xE9, 0x97)
    op("JSR", "abs", 0x65DB)
    op("PLA")
    a.out += bytes([0x3A])  # DEC A
    op("BNE", "rel", "lp")
    b = a.bytes()
    assert len(b) <= len(ROWS_OLD), len(b)
    return b + b"\xea" * (len(ROWS_OLD) - len(b))


HIDE_BANK, HIDE_OFF = (
    0x76,
    0x1DC0,
)  # 뱅크 0x76 꼬리(원본 FF, 피리 스텁·팔레트 보관 `+0x1DBF` 뒤) — 장면이 열려 있는 내내 MPR5 = `$A000` 창이라 그냥 `JSR $BDC0`
HIDE_ORG = 0xA000 + HIDE_OFF
HIDE_FLAG = 0x3EA1  # 「M 이 몬스터를 숨겼다」 — 끌 때 한 번만 숨김을 푼다(원판 피리 숨김 루프는 건드리지 않는다)
MON_KIND = 0x38  # 엔티티 둘째 바이트 종류 `& F8` — 필드 몬스터 계열(원판 숨김 루프 `6b:$9869~` 와 같은 판별). NPC 는 0x30 · 플레이어 0x00
HIDE_BIT = 0x40  # 엔티티 첫 바이트의 「안 그림」 비트(원판 숨김 루프가 세우고 내린다)


HIDE_MARK = 0x3EC0  # 슬롯(엔티티 번호 1~31)마다 1B — 「M 이 숨긴 것」 표(`$3E80~$3EEF` 정적 검색: 원판은 `$3E95·$3EB9·$3EBD` 만 참조). 끌 때 이것만 푼다(원판이 숨긴 엔티티는 그대로)


def hide_code() -> bytes:
    """매 필드 틱(`$82DD` 의 속도 호출 직후) 부르는 `JSR` 대상 — M(조우 끄기 `$37A7`)이 켜져 있으면 몬스터 엔티티를 숨기고(마스터 11-27 「전투없음이면 필드에 몬스터가 안 나오게」),
    끄는 틱에 한 번 **M 이 숨긴 것만**(표 `HIDE_MARK`) 푼다. 엔티티 표 `$C200 + 8n`(0번 = 플레이어 제외, 31칸까지). X·Y 보존, A 는 버린다(원판 자리가 A 를 안 쓴다)."""
    import hook

    a = hook.Asm(HIDE_ORG)
    op = a.op

    def slot_to_x():  # X = 8·Y
        op("TYA")
        a.out += bytes([0x0A, 0x0A, 0x0A])  # ASL ×3
        op("TAX")

    op("LDA", "abs", 0x37A7)
    op("BNE", "rel", "on")
    op("LDA", "abs", HIDE_FLAG)
    op("BEQ", "rel", "ret")
    op("STZ", "abs", HIDE_FLAG)
    a.out += bytes([0xDA, 0x5A])  # PHX PHY
    op("LDY", "imm", 31)
    a.label("lc")
    op("LDA", "absy", HIDE_MARK)
    op("BEQ", "rel", "nc")
    op("LDA", "imm", 0)
    op("STA", "absy", HIDE_MARK)
    slot_to_x()
    op("LDA", "absx", 0xC200)
    op("AND", "imm", 0xFF ^ HIDE_BIT)
    op("STA", "absx", 0xC200)
    a.label("nc")
    a.out += bytes([0x88])  # DEY
    op("BNE", "rel", "lc")
    op("BRA", "rel", "fin")
    a.label("on")
    op("LDA", "imm", 1)
    op("STA", "abs", HIDE_FLAG)
    a.out += bytes([0xDA, 0x5A])  # PHX PHY
    op("LDY", "imm", 31)
    a.label("ls")
    slot_to_x()
    op("LDA", "absx", 0xC201)
    op("AND", "imm", 0xF8)
    op("CMP", "imm", MON_KIND)
    op("BNE", "rel", "no")
    op("LDA", "absx", 0xC200)
    a.out += bytes([0x89, HIDE_BIT])  # BIT #$40
    op("BNE", "rel", "ns")  # 이미 숨겨져 있다(원판이 숨긴 것 또는 우리가 숨긴 것)
    op("ORA", "imm", HIDE_BIT)
    op("STA", "absx", 0xC200)
    op("LDA", "imm", 1)
    op("STA", "absy", HIDE_MARK)
    op("BRA", "rel", "ns")
    a.label("no")
    op("LDA", "imm", 0)
    op(
        "STA", "absy", HIDE_MARK
    )  # 몬스터가 아니게 된 슬롯(맵이 바뀌어 다시 채워짐)의 옛 표를 지운다
    a.label("ns")
    a.out += bytes([0x88])  # DEY
    op("BNE", "rel", "ls")
    a.label("fin")
    a.out += bytes([0x7A, 0xFA])  # PLY PLX
    a.label("ret")
    op("RTS")
    return a.bytes()


def site_new() -> bytes:
    # 몬스터 심볼 숨김(11-27 b3f00bde8)은 폐기 — M 은 원판대로 접촉 검사만 막는다(마스터 11-28 「깜빡거림… 기존처럼 보이되 안 부딪히게」)
    return far_call(STUB_BANK, STUB_ORG) + b"\xea" * 4


def far_call(bank: int, addr: int) -> bytes:
    return bytes([0x20, 0xD8, 0x4F, bank - 0x68, addr & 0xFF, addr >> 8])


E_BANK, E_OFF, E_LEN = (
    0x70,
    0x0235,
    37,
)  # 뱅크 0x70 E 행 파티원 한 명 처리(원판: EP 24비트에 +1000 — `LDY #$0C` ~ 끝 `STA ($10),Y`)
E_SUB_OFF = 0x1DEF  # 같은 뱅크 FF 17B — EP 기록 루틴(`E_WRITE`)
E_SUB_ORG = 0x6000 + E_SUB_OFF
E_FILL_OLD = bytes.fromhex(
    "".join(
        (
            "a00c",
            "b110",
            "18",
            "6964",
            "9110",
            "c8",
            "b110",
            "6900",
            "9110",
            "9013",
            "a00e",
            "b110",
            "1a",
            "9110",
            "d00a",
            "a9ff",
            "9110",
            "88",
            "9110",
            "88",
            "9110",
        )
    )
)  # 원판 +1000 사슬(37B)


def e_main() -> bytes:
    """E 행(마스터 11-27 「다음 레벨까지」): 파티원마다 레벨(`+3`)의 다음 레벨 EP 문턱(원판 HUD 「다음 레벨까지」 계산 `$859F` — 뱅크 0x6D, 먼 호출 n=4)으로 EP(`+0x0C~0E`)를 채운다.
    이미 문턱 이상이면 건드리지 않는다(EP 를 깎지 않는다). 레벨은 원판 때(다음 승리)에 오른다."""
    b = bytes([0xA0, 0x03, 0xB1, 0x10, 0x85, 0xF8])  # LDY #3 / LDA ($10),Y / STA $F8 (레벨)
    b += far_call_n(4, 0x859F)  # → $F8/$FA/$FB = 문턱(24비트)
    b += bytes(
        [
            0xA0,
            0x0C,
            0x38,
            0xA5,
            0xF8,
            0xF1,
            0x10,
            0xC8,
            0xA5,
            0xFA,
            0xF1,
            0x10,
            0xC8,
            0xA5,
            0xFB,
            0xF1,
            0x10,
        ]
    )  # 문턱 − EP
    b += bytes([0x90, E_LEN - 31])  # 문턱 < EP 면 건너뜀(끝 = 다음 파티원으로 가는 `$625A`)
    b += bytes([0x20, E_SUB_ORG & 0xFF, E_SUB_ORG >> 8])  # JSR E_WRITE
    b += b"\xea" * (E_LEN - len(b))
    return b


def far_call_n(n: int, addr: int) -> bytes:
    return bytes([0x20, 0xD8, 0x4F, n, addr & 0xFF, addr >> 8])


E_WRITE = bytes(
    [
        0xA0,
        0x0C,
        0xA5,
        0xF8,
        0x91,
        0x10,
        0xC8,
        0xA5,
        0xFA,
        0x91,
        0x10,
        0xC8,
        0xA5,
        0xFB,
        0x91,
        0x10,
        0x60,
    ]
)  # EP = F8:FA:FB


def patches():
    import common
    import debug_labels

    out = []

    def put(label, bank, off, old, new):
        pos = 0
        while pos < len(new):
            at = off + pos
            rel = 34 + (bank - 0x68) * 4 + at // common.USER
            o = at % common.USER
            n = min(len(new) - pos, common.USER - o)
            out.append((label, rel, o, old[pos : pos + n], new[pos : pos + n]))
            pos += n

    s = stub()
    assert len(s) <= 56, len(s)
    put("debug speed stub", STUB_BANK, STUB_OFF, b"\xff" * len(s), s)
    em = e_main()
    assert len(em) == E_LEN and len(E_WRITE) == 17
    put("debug E fill main", E_BANK, E_OFF, E_FILL_OLD, em)
    put("debug E fill write", E_BANK, E_SUB_OFF, b"\xff" * 17, E_WRITE)
    put("debug speed site", SITE_BANK, SITE_OFF, SITE_OLD, site_new())
    for off in PLAYER_HI_SITES:  # `SBC/ADC $7D` → `$D5`(주인공 이동만 — 몬스터·NPC 이동은 다른 루틴이라 원판 `$7D`)
        put("debug speed player hi", PLAYER_HI_BANK, off, bytes([0x7D]), bytes([PLAYER_HI]))
    t = tog_code()
    assert len(t) <= 56, len(t)
    put("debug speed toggle", TOG_BANK, TOG_OFF, b"\xff" * len(t), t)
    new = (
        far_call(TOG_BANK, TOG_ORG)
        + bytes([0x90, 0x03, 0x4C, 0xE0, 0x64])
        + b"\xea" * (len(TOG_OLD) - 11)
    )
    put("debug speed toggle site", 0x6E, TOG_SITE_OFF, TOG_OLD, new)
    put("debug speed row count", 0x6E, COUNT_OFF, bytes([6]), bytes([7]))
    put("debug speed rows", 0x6E, ROWS_OFF, ROWS_OLD, rows_code())
    lab = labels7()
    import debug_labels as dl

    region = lab + dl.GOLD_ADD.to_bytes(4, "little")
    put(
        "debug speed labels+gold",
        LAB_BANK,
        LAB_OFF,
        bytes.fromhex("826f00826c00826600826400827600826800") + dl.GOLD_OLD + b"\xff" * 3,
        region,
    )
    put("debug speed gold ptr", 0x70, GOLD_PTR_OFF, bytes([0xF5]), bytes([GOLD_NEW_OFF & 0xFF]))
    assert LAB_OFF + len(region) == GOLD_NEW_OFF + 4
    lab_off = debug_labels.LABEL_OFF
    lab_addr = 0x8000 + lab_off
    tab_addr = lab_addr
    put("debug speed cursor table", 0x6D, lab_off, b"\xff" * len(CUR_TAB), CUR_TAB)
    put("debug speed cursor ptr lo", 0x6E, CURPTR_OFF, bytes([0xB0]), bytes([tab_addr & 0xFF]))
    put("debug speed cursor ptr hi", 0x6E, CURPTR_OFF + 4, bytes([0x95]), bytes([tab_addr >> 8]))
    return out
