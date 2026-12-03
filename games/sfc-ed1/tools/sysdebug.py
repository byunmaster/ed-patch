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
LASTSC = 0x1A05  # 마지막으로 그린 목록 스크롤(`$1738`) — 바뀐 때만 프리페치
HALF = 0x1A07  # 지금 쪽이 쓰는 슬롯 절반(0 = 앞 절반 · 1 = 뒤 절반) — 쪽을 넘길 때마다 바꾼다
HALF_B = 75  # 뒤 절반 시작 슬롯(슬롯 150 의 절반)
Q_HEAD, Q_TAIL = 0x7E4626, 0x7E4627  # 글리프 업로드 큐 머리·꼬리(`hook.V_HEAD`·`V_TAIL` — 테스트가 같은지 본다)
PLACE_TRAMP = 0xFE92  # `hook.PLACE_D_TRAMP` — placecopy_d(맵 번호 색인 표 b, 고정 안 풂) 트램펄린(뱅크 $02)
PF_STUB = 0x02FF21  # 뱅크 $02 빈 자리(STUB 앞 82B 중 7B) — 프리페치 스텁(`_stubs` 가 만든 바이트를 `apply` 가 여기 쓴다)
PF_BYTES: list = [b""]
STUB = 0x02FF66  # 뱅크 $02 끝 빈 자리(훅·진입키 스텁 뒤 223B 중 — 앞 56B 는 `PF_STUB`(서명 비우기 + 프리페치), 뒤 150B 는 이 스텁들·분기 표). 옛 값 $02:FF73 은 서명 비우기 스텁이 늘어 150B 가 안 들어갔다
LIST_SITE_A = 0x028C55  # 소지품 목록 그리기 `lda $1201,x`
LIST_SITE_B = 0x028D1D  # 소지품 목록 선택 `lda $1201,x`
PG_SITES = (0x028D96, 0x028DA8, 0x028DB8, 0x028DD9)  # 쪽 넘김 핸들러 머리(오른쪽 +6 · 왼쪽 −6 · 아래 · 위) — 4B `jml` 로 뱅크 $3F `_paging_code` 에 넘긴다
WG_SITES = (0x028669, 0x02867F, 0x02868F, 0x0286B0)  # 날개 도착지 목록(창 9) 쪽 넘김 핸들러 머리(오른쪽 +7 · 왼쪽 −7 · 아래 · 위) — `jml` 로 `_paging_code` 의 W 계열에 넘긴다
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

# 🔴 12-02: 디버그 상태 칸(`$0290~`)은 **리셋해도 WRAM 에 남는다**(SNES 리셋은 WRAM 을 안 지운다) — 서명(`MAGIC`)이 남아 있으면 벽통과·전투없음·목록 모드(`WMODE`·`CATB`·`WING6`)가 리셋 뒤에도 켜져 있었다(마스터 「벽통과 켜놓고 리셋해도 계속」·오프닝 지명 깨짐 — `WMODE` 가 남아 이름 만들기 훅이 지명 표를 읽었다).
# 리셋 벡터가 가는 `$00:8209`(`jmp $8000`)를 뱅크 0 빈 자리 스텁으로 돌려 서명부터 지운다.
# 🔴 12-03: 새 게임 직후 워프의 「스토리 관문」 플래그(`$115D` 비트0·`$115C` 비트3)를 켠 채 두면 원판이 그 플래그로 **엘아스타 함락 이후 상태**를 읽는다 — 엘아스타가 폐허(맵 138)로 도착하고, 날개 목록이 전부 열렸다(마스터 12-03 ④⑤).
# 켜기 전 값을 SVC·SVD 에 두고, 고른 목적지가 엘아스타면 바로(관문이 안 통과돼 원판 폴백 `$1B:87BC` = 살아 있는 마을로 간다), 그 밖이면 도착 뒤 첫 걸음·다음 디버그 창 열기에서 되돌린다(`restore_code`).
SVC, SVD, RESTP, CLS = 0x1A16, 0x1A17, 0x1A18, 0x1A19  # CLS: 마지막으로 잰 장(1=1장 표·2=2장대·3=종반)
RF_ADDR = 0x3FDF00  # 되돌리기 루틴(`jsl`) — 뱅크 $3F 의 코드 자리(`CODE_ORG`) 바로 앞 빈 곳
RESET_SITE = 0x008209
RESET_STUB = 0x00FF60  # 뱅크 0 끝 빈 자리(렌더러 훅이 `$00:FF20~FF27` 을 쓴 뒤 `FF28~FFBF` 가 비어 있다)

LABEL_COL = 2
LABEL = "디버그"
ROW_FRAME_L, ROW_BLANK, ROW_FRAME_R = 0x02A, 0x108, 0x402A

# 디버그 창
DBG_BANK = 0x3F
CODE_ORG = 0xE000  # 뱅크 $3F 끝 빈 자리(0xBA05 이후 17,915B 중 — 기록 12벌이 커서 QA 의 $F000 보다 앞에서 시작한다. QA 빌드와는 한 빌드에 같이 안 든다)
DBG_ROW, DBG_COL, DBG_W = 4, 8, 12  # 시스템 창과 같은 왼쪽 자리(8열)에서 HUD 경계(20열)까지 — 오른쪽 HUD 를 안 가린다(마스터 11-27)
CATB = 0x1A06  # 아이템 목록이 보여 줄 첫 번호(0 = 원래 소지품)
PEND = 0x1A0B  # 다음 그리기 뒤에 낼 효과음 번호(0 = 없음) — 값을 먼저 바꿔 그리고 소리는 그 뒤에 낸다(소리를 먼저 내면 값 갱신·커서가 늦게 돌아온다)
CUR_VAR = 0x1A0A  # 디버그 창 커서(서명이 살아 있을 때만 믿는다 — 초기화에서 0)
LMAP_PREFER = {35: (7, 9, 1, 0, 0)}  # 맵 → (x, y, 방향, 스크롤 x, y) — 흔한 도착 기록이 걸어 못 다니는 곳일 때(실화면 시트로 찾았다)
LMAP_N = 54  # (마스터 11-29 「첫 항목 필드는 빼도 될듯」 — 맵 0 월드맵 줄을 뺐다) 워프 목록 줄 수(지명이 바뀌는 첫 맵만 — `_lmap` 이 같은 값을 asserts 한다)
WING6 = 0x1A08  # 1 = 디버그 워프 목록이 열려 있다 — 날개 목록 엔진(원판 7줄·창 9)이 디버그 창과 같은 6줄·창 3 폭으로 돈다(끝에서 0). 원판 「워프의 날개」 사용은 0 = 원래대로
WMODE = 0x1A0F  # 1 = 목록이 지명(맵 번호+1)을 읽는다(워프). 0 = 아이템/원판
WIN_ID = 0x13  # 원판이 안 쓰는 창 id(표 19·20 은 1×1 빈 기록)
CURSOR_ROW, CURSOR_COL = DBG_ROW + 2, DBG_COL + 1
SND = (0x18, 0x85, 0x1E)  # `jsl $1E:8518` 효과음(A = 번호)


def _lo(a):
    return f"{a & 0xFF:02X} {a >> 8 & 0xFF:02X}"


# ---- 뱅크 $02 스텁 ---------------------------------------------------------------------------------------------------
SIG_BYTES = None  # `_sig_sub()` 가 만든다


def restore_code() -> bytes:
    """`jsl` 로 부른다. `RESTP`≠0 이면 새 게임 워프가 켠 관문 플래그(`$115D` 비트0·`$115C` 비트3)를, 켜기 전에 꺼져 있던 것만 끈다."""
    return debughooks._asm(
        [
            "08 E2 20 48",
            f"AD {_lo(RESTP)} F0 ^out 9C {_lo(RESTP)}",
            f"AD {_lo(SVD)} 29 01 D0 ^kd AD 5D 11 29 FE 8D 5D 11",
            "@kd",
            f"AD {_lo(SVC)} 29 08 D0 ^kc AD 5C 11 29 F7 8D 5C 11",
            "@kc",
            "@out",
            "68 28 6B",
        ],
        RF_ADDR & 0xFFFF,
    )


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
    s1 = bytes([0x22, main_addr & 0xFF, main_addr >> 8 & 0xFF, main_addr >> 16, 0x60])  # (마스터 12-03 「디버그 메뉴를 닫으면 기타메뉴까지 다 닫고 루트메뉴로」 — 시스템 창을 다시 열지 않는다)
    s2 = bytes([0x20, 0xC3, 0x9A, 0x6B])  # jsr $9AC3 ; rtl
    s3 = bytes([0x20, 0x60, 0x9D, 0x6B])  # jsr $9D60 ; rtl
    s4 = bytes([0x08, 0xE2, 0x30, 0x4C, 0xF4, 0x9F])  # php ; sep #$30 ; jmp $9FF4 (`9F97` 의 포인터 읽기 뒤 — 끝은 `plp ; rtl`)
    s7 = bytes([0x00])  # (자리 표시 — 아래에서 다시 만든다)
    s6 = bytes([0x20, 0x3D, 0x8C, 0x6B])  # jsr $8C3D ; rtl — 원판 소지품 목록 선택기(결과 `$05DE` 줄·`$05DF` 번호)
    o5 = STUB + len(s1) + len(s2) + len(s3) + len(s4)
    s5 = debughooks._asm(  # 목록이 소지품 `$1201,x` 대신 쓰는 읽기 — 워프(`WMODE`)면 번호 = 줄+1(142 이상이면 빈 줄), 아이템(`CATB`≠0)이면 CATB + x(0x77 이상이면 빈 줄)
        [
            *_sig(),
            f"AD {_lo(CATB)}", "F0 ^norm", "8A", "18", f"6D {_lo(CATB)}", "B0 ^z", "C9 77", "90 ^ok", "@z", "A9 00", "@ok", "60",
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
    o8 = o7 + len(s7)  # (스크롤 한계·여섯 줄·한 줄 스텁은 걷었다 — 좌우·상하 쪽 넘김 전부 뱅크 $3F `_paging_code` 가 맡는다, 11-29)
    o11 = o8
    s11 = bytes([0x20, PLACE_TRAMP & 0xFF, PLACE_TRAMP >> 8, 0x6B])  # jsr $FE92 ; rtl — 훅이 깐 placecopy_d 트램펄린(`JSL placecopy_d ; RTS`)
    # 쪽·줄이 바뀐 뒤 다시 그리기 전에 새 글자를 먼저 올린다(`_prefetch_code`) → 원래 도착지 `jmp $8C4F`.
    # 🔴 목록(워프 `WMODE` · 아이템 `CATB`)에서 **커서만** 움직였으면(스크롤 `$1738` 이 마지막으로 그린 값과 같음) 목록·창을 다시 그리지 않고 커서 루프 재진입 `$8CBC`(키 반복 경로 `$8D58` 이 쓰는 그것)로 곧장 간다 —
    # 종전엔 커서 한 칸마다 목록 창 전체를 다시 그려 지명 줄 복사 때문에 창이 몇 프레임 비었다(마스터 11-28 「깜빡임」, 실측: 커서 1회 뒤 f1~f3 에 목록 창 없음)
    sig = _sig_sub()
    o12 = PF_STUB + len(sig)
    CO = "28 A9 05 8D 0E 17 48 20 60 9D 68 3A 10 F5 4C BC 8C"  # 커서만 갈래 — 앞의 분기 거리(`F0`·`D0`)가 이 길이를 따라간다(11-29 회귀: 길이를 늘리고 거리를 안 고쳐 일반 메뉴 목록까지 깨졌다)
    s12 = bytes.fromhex(
        "08 E2 20 "
        + " ".join(_sig())  # 서명 없으면 WMODE·CATB 비움
        + f" AD {_lo(WMODE)} 0D {_lo(CATB)} F0 {8 + len(CO.split()):02X}"  # 목록 모드가 아니면(원판 사용 목록 등) 원래대로 — 아래 full
        + f" AD 38 17 CD {_lo(LASTSC)} D0 {len(CO.split()):02X}"  # 스크롤이 바뀌었으면 full
        + " " + CO  # 커서만 — 플래그 복구 뒤 **여섯 줄의 커서 칸을 전부 지우고**(줄 번호를 `$170E` 에 넣어 `jsr $9D60` 을 여섯 번 — 옛 줄 하나만 지우면 쪽 넘김·끝 줄 뒤 따위에서 잔상이 남았다. `jsr $9D60` = 원판이 취소할 때 쓰는 그 지우기, 커서 줄 `$170E` 는 아직 옛 값) `jmp $8CBC`. 지우기 없이 가면 지나간 줄마다 ◆ 잔상이 남는다(마스터 11-29 「워프에서 커서 움직이면 화살표 잔상」 — 원판은 창 전체를 다시 그리며 지웠다)
        + f" 28 22 {pf & 0xFF:02X} {pf >> 8 & 0xFF:02X} {pf >> 16:02X} 4C 4F 8C"  # full: 프리페치 뒤 `jmp $8C4F`
    )
    addr = {"S12": o12, "S1": STUB, "S2": STUB + len(s1), "S3": STUB + len(s1) + len(s2), "S4": STUB + len(s1) + len(s2) + len(s3), "S5": o5, "S6": o6, "S7": o7, "S8": o11}
    PF_BYTES[0] = sig + s12
    assert len(PF_BYTES[0]) <= STUB - PF_STUB, f"프리페치 스텁 {len(PF_BYTES[0])}B 가 {STUB - PF_STUB}B 를 넘는다"
    o13 = o11 + len(s11)
    # 워프의 날개 효과 루틴(`$02:D412`)의 「도착지 목록 → 이동」 갈래(`$1230` 검사를 건너뛴다)로 들어간다. 갈래 끝은 `plp ; rts`(루틴 머리 `php` 짝)라
    # **돌아올 주소를 먼저, 그 위에 `php`** 를 쌓고 `jmp` 해야 한다(11-29 실측: `php` 를 `jsl` 앞에 두면 취소 때 `plp` 가 돌아올 주소를 먹어 `$00:0005` 로 폭주)
    s13 = bytes([0xF4, (o13 + 6) & 0xFF, (o13 + 6) >> 8 & 0xFF, 0x08, 0x4C, 0x57, 0xD4, 0x6B])  # pea ret-1 ; php ; jmp $D457 ; ret: rtl
    addr["S13"] = o13
    return s1 + s2 + s3 + s4 + s5 + s6 + s7 + s11 + s13, addr


# ── 워프 목록 = 지금 장에서 갈 수 있는 곳만(마스터 12-02 「수정의탑으로 워프했더니 불탄 엘아스타로」「1장에선 온리크공국까지만」) ─────────────────────
# 원판 날개의 도착 처리는 **스토리 상태 포인터**(`[$114A]`, `$00:873D` 가 `jml [$114A+3]`)가 가리키는 장 루틴 안에 있고, 장마다 「갈 수 있는 목적지 표」(5B 항목: 번호·…, FF 끝)가
# 따로 있다 — 1장 `$1B:8811`(17곳) · 2장대 `$1B:9172`(33곳) · 종반 `$1B:9F7B`(48곳). 표에 없는 번호는 도착 처리가 엘아스타(맵 1)로 돌려보낸다(`$1B:87BC`).
# 도착지 비트열은 49비트(날개 이름 표 `$02:86D9` 순서)라 세 표를 미리 비트열로 바꿔 상태 포인터가 속한 장의 것만 켠다.
WING_ID_TABLE = 0x0286D9
WING_TABLES = {"A": 0x1B8811, "B": 0x1B9172, "C": 0x1B9F7B}
WING_B_FROM, WING_C_FROM = 0x9100, 0x9EE5  # 상태 포인터(뱅크 $1B) 하위 — 이 아래는 1장 · 이 아래는 2장대 · 그 위(와 뱅크 $1B 밖)는 종반. ⚠ 새 게임 직후 포인터는 `$1B:A7C5`(실측 12-02) — 장 표 순서 밖이라 1장 표를 쓴다(WING_C_TO 이상)
WING_C_TO = 0xA700


def _wing_masks() -> dict:
    rom = common.rom_bytes()
    ids = list(rom[common.snes2off(WING_ID_TABLE) : common.snes2off(WING_ID_TABLE) + 49])
    out = {}
    for k, a in WING_TABLES.items():
        o = common.snes2off(a)
        have = set()
        while rom[o] != 0xFF:
            have.add(rom[o])
            o += 5
        bits = [0] * 7
        for i, d in enumerate(ids):
            if d in have:
                bits[i // 8] |= 1 << (i % 8)
        out[k] = bits
    return out


def _wing_bits_code() -> list[str]:
    """도착지 비트열 — 지금 장의 표(1장 A · 2장대 B · 종반 C)만 켠다. 장은 스토리 상태 포인터(`$114A~$114C`, 뱅크 `$1B`)로 가르고, 그 뱅크가 아닐 때(동굴 입구 이벤트가 포인터를 덮은 동안 — 마스터 12-03 ③ 곶의동굴에서 니르기드 등이 나왔다)는 마지막으로 잰 장(`CLS`)을 쓴다. 처음 잰 적이 없으면 종반 표."""
    m = _wing_masks()

    def blk(k):
        return " ".join(f"A9 {m[k][j]:02X} 8D {0xC4 + j:02X} 13" for j in range(7))

    return (
        f"AD 4C 11 C9 1B F0 03 4C &wlast C2 20 AD 4A 11 C9 {WING_B_FROM & 0xFF:02X} {WING_B_FROM >> 8:02X} 90 ^wa "
        f"C9 {WING_C_FROM & 0xFF:02X} {WING_C_FROM >> 8:02X} 90 ^wb C9 {WING_C_TO & 0xFF:02X} {WING_C_TO >> 8:02X} B0 ^wa "
        f"E2 20 A9 03 8D {_lo(CLS)} 4C &wdc @wa E2 20 A9 01 8D {_lo(CLS)} 4C &wda @wb E2 20 A9 02 8D {_lo(CLS)} 4C &wdb "
        f"@wlast AD {_lo(CLS)} C9 02 F0 ^wdb C9 01 F0 ^wda "
        f"@wdc {blk('C')} 4C &wend @wdb {blk('B')} 4C &wend @wda {blk('A')} @wend"
    ).split()


CAVE_MAPS = [(0x02, 0x02), (0x11, 0x11), (0x17, 0x1A), (0x1F, 0x20), (0x2F, 0x31), (0x35, 0x3B), (0x40, 0x43), (0x46, 0x47), (0x4E, 0x54), (0x56, 0x5B), (0x5F, 0x61), (0x6C, 0x7C), (0x84, 0x85), (0x8B, 0x8E)]


def _cave_song_tokens() -> list[str]:
    """맵 번호(A) 가 동굴·탑·광산류면 곡 6, 아니면 5 로 `@setc` 에 이어 쓰는 토큰열."""
    out = []
    for i, (a, b) in enumerate(CAVE_MAPS):
        out += [f"@r{i}", f"C9 {a:02X} 90 ^r{i + 1}", f"C9 {b + 1:02X} B0 ^r{i + 1}", "A9 06 4C &setc"]
    out += [f"@r{len(CAVE_MAPS)}"]  # 어느 범위도 아니면 곡 5 그대로
    return out


def _wing_stubs(org: int, s4: int = 0, hdr2: int = 0) -> tuple[bytes, list[tuple[int, bytes, bytes]]]:
    """날개 도착지 목록 엔진(`$02:850D~86D8`)의 줄 수 상수를 **디버그 워프 목록 중에만** `PAGE1_N` 줄로 바꾸는 `jml` 스텁 여섯(깃발 `WING6` + 서명). 원판 날개 사용은 그대로 7줄·창 9.
    반환: (스텁 바이트, [(자리, 원본 바이트, 새 바이트)])"""
    n = PAGE1_N
    # 창 9 와 같은 자리·폭(행 4 · 열 7 · 폭 13)에 높이만 `PAGE1_N` 줄(2n+2 행)인 배치 기록 — 원판 날개 목록 글자 칸이 이 폭에 맞춰 있어(창 3 폭 12 로 그리면 글자 칸이 테두리를 덮는다) 폭은 그대로 둔다
    wd, ht = 12, n * 2 + 2  # (마스터 12-02 「워프창이 기본메뉴를 안 덮도록 아이템창과 같은 위치·폭」) 열 8·폭 12 = 창 3 과 같다 — 글자 칸은 한 칸 오른쪽으로 옮긴다(아래 `$02:B460`·`$02:85B0` 스텁)
    wrows = [[0x0028] + [0x0029] * (wd - 2) + [0x4028]] + [[0x002A] + [0x0108] * (wd - 2) + [0x402A]] * (ht - 2) + [[0x8028] + [0x8029] * (wd - 2) + [0xC028]]
    rec_draw = bytes([4, 8, wd, ht]) + b"".join(x.to_bytes(2, "little") for r in wrows for x in r)
    rec_zero = bytes([4, 8, wd, ht]) + bytes(2 * wd * ht)
    a_draw, a_zero = org, org + len(rec_draw)
    org = a_zero + len(rec_zero)
    setp = lambda a: f"A9 {a & 0xFF:02X} 8D 06 00 A9 {a >> 8 & 0xFF:02X} 8D 07 00 A9 {DBG_BANK:02X} 8D 08 00"  # noqa: E731  ($06~$08 에 기록 주소)
    chk = f"AD {_lo(0x1A0C)} C9 A5 D0 ^o AD {_lo(0x1A0D)} C9 5A D0 ^o AD {_lo(WING6)} F0 ^o"  # 아니면 ^o(원판 값)
    ret = lambda a: f"5C {a & 0xFF:02X} {a >> 8 & 0xFF:02X} 02"  # noqa: E731
    defs = [
        # (자리, 원본, 스텁 토큰)
        (0x02859B, "C0 06 F0 03", [chk, "C0 %02X 80 ^j" % (n - 1), "@o C0 06", "@j F0 ^e", ret(0x85A0 - 1), "@e", ret(0x85A2)]),  # 채우기 `cpy #6 ; beq`
        # 창 그리기(`$02:9F97`)가 배치 기록 포인터를 읽는 세 자리(그리기·지우기 B·C) — 디버그 워프 목록 중 창 9(`X`=$1B)면 창 3(아이템 목록 창)의 기록을 읽는다(같은 자리·같은 폭·여섯 줄).
        # 창 번호는 9 그대로라 목록 글자 그리기(날개 목록용 루틴)는 원판 경로를 탄다.
        (0x029FA5, "BF 54 BD 03", [chk, "E0 1B D0 ^o", setp(a_draw), ret(0x9FBA), "@o BF 54 BD 03 8D 06 00 BF 55 BD 03 8D 07 00 BF 56 BD 03 8D 08 00", ret(0x9FBA)]),
        (0x029FC8, "BF A5 BD 03", [chk, "E0 1B D0 ^o", setp(a_zero), ret(0x9FDD), "@o BF A5 BD 03 8D 06 00 BF A6 BD 03 8D 07 00 BF A7 BD 03 8D 08 00", ret(0x9FDD)]),
        (0x029FDF, "BF F6 BD 03", [chk, "E0 1B D0 ^o", setp(a_zero), ret(0x9FF4), "@o BF F6 BD 03 8D 06 00 BF F7 BD 03 8D 07 00 BF F8 BD 03 8D 08 00", ret(0x9FF4)]),
        (0x0285C2, "A9 07 8D 06", [chk, "A9 %02X 80 ^j" % n, "@o A9 07", "@j 8D 06 17", ret(0x85C7)]),  # 커서 창 행 수 `$1706`
        (0x02857C, "E9 06 30 03", ["48", chk, "68 E9 %02X 80 ^j" % (n - 1), "@o 68 E9 06", "@j 30 ^e", ret(0x8580), "@e", ret(0x8583)]),  # A(`$1738`)는 `pha/pla` 로 지킨다 — 검사가 A 를 쓴다  # 스크롤 한계 `$1738` = 개수 − (줄 수 − 1)
        (0x02A782, "E0 06 F0 0A", [chk, "E0 %02X 80 ^j" % (n - 1), "@o E0 06", "@j F0 ^e", ret(0xA786), "@e", ret(0xA790)]),  # 날개 목록 이름 그리기 줄 루프 `cpx #6 ; beq`(일곱 줄 → `PAGE1_N` 줄)
        (0x0285B0, "A9 08 8D 01", [chk, setp(hdr2), f"A9 {WIN_ID:02X} 8D 4F 0F 22 {s4 & 0xFF:02X} {s4 >> 8 & 0xFF:02X} {s4 >> 16:02X} A9 09 8D 4F 0F", "A9 09 80 ^j", "@o A9 08", "@j 8D 01 17", ret(0x85B5)]),  # 커서 열 `$1701` 8 → 9(창이 한 칸 오른쪽)
        (0x02B460, "18 69 0C 8D", ["48", chk, "68 18 69 0A 80 ^j", "@o 68 18 69 0C", "@j 8D BF 05", ret(0xB466)]),  # 줄 글자 시작 열(타일맵 버퍼 `$010C`+) 두 칸(4B) 앞(창은 한 칸 오른쪽이라 창 3 과 같은 글자 열) — 디버그 워프 목록 중에만
        (0x02A776, "A9 13 8D 07", [chk, "A9 11 80 ^j", "@o A9 13", "@j 8D 07 06", ret(0xA77B)]),  # 줄 글자 복사 길이 `$0607`(복사 바이트 수 − 1): 10칸(0x13) → 9칸(0x11) — 글자 열이 한 칸 오른쪽이라 10칸이면 오른쪽 테두리(열 19)를 덮는다(마스터 12-02 34번)
        # 날개 도착은 도착 곡 `$19D5`(원판 입구 코드가 5 마을/6 동굴/8·0x11 필드로 정한다)를 5 로 둬 — 동굴·탑·광산으로 디버그 워프하면 마을 BGM 이 이어졌다(마스터 12-03 ③). 새 게임 워프 표식 `RESTP`(첫 걸음·창 열기까지 켜져 있다)가 켜져 있고 곡이 5 인데 도착 맵이 동굴류면 6(곶의동굴 실측)으로 바꿔 `$146A` 에 쓴다.
        (0x02F89F, "AD D5 19 8D", [f"AD {_lo(RESTP)} D0 03 4C &n2 AD D5 19 C9 05 F0 03 4C &n2 AD 31 12"] + _cave_song_tokens() + ["@sng A9 05 4C &setc", "@n2 AD D5 19", "@setc 8D 6A 14", ret(0xF8A5)]),
        (0x0286D2, "8E DE 05 9C", ["8E DE 05 9C DC 05 48", f"AD {_lo(WING6)} F0 ^n AD DF 05 C9 01 D0 ^n 22 %RF", "@n 68", f"9C {_lo(WING6)}", ret(0x86D8)]),  # 고른 게 엘아스타(1)면 관문 플래그를 되돌려 원판이 살아 있는 마을로 보내게 한다  # 목록 끝(고름·취소 둘 다) — 깃발을 내린다
    ]
    blob = rec_draw + rec_zero
    patches = []
    pos = org
    for site, orig, toks in defs:
        flat = []
        for t in toks:
            if t.startswith("@") and " " in t:
                lab, rest = t.split(" ", 1)
                flat += [lab, rest]
            else:
                flat.append(t)
        code = debughooks._asm(flat, pos, {"RF": RF_ADDR})
        addr = (DBG_BANK << 16) | pos
        new = bytes([0x5C, addr & 0xFF, addr >> 8 & 0xFF, addr >> 16])
        patches.append((site, bytes.fromhex(orig.replace(" ", "")), new))
        blob += code
        pos += len(code)
    return blob, patches


STUBS_LEN = len(_stubs(0)[0])
TABLE_ADDR = STUB + STUBS_LEN  # 5항목 선택 분기 표(10B)는 스텁 바로 뒤


def _table(rom: bytes) -> bytes:
    o = common.snes2off(ORIG_TABLE)
    return bytes(rom[o : o + 8]) + bytes([STUB & 0xFF, STUB >> 8 & 0xFF])


# ---- 시스템 창 5번째 항목 -----------------------------------------------------------------------------------------------
def _ptr(buf, table: str, wid: int = WID) -> int:
    base = common.snes2off(TABLE_LAYOUTS[table])
    return buf[base + 3 * wid] | (buf[base + 3 * wid + 1] << 8) | (buf[base + 3 * wid + 2] << 16)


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
PAGE1_N = 6  # (12-02 밤 번복: ＥＰ 배율 줄을 뺀 마스터 판정으로 다시 6줄 — 아래는 7줄이던 때의 기록) (12-02 마스터 「벽통과 줄은 디버그 메뉴 순서대로(전투없음 바로 위)」 — 6→7줄. 날개 목록(원판 7줄)은 원래 줄 수로 돌아왔고 아이템 목록은 원판 엔진이 6줄이라 그대로 6줄이다)
_OLD6 = 6  # 워프·아이템은 이름 목록 UI 가 생기기 전까지 뺐다(마스터 11-27 「목록을 보여 주고 고르는 게 아니면 뺀다」)
FRAME_N = PAGE1_N  # 틀 줄 수 = 디버그 창 줄 수(PAGE1_N 하나) — 워프·아이템 목록도 이 줄 수에 맞춘다(마스터 12-02). 목록이 틀 안에 들어가 아이템·워프 목록(일곱 줄 / 여섯 줄)이 이 틀 안에 들어가 닫을 때 지우지 않고 틀을 덮어 그리기만 한다(깜빡임·잘림 없음, 마스터 12-02)
H1 = FRAME_N * 2 + 2  # 빈 줄 하나를 더해 시스템 창(높이 12)을 다 덮는다 — 안 덮으면 뒤에 깔린 시스템 창 아래쪽(「디버그」 줄)이 비쳐 보인다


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


DYN = {0: 2, 1: 2}  # 값이 바뀌는 줄 → 값 개수. 값마다 그 줄만 다시 그리는 띠 기록을 둔다(창 전체 재그림 없음 — 깜빡임 없음)


def _row_parts(r: int, v: int = 0) -> list:
    """줄 r 의 조각(값이 바뀌는 줄은 값 v). 순서: 벽통과(이 게임에 없다)·전투없음 → ＥＰ 배율 → 실행형(마스터 11-27). 값은 모두 `VALX` 에서 시작."""
    return [
        ["벽통과", VALX - 24, "안", 8, "함"] if v == 0 else ["벽통과", VALX - 24, "함"],  # 줄 0 — 순서: 벽통과 → 전투없음 → ＥＰ → … (마스터 12-02)
        ["전투없음", VALX - 32, "안", 8, "함"] if v == 0 else ["전투없음", VALX - 32, "함"],
        ["경험치", 4, "증가"],  # (마스터 12-02 「경험치 UP 도 경험치 증가로 — 전 게임 맞춤, UP 글자도 필요없다」)
        ["소지금", 4, ("thin", "1", 0), 2, "만", 4, "증가"],  # 얇은 1 + 1~만 2px(합성 칸을 줄이려)
        ["워프"],  # 줄 4 — 목록형 줄은 워프 → 아이템 순서(마스터 11-28 「순서 항상 지켜줘」). A = 지명 목록에서 골라 이동
        ["아이템"],  # 줄 5 — A = 이름 목록(원판 소지품 목록 선택기) — 커서가 위·아래 끝을 넘으면 원판처럼 스크롤
    ][r]


def _yellow(row: list[int], n: int) -> list[int]:
    """제목 글자 칸(LABEL_COL 부터 n 칸)에 팔레트 3(노랑 F8F800)을 켠다 — 시스템 설정 창 제목과 같다."""
    r = list(row)
    for i in range(LABEL_COL, LABEL_COL + n):
        r[i] |= 0x0C00
    return r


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
    for r in range(FRAME_N):
        frame += list(body(_row_parts(r)))
    frame.append([bot_t[0]] + [bot_t[1]] * (DBG_W - 2) + [bot_t[2]])
    assert len(frame) == H1
    recs = [pack(DBG_ROW, frame)]
    for r, n in DYN.items():  # 줄 r 의 값별 띠(글자 두 타일 줄) — 틀(왼쪽·오른쪽 가장자리)까지 같이
        for v in range(n):
            recs.append(pack(DBG_ROW + 1 + 2 * r, list(body(_row_parts(r, v)))))
    for n_ in (0, 1):  # 틀 통째 네 벌(벽통과 × 전투없음) — 열 때 값이 처음부터 맞게 한 장으로 그린다(틀을 그린 뒤 값 띠를 덧그리면 몇 프레임 「안 함」이 먼저 비쳤다 — 마스터 12-03). 표 색인 = 4 + 벽통과 + 2×전투없음
        for w_ in (0, 1):
            fv = [[top_t[0]] + [top_t[1]] * (DBG_W - 2) + [top_t[2]]]
            for r in range(FRAME_N):
                fv += list(body(_row_parts(r, w_ if r == 0 else n_ if r == 1 else 0)))
            fv.append([bot_t[0]] + [bot_t[1]] * (DBG_W - 2) + [bot_t[2]])
            recs.append(pack(DBG_ROW, fv))
    blank = [[top_t[0]] + [top_t[1]] * (DBG_W - 2) + [top_t[2]]]  # 아이템 목록 뒤 바탕 — 글자 없는 같은 틀(원판 아이템 목록은 6줄 엔진이라 7줄 틀의 아랫줄이 비쳐 보이지 않게)
    for _r in range(FRAME_N):
        up_, dn_ = body([])
        blank += [up_, dn_]
    blank.append([bot_t[0]] + [bot_t[1]] * (DBG_W - 2) + [bot_t[2]])
    assert len(blank) == H1
    recs.append(pack(DBG_ROW, blank))
    # 목록 창 왼쪽 제목 상자 — 원판은 「사용」 상자를 그리므로 같은 자리(4행 1열, 7×4)에 「아이템」 상자를 덮어 그린다
    hw = 7
    hdr = [[top_t[0]] + [top_t[1]] * (hw - 2) + [top_t[2]]]
    up, dn = body(["아이템"])
    up, dn = _yellow(up, 3), _yellow(dn, 3)  # 제목 글자는 노랑(팔레트 3, 마스터 12-02)
    hdr += [up[:hw - 1] + [up[-1]], dn[:hw - 1] + [dn[-1]]]
    hdr.append([bot_t[0]] + [bot_t[1]] * (hw - 2) + [bot_t[2]])
    recs.append(pack(4, hdr, 1))
    hdr2 = [hdr[0]]
    up, dn = body(["워프"])
    up, dn = _yellow(up, 2), _yellow(dn, 2)
    hdr2 += [up[: hw - 1] + [up[-1]], dn[: hw - 1] + [dn[-1]]]
    hdr2.append(hdr[-1])
    recs.append(pack(4, hdr2, 1))
    hdr3 = [hdr[0]]  # 디버그 창 제목 상자 — 시스템 창처럼(마스터 12-02 「디버그도 메뉴제목 추가」)
    up, dn = body(["디버그"])
    up, dn = _yellow(up, 3), _yellow(dn, 3)
    hdr3 += [up[: hw - 1] + [up[-1]], dn[: hw - 1] + [dn[-1]]]
    hdr3.append(hdr[-1])
    recs.append(pack(4, hdr3, 1))
    # 워프 목록 취소 뒤 — 원판 날개 목록이 닫히며 커맨드 창(창 1, 7×16)을 잘라 먹는다. 창 1 을 엔진으로 다시 그리면 첫 칸 「주문」이 몇 프레임 비쳐(12-02 관리자 검수) 제목 상자 「디버그」를 이미 얹은 한 장으로 그린다
    o1 = common.snes2off(_ptr(out, "A", 1))
    assert tuple(out[o1 : o1 + 4]) == (4, 1, 7, 16), tuple(out[o1 : o1 + 4])
    cmd1 = [[out[o1 + 4 + 2 * (r * 7 + c)] | (out[o1 + 5 + 2 * (r * 7 + c)] << 8) for c in range(7)] for r in range(16)]
    cmd1[:4] = [list(x) for x in hdr3]
    recs.insert(len(recs) - 4, pack(4, [cmd1[r] + frame[r] for r in range(H1)], 1))  # 커맨드 창(제목 「디버그」) + 틀을 한 장으로(열 1~19) — 목록을 닫을 때 한 번에 그려 중간 모습(「주문」·「아이템」 제목)이 안 비친다. blank(아이템 뒤 바탕) 앞
    # 아이템 목록(원판 엔진 6줄 = 14행) 아래 — 7줄 틀의 남는 두 행(18·19)을 지운 기록(지도가 보인다). 목록 창이 틀 위쪽 14행을 덮는다
    recs.insert(len(recs) - 4, bytes([DBG_ROW + 2 * PAGE1_N, DBG_COL, DBG_W, 2]) + bytes(2 * DBG_W * 2))
    recs.append(bytes([DBG_ROW, DBG_COL, DBG_W, H1]) + bytes(2 * DBG_W * H1))  # 지우기 0 기록
    return recs


def _main(ext: dict, erase: int, frame: int, hdr: int, hdr2: int, hdr3: int, lmap: int = 0, blank: int = 0, cmd1: int = 0, tail0: int = 0) -> bytes:
    S, E, C, N = debughooks.STATE, debughooks.MAGIC, CUR_VAR, debughooks.NOENC
    I = debughooks.ITEMCUR
    code = [
        "08 E2 30",
        f"AD {_lo(E)} C9 A5 D0 ^init AD {_lo(E + 1)} C9 5A F0 ^ready",
        "@init",
        f"A9 00 8D {_lo(S)} 8D {_lo(N)} 8D {_lo(debughooks.WALL)} 8D {_lo(RESTP)} 8D {_lo(CLS)} 8D {_lo(SVC)} 8D {_lo(SVD)} 8D {_lo(I)} 8D {_lo(C)} 8D {_lo(PEND)} 8D {_lo(CATB)} 8D {_lo(WMODE)} A9 A5 8D {_lo(E)} A9 5A 8D {_lo(E + 1)}",
        "@ready",
        "22 %RF",  # 이전 새 게임 워프가 남긴 관문 플래그가 있으면 되돌린다
        f"A9 00 8D {_lo(C)} 8D {_lo(PEND)} 8D {_lo(WING6)}",  # 열 때마다 맨 위부터
        "20 &full 20 &title",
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
        "AD 0E 17 D0 ^n0 4C &aw",
        "@n0 C9 01 D0 ^n1 4C &a0",
        "@n1 C9 02 D0 ^n2 4C &a5",
        "@n2 C9 03 D0 ^n3 4C &a1",
        "@n3 C9 04 D0 ^n4 4C &a8",
        "@n4 4C &a6",
        "@aw",  # 벽통과 토글
        f"AD {_lo(debughooks.WALL)} 49 01 8D {_lo(debughooks.WALL)} F0 ^woff A9 19 8D {_lo(PEND)} 4C &dw",
        f"@woff A9 17 8D {_lo(PEND)} 4C &dw",
        "@a0",
        f"AD {_lo(N)} 49 01 8D {_lo(N)} F0 ^off A9 19 8D {_lo(PEND)} 4C &d0",
        f"@off A9 17 8D {_lo(PEND)} 4C &d0",
        "@clr",  # 쪽을 바꿀 때 지우기(1쪽이 2쪽보다 낮아 아래가 남는다)
        f"A9 {WIN_ID | 0x80:02X} 8D 4F 0F C2 20 A9 {_lo(erase)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 22 %S4 60",
        "@a5",  # 경험치 증가 — 누를 때마다 파티 각자 **다음 레벨치**를 더 쌓는다(5번 누르면 다음 전투에서 5레벨, 원판 레벨업 루프 `$01:B5AC` 가 한 전투에 여러 레벨을 처리한다). 레벨 L' 를 올려 가며 남은 경험 계산 `$01:B441`(결과 `$13ED~EF`)이 0 이 아닌 첫 L' 까지 채운다(99 에서 멈춤). 레벨은 임시로만 바꾸고 되돌린다
        "E2 30 A0 00",
        "@xl 8C 80 19 BE 41 09",
        "BD CB 13 C9 FF F0 ^xs BD EC 13 29 80 D0 ^xs",
        f"BD CC 13 8D {_lo(0x1A00)}",
        "@lv 22 41 B4 01 AC 80 19 BE 41 09",
        "BD ED 13 1D EE 13 1D EF 13 D0 ^gd",
        "BD CC 13 C9 63 F0 ^rs FE CC 13 80 ^lv",
        "@gd 18 BD D5 13 7D ED 13 9D D5 13 BD D6 13 7D EE 13 9D D6 13 BD D7 13 7D EF 13 9D D7 13",
        f"@rs AD {_lo(0x1A00)} 9D CC 13",
        "22 41 B4 01 AC 80 19",
        "98 8D A3 09 22 FD 96 00",  # HUD 그 칸 다시 그리기
        "@xs AC 80 19 C8 C0 04 D0 ^xl",
        f"A9 18 8D {_lo(PEND)} 4C &loop",
        "@a6",  # 아이템 — 원판 소지품 목록 선택기(`$02:8C3D`)를 부르되 목록이 소지품 대신 번호표(CATB+줄)를 읽게 한다(S5). 열 때마다 다음 쪽
        "E2 30",
        "AD 6E 14 8D 10 1A AD 6F 14 8D 11 1A 9C 6E 14 9C 6F 14",  # 사용 목록 스크롤·커서 `$146E/F` 를 따로 맡기고 0 으로 — 디버그 목록은 늘 맨 위, 사용 목록과 커서를 안 나눈다(마스터 11-28)
        f"A9 01 8D {_lo(CATB)}",  # 번호표 = 1~118(원판 목록의 한계를 0x70 으로 늘려 한꺼번에 스크롤)
        *(["20 &fblank"] if PAGE1_N != 6 else []),
        "A9 07 8D 4F 0F A9 81 8D 50 0F 22 97 9F 02",
        f"C2 20 A9 {_lo(hdr)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4",  # 제목 상자를 「아이템」으로 덮어 그린다
        "@ia",
        f"A9 01 8D {_lo(CATB)}",  # 루프 머리 — 고르면 아이템을 주고 여기로 돌아온다(목록 창·쪽·커서 유지, B 로만 닫힘 — 마스터 11-28)
        "22 2A 9C 02 A9 01 8D DD 05 22 %S6",
        f"9C {_lo(CATB)} AD DE 05 30 ^ic AD DF 05 F0 ^ic",
        "A2 00",
        "@sc BD 01 12 F0 ^ip E8 E0 1F 90 ^sc 4C &ia",  # 가득 참 — 말없이 목록 유지
        "@ip AD DF 05 9D 01 12 4C &ia",
        f"@ic AD 10 1A 8D 6E 14 AD 11 1A 8D 6F 14 A9 18 8D {_lo(PEND)} 4C &dwc",  # 목록(창 3)·머리 상자(7)는 지우지 않는다 — 디버그 창 틀(같은 자리·같은 폭, 일곱 줄)을 덮어 그리고 제목 상자를 다시 그린다. 지우면 지도가 비쳐 깜빡이고 메뉴가 잘렸다(마스터 12-02)
        "@a8",  # 워프 — 워프의 날개 루틴을 그대로 쓴다(마스터 11-29 「워프의 날개와 똑같이 동작하는데 모든 마을이 개방된 상태」): 도착지 비트열(`$13C4~$13CA`, 49곳)을 전부 켜고 날개 효과의 목록 → 이동 갈래(`$02:D457`)를 부른다. 고르면 이동(돌아오지 않는다), 취소면 돌아온다
        "E2 30",
        "AD 6E 14 8D 10 1A AD 6F 14 8D 11 1A 9C 6E 14 9C 6F 14",
        *_wing_bits_code(),  # 도착지 비트열(`$13C4~$13CA`) — 지금 장(스토리 상태 포인터 `$114A~$114C`)의 날개 도착 표에 있는 곳만 켠다(마스터 12-02)
        f"A9 01 8D {_lo(WING6)}",  # 날개 목록 엔진을 디버그 줄 수로(끝에서 스텁이 내린다)
        f"AD 5D 11 8D {_lo(SVD)} 09 01 8D 5D 11 AD 5C 11 8D {_lo(SVC)} 09 08 8D 5C 11 A9 01 8D {_lo(RESTP)}",  # 새 게임 직후 워프 — 원판 스토리 관문(`$1B:816B` 류 이벤트: `$115D` 비트0·`$115C` 비트3 중 하나라도 켜져 있어야 통과 — 11-30 실측: 둘을 같이 세워야 새 게임에서 도착한다, 하나만으론 시녀 메시지 뒤 엘아스타 성으로 되돌아온다)을 열어 둔다. 둘을 세우고 옛 값은 스택에 — 취소로 돌아오면 되돌리고, 이동하면(돌아오지 않는다) 그대로 둔다
        "9C 52 1B 22 %S13",
        "22 %RF",  # 취소 — 스토리 플래그 복구
        f"E2 30 AD 10 1A 8D 6E 14 AD 11 1A 8D 6F 14 A9 18 8D {_lo(PEND)} 4C &dwc",  # 취소로 돌아오면 틀을 덮어 그린다(워프 목록 창 9 도 틀 안이라 지우지 않는다)
        "@a1",  # 소지금 +10000 — 3바이트 `$11FE~$1200`, 상한 9,999,999 = `$98967F`
        "C2 20 AD FE 11 18 69 10 27 8D FE 11",
        "E2 20 AD 00 12 69 00 8D 00 12",
        "C9 98 90 ^gok D0 ^cap",
        "C2 20 AD FE 11 C9 7F 96 E2 20 90 ^gok",
        "@cap",
        "C2 20 A9 7F 96 8D FE 11 E2 20 A9 98 8D 00 12",
        "@gok A9 04 8D A3 09 22 FD 96 00",  # HUD 소지금 다시 그리기(QA 와 같은 두 줄 — 원판 소지금 감소 루틴 `$00:9E02` 와 같다)
        f"A9 18 8D {_lo(PEND)} 4C &loop",
        "@dw 20 &r0 4C &loop",
        "@d0 20 &r1 4C &loop",
        "@dfull 20 &full 4C &loop",
        "@dfull2 20 &full 20 &title 4C &loop",
        "@dwc 20 &fcmd 20 &r0 20 &r1 4C &loop",  # 워프 목록 취소 — 제목 상자를 얹은 커맨드 창 한 장 + 틀(창 1 을 엔진으로 다시 그리면 「주문」이 비친다)
        "@full",  # 틀 전체 한 번 + 값 줄 띠
        f"AD {_lo(N)} 0A 18 6D {_lo(debughooks.WALL)} 18 69 04 4C &strip",  # 값에 맞는 틀 한 벌(표 색인 4~7) — 띠 그리기와 같은 길
        "@strip",  # A = 띠 색인 → 그 줄만 그린다
        f"0A AA C2 20 BF %TABLE 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4 60",
        f"@r0 AD {_lo(debughooks.WALL)} 18 69 00 4C &strip",
        f"@r1 AD {_lo(N)} 18 69 02 4C &strip",
        "@fcmd",
        f"C2 20 A9 {_lo(cmd1)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4 60",
        "@fblank",  # 아이템 목록 뒤 바탕 — 글자 없는 틀 한 장 + 아래 남는 두 행 지우기(원판 아이템 목록은 6줄 엔진이라 7줄 틀의 아랫줄이 목록 밑에 안 남게)
        f"C2 20 A9 {_lo(blank)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4",
        f"C2 20 A9 {_lo(tail0)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4 60",
        "@snd E2 30 22 18 85 1E 60",
        "@title",  # 제목 상자 「디버그」 — 기록 하나로 틀·글자를 다 그린다(원판 「사용」 상자를 먼저 그리면 「사용」 글자가 몇 프레임 비쳤다)
        f"C2 20 A9 {_lo(hdr3)} 8D 06 00 E2 20 A9 {DBG_BANK:02X} 8D 08 00 A9 {WIN_ID:02X} 8D 4F 0F 22 %S4 60",
        "@cancel",
        "A9 01 8D 4F 0F 22 97 9F 02 20 &clr 28 6B",  # 닫을 때 — 루트 메뉴 창(1)을 먼저 원판대로 다시 그리고(제목 상자 자리까지 덮는다) 오른쪽 틀(열 8~, 루트 메뉴 칸 밖)만 지운다. 종전 「전체 지우기 → 창 7 지우기 → 창 1 다시」 순서는 사이에 NMI 가 끼면 루트 메뉴 윗부분(제목 칸·첫 줄)이 빈 채 한 프레임 보였다(마스터 12-03)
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
    ext0 = {"LMAP": 0, "TABLE": 0, "S2": 0, "S3": 0, "S4": 0, "S6": 0, "S13": 0, "RF": 0}
    n = len(_main(ext0, 0, 0, 0, 0, 0))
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
    ctr = _lo(0x1A04)
    NEXT_LONG = f"{NEXT_ADDR & 0xFF:02X} {NEXT_ADDR >> 8 & 0xFF:02X} {NEXT_ADDR >> 16:02X}"
    return debughooks._asm(
        [
            "08", "E2 20", f"AD {_lo(WMODE)}", f"0D {_lo(CATB)}", "D0 ^go", "28", "6B",  # 워프(WMODE)와 아이템(CATB) 목록 둘 다 — 쪽을 넘길 때마다 슬롯 절반을 번갈아(아이템 목록은 이 보호가 없어 쪽 넘김 잔상이 났다, 마스터 11-29)
            "@go", f"AD 38 17", f"CD {_lo(LASTSC)}", "D0 ^chg", "28", "6B",  # 쪽·줄 위치가 그대로면(커서만 움직임) 건너뜀
            "@chg", f"8D {_lo(LASTSC)}", f"AD {_lo(HALF)}", "49 01", f"8D {_lo(HALF)}", "D0 ^hi", "A9 00", "80 ^st", "@hi", f"A9 {HALF_B:02X}",
            "@st", f"8F {NEXT_LONG}",  # 슬롯 링 머리를 이번 쪽 절반(0 또는 75)으로 — 보이는 앞 쪽은 반대 절반이라 새 글자가 앞 쪽 칸을 안 덮는다
            f"AD {_lo(WMODE)}", "D0 ^wm", "28", "6B",  # 아이템 목록은 줄 글자 미리 올리기(지명 복사)가 없다 — 절반 교대만
            "@wm", "E2 30",  # (종전엔 여기서 목록 창(3)을 먼저 지웠다 — 쪽 넘김마다 0.2초 빈 창이라 걷었다. 슬롯 절반 교대(HALF)가 옛 쪽 글자 칸을 지킨다)
            "E2 20", f"9C {ctr}",
            "@lp", "AD 38 17", "18", f"6D {ctr}", f"C9 {LMAP_N:02X}", "90 ^ok", "28", "6B",
            "@ok", "C2 30", "29 FF 00", "8D 0D 00", "0A", "0A", "0A", "18", "6D 0D 00", "18", "6D 0D 00", "AA", "E2 20",
            f"BF {lm}", "C2 30", "29 FF 00", "0A", "AA",
            f"22 {ps & 0xFF:02X} {ps >> 8 & 0xFF:02X} 02",
            # 이 줄 글자가 다 올라갈 때까지 **엔진의 프레임 기다리기**(`jsl $00:A63E`, A=프레임 수 — 목록 키 반복에 쓰는 그것)로 한 프레임씩 기다린다. 이 자리에선 제자리 돌기로는 NMI 큐 비움이 안 돌아 큐가 넘쳤다
            "E2 30", "A9 20", "8D 12 1A", "@w", f"AF {Q_HEAD & 0xFF:02X} {Q_HEAD >> 8 & 0xFF:02X} {Q_HEAD >> 16:02X}", f"CF {Q_TAIL & 0xFF:02X} {Q_TAIL >> 8 & 0xFF:02X} {Q_TAIL >> 16:02X}", "F0 ^d", "A9 01", "22 3E A6 00", "CE 12 1A", "D0 ^w", "@d",
            "E2 20", f"EE {ctr}", f"AD {ctr}", f"C9 {PAGE1_N:02X}", "90 ^lp", "28", "6B",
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
        if i != 0 and (i == 1 or kr[i] != kr[i - 1]) and kr[i] not in {kr[j] for j in keep}:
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
        (debughooks.WALL_SITE, 4, debughooks.WALL_ORIG, b""),
        (RESET_SITE, 3, bytes.fromhex("4c0080"), b""),
        (LIST_SITE_A, 3, bytes.fromhex("bd0112"), b""),
        (LIST_SITE_B, 3, bytes.fromhex("bd0112"), b""),
        (SEL_SITE, 3, bytes.fromhex("bd1e17"), b""),
        (NAME_SITE, 4, NAME_ORIG, b""),
        (PG_SITES[0], 4, bytes.fromhex("AD381718"), b""),
        (PG_SITES[1], 4, bytes.fromhex("AD381738"), b""),
        (PG_SITES[2], 4, bytes.fromhex("AD0E17C9"), b""),
        (PG_SITES[3], 4, bytes.fromhex("AD0E17C9"), b""),
        (WG_SITES[0], 4, bytes.fromhex("AD0B1D18"), b""),
        (WG_SITES[1], 4, bytes.fromhex("AD0B1D38"), b""),
        (WG_SITES[2], 4, bytes.fromhex("AD0E17C9"), b""),
        (WG_SITES[3], 4, bytes.fromhex("AD0E17C9"), b""),
        (MASK_SITE, 4, bytes.fromhex("bf8d8d02"), b""),
        (REDRAW_SITE, 3, bytes.fromhex("4c4f8c"), b""),
    ]


def _w_body(kind: str, n: int, sfx: str) -> list[str]:
    """날개 도착지 목록 쪽 넘김 한 갈래의 본문(줄 수 `n`). 라벨 끝에 `sfx` 를 붙여 두 벌(7줄·`PAGE1_N` 줄)이 한 코드 안에 같이 든다."""
    L = lambda t: t + sfx  # noqa: E731
    lim = "38 E9 01 8D 09 1A"  # 한계 = `$1738` − 1 (= 개수 − 줄 수. `$1738` = 개수 − (줄 수 − 1) 로 원판/패치가 맞춘다)
    nn = f"{n:02X}"
    if kind == "WR":
        return [
            "AD 38 17 C9 08 90 ^" + L("wro"), lim + " AD 0B 1D CD 09 1A B0 ^" + L("wr0"),
            f"18 69 {nn} CD 09 1A 90 ^" + L("wrs") + " AD 09 1A", "@" + L("wrs"), "8D 0B 1D 5C CF 86 02",
            "@" + L("wr0"), "AD 09 1A 8D 0B 1D 5C CF 86 02",
            "@" + L("wro"), f"AD 0B 1D 18 69 {nn} CD 38 17 90 ^" + L("wrt") + " AD 38 17 3A", "@" + L("wrt"), "8D 0B 1D 5C CF 86 02",
        ]
    if kind == "WL":
        return [
            "AD 38 17 C9 08 90 ^" + L("wlo"), lim + " AD 0B 1D D0 ^" + L("wls") + " A9 00 80 ^" + L("wlt"),
            "@" + L("wls"), f"38 E9 {nn} 10 ^" + L("wlt") + " A9 00", "@" + L("wlt"), "8D 0B 1D 5C CF 86 02",
            "@" + L("wlo"), f"AD 0B 1D 38 E9 {nn} 10 ^" + L("wlp") + " A9 00", "@" + L("wlp"), "8D 0B 1D 5C CF 86 02",
        ]
    if kind == "WD":
        return [
            f"AD 0E 17 C9 {n - 1:02X} D0 ^" + L("wdr"), "AD 38 17 C9 08 90 ^" + L("wdo"), lim + " AD 0B 1D CD 09 1A B0 ^" + L("wdw"),
            "1A 8D 0B 1D 5C CF 86 02",
            "@" + L("wdw"), "5C CF 86 02",
            "@" + L("wdo"), "AD 0B 1D 1A CD 38 17 90 ^" + L("wds") + " 3A", "@" + L("wds"), "8D 0B 1D 5C CF 86 02",
            "@" + L("wdr"), "AD 0E 17 1A 8D 02 17 5C CF 86 02",
        ]
    return [  # WU
        "AD 0E 17 D0 ^" + L("wur"), "AD 38 17 C9 08 90 ^" + L("wuo"), lim + " AD 0B 1D D0 ^" + L("wud"),
        "5C CF 86 02",
        "@" + L("wud"), "3A 8D 0B 1D 5C CF 86 02",
        "@" + L("wuo"), "AD 0B 1D 3A 10 ^" + L("wus") + " A9 00", "@" + L("wus"), "8D 0B 1D 5C CF 86 02",
        "@" + L("wur"), "AD 0E 17 3A 8D 02 17 5C CF 86 02",
    ]


def _w_entry(kind: str, n_orig: int) -> list[str]:
    """진입점 `@WR`… — 디버그 워프 목록 중(서명 + 깃발 `WING6`)이면 `PAGE1_N` 줄 본문, 아니면 원판 줄 수 본문(`n_orig`)."""
    chk = f"AD {_lo(0x1A0C)} C9 A5 D0 ^{kind}7 AD {_lo(0x1A0D)} C9 5A D0 ^{kind}7 AD {_lo(WING6)} F0 ^{kind}7"
    return ["@" + kind, chk, *_w_body(kind, PAGE1_N, "6"), "@" + kind + "7", *_w_body(kind, n_orig, "7")]


def _paging_code(org: int) -> tuple[bytes, list[int], list[int]]:
    """쪽 넘김 핸들러(오른쪽 +6 · 왼쪽 −6 · 아래 · 위) 대체 — 아이템 목록(`CATB`≠0)이면 처음↔끝을 돌고(마스터 11-29 「1페이지에서 왼쪽 페이징하면 끝페이지로 · 맨 처음 항목에서 위로 가면 맨 끝 항목으로」),
    아니면 원판 코드 그대로다. 스크롤 `$1738` · 커서 줄 `$170E` · 새 커서 줄 `$1702`, 끝은 원판 다시 그리기 `$02:8DF8`. 8비트 A·X 전제(원판이 그렇게 부른다). 목록 끝 스크롤 = 0x70."""
    sig = " ".join(_sig())
    CAT, SC = _lo(CATB), "38 17"
    BACK = "5C F8 8D 02"
    LIM = "70"
    code = [
        "@R", sig, f"AD {CAT}", "D0 ^rl",
        f"AD {SC} 18 69 06 C9 18 30 ^rs A9 18", "@rs", f"8D {SC} {BACK}",
        "@rl", f"AD {SC} C9 {LIM} 90 ^ra A9 {LIM} 80 ^rt", "@ra", f"18 69 06 C9 {LIM} 90 ^rt A9 {LIM}", "@rt", f"8D {SC} {BACK}",
        "@L", sig, f"AD {CAT}", "D0 ^ll",
        f"AD {SC} 38 E9 06 10 ^ls A9 00", "@ls", f"8D {SC} {BACK}",
        "@ll", f"AD {SC} D0 ^lm A9 00 80 ^lt", "@lm", "38 E9 06 10 ^lt A9 00", "@lt", f"8D {SC} {BACK}",
        "@D", sig, "AD 0E 17 C9 05 D0 ^dr", f"AD {CAT}", "D0 ^dl",
        f"AD {SC} 1A C9 18 30 ^ds A9 18", "@ds", f"8D {SC} {BACK}",
        "@dl", f"AD {SC} C9 {LIM} B0 ^dw 1A 8D {SC} {BACK}",
        "@dw", f"{BACK}",
        "@dr", f"AD 0E 17 1A 8D 02 17 {BACK}",
        "@U", sig, "AD 0E 17 D0 ^ur", f"AD {CAT}", "D0 ^ul",
        f"AD {SC} 3A 10 ^us A9 00", "@us", f"8D {SC} {BACK}",
        "@ul", f"AD {SC} D0 ^um {BACK}",
        "@um", f"3A 8D {SC} {BACK}",
        "@ur", f"AD 0E 17 3A 8D 02 17 {BACK}",
        # ── 날개 도착지 목록(창 9) — 스크롤 `$1D0B` · 개수 `$1738` · 쪽 7줄. 원판은 오른쪽·아래가 개수−1 까지 넘어가 끝 뒤 줄(`$1D0C` 밖 = 0 → 이름 표 `$86D9` 를 못 찾고 표 밖 쓰레기)이
        #    주황 글자·깨진 글자로 떴다(마스터 11-29 「끝 페이지 뒤 다음 쪽 주황색」). 마지막 쪽을 개수−7 로 묶고 처음↔끝을 돈다. 개수 ≤ 7 이면 원판 그대로.
        *_w_entry("WR", 7), *_w_entry("WL", 7), *_w_entry("WD", 7), *_w_entry("WU", 7),
    ]
    flat = []
    for tk in code:
        if tk.startswith("@") and " " in tk:
            lab, rest = tk.split(" ", 1)
            flat += [lab, rest]
        else:
            flat.append(tk)
    code_b = debughooks._asm(flat, org)
    pos, labs = 0, {}
    for tk in flat:  # `debughooks._asm` 1패스와 같은 셈(라벨 주소 — 진입점 R·L·D·U)
        if tk.startswith("@"):
            labs[tk[1:]] = org + pos
            continue
        for q in tk.split():
            pos += 3 if q.startswith("%") else 2 if q.startswith("&") else 1
    assert pos == len(code_b)
    return code_b, [labs[k] for k in ("R", "L", "D", "U")], [labs[k] for k in ("WR", "WL", "WD", "WU")]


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
    ext = {"LMAP": (DBG_BANK << 16) | lay["end"], "TABLE": (DBG_BANK << 16) | lay["table"], "S2": sa["S2"], "S3": sa["S3"], "S4": sa["S4"], "S6": sa["S6"], "S13": sa["S13"], "RF": RF_ADDR}
    erase = lay["addrs"][-1]
    code = _main(ext, erase, lay["addrs"][0], lay["addrs"][-4], lay["addrs"][-3], lay["addrs"][-2], lay["end"], lay["addrs"][-5], lay["addrs"][-7], lay["addrs"][-6])
    table = b"".join(a.to_bytes(2, "little") for a in lay["addrs"][1:-7]).ljust(24, b"\0")  # 띠 열한 개(22B) + 채움 — 기록은 표 뒤 24B 에서 시작한다(`_layout`)
    blob = code + table + b"".join(lay["recs"]) + lm
    assert len(code) == lay["code_len"] and lay["table"] == CODE_ORG + len(code)
    assert lay["end"] == CODE_ORG + len(blob) - len(lm)
    ep_org = CODE_ORG + len(blob)
    ep = debughooks.ep_code(ep_org)
    ct_org = ep_org + len(ep)
    ct = debughooks.ct_code(ct_org)
    hide_org = ct_org + len(ct)
    hide = b""  # 🔴 옛 몬스터 숨김·생성 막기는 11-29 에 걷었다 — 전투없음은 몬스터를 보이고 움직이게 두고 접촉(`ct_code`)만 막는다(마스터 11-29). 12-02: 덧댄 접촉 우회(ct2)도 걷었다(마스터 「기본동작만」)
    nospawn_org = hide_org + len(hide)
    nospawn = b""
    wall_org = nospawn_org + len(nospawn)
    wall = debughooks.wall_code(wall_org, RF_ADDR)
    mk_org0 = wall_org + len(wall)
    mk0 = debughooks._asm([f"AD {_lo(CATB)}", f"0D {_lo(WMODE)}", "F0 ^o", "A9 FF", "6B", "@o", "BF 8D 8D 02", "6B"], mk_org0)
    nm0 = _name_code(mk_org0 + len(mk0), (DBG_BANK << 16) | lay["end"], sa["S8"])
    pf_org = mk_org0 + len(mk0) + len(nm0)
    pf = _prefetch_code(pf_org, (DBG_BANK << 16) | lay["end"], sa["S8"])
    stubs, sa2 = _stubs(main_addr, (DBG_BANK << 16) | pf_org)  # 스텁 길이는 주소와 무관 — 프리페치 주소만 채워 다시 만든다
    assert sa2 == sa
    pg_org = pf_org + len(pf)
    pg, pg_addrs, wg_addrs = _paging_code(pg_org)
    wg_org = pg_org + len(pg)
    wgs, wg_patches = _wing_stubs(wg_org, sa["S4"], lay["addrs"][-3])
    full = blob + ep + ct + hide + nospawn + wall + mk0 + nm0 + pf + pg + wgs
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
    rfb = restore_code()
    ro = common.snes2off(RF_ADDR)
    if bytes(out[ro : ro + len(rfb)]) != b"\xff" * len(rfb):
        raise SystemExit(f"되돌리기 루틴 자리가 비어 있지 않다 {common.fmt(RF_ADDR)}")
    out[ro : ro + len(rfb)] = rfb
    rs = common.snes2off(RESET_STUB)
    stub_r = debughooks._asm([f"9C {_lo(debughooks.MAGIC)} 9C {_lo(debughooks.MAGIC + 1)} 4C 00 80"], RESET_STUB)
    if bytes(out[rs : rs + len(stub_r)]) != b"\xff" * len(stub_r):
        raise SystemExit(f"리셋 스텁 자리가 비어 있지 않다 {common.fmt(RESET_STUB)}")
    out[rs : rs + len(stub_r)] = stub_r
    so = common.snes2off(RESET_SITE)
    out[so : so + 3] = bytes([0x4C, RESET_STUB & 0xFF, RESET_STUB >> 8 & 0xFF])  # jmp 스텁
    so = common.snes2off(debughooks.WALL_SITE)
    wall_a = (DBG_BANK << 16) | wall_org
    out[so : so + 4] = bytes([0x22, wall_a & 0xFF, wall_a >> 8 & 0xFF, wall_a >> 16])
    for site in (debughooks.CT_SITE, debughooks.CT2_SITE):
        so = common.snes2off(site)
        out[so : so + 5] = bytes([0x22, ct_a & 0xFF, ct_a >> 8 & 0xFF, ct_a >> 16, 0xEA])
    for site, key in ((LIST_SITE_A, "S5"), (LIST_SITE_B, "S5"), (SEL_SITE, "S7")):
        so = common.snes2off(site)
        a5 = sa[key]
        out[so : so + 3] = bytes([0x20, a5 & 0xFF, a5 >> 8 & 0xFF])  # jsr 스텁(뱅크 $02 안)
    for site, a5 in zip((*PG_SITES, *WG_SITES), (*pg_addrs, *wg_addrs), strict=True):
        so = common.snes2off(site)
        out[so : so + 4] = bytes([0x5C, a5 & 0xFF, a5 >> 8 & 0xFF, DBG_BANK])  # jml 쪽 넘김 루틴(뱅크 $3F)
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
    mk_org = wall_org + len(wall)
    mk = debughooks._asm([f"AD {_lo(CATB)}", f"0D {_lo(WMODE)}", "F0 ^o", "A9 FF", "6B", "@o", "BF 8D 8D 02", "6B"], mk_org)
    so = common.snes2off(MASK_SITE)
    out[so : so + 4] = bytes([0x22, mk_org & 0xFF, mk_org >> 8 & 0xFF, DBG_BANK])  # jsl 마스크 읽기
    # 날개 도착지 목록 엔진의 줄 수 상수 — 디버그 워프 목록 중에만 `PAGE1_N` 줄(스텁이 `WING6` 를 본다). 원판 날개 사용은 그대로
    rngs = [(bo, bo + len(full))]
    for site, orig, new in wg_patches:
        so = common.snes2off(site)
        if bytes(rom[so : so + len(orig)]) != orig:
            raise SystemExit(f"날개 목록 자리가 예상과 다르다 {common.fmt(site)}: {rom[so : so + len(orig)].hex()}")
        out[so : so + len(new)] = new
        rngs.append((so, so + len(new)))
    global _RANGES
    _RANGES = rngs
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
    r.append((common.snes2off(RESET_STUB), common.snes2off(RESET_STUB) + 9))
    r.append((common.snes2off(RF_ADDR), common.snes2off(RF_ADDR) + len(restore_code())))
    for site, n, _o, _ in _hooks(rom):
        r.append((common.snes2off(site), common.snes2off(site) + n))
    return r
