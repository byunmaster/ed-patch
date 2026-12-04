"""디버그 메뉴 확장 — 원판 15항목 메뉴(필드 `X+Y+Z`)에 **전투 없음 · 벽 통과 · 이동 속도** 토글 셋을 더한다(마스터 11-27).

    python3 games/ss-ed3/tools/patch_debug_menu.py --check    # 원본 바이트가 예상과 같은지 · 스텁 검산 · 크기

원판 메뉴(`0x0601641C`)는 **자료로 돈다**: 라벨 포인터 배열(`0x06079674`, 0 으로 끝)을 읽어 두 열로 그리고(개수는 0 이 나올 때까지 센다),
고른 줄 번호로 처리기 표(`0x06079634`)를 부른다(`jsr`, 반환 0 이면 메뉴로 돌아온다). 둘 다 그 함수의 풀 리터럴 하나씩(`0x06016508` · `0x06016524`)이 가리킨다.
→ 두 배열을 **새 자리(폰트 RAM 코드 예약 칸 `codearea.DBGM`)로 옮겨 3개를 더하고** 그 풀 리터럴 둘만 새 자리로 바꾼다. 메뉴 코드 자체는 안 건드린다.
(에뮬 실측 11-27: 배열을 RAM 에 18 개로 늘려 쓰면 두 열 9 줄로 그려지고 줄 간격·창 모양이 그대로다.)

🔴 **토글은 코드·상수 자리를 직접 쓰거나 플래그를 뒤집는다** — 끄면 원판 바이트로 복귀한다:
  전투 없음 `0x0600A47C` `mov r0,r8`(6803) ↔ `mov #-1,r8`(E8FF, 전투 구역 없음) · 이동 속도 `0x060084E4`·`0x060084EC` 배정도 상수(256.0 · 192.0)의 윗 워드 ↔ 2 배.
  벽 통과 = **타일 속성 읽기 함수 `0x06004CE0`**(코너 네 칸을 읽는 `0x06005044` 가 풀 리터럴 `0x060050D8` 로 부른다) 앞에 **감싸는 스텁**을 끼운다 —
  플래그(우리 변수 1B)가 켜져 있으면 속성을 늘 0(막힘 없음)으로 돌려준다. (QA 빌드의 `0x0600968C` 한 곳 패치는 위쪽 한 갈래만 막았다 — 마스터 11-27 실측: 같은 방 벽에서 아래·왼쪽은 안 뚫렸다.)
  SH-2 는 쓰기 통과 캐시라 코드 자리 쓰기가 캐시 줄도 갱신한다 — 실화면 근거 proof-1127-debug.
라벨은 처리기가 줄 번호 자리의 **포인터를 켬/끔 문자열로 바꿔** 갱신한다. 상태는 코드 바이트가 정본(부팅하면 원판 = 끔).
"""

import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codearea as CA
import hold
import voicecheck as VCK
import hangul_map as H

BASE = 0x06004000
LIT_LAB, LIT_HND = 0x06016508, 0x06016524  # 메뉴 함수의 풀 리터럴 — 라벨 배열 · 처리기 표 주소
LAB_ORIG, HND_ORIG = 0x06079674, 0x06079634
N_ORIG = 15
DROP_TOP = 4  # 원판 `맵 설정`(MAP·XPOS·YPOS 번호 입력) 줄 — 이름 목록이 아니라 번호를 올리는 방식이라 뺀다(마스터 11-27)
DROP_SEL = 7  # 원판 `セレクトマップ`(맵 선택) — 지명 지도는 지역 해방 플래그가 필요해 이름 목록 워프로 안 쓰인다(원판도 지도에 머묾, 11-27 실측) → 새 「워프」 목록으로 대체
DROP_END = 10  # 원판 `엔딩` — 디스크 1 에서 끝까지 가면 영상 대기로 멈춰 버튼으로도 못 빠져나온다(11-27 실측) → 빠져나올 수 없는 줄은 뺀다(디버그 가이드)
DROP_DBG = 14  # 원판 `debug` 하위 메뉴(LV·Pia 처리기가 음성 스텁에 덮여 깨져 있고 나머지는 번호 입력·덤프 화면) — 통째로 안 쓴다
DROP_GRP = 11  # 원판 `엔딩(GRP)` — 제품 디스크의 END##.GRP 는 압축 그림인데 뷰어는 풀지 않고 VDP2 VRAM 에 올린다(깨진 화면) · 열었다 닫으면 룰렛 회전판 색이 깨진다 → 뺀다(마스터 12-04 확정)
#   일반 사용자에게 필요 없는 줄(마스터 12-04): `플래그 설정` · `타이틀` · `세이브 로드` — 뺀다. `이펙트`(샤리네·천구의 연출 여덟) — 멈추진 않지만 재생 뒤 배경 색이 깨진 채 남는다(워프로 나가야 풀림) → 줄 전체를 뺀다
DROP_FLAG, DROP_TITLE, DROP_FX, DROP_SL = 2, 8, 9, 12
#   `블랙잭` — 카지노 맵에 사람들 틈에 세울 뿐 움직일 수도 판을 시작할 수도 없다. 판 루틴(`0x0603DB4C`)을 직접 부르면 판은 돌지만 끝내기 물음 창에서 멈춘다 → 뺀다
DROP_BJ = 5
WARP_PLACES = (  # (맵 번호, 도착 X 타일, 도착 Y 타일) — 마을·도시·성 29곳, 이야기 순(장 → 그 장에서 지나는 차례). 도착 칸 = **바깥 맵에서 그 맵으로 들어올 때의 도착 칸**(원판 맵 스크립트의 이동 연산)
    #   같은 이름 맵이 여럿이라(라그픽 마을 ×5 · 루드 성 ×3 …) 지명이 아니라 도착 연산의 출처 맵으로 고른다. 라그픽 마을은 관문 길(맵 52)에서 들어오는 바깥 마당(맵 85)
    (85, 24, 34), (2, 30, 39), (5, 26, 31), (6, 96, 120), (8, 113, 15), (10, 23, 42),  # 서장: 라그픽 마을 · 초록고원 · 디네 · 라그나 · 닐리 · 알데
    (12, 19, 61), (15, 217, 49), (16, 15, 152), (18, 17, 31),  # 1장: 테그라 · 치타 · 넬바 성 · 튜엘
    (20, 38, 17), (21, 18, 23), (23, 14, 56),  # 2장: 다이스 · 다츠 · 볼트
    (24, 212, 199), (73, 45, 78), (26, 15, 64),  # 3장: 이그니스 · 안데라 · 안데라 성
    (29, 234, 115), (31, 234, 163), (32, 15, 70), (34, 30, 100),  # 4장: 시플 · 북히츠 가도 · 올도스 · 하이젠
    (37, 14, 61), (56, 44, 53),  # 5장: 홀크 · 홀크 요새
    (39, 178, 156), (44, 17, 54),  # 6장: 바라카 · 기드넬
    (43, 95, 171), (45, 38, 11),  # 7장: 돌페스 · 아로자
    (48, 27, 122), (49, 16, 56), (50, 53, 27),  # 종장: 루드 · 루드 성 · 이자벨의 탑
)
#   「워프」 줄은 제품에서 뺀다(마스터 12-04 — 이야기가 한 줄기라 워프로 간 마을이 그 시점 상태가 아니다). `hold_for_master.json` warp — 풀면(`ED_HOLD_RELEASE=warp`) 줄·목록 자료가 다시 든다
WARP_ON = not hold.held("warp")
N_WARP = len(WARP_PLACES) if WARP_ON else 0
WARP_REQ, WARP_MASK, WARP_FADE = (
    0x06089AE0,
    0x060797DE,
    0x060793B2,
)  # 원판 `맵 설정` 처리기가 쓰는 워프 요청 구조 · 가림 값 · 페이드 값
MENU_STRUCT, WIDGET_DRAW, WIDGET_CLR, WIDGET_PICK = (
    0x060940C0,
    0x0601BC20,
    0x0601BCA4,
    0x0601BCCC,
)  # 원판 메뉴 구조·목록 위젯
WARP_LABEL = "워프"
#   (켬/끔 라벨 한글 · 종류 · 자리 · 원본 · 새것)
#   🔴 11-30: 종전 `0x0600F57A`(상태기계 상태 3 → 4 를 막음)는 **전투 구역에 서면 필드가 영구 정지**했다 — 구역 진입 때 필드가 「전투 준비 중」(상태 ≠ 0)으로 조작을 잠그고 상태 4 를 기다리는데
#   4 로 못 가니 안 풀린다(실측: 켬 상태로 구역 칸에 서면 입력 무반응, 패치 바이트만 원판으로 되돌리면 다음 프레임 전투 시작).
#   → 구역 판정 결과를 받는 필드 루프의 `mov r0,r8`(`0x0600A47C`, 구역 검사 `0x0600CA10` 의 반환을 받는 자리)을 `mov #-1,r8`(구역 없음)로 바꿔 **구역에 들어섰다는 사실 자체를 없앤다**.
ENC_SITE, ENC_ORIG, ENC_NEW = 0x0600A47C, 0x6803, 0xE8FF  # mov r0,r8 ↔ mov #-1,r8
CURSOR_TOP = (  # 메뉴 열 때 커서를 맨 위로 — 원판은 닫을 때 저장한 커서 칸(`@r11`)·쪽(`0x06016510`)을 열 때 복원한다. 읽는 명령 둘을 `mov #0,r1` 로 바꾼다
    (0x06016466, 0x61B1, 0xE100),  # mov.w @r11,r1 → mov #0,r1 (커서 칸)
    (0x0601646E, 0x6111, 0xE100),  # mov.w @r1,r1  → mov #0,r1 (쪽)
)
ATTR_LIT, ATTR_FN = (
    0x060050D8,
    0x06004CE0,
)  # 타일 속성 읽기 함수를 가리키는 풀 리터럴(`0x06005044` 안) · 그 함수
TILE_MAP = 0x00220000  # 타일 번호 표(256×256 워드) — 맵 밖은 0
SPD_X, SPD_Y = 0x060084E4, 0x060084EC  # 배정도 256.0 · 192.0 — 윗 워드만 바꾼다
SPD_X_ORIG, SPD_X_NEW = 0x40700000, 0x40800000  # 256.0 → 512.0
SPD_Y_ORIG, SPD_Y_NEW = 0x40680000, 0x40780000  # 192.0 → 384.0
LABELS = (  # (끔, 켬) — 켬/끔 표기는 이 게임 설정 창(「스테레오 켬」)을 따른다 · 켜고 끄는 줄은 맨 위에 고속이동 · 벽통과 · 전투없음 순(마스터 11-27, 전 기종 공통)
    (
        "고속이동 끔",
        "고속이동 켬",
    ),  # 값은 같은 열 오른쪽에 맞춘다 — 이름과 값 사이를 공백으로 채운다(끔·켬은 한 글자라 시작도 같다)
    ("벽통과   끔", "벽통과   켬"),  # (공백 = 반 칸 · 한글 = 한 칸 — 같은 열에서 값 끝이 맞는다)
    ("전투없음 끔", "전투없음 켬"),
)
N_NEW = len(LABELS)
#   실행형 줄(값 없음) — 켜고 끄는 줄 바로 아래(마스터 11-27 순서: 경험치 증가 → 소지금 1만 증가 · 12-02 「UP」 글자 뺌)
#   「음성 이벤트」(V01~V19 장면 목록)는 제품에서 뺀다(마스터 12-04 「다 하던가 다 빼던가」 — `hold_for_master.json` voice). 풀면(`ED_HOLD_RELEASE=voice`) 줄·스텁·목록 자료가 다시 든다
VOICE_ON = not hold.held("voice")
EXEC_LABELS = ("경험치 증가", "소지금 1만 증가") + (("워프",) if WARP_ON else ()) + ("아이템 추가",) + (("음성 이벤트",) if VOICE_ON else ())  # 「워프」·「아이템 추가」 = 이름 목록에서 골라 가는 하위 목록
N_EXEC = len(EXEC_LABELS)
PARTY_N, PARTY_ID, PARTY_BASE, PARTY_STRIDE = (
    0x002FF390,
    0x002FF3A0,
    0x002FF3A4,
    76,
)  # 파티 수(u16) · 멤버 번호(바이트 배열) · 멤버 구조(경험치 +20 · 레벨 u16 +32)
EXP_NOGO = 0x0607AD2C  # 멤버 번호별 「건너뜀」 바이트(전투 종료 함수와 같은 거름)
EXP_TABS = 0x06079460  # 멤버별 레벨업 필요 경험치 표 포인터 배열 — 항목 48B, 첫 u32 = 그 레벨에서 오르는 데 필요한 값
PIA_ADDR, PIA_MAX, PIA_STEP = 0x002FF3BC, 99999, 10000  # 소지금(Pia) u32 = 멤버 구조 기준 +24
#   (배열 자리 `POS`·`ALL_POS` 는 남는 원판 줄 수가 정해진 뒤 — 아래 `MAIN_ORIG` 옆에서 잡는다)
STR_LEN = 16
LAB_AT = CA.DBGM  # 라벨 배열 (15 + 3 + 0 끝) × 4B
HND_AT = LAB_AT + 80  # 처리기 표
STR_AT = HND_AT + 80  # 문자열 6 × 16B
VAR_AT = STR_AT + STR_LEN * (
    2 * N_NEW + N_EXEC
)  # 벽 통과 플래그(1B, 0 = 끔) — 폰트 칸에서 0 으로 올라온다
STUB_AT = VAR_AT + 16  # 속성 읽기 감싸는 스텁
STUB_LEN = 224
SPDG_AT = STUB_AT + STUB_LEN  # 이벤트 중 고속이동 일시 정지 — 필드 틱 훅(`_speed_gate`)
SPDG_LEN = 144  # 부분 함수(96B 안팎) + 필드 틱 래퍼(`_tick_wrap`)
EVT_FLAG = 0x06093EAC  # 이벤트 진행 중 깃발(1B, 실측 12-03: 필드 0 · 멧돼지 이벤트 1)
WLAB_AT = SPDG_AT + SPDG_LEN  # 워프 목록: 라벨 포인터 배열(0 끝)
WTAB_AT = (WLAB_AT + 4 * (N_WARP + 1) + 3) & ~3  # 레코드 {맵, X, Y, 0} u16 × 4
WSTR_LEN = 12  # 지명 칸 — 가장 긴 지명이 한글 5 + 공백 = 11B
WSTR_AT = WTAB_AT + 8 * N_WARP  # 지명 문자열 × WSTR_LEN
WGT_AT = CA.DBG2  # 목록 위젯 사본(원판 위젯 `WIDGET_PICK` 복사, ← 첫 열 정지만 고침) — 워프 목록 전용
WGT_SRC, WGT_COPY = 0x0601BCCC, 0x240  # 원판 위젯 시작 · 풀 리터럴까지 길이(0x0601BF0C 앞)
MV_LEN = 20  # 커서 이동음 스텁(복사본 끝)
WGT_LEN = WGT_COPY + 32 + MV_LEN  # 복사본 뒤에 스크롤·쪽 넘김 반환 스텁 넷(8B × 4)
#   🔴 12-02 마스터 「디버그 메뉴 선택할 때 효과음 · 닫을 땐 취소 효과음」: 목록 위젯 호출을 감싸는 스텁 둘(메인 메뉴용 · 워프 목록용). 위젯이 index(≥0) 를 돌려주면 결정음,
#   음수(취소)면 취소음 — 원판 시스템 메뉴가 쓰는 효과음 함수 `0x06042B64(채널, 번호, 음량)` 를 (0,0,0)=결정 · (0,3,0)=취소 로 부른다(원판 BP 로 실측: 도구 창에서 c → (0,0,0), b → (0,3,0)).
LIT_PICK = 0x06016520  # 메뉴 함수가 위젯을 부르는 풀 리터럴(= WIDGET_PICK)
SE_FN = 0x06042B64
SE_LEN = 72
SE_AT = WGT_AT + WGT_LEN  # 스텁 둘(메인 · 워프) × SE_LEN
#   🔴 12-02 마스터 「아이템 추가 할 수 있으면 해」 — 소지품 배열 `0x002FF660`(u16 개수) + `0x002FF662`부터 [번호 u8, 개수 u8] 쌍. 원판 `Fill Item` 처리기(`0x06019250`)가 쓰는 **추가 함수 `0x06015A90`(r4 = 번호, r5 = 개수)**를
#   그대로 부른다 — 한도·중복 처리를 새로 짜지 않는다. 책·金貨·열쇠·이벤트 물건까지 전부 넣는다(마스터 12-02 — PS1 III 와 같다).
ITEM_ADD = 0x06015A90
ITEM_EXCLUDE = frozenset({0, 138, 143, 149, 150})  # 시험 「道具零號」(번역 없음)·빈 칸(reserve)·끝 표식 — 그 밖은 **전부** 넣는다(마스터 12-02 「디버그 아이템은 전부 넣자」 — PS1 III 디버그도 이름 있는 아이템 전체)


def item_picks():
    """`[(번호, 한글 이름)]` — 소지품 추가 목록. PARAM 아이템 표 순서에서 `ITEM_EXCLUDE` 를 뺀다."""
    import glossary_src as GS
    import param as P

    b = P.load(1)
    off, st, n = P.ITEM
    tbl = GS.table()
    out = []
    for i in range(n):
        if i in ITEM_EXCLUDE:
            continue
        rec = b[off + i * st : off + (i + 1) * st]
        z = rec.find(b"\x00")
        jp = rec[:z].decode("shift_jis")
        out.append((i, tbl.get(jp, jp)))
    return out


ITEMS = item_picks()
N_ITEM = len(ITEMS)
N_ENT = N_ITEM  # 목록 칸 수 — 스크롤이라 「다음 쪽」 칸이 없다
IL_AT = CA.ITEMD  # 소지품 목록 라벨 포인터 배열(0 끝) — 칸 A 끝(`codearea.ITEMD`)
IT_AT = IL_AT + 4 * (N_ENT + 1)  # 번호 표(1B × N_ENT)
IS_AT = (IT_AT + N_ENT + 3) & ~3  # 이름 문자열(NUL 종료, 이어 붙임)
CODE_AT = WSTR_AT + WSTR_LEN * N_WARP  # 처리기 코드(복사 앞에 둔다 — 4 정렬)


def _low():
    #   디버그 라벨은 기본 판 글리프(마스터 12-04 — 아래 그림자가 온전하다). 내린 판을 섞지 않는다
    return {}


def _enc(text):
    low = _low()
    raw = H.encode_kr(text, table={**H.load(), **low})
    assert len(raw) < STR_LEN, (text, len(raw))
    return raw + b"\x00" * (STR_LEN - len(raw))


def _enc_n(text, n):
    low = _low()
    raw = H.encode_kr(text, table={**H.load(), **low})
    assert len(raw) < n, (text, len(raw))
    return raw + b"\x00" * (n - len(raw))


def _sx(v):  # u16 → 부호 확장 u32 (mov.w 가 부호 확장으로 읽는다)
    return (v | 0xFFFF0000) if v & 0x8000 else v


def _toggle_half(org, site, orig, new, slot, son, soff):
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.movl_pc(1, "SITE")
    a.movl_pc(4, "SLOT")
    a.movw_at(2, 1)
    a.movl_pc(3, "ORIG")
    a.cmp_eq(2, 3)
    a.bf("off")
    a.movl_pc(3, "NEW")
    a.movw_to(1, 3)
    a.movl_pc(5, "SON")
    a.bra("done")
    a.nop()
    a.label("off")
    a.movw_to(1, 3)  # r3 = ORIG
    a.movl_pc(5, "SOFF")
    a.label("done")
    a.movl_to(4, 5)
    a.movi(0, 0)
    a.rts()
    a.nop()
    return a.resolve(
        {"SITE": site, "SLOT": slot, "ORIG": _sx(orig), "NEW": _sx(new), "SON": son, "SOFF": soff}
    )[0]


ZONE_CNT, ZONE_TAB, ZONE_MARGIN = 0x0608CE26, 0x06091350, 48  # 출구 구역 표(개수 u16 · 10B 레코드 id·x·y·폭·높이) · 둘레 여유(픽셀 = 3칸)


def _attr_stub(org):
    """속성 읽기 감싸는 스텁 — 원 함수를 부른 뒤 플래그가 켜져 있고 **그 칸이 맵 안(타일 번호 ≠ 0)** 이고 **출구 구역 둘레가 아니면** r0 = 0(막힘 없음).

    타일 표(`0x00220000`, 256×256 워드)의 맵 밖은 번호 0 이다 — 거기선 원 속성을 그대로 돌려줘 **맵 끝에서 멈춘다**(마스터 11-27 점검표). 원 함수는 r4·r5 를 망가뜨리므로 r6·r7 에 복사해 둔다.

    🔴 12-02 「벽통과 켜면 맵 이동이 안 됨」(마스터): **출구는 속성이 아니라 위치 구역**이다 — 필드 루프(`0x0600A452`)가 `0x0600C8B0` 으로 플레이어 위치(`0x06089AA4`·`0x06089A60`)를
    구역 표(`0x06091350`, 10B 레코드 id·x·y·폭·높이 — 픽셀, 개수 `0x0608CE26`)와 대 보고 안이면 이동 이벤트를 시작한다. 속성을 몽땅 0 으로 하면 문 쪽으로 대충 걸을 때 구역(폭 16px)을 1px 만
    비껴도 옆 벽을 뚫고 지나가 버린다(원판은 벽이 몸을 문 구역으로 밀어 넣어 준다). ⇒ **구역 사각형 둘레(+-3칸) 안의 칸은 원 속성**을 돌려줘 원판처럼 문으로 미끄러져 들어가게 하고, 그 밖만 0.
    (`0x20~0x2F` 를 남기는 방식은 벽 모양 색인이라 벽이 안 뚫려 철회, 맵 물체 근처 방식은 출구가 물체가 아니라 철회.)
    """
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.sts_pr()
    a.mov(6, 4)
    a.mov(7, 5)
    a.movl_pc(1, "FN")
    a.jsr(1)
    a.nop()
    #   🔴 12-03 마스터 「자동이동 이벤트 중엔 벽통과 off」 — 이벤트 진행 중이면 원 속성 그대로(이벤트의 이동이 벽에 부딪혀 방향을 바꾸는 방식이라 통과하면 경로가 꼬인다)
    a.movl_pc(1, "GATE")
    a.jsr(1)
    a.nop()
    a.movl_pc(1, "EVT")
    a.movb_at(1, 1)
    a.tst(1, 1)
    a.bf("done")
    a.movl_pc(1, "VAR")
    a.movb_at(1, 1)
    a.tst(1, 1)
    a.bt("done")  # 끔 — 원 속성 그대로
    a._e(0x600C | (6 << 8) | (6 << 4))  # extu.b r6,r6
    a._e(0x600C | (7 << 8) | (7 << 4))  # extu.b r7,r7
    #   ── 칸 중심(픽셀) r4 = x·16+8 · r5 = y·16+8
    a.mov(4, 6)
    a.shll2(4)
    a.shll2(4)
    a.add(4, 8)
    a.mov(5, 7)
    a.shll2(5)
    a.shll2(5)
    a.add(5, 8)
    #   ── 구역 사각형(+-여유) 안인가
    a.movl_pc(1, "ZCNT")
    a.movw_at(1, 1)  # r1 = 구역 수
    a.movl_pc(2, "ZTAB")
    a.label("loop")
    a.tst(1, 1)
    a.bt("far")
    for off0, off1, ref in ((2, 6, 4), (4, 8, 5)):  # x 축(+2, 폭 +6) · y 축(+4, 높이 +8)
        a.mov(3, 2)  # r3 = r2
        a.add(3, off0)
        a.movw_at(3, 3)  # r3 = 시작
        a.mov(6, 2)  # r6 = r2
        a.add(6, off1)
        a.movw_at(6, 6)
        a.addr(6, 3)  # r6 = 시작 + 크기
        a.add(3, -ZONE_MARGIN)
        a.add(6, ZONE_MARGIN)
        a._e(0x3003 | (ref << 8) | (3 << 4))  # cmp/ge r3,ref (ref >= 시작-여유)
        a.bf("next")
        a._e(0x3007 | (6 << 8) | (ref << 4))  # cmp/gt ref,r6 (끝+여유 > ref)
        a.bf("next")
    a.bra("done")  # 두 축 다 안 — 출구 둘레: 원 속성 그대로
    a.nop()
    a.label("next")
    a.add(2, 10)
    a.dt(1)
    a.bf("loop")
    a.label("far")
    #   r6·r7 = 타일 좌표 복원
    a.add(4, -8)
    a.shlr2(4)
    a.shlr2(4)
    a.mov(6, 4)
    a.add(5, -8)
    a.shlr2(5)
    a.shlr2(5)
    a.mov(7, 5)
    a.shll(6)  # x * 2
    a._e(0x4018 | (7 << 8))  # shll8 r7
    a.shll(7)  # y * 512
    a.addr(7, 6)
    a.movl_pc(1, "TMAP")
    a.addr(7, 1)
    a.movw_at(1, 7)  # 타일 번호
    a.tst(1, 1)
    a.bt("done")  # 번호 0 = 맵 밖 — 원 속성 그대로
    a.movi(0, 0)
    a.label("done")
    a.lds_pr()
    a.rts()
    a.nop()
    blob = a.resolve({"FN": ATTR_FN, "GATE": SPDG_AT, "EVT": EVT_FLAG, "VAR": VAR_AT, "TMAP": TILE_MAP, "ZCNT": ZONE_CNT, "ZTAB": ZONE_TAB})[0]
    assert len(blob) <= STUB_LEN, len(blob)
    return blob.ljust(STUB_LEN, b"\x00")


def _speed_gate(org):
    """속성 읽기 스텁이 부르는 부분 함수 — **이벤트 진행 중엔 고속이동을 잠시 끈다**(마스터 12-03 「자동이동 이벤트 중 고속 off, 끝나면 이전 상태로」).

    속도 상수(`SPD_X`·`SPD_Y`, 배정도 윗 워드)가 켬 값이면 이벤트 깃발이 서 있는 동안 원 값으로 되돌리고 **복귀 표지**(`VAR_AT+1`)를 세운다; 이벤트가 끝나 깃발이 내려가고
    표지가 서 있으면 켬 값으로 되돌린다. 켬/끔 값 자체가 디버그 창의 상태이니 창 표시·저장은 그대로다. 켬 값 = 원 값 + `0x00100000`(X·Y 둘 다). r0(속성 결과)·r4~r7 은 보존한다(r1~r3 만 쓴다). 이동할 때마다 속성을 읽으니 첫 이동 프레임부터 걸린다."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.push(4)
    a.movl_pc(1, "EVT")
    a.movb_at(1, 1)  # r1 = 이벤트 깃발
    a.movl_pc(2, "SPX")
    a.movl_at(3, 2)  # r3 = X 윗 워드
    a.tst(1, 1)
    a.bt("idle")
    a.movl_pc(4, "NX")
    a.cmp_eq(3, 4)
    a.bf("out")  # 이미 원 값(끔이거나 이미 껐다)
    a.movl_pc(4, "D")
    a.sub(3, 4)
    a.movl_to(2, 3)  # X -= D
    a.add(2, 8)
    a.movl_at(3, 2)
    a.sub(3, 4)
    a.movl_to(2, 3)  # Y -= D
    a.movl_pc(2, "SAV")
    a.movi(3, 1)
    a._e(0x2000 | (2 << 8) | (3 << 4))  # mov.b r3,@r2 — 복귀 표지 세움
    a.bra("out")
    a.nop()
    a.label("idle")
    a.movl_pc(2, "SAV")
    a.movb_at(1, 2)
    a.tst(1, 1)
    a.bt("out")
    a.movi(3, 0)
    a._e(0x2000 | (2 << 8) | (3 << 4))  # 표지 내림
    a.movl_pc(2, "SPX")
    a.movl_at(3, 2)
    a.movl_pc(4, "D")
    a.addr(3, 4)
    a.movl_to(2, 3)  # X += D
    a.add(2, 8)
    a.movl_at(3, 2)
    a.addr(3, 4)
    a.movl_to(2, 3)  # Y += D
    a.label("out")
    a.pop(4)
    a.rts()
    a.nop()
    blob = a.resolve({"EVT": EVT_FLAG, "SPX": SPD_X, "NX": SPD_X_NEW, "D": SPD_X_NEW - SPD_X_ORIG, "SAV": VAR_AT + 1})[0]
    assert len(blob) <= GATE_LEN, len(blob)
    return blob.ljust(GATE_LEN, b"\x00")


GATE_LEN = 104  # `_speed_gate` 부분 함수가 차지하는 칸(래퍼는 그 뒤)
TICK_AT = SPDG_AT + GATE_LEN


def _tick_wrap(org, nxt):
    """필드 틱 래퍼 — 이벤트가 끝난 뒤 첫 프레임에 고속이동을 복귀시킨다(필드 상태기계가 다시 도는 때; 이동 없이 서 있어도 닿는다). 부분 함수를 부르고 `nxt` 로 꼬리 호출."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.sts_pr()
    a.movl_pc(1, "GATE")
    a.jsr(1)
    a.nop()
    a.lds_pr()
    a.movl_pc(0, "NXT")
    a.jmp(0)
    a.nop()
    blob = a.resolve({"GATE": SPDG_AT, "NXT": nxt})[0]
    assert len(blob) <= SPDG_LEN - GATE_LEN, len(blob)
    return blob.ljust(SPDG_LEN - GATE_LEN, b"\x00")


def _tick_next():
    """틱 훅이 이어 부를 곳 — 제품은 음성 틱 스텁, 확인용 롬(`ED_VOICECHECK`)은 원 함수."""
    import os

    import voicecheck as VCK

    return VCK.ZONE_FN if os.environ.get("ED_VOICECHECK") or not VOICE_ON else VCK.tick_addr(CA.VOICE)


def hook_tick(data):
    """필드 구역 검사 호출 리터럴(`voicecheck.ZONE_LIT`)을 `_tick_wrap` 으로 — 음성 훅(`patch_gated`) 뒤에 부른다."""
    import voicecheck as VCK

    out = bytearray(data)
    o = VCK.ZONE_LIT - BASE
    assert struct.unpack(">I", out[o : o + 4])[0] == _tick_next(), "구역 검사 리터럴이 예상과 다르다"
    out[o : o + 4] = struct.pack(">I", TICK_AT)
    return bytes(out)


def _se_pick(org, target, stay=False):
    """위젯(`target`)을 부르고 돌아온 값으로 효과음 — index ≥ 0 이면 결정음, 음수면 취소음. 반환값(r0)은 그대로 돌려준다."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.sts_pr()
    a.push(8)
    a.mov(8, 4)
    a.label("again")
    a.mov(4, 8)
    a.movl_pc(1, "TGT")
    a.jsr(1)
    a.nop()
    a.cmp_pz(0)
    a.bt("ok")
    a.movi(1, -1)
    a.cmp_eq(0, 1)  # −1(취소)만 취소음 — −2~−5(끝 줄·쪽 넘김)는 소리 없이 돌려주거나(stay 아님) 제자리(stay)
    a.bt("cancel")
    if stay:
        a.bra("again")
        a.nop()
    else:
        a.pop(8)
        a.lds_pr()
        a.rts()
        a.nop()
    a.label("cancel")
    a.movi(5, 3)
    a.bra("go")
    a.nop()
    a.label("ok")
    a.movi(5, 0)
    a.label("go")
    a.mov(8, 0)
    a.movi(4, 0)
    a.movi(6, 0)
    a.movl_pc(1, "SE")
    a.jsr(1)
    a.nop()
    a.mov(0, 8)
    a.pop(8)
    a.lds_pr()
    a.rts()
    a.nop()
    blob = a.resolve({"TGT": target, "SE": SE_FN})[0]
    assert len(blob) <= SE_LEN, len(blob)
    return blob.ljust(SE_LEN, b"\x00")


def _toggle_flag(org, slot, son, soff):
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.movl_pc(1, "VAR")
    a.movl_pc(4, "SLOT")
    a.movb_at(2, 1)
    a.tst(2, 2)
    a.bt("on")
    a.movi(2, 0)  # 켜져 있었다 → 끈다
    a._e(0x2120)  # mov.b r2,@r1   0010 nnnn mmmm 0000
    a.movl_pc(5, "SOFF")
    a.bra("done")
    a.nop()
    a.label("on")
    a.movi(2, 1)
    a._e(0x2120)
    a.movl_pc(5, "SON")
    a.label("done")
    a.movl_to(4, 5)
    a.movi(0, 0)
    a.rts()
    a.nop()
    return a.resolve({"VAR": VAR_AT, "SLOT": slot, "SON": son, "SOFF": soff})[0]


def _toggle_speed(org, slot, son, soff):
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.movl_pc(1, "SPX")
    a.movl_pc(6, "SPY")
    a.movl_pc(4, "SLOT")
    a.movl_at(2, 1)
    a.movl_pc(3, "OX")
    a.cmp_eq(2, 3)
    a.bf("off")
    a.movl_pc(3, "NX")
    a.movl_to(1, 3)
    a.movl_pc(3, "NY")
    a.movl_to(6, 3)
    a.movl_pc(5, "SON")
    a.bra("done")
    a.nop()
    a.label("off")
    a.movl_to(1, 3)  # r3 = OX
    a.movl_pc(3, "OY")
    a.movl_to(6, 3)
    a.movl_pc(5, "SOFF")
    a.label("done")
    a.movl_to(4, 5)
    a.movi(0, 0)
    a.rts()
    a.nop()
    pool = {"SPX": SPD_X, "SPY": SPD_Y, "SLOT": slot, "OX": SPD_X_ORIG, "NX": SPD_X_NEW, "NY": SPD_Y_NEW,
            "SON": son, "SOFF": soff, "OY": SPD_Y_ORIG}  # fmt: skip
    return a.resolve(pool)[0]


def _interleave(new, orig):
    """새 줄·원판 줄을 차례로 이은 목록을 배열 자리(`_slot`)에 놓는다 — 화면에서 왼쪽 열을 위에서 아래로, 이어서 오른쪽 열."""
    seq = list(new) + list(orig)
    out = [None] * len(seq)
    for k, x in enumerate(seq):
        out[_slot(k, len(seq))] = x
    return out


def _exec_exp(org):
    """경험치 증가 — 파티 멤버마다 경험치를 **현재 경험치보다 큰 첫 레벨 문턱까지** 올린다(누를 때마다 한 문턱씩 쌓인다 — 마스터 12-02 「누적 방식」).
    표(`EXP_TABS`)는 **누계**다(실측: 레벨 1→50 · 2→134 · 3→249 … 28→53635, 증분이 아니라 총량) — 그래서 「현재 레벨 필요값을 더하기」가 아니라 **다음 문턱 값으로 대입**한다.
    레벨 상한(>28)·표 끝(28 넘김)이면 그대로. 레벨업은 원래 시점(전투 종료 함수)에 일어난다. 메뉴 함수의 r8~r14 는 push/pop 으로 보존한다. 0 을 돌려 메뉴에 남는다."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.push(8)
    a.push(9)
    a.movl_pc(1, "CNT")
    a.movw_at(7, 1)  # r7 = 파티 수
    a.tst(7, 7)
    a.bt("end")
    a.movl_pc(2, "IDP")  # r2 = 멤버 번호 배열
    a.movl_pc(3, "MEM")  # r3 = 멤버 구조
    a.label("loop")
    a.movb_at(4, 2)
    a.add(4, 255)  # r4 = 번호 - 1
    a.movl_pc(5, "NOGO")
    a.addr(5, 4)
    a.movb_at(5, 5)
    a.tst(5, 5)
    a.bf("skip")  # 건너뜀 바이트가 있으면 이 멤버는 넘긴다
    a.mov(6, 3)
    a.add(6, 32)
    a.movw_at(0, 6)  # r0 = 레벨(u16, +32)
    a.movi(6, 28)
    a._e(0x3006 | (0 << 8) | (6 << 4))  # cmp/hi r6,r0
    a.bt("skip")  # 레벨 > 28
    a.mov(8, 0)  # r8 = k (문턱 색인, 레벨부터)
    a.movl_pc(5, "TABS")
    a.shll2(4)
    a.addr(5, 4)
    a.movl_at(5, 5)  # r5 = 이 멤버의 표
    a.movl_d(9, 3, 20)  # r9 = 경험치(+20)
    a.label("inner")
    a._e(0x3007 | (8 << 8) | (6 << 4))  # cmp/gt r6,r8 (r6 = 28) — k > 28 이면 끝
    a.bt("skip")
    a.mov(0, 8)
    a.shll2(0)
    a.shll2(0)  # r0 = k × 16
    a.mov(1, 0)
    a.addr(1, 1)  # r1 = k × 32
    a.addr(0, 1)  # r0 = k × 48
    a._e(0x000E | (1 << 8) | (5 << 4))  # mov.l @(r0,r5),r1 = 문턱
    a._e(0x3006 | (1 << 8) | (9 << 4))  # cmp/hi r9,r1  (문턱 > 경험치)
    a.bt("found")
    a.add(8, 1)
    a.bra("inner")
    a.nop()
    a.label("found")
    a.movl_to_d(3, 1, 20)  # 경험치 = 문턱
    a.label("skip")
    a.add(2, 1)
    a.add(3, PARTY_STRIDE)
    a.dt(7)
    a.bf("loop")
    a.label("end")
    a.pop(9)
    a.pop(8)
    a.movi(0, 0)
    a.rts()
    a.nop()
    return a.resolve(
        {"CNT": PARTY_N, "IDP": PARTY_ID, "MEM": PARTY_BASE, "NOGO": EXP_NOGO, "TABS": EXP_TABS}
    )[0]


def _exec_pia(org):
    """소지금 1만 증가 — Pia(u32) += 10000, 상한 99999(원판 디버그 `Pia` 와 같은 상한). 더하기 전후 두 번 자른다(u32 넘침 방지). 0 을 돌려 메뉴에 남는다."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.movl_pc(1, "PIA")
    a.movl_at(2, 1)
    a.movl_pc(4, "MAX")
    a._e(0x3006 | (2 << 8) | (4 << 4))  # cmp/hi r4,r2  (r2 > 상한) — 더하기 전에도 자른다(u32 를 넘쳐 0 근처로 돌아가는 것 방지, 타 기종 11-28 결함)
    a.bf("pre")
    a.mov(2, 4)
    a.label("pre")
    a.movl_pc(3, "STEP")
    a.addr(2, 3)
    a._e(0x3006 | (2 << 8) | (4 << 4))  # cmp/hi r4,r2
    a.bf("ok")
    a.mov(2, 4)
    a.label("ok")
    a.movl_to(1, 2)
    a.movi(0, 0)
    a.rts()
    a.nop()
    return a.resolve({"PIA": PIA_ADDR, "STEP": PIA_STEP, "MAX": PIA_MAX})[0]


def colmajor(seq, page=22):
    """2열 목록 위젯은 칸을 가로로 채운다(칸 2r+c = r 줄 c 열) — 세로로 읽히게 쪽(page 칸)마다 앞 절반을 왼쪽 열, 뒤 절반을 오른쪽 열에 둔다."""
    out = []
    for i in range(0, len(seq), page):
        chunk = list(seq[i : i + page])
        rows = (len(chunk) + 1) // 2
        out += [chunk[c * rows + r] for r in range(rows) for c in (0, 1) if c * rows + r < len(chunk)]
    return out


def _tw(text):
    return sum(6 if ord(c) < 0x80 else 12 for c in text)


SCREEN_W, SCREEN_H = 320, 240
MAIN_PITCH = 124


def _geo(left, right, rows, title=None, cols=2, pitch=None):
    """목록 배치 — 열 간격은 왼쪽 열 최장 글자 + 커서(16) + 여유(14 이상)여서 오른쪽 열 커서가 왼쪽 글자에 닿지 않는다.
    덩어리(제목 줄 포함) 폭·높이로 화면 정가운데 좌표를 구한다. 글자판 폭 `w` 는 8 의 배수."""
    lw, rw = max(map(_tw, left)), max(map(_tw, right)) if right else 0
    if pitch is None:
        pitch = (16 + lw + 14 + 1) & ~1
    assert cols == 1 or 16 + lw + 12 <= pitch, (lw, pitch)
    W = pitch * (cols - 1) + 16 + (rw if cols > 1 else lw)
    yoff = 16 if title else 0
    H = yoff + rows * 16 - 4
    w, h = (W + 7) & ~7, yoff + rows * 16
    assert w // 2 * h <= 0x8000 and h <= 255, (w, h)
    g = {"pitch": pitch, "W": W, "w": max(w, 256), "h": max(h, 192), "x": (SCREEN_W - W) // 2, "y": (SCREEN_H - H) // 2}
    if title:
        g["tx"] = ((W - _tw(title)) // 2) & ~1
    return g


#   본창·원판 하위 화면 배치 — 원판 코드의 즉치값만 바꾼다(`imms`). 폭은 화면에 나오는 가장 긴 줄로 잰다

#   음성 이벤트 목록에서 보류로 빼는 장면(`hold_for_master.json`)
VOICE_SKIP = {"V04"} if hold.held("voice_v04") else set()
DROPS = {DROP_TOP, DROP_SEL, DROP_END, DROP_DBG, DROP_GRP, DROP_FLAG, DROP_TITLE, DROP_FX, DROP_SL, DROP_BJ}
#   남는 원판 줄(배열 차례) — 앞쪽은 오른쪽 열(새 줄의 짝), 그 뒤는 왼쪽·오른쪽 번갈아
MAIN_ORIG = [
    n
    for i, n in enumerate(
        ["파티 구성", "책 읽기", "플래그 설정", "룰렛", None, "블랙잭", "MUSIC TEST", None, "타이틀", "이펙트", None, "엔딩(GRP)", "세이브 로드", "무비", None]
    )
    if i not in DROPS
]
#   메뉴 위젯은 두 열을 줄 단위로 채운다(배열 2r = r 줄 왼쪽 · 2r+1 = 오른쪽). 새 줄(켜고 끄는 셋 → 실행형) 다음에 원판 줄을 이어, 앞 절반을 왼쪽 열 · 나머지를 오른쪽 열에 둔다
_NL = N_NEW + N_EXEC
_MAIN_SEQ = [x for pair in LABELS for x in pair][0::2] + list(EXEC_LABELS) + MAIN_ORIG
MAIN_ROWS = (len(_MAIN_SEQ) + 1) // 2


def _slot(k, total):
    rows = (total + 1) // 2
    return 2 * k if k < rows else 2 * (k - rows) + 1


POS = tuple(_slot(k, len(_MAIN_SEQ)) for k in range(N_NEW))
ALL_POS = tuple(_slot(k, len(_MAIN_SEQ)) for k in range(_NL))
MAIN_LEFT = [x for pair in LABELS for x in pair] + _MAIN_SEQ[N_NEW:MAIN_ROWS]
MAIN_RIGHT = _MAIN_SEQ[MAIN_ROWS:]
#   본창 좌표를 물려받는 원판 하위 화면(자체 좌표 설정이 없다) — 처리기 → 그 화면의 (x, y). 화면 잉크 상자를 재서 정한다
SCREEN_XY = {0x06016564: (77, 73)}  # 파티 구성(4인 기준)
#   원판 디버그 화면의 글자 찍기(문자열 `0x06016334` · 글자 `0x060163C0`)를 부르는 풀 리터럴 — 감싸개로 돌린다. 처리기 → (dx, dy)
PRINT_FN = 0x06016334
PRINT_LITS = (0x06017110, 0x0601890C)  # MUSIC TEST · 무비
#   🔴 디버그 화면이 떠 있는 동안에도 필드 스프라이트(가구·NPC·주인공)를 그린다(마스터 12-04 「사라지는 물체 유지」). 원판 디버그의 프레임 루프(목록 위젯의 `0x0601BAC8` ·
#   책 목록 · MUSIC TEST · 무비 뷰어)는 자기 글자판만 내보내고 프레임을 닫아 필드 스프라이트가 빠졌다(배경만 남고, 방에 따라 조각 하나가 자홍으로 남았다).
#   그 루프들이 매 프레임 부르는 효과음 갱신(`0x060428CC`)의 풀 리터럴을 감싸개로 돌려, 필드 프레임 함수(`0x06006060`)가 쓰는 그리기 넷 — 맵 물체 `0x0600BA80` ·
#   인물 `0x0600B4FC` · 집 문 `0x0600BFD8` · 주인공 `0x0600AB94`(필드 함수가 부르는 차례) — 을 같이 부른다(실화면: 메뉴 전 화면과 픽셀 동일 · 움직임 없음).
FRAME_LITS = (0x0601BB08, 0x06016A2C, 0x06017514, 0x06018964)  # 목록 위젯 프레임 · 책 목록 · MUSIC TEST · 무비
FRAME_SE, FIELD_DRAW = 0x060428CC, (0x0600BA80, 0x0600B4FC, 0x0600BFD8, 0x0600AB94)
SCREEN_PXY = {
    0x06016F50: (52, -4),  # MUSIC TEST
    0x0601877C: (71, 76),  # 무비
}


def _field_draw(org):
    """프레임마다: 효과음 갱신(원래 호출) + 필드 스프라이트 그리기 넷."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.sts_pr()
    fns = (FRAME_SE, *FIELD_DRAW)
    for i in range(len(fns)):
        a.movl_pc(1, f"F{i}")
        a.jsr(1)
        a.nop()
    a.lds_pr()
    a.rts()
    a.nop()
    return a.resolve({f"F{i}": v for i, v in enumerate(fns)})[0]


def _g_main():
    return _geo(MAIN_LEFT, MAIN_RIGHT, MAIN_ROWS, pitch=MAIN_PITCH)


def imms():
    """원판 메뉴 코드의 16비트 명령 교체 `[(주소, 원래, 새)]` — 본창 열 간격·화면 자리 · 고른 뒤 글자판 지우기 생략 · 책 목록 자리."""
    gm = _g_main()
    gb = _geo(["책００"], ["책００"], 10, "<<책 읽기>>", cols=4, pitch=64)
    return [
        (0x06016450, 0xE170, 0xE100 | gm["pitch"]),
        (0x06016478, 0xE520, 0xE500 | gm["y"]),
        (0x0601647C, 0xE410, 0xE400 | gm["x"]),
        (0x060164B8, 0x8DE2, 0x8DE5),  # bt/s 6016480(지우고 다시) → 6016486(지우지 않고 다시 그림 — 깜빡임 없음)
        (0x06016720, 0xE540, 0xE500 | gb["y"]),
        (0x06016724, 0xE410, 0xE400 | gb["x"]),
    ]


BOOK_PICK_LIT = 0x06016790  # 책 목록 처리기가 위젯을 부르는 풀 리터럴


def _cols(names, page=22):
    """세로 읽기 차례로 놓인 2열 목록의 (왼쪽 열 이름들, 오른쪽 열 이름들)."""
    o = colmajor(names, page)
    left, right = [], []
    for i in range(0, len(o), page):
        left += o[i : i + page][0::2]
        right += o[i : i + page][1::2]
    return left, right


def _place_names():
    """워프 목록 지명 — 정본 `script/MAP###.json` 0번(맵 이름)."""
    import json

    import common as C

    out = []
    for m, _x, _y in WARP_PLACES:
        with open(os.path.join(C.GAME_DIR, "script", f"MAP{m:03d}.json"), encoding="utf-8") as f:
            out.append(json.load(f)["0"])
    return out


def _stop_widget(b0, org, ywrap):
    """원판 목록 위젯(`0x0601BCCC`, 열 수 `+8` · 총수 `+16` · 열 `+20` · 줄 `+22`)을 `org` 에 복사하고 ← 가 첫 열에서 **멈추게** 고친다
    (마스터 11-30 「디버그 목록은 루프 없음 — 맨 위 ↑ · 맨 끝 ↓ · 첫 쪽 ← · 마지막 쪽 → 에서 멈춤」). 원판 위젯은 ↑↓ 는 이미 끝에서 멈추지만
    **← 는 첫 열에서, → 는 끝 열에서 반대쪽 열로 돈다**(실화면 확인 — 마지막 줄에서만 우연히 멈춘다) — 그 두 곳을 「제자리」로 바꾼다. 상대 분기·풀 리터럴은 같은 4 정렬로 옮겨 그대로 맞는다. 원판 위젯 자체는 안 건드린다."""
    w = bytearray(b0[WGT_SRC - BASE : WGT_SRC - BASE + WGT_COPY])

    def at(a):
        return a - WGT_SRC

    def rd(a):
        return int.from_bytes(w[at(a) : at(a) + 2], "big")

    def wr(a, v):
        w[at(a) : at(a) + 2] = v.to_bytes(2, "big")

    assert org % 4 == 0 and WGT_SRC % 4 == 0
    #   ← 첫 열이면 원판은 `mov r9,r1; add #8,r1 ...`(다른 열로 감김) → `bra BD78`(제자리) · 지연 슬롯 `mov r9,r1`(BD78 이 r1 = 구조체를 기대한다)
    assert (rd(0x601BDFE), rd(0x601BE00)) == (0x6193, 0x7108)
    #   🔴 12-03 마스터 「좌우로 페이징」 — 첫 열의 ← 는 −4 를, 끝 열 밖의 → 는 −5 를 돌려주고 끝낸다(부르는 쪽이 쪽을 넘긴다). 워프 목록은 이 값을 무시하고 위젯을 다시 부른다.
    S_L, S_R = 0x601BF1C, 0x601BF24
    wr(0x601BDFE, 0xA000 | (((S_L - 0x601BE02) // 2) & 0xFFF))
    wr(0x601BE00, 0x6193)
    #   → 끝 열 밖이면 원판은 열 0 으로 감긴다(BE5C `mov #0,r1`, BE60 `mov.w r1,@r12`) → 방금 올린 열을 도로 하나 내려 끝 열에 둔다(`add #-1,r2`, `mov.w r2,@r12`; r2 = 올린 열)
    assert (rd(0x601BE5C), rd(0x601BE60)) == (0xE100, 0x2C11)
    wr(0x601BE5C, 0x72FF)
    wr(0x601BE60, 0x2C21)
    assert rd(0x601BE5E) == (0xA000 | (((0x601BD76 - 0x601BE62) // 2) & 0xFFF))  # bra BD76
    wr(0x601BE5E, 0xA000 | (((S_R - 0x601BE62) // 2) & 0xFFF))
    #   🔴 스크롤(마스터 12-03 「이전/다음 쪽 없이 커서 이동으로 스크롤」): ↑ 가 맨 윗줄이라 움직일 수 없을 때(BE7A `bra BD78`)·↓ 가 맨 아랫줄이라 움직일 수 없을 때(BEB0 `bra BD78`)
    #   「제자리」 대신 **−3 / −2 를 돌려주고 위젯을 끝낸다** — 부르는 쪽(`_item_pick`)이 창을 한 줄 밀어 다시 부른다. 스텁은 복사본 끝(원 주소 기준 `0x601BF0C`)에 이어 붙인다.
    assert (rd(0x601BE7A), rd(0x601BEB0)) == (0xA000 | (((0x601BD78 - 0x601BE7E) // 2) & 0xFFF), 0xA000 | (((0x601BD78 - 0x601BEB4) // 2) & 0xFFF))
    EPI, S_UP, S_DN = 0x601BEDC, 0x601BF0C, 0x601BF14
    #   → 가 창의 마지막 칸(색인 + 1 ≥ 총수)이면 원판은 열 검사 전에 「제자리」(BE42 `bt/s BD78`)로 끝낸다 — 가득 찬 쪽의 맨 아래 오른쪽 칸에서 쪽이 안 넘어간 까닭. 쪽 넘김 스텁으로 보낸다
    assert rd(0x601BE42) == 0x8D00 | (((0x601BD78 - 0x601BE46) // 2) & 0xFF)
    wr(0x601BE42, 0x8D00 | (((S_R - 0x601BE46) // 2) & 0xFF))
    #   🔴 12-03(2): 끝 줄 스크롤은 **켜지 않는다**(마스터 「커서 움직일 때 깜빡」 — 줄 스크롤은 끝에서 누를 때마다 목록을 다시 그린다). ↑↓ 는 원판대로 끝에서 멈추고 ←→ 가 쪽을 넘긴다(쪽 넘김만 다시 그린다). 스텁(−2·−3)은 자리만 남긴다.
    stubs = b""
    for st, v in ((S_UP, -3), (S_DN, -2), (S_L, -4), (S_R, -5)):
        stubs += (0xE000 | (v & 0xFF)).to_bytes(2, "big")  # mov #v,r0
        stubs += (0xA000 | (((EPI - (st + 6)) // 2) & 0xFFF)).to_bytes(2, "big")  # bra 에필로그
        stubs += (0x0009).to_bytes(2, "big")  # nop(지연 슬롯)
        stubs += (0x0009).to_bytes(2, "big")  # 정렬 채움
    #   커서 이동음 — 움직인 갈래 넷(← BE20 · → BE58 · ↑ BE82 · ↓ BEB8)을 스텁으로 돌려 효과음(0,12,0)을 내고 BD76(커서 다시 그림)으로 간다
    S_MV = 0x601BF2C
    for site in (0x601BE20, 0x601BE82, 0x601BEB8):
        assert rd(site) == 0xA000 | (((0x601BD76 - (site + 4)) // 2) & 0xFFF), hex(site)
        wr(site, 0xA000 | (((S_MV - (site + 4)) // 2) & 0xFFF))
    assert rd(0x601BE58) == 0x8F00 | (((0x601BD78 - 0x601BE5C) // 2) & 0xFF)
    wr(0x601BE58, 0x8F00 | (((S_MV - 0x601BE5C) // 2) & 0xFF))
    mv = b"".join(
        x.to_bytes(2, "big")
        for x in (
            0xD003,  # mov.l @(12,pc),r0 — 효과음 함수
            0xE400,  # mov #0,r4
            0xE50B,  # mov #11,r5 — 본편 목록(설정·도구·세이브) 커서 이동과 같은 번호(호출 인자 실측)
            0x400B,  # jsr @r0
            0xE600,  # mov #0,r6
            0xA000 | (((0x601BD76 - (S_MV + 14)) // 2) & 0xFFF),  # bra BD76
            0x0009,
            0x0009,
        )
    ) + SE_FN.to_bytes(4, "big")
    assert len(mv) == MV_LEN
    #   글자 그리기 도우미(`0x0601BF0C`)를 y 올림 감싸개로 — 제목 줄 자리
    assert w[at(0x601BEF4) : at(0x601BEF4) + 4] == (0x0601BF0C).to_bytes(4, "big")
    w[at(0x601BEF4) : at(0x601BEF4) + 4] = ywrap.to_bytes(4, "big")
    return bytes(w) + stubs + mv


def _ywrap(org, yv):
    """글자 그리기 도우미 감싸개 — 변수 `yv`(u16) 만큼 y 를 내려 원판 도우미(`0x0601BF0C`)로 넘긴다(스택 인자는 그대로)."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.movl_pc(1, "YV")
    a.movw_at(1, 1)
    a.addr(7, 1)
    a.movl_pc(1, "F")
    a.jmp(1)
    a.nop()
    return a.resolve({"YV": yv, "F": 0x0601BF0C})[0]


def _titled(org, inner, yv, title, tx, yoff=16, raw=False):
    """제목 줄을 그리고(`title` 문자열을 x=`tx`, y=0 에) 목록 위젯(`inner`)을 부른다 — 항목은 `yoff` 만큼 아래에 그려진다.
    `raw` 가 아니면 −2~−5(끝 줄·쪽 넘김 반환)는 제자리(다시 부름)."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.sts_pr()
    a.push(8)
    a.mov(8, 4)
    a.label("again")
    a.movi(1, 0)
    a.push(1)
    a.movi(1, 15)
    a.push(1)
    a.mov(4, 8)
    a.movl_pc(5, "TITLE")
    a.movi(6, tx)
    a.movi(7, 0)
    a.movl_pc(1, "F")
    a.jsr(1)
    a.nop()
    a.add(15, 8)
    a.movl_pc(2, "YV")
    a.movi(1, yoff)
    a.movw_to(2, 1)
    a.mov(4, 8)
    a.movl_pc(1, "IN")
    a.jsr(1)
    a.nop()
    a.movl_pc(2, "YV")
    a.movi(1, 0)
    a.movw_to(2, 1)
    if not raw:
        a.cmp_pz(0)
        a.bt("out")
        a.movi(1, -1)
        a.cmp_eq(0, 1)
        a.bf("again")
    a.label("out")
    a.pop(8)
    a.lds_pr()
    a.rts()
    a.nop()
    return a.resolve({"TITLE": title, "F": 0x0601BF0C, "IN": inner, "YV": yv})[0]


def _pwrap(org, pv, fn):
    """원판 디버그 글자 찍기(`fn(문자열|글자, x, y)`) 감싸개 — 변수 `pv`(s16 dx, s16 dy)만큼 옮겨 찍는다(화면별 가운데 배치)."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.movl_pc(1, "PV")
    a.movw_inc(2, 1)
    a.addr(5, 2)
    a.movw_at(2, 1)
    a.addr(6, 2)
    a.movl_pc(1, "F")
    a.jmp(1)
    a.nop()
    return a.resolve({"PV": pv, "F": fn})[0]


def _thunk_common(org, main_xy, pv):
    """본창 처리기 감싸개 공통부 — r0 = 처리기, r1 = (x << 16 | y) 를 받아: 화면 자리(스프라이트 좌표)를 그 화면 것으로 옮기고 처리기를 부른 뒤
    글자판을 지우고 본창 자리로 되돌린다(본창은 고른 뒤 글자판을 지우지 않고 다시 그린다)."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.sts_pr()
    a.push(8)
    a.mov(8, 0)
    a.movl_pc(3, "PV")
    a.movl_to(3, 2)  # 글자 찍기 옮김 (dx << 16 | dy)
    a.mov(5, 1)
    a._e(0x655F)  # exts.w r5,r5
    a.mov(4, 1)
    a._e(0x4429)  # shlr16 r4
    a.movl_pc(1, "CLR")
    a.jsr(1)
    a.nop()
    a.jsr(8)
    a.nop()
    a.mov(8, 0)
    a.movl_pc(3, "PV")
    a.movi(1, 0)
    a.movl_to(3, 1)
    a.movl_pc(4, "ST")
    a.movl_pc(1, "WIPE")
    a.jsr(1)
    a.nop()
    a.movi(4, main_xy[0])
    a.movi(5, main_xy[1])
    a.movl_pc(1, "CLR")
    a.jsr(1)
    a.nop()
    a.mov(0, 8)
    a.pop(8)
    a.lds_pr()
    a.rts()
    a.nop()
    return a.resolve({"CLR": WIDGET_CLR, "ST": MENU_STRUCT, "WIPE": 0x0601BF4C, "PV": pv})[0]


def _thunk(org, common, handler, xy, pxy):
    import subtitle_stub as SS

    a = SS.Asm(org)
    a.movl_pc(0, "H")
    a.movl_pc(1, "XY")
    a.movl_pc(2, "PXY")
    a.movl_pc(3, "C")
    a.jmp(3)
    a.nop()
    pk = lambda t: ((t[0] & 0xFFFF) << 16) | (t[1] & 0xFFFF)
    return a.resolve({"H": handler, "XY": pk(xy), "PXY": pk(pxy), "C": common})[0]


def _warp_req(a):
    """워프 요청 구조(`WARP_REQ`)를 채운다 — r5 = 맵 · r6 = X 타일 · r7 = Y 타일. 라벨 REQ·MASK·FADE·V6300 을 쓴다."""
    a.movl_pc(1, "REQ")
    a.movi(4, 0)
    a.mov(3, 1)
    a.add(3, 4)
    a._e(0x2000 | (3 << 8) | (5 << 4))  # mov.b r5,@r3   요청 + 4 = 맵
    a.shll2(6)
    a.shll2(6)
    a.movw_to(1, 6)  # 요청 + 0 = X × 16
    a.shll2(7)
    a.shll2(7)
    a.mov(3, 1)
    a.add(3, 2)
    a.movw_to(3, 7)  # 요청 + 2 = Y × 16
    a.mov(3, 1)
    a.add(3, 12)
    a._e(0x2000 | (3 << 8) | (4 << 4))  # +12 = 0
    a.add(3, 1)
    a._e(0x2000 | (3 << 8) | (4 << 4))  # +13 = 0
    a.add(3, 1)
    a._e(0x2000 | (3 << 8) | (4 << 4))  # +14 = 0
    a.add(3, 1)
    a._e(0x2000 | (3 << 8) | (4 << 4))  # +15 = 0
    a.movi(5, -1)
    a.mov(3, 1)
    a.add(3, 11)
    a._e(0x2000 | (3 << 8) | (5 << 4))  # +11 = 0xFF
    a.movi(5, 1)
    a.mov(3, 1)
    a.add(3, 6)
    a._e(0x2000 | (3 << 8) | (5 << 4))  # +6 = 1 (워프 요청)
    a.add(3, 10)
    a._e(0x2000 | (3 << 8) | (5 << 4))  # +16 = 1
    a.movl_pc(3, "MASK")
    a.movw_to(3, 4)  # 가림 값 0
    a.movl_pc(3, "FADE")
    a.movl_pc(5, "V6300")
    a.movw_to(3, 5)  # 페이드 값 0x6300(가림 0 일 때 원판이 쓰는 값)


def _warp_pick(org, pick, geo, wlab=None, wtab=None, pend=None, party=False):
    """워프 목록 — 원판 `debug` 하위 메뉴 함수(`0x06018ad8`)와 같은 틀로 목록 위젯을 돌려 지명을 고르면, 원판 `맵 설정` 처리기가 쓰는
    워프 요청 구조(`WARP_REQ`)를 채우고 1 을 돌려준다(메뉴가 닫히며 워프). 취소는 0. 호출 전후 메뉴 구조 28B 는 보존한다.
    r8·r9·r10·r14 는 저장·복원한다."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    regs = (8, 9, 10, 11, 12, 13, 14) if party else (8, 9, 10, 14)
    for r in regs:
        a.push(r)
    a.sts_pr()
    a.add(15, -28)
    a.mov(14, 15)
    a.movl_pc(8, "ST")
    a.mov(2, 8)
    a.mov(3, 14)
    a.movi(4, 7)
    a.label("save")
    a.movl_inc(1, 2)
    a.movl_to(3, 1)
    a.add(3, 4)
    a.dt(4)
    a.bf("save")
    a.movi(1, geo["pitch"] // 2)  # 열 간격(+12) — 왼쪽 열 글자가 오른쪽 열 커서 자리에 닿지 않게
    a.shll(1)
    a.mov(2, 8)
    a.add(2, 12)
    a.movw_to(2, 1)
    a.movi(1, 0)  # 커서 칸 0 으로(위쪽 메뉴의 커서 칸이 남아 있다)
    a.mov(2, 8)
    a.add(2, 20)
    a.movw_to(2, 1)
    a.add(2, 2)
    a.movw_to(2, 1)
    a.label("loop")
    a.movl_pc(1, "WLAB")
    a.movl_to(8, 1)
    a.movl_pc(5, "W256")
    a.movl_pc(6, "W192")
    a.mov(4, 8)
    a.movl_pc(1, "DRAW")
    a.jsr(1)
    a.nop()
    a.movi(4, geo["x"])
    a.movi(5, geo["y"])
    a.movl_pc(1, "CLR")
    a.jsr(1)
    a.nop()
    a.label("pick")
    a.mov(4, 8)
    a.movl_pc(1, "PICK")
    a.jsr(1)
    a.nop()
    a.cmp_pz(0)
    a.bt("sel")
    a.movi(1, -1)
    a.cmp_eq(0, 1)
    a.bf("pick")  # −2~−5(끝 줄·쪽 넘김 반환)는 워프 목록에선 제자리 — 위젯을 그대로 다시 부른다(커서는 구조체에 남아 있다)
    a.movi(9, 0)  # 취소 — 메뉴로 돌아간다
    a.bra("exit")
    a.nop()
    a.label("sel")
    a.shll2(0)
    a.shll(0)  # 색인 × 8 — 레코드 {맵, X, Y, 0} u16 × 4
    a.movl_pc(2, "WTAB")
    a.addr(2, 0)
    a.movw_inc(5, 2)  # r5 = 맵
    a.movw_inc(6, 2)  # r6 = X 타일
    a.movw_inc(7, 2)  # r7 = Y 타일
    if party:
        #   🔴 장면에 필요한 인물이 파티에 있어야 맵 로드가 그 스프라이트를 올린다(안 그러면 흰 네모) — 원판 「파티 구성」 처리기와 같은 순서로 정식 편입:
        #   인물 그래픽 자원을 풀고(`0x060427C4`·`0x06010CA4`·`0x060078D8`) → `0x06007414(구성 색인, 0)` → 자원을 다시 잡는다(`0x06010C6C`).
        a.mov(11, 5)
        a.mov(12, 6)
        a.mov(13, 7)
        a.movw_at(10, 2)  # r10 = 구성 색인(레코드 넷째 u16)
        for nm in ("FRE1", "FRE2", "FRE3"):
            a.movl_pc(1, nm)
            a.jsr(1)
            a.nop()
        a.mov(4, 10)
        a.movi(5, 0)
        a.movl_pc(1, "SETP")
        a.jsr(1)
        a.nop()
        a.movl_pc(1, "ALOC")
        a.jsr(1)
        a.nop()
        a.mov(5, 11)
        a.mov(6, 12)
        a.mov(7, 13)
    _warp_req(a)
    if pend is not None:  # 음성 이벤트 목록 — 워프가 끝나 맵에 들어갈 때 이벤트를 시작하도록 대기 깃발을 켠다(`voicecheck.build(gated=True)`)
        a.movi(1, 1)
        a.movl_pc(3, "PEND")
        a._e(0x2310)  # mov.b r1,@r3
    a.movi(9, 1)
    a.label("exit")
    a.mov(2, 14)
    a.mov(3, 8)
    a.movi(4, 7)
    a.label("rest")
    a.movl_inc(1, 2)
    a.movl_to(3, 1)
    a.add(3, 4)
    a.dt(4)
    a.bf("rest")
    a.mov(0, 9)
    a.add(14, 28)
    a.mov(15, 14)
    a.lds_pr()
    for r in reversed(regs):
        a.pop(r)
    a.rts()
    a.nop()
    return a.resolve(
        {
            "FRE1": 0x060427C4, "FRE2": 0x06010CA4, "FRE3": 0x060078D8, "SETP": 0x06007414, "ALOC": 0x06010C6C,
            "ST": MENU_STRUCT, "WLAB": wlab or WLAB_AT, "W256": geo["w"], "W192": geo["h"], "DRAW": WIDGET_DRAW,
            "CLR": WIDGET_CLR, "PICK": pick, "WTAB": wtab or WTAB_AT, "REQ": WARP_REQ,
            "MASK": WARP_MASK, "FADE": WARP_FADE, "V6300": 0x6300, "PEND": pend or 0,
        }
    )[0]  # fmt: skip


def _paged_pick(org, pick, geo, strs, il, n, itab=None, wtab=None):
    """쪽 넘김 2열 목록(아이템 추가 · 워프) — 위젯은 22칸(2열 × 11줄)만 그리므로 22칸 창을 잘라 보여 준다: 창 끝 다음 포인터를 잠시 0 으로 덮어 위젯이 거기서
    끝난다고 읽게 한다(복원). ←→ 로 쪽을 넘기고(제목 줄 양 끝 화살표 — 넘길 쪽이 없으면 지운다) 처음 쪽 ← · 끝 쪽 → 는 제자리. `il` = 라벨 포인터 배열 · `n` = 칸 수.
    `itab`(아이템 번호 표)이면 고른 물건을 `ITEM_ADD(번호, 1)` 로 넣고 목록에 남는다. `wtab`(레코드 {맵, X, Y, 0})이면 워프 요청을 채우고 1 을 돌려준다(메뉴가 닫히며 워프).
    취소는 0. r8~r14 저장·복원."""
    import subtitle_stub as SS

    a = SS.Asm(org)
    for r in (8, 9, 10, 11, 12, 13, 14):
        a.push(r)
    a.sts_pr()
    a.add(15, -32)  # 구조체 보존 28B + 커서 칸·줄 보관 4B(+28 줄 · +30 칸)
    a.mov(14, 15)
    a.movl_pc(8, "ST")
    a.mov(2, 8)
    a.mov(3, 14)
    a.movi(4, 7)
    a.label("save")
    a.movl_inc(1, 2)
    a.movl_to(3, 1)
    a.add(3, 4)
    a.dt(4)
    a.bf("save")
    a.movi(1, geo["pitch"] // 2)  # 열 간격(+12) — 왼쪽 열 글자가 오른쪽 열 커서 자리에 닿지 않게
    a.shll(1)
    a.mov(2, 8)
    a.add(2, 12)
    a.movw_to(2, 1)
    a.movi(1, 0)
    a.mov(2, 14)
    a.add(2, 28)
    a.movw_to(2, 1)  # 줄 0
    a.add(2, 2)
    a.movw_to(2, 1)  # 칸 0
    a.movi(11, 0)  # 창 시작(칸 번호)
    a.label("win")
    a.mov(1, 11)
    a.shll2(1)
    a.movl_pc(10, "IL")
    a.addr(10, 1)  # r10 = 창 시작 포인터
    a.mov(12, 10)
    a.add(12, 88)  # 22칸 × 4B — 창 끝 다음 칸
    a.movl_pc(2, "IEND")
    a.cmp_hs(12, 2)
    a.bf("tok")
    a.mov(12, 2)  # 배열 끝(원래 0)을 넘지 않게 자른다
    a.label("tok")
    a.movl_at(13, 12)  # 원래 값 보관
    a.movi(1, 0)
    a.movl_to(12, 1)  # 0 으로 덮어 창의 끝으로 삼는다
    a.label("draw")
    a.movl_to(8, 10)  # 구조체 +0 = 창 시작
    a.movl_pc(5, "W256")
    a.movl_pc(6, "W192")
    a.mov(4, 8)
    a.movl_pc(1, "DRAW")
    a.jsr(1)
    a.nop()
    a.mov(2, 14)
    a.add(2, 30)
    a.movw_at(1, 2)  # 칸
    a.mov(2, 8)
    a.add(2, 20)
    a.movw_to(2, 1)
    a.mov(2, 14)
    a.add(2, 28)
    a.movw_at(1, 2)  # 줄
    a.mov(2, 8)
    a.add(2, 22)
    a.movw_to(2, 1)
    a.movi(4, geo["x"])
    a.movi(5, geo["y"])
    a.movl_pc(1, "CLR")
    a.jsr(1)
    a.nop()
    #   쪽 넘김 화살표 — 제목 줄 양 끝. 넘길 쪽이 없으면 빈칸으로 지운다
    for side in ("L", "R"):
        a.movl_pc(5, "SPC")
        if side == "L":
            a.tst(11, 11)
            a.bt("arL")
        else:
            a.mov(1, 11)
            a.add(1, 23)
            a.movl_pc(2, "NENT")
            a.cmp_hs(2, 1)
            a.bf("arR")
        a.movl_pc(5, "AR" + side)
        a.label("ar" + side)
        a.movi(1, 0)
        a.push(1)
        a.movi(1, 15)
        a.push(1)
        a.mov(4, 8)
        a.movi(6, 0 if side == "L" else (geo["W"] - 12) // 2)
        if side == "R":
            a.shll(6)
        a.movi(7, 0)
        a.movl_pc(1, "F")
        a.jsr(1)
        a.nop()
        a.add(15, 8)
    a.label("pick")
    a.mov(4, 8)
    a.movl_pc(1, "PICK")
    a.jsr(1)
    a.nop()
    a.cmp_pz(0)
    a.bt_far("sel")
    a.movi(1, -1)
    a.cmp_eq(0, 1)
    a.bt_far("cancel")
    #   스크롤(−2 아래 · −3 위) · 쪽 넘김(−4 ← · −5 →): 칸·줄을 보관하고 창을 민다
    a.mov(2, 8)
    a.add(2, 20)
    a.movw_at(1, 2)
    a.mov(2, 14)
    a.add(2, 30)
    a.movw_to(2, 1)
    a.mov(2, 8)
    a.add(2, 22)
    a.movw_at(1, 2)
    a.mov(2, 14)
    a.add(2, 28)
    a.movw_to(2, 1)
    a.movi(1, -4)
    a.cmp_eq(0, 1)
    a.bt_far("prev")
    a.movi(1, -5)
    a.cmp_eq(0, 1)
    a.bt_far("next")
    a.movl_to(12, 13)  # 끝 표지 복원
    a.movi(1, -2)
    a.cmp_eq(0, 1)
    a.bt_far("down")
    a.tst(11, 11)  # 위: 창이 맨 앞이면 그대로
    a.bt("uprow")
    a.add(11, -2)
    a.label("uprow")
    a.movi(1, 0)
    a.mov(2, 14)
    a.add(2, 28)
    a.movw_to(2, 1)  # 줄 0(맨 윗줄)
    a.bra("win")
    a.nop()
    a.label("down")
    a.mov(1, 11)
    a.add(1, 24)  # 창 시작 + 24 ≤ 총수 이면 밀 수 있다(밀면 22칸 창이 한 줄 아래)
    a.movl_pc(2, "NENT")
    a.cmp_hs(2, 1)
    a.bf("dnrow")
    a.add(11, 2)
    a.label("dnrow")
    a.movi(1, 10)
    a.mov(2, 14)
    a.add(2, 28)
    a.movw_to(2, 1)  # 줄 10(맨 아랫줄)
    a.bra("win")
    a.nop()
    #   쪽 넘김 — 한 쪽 22칸. 처음 쪽의 ← · 끝 쪽의 → 는 그대로(다시 그리지 않고 위젯만 다시 부른다 = 깜빡임 없음)
    a.label("prev")
    a.tst(11, 11)
    a.bt_far("pick")
    a.movl_to(12, 13)
    a.add(11, -22)
    a.movi(1, 1)  # 이전 쪽은 오른쪽 열로
    a.mov(2, 14)
    a.add(2, 30)
    a.movw_to(2, 1)
    a.bra("fixrow")
    a.nop()
    a.label("next")
    a.mov(1, 11)
    a.add(1, 23)
    a.movl_pc(2, "NENT")
    a.cmp_hs(2, 1)  # T = 총수 ≥ 창 시작 + 23 (다음 쪽에 한 칸이라도 있다)
    a.bf_far("pick")
    a.movl_to(12, 13)
    a.add(11, 22)
    a.movi(1, 0)  # 다음 쪽은 왼쪽 열로
    a.mov(2, 14)
    a.add(2, 30)
    a.movw_to(2, 1)
    #   줄·칸 바로잡기 — 새 쪽에 그 줄이 없거나(끝 쪽) 마지막 줄 오른쪽이 비면 당긴다
    a.label("fixrow")
    a.movl_pc(5, "NENT")
    a.sub(5, 11)  # r5 = 남은 칸
    a.mov(6, 5)
    a.add(6, 1)
    a.shlr(6)
    a.add(6, -1)  # r6 = 마지막 줄 번호
    a.movi(1, 10)
    a.cmp_hs(1, 6)
    a.bt("mx")
    a.mov(6, 1)
    a.label("mx")
    a.mov(3, 14)
    a.add(3, 28)
    a.movw_at(7, 3)  # r7 = 줄
    a.cmp_hs(6, 7)
    a.bt("rowok")
    a.mov(7, 6)
    a.movw_to(3, 7)
    a.label("rowok")
    a.cmp_eq(7, 6)
    a.bf_far("win")
    a.movi(1, 22)
    a.cmp_hs(1, 5)  # T = 22 ≥ 남은 칸
    a.bf_far("win")
    a.movi(1, 1)
    a.and_(1, 5)
    a.tst(1, 1)
    a.bt_far("win")  # 짝수면 마지막 줄도 두 칸
    a.mov(3, 14)
    a.add(3, 30)
    a.movw_at(1, 3)
    a.tst(1, 1)
    a.bt_far("win")
    a.movi(1, 0)
    a.movw_to(3, 1)
    a.bra("win")
    a.nop()
    a.label("sel")
    a.addr(0, 11)  # 색인 = 창 시작 + 창 안 번호
    if wtab is None:
        a.movl_pc(2, "ITAB")
        a.addr(2, 0)
        a.movb_at(4, 2)
        a.movl_pc(1, "FF")
        a.and_(4, 1)
        a.movi(5, 1)
        a.movl_pc(1, "ADD")
        a.jsr(1)
        a.nop()
        a.bra("pick")  # 다시 그리지 않는다 — 커서는 구조체에 남아 있다
        a.nop()
    else:
        a.shll2(0)
        a.shll(0)  # 색인 × 8
        a.movl_pc(2, "WTAB")
        a.addr(2, 0)
        a.movw_inc(5, 2)
        a.movw_inc(6, 2)
        a.movw_inc(7, 2)
        _warp_req(a)
        a.movl_to(12, 13)
        a.movi(9, 1)
        a.bra("fin")
        a.nop()
    a.label("cancel")
    a.movl_to(12, 13)
    a.movi(9, 0)
    a.label("fin")
    a.mov(2, 14)
    a.mov(3, 8)
    a.movi(4, 7)
    a.label("rest")
    a.movl_inc(1, 2)
    a.movl_to(3, 1)
    a.add(3, 4)
    a.dt(4)
    a.bf("rest")
    a.mov(0, 9)
    a.add(14, 32)
    a.mov(15, 14)
    a.lds_pr()
    for r in (14, 13, 12, 11, 10, 9, 8):
        a.pop(r)
    a.rts()
    a.nop()
    return a.resolve(
        {
            "ST": MENU_STRUCT, "IL": il, "IEND": il + 4 * n, "W256": geo["w"], "W192": geo["h"], "DRAW": WIDGET_DRAW,
            "CLR": WIDGET_CLR, "PICK": pick, "ITAB": itab or 0, "FF": 255, "ADD": ITEM_ADD, "NENT": n,
            "WTAB": wtab or 0, "REQ": WARP_REQ, "MASK": WARP_MASK, "FADE": WARP_FADE, "V6300": 0x6300,
            "SPC": strs["SPC"], "ARL": strs["ARL"], "ARR": strs["ARR"], "F": 0x0601BF0C,
        }
    )[0]  # fmt: skip


def blocks(b0):
    """`/0.BIN` 바이트 → `(새 자리에 쓸 덩이 [(주소, bytes)], 풀 리터럴 갱신 [(주소, u32)])`."""

    def u32(a):
        return struct.unpack(">I", b0[a - BASE : a - BASE + 4])[0]

    assert u32(LIT_LAB) == LAB_ORIG and u32(LIT_HND) == HND_ORIG, "메뉴 풀 리터럴이 예상과 다르다"
    got = int.from_bytes(b0[ENC_SITE - BASE : ENC_SITE - BASE + 2], "big")
    assert got == ENC_ORIG, f"{ENC_SITE:#x} 가 예상과 다르다({got:#x})"
    assert u32(ATTR_LIT) == ATTR_FN, "타일 속성 함수 풀 리터럴이 예상과 다르다"
    assert u32(LIT_PICK) == WIDGET_PICK, "위젯 호출 풀 리터럴이 예상과 다르다"
    assert u32(SPD_X) == SPD_X_ORIG and u32(SPD_Y) == SPD_Y_ORIG, "속도 상수가 예상과 다르다"
    assert u32(LAB_ORIG + 4 * N_ORIG) == 0 and u32(HND_ORIG + 4 * N_ORIG) == 0, (
        "원판 배열 끝이 0 이 아니다"
    )
    lab = [u32(LAB_ORIG + 4 * i) for i in range(N_ORIG)]
    hnd = [u32(HND_ORIG + 4 * i) for i in range(N_ORIG)]
    want = _enc("맵 설정").rstrip(b"\x00")
    got_s = b0[lab[DROP_TOP] - BASE : lab[DROP_TOP] - BASE + len(want)]
    assert got_s == want, f"뺄 줄이 `맵 설정` 이 아니다({got_s!r})"
    for idx, txt in (
        (DROP_SEL, _enc("맵 선택").rstrip(b"\x00")),
        (DROP_END, _enc("엔딩").rstrip(b"\x00")),
        (DROP_DBG, b"debug"),
    ):
        got_s = b0[lab[idx] - BASE : lab[idx] - BASE + len(txt)]
        assert got_s == txt, f"뺄 줄 {idx} 가 {txt!r} 이 아니다({got_s!r})"
    #   뺄 줄 — 원판 `맵 설정`(번호 입력) · `맵 선택`(지도, 지역 해방 플래그 필요) · `debug`(하위 메뉴, 처리기가 음성 스텁에 덮임). 이름 목록 워프 하나로 대신한다.
    drops = DROPS
    lab = [x for i, x in enumerate(lab) if i not in drops]
    hnd = [x for i, x in enumerate(hnd) if i not in drops]
    strs = []
    for off, on in LABELS:
        strs += [_enc(off), _enc(on)]
    sp = [
        (STR_AT + STR_LEN * 2 * k, STR_AT + STR_LEN * (2 * k + 1)) for k in range(N_NEW)
    ]  # (끔, 켬)
    for nm in EXEC_LABELS:
        strs.append(_enc(nm))
    xp = [STR_AT + STR_LEN * (2 * N_NEW + k) for k in range(N_EXEC)]  # 실행형 줄 라벨 자리
    places = _place_names() if WARP_ON else []
    wstrs = b"".join(_enc_n(n, WSTR_LEN) for n in places)
    wlab = b"".join(struct.pack(">I", WSTR_AT + WSTR_LEN * k) for k in colmajor(range(N_WARP))) + b"\0\0\0\0"
    wtab = b"".join(struct.pack(">HHHH", m, x, y, 0) for m, x, y in colmajor(WARP_PLACES[:N_WARP]))
    #   처리기 코드 — 셋을 차례로 이어 붙인다(각자 4 정렬 풀 포함)
    #   ── 칸 E(`CA.DBG2`): 위젯 사본 · y 올림 감싸개 · 제목·화살표 문자열 · 제목 붙은 고르기 스텁 · 처리기 감싸개
    e_pos = SE_AT + 2 * SE_LEN
    e_out = []

    def e_put(blob):
        nonlocal e_pos
        at = e_pos
        e_out.append((at, blob))
        e_pos = (at + len(blob) + 3) & ~3
        return at

    yv = e_put(b"\0\0\0\0")
    ywrap = e_put(_ywrap(e_pos, yv))
    wgt = _stop_widget(b0, WGT_AT, ywrap)
    T_WARP, T_ITEM, T_VOICE, T_BOOK = "<<워프>>", "<<아이템 추가>>", "<<음성 이벤트>>", "<<책 읽기>>"
    t_at = {t: e_put(_enc_n(t, 20)) for t in (T_ITEM, T_BOOK) + ((T_WARP,) if WARP_ON else ()) + ((T_VOICE,) if VOICE_ON else ())}
    e_strs = {k: e_put(_enc_n(v, 4)) for k, v in (("SPC", "　"), ("ARL", "←"), ("ARR", "→"))}
    g_warp = _geo(*_cols(places), 11, T_WARP) if WARP_ON else None
    g_item = _geo(*_cols([n for _i, n in ITEMS]), 11, T_ITEM)
    vnames = [f"{v} {VCK.NAMES[v]}" for v, _m, _k, _e, _o, _on, _c, _xy in sorted(VCK.TABLE) if v not in VOICE_SKIP]
    vpage = len(vnames) + len(vnames) % 2
    g_voice = _geo(*_cols(vnames, vpage), vpage // 2, T_VOICE) if VOICE_ON else None
    book_names = ["책００"]
    g_book = _geo(book_names, book_names, 10, T_BOOK, cols=4, pitch=64)
    inner = SE_AT + SE_LEN
    p_warp = e_put(_titled(e_pos, inner, yv, t_at[T_WARP], g_warp["tx"], raw=True)) if WARP_ON else None
    p_item = e_put(_titled(e_pos, inner, yv, t_at[T_ITEM], g_item["tx"], raw=True))
    p_voice = e_put(_titled(e_pos, inner, yv, t_at[T_VOICE], g_voice["tx"])) if VOICE_ON else None
    p_book = e_put(_titled(e_pos, inner, yv, t_at[T_BOOK], g_book["tx"]))
    code, pos = b"", CODE_AT
    hn = []
    specs = (  # 고속이동 · 벽통과 · 전투없음 — 켜고 끄는 줄 순서는 전 기종 공통(마스터 11-27)
        lambda o, k: _toggle_speed(o, LAB_AT + 4 * POS[k], sp[k][1], sp[k][0]),
        lambda o, k: _toggle_flag(o, LAB_AT + 4 * POS[k], sp[k][1], sp[k][0]),
        lambda o, k: _toggle_half(
            o, ENC_SITE, ENC_ORIG, ENC_NEW, LAB_AT + 4 * POS[k], sp[k][1], sp[k][0]
        ),
    )
    for k, mk in enumerate(specs):
        blob = mk(pos, k)
        hn.append(pos)
        code += blob
        pos += len(blob)
        assert pos % 4 == 0
    for mk in (
        _exec_exp,
        _exec_pia,
        *((lambda o: _paged_pick(o, p_warp, g_warp, e_strs, WLAB_AT, N_WARP, wtab=WTAB_AT),) if WARP_ON else ()),
        lambda o: _paged_pick(o, p_item, g_item, e_strs, IL_AT, N_ENT, itab=IT_AT),
    ):
        blob = mk(pos)
        hn.append(pos)
        code += blob
        pos += len(blob)
        pos = (pos + 3) & ~3
        code = code.ljust(pos - CODE_AT, b"\x00")
    assert pos <= CA.DBGM + CA.DBGM_ROOM, (pos - CA.DBGM, CA.DBGM_ROOM)
    #   🔴 「음성 이벤트」(12-03 「VOICE TEST」 → 12-04 이름 변경) — 자료·코드는 코드 예약 칸 D(`CA.VDATA`): 라벨 포인터 · 표 {맵,X,Y,0} · 이름 8B × N · 선택 코드(= 워프 선택에 대기 깃발만 더한 것)
    v_blocks = []
    if VOICE_ON:
        vrows = sorted((v, m, xy) for v, m, _k, _e, _o, _on, _c, xy in VCK.TABLE if v not in VOICE_SKIP)
        nv = len(vrows)
        VSLOT = 28  # 이름 슬롯(한글 12자 + NUL)
        v_lab, v_tab, v_str = CA.VDATA, CA.VDATA + 4 * (nv + 1), CA.VDATA + 4 * (nv + 1) + 8 * nv
        v_code = (v_str + VSLOT * nv + 3) & ~3
        vlab = b"".join(struct.pack(">I", v_str + VSLOT * k) for k in colmajor(range(nv))) + b"\0\0\0\0"
        vtab = b"".join(struct.pack(">HHHH", m, xy[0], xy[1], VCK.PARTY[v]) for v, m, xy in colmajor(vrows))
        vstr = b"".join(_enc_n(f"{v} {VCK.NAMES[v]}", VSLOT).rstrip(b"\x00")[: VSLOT - 1].ljust(VSLOT, b"\x00") for v, _m, _xy in vrows)
        vpick = _warp_pick(v_code, p_voice, g_voice, wlab=v_lab, wtab=v_tab, pend=VCK.pend_addr(CA.VOICE), party=True)
        assert v_code + len(vpick) <= CA.VDATA + CA.VDATA_ROOM, (v_code + len(vpick) - CA.VDATA, CA.VDATA_ROOM)
        hn.append(v_code)
        v_blocks = [(v_lab, vlab), (v_tab, vtab), (v_str, vstr), (v_code, vpick)]
    #   이름 문자열: 칸 A 끝 자료 칸(`CA.ITEMD`)에 먼저 채우고, 넘치는 뒤쪽은 이 구역 코드 바로 뒤(칸 B)에 둔다 — 두 칸의 여유가 따로 작아서 나눠 쓴다.
    a_end = CA.ITEMD + CA.ITEMD_ROOM
    ents = list(ITEMS)  # (번호, 이름)
    assert len(ents) == N_ENT
    ptrs, istr_a, istr_b = [], b"", b""
    b_at = (pos + 3) & ~3
    for _i, nm in ents:
        raw = _enc_n(nm, 24).rstrip(b"\x00") + b"\x00"
        if not istr_b and IS_AT + len(istr_a) + len(raw) <= a_end:
            ptrs.append(IS_AT + len(istr_a))
            istr_a += raw
        else:
            ptrs.append(b_at + len(istr_b))
            istr_b += raw
    assert b_at + len(istr_b) <= CA.DBGM + CA.DBGM_ROOM, (b_at + len(istr_b) - CA.DBGM, CA.DBGM_ROOM)
    order = colmajor(range(N_ENT))  # 문자열은 원래 차례로 모으고(칸 A·B 채움이 달라지지 않게) 포인터·번호 표만 세로 읽기 차례로
    ilab = b"".join(struct.pack(">I", ptrs[k]) for k in order) + b"\0\0\0\0"
    itab = bytes(ents[k][0] for k in order)
    istr = istr_a
    #   처리기 감싸개 — 제자리 줄(켜고 끄기 셋·경험치·소지금)은 그대로, 화면을 여는 줄은 감싸개를 거친다
    gm = _g_main()
    mxy = (gm["x"], gm["y"])
    pv = e_put(b"\0\0\0\0")
    pw_s = e_put(_pwrap(e_pos, pv, PRINT_FN))
    for a in FRAME_LITS:
        assert u32(a) == FRAME_SE, f"{a:#x} 가 효과음 갱신 리터럴이 아니다"
    fdraw = e_put(_field_draw(e_pos))
    common = e_put(_thunk_common(e_pos, mxy, pv))
    def wrapped(h):
        return e_put(_thunk(e_pos, common, h, SCREEN_XY.get(h, mxy), SCREEN_PXY.get(h, (0, 0))))

    hn = hn[:5] + [wrapped(h) for h in hn[5:]]
    hnd = [wrapped(h) for h in hnd]
    assert e_pos <= CA.DBG2 + CA.DBG2_ROOM, (e_pos - CA.DBG2, CA.DBG2_ROOM)
    labarr = b"".join(struct.pack(">I", x) for x in _interleave([p[0] for p in sp] + xp, lab) + [0])
    hndarr = b"".join(struct.pack(">I", x) for x in _interleave(hn, hnd) + [0])
    assert len(labarr) <= 80 and len(hndarr) <= 80
    out = [
        (LAB_AT, labarr.ljust(80, b"\x00")),
        (HND_AT, hndarr.ljust(80, b"\x00")),
        (STR_AT, b"".join(strs)),
        (VAR_AT, b"\x00" * 16),
        (STUB_AT, _attr_stub(STUB_AT)),
        (SPDG_AT, _speed_gate(SPDG_AT)),
        (TICK_AT, _tick_wrap(TICK_AT, _tick_next())),
        *(((WLAB_AT, wlab), (WTAB_AT, wtab), (WSTR_AT, wstrs)) if WARP_ON else ()),
        (WGT_AT, wgt),
        (SE_AT, _se_pick(SE_AT, WGT_AT, stay=True)),
        (SE_AT + SE_LEN, _se_pick(SE_AT + SE_LEN, WGT_AT)),
        (IL_AT, ilab),
        (IT_AT, itab),
        (IS_AT, istr),
        *(((b_at, istr_b),) if istr_b else ()),
        (CODE_AT, code),
        *v_blocks,
        *e_out,
    ]
    return out, [(LIT_LAB, LAB_AT), (LIT_HND, HND_AT), (ATTR_LIT, STUB_AT), (LIT_PICK, SE_AT), (BOOK_PICK_LIT, p_book)] + [
        (a, pw_s) for a in PRINT_LITS
    ] + [(a, fdraw) for a in FRAME_LITS]


def patch(out):
    """`/0.BIN` 바이트 → 새 바이트(크기 불변). 새 배열·문자열·처리기는 폰트 RAM 코드 예약 칸(`CA.SIDE`)에 쌓인다."""
    b = bytearray(out)
    blks, lits = blocks(bytes(out))
    for addr, blob in blks:
        CA.put(b, BASE, addr, blob)
    for addr, val in lits:
        b[addr - BASE : addr - BASE + 4] = struct.pack(">I", val)
    for addr, orig, new in imms():
        got = int.from_bytes(b[addr - BASE : addr - BASE + 2], "big")
        assert got == orig, f"{addr:#x} 가 예상과 다르다({got:#x})"
        b[addr - BASE : addr - BASE + 2] = new.to_bytes(2, "big")
    if os.environ.get("ED_DEBUG_CURSOR_TOP") == "1":  # 시험(test-cursortop) 전용 — 마스터 판정 전, 제품 기본은 꺼짐
        for addr, orig, new in CURSOR_TOP:
            got = int.from_bytes(b[addr - BASE : addr - BASE + 2], "big")
            assert got == orig, f"{addr:#x} 가 예상과 다르다({got:#x})"
            b[addr - BASE : addr - BASE + 2] = new.to_bytes(2, "big")
    return bytes(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.parse_args()
    import common as C

    with C.open_disc(1) as d:
        b0 = d.read_extent(*next((lba, size) for n, lba, size in d.files() if n == "/0.BIN"))
    blks, lits = blocks(b0)
    for a, bl in blks:
        print(f"{a:#x} {len(bl)}B")
    print(
        "리터럴",
        [(hex(a), hex(v)) for a, v in lits],
        "방",
        CA.DBGM_ROOM,
        "쓴",
        CODE_AT - CA.DBGM + len(blks[-1][1]),
    )
    print(blks[-1][1].hex())


if __name__ == "__main__":
    main()
