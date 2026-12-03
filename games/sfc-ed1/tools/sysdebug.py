"""시스템 메뉴(커맨드 창 「그외」→ 시스템 창 로드·저장·시스템·전투설정)의 다섯째 항목 「디버그」 + 디버그 창(마스터 11-26·11-27).

**제품 롬 기본**(마스터 11-27 「제품판으로 디버그」) — 스위치 없음. 종전의 숨은 진입키(주메뉴 L+R+Select 1초, `debugkey.py`)와 QA 전용 빌드(`qa-debug`)는 걷었고,
원판 메뉴 A·B 는 이 창에서 뺐다(숨김).

디버그 창(4줄, 원판 시스템 창과 같은 틀·커서 창 루프 — 이 게임 원판 꼴, 시스템 창 자리·값은 오른쪽 정렬·공백 반각. 항목은 기종별로 정한다, 마스터 11-27):
  전투없음(안 함/함) · ＥＰ 1/10/100배 · 경험치 ＵＰ · 소지금 1만 증가 · 아이템 · 워프(고속이동은 11-28 마스터 판정으로 뺐다 — 원판 이동 속도 그대로)
  취소(B)로 닫으면 시스템 창으로 돌아온다.
  🔴 뺀 것(마스터 11-27 「목록을 보여 주고 고르는 게 아니면 뺀다」): 워프(다음·이전·±10)·아이템 넣기(번호 순차) — 이름 목록 UI 가 생기면 다시 넣는다(git 이력에 코드가 있다, 커밋 5b61feb 근처).
  원판 메뉴 A·B 도 뺐다(복귀 길 없음 — 설계안 board/sfc-ed1-origtest-revive.md). 벽 통과는 이 게임에 없다(11-18 실패).

구조(원판 `$02:8F3E` 시스템 창 · `$02:9F97` 창 그리기 · `$02:9AC3` 커서 창 루프):
  · 시스템 창 5번째 항목 — 창 배치 `A06`(7×10)에 위·아래 2행을 더해 7×12 로(그리는 기록 표 A 와 지우는 기록 표 B·C 가 짝이라 셋 다 새로 쓴다), 항목 수 `$1706`=5, 선택 분기 표를 5항목으로.
  · 디버그 창 — 창 id 19(원판이 안 쓰는 칸)로 `$0F4F` 를 잡고 `$02:9F97` 의 **포인터 읽기 뒤**(`$02:9FF4`)로 들어가 `$06~$08` 에 직접 기록 주소를 준다(표를 안 늘린다).
    상태(조우·경험치 배율)마다 기록 6벌을 미리 구워 둔다(정적 타일맵이라 값 글자는 기록에 박는다). 지우기는 같은 크기의 0 기록(id|$80 + `$B43F`).
  · 라벨은 메뉴 라벨과 같은 상주 글리프 배정(`build.menu_bake` 의 `slot`)으로 굽는다.
  · 조우 끄기·경험치 배율 훅은 `debughooks` 의 것을 그대로 쓴다(`ct_code`·`ep_code`, 상태 `$1F51~`·서명 `$1F5C`).
"""

import battle_ui
import common
import debughooks

TABLE_LAYOUTS = {"A": 0x03BD54, "B": 0x03BDA5, "C": 0x03BDF6}
WID = 6
NEW_H = 12  # 원판 10 + 항목 한 줄(위·아래 2행)
LAYOUT_OFF = 0x2C8000 + 0x1000  # 확장 뱅크 $2C:9000 — 넓히기(`WIDEN`)가 쓰는 앞쪽과 겹치지 않게 띄운다
NEXT_ADDR = 0x7E4628  # 슬롯 링 머리(`hook.V_NEXT`)
LASTSC = 0x1F55  # 마지막으로 그린 목록 스크롤(`$1738`) — 바뀐 때만 프리페치
HALF = 0x1F57  # 지금 쪽이 쓰는 슬롯 절반(0 = 앞 절반 · 1 = 뒤 절반) — 쪽을 넘길 때마다 바꾼다
HALF_B = 75  # 뒤 절반 시작 슬롯(슬롯 150 의 절반)
Q_HEAD, Q_TAIL = 0x7E4626, 0x7E4627  # 글리프 업로드 큐 머리·꼬리(`hook.V_HEAD`·`V_TAIL` — 테스트가 같은지 본다)
PLACE_TRAMP = 0xFE92  # `hook.PLACE_D_TRAMP` — placecopy_d(맵 번호 색인 표 b, 고정 안 풂) 트램펄린(뱅크 $02)
PF_STUB = 0x02FF21  # 뱅크 $02 빈 자리(STUB 앞 82B 중 7B) — 프리페치 스텁(`_stubs` 가 만든 바이트를 `apply` 가 여기 쓴다)
PF_BYTES: list = [b""]
STUB = 0x02FF59  # 뱅크 $02 끝 빈 자리(훅·진입키 스텁 뒤 223B 중 — 앞 56B 는 `PF_STUB`(서명 비우기 + 프리페치), 뒤 150B 는 이 스텁들·분기 표). 옛 값 $02:FF73 은 서명 비우기 스텁이 늘어 150B 가 안 들어갔다
LIST_SITE_A = 0x028C55  # 소지품 목록 그리기 `lda $1201,x`
LIST_SITE_B = 0x028D1D  # 소지품 목록 선택 `lda $1201,x`
SCR6_SITE = 0x028D99  # `18 69 06 C9 18 30 02 A9 18`(9B) 아래로 여섯 줄 스크롤 + 한계 0x18
SCR1_SITE = 0x028DC2  # `1A C9 18 30 02 A9 18`(7B) 아래로 한 줄 스크롤 + 한계 0x18
NAME_SITE = 0x02B13E  # 목록 줄 이름을 그리는 `jsl $02:B07B`(4B) — 워프(`WMODE`)면 이름 코드 버퍼 `$0305` 에 지명을 채운 뒤 그린다(이름 읽기 앞 구간은 렌더러 훅이 고쳐 쓰므로 건드리지 않는다)
NAME_ORIG = bytes.fromhex("227bb002")
SEL_SITE = 0x028D12  # 선택 가능 판정 `lda $171E,x`(3B)
REDRAW_SITE = 0x028DF8  # `jmp $8C4F` — 목록의 쪽·줄·커서가 바뀐 뒤 다시 그리러 가는 한 자리(모든 경로가 여기로 온다) → 프리페치 스텁
MASK_SITE = 0x028C97  # 줄별 사용 가능 마스크 읽기 `lda $02:8D8D,x`(4B) — 번호표 목록은 FF(대부분 흰 글씨로 보인다)
COUNT_SITE = 0x028F66  # `A9 04 8D 06 17` 의 04 — 항목 수
TABLE_SITES = (0x028F90, 0x028F97)  # `BF AD 8F 02` / `BF AE 8F 02` 의 표 주소 하위 2바이트
ORIG_TABLE = 0x028FAD
SYS_REOPEN = 0x028F3E  # 시스템 창 루틴 — 디버그 창을 닫으면 다시 불러 시스템 창으로 돌아온다(중첩 한 겹)

LABEL_COL = 2
LABEL = "디버그"
ROW_FRAME_L, ROW_BLANK, ROW_FRAME_R = 0x02A, 0x108, 0x402A

# 디버그 창
DBG_BANK = 0x3F
CODE_ORG = 0xE000  # 뱅크 $3F 끝 빈 자리(0xBA05 이후 17,915B 중 — 기록 12벌이 커서 QA 의 $F000 보다 앞에서 시작한다. QA 빌드와는 한 빌드에 같이 안 든다)
DBG_ROW, DBG_COL, DBG_W = 4, 8, 12  # 시스템 창과 같은 왼쪽 자리(8열)에서 HUD 경계(20열)까지 — 오른쪽 HUD 를 안 가린다(마스터 11-27)
CATB = 0x1F56  # 아이템 목록이 보여 줄 첫 번호(0 = 원래 소지품)
PEND = 0x1F5B  # 다음 그리기 뒤에 낼 효과음 번호(0 = 없음) — 값을 먼저 바꿔 그리고 소리는 그 뒤에 낸다(소리를 먼저 내면 값 갱신·커서가 늦게 돌아온다)
CUR_VAR = 0x1F5A  # 디버그 창 커서(서명이 살아 있을 때만 믿는다 — 초기화에서 0)
LMAP_PREFER = {35: (7, 9, 1, 0, 0)}  # 맵 → (x, y, 방향, 스크롤 x, y) — 흔한 도착 기록이 걸어 못 다니는 곳일 때(실화면 시트로 찾았다)
LMAP_N = 55  # 워프 목록 줄 수(지명이 바뀌는 첫 맵만 — `_lmap` 이 같은 값을 asserts 한다)
WMODE = 0x1F5F  # 1 = 목록이 지명(맵 번호+1)을 읽는다(워프). 0 = 아이템/원판
WIN_ID = 0x13  # 원판이 안 쓰는 창 id(표 19·20 은 1×1 빈 기록)
CURSOR_ROW, CURSOR_COL = DBG_ROW + 2, DBG_COL + 1
SND = (0x18, 0x85, 0x1E)  # `jsl $1E:8518` 효과음(A = 번호)


def _lo(a):
    return f"{a & 0xFF:02X} {a >> 8 & 0xFF:02X}"


# ---- 뱅크 $02 스텁 ---------------------------------------------------------------------------------------------------
SIG_BYTES = None  # `_sig_sub()` 가 만든다


def _sig_sub() -> bytes:
    """🔴 서명(`$1F5C/D`=A5 5A)이 없으면 — 디버그 창을 한 번도 안 열었다 = 전원 켤 때 WRAM 이 무작위 — `WMODE`·`CATB` 를 0 으로 비운다(`jsl` 로 부른다, 끝 `rtl`).
    안 비우면 사용·장비·버린다 목록이 **무작위 값**(지명 목록·번호표 목록)으로 열린다(11-28 실측 — 새로 켜고 디버그를 안 연 채 「버린다」가 워프 지명을 보여 줬다). 목록 읽기 훅 전부가 맨 앞에서 부른다. 8비트 A 전제 · A 만 망가진다."""
    E = debughooks.MAGIC
    return bytes.fromhex(
        f"AD {_lo(E)} C9 A5 D0 07 AD {_lo(E + 1)} C9 5A F0 06 9C {_lo(WMODE)} 9C {_lo(CATB)} 6B"
    )


SIG_SUB = PF_STUB  # 프리페치 스텁 자리 앞머리에 둔다(뱅크 $02)


def _sig() -> list[str]:
    return [f"22 {SIG_SUB & 0xFF:02X} {SIG_SUB >> 8 & 0xFF:02X} 02"]


def _stubs(main_addr: int, pf: int = 0) -> tuple[bytes, dict]:
    """S1 항목 진입(디버그 창을 연 뒤 시스템 창을 다시 연다) · S2 커서 창 루프 · S3 선택 뒤 처리 · S4 창 그리기(포인터는 `$06~$08` 에 이미 있다)."""
    s1 = bytes([0x22, main_addr & 0xFF, main_addr >> 8 & 0xFF, main_addr >> 16, 0x20, SYS_REOPEN & 0xFF, SYS_REOPEN >> 8 & 0xFF, 0x60])
    s2 = bytes([0x20, 0xC3, 0x9A, 0x6B])  # jsr $9AC3 ; rtl
    s3 = bytes([0x20, 0x60, 0x9D, 0x6B])  # jsr $9D60 ; rtl
    s4 = bytes([0x08, 0xE2, 0x30, 0x4C, 0xF4, 0x9F])  # php ; sep #$30 ; jmp $9FF4 (`9F97` 의 포인터 읽기 뒤 — 끝은 `plp ; rtl`)
    s7 = bytes([0x00])  # (자리 표시 — 아래에서 다시 만든다)
    s6 = bytes([0x20, 0x3D, 0x8C, 0x6B])  # jsr $8C3D ; rtl — 원판 소지품 목록 선택기(결과 `$05DE` 줄·`$05DF` 번호)
    o5 = STUB + len(s1) + len(s2) + len(s3) + len(s4)
    s5 = debughooks._asm(  # 목록이 소지품 `$1201,x` 대신 쓰는 읽기 — 워프(`WMODE`)면 번호 = 줄+1(142 이상이면 빈 줄), 아이템(`CATB`≠0)이면 CATB + x(0x77 이상이면 빈 줄)
        [
            *_sig(),
            f"AD {_lo(WMODE)}", "F0 ^nw", "8A", f"C9 {LMAP_N:02X}", "B0 ^zz", "A9 01", "60", "@zz", "A9 00", "60",
            "@nw", f"AD {_lo(CATB)}", "F0 ^norm", "8A", "18", f"6D {_lo(CATB)}", "B0 ^z", "C9 77", "90 ^ok", "@z", "A9 00", "@ok", "60",
            "@norm", "BD 01 12", "60",
        ],
        o5,
    )
    o6 = o5 + len(s5)
    o7 = o6 + len(s6)
    s7 = debughooks._asm(  # 선택 가능 판정 `lda $171E,x`(≠0 이면 못 고름) 대신 — 번호표 목록(CATB≠0)에선 늘 고를 수 있다
        [*_sig(), f"AD {_lo(WMODE)}", f"0D {_lo(CATB)}", "F0 ^n", "A9 00", "60", "@n", "BD 1E 17", "60"],
        o7,
    )
    o8 = o7 + len(s7)
    s8 = debughooks._asm(  # 스크롤 한계 공통 꼴 — A 가 새 값, 한계는 번호표 목록(CATB≠0)이면 0x70 아니면 원래 0x18
        [
            "48", *_sig(), f"AD {_lo(WMODE)}", "F0 ^nw", f"A9 {LMAP_N - 6:02X}", "80 ^c", "@nw", f"AD {_lo(CATB)}", "F0 ^n", "A9 70", "80 ^c", "@n", "A9 18", "@c", "8D 59 1F", "68", "CD 59 1F", "30 ^ok", "AD 59 1F", "@ok", "60",
        ],
        o8,
    )
    o9 = o8 + len(s8)
    s9 = bytes([0x18, 0x69, 0x06, 0x4C, o8 & 0xFF, o8 >> 8 & 0xFF])  # 한 번에 여섯 줄 아래로(원판 `adc #6 ; cmp #$18`) — 새 값이 A
    o10 = o9 + len(s9)
    s10 = bytes([0x1A, 0x4C, o8 & 0xFF, o8 >> 8 & 0xFF])  # 한 줄 아래로(원판 `inc a ; cmp #$18`)
    o11 = o10 + len(s10)
    s11 = bytes([0x20, PLACE_TRAMP & 0xFF, PLACE_TRAMP >> 8, 0x6B])  # jsr $FE92 ; rtl — 훅이 깐 placecopy_d 트램펄린(`JSL placecopy_d ; RTS`)
    # 쪽·줄이 바뀐 뒤 다시 그리기 전에 새 글자를 먼저 올린다(`_prefetch_code`) → 원래 도착지 `jmp $8C4F`.
    # 🔴 목록(워프 `WMODE` · 아이템 `CATB`)에서 **커서만** 움직였으면(스크롤 `$1738` 이 마지막으로 그린 값과 같음) 목록·창을 다시 그리지 않고 커서 루프 재진입 `$8CBC`(키 반복 경로 `$8D58` 이 쓰는 그것)로 곧장 간다 —
    # 종전엔 커서 한 칸마다 목록 창 전체를 다시 그려 지명 줄 복사 때문에 창이 몇 프레임 비었다(마스터 11-28 「깜빡임」, 실측: 커서 1회 뒤 f1~f3 에 목록 창 없음)
    sig = _sig_sub()
    o12 = PF_STUB + len(sig)
    s12 = bytes.fromhex(
        "08 E2 20 "
        + " ".join(_sig())  # 서명 없으면 WMODE·CATB 비움
        + f" AD {_lo(WMODE)} 0D {_lo(CATB)} F0 0C"  # 목록 모드가 아니면(원판 사용 목록 등) 원래대로 — 아래 full
        + f" AD 38 17 CD {_lo(LASTSC)} D0 04"  # 스크롤이 바뀌었으면 full
        + " 28 4C BC 8C"  # 커서만 — 플래그 복구 뒤 `jmp $8CBC`
        + f" 28 22 {pf & 0xFF:02X} {pf >> 8 & 0xFF:02X} {pf >> 16:02X} 4C 4F 8C"  # full: 프리페치 뒤 `jmp $8C4F`
    )
    addr = {"S12": o12, "S1": STUB, "S2": STUB + len(s1), "S3": STUB + len(s1) + len(s2), "S4": STUB + len(s1) + len(s2) + len(s3), "S5": o5, "S6": o6, "S7": o7, "U6": o9, "U1": o10, "S8": o11}
    PF_BYTES[0] = sig + s12
    assert len(PF_BYTES[0]) <= STUB - PF_STUB, f"프리페치 스텁 {len(PF_BYTES[0])}B 가 {STUB - PF_STUB}B 를 넘는다"
    return s1 + s2 + s3 + s4 + s5 + s6 + s7 + s8 + s9 + s10 + s11, addr


STUBS_LEN = len(_stubs(0)[0])
TABLE_ADDR = STUB + STUBS_LEN  # 5항목 선택 분기 표(10B)는 스텁 바로 뒤


def _table(rom: bytes) -> bytes:
    o = common.snes2off(ORIG_TABLE)
    return bytes(rom[o : o + 8]) + bytes([STUB & 0xFF, STUB >> 8 & 0xFF])


# ---- 시스템 창 5번째 항목 -----------------------------------------------------------------------------------------------
def _ptr(buf, table: str) -> int:
    base = common.snes2off(TABLE_LAYOUTS[table])
    return buf[base + 3 * WID] | (buf[base + 3 * WID + 1] << 8) | (buf[base + 3 * WID + 2] << 16)


def _blob_a(rom: bytes, slot=None) -> bytes:
    """표 A 의 6번 기록(라벨을 이미 구운 `rom` 이면 그 모습 그대로)에 빈 두 행을 끼운 새 기록. `slot` 이 있으면 새 줄에 「디버그」를 굽는다."""
    o = common.snes2off(_ptr(rom, "A"))
    row, col, w, h = rom[o : o + 4]
    assert (w, h) == (7, 10), (w, h)
    words = [rom[o + 4 + 2 * i] | (rom[o + 5 + 2 * i] << 8) for i in range(w * h)]
    rows = [words[r * w : (r + 1) * w] for r in range(h)]
    blank = [ROW_FRAME_L] + [ROW_BLANK] * (w - 2) + [ROW_FRAME_R]
    top, bot = list(blank), list(blank)
    if slot is not None:
        for i, ch in enumerate(LABEL):
            t = slot(ch)
            top[LABEL_COL + i], bot[LABEL_COL + i] = t, t + 0x10
    rows = rows[: h - 1] + [top, bot] + rows[h - 1 :]
    return bytes([row, col, w, NEW_H]) + b"".join(x.to_bytes(2, "little") for r in rows for x in r)


def _blob_zero(rom: bytes, table: str) -> bytes:
    o = common.snes2off(_ptr(rom, table))
    row, col, w, h = rom[o : o + 4]
    assert (w, h) == (7, 10) and not any(rom[o + 4 : o + 4 + 2 * w * h]), table
    return bytes([row, col, w, NEW_H]) + bytes(2 * w * NEW_H)


def _places(rom: bytes, slot=None) -> dict:
    a = _blob_a(rom, slot)
    z = _blob_zero(rom, "B")
    assert z == _blob_zero(rom, "C") and _ptr(rom, "B") == _ptr(rom, "C")
    oa = common.snes2off(LAYOUT_OFF)
    return {"A": (oa, a), "BC": (oa + len(a), z)}


# ---- 디버그 창 기록 · 코드 --------------------------------------------------------------------------------------------
# 창이 두 쪽이다(항목이 열한 줄이라 한 창엔 화면 높이를 넘는다). 1쪽은 상태 값(조우·경험치 배율·속도)이 글자에 박혀 12벌, 2쪽은 한 벌.
PAGE1_N = 6  # 워프·아이템은 이름 목록 UI 가 생기기 전까지 뺐다(마스터 11-27 「목록을 보여 주고 고르는 게 아니면 뺀다」)
H1 = PAGE1_N * 2 + 2  # 빈 줄 하나를 더해 시스템 창(높이 12)을 다 덮는다 — 안 덮으면 뒤에 깔린 시스템 창 아래쪽(「디버그」 줄)이 비쳐 보인다


# 값 표기는 그 게임 전투 설정 창 꼴(しない/する = 안 함/함, つかわない/つかう = 미사용/사용 — 마스터 11-27 「기종마다 그 게임 메뉴 표기」)
VALX = 48  # 값 열 시작 x(px, 라벨 영역 안) — 칸 경계(6번째 칸). 「100배」(얇은 숫자 21px)가 오른쪽 끝에서 3px 모자라게 끝난다. 모든 값이 이 x 에서 시작한다(마스터 11-28 「A」 — 1·10·100배·안 함·함)
LABW = 8 * 9  # 창 안쪽 글자 칸 9 × 8px


def _compose(parts: list) -> str:
    """픽셀 단위로 한 줄을 짜서 8px 칸 글자열로 — 칸 경계에 맞는 글자는 실제 글자, 걸친 칸은 사설 합성 글리프.
    parts: str = 글자마다 8px 칸 · int = 빈 px · ("thin", 글, 사이 px) = 갈무리 얇은 반각(글자 폭만큼, 사이 간격)."""
    import hangul_font

    font = hangul_font.load_font()
    blank = [0] * 16
    cols: list[list[int]] = []
    chars = set()
    for part in parts:
        if isinstance(part, int):
            cols += [blank] * part
        elif isinstance(part, tuple):
            _, txt, gap = part
            for k, ch in enumerate(txt):
                rows_ = hangul_font.render(ch, font)
                ink = [x for x in range(8) if any((r >> (7 - x)) & 1 for r in rows_)]
                cols += [[(r >> (7 - x)) & 1 for r in rows_] for x in range(min(ink), max(ink) + 1)]
                if k < len(txt) - 1:
                    cols += [blank] * gap
        else:
            for ch in part:
                chars.add(ch)
                rows_ = hangul_font.render(ch, font)
                cols += [[(r >> (7 - x)) & 1 for r in rows_] for x in range(8)]
    out = []
    for c0 in range(0, len(cols), 8):
        cell = cols[c0 : c0 + 8]
        cell += [blank] * (8 - len(cell))
        rows_ = tuple(sum(cell[x][y] << (7 - x) for x in range(8)) for y in range(16))
        if not any(rows_):
            out.append(" ")
            continue
        real = next((ch for ch in chars if tuple(hangul_font.render(ch, font)) == rows_), None)
        if real:
            out.append(real)
            continue
        if rows_ not in battle_ui._HS_CACHE:
            ch = chr(0xE000 + len(battle_ui._HS_CACHE))
            battle_ui._HS_CACHE[rows_] = ch
            hangul_font.GLYPH_OVERRIDES[ch] = lambda r=list(rows_): list(r)
        out.append(battle_ui._HS_CACHE[rows_])
    return "".join(out)


DYN = {0: 2, 1: 3}  # 값이 바뀌는 줄 → 값 개수. 값마다 그 줄만 다시 그리는 띠 기록을 둔다(창 전체 재그림 없음 — 깜빡임 없음)


def _row_parts(r: int, v: int = 0) -> list:
    """줄 r 의 조각(값이 바뀌는 줄은 값 v). 순서: 벽통과(이 게임에 없다)·전투없음 → ＥＰ 배율 → 실행형(마스터 11-27). 값은 모두 `VALX` 에서 시작."""
    return [
        ["전투없음", VALX - 32, "안", 8, "함"] if v == 0 else ["전투없음", VALX - 32, "함"],
        ["ＥＰ", VALX - 16, ("thin", ("1", "10", "100")[v], 1), 1, "배"],
        ["경험치", 4, ("thin", "UP", 1)],  # 얇은 반각 UP(마스터 11-28)
        ["소지금", 4, ("thin", "1", 0), 2, "만", 4, "증가"],  # 얇은 1 + 1~만 2px(합성 칸을 줄이려)
        ["워프"],  # 줄 4 — 목록형 줄은 워프 → 아이템 순서(마스터 11-28 「순서 항상 지켜줘」). A = 지명 목록에서 골라 이동
        ["아이템"],  # 줄 5 — A = 이름 목록(원판 소지품 목록 선택기) — 커서가 위·아래 끝을 넘으면 원판처럼 스크롤
    ][r]


def _records(out: bytes, cell) -> list[bytes]:
    """1쪽 12벌(조우 끔/켬 × 경험치 1/10/100배 — 값 띠로 줄만 다시 그린다) + 2쪽 + 지우기 0 기록(2쪽 크기). `cell(ch)` = 글자의 (위 타일, 아래 타일)."""
    o = common.snes2off(_ptr(out, "A"))
    w6 = out[o + 2]
    h6 = out[o + 3]
    wd = lambda r, c: out[o + 4 + 2 * (r * w6 + c)] | (out[o + 5 + 2 * (r * w6 + c)] << 8)  # noqa: E731
    top_t = [wd(0, 0), wd(0, 1), wd(0, w6 - 1)]
    bot_t = [wd(h6 - 1, 0), wd(h6 - 1, 1), wd(h6 - 1, w6 - 1)]

    def body(parts: list) -> tuple[list[int], list[int]]:
        up = [ROW_FRAME_L] + [ROW_BLANK] * (DBG_W - 2) + [ROW_FRAME_R]
        dn = list(up)
        for i, ch in enumerate(_compose(parts)):  # 공백은 반각(4px) — 전투 설정 창과 같은 합성
            if ch == " ":
                continue
            t, b = cell(ch)
            up[LABEL_COL + i], dn[LABEL_COL + i] = t, b
        return up, dn

    def pack(row: int, rows: list[list[int]], col: int = DBG_COL) -> bytes:
        assert all(len(r) == len(rows[0]) for r in rows)
        return bytes([row, col, len(rows[0]), len(rows)]) + b"".join(x.to_bytes(2, "little") for r in rows for x in r)

    frame = [[top_t[0]] + [top_t[1]] * (DBG_W - 2) + [top_t[2]]]
    for r in range(PAGE1_N):
        frame += list(body(_row_parts(r)))
    frame.append([bot_t[0]] + [bot_t[1]] * (DBG_W - 2) + [bot_t[2]])
    assert len(frame) == H1
    recs = [pack(DBG_ROW, frame)]
    for r, n in DYN.items():  # 줄 r 의 값별 띠(글자 두 타일 줄) — 틀(왼쪽·오른쪽 가장자리)까지 같이
        for v in range(n):
            recs.append(pack(DBG_ROW + 1 + 2 * r, list(body(_row_parts(r, v)))))
    # 목록 창 왼쪽 제목 상자 — 원판은 「사용」 상자를 그리므로 같은 자리(4행 1열, 7×4)에 「아이템」 상자를 덮어 그린다
    hw = 7
    hdr = [[top_t[0]] + [top_t[1]] * (hw - 2) + [top_t[2]]]
    up, dn = body(["아이템"])
    hdr += [up[:hw - 1] + [up[-1]], dn[:hw - 1] + [dn[-1]]]
    hdr.append([bot_t[0]] + [bot_t[1]] * (hw - 2) + [bot_t[2]])
    recs.append(pack(4, hdr, 1))
    hdr2 = [hdr[0]]
    up, dn = body(["워프"])
    hdr2 += [up[: hw - 1] + [up[-1]], dn[: hw - 1] + [dn[-1]]]
    hdr2.append(hdr[-1])
    recs.append(pack(4, hdr2, 1))
    recs.append(bytes([DBG_ROW, DBG_COL, DBG_W, H1]) + bytes(2 * DBG_W * H1))  # 지우기 0 기록
    return recs


def _main(ext: dict, erase: int, frame: int, hdr: int, hdr2: int, lmap: int = 0) -> bytes:
    S, E, C, N = debughooks.STATE, debughooks.MAGIC, CUR_VAR, debughooks.NOENC
    I = debughooks.ITEMCUR
    code = [
        "08 E2 30",
        f"AD {_lo(E)} C9 A5 D0 ^init AD {_lo(E + 1)} C9 5A F0 ^ready",
        "@init",
        f"A9 00 8D {_lo(S)} 8D {_lo(N)} 8D {_lo(I)} 8D {_lo(C)} 8D {_lo(PEND)} 8D {_lo(CATB)} 8D {_lo(WMODE)} A9 A5 8D {_lo(E)} A9 5A 8D {_lo(E + 1)}",
        "@ready",
        f"A9 00 8D {_lo(C)} 8D {_lo(PEND)}",  # 열 때마다 맨 위부터
        "20 &full",
        "@loop",
        f"A9 {CURSOR_ROW:02X} 8D 00 17 A9 {CURSOR_COL:02X} 8D 01 17 AD {_lo(C)} 8D 02 17 9C 03 17 A9 80 8D 04 17 8D 05 17",
        f"A9 {PAGE1_N:02X} 8D 06 17 9C 07 17 A9 02 8D 08 17 9C 09 17",
        f"AD {_lo(PEND)} F0 ^nos 20 &snd 9C {_lo(PEND)}",
        "@nos",
        "22 %S2",
        f"AD 0E 17 8D {_lo(C)}",
        "AD 0D 17 29 80 F0 ^go 4C &cancel",
        "@go",
        "22 %S3",
        "AD 0E 17 D0 ^n0 4C &a0",
        "@n0 C9 01 D0 ^n1 4C &a2",
        "@n1 C9 02 D0 ^n2 4C &a5",
        "@n2 C9 03 D0 ^n3 4C &a1",
        "@n3 C9 04 D0 ^n4 4C &a8",
        "@n4 4C &a6",
        "@a0",
        f"AD {_lo(N)} 49 01 8D {_lo(N)} F0 ^off A9 19 8D {_lo(PEND)} 4C &d0",
        f"@off A9 17 8D {_lo(PEND)} 4C &d0",
        "@a2",
        f"AD {_lo(S)} 1A C9 03 90 ^ok A9 00",
        f"@ok 8D {_lo(S)} 18 69 14 8D {_lo(PEND)} 4C &d1",
        "@clr",  # 쪽을 바꿀 때 지우기(1쪽이 2쪽보다 낮아 아래가 남는다)
        f"A9 {WIN_ID | 0x80:02X} 8D 4F 0F C2 20 A9 {_lo(erase)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 22 %S4 60",
        "@a5",  # 경험치 UP — 파티 각자 「다음 레벨까지 필요한 경험치」를 채운다(레벨업은 원래 시점에). 남은 경험 계산 `$01:B441`(결과 `$13ED~EF`)을 불러 `$13D5~D7` 에 더한다
        "E2 30 A0 00",
        "@xl 8C 80 19 BE 41 09",
        "BD CB 13 C9 FF F0 ^xs BD EC 13 29 80 D0 ^xs",
        "22 41 B4 01 AC 80 19 BE 41 09",
        "18 BD D5 13 7D ED 13 9D D5 13 BD D6 13 7D EE 13 9D D6 13 BD D7 13 7D EF 13 9D D7 13",
        "22 41 B4 01 AC 80 19",
        "98 8D A3 09 22 FD 96 00",  # HUD 그 칸 다시 그리기
        "@xs AC 80 19 C8 C0 04 D0 ^xl",
        f"A9 18 8D {_lo(PEND)} 4C &loop",
        "@a6",  # 아이템 — 원판 소지품 목록 선택기(`$02:8C3D`)를 부르되 목록이 소지품 대신 번호표(CATB+줄)를 읽게 한다(S5). 열 때마다 다음 쪽
        "E2 30",
        "AD 6E 14 8D 60 1F AD 6F 14 8D 61 1F 9C 6E 14 9C 6F 14",  # 사용 목록 스크롤·커서 `$146E/F` 를 따로 맡기고 0 으로 — 디버그 목록은 늘 맨 위, 사용 목록과 커서를 안 나눈다(마스터 11-28)
        f"A9 01 8D {_lo(CATB)}",  # 번호표 = 1~118(원판 목록의 한계를 0x70 으로 늘려 한꺼번에 스크롤)
        "A9 07 8D 4F 0F A9 81 8D 50 0F 22 97 9F 02",
        f"C2 20 A9 {_lo(hdr)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4",  # 제목 상자를 「아이템」으로 덮어 그린다
        "@ia",
        f"A9 01 8D {_lo(CATB)}",  # 루프 머리 — 고르면 아이템을 주고 여기로 돌아온다(목록 창·쪽·커서 유지, B 로만 닫힘 — 마스터 11-28)
        "22 2A 9C 02 A9 01 8D DD 05 22 %S6",
        f"9C {_lo(CATB)} AD DE 05 30 ^ic AD DF 05 F0 ^ic",
        "A2 00",
        "@sc BD 01 12 F0 ^ip E8 E0 1F 90 ^sc 4C &ia",  # 가득 참 — 말없이 목록 유지
        "@ip AD DF 05 9D 01 12 4C &ia",
        f"@ic AD 60 1F 8D 6E 14 AD 61 1F 8D 6F 14 A9 18 8D 4F 0F 22 97 9F 02 A9 83 8D 4F 0F 22 97 9F 02 A9 87 8D 4F 0F 22 97 9F 02 A9 01 8D 4F 0F 22 97 9F 02 A9 18 8D {_lo(PEND)} 4C &dfull",  # 목록 창(3)·머리 상자(7)를 지우고 커맨드 창(1)을 다시 그린다
        "@a8",  # 워프 — 같은 원판 목록 선택기에 지명 이름 목록(맵 번호+1)을 읽혀 이름을 보고 고른다. 고르면 그 맵으로 이동(돌아오지 않는다)
        "E2 30",
        "AD 6E 14 8D 60 1F AD 6F 14 8D 61 1F 9C 6E 14 9C 6F 14",
        f"A9 01 8D {_lo(WMODE)}",
        f"A9 01 8D {_lo(HALF)} AD 6E 14 8D {_lo(LASTSC)} A9 {HALF_B:02X} 8F {NEXT_ADDR & 0xFF:02X} {NEXT_ADDR >> 8 & 0xFF:02X} {NEXT_ADDR >> 16:02X}",  # 첫 쪽은 뒤 절반에서 시작(앞 쪽 넘김은 앞 절반 → 번갈아)
        "A9 07 8D 4F 0F A9 81 8D 50 0F 22 97 9F 02",
        f"C2 20 A9 {_lo(hdr2)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4",  # 제목 상자 「워프」
        "22 2A 9C 02 A9 01 8D DD 05 22 %S6",
        f"9C {_lo(WMODE)} AD DE 05 C9 FF D0 03 4C &ic AD DF 05 D0 03 4C &ic",  # 취소/빈 줄이면 정리(`ic` 가 멀어 BNE+JMP)
        "AD 60 1F 8D 6E 14 AD 61 1F 8D 6F 14",  # 사용 목록 커서 되돌림
        "A9 18 8D 4F 0F 22 97 9F 02 A9 83 8D 4F 0F 22 97 9F 02 A9 87 8D 4F 0F 22 97 9F 02",  # 지명 상자를 되돌리고 목록 창(3)·제목 상자(7)를 지운다
        "20 &clr A9 86 8D 4F 0F 22 97 9F 02 A9 81 8D 4F 0F 22 97 9F 02",  # 열린 창(디버그·시스템·커맨드 창)도 지운다
        # 맵별 도착 기록(맵 1·x 2·y 2·방향 1·스크롤 x 2·y 2 = 10B, `LMAP` — 이벤트 스크립트의 맵 전환 기록에서 뽑은 문 도착 좌표)을 필드 루프가 쓰는 자리로 옮긴다
        "C2 20 AD DE 05 29 FF 00 8D 0D 00 0A 0A 0A 18 6D 0D 00 18 6D 0D 00",
        f"18 69 {_lo(lmap)} 8D 0A 00 E2 20 A9 {DBG_BANK:02X} 8D 0C 00 A0 00",
        "B7 0A 8D 31 12 C8 B7 0A 8D 45 12 C8 B7 0A 8D 46 12 C8 B7 0A 8D 47 12 C8 B7 0A 8D 48 12",
        "C8 B7 0A 48 AD 4A 12 29 FC 8D 4A 12 68 0D 4A 12 8D 4A 12",  # 방향(아래 두 비트)
        "C8 B7 0A 8D 32 12 C8 B7 0A 8D 33 12 C8 B7 0A 8D 34 12 C8 B7 0A 8D 35 12",  # 스크롤 원점
        "AD 31 12 D0 ^wfld A9 01 80 ^wsc",
        "@wfld A9 02",
        "@wsc 8D 68 14 A9 05 8D 6A 14 AD 68 14 5C 26 F8 02",
        "@a1",  # 소지금 +10000 — 3바이트 `$11FE~$1200`, 상한 9,999,999 = `$98967F`
        "C2 20 AD FE 11 18 69 10 27 8D FE 11",
        "E2 20 AD 00 12 69 00 8D 00 12",
        "C9 98 90 ^gok D0 ^cap",
        "C2 20 AD FE 11 C9 7F 96 E2 20 90 ^gok",
        "@cap",
        "C2 20 A9 7F 96 8D FE 11 E2 20 A9 98 8D 00 12",
        "@gok A9 04 8D A3 09 22 FD 96 00",  # HUD 소지금 다시 그리기(QA 와 같은 두 줄 — 원판 소지금 감소 루틴 `$00:9E02` 와 같다)
        f"A9 18 8D {_lo(PEND)} 4C &loop",
        "@d0 20 &r0 4C &loop",
        "@d1 20 &r1 4C &loop",
        "@dfull 20 &full 4C &loop",
        "@full",  # 틀 전체 한 번 + 값 줄 띠
        f"C2 20 A9 {_lo(frame)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4 20 &r0 20 &r1 60",
        "@strip",  # A = 띠 색인 → 그 줄만 그린다
        f"0A AA C2 20 BF %TABLE 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4 60",
        f"@r0 AD {_lo(N)} 18 69 00 4C &strip",
        f"@r1 AD {_lo(S)} 18 69 02 4C &strip",
        "@snd E2 30 22 18 85 1E 60",
        "@cancel",
        f"20 &clr 28 6B",
    ]
    flat = []
    for t in code:  # `@라벨 바이트…` 한 줄을 라벨과 바이트로 가른다(`_asm` 은 `@` 로 시작하는 줄을 라벨 정의로만 본다)
        if t.startswith("@") and " " in t:
            lab, rest = t.split(" ", 1)
            flat += [lab, rest]
        else:
            flat.append(t)
    return debughooks._asm(flat, CODE_ORG, ext)


def _layout(rom_out: bytes, cell) -> dict:
    """코드·표·기록의 자리를 정한다(코드 길이는 값과 무관) — 코드 + 12벌 표 + 기록 12 + 2쪽 + 지우기."""
    recs = _records(rom_out, cell)
    ext0 = {"LMAP": 0, "TABLE": 0, "S2": 0, "S3": 0, "S4": 0, "S6": 0}
    n = len(_main(ext0, 0, 0, 0, 0))
    org_table = CODE_ORG + n
    org_recs = org_table + 24
    addrs, p = [], org_recs
    for r in recs:
        addrs.append(p)
        p += len(r)
    assert p <= 0xFFF0, hex(p)
    return {"recs": recs, "table": org_table, "addrs": addrs, "end": p, "code_len": n}


def _name_code(org: int, lmap: int, ps: int = 0) -> bytes:
    """목록 줄 이름을 그리는 `jsl $02:B07B` 를 대신한다 — 워프(`WMODE`)이고 빈 줄이 아니면 필드 HUD 지명 상자와 같은 이름 만들기(훅 `placecopy_d` — HUD 지명 만들기 `placecopy_b` 는 부를 때마다 모든 고정을 풀어 앞 줄 글자 칸을 뒤 줄이 덮었다(11-28 「엘아스타마을」 끝 글자 깨짐), X = 맵 번호×2 → 코드 버퍼 `$0305`)로 이름을 채운 뒤 그린다(줄 번호 = 스크롤 `$1738` + 줄 `$1711` = 맵 번호)."""
    return debughooks._asm(
        [
            *_sig(),
            f"AD {_lo(WMODE)}", "F0 ^n",
            "AE 11 17", "BD 16 17", "F0 ^n",
            "AD 38 17", "18", "6D 11 17", "C2 30", "29 FF 00", "8D 0D 00", "0A", "0A", "0A", "18", "6D 0D 00", "18", "6D 0D 00", "AA", "E2 20",
            "BF " + f"{lmap & 0xFF:02X} {lmap >> 8 & 0xFF:02X} {lmap >> 16:02X}", "C2 30", "29 FF 00", "0A", "AA",
            f"22 {ps & 0xFF:02X} {ps >> 8 & 0xFF:02X} 02", "E2 30",  # jsl 뱅크 $02 스텁(S8) → `jsr $FE92`(훅이 깐 `placecopy_d` 트램펄린) — 훅 라벨 주소가 아니라 고정 자리를 거친다
            "@n",
            "22 7B B0 02", "6B",
        ],
        org,
    )


def _prefetch_code(org: int, lmap: int, ps: int) -> bytes:
    """워프 목록이 쪽·줄을 바꾸기 직전(`$02:8DF8` → 스텁)에 **새 쪽 여섯 줄의 글자를 먼저 올려 둔다** — 지명 복사(`placecopy_d`)로 글리프를 잡고 큐가 빌 때까지 기다린다.
    그다음 엔진이 줄을 그릴 땐 전부 캐시 적중이라 새로 올릴 글자가 없다(타일맵이 먼저 바뀌고 글자가 몇 프레임 늦게 올라와 「세리스성」 앞 글자가 순간 깨지던 것, 11-28)."""
    lm = f"{lmap & 0xFF:02X} {lmap >> 8 & 0xFF:02X} {lmap >> 16:02X}"
    ctr = _lo(0x1F54)
    NEXT_LONG = f"{NEXT_ADDR & 0xFF:02X} {NEXT_ADDR >> 8 & 0xFF:02X} {NEXT_ADDR >> 16:02X}"
    return debughooks._asm(
        [
            "08", "E2 20", f"AD {_lo(WMODE)}", "D0 ^go", "28", "6B",
            "@go", f"AD 38 17", f"CD {_lo(LASTSC)}", "D0 ^chg", "28", "6B",  # 쪽·줄 위치가 그대로면(커서만 움직임) 건너뜀
            "@chg", f"8D {_lo(LASTSC)}", f"AD {_lo(HALF)}", "49 01", f"8D {_lo(HALF)}", "D0 ^hi", "A9 00", "80 ^st", "@hi", f"A9 {HALF_B:02X}",
            "@st", f"8F {NEXT_LONG}",  # 슬롯 링 머리를 이번 쪽 절반(0 또는 75)으로 — 보이는 앞 쪽은 반대 절반이라 새 글자가 앞 쪽 칸을 안 덮는다
            "E2 30",  # (종전엔 여기서 목록 창(3)을 먼저 지웠다 — 쪽 넘김마다 0.2초 빈 창이라 걷었다. 슬롯 절반 교대(HALF)가 옛 쪽 글자 칸을 지킨다)
            "E2 20", f"9C {ctr}",
            "@lp", "AD 38 17", "18", f"6D {ctr}", f"C9 {LMAP_N:02X}", "90 ^ok", "28", "6B",
            "@ok", "C2 30", "29 FF 00", "8D 0D 00", "0A", "0A", "0A", "18", "6D 0D 00", "18", "6D 0D 00", "AA", "E2 20",
            f"BF {lm}", "C2 30", "29 FF 00", "0A", "AA",
            f"22 {ps & 0xFF:02X} {ps >> 8 & 0xFF:02X} 02",
            # 이 줄 글자가 다 올라갈 때까지 **엔진의 프레임 기다리기**(`jsl $00:A63E`, A=프레임 수 — 목록 키 반복에 쓰는 그것)로 한 프레임씩 기다린다. 이 자리에선 제자리 돌기로는 NMI 큐 비움이 안 돌아 큐가 넘쳤다
            "E2 30", "A9 20", "8D 58 1F", "@w", f"AF {Q_HEAD & 0xFF:02X} {Q_HEAD >> 8 & 0xFF:02X} {Q_HEAD >> 16:02X}", f"CF {Q_TAIL & 0xFF:02X} {Q_TAIL >> 8 & 0xFF:02X} {Q_TAIL >> 16:02X}", "F0 ^d", "A9 01", "22 3E A6 00", "CE 58 1F", "D0 ^w", "@d",
            "E2 20", f"EE {ctr}", f"AD {ctr}", "C9 06", "90 ^lp", "28", "6B",
        ],
        org,
    )


def _lmap(rom: bytes) -> bytes:
    """워프 목록 줄 → 도착 기록 10B(맵·x·y·방향·스크롤 x·y). 줄 = 지명이 앞 맵과 다를 때의 첫 맵만(같은 이름은 층·방이라 한 줄로 접는다).
    도착 좌표는 이벤트 스크립트(뱅크 $19~$1E)의 맵 전환 기록(`장면 1468 · 맵 · x · y · 방향 · 스크롤 x · y`, 장면 = 월드맵 1·그 밖 2)에서 그 맵으로 들어가는 기록 중
    가장 흔한 것(문 도착 좌표)을 쓴다. 기록이 없는 맵은 (128,128) 기본."""
    import places
    from collections import Counter

    nm = places.names()
    kr = [nm.get(places._orig(rom, 0x02A8B1, i), "?") for i in range(142)]
    keep = []
    for i in range(142):  # 앞 맵과 이름이 다를 때만 — 이름이 같은 층·방은 한 줄로 접고, 떨어져서 다시 나오는 같은 이름(엘아스타마을·국경의동굴·바젤의탑·바니스성의 뒤쪽 방)은 뺀다(마스터 11-28 「성으로 못 가르는 중복은 하나 빼기」)
        if (i == 0 or kr[i] != kr[i - 1]) and kr[i] not in {kr[j] for j in keep}:
            keep.append(i)
    assert len(keep) == LMAP_N, len(keep)
    seen: dict[int, Counter] = {}
    for bank in range(0x19, 0x1F):
        base = common.snes2off(bank << 16 | 0x8000)
        seg = rom[base : base + 0x8000]
        for i in range(len(seg) - 11):
            sc, m, xl, xh, yl, yh, d, sxl, sxh, syl, syh = seg[i : i + 11]
            if m > 141 or xh > 1 or yh > 1 or d > 3 or sxh > 1 or syh > 1:
                continue
            if (m == 0 and sc != 1) or (m != 0 and sc != 2):
                continue
            seen.setdefault(m, Counter())[bytes([m, xl, xh, yl, yh, d, sxl, sxh, syl, syh])] += 1
    out = b""
    for m in keep:
        if m == 0:  # 월드맵은 문 도착 기록이 아니라 시작 섬(세이브 시작 좌표 30·146, 스크롤 278·136)
            out += bytes([0, 30, 0, 146, 0, 0, 0x16, 1, 0x88, 0])
        elif m in LMAP_PREFER:  # 해적섬(35): 가장 흔한 기록 (58,25) 는 배로 닿는 바다 위라 못 움직인다 — 섬 상륙 기록 (7,9)
            x, y, d, sx, sy = LMAP_PREFER[m]
            out += bytes([m, x, 0, y, 0, d, sx, 0, sy, 0])
        elif m in seen:
            out += seen[m].most_common(1)[0][0]
        else:  # 기록이 없는 맵(41 용의 알·138·139) — (128,128) 기본
            out += bytes([m, 0x80, 0, 0x80, 0, 0, 0x10, 0, 0x10, 0])
    assert len(out) == 10 * LMAP_N
    return out


def _hooks(rom: bytes) -> list[tuple[int, int, bytes, bytes]]:
    return [
        (debughooks.EP_SITE, 4, debughooks.EP_ORIG, b""),
        (debughooks.CT_SITE, 5, debughooks.CT_ORIG, b""),
        (debughooks.CT2_SITE, 5, debughooks.CT2_ORIG, b""),
        (debughooks.HIDE_SITE, 5, debughooks.HIDE_ORIG, b""),
        (debughooks.NOSPAWN_SITE, 6, debughooks.NOSPAWN_ORIG, b""),
        (LIST_SITE_A, 3, bytes.fromhex("bd0112"), b""),
        (LIST_SITE_B, 3, bytes.fromhex("bd0112"), b""),
        (SEL_SITE, 3, bytes.fromhex("bd1e17"), b""),
        (NAME_SITE, 4, NAME_ORIG, b""),
        (SCR6_SITE, 9, bytes.fromhex("1869 06c918 3002a918".replace(" ", "")), b""),
        (SCR1_SITE, 7, bytes.fromhex("1ac918 3002a918".replace(" ", "")), b""),
        (MASK_SITE, 4, bytes.fromhex("bf8d8d02"), b""),
        (REDRAW_SITE, 3, bytes.fromhex("4c4f8c"), b""),
    ]


def apply(out: bytearray, rom: bytes, slot, cell) -> dict:
    """시스템 창 5번째 항목 + 디버그 창(코드 · 기록 · 스텁) + 조우·경험치 훅. 라벨을 구운 뒤의 `out` 에서 만든다."""
    pl = _places(out, slot)
    for off, blob in pl.values():
        if bytes(out[off : off + len(blob)]) != b"\xff" * len(blob):
            raise SystemExit(f"시스템 창 디버그 항목: 확장 뱅크 자리가 비어 있지 않다 {common.fmt(common.off2snes(off))}")
    for key, tables in (("A", "A"), ("BC", "BC")):
        off, blob = pl[key]
        out[off : off + len(blob)] = blob
        for t in tables:
            base = common.snes2off(TABLE_LAYOUTS[t])
            out[base + 3 * WID : base + 3 * WID + 3] = common.off2snes(off).to_bytes(3, "little")
    o = common.snes2off(COUNT_SITE)
    if bytes(rom[o - 1 : o + 4]) != bytes.fromhex("A9048D0617"):
        raise SystemExit(f"시스템 창 항목 수 자리가 예상과 다르다: {bytes(rom[o - 1 : o + 4]).hex()}")
    out[o] = 5
    for site, add in zip(TABLE_SITES, (0, 1), strict=True):
        s = common.snes2off(site)
        if bytes(rom[s - 1 : s + 3]) != bytes([0xBF, ORIG_TABLE + add & 0xFF, ORIG_TABLE + add >> 8 & 0xFF, 0x02]):
            raise SystemExit(f"시스템 창 선택 분기 자리가 예상과 다르다 {common.fmt(site)}: {bytes(rom[s - 1 : s + 3]).hex()}")
        ta = TABLE_ADDR + add
        out[s] = ta & 0xFF
        out[s + 1] = ta >> 8 & 0xFF
    # 디버그 창
    lay = _layout(out, cell)
    main_addr = (DBG_BANK << 16) | CODE_ORG
    stubs, sa = _stubs(main_addr)
    lm = _lmap(rom)
    ext = {"LMAP": (DBG_BANK << 16) | lay["end"], "TABLE": (DBG_BANK << 16) | lay["table"], "S2": sa["S2"], "S3": sa["S3"], "S4": sa["S4"], "S6": sa["S6"]}
    erase = lay["addrs"][-1]
    code = _main(ext, erase, lay["addrs"][0], lay["addrs"][-3], lay["addrs"][-2], lay["end"])
    table = b"".join(a.to_bytes(2, "little") for a in lay["addrs"][1:-3]).ljust(24, b"\0")  # 띠 열한 개(22B) + 채움 — 기록은 표 뒤 24B 에서 시작한다(`_layout`)
    blob = code + table + b"".join(lay["recs"]) + lm
    assert len(code) == lay["code_len"] and lay["table"] == CODE_ORG + len(code)
    assert lay["end"] == CODE_ORG + len(blob) - len(lm)
    ep_org = CODE_ORG + len(blob)
    ep = debughooks.ep_code(ep_org)
    ct_org = ep_org + len(ep)
    ct = debughooks.ct_code(ct_org)
    hide_org = ct_org + len(ct)
    hide = debughooks.hide_code(hide_org)
    nospawn_org = hide_org + len(hide)
    nospawn = debughooks.nospawn_code(nospawn_org)
    mk_org0 = nospawn_org + len(nospawn)
    mk0 = debughooks._asm([f"AD {_lo(CATB)}", f"0D {_lo(WMODE)}", "F0 ^o", "A9 FF", "6B", "@o", "BF 8D 8D 02", "6B"], mk_org0)
    nm0 = _name_code(mk_org0 + len(mk0), (DBG_BANK << 16) | lay["end"], sa["S8"])
    pf_org = mk_org0 + len(mk0) + len(nm0)
    pf = _prefetch_code(pf_org, (DBG_BANK << 16) | lay["end"], sa["S8"])
    stubs, sa2 = _stubs(main_addr, (DBG_BANK << 16) | pf_org)  # 스텁 길이는 주소와 무관 — 프리페치 주소만 채워 다시 만든다
    assert sa2 == sa
    full = blob + ep + ct + hide + nospawn + mk0 + nm0 + pf
    bo = common.snes2off((DBG_BANK << 16) | CODE_ORG)
    if bytes(out[bo : bo + len(full)]) != b"\xff" * len(full):
        raise SystemExit(f"디버그 창 코드 자리가 비어 있지 않다 ${DBG_BANK:02X}:{CODE_ORG:04X}")
    out[bo : bo + len(full)] = full
    st = common.snes2off(STUB)
    sb = stubs + _table(rom)
    if bytes(out[st : st + len(sb)]) != b"\xff" * len(sb):
        raise SystemExit(f"시스템 창 디버그 스텁 자리가 비어 있지 않다 {common.fmt(STUB)}")
    out[st : st + len(sb)] = sb
    for site, n, orig, _ in _hooks(rom):
        so = common.snes2off(site)
        if bytes(rom[so : so + n]) != orig:
            raise SystemExit(f"디버그 훅 자리가 예상과 다르다 {common.fmt(site)}: {rom[so : so + n].hex()}")
    ep_a = (DBG_BANK << 16) | ep_org
    ct_a = (DBG_BANK << 16) | ct_org
    so = common.snes2off(debughooks.EP_SITE)
    out[so : so + 4] = bytes([0x22, ep_a & 0xFF, ep_a >> 8 & 0xFF, ep_a >> 16])
    for site in (debughooks.CT_SITE, debughooks.CT2_SITE):
        so = common.snes2off(site)
        out[so : so + 5] = bytes([0x22, ct_a & 0xFF, ct_a >> 8 & 0xFF, ct_a >> 16, 0xEA])
    for site, n, org in ((debughooks.HIDE_SITE, 5, hide_org), (debughooks.NOSPAWN_SITE, 6, nospawn_org)):
        a = (DBG_BANK << 16) | org
        so = common.snes2off(site)
        out[so : so + n] = bytes([0x5C, a & 0xFF, a >> 8 & 0xFF, a >> 16]) + b"\xea" * (n - 4)  # jml + nop
    for site, key in ((LIST_SITE_A, "S5"), (LIST_SITE_B, "S5"), (SEL_SITE, "S7")):
        so = common.snes2off(site)
        a5 = sa[key]
        out[so : so + 3] = bytes([0x20, a5 & 0xFF, a5 >> 8 & 0xFF])  # jsr 스텁(뱅크 $02 안)
    for site, key, n in ((SCR6_SITE, "U6", 9), (SCR1_SITE, "U1", 7)):
        so = common.snes2off(site)
        a5 = sa[key]
        out[so : so + n] = bytes([0x20, a5 & 0xFF, a5 >> 8 & 0xFF]) + b"\xea" * (n - 3)  # jsr 스텁 + nop
    nm_org = mk_org0 + len(mk0)
    nm_org = mk_org0 + len(mk0)
    so = common.snes2off(NAME_SITE)
    out[so : so + 4] = bytes([0x22, nm_org & 0xFF, nm_org >> 8 & 0xFF, DBG_BANK])  # jsl 이름 채우기 루틴(뱅크 3F)
    pso = common.snes2off(PF_STUB)
    if bytes(out[pso : pso + len(PF_BYTES[0])]) != b"\xff" * len(PF_BYTES[0]):
        raise SystemExit(f"프리페치 스텁 자리가 비어 있지 않다 {common.fmt(PF_STUB)}")
    out[pso : pso + len(PF_BYTES[0])] = PF_BYTES[0]
    so = common.snes2off(REDRAW_SITE)
    out[so : so + 3] = bytes([0x4C, sa["S12"] & 0xFF, sa["S12"] >> 8 & 0xFF])  # jmp 프리페치 스텁(뱅크 $02)
    mk_org = nospawn_org + len(nospawn)
    mk = debughooks._asm([f"AD {_lo(CATB)}", f"0D {_lo(WMODE)}", "F0 ^o", "A9 FF", "6B", "@o", "BF 8D 8D 02", "6B"], mk_org)
    so = common.snes2off(MASK_SITE)
    out[so : so + 4] = bytes([0x22, mk_org & 0xFF, mk_org >> 8 & 0xFF, DBG_BANK])  # jsl 마스크 읽기
    global _RANGES
    _RANGES = [(bo, bo + len(full))]
    return {
        "항목": "시스템 창 5번째 「디버그」 → 디버그 창 2쪽(조우 끄기 · 소지금 · 경험치 배율 · 아이템 / 워프 넷 · 원판 메뉴 B/A)",
        "창 기록": f"{common.fmt(common.off2snes(pl['A'][0]))}(그림) · {common.fmt(common.off2snes(pl['BC'][0]))}(지움)",
        "코드": f"${DBG_BANK:02X}:{CODE_ORG:04X}~{len(full)}B",
        "스텁": common.fmt(STUB),
    }


_RANGES: list[tuple[int, int]] = []


def patch_ranges() -> list[tuple[int, int]]:
    """`apply` 가 불린 뒤에만 정확하다(코드 길이가 기록 크기에 달렸다) — 안 불렸으면 빈 목록."""
    rom = common.rom_bytes()
    r = list(_RANGES)
    for off, blob in _places(rom).values():
        r.append((off, off + len(blob)))
    for t in TABLE_LAYOUTS:
        b = common.snes2off(TABLE_LAYOUTS[t]) + 3 * WID
        r.append((b, b + 3))
    r.append((common.snes2off(COUNT_SITE), common.snes2off(COUNT_SITE) + 1))
    for s in TABLE_SITES:
        r.append((common.snes2off(s), common.snes2off(s) + 2))
    t = common.snes2off(STUB)
    r.append((t, t + STUBS_LEN + 10))
    r.append((common.snes2off(PF_STUB), common.snes2off(PF_STUB) + len(PF_BYTES[0])))
    r.append((common.snes2off(NAME_SITE), common.snes2off(NAME_SITE) + 4))
    for site, n, _o, _ in _hooks(rom):
        r.append((common.snes2off(site), common.snes2off(site) + n))
    return r
