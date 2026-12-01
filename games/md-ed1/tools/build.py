"""md-ed1 빌드 — 정본(script/*.json)만 읽어 work/build/<꼬리표>/ed1-kr.bin 을 만든다. 결정적이다.

    python3 tools/build.py            # 빌드 + 게이트
    python3 tools/build.py --check    # 빌드 없이 게이트만(정본 검증)

안전장치(docs/patcher-checklist.md):
- 입력 지문(common.rom) · 쓰기는 `_write(label, lo, hi)` 한 통로 — **허용 구간 밖은 즉시 거부**
  (대본 아카이브 자리 · 꼬리 빈 공간 · 글꼴 리소스 0 · 헤더 체크섬).
- 끝에 원본과 byte 대조: 허용 구간 밖은 한 바이트도 안 바뀌어야 한다.
- 화면에 나가는 바이트 게이트: 미수록 글자(인코딩 불가) · 대사창 210px(17.5칸) 초과 줄 · 3줄 초과 페이지 ·
  참조 제어코드 불일치 → **빌드 실패**. 실패하면 산출물을 `.failed` 로 이름 바꾼다.
"""

import json
import os
import re
import struct
import sys
from pathlib import Path
from typing import ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(common_root := Path(__file__).resolve().parents[3] / "shared"))
import actor_names
import archives
import battle
import captions
import common
import dict_names
import field_hud
import field_names
import gfxtext
import halfspace
import hangul
import hud_status
import josa
import linebreak
import lz
import party_template
import punctwrap
import scene
import spell_digit
import sysmsg
import tables
import textmap
import wordwrap
from text import krwrap

# 대사창 한 줄 = 210px(전각 17.5칸) — 원판이 **저절로 넘긴다**: 전각 17자(204px) 뒤 18째 글자를 다음 줄로
# 보냈다(화자 없는 꼴·이름창 꼴 둘 다, 09-27 `r5-typeset-dialog-wrap-jp*.png`). 옛 값 18칸(216px)은 안쪽 폭으로 잰 추정이었다
WIDTH = 17.5
LINES = 3

SCRIPT_LO, SCRIPT_HI = 0x135324, 0x1918D2  # 대본 블록 자리(색인 0x134FA0 은 항목만 고친다)
TAIL_LO, TAIL_HI = common.FREE_TAIL
CAPTION_RESERVE = (
    0x1000  # 자막(오프닝·엔딩 나레이션·엔딩 대사)을 꼬리로 옮길 자리 — 제자리 칸이 만원이라서
)
# 꼬리 **끝**에 조사 훅(기계어+표)을 예약한다 — 아카이브는 그 앞까지만 쓴다.
# ⚠ 표는 **한글 코드 수를 따라 자란다**(종성 비트표 = 코드 하나에 1비트). 0x180 으로 재 두었더니
# 글자 33 자를 새로 굳히자마자 2바이트가 넘쳤다(2026-09-07). 그래서 **글리프 상한**(1,370자)까지
# 재 둔다 — 172B(한글 비트표) + 16B(반각) + 252B(기계어) + 쌍 표 ≈ 460B.
JOSA_RESERVE = 0x3E0  # 0x340→0x3E0(씬 라운드 2026-10-11): 한글 1,025자에서 기계어 424 + 표 384 = 808B — 쌍 표가 크다. (0x280→0x340: 으로/로·과/와 를 넣으며 표가 2비트로 커졌다)
# 조사 훅 앞에 어절 줄넘김 본체(tools/wordwrap.py, 326B)를 둔다 — 넘칠 때 글자가 아니라 어절을
# 다음 줄로 보낸다(마스터 2026-09-30 번복, 전 기종 — 09-27 밤의 글자 단위 "최종 판정"을 다시 뒤집었다)
WRAP_RESERVE = 0x180
# 어절 줄넘김 앞에 필드 HUD 뒷말·방위 앞 공백 트램펄린(tools/field_hud.py, 18B)을 둔다(2026-09-27 밤)
FIELD_HUD_RESERVE = 0x40  # 공백 14B + 방위 붙임 트램펄린(11-28) 48B
# 자막 자리 **앞**에 시스템 메시지 중 꼬리로 옮기는 스트림(도망 둘, sysmsg.RELOCATE)의 칸을 둔다 — 아카이브는 그 앞까지만
SYSMSG_TAIL = sysmsg.TAIL_SIZE
SYSMSG_TAIL_AT = (
    TAIL_HI - JOSA_RESERVE - WRAP_RESERVE - FIELD_HUD_RESERVE - CAPTION_RESERVE - SYSMSG_TAIL
)
# 글꼴 리소스 1(반각)·5(자막)의 표·글리프 칸 — 표 0 의 빈 자리에 두면 한글이 ~1,100자를 넘을 때 안 들어간다
# (씬 라운드 2026-10-11). 리소스 1 = 표 268B + 글리프 3.8KB, 리소스 5 = 글자당 표 2B + 글리프 64B(Neo 16×16).
FONT_RESERVE = 0x5000
ARCHIVE_TOP = SYSMSG_TAIL_AT - FONT_RESERVE
FONT_AT = ARCHIVE_TOP


BATTLE_LO, BATTLE_HI = 0x0CAB04, 0x0D85B4  # 전투 아카이브 LZ 구간(첫 블록 시작 ~ 끝 블록 끝)


# 시험 빌드 전용 디버그 플래그(`$FF01B2`=0x62) — 부팅 `0x1085C` 의 지워진 A+B+C 검사 자리(14B:
# move.w d0,d1 · andi.w #$70 · cmpi.w #$70 · bne.w +2)를 `move.b #$62,$FF01B2` + nop 둘로 바꾼다.
# 앞 두 줄(패드 읽기 `jsr $A64`)은 그대로 둔다. 분석은 docs/status.md 「디버그 모드 분석」.
# ED_DEBUG_QA=1 — 마스터 QA 디버그 빌드(마스터 11-18 「내 qa용으로」, 꼬리표 `qa-debug` — 마스터 파일서버 목록에 보인다).
# 원판이 죽여 둔 디버그 기능(고속 이동·벽 통과·「경험치UP」)을 먼저 살리고 그 위에 편의 기능을 얹는다. 제품 롬은 한 바이트도 안 바뀐다.
DEBUG_BUILD = (
    os.environ.get("ED_DEBUG") == "1"
)  # 하네스용(대사 보기 우편함 + 헤더 표지) — 제품 디버그 메뉴는 이 스위치 없이 늘 들어간다
DEBUG_TAGS_OK = ("test-", "debug")  # 꼬리표 `debug`·`test-*` 만
DEBUG_OUT_NAME = "ed1-kr-DEBUG.bin"  # 🔴 제품 파일명(ed1-kr.bin)과 달라야 emucap SRAM 이름도 갈린다
DEBUG_HDR_AT = 0x150  # 헤더 「해외판 이름」 칸(원판은 공백) — 에뮬 창·목록에 (DEBUG) 가 보이게
DEBUG_HDR = b"DRAGON SLAYER (DEBUG)".ljust(32)
DEBUG_SITE = 0x1085C
DEBUG_PATCH = bytes.fromhex("13fc006200ff01b2") + bytes.fromhex("4e71") * 3  # 8B + nop×3 = 14B
# 필드 전투 스킵 — 조우 판정 `$22FAC` 의 걸음 카운터 검사(`0x22FD8`: cmpi.b #0,$FF3609 + beq.w 12B)를 꼬리 스텁으로 돌린다.
# 디버그 플래그($FF01B2 = 0x62)가 서 있고 **A 버튼을 누른 채** 걸으면 카운터만 줄이고 조우를 건너뛴다(A 를 떼면 평소 그대로).
DEBUG_SKIP_SITE = 0x22FD8
DEBUG_SKIP_STUB_AT = (
    ARCHIVE_TOP - 0x60
)  # 꼬리 아카이브 구간 끝 쪽의 빈 자리(ARCHIVE_TOP = 글꼴 꼬리 시작)


def _asm(prog: list) -> bytes:
    """작은 조립기 — 항목은 바이트열 · ("b", 조건바이트, 라벨)(워드 변위 분기 4B) · ("r", 명령바이트, 라벨) · ("L", 라벨)."""
    pos, labels = 0, {}
    for it in prog:
        if isinstance(it, bytes):
            pos += len(it)
        elif it[0] == "L":
            labels[it[1]] = pos
        elif it[0] == "r":
            pos += len(it[1]) + 2
        else:
            pos += 4
    out, pos = b"", 0
    for it in prog:
        if isinstance(it, bytes):
            out += it
            pos += len(it)
        elif it[0] == "b":
            out += bytes([it[1], 0]) + (labels[it[2]] - (pos + 2)).to_bytes(2, "big", signed=True)
            pos += 4
        elif (
            it[0] == "r"
        ):  # 명령 바이트 + 워드 변위(확장 워드 자리 기준 — bra.w·dbra·lea (d16,pc) 공통)
            out += it[1] + (labels[it[2]] - (pos + len(it[1]))).to_bytes(2, "big", signed=True)
            pos += len(it[1]) + 2
    return out


# QA 디버그 빌드 상시 토글 램(`$FFC680` 대). 🔴 **맵 이동(문·워프)이 `$FF3640` 위쪽 작업 램을 통째로 0 으로 민다**(실측 11-18: 0xA5 를 심고 워프 — `$FFC100` 대·`$FFE800` 대 전부 0, 살아남은 건 `$FF0000~3640` 게임 변수와 `$FFC650~C6CF`) — 처음 쓴 `$FFC101~3` 은 문을 지나면 토글이 풀렸다. `$FFC681` 조우 끄기 · `$FFC682` 이동 보조(고속 이동+벽 통과) · `$FFC683` 핫키 래치 · `$FFC684` 워프 칸
QA_ENC = 0xFFC681
QA_MOVE = 0xFFC682
QA_ITEMPOS = 0xFFC685  # 아이템 목록 위치(핫키 오른쪽)
QA_WALLF = 0xFFC686  # 벽 통과 토글(디버그 창 「벽」 줄). QA 핫키의 「이동 보조」(QA_MOVE)는 고속+벽 둘 다 켠다
_WALLF = QA_WALLF.to_bytes(4, "big")
_ENC = QA_ENC.to_bytes(4, "big")
_MOVE = QA_MOVE.to_bytes(4, "big")
DEBUG_SKIP_STUB = _asm(
    [
        bytes.fromhex("0c390062 00ff01b2".replace(" ", "")),  # cmpi.b #$62,$FF01B2
        ("b", 0x66, "normal"),  # bne 평소
        bytes.fromhex("4a39") + _ENC,  # tst.b $FFB311 — 조우 끄기 토글
        ("b", 0x66, "skip"),  # bne 건너뜀
        bytes.fromhex(
            "08390006 00ff1855".replace(" ", "")
        ),  # btst #6,$FF1855(A 버튼 — 원판식 일시 끄기)
        ("b", 0x67, "normal"),  # beq 평소
        ("L", "skip"),
        bytes.fromhex("4ef900022fe4"),  # jmp $22FE4 — 조우 없이 카운터 감소로
        ("L", "normal"),
        bytes.fromhex("0c390000 00ff3609".replace(" ", "")),  # cmpi.b #0,$FF3609
        ("b", 0x66, "cont"),  # bne 계속
        bytes.fromhex("4ef900022ff2"),  # jmp $22FF2 — 조우
        ("L", "cont"),
        bytes.fromhex("4ef900022fe4"),  # jmp $22FE4
    ]
)
# 🔴 QA 핫키(QA 빌드 전용 — VBlank 머리에서 매 프레임): **A+C 를 함께 쥐고 방향키 하나**(B 가 섞이면 필드 메뉴가 열려 루프가 멈춘다 — 실측)(Start 없음 · 정확히 그 조합일 때만, 한 번 누를 때 한 번 — 래치).
#   위=소지금 +10000(상한 999999) · 아래=조우 끄기 토글 · 왼쪽=이동 보조 토글(고속 이동 + 벽 통과 상시) · 오른쪽=소모품 세트를 가방 빈 칸에.
# 토글·실행은 소리(`$FF2024=0x1B`)로 알린다. 램은 `QA_ENC`·`QA_MOVE`·`QA_LATCH`.
_SND = bytes.fromhex("13fc001b00ff2024")  # move.b #$1b,$FF2024
# 가방에 채우는 소모품 세트(아이템 id — 이름표 `0x338BE`, 15B): 에릭서 ×2 · 레스의 뿌리 · 비스의 열매 · 레스의 잎 · 약 · 해독초 · 워프의 날개 · 워프의 깃털 · 횃불
_QA_CONS = [0x55, 0x55, 0x52, 0x41, 0x40, 0x48, 0x42, 0x4E, 0x4C, 0x43]
# 순서 = 소모품 세트 먼저, 그다음 나머지 id(0x01~0x75, 원판 이름표 117칸) 오름차순 — 누를 때마다 빈 칸을 채우며 이어 가고 끝에서 처음으로 돈다
# 최강 장비 먼저(마스터 11-22 「최강장비를 얻을수있거나」): 빛의 검 · 다이아의 검 · 바스타드의 검 · 그라디우스 · 다이아의 지팡이 · 궁극의 지팡이 · 다이아의 갑옷 · 배틀 슈트 · 궁극의 로브 · 다이아의 방패 · 고대의 방패
_QA_BEST = [0x1F, 0x1D, 0x71, 0x70, 0x1C, 0x73, 0x30, 0x31, 0x72, 0x3E, 0x3F]
_QA_FIRST = _QA_BEST + _QA_CONS
QA_ITEMS = bytes(
    _QA_FIRST + [i for i in range(1, 0x76) if i not in _QA_FIRST] + [0, 0]
)  # 끝 0 + 짝수 맞춤(뒤 스텁이 홀수 주소면 주소 오류)


QA_SPEED_AT = ARCHIVE_TOP - 0x500  # 꼬리 빈 자리(기타 메뉴 디버그 조각들 바로 뒤)
# 고속 이동(`0x16DF2`: move.w $FF1854,d0 / btst #5,d0 / beq.w $16E24, 14B) — 이동 보조 토글이 켜지면 C 를 누른 것으로 본다
QA_SPEED_SITE = 0x16DF2
QA_SPEED_OLD = bytes.fromhex("303900ff185408000005 67000026".replace(" ", ""))
QA_SPEED = _asm(
    [
        bytes.fromhex("303900ff1854"),  # move.w $FF1854,d0
        bytes.fromhex(
            "0c390062 00ff01b2".replace(" ", "")
        ),  # cmpi.b #$62,$FF01B2 — 디버그를 연 뒤에만
        ("b", 0x66, "n"),
        bytes.fromhex("4a39") + _MOVE,  # tst.b $FFB312
        ("b", 0x67, "n"),
        bytes.fromhex("00400020"),  # ori.w #$20,d0 — C 를 누른 것으로
        ("L", "n"),
        bytes.fromhex("08000005"),  # btst #5,d0
        ("b", 0x66, "go"),
        bytes.fromhex("4ef900016e24"),  # jmp $16E24
        ("L", "go"),
        bytes.fromhex("4ef900016e00"),  # jmp $16E00
    ]
)
QA_WALL_AT = QA_SPEED_AT + len(QA_SPEED)
# 벽 통과(`0x18CDA`: move.w $FF1854,d7 / btst #5,d7 / bne.w $18CF8, 14B) — 같은 토글
QA_WALL_SITE = 0x18CDA
QA_WALL_OLD = bytes.fromhex("3e3900ff185408070005 66000012".replace(" ", ""))
QA_WALL = _asm(
    [
        bytes.fromhex("3e3900ff1854"),  # move.w $FF1854,d7
        bytes.fromhex(
            "0c390062 00ff01b2".replace(" ", "")
        ),  # cmpi.b #$62,$FF01B2 — 디버그를 연 뒤에만
        ("b", 0x66, "chk"),
    ]
    + [
        bytes.fromhex("4a39") + _WALLF,  # 디버그 창 「벽」 줄
        ("b", 0x66, "pass"),
        ("L", "chk"),
        bytes.fromhex("08070005"),  # btst #5,d7
        ("b", 0x66, "pass"),
        bytes.fromhex("4ef900018ce8"),  # jmp $18CE8
        ("L", "pass"),
        bytes.fromhex("4ef900018cf8"),  # jmp $18CF8
    ]
)
# ⏸ 보류(굽지 않는다 — qa-debug 가 사라져 켜는 길이 없다, 메뉴 「경험치UP」은 +1 레벨) 「경험치UP」 한 번에 +10 레벨(상한 99) — 원판은 +1(`0x27350` 의 `bsr.w $2735A`). 같은 자리에서 jmp 로 빠져나가 한 번에 최대 10번 레벨업 루틴을 부르고, 경험치를 새 레벨 문턱으로 다시 쓴다.
# 카메라 추적 속도(마스터 11-28 「화면이 따라오는 속도를 높여봐. 빠름과 같으면 고속이동이 있을 필요가 없지」) — 필드 스크롤은 걸음마다 목표값(`$FF2084`)이
# 8px 씩 바뀌고 현재값이 프레임당 `d4`px 씩 따라간다(`0x1974C`: 기본 4, 시스템 이동속도가 보통이면 2·느림이면 1 로 줄인다). 고속(보행 지연 1)은 프레임당 8px 를
# 걸으므로 카메라가 뒤처진다 — 고속이 켜졌을 때(디버그 `$FF01B2`=0x62 + `$FFC682`≠0)만 한 프레임에 목표까지 따라붙게 한다(목표는 8px 단위라 넘치지 않는다 — 값이 8px 걸음의 배수가 아닐 때만 안 맞는데 현재값도 같은 단위로만 움직인다). 꺼져 있으면 원판 흐름 그대로.
QA_CAM_AT = QA_WALL_AT + len(QA_WALL)
QA_CAM_SITE = 0x1974C
QA_CAM_OLD = bytes.fromhex("0839000200ff185d")  # btst.b #2,$FF185D.l
QA_CAM = _asm(
    [
        bytes.fromhex("0c390062 00ff01b2".replace(" ", "")),  # cmpi.b #$62,$FF01B2
        ("b", 0x66, "orig"),
        bytes.fromhex("4a39") + _MOVE,  # tst.b $FFC682 — 고속 토글
        ("b", 0x67, "orig"),
        bytes.fromhex("3800 9842 6a02 4444".replace(" ", "")),  # d4 = |목표 − 현재|(x) — 고속은 한 프레임에 목표까지 따라붙는다(8px 단위 목표라 넘치지 않는다)
        bytes.fromhex("3a01 9a43 6a02 4445".replace(" ", "")),  # d5 = |목표 − 현재|(y)
        bytes.fromhex("4e75"),  # rts
        ("L", "orig"),
        QA_CAM_OLD,  # 원래 명령
        bytes.fromhex("4ef900019754"),  # jmp $19754
    ]
)
QA_CAM_PATCH = bytes.fromhex("4ef9") + QA_CAM_AT.to_bytes(4, "big") + bytes.fromhex("4e71")

# 타일 패턴 DMA(`0x1AF18`, 슬롯 16칸 × 512B 를 **매 프레임** VRAM 으로 올리는 서브루틴) — 고속 걸음 리듬의 프레임 초과 주범(11-28 헤드리스: 이 루틴을 빼면 간격 2프레임이 16~56% → 8~24%).
# 고속이 켜졌을 때만 네 프레임에 한 번만 올린다(애니메이션 타일이 15fps 가 된다). 꺼져 있으면 원판 그대로.
QA_PAT_AT = QA_CAM_AT + len(QA_CAM)
QA_PAT_SITE = 0x1AF18
QA_PAT_OLD = bytes.fromhex("43f900ff5690")  # lea.l $FF5690.l,a1
QA_PAT_TOGGLE = 0xFFC683  # 프레임 홀짝(디버그 토글 램 `$FFC680` 대)
QA_PAT = _asm(
    [
        bytes.fromhex("0c390062 00ff01b2".replace(" ", "")),  # cmpi.b #$62,$FF01B2
        ("b", 0x66, "orig"),
        bytes.fromhex("4a39") + _MOVE,  # tst.b $FFC682 — 고속 토글
        ("b", 0x67, "orig"),
        bytes.fromhex("5239") + QA_PAT_TOGGLE.to_bytes(4, "big"),  # addq.b #1,$FFC683
        bytes.fromhex("02390003") + QA_PAT_TOGGLE.to_bytes(4, "big"),  # andi.b #3,$FFC683
        ("b", 0x66, "skip"),  # 4프레임에 한 번만 올린다
        ("L", "orig"),
        QA_PAT_OLD,
        bytes.fromhex("4ef90001af1e"),  # jmp $1AF1E
        ("L", "skip"),
        bytes.fromhex("4e75"),  # rts
    ]
)
QA_PAT_PATCH = bytes.fromhex("4ef9") + QA_PAT_AT.to_bytes(4, "big")
QA_LV_AT = QA_PAT_AT + len(QA_PAT)
QA_LV_SITE = 0x27350
QA_LV_OLD = bytes.fromhex("61000008 4cdf7fff".replace(" ", ""))
QA_LV = _asm(
    [
        bytes.fromhex("7e09"),  # moveq #9,d7
        ("L", "lp"),
        bytes.fromhex("0c2a00630003"),  # cmpi.b #99,3(a2)
        ("b", 0x64, "fin"),  # bcc
        bytes.fromhex("4eb90002735a"),  # jsr $2735A.l — 레벨 +1(능력치 포함)
        ("r", bytes.fromhex("51cf"), "lp"),  # dbra d7,lp
        ("L", "fin"),
        bytes.fromhex("102a0003"),  # move.b 3(a2),d0
        bytes.fromhex("4eb9000040e2"),  # jsr $40E2.l
        bytes.fromhex("2540000c"),  # move.l d0,$C(a2) — 경험치 = 새 레벨 문턱
        bytes.fromhex("4cdf7fff"),  # movem.l (a7)+,d0-d7/a0-a6
        bytes.fromhex("4e75"),  # rts
    ]
)
QA_LV_PATCH = bytes.fromhex("4ef9") + QA_LV_AT.to_bytes(4, "big")

# 레벨 UP 을 누른 순간 HUD(Lv·HP·MP)가 바로 바뀌게(마스터 11-27) — 파티 창 처리기 `0x27328`(레벨 +1)의 끝 `movem.l (a7)+,…/rts`(6B)를 우리 스텁으로: 복원 → HUD 다시 그리기 → rts.
LVHUD_SITE = 0x27354
LVHUD_OLD = bytes.fromhex("4cdf7fff4e75")
LVHUD_AT = QA_LV_AT + len(QA_LV)
LVHUD_AT += LVHUD_AT % 2
assert QA_SPEED_AT % 2 == 0 and QA_WALL_AT % 2 == 0 and QA_CAM_AT % 2 == 0 and QA_PAT_AT % 2 == 0 and QA_LV_AT % 2 == 0, (
    hex(QA_SPEED_AT),
    hex(QA_WALL_AT),
)
assert QA_LV_AT + len(QA_LV) <= ARCHIVE_TOP - 0x280, hex(QA_LV_AT + len(QA_LV))
# 🔴 QA 워프(조건 없이) — 시스템 메뉴 「워프」 줄(`0x26E00`: 행 상태 검사 → 주문 시전 → `$FF1853` 비트 2 면 메뉴 닫기)을 통째로 우리 스텁으로 돌린다.
# 줄을 고를 때마다 목적지 표를 다음 칸으로(기본 +1 · 방향 위=+10 · 왼쪽=−1 · 아래=−10 을 쥐고 고르면) 순회하며, 문 서비스(`$FF208C` 문 서술자 34B +
# `$FF1853` 비트 2 — `gpgx_mapmove.go` 와 같은 길)로 그 씬의 첫 문 도착 좌표에 들어간다. 표 = 씬 번호 순, 칸 = 맵 id(워드)·도착 x·도착 y.
# 목적지 = 다른 씬 모듈에서 그 맵 id 로 들어오는 문 서술자를 빌드가 원판 대본에서 뽑은 것(결정적: 씬 번호 순 첫 항목). 현재 칸은 `$FFC684`.
QA_WARP_AT = ARCHIVE_TOP - 0xE00
QA_WARP_IDX = 0xFFC684
WARP_SITE = 0x26E00
WARP_OLD_LEN = 0x26
WARP_OLD = bytes.fromhex(
    "7209610000506500feb0610000806500fea8"
)  # 앞 18B 만 대조(뒤는 같은 줄 분기)


def _qa_warp_table() -> bytes:
    """(맵 id.w, x.b, y.b) × 씬 수 — 씬 순서(=번호)대로, 그 씬으로 들어오는 첫 문 서술자의 도착 좌표. 들어오는 문이 없는 씬은 건너뛴다."""
    rom0 = common.rom()
    ids = struct.unpack(">225H", rom0[0x134DDC : 0x134DDC + 450])
    where = {v: i for i, v in enumerate(ids)}
    first: dict[int, tuple[int, int]] = {}
    for sc in range(225):
        b = (common.OUT_DIR / f"text/script/{sc:03d}.bin").read_bytes()
        for o in range(0, len(b) - 34, 2):
            w = struct.unpack(">H", b[o + 0xC : o + 0xE])[0]
            if (
                w in where
                and b[o] < 8
                and 0 < b[o + 1] < 0x80
                and 0 < b[o + 2] < 0x80
                and b[o + 0x1B] == 0xFF
                and where[w] not in first
            ):
                first[where[w]] = (b[o + 1], b[o + 2])
    return b"".join(struct.pack(">HBB", ids[k], *first[k]) for k in sorted(first))


def _qa_warp(n: int) -> bytes:
    tmpl = (common.OUT_DIR / "text/script/156.bin").read_bytes()[0xEA : 0xEA + 34]
    return _asm(
        [
            bytes.fromhex("48e7f0e0"),  # movem.l d0-d3/a0-a2,-(a7)
            bytes.fromhex("103900ff0058"),  # move.b $FF0058,d0 — 쥔 방향
            bytes.fromhex("7201"),  # moveq #1,d1
            bytes.fromhex("08000000"),  # btst #0,d0 (위)
            ("b", 0x67, "n1"),
            bytes.fromhex("720a"),  # moveq #10,d1
            ("b", 0x60, "step"),
            ("L", "n1"),
            bytes.fromhex("08000002"),  # btst #2,d0 (왼쪽)
            ("b", 0x67, "n2"),
            bytes.fromhex("72ff"),  # moveq #-1,d1
            ("b", 0x60, "step"),
            ("L", "n2"),
            bytes.fromhex("08000001"),  # btst #1,d0 (아래)
            ("b", 0x67, "step"),
            bytes.fromhex("72f6"),  # moveq #-10,d1
            ("L", "step"),
            bytes.fromhex("7400"),  # moveq #0,d2
            bytes.fromhex("1439") + QA_WARP_IDX.to_bytes(4, "big"),  # move.b idx,d2
            bytes.fromhex("d441"),  # add.w d1,d2
            ("b", 0x6C, "nn"),  # bge
            bytes.fromhex("0642") + n.to_bytes(2, "big"),  # addi.w #N,d2
            ("L", "nn"),
            bytes.fromhex("0c42") + n.to_bytes(2, "big"),  # cmpi.w #N,d2
            ("b", 0x6D, "ok"),  # blt
            bytes.fromhex("0442") + n.to_bytes(2, "big"),  # subi.w #N,d2
            ("L", "ok"),
            bytes.fromhex("13c2") + QA_WARP_IDX.to_bytes(4, "big"),  # move.b d2,idx
            bytes.fromhex("43f900ff208c"),  # lea $FF208C.l,a1
            ("r", bytes.fromhex("45fa"), "tmpl"),  # lea tmpl(pc),a2
            bytes.fromhex("7621"),  # moveq #33,d3
            ("L", "cp"),
            bytes.fromhex("12da"),  # move.b (a2)+,(a1)+
            ("r", bytes.fromhex("51cb"), "cp"),  # dbra d3,cp
            ("r", bytes.fromhex("41fa"), "tab"),  # lea tab(pc),a0
            bytes.fromhex("e54a"),  # lsl.w #2,d2
            bytes.fromhex("d0c2"),  # adda.w d2,a0
            bytes.fromhex("33d800ff2098"),  # move.w (a0)+,$FF2098.l — 맵 id
            bytes.fromhex("13d800ff208d"),  # move.b (a0)+,$FF208D.l — 도착 x
            bytes.fromhex("13d000ff208e"),  # move.b (a0),$FF208E.l — 도착 y
            bytes.fromhex("00390004 00ff1853".replace(" ", "")),  # ori.b #4,$FF1853 — 맵 이동 요청
            _SND,
            bytes.fromhex("4cdf070f"),  # movem.l (a7)+,d0-d3/a0-a2
            bytes.fromhex("4e75"),  # rts
            ("L", "tmpl"),
            tmpl,
            ("L", "tab"),
        ]
    )


# 워프 줄(`0x26E00`)은 제품 롬의 「기타 > 디버그」 메뉴에서도 쓴다(원판 줄은 막혀 있다 — 파란 글씨·소리만) → 조건 없이 굽는다
QA_WARP_TAB = _qa_warp_table()
QA_WARP = _qa_warp(len(QA_WARP_TAB) // 4)
QA_WARP_AT_TAB = QA_WARP_AT + len(QA_WARP)
assert QA_WARP_AT % 2 == 0 and len(QA_WARP) % 2 == 0, (hex(QA_WARP_AT), len(QA_WARP))
assert QA_WARP_AT + len(QA_WARP) + len(QA_WARP_TAB) <= ARCHIVE_TOP - 0x500
# 끝은 `0x26E42`(디버그 창을 닫고 d0=FF 로 돌아간다 — 원판 줄의 끝 `0x26E4C` 는 rts 뿐이라 창이 남는다)
_wj = (
    bytes.fromhex("4eb9")
    + QA_WARP_AT.to_bytes(4, "big")
    + bytes.fromhex("103c00ff")
    + bytes.fromhex("6000")
    + (0x26E42 - (WARP_SITE + 0xC)).to_bytes(2, "big")
)
QA_WARP_PATCH = _wj + bytes.fromhex("4e71") * ((WARP_OLD_LEN - len(_wj)) // 2)
QA_JMP = lambda at: bytes.fromhex("4ef9") + at.to_bytes(4, "big") + bytes.fromhex("4e71") * 4  # noqa: E731

# 대사 보기(디버그 롬만) — 램 우편함 `$FFE800`(스트림 램 주소 .l)·`$FFE804`(창 종류 a5 .w)에 값을 쓰면, 필드 메인 루프의 입력 읽기
# (`$16B0: jsr $A64` — 4프레임마다 불린다)에서 엔진 메시지 함수(`movea.l $200.w,a6 / jsr (a6)` — 씬 모듈이 NPC 대사를 부르는
# 그 꼴)를 불러 대사를 창에 띄운다. 끝나면 `$FFE806` 에 1 을 쓴다(하네스가 읽는다). 걸어가 말 걸기 없이 씬 모듈 안 모든 스트림을
# 실제 창에 띄우려는 것(헤드리스 `gpgx_msgview.py`). 걸음 판정(`$22FD8`)·플레이어 갱신(`$226D4`)에 먼저 걸었으나 실내·정지 중엔 안 불려 옮겼다(카운터 스텁으로 열 자리를 재서 골랐다).
DEBUG_VIEW_SITE = 0x16B0
DEBUG_VIEW_AT = ARCHIVE_TOP - 0xC0
DEBUG_VIEW_BOX = 0xFFE800
_BOX = DEBUG_VIEW_BOX.to_bytes(4, "big")
_BOX5 = (DEBUG_VIEW_BOX + 4).to_bytes(4, "big")
_VIEW_BODY = (
    bytes.fromhex("48e7fffe")  # movem.l d0-d7/a0-a6,-(a7)
    + bytes.fromhex("2279")
    + _BOX  # movea.l $FFE800,a1
    + bytes.fromhex("3a79")
    + _BOX5  # movea.w $FFE804,a5
    + bytes.fromhex("42b9")
    + _BOX  # clr.l $FFE800
    + bytes.fromhex("2c780200")  # movea.l $200.w,a6
    + bytes.fromhex("4e96")  # jsr (a6)
    + bytes.fromhex("13fc000100ffe806")  # move.b #1,$FFE806 — 「끝났다」 표식
    + bytes.fromhex("4cdf7fff")  # movem.l (a7)+,d0-d7/a0-a6
)
DEBUG_VIEW_STUB = (
    bytes.fromhex("4eb900000a64")  # jsr $A64.l — 덮어쓴 원래 명령(d0 = 패드)
    + bytes.fromhex("0c390062")
    + bytes.fromhex("00ff01b2")  # cmpi.b #$62,$FF01B2
    + bytes.fromhex("66")
    + bytes([6 + 2 + len(_VIEW_BODY)])  # bne.s 끝
    + bytes.fromhex("4ab9")
    + _BOX  # tst.l $FFE800
    + bytes.fromhex("67")
    + bytes([len(_VIEW_BODY)])  # beq.s 끝
    + _VIEW_BODY
    + bytes.fromhex("4e75")  # rts
)
DEBUG_VIEW_PATCH = bytes.fromhex("4eb9") + DEBUG_VIEW_AT.to_bytes(
    4, "big"
)  # jsr 스텁 (6B, 원래와 같은 길이)
DEBUG_SKIP_PATCH = (
    bytes.fromhex("4ef9") + DEBUG_SKIP_STUB_AT.to_bytes(4, "big") + bytes.fromhex("4e71") * 3
)  # 6B + nop×3 = 12B


# 🔴 필드 시스템 메뉴 「기타」 안 「디버그」 항목(마스터 11-26 「디버그를 시스템메뉴에 넣어줘」 — 옛 숨은 키 Start+A+B 1초를 대체): 「전투설정」 바로 아래.
# 「기타」 창 서술자(`0x289D4`, 0x48B)는 뒤에 이웃 서술자(`0x28A1C`)가 붙어 있어 한 항목(3B)을 못 늘린다 → 꼬리 빈 자리로 **이사**(`lea $289D4` → 새 자리, 복사 길이 0x48→0x4B).
# 바뀐 곳: 높이 +0x10 · 열 수(+0xC·+0xD) 5→6 · 목록 개수(+0x34) 5→6 · 항목 `13 07 0D`(라벨 0x13 = 원판 미사용 「ＶＩＥＷ」 자리 → 「디버그」) 를 **삭제(0x0D) 뒤 맨 끝에**(마스터 11-27 「없던 게 추가됐으니 맨 아래」).
# 분기(`0x2609C addi.b #$A,d0 / bra.w` 8B → jmp 스텁): 항목 5(디버그, 맨 끝) = 디버그 플래그($FF01B2)를 0x62 로 켜고 「기타」 창을 닫은 뒤 원판 디버그 시스템 메뉴(`0x26CB8` — 원판 숨은 암호 Start,Start,X,Y,Z 가 여는 SAVE·LOAD·워프·요슈아·경험치UP 창)를 부르고 메뉴를 닫는다(d0=0xFE);
# 항목 0~4(삭제 포함)는 원판 인덱스 그대로 원판 분기를 탄다.
MENU_DESC_OLD_AT = 0x289D4
MENU_DESC_LEN = 0x48
MENU_DESC_COPY_SITE = 0x26050  # `move.l #$48,d0` 의 즉치(4B)
MENU_DESC_LEA_SITE = 0x26044  # `lea.l $289D4.l,a0` 의 주소(4B)
MENU_DISP_SITE = 0x2609C
MENU_DISP_OLD = bytes.fromhex("0600000a60000006")  # addi.b #$a,d0 / bra.w $260a8
MENU_DISP_RET = 0x260A8


def _menu_debug_stub(at: int) -> bytes:
    """기타 메뉴 분기 스텁(d0 = 고른 인덱스)과 새 창 서술자를 이어 붙인다 — 서술자는 스텁 바로 뒤(`at + len(stub)`).

    디버그(5) = 디버그 플래그를 켜고 「기타」 창을 닫은 뒤 **원판 디버그 시스템 메뉴**(`0x26CB8`, 고아 코드 — 부르는 곳이 롬에 없다)를 돌린다.
    그 메뉴는 고른 줄의 코드를 돌려주는 꼴이라(SAVE=0A · LOAD=0B · 취소=FF · **경험치UP=1C**) 원판 부름 쪽이 하던 일을 여기서 한다:
    1C 면 파티 목록 창(`0x27230`, 고르면 `0x27328` 이 레벨 +1·능력치) 을 열고 끝나면 다시 디버그 메뉴로, 취소(FF)는 시스템 메뉴로(FE),
    SAVE·LOAD 는 그 코드를 그대로 돌려 원판 처리에 맡긴다. 0~4 는 원판 인덱스 그대로 원판 분기를 탄다.
    """
    stub = _asm(
        [
            bytes.fromhex("0c000005"),  # cmpi.b #5,d0 — 디버그는 맨 끝(마스터 11-27)
            ("b", 0x66, "other"),  # bne
            bytes.fromhex(
                "0c390062 00ff01b2".replace(" ", "")
            ),  # cmpi.b #$62,$FF01B2 — 처음 여는 거라면
            ("b", 0x67, "inited"),
            bytes.fromhex("4239")
            + _ENC,  # clr.b — 토글·아이템 위치 램을 0 으로(전원 직후 램 값을 믿지 않는다)
            bytes.fromhex("4239") + _MOVE,
            bytes.fromhex("4239") + QA_ITEMPOS.to_bytes(4, "big"),
            bytes.fromhex("4239") + _WALLF,
            ("L", "inited"),
            bytes.fromhex("13fc006200ff01b2"),  # move.b #$62,$FF01B2 — 디버그 켬
            bytes.fromhex("43f900fffe82"),  # lea.l $FFFE82.l,a1 — 기타 창
            bytes.fromhex("4eb90002835a"),  # jsr $2835a.l — 기타 창 닫기
            ("L", "loop"),
            bytes.fromhex("7013"),  # moveq #$13,d0 — 제목 상자 「디버그」(시스템·전투설정 창처럼 왼쪽 제목 상자)
            bytes.fromhex("4eb900027490"),  # jsr $27490.l
            bytes.fromhex(
                "4eb900026cb8"
            ),  # jsr $26cb8.l — 원판 디버그 시스템 메뉴 → d0 = 고른 줄의 코드
            bytes.fromhex("0c00001c"),  # cmpi.b #$1c,d0 — 경험치UP
            ("b", 0x66, "done"),
            bytes.fromhex("4eb900027230"),  # jsr $27230.l — 파티 레벨업 창(원판 고아 코드)
            _HUD_REFRESH,  # 레벨·HP 가 바로 HUD 에 반영되게
            ("b", 0x60, "loop"),
            ("L", "done"),
            bytes.fromhex(
                "08390002 00ff1853".replace(" ", "")
            ),  # btst #2,$FF1853 — 워프 요청이면 메뉴 전부 닫는다(FF 그대로)
            ("b", 0x66, "ret"),
            bytes.fromhex("0c0000ff"),  # cmpi.b #$ff,d0 — 취소
            ("b", 0x66, "ret"),
            bytes.fromhex("4eb9000275d2"),  # jsr $275D2.l — 제목 상자 지움(원판 설정 창 취소 길과 같다)
            bytes.fromhex("4eb90002603e"),  # jsr $2603E.l — 취소: 기타 창을 다시 열어(커서는 디버그 줄) 시스템·전투설정처럼 기타 메뉴가 유지된다
            bytes.fromhex("4e75"),  # rts — 새 기타 창이 이미 정리까지 하고 코드를 돌려준다
            ("L", "ret"),
            bytes.fromhex("4eb9000275d2"),  # jsr $275D2.l — 제목 상자 지움
            bytes.fromhex("4eb9000275a2"),  # jsr $275a2.l — 창 닫은 뒤 정리(원래 0x260AC 와 같다)
            bytes.fromhex("4e75"),  # rts
            ("L", "other"),
            bytes.fromhex("0600000a"),  # addi.b #$a,d0
            bytes.fromhex("4ef9") + MENU_DISP_RET.to_bytes(4, "big"),  # jmp $260a8
        ]
    )
    return stub


# 디버그 창(원판 `0x26CB8`) 줄 — 마스터 11-27 우선순위 ① 전투 무시 · 벽 뚫기 · 워프 → 새 줄(만남 켬/끔 · 통과 켬/끔) + 워프(QA 워프) + 경험치UP(원판).
# 원판은 이 창을 줄 6개로 그렸다(상태 없음·SAVE·LOAD·워프·요슈아·경험치UP — 워프는 막혀 있고 요슈아는 「요슈아의 눈」 사용 연출).
# 그래서 서술자를 꼬리에 새로 두고(줄 4) · 줄 고름 분기(`0x26D68`)와 줄 라벨 갱신(`0x26F80`)을 우리 스텁으로 돌린다.
# 라벨 칸(0x286A8 + 번호×10, 8B)은 디버그 전용인 번호만 쓴다 — 22 `조우 켬` · 23 `조우 끔` · 24 `통과 끔` · 16 `통과 켬` · 14 워프 · 18 경험치UP.
# 기타 메뉴 스텁·서술자·디버그 창 조각은 워프 표 바로 뒤(QA 핫키 자리 앞까지 비어 있다)에 둔다
MENU_AT = QA_WARP_AT + len(QA_WARP) + len(QA_WARP_TAB)
DBG_DESC_SRC = 0x28D58
DBG_DESC_LEN = 0x4C
DBG_LEA_SITE = 0x26CBE  # `lea.l $28d58.l,a0` 의 주소(4B)
DBG_FLAG_ROWS_SITE = 0x26CE2  # `bne.w $26cfe`(디버그 플래그 0x62 면 줄 6 로 늘리는 자리를 건너뜀) → bra.w — 줄 수는 서술자가 정한다
DBG_PICK_SITE = 0x26D68  # `cmpi.b #0,d0 / bne.w $26de2` 8B → 우리 분기
DBG_LABEL_SITE = 0x26F80  # 줄 라벨 갱신 루틴 첫 6B
_SND_RAW = bytes.fromhex("13fc001b00ff2024")  # move.b #$1b,$FF2024 (소리)


# 디버그 창 라벨 — 원판 라벨 표(0x28674 단어 표 + 0x286A8 8B 칸 ×25)를 꼬리로 이사해 번호 1~10 칸을 우리 라벨로 쓴다
# 줄 라벨 — 원판 표는 번호×10B 칸(글 8B+00 00)이라 전각 값(ＯＮ/ＯＦＦ)까지 붙인 16B 글은 **번호 두 칸**(20B)을 이어 쓴다(MD II 와 같은 방식, 11-27 실측: 글 읽기는 00 까지,
# 타일 번호 단어는 번호 n·n+1 이 이어져(+8 타일) 두 칸이 한 라벨의 타일이 된다). 그래서 넓은 라벨은 짝 번호(1·2, 3·4, 5·6, 10·11, 12·13, 14·15, 18·19)만 쓴다 — 7~9 는 타일 번호가 어긋나 못 쓴다.
DBG_VALUE_COL = 15  # 이름 칸(바이트) — 뒤에 값 6B 가 같은 자리에 서서 ＯＦＦ 끝이 창 안쪽 오른쪽 끝에 붙는다(11-27 마스터 「OFF 를 오른쪽으로」). 글 21B 라 번호 세 칸(30B)을 이어 쓴다
_VOFF = "ＯＦＦ"
_VON = "ＯＮ　"
DBG_WIDE = {  # 번호(세 칸) → (이름, 값) — 끔 라벨 · 켬 라벨. 타일 번호 단어가 이어지는 번호 묶음(1~7 · 10~23)만 쓴다
    1: ("고속이동", _VOFF),
    6: ("고속이동", _VON),
    10: ("벽통과", _VOFF),
    13: ("벽통과", _VON),
    16: ("전투없음", _VOFF),
    19: ("전투없음", _VON),
}
DBG_TILE_BASE = {1: 0x32, 6: 0x32, 10: 0x7A, 13: 0x7A, 16: 0x92, 19: 0x92, 4: 0xAA, 22: 0xB4}  # 라벨 번호 → 타일 자리(세 칸 24 · 두 칸 16) — 켬·끔은 같은 자리
DBG_LABELS: dict[int, str] = {}  # 8B 안 라벨(없음)
DBG_WIDE_TEXT = {4: "레벨 ＵＰ", 22: "소지금 1만"}  # 글만 있는 라벨(두 칸 = 타일 16개). 번호 7·8·9·24·25 는 실화면에서 비거나 앞 네 칸이 잘려(「소지금」→「금」, 11-27) 안 쓴다
DBG_WIDTH = 0x90  # 창 폭(원판 0x50 — 시스템·전투설정 창과 같은 0x90) — 라벨 16B 가 들어가고 긴 값(ＯＦＦ)이 오른쪽 안쪽 끝에 붙게(11-27 마스터 「OFF 도 오른쪽에 붙게」)
DBG_TBL_SRC = 0x28674  # 서술자 +0x30 이 가리키는 표(단어 26 = 0x34B) 바로 뒤에 8B+00 00 칸이 번호순으로 이어진다
DBG_TBL_HEAD = 0x34


def _debug_pick_stub() -> bytes:
    """d0 = 고른 줄(0 고속이동 · 1 벽통과 · 2 전투없음 · 3 레벨 UP · 4 소지금). 워프·아이템 줄은 목록 UI 가 생길 때까지 뺐다(마스터 11-27 「목록 없이 번호로 조절하는 건 의미 없다」). 토글·지급은 창을 다시 그린다."""
    return _asm(
        [
            bytes.fromhex("4a00"),  # tst.b d0
            ("b", 0x67, "t0"),
            bytes.fromhex("0c000001"),
            ("b", 0x67, "t1"),
            bytes.fromhex("0c000002"),
            ("b", 0x67, "t2"),
            bytes.fromhex("0c000003"),
            ("b", 0x67, "exp"),
            bytes.fromhex("0c000004"),
            ("b", 0x67, "gold"),
            ("b", 0x60, "again"),
            ("L", "gold"),
            ("r", bytes.fromhex("4eba"), "goldfn"),
            ("b", 0x60, "again"),
            ("L", "t0"),
            bytes.fromhex("0a390001") + _MOVE,  # 고속이동
            ("b", 0x60, "again"),
            ("L", "t1"),
            bytes.fromhex("0a390001") + _WALLF,  # 벽통과
            ("b", 0x60, "again"),
            ("L", "t2"),
            bytes.fromhex("0a390001") + _ENC,  # 전투없음
            ("L", "again"),
            _SND_RAW,
            bytes.fromhex("4ef900026cb8"),  # jmp $26CB8 — 창을 다시 그린다(깜빡임 없는 값 갱신은 줄 그리기 루틴 해독 뒤 — 시험에서 라벨만 다시 그리기는 안 먹었다)
            ("L", "exp"),
            bytes.fromhex("103c001c"),  # move.b #$1c,d0 — 경험치UP 코드(스텁이 파티 창을 연다)
            bytes.fromhex("4ef900026e42"),  # jmp $26E42 — 창을 닫고 d0 로 돌아간다
            ("L", "goldfn"),
            _debug_gold(),
        ]
    )


def _hud_refresh() -> bytes:
    """필드 HUD(파티 Lv·HP · 소지금 G)를 바로 다시 그린다(마스터 11-27). 창 시스템 상태 블록($FF1FF0~0x34B)을 스택에 백업했다 돌려놓는다 —
    HUD 루틴이 같은 버퍼·타일 시작을 써서, 안 돌려놓으면 열려 있는 디버그 창의 라벨 타일이 HUD 쪽에 깨져 올라간다."""
    return _asm(
        [
            bytes.fromhex("48e780e0"),  # movem.l d0/a0-a2,-(a7)
            bytes.fromhex("41f900ff1ff0"),  # lea $FF1FF0.l,a0
            bytes.fromhex("9ffc00000034"),  # suba.l #$34,a7 — 백업은 스택에(램 $FFC6D0~ 는 창 타일 버퍼라 못 쓴다)
            bytes.fromhex("224f"),  # movea.l a7,a1
            bytes.fromhex("303c0033"),  # move.w #$33,d0
            ("L", "s"),
            bytes.fromhex("12d8"),  # move.b (a0)+,(a1)+
            ("r", bytes.fromhex("51c8"), "s"),
            bytes.fromhex("45f900ff1fbc"),  # lea $FF1FBC.l,a2 — 필드 HUD 상태
            bytes.fromhex("157c0000002f"),  # move.b #0,$2f(a2)
            bytes.fromhex("4eb90001d946"),  # jsr $1D946 — 파티 창(Lv·HP·MP) 다시 그리기
            bytes.fromhex("4eb90001f072"),  # jsr $1F072 — 소지금(G) 창 다시 그리기
            bytes.fromhex("204f"),  # movea.l a7,a0
            bytes.fromhex("43f900ff1ff0"),  # lea $FF1FF0.l,a1
            bytes.fromhex("303c0033"),
            ("L", "r"),
            bytes.fromhex("12d8"),
            ("r", bytes.fromhex("51c8"), "r"),
            bytes.fromhex("dffc00000034"),  # adda.l #$34,a7
            bytes.fromhex("4cdf0701"),  # movem.l (a7)+,d0/a0-a2
        ]
    )


_HUD_REFRESH = _hud_refresh()
LVHUD = bytes.fromhex("4cdf7fff") + _HUD_REFRESH + bytes.fromhex("4e75")  # 복원 → HUD 다시 그리기 → rts
LVHUD_PATCH = bytes.fromhex("4ef9") + LVHUD_AT.to_bytes(4, "big")
assert LVHUD_AT + len(LVHUD) <= ARCHIVE_TOP - 0x280, hex(LVHUD_AT + len(LVHUD))


def _debug_gold() -> bytes:
    """소지금 +10000(상한 999999)."""
    return _asm(
        [
            bytes.fromhex("2f01"),  # move.l d1,-(a7)
            bytes.fromhex("223900ff1b2c"),  # move.l $FF1B2C.l,d1
            bytes.fromhex("068100002710"),  # addi.l #10000,d1
            bytes.fromhex("0c81000f423f"),  # cmpi.l #999999,d1
            ("b", 0x63, "g"),  # bls
            bytes.fromhex("223c000f423f"),  # move.l #999999,d1
            ("L", "g"),
            bytes.fromhex("23c100ff1b2c"),  # move.l d1,$FF1B2C.l
            _HUD_REFRESH,
            bytes.fromhex("221f"),  # move.l (a7)+,d1
            bytes.fromhex("4e75"),  # rts
        ]
    )


def _debug_item() -> bytes:
    """아이템 하나(최강 장비 → 소모품 → 나머지 id 순, 가방 빈 칸에 이어서 — QA 핫키와 같다)."""
    return _asm(
        [
            bytes.fromhex("48e7700c"),  # movem.l d1-d3/a0-a1,-(a7)
            bytes.fromhex("41f900ff1b10"),  # lea $FF1B10.l,a0 — 가방 28칸
            ("r", bytes.fromhex("43fa"), "list"),  # lea list(pc),a1
            bytes.fromhex("7600"),  # moveq #0,d3
            bytes.fromhex("1639") + QA_ITEMPOS.to_bytes(4, "big"),  # move.b pos,d3
            bytes.fromhex("741b"),  # moveq #27,d2
            ("L", "nextid"),
            bytes.fromhex("12313000"),  # move.b (a1,d3.w),d1
            ("b", 0x67, "wrap"),  # 0 = 목록 끝
            ("L", "findslot"),
            bytes.fromhex("4a18"),  # tst.b (a0)+
            ("b", 0x67, "put"),
            ("r", bytes.fromhex("51ca"), "findslot"),  # dbra d2,findslot
            ("b", 0x60, "save"),  # 가방이 찼다
            ("L", "put"),
            bytes.fromhex("1141ffff"),  # move.b d1,-1(a0)
            bytes.fromhex("5203"),  # addq.b #1,d3
            ("b", 0x60, "save"),
            ("L", "wrap"),
            bytes.fromhex("7600"),  # moveq #0,d3 — 한 바퀴
            ("L", "save"),
            bytes.fromhex("13c3") + QA_ITEMPOS.to_bytes(4, "big"),  # move.b d3,pos
            bytes.fromhex("4cdf300e"),  # movem.l (a7)+,d1-d3/a0-a1
            bytes.fromhex("4e75"),  # rts
            ("L", "list"),
            QA_ITEMS,
        ]
    )


def _debug_label_stub() -> bytes:
    """줄 라벨 갱신(a1 = 창 서술자): 토글 상태에 맞는 라벨 번호를 줄 0~2 에 쓴다(끔 번호 · 켬 번호)."""

    def sel(off: int, flag: bytes, id_off: int, id_on: int, lab: str) -> list:
        return [
            bytes.fromhex("1b7c") + bytes([0, id_off]) + off.to_bytes(2, "big"),
            bytes.fromhex("4a39") + flag,
            ("b", 0x67, lab),
            bytes.fromhex("1b7c") + bytes([0, id_on]) + off.to_bytes(2, "big"),
            ("L", lab),
        ]

    return _asm(
        [
            bytes.fromhex("30290010"),  # move.w $10(a1),d0
            bytes.fromhex("4bf10010"),  # lea.l $10(a1,d0.w),a5
            *sel(7, _MOVE, 1, 6, "a"),
            *sel(0xA, _WALLF, 10, 13, "b"),
            *sel(0xD, _ENC, 16, 19, "c"),
            bytes.fromhex("4e75"),  # rts
        ]
    )


def _debug_desc(orig: bytes, tbl_at: int) -> bytes:
    d = bytearray(orig[DBG_DESC_SRC : DBG_DESC_SRC + DBG_DESC_LEN])
    old = bytes.fromhex("10070d09070d0a070d0e070d0f070d12070d")
    i = bytes(d).find(old)
    assert i == 0x37, bytes(d).hex()
    ids = [1, 10, 16, 4, 22]  # 줄 0~4 의 라벨 번호(켜고 끄는 셋 · 레벨 UP · 소지금 1만)
    rows = b"".join(bytes([k, 7, 13]) for k in ids)
    n = len(ids)
    # 서술자 안에 목록이 18B 뿐이라 더 긴 목록은 뒤(0x49~)로 이어진다 — 길이를 늘려 돌려준다
    out = bytearray(d[:i]) + bytearray(rows) + bytearray(d[i + len(old) :])
    assert out[6:8] == bytes.fromhex("0060") and out[12] == out[13] == 5, bytes(out[:16]).hex()
    out[6:8] = (16 * n + 16).to_bytes(2, "big")  # 높이 = 16×줄 + 16
    out[12] = out[13] = n
    assert out[i - 3] == 6, bytes(out[i - 4 : i]).hex()
    out[i - 3] = n  # 목록 개수(+0x34)
    out[0x30:0x34] = tbl_at.to_bytes(4, "big")  # 라벨 표(이사한 것)
    out[0:2] = (0x50).to_bytes(2, "big")  # 위치 — 시스템·전투설정 창과 같은 자리(x 0x50 · y 0x38)
    out[2:4] = (0x38).to_bytes(2, "big")
    out[4:6] = DBG_WIDTH.to_bytes(2, "big")  # 창 폭
    out[0x28] = DBG_WIDTH - 12  # 커서 틀 폭 = 창 폭 − 12 — 줄 전체를 감싼다(MD II 실측, 시스템 창 0x90→0x84)
    return bytes(out)


def _debug_label_table(rom, cs) -> bytes:
    """라벨 표를 꼬리로 이사한다 — 서술자 +0x30 이 표(단어 26 = 타일 번호 · 바로 뒤 8B+00 00 칸)를 가리킨다. 칸 주소는 표 머리 + 0x34 + 번호×10 으로 굳어 있고
    단어는 번호 0~25 만 있어서, 우리 창은 번호 1~10 의 칸을 우리 라벨로 바꿔 쓴다(이 표는 우리 창만 쓴다 — 원판 창은 원판 표 그대로)."""
    src = bytes(rom.buf[DBG_TBL_SRC : DBG_TBL_SRC + DBG_TBL_HEAD + 25 * 10])
    out = bytearray(src[:DBG_TBL_HEAD]) + bytearray(b"\x20" * 8 + b"\x00\x00") * 26
    # 라벨 번호는 글 칸(표 안 10B 칸 — 글이 칸을 넘어 이어 쓴다)을 가리키는 손잡이일 뿐이고, 타일 자리(단어 표)는 우리가 따로 정한다: 켬·끔 라벨은 **같은 타일 자리**를
    # 쓴다(토글하면 창을 통째로 다시 그린다 — 둘이 동시에 안 보인다). 실화면에서 앞 네 칸이 지워지거나(번호 24·25) 통째로 비던(번호 7) 원래 불규칙 자리는 안 쓰고,
    # 실화면에서 되던 구간(0x32~0x49 · 0x7A~0xE9) 안에서만 고른다(11-27).
    for h, base in DBG_TILE_BASE.items():
        out[2 * h : 2 * h + 2] = base.to_bytes(2, "big")
    for k, text in DBG_LABELS.items():
        b = cs.encode(text)
        assert len(b) <= 8, (text, len(b))
        o = DBG_TBL_HEAD + 10 * k
        out[o : o + 10] = b + b"\x20" * (8 - len(b)) + b"\x00\x00"
    wide = {k: cs.encode(nm) + b"\x20" * (DBG_VALUE_COL - len(cs.encode(nm))) + cs.encode(v) for k, (nm, v) in DBG_WIDE.items()}
    for k, b in wide.items():  # 세 칸 = 타일 24개 — 그 뒤 번호의 타일을 덮지 않게 24B 로 끊는다
        assert len(b) <= 24, (k, len(b))
        o = DBG_TBL_HEAD + 10 * k
        out[o : o + 30] = b + b"\x20" * (24 - len(b)) + b"\x00" * 6
    for k, t in DBG_WIDE_TEXT.items():  # 두 칸 = 타일 16개
        b = cs.encode(t)
        assert len(b) <= 16, (k, len(b))
        o = DBG_TBL_HEAD + 10 * k
        out[o : o + 20] = b + b"\x20" * (16 - len(b)) + b"\x00" * 4
    return bytes(out)


def _menu_debug_rows(rom, cs) -> None:
    """꼬리 빈 자리(기타 메뉴 스텁·서술자 뒤)에 디버그 창 서술자·분기·라벨 스텁·라벨 표를 두고 원판 자리를 돌린다."""
    at = MENU_AT + len(_menu_debug_stub(MENU_AT)) + MENU_DESC_LEN + 3
    if at % 2:
        at += 1
    lab = _debug_label_stub()
    pick = _debug_pick_stub()
    tbl = _debug_label_table(rom, cs)
    desc_at = at
    pick_at = desc_at + DBG_DESC_LEN + 16
    lab_at = pick_at + len(pick)
    tbl_at = lab_at + len(lab)
    tbl_at += tbl_at % 2
    desc = _debug_desc(bytes(rom.buf), tbl_at)
    assert len(desc) <= pick_at - desc_at, len(desc)
    end = tbl_at + len(tbl)
    assert end <= QA_SPEED_AT, (hex(end), hex(QA_SPEED_AT))
    if set(rom.buf[desc_at:end]) != {0xFF}:
        raise SystemExit("디버그 창: 꼬리 빈 자리가 비어 있지 않다")
    rom.allowed["debug-rows"] = (desc_at, end)
    rom.write(
        "debug-rows",
        desc_at,
        desc.ljust(pick_at - desc_at, b"\xff")
        + pick
        + lab
        + b"\xff" * (tbl_at - lab_at - len(lab))
        + tbl,
    )
    for lbl, site, old, new in (
        ("debug-lea", DBG_LEA_SITE, DBG_DESC_SRC.to_bytes(4, "big"), desc_at.to_bytes(4, "big")),
        (
            "debug-flagrows",
            DBG_FLAG_ROWS_SITE,
            bytes.fromhex("6600001a"),
            bytes.fromhex("6000001a"),
        ),
        (
            "debug-pick",
            DBG_PICK_SITE,
            bytes.fromhex("0c00000066000074"),
            bytes.fromhex("4ef9") + pick_at.to_bytes(4, "big") + bytes.fromhex("4e71"),
        ),
        (
            "debug-label",
            DBG_LABEL_SITE,
            bytes.fromhex("302900104bf1"),
            bytes.fromhex("4ef9") + lab_at.to_bytes(4, "big"),
        ),
        ("debug-exp-col", 0x27312, bytes.fromhex("4eb90001e878"), bytes.fromhex("4e714e714e71")),  # 파티 창의 경험치 숫자 열을 안 그린다
        ("debug-copylen", 0x26CCA, DBG_DESC_LEN.to_bytes(4, "big"), len(desc).to_bytes(4, "big")),
    ):
        if bytes(rom.buf[site : site + len(old)]) != old:
            raise SystemExit(f"{lbl}: {site:#x} 의 원본 명령이 다르다")
        rom.allowed[lbl] = (site, site + len(new))
        rom.write(lbl, site, new)
    # 워프 표·스텁(QA 워프와 같다) + 조우 끄기·이동 보조(고속+벽 통과) — 디버그 플래그($FF01B2=0x62)를 연 뒤에만 동작한다
    wb = QA_WARP + QA_WARP_TAB
    for lbl, at2, body in (
        ("debug-warp", QA_WARP_AT, wb),
        ("debug-speed", QA_SPEED_AT, QA_SPEED),
        ("debug-wall", QA_WALL_AT, QA_WALL),
        ("debug-cam", QA_CAM_AT, QA_CAM),
        ("debug-pat", QA_PAT_AT, QA_PAT),
        ("debug-lvhud", LVHUD_AT, LVHUD),
    ):
        if set(rom.buf[at2 : at2 + len(body)]) != {0xFF}:
            raise SystemExit(f"{lbl}: 꼬리 빈 자리({at2:#x})가 비어 있지 않다")
        rom.allowed[lbl] = (at2, at2 + len(body))
        rom.write(lbl, at2, body)
    for lbl, site, old, new in (
        ("debug-speed-site", QA_SPEED_SITE, QA_SPEED_OLD, QA_JMP(QA_SPEED_AT)),
        ("debug-wall-site", QA_WALL_SITE, QA_WALL_OLD, QA_JMP(QA_WALL_AT)),
        ("debug-cam-site", QA_CAM_SITE, QA_CAM_OLD, QA_CAM_PATCH),
        ("debug-pat-site", QA_PAT_SITE, QA_PAT_OLD, QA_PAT_PATCH),
        ("debug-skip-site", DEBUG_SKIP_SITE, None, DEBUG_SKIP_PATCH),
        ("debug-lvhud-site", LVHUD_SITE, LVHUD_OLD, LVHUD_PATCH),
    ):
        if old is not None and bytes(rom.buf[site : site + len(old)]) != old:
            raise SystemExit(f"{lbl}: {site:#x} 의 원본 명령이 다르다")
        rom.allowed[lbl] = (site, site + len(new))
        rom.write(lbl, site, new)
    rom.allowed["debug-skip-stub"] = (DEBUG_SKIP_STUB_AT, DEBUG_SKIP_STUB_AT + len(DEBUG_SKIP_STUB))
    rom.write("debug-skip-stub", DEBUG_SKIP_STUB_AT, DEBUG_SKIP_STUB)


def _menu_desc(orig: bytes) -> bytes:
    d = bytearray(orig[MENU_DESC_OLD_AT : MENU_DESC_OLD_AT + MENU_DESC_LEN])
    assert d[7] == 0x60 and d[12] == d[13] == 5 and d[52] == 5, d[:56].hex()
    assert bytes(d[55:70]) == bytes.fromhex("09070d0a070d0b070d0c070d0d070d"), d[55:70].hex()
    d[7] = 0x70
    d[12] = d[13] = 6
    d[52] = 6
    lst = bytes.fromhex(
        "09070d0a070d0b070d0c070d0d070d" + "13070d"
    )  # 삭제(0d) 뒤 맨 끝에 디버그(13)
    out = bytes(d[:55]) + lst + bytes(d[70:])
    assert len(out) == MENU_DESC_LEN + 3
    return out


# 필드 메뉴 주문 목록 줄(`$27640` 줄 만들기) — 주문 이름 버퍼(`$FF3450`)에서 **앞 공백을 건너뛰고 (10 − 공백 수)바이트를 그대로 복사**한다.
# 원판은 「이름 + 전각 레벨 2B」 길이가 늘 이 수와 같아 06 이 안 걸렸다. 우리 레벨 숫자(`spell_digit`)는 반각 1B + 06 이라 복사가 **06 까지 삼켜**
# 줄이 거기서 끝나 오른쪽 「10MP」 소모량이 통째로 사라졌다(10-24 짝 캡처 `burn-1024/menu-qa3/`에서 발견). ⇒ 복사 루프(`$276E0`, 6B)를
# 06 에서 멈추는 스텁 호출로 바꾼다(줄은 미리 공백으로 채워져 있어 나머지는 공백 그대로).
SPELL_LIST_SITE = 0x276E0
SPELL_LIST_OLD = bytes.fromhex("16dd538466fa")  # move.b (a5)+,(a3)+ / subq.l #1,d4 / bne.b
SPELL_LIST_AT = ARCHIVE_TOP - 0x180
SPELL_LIST_STUB = bytes.fromhex(
    "2f00"  # move.l d0,-(a7)
    "101d"  # 루프: move.b (a5)+,d0
    "0c000006"  # cmpi.b #6,d0
    "6706"  # beq.b 끝
    "16c0"  # move.b d0,(a3)+
    "5384"  # subq.l #1,d4
    "66f2"  # bne.b 루프
    "201f"  # 끝: move.l (a7)+,d0
    "4e75"  # rts
)
SPELL_LIST_PATCH = bytes.fromhex("4eb9") + SPELL_LIST_AT.to_bytes(4, "big")  # jsr 스텁 (6B)
# 시스템 메뉴 여섯째 행 「경험치UP」 숨기기 — `0x26CDA` 의 `cmpi.b #$62,$FF01B2 / bne.w` 를 무조건 건너뛰기로(원판에서도 확인 키가 무한 루프로 굳는다)
# 🔴 코드가 **즉치 워드**로 화면 글자를 붙이는 곳(11-07 MD II 알림 — 연속 2자 텍스트 스캔·문안 참조 어디에도 안 걸린다):
#  (1) 0x32BE 주문서 이름 「<주문 이름 8B>の書<06>」 — `34FC 82CC · 34FC 8F91 · 14BC 0006`(12B) → 「의 책<06>」(정본 「~의 책」, 공백 한 칸이 필요해 `24FC`(long 즉치)
#      + `34FC`(06 까지 한 워드) + NOP 로 같은 12B 에 넣는다. a2 는 짝수 자리에서 시작해 쓰기 폭이 모두 짝수 자리다)
#  (2) 0x262B8 저장 확인문 「N番目の」 — 번호 뒤 `番 目 の` 즉치 셋 → 「번째」+반각 공백(`14FC 0020` = move.b — 워드 0020 은 00 이 문자열 끝이라 못 쓴다)
SPELLBOOK_SITE = 0x32BE
SPELLBOOK_OLD = bytes.fromhex("34fc82cc34fc8f9114fc0006")
SPELLBOOK_PATCH = bytes.fromhex("24fc8c5d208c" + "34fc9d06" + "4e71")
SLOTNO_SITE = 0x262B8
SLOTNO_OLD = bytes.fromhex("34fc94d434fc96da34fc82cc")
SLOTNO_PATCH = bytes.fromhex("34fc8b8434fc8f8114fc0020")
MENU_ROW_SITE = 0x26CDA
EXPUP_SITE = 0x27258  # 경험치 목록 창을 그리는 `jsr $2A4C6.l` (6B)
EXPUP_OLD = bytes.fromhex("4eb90002a4c6")
EXPUP_AT = ARCHIVE_TOP - 0x280
EXPUP_STUB = bytes.fromhex("423900ff1af3") + bytes.fromhex(
    "4ef90002a4c6"
)  # clr.b $FF1AF3.l · jmp $2A4C6.l(꼬리 호출 — 원래 jsr 의 복귀를 그대로 쓴다)
EXPUP_PATCH = bytes.fromhex("4eb9") + EXPUP_AT.to_bytes(4, "big")
MENU_ROW_PATCH = bytes.fromhex("60000022")  # bra.w $26CFE

# 🔴 HUD 장 제목 가운데(마스터 11-08 「장 제목 전 기종 가운데」 — 원판도 틀보다 약 18px 왼쪽이었다): 제목 문자열(`$FF1B3C`, 30B 칸 — 세이브·카드 줄과 같은 바이트라 데이터로는 못 옮긴다)을
# **그리기 직전에** 가운데로 다시 놓는다. 그리기 호출(`0x2550E: bsr.w $2A654` + `rts`, 6B)을 스텁으로 — 스텁은 앞뒤 공백을 떼고(공백=0x20 1B=6px, 한글·전각 2B=12px)
# 글 폭(len B)의 가운데가 글 영역 가운데(틀 224px − 좌우 8px = 208px → 칸 안 104px = 17.33B)에 오도록 앞 공백 s' = (35−len)/2 B 로 스택 버퍼 30B 에 다시 쓴 뒤 같은 그리기를 부른다.
# 칸(30B)을 넘지 않게 s'+len ≤ 30 으로 자른다. 세이브에 든 옛 문자열도 같은 길이라 그대로 가운데로 온다.
# HUD 지명 칸(72px)의 글 가운데는 박스 안(227~316px) 가운데보다 5.5px 왼쪽이다 — 칸 원점이 박스 왼쪽 + 4px(실화면 엘아스타 글리프 150/150 일치로 x=231 확정, 11-08).
# 앞 공백을 한 바이트(6px) 늘려 오른쪽으로 민다(칸 안 여백은 모든 항목이 좌우 ≥1B 라 들어간다) → 쏠림 +0.5px.
PLACE_SHIFT_B = 1
TITLE_SITE = 0x2550E
TITLE_OLD = bytes.fromhex("610051444e75")
TITLE_AT = (
    ARCHIVE_TOP - 0x168
)  # 스텁이 띠 한글 내림 루프로 164B 가 돼 8B 앞당겼다(뒤는 DEBUG_VIEW_AT = -0xC0)


def _title_stub() -> bytes:
    prog: list = [
        bytes.fromhex("48e7f0b0"),  # movem.l d0-d3/a0/a2/a3,-(a7)
        bytes.fromhex("204b"),  # movea.l a3,a0 (원본 문자열)
        bytes.fromhex("4fefffdc"),  # lea -36(a7),a7 (버퍼)
        bytes.fromhex("244f"),  # movea.l a7,a2
        bytes.fromhex("701d"),  # moveq #29,d0
        ("L", "fill"),
        bytes.fromhex("14fc0020"),  # move.b #$20,(a2)+
        ("d", 0x51C8, "fill"),  # dbra d0,fill
        bytes.fromhex("421a421a"),  # clr.b (a2)+ x2 (끝 표식)
        bytes.fromhex("7200"),  # moveq #0,d1 (첫 비공백)
        ("L", "ls"),
        bytes.fromhex("0c3000201000"),  # cmpi.b #$20,(a0,d1.w)
        ("b", 0x66, "lf"),  # bne.s lf
        bytes.fromhex("5241"),  # addq.w #1,d1
        bytes.fromhex("0c41001e"),  # cmpi.w #30,d1
        ("b", 0x66, "ls"),  # bne.s ls
        ("L", "lf"),
        bytes.fromhex("741e"),  # moveq #30,d2 (끝 다음)
        ("L", "le"),
        bytes.fromhex("b441"),  # cmp.w d1,d2
        ("b", 0x67, "ef"),  # beq.s ef
        bytes.fromhex("0c30002020ff"),  # cmpi.b #$20,-1(a0,d2.w)
        ("b", 0x66, "ef"),  # bne.s ef
        bytes.fromhex("5342"),  # subq.w #1,d2
        ("b", 0x60, "le"),  # bra.s le
        ("L", "ef"),
        bytes.fromhex("3602"),  # move.w d2,d3
        bytes.fromhex("9641"),  # sub.w d1,d3 (len)
        ("b", 0x67, "go"),  # beq.s go — 빈 제목
        bytes.fromhex(
            "7023"
        ),  # moveq #35,d0 — (35−길이)>>1: 실화면 잉크 최근접(11-10: 34 는 홀수 길이 제목이 −4.5px 왼쪽으로 쏠렸다 — 1~4장 띠 반각 2칸 복원 뒤 재측정)
        bytes.fromhex("9043"),  # sub.w d3,d0
        bytes.fromhex("e240"),  # asr.w #1,d0
        ("b", 0x6C, "pos"),  # bge.s pos
        bytes.fromhex("7000"),  # moveq #0,d0
        ("L", "pos"),
        bytes.fromhex("3400"),  # move.w d0,d2
        bytes.fromhex("d443"),  # add.w d3,d2
        bytes.fromhex("0c42001e"),  # cmpi.w #30,d2
        ("b", 0x6F, "fit"),  # ble.s fit
        bytes.fromhex("701e"),  # moveq #30,d0
        bytes.fromhex("9043"),  # sub.w d3,d0
        ("L", "fit"),
        bytes.fromhex("45f70000"),  # lea 0(a7,d0.w),a2
        bytes.fromhex("d0c1"),  # adda.w d1,a0
        bytes.fromhex("5343"),  # subq.w #1,d3
        ("L", "cp"),
        bytes.fromhex("14d8"),  # move.b (a0)+,(a2)+
        ("d", 0x51CB, "cp"),  # dbra d3,cp
        ("L", "go"),
    ] + (
    [
        # 🔴 띠 전용 한글 — 한글(코드 0x8A~0x9F 리드)만 코드 +0x5800 로 바꿔 **한 행 내린 띠 글리프**를 그린다(숫자는 그대로, 마스터 11-09 「숫자는 그대로 두고
        # 한글만 한 칸 내리면」). 버퍼(30B)를 훑으며 리드가 0x81 이상이면 뒤 바이트를 건너뛴다.
        bytes.fromhex("244f"),  # movea.l a7,a2
        bytes.fromhex("41ea001e"),  # lea 30(a2),a0 (끝)
        ("L", "lp"),
        bytes.fromhex("b5c8"),  # cmpa.l a0,a2
        ("b", 0x64, "lx"),  # bcc.s lx
        bytes.fromhex("121a"),  # move.b (a2)+,d1
        bytes.fromhex("0c010081"),  # cmpi.b #$81,d1
        ("b", 0x65, "lp"),  # bcs.s lp (반각)
        bytes.fromhex("524a"),  # addq.l #1,a2 (뒤 바이트 건너뜀)
        bytes.fromhex("0c01008a"),  # cmpi.b #$8A,d1
        ("b", 0x65, "lp"),  # bcs.s lp
        bytes.fromhex("0c01009f"),  # cmpi.b #$9F,d1
        ("b", 0x62, "lp"),  # bhi.s lp
        bytes.fromhex("062a0058fffe"),  # addi.b #$58,-2(a2)
        ("b", 0x60, "lp"),  # bra.s lp
    ]
    if hangul.LOW_ROWS
    else []
) + [
        ("L", "lx"),
        bytes.fromhex("264f"),  # movea.l a7,a3
        bytes.fromhex("4eb90002a654"),  # jsr $2A654.l
        bytes.fromhex("4fef0024"),  # lea 36(a7),a7
        bytes.fromhex("4cdf0d0f"),  # movem.l (a7)+,d0-d3/a0/a2/a3
        bytes.fromhex("4e75"),  # rts
    ]
    pos, labels = 0, {}
    for it in prog:
        if isinstance(it, bytes):
            pos += len(it)
        elif it[0] == "L":
            labels[it[1]] = pos
        elif it[0] == "b":
            pos += 2
        else:
            pos += 4
    out, pos = b"", 0
    for it in prog:
        if isinstance(it, bytes):
            out += it
            pos += len(it)
        elif it[0] == "b":
            d = labels[it[2]] - (pos + 2)
            assert -128 <= d < 128 and d != 0, (it, d)
            out += bytes([it[1], d & 0xFF])
            pos += 2
        elif it[0] == "d":
            d = labels[it[2]] - (pos + 2)
            assert -32768 <= d < 0
            out += it[1].to_bytes(2, "big") + (d & 0xFFFF).to_bytes(2, "big")
            pos += 4
    return out


TITLE_STUB = _title_stub()
assert len(TITLE_STUB) <= 0xA8, len(TITLE_STUB)
TITLE_PATCH = bytes.fromhex("4ef9") + TITLE_AT.to_bytes(
    4, "big"
)  # jmp 스텁 (6B — bsr.w + rts 자리)


class Rom:
    """쓰기 통로 하나 — 허용 구간(라벨) 밖은 거부."""

    ALLOWED: ClassVar[dict[str, tuple[int, int]]] = {
        "script-table": (0x134FA0, 0x134FA0 + 225 * 4),
        "battle-table": (battle.ARCHIVE, battle.ARCHIVE + battle.COUNT * 4),
        "battle": (BATTLE_LO, BATTLE_HI),
        "script": (SCRIPT_LO, SCRIPT_HI),
        "tail": (TAIL_LO, ARCHIVE_TOP),
        "font-tail": (ARCHIVE_TOP, ARCHIVE_TOP + FONT_RESERVE),
        "josa-code": (TAIL_HI - JOSA_RESERVE, TAIL_HI),
        "josa-tramp": (josa.DEAD_HANDLER, josa.DEAD_HANDLER + 12),
        "josa-name-hook": (josa.NAME_FN_PATCH, josa.NAME_FN_PATCH + 6),
        "josa-mon-hook": (josa.NAME_MON_PATCH, josa.NAME_MON_PATCH + 6),
        "josa-act-hook": (josa.NAME_ACT_PATCH, josa.NAME_ACT_PATCH + 6),
        "wrap-code": (TAIL_HI - JOSA_RESERVE - WRAP_RESERVE, TAIL_HI - JOSA_RESERVE),
        "wrap-tramp": (wordwrap.TRAMP, wordwrap.TRAMP + 6),
        "half-code": (
            TAIL_HI - JOSA_RESERVE - WRAP_RESERVE + halfspace.CODE_OFF,
            TAIL_HI - JOSA_RESERVE - WRAP_RESERVE + halfspace.CODE_OFF + halfspace.CODE_LEN,
        ),
        "half-tramp": (halfspace.TRAMP, halfspace.TRAMP + 6),
        "half-site": (halfspace.SITE, halfspace.SITE + 4),
        "punct-code": (TAIL_HI - punctwrap.CODE_LEN, TAIL_HI),
        "punct-site": (punctwrap.SITE, punctwrap.SITE + 6),
        **{f"wrap-site:{s:x}": (s, s + 4) for s in wordwrap.SITES},
        "field-hud-space-tramp": (
            TAIL_HI - JOSA_RESERVE - WRAP_RESERVE - FIELD_HUD_RESERVE,
            TAIL_HI - JOSA_RESERVE - WRAP_RESERVE,
        ),
        "field-hud-join-tramp": (
            TAIL_HI - JOSA_RESERVE - WRAP_RESERVE - FIELD_HUD_RESERVE,
            TAIL_HI - JOSA_RESERVE - WRAP_RESERVE,
        ),
        "field-hud-join-site": (field_hud.JOIN_SITE, field_hud.JOIN_SITE + field_hud.JOIN_SITE_LEN),
        "field-hud-space-site": (field_hud.SPACE_SITE, field_hud.SPACE_SITE + 6),
        "field-hud-align": (field_hud.ALIGN_SITE, field_hud.ALIGN_SITE + 4),
        **{f"field-hud-dir:{i}": (a, a + 2) for i, (a, _c, _w) in enumerate(field_hud.DIRECTIONS)},
        **{f"field-hud-suffix:{i}": (a, a + 4) for i, (a, _c, _w) in enumerate(field_hud.SUFFIX)},
        **{
            f"josa-tbl:{i:02x}": (josa.HANDLER_TBL + i * 2, josa.HANDLER_TBL + i * 2 + 2)
            for i in (josa.IDX_ACTOR, josa.IDX_ITEM)
        },
        **{
            f"josa-arg:{i:02x}": (josa.ARGLEN_TBL + i, josa.ARGLEN_TBL + i + 1)
            for i in (josa.IDX_ACTOR, josa.IDX_ITEM)
        },
        "spell-digit": (spell_digit.AT, spell_digit.AT + len(spell_digit.NEW)),
        "hud-status": (hud_status.BASE, hud_status.BASE + hud_status.N * hud_status.STRIDE),
        "font0-header": (0x1A54D2, 0x1A54DE),
        "font0-table": (0x1A551A, 0x1A6080),
        "font0-glyphs": (0x1A62CE, 0x1BA1FA),
        "font1-header": hangul.FONT1_HDR,
        "font5-header": hangul.FONT5_HDR,
        "checksum": (0x18E, 0x190),
        **{f"table:{t[0]}": (t[1], t[1] + (t[2] + 1) * t[4]) for t in tables.TABLES},
        **{f"table:{g[0]}": (g[1], g[1] + 0x200) for g in tables.ZGROUPS},
        **{f"table:{t[0]}": (t[1], t[1] + t[2] * t[3]) for t in tables.SLOTS},
        "font2-glyphs": hangul.FONT2_GLYPHS,
        "font4-header": hangul.FONT4_HDR,
        "font4-table": hangul.FONT4_TABLE,
        "font4-glyphs": hangul.FONT4_GLYPHS,
    }

    def __init__(self, data: bytes):
        self.orig = data
        self.buf = bytearray(data)
        self.log: list[tuple[str, int, bytes]] = []
        self.allowed = captions.widen_for_tail(
            dict(
                self.ALLOWED,
                **sysmsg.allowed(data),
                **sysmsg.allowed_tail(SYSMSG_TAIL_AT),
                **gfxtext.allowed(),
                **captions.allowed(data),
                **captions.allowed_tail(
                    TAIL_HI - JOSA_RESERVE - WRAP_RESERVE - FIELD_HUD_RESERVE - CAPTION_RESERVE,
                    CAPTION_RESERVE,
                ),
            ),
            TAIL_HI - JOSA_RESERVE - WRAP_RESERVE - FIELD_HUD_RESERVE - CAPTION_RESERVE,
            CAPTION_RESERVE,
        )

    def write(self, label: str, at: int, data: bytes) -> None:
        lo, hi = self.allowed[label]
        if not (lo <= at and at + len(data) <= hi):
            raise SystemExit(
                f"[{label}] 허용 구간 밖 쓰기 {at:#x}+{len(data)} (구간 {lo:#x}~{hi:#x})"
            )
        self.buf[at : at + len(data)] = data
        self.log.append((label, at, bytes(data)))

    def verify_no_overlap(self) -> None:
        """🔴 **앞 단계가 쓴 바이트가 최종 이미지에 살아남았나.**

        ⚠ 묻는 말이 「겹치나」가 아니라 **「살아남았나」**다(pce-ed1 이 다듬어 준 축, 2026-09-07) —
        겹침만 보면 **내 겹침 판정에 구멍이 있으면 같이 샌다.** 최종 버퍼와 대조하면 어떤 경로로
        덮였든 잡힌다. 덮인 것을 찾으면 **누가 덮었는지**까지 기록에서 되짚어 말해 준다.

        ss-ed1+2 가 2026-09-07 에 물린 자리다: 뒤 단계가 이주 자리를 **원본 덤프의 칸 경계**로
        골랐는데 앞 단계가 그 표를 통째로 다시 깔아 놓아, **살아 있는 한글 이름 위에 대사를 얹었다.**
        게이트 셋이 다 초록이었다 — 되읽기는 *자기가 쓴 직후*를, 라운드트립은 *덤프↔원본*을,
        무변경 구간은 *안 여는 자리*를 본다. **아무도 「두 단계가 같은 바이트를 썼나」를 안 본다.**

        주인 목록을 손으로 들지 않는다 — `write()` 가 남긴 기록만 보면 구조로 잡힌다.
        """
        for i, (label, at, data) in enumerate(self.log):
            if self.buf[at : at + len(data)] == data:
                continue
            culprit = next(
                (
                    f"[{lb}] {a:#x}+{len(dd)}"
                    for lb, a, dd in self.log[i + 1 :]
                    if a < at + len(data) and at < a + len(dd)
                ),
                "(뒤에 겹쳐 쓴 기록이 없다 — write() 를 안 거친 쓰기다)",
            )
            raise SystemExit(
                f"[{label}] {at:#x}+{len(data)} 가 최종 이미지에 안 남았다 — {culprit} 이 덮었다"
            )

    def verify_immutable(self) -> None:
        marks = bytearray(len(self.buf))
        for lo, hi in self.allowed.values():
            marks[lo:hi] = b"\x01" * (hi - lo)
        for i, (a, b) in enumerate(zip(self.orig, self.buf, strict=True)):
            if a != b and not marks[i]:
                raise SystemExit(f"무변경 구간이 바뀌었다 @{i:#x}")


def normalize(text: str) -> str:
    """부호 규칙(유저 확정 2026-09-05): 온점·쉼표·공백은 반각, 「…」 뒤에 온점 없음.

    ⚠ 「…」 **연속을 하나로 합치지 않는다**(10-18 — 옛 `re.sub(r"…+", "…")` 가 규칙 1-3 「원문 점 n 개 → …×round(n/3)」의 침묵 대사
    「……………」를 화면에서 「…」 하나로 줄이고 있었다. 문안·검사는 다 통과하고 **화면에서만 틀린** 부류).
    """
    text = text.replace("...", "…").replace("‥", "…").replace("。", ".").replace("、", ",")
    text = re.sub(r"…\s*[.。]", "…", text)
    return text


# 띄어 쓰되 줄에서 갈리면 안 되는 정본 이름(마스터 10-21 「노예 상인」 — 줄이 「노예」/「상인」으로 갈리면 읽기 나쁘다).
# 조판 동안만 붙임 공백(PUA, ps1 `NOBREAK_SP` 와 같은 값)으로 두고 끝나면 보통 공백으로 되돌린다.
# ⚠ 조판 중 폭은 1.0(공백 0.5 보다 넓다)이라 줄이 반 칸 일찍 끊길 수 있다 — 넘치는 쪽이 아니라 안전하다.
NOBREAK_SP = "\ue003"
# ⚠ 임시 — 이름을 여기 박아 둔 것은 임시다(관리자 10-21). 정본이 띄운 이름 전반을 공용 krwrap 의 비끊김 공백으로 받는 일은 라운드 뒤 main 과제.
NOBREAK_NAMES = ("노예 상인",)


LB_RULES = (
    os.environ.get("ED_LB", "1") != "0"
)  # 규칙 2-16 후처리 — 지표 「전」 값을 재려고 끌 수 있다


def typeset(text: str, lead: str = "") -> list[list[str]]:
    """자유 문안 → 페이지(줄 목록). `\\f` 는 강제 페이지.

    `lead` 는 **첫 줄 앞에 그대로 붙는** 글자다(조판기가 지우면 안 되는 자리). 조사 훅 뒤의
    공백이 그것이다 — `<0e><ec01> 들어 있었습니다.` 에서 앞 공백이 없으면 화면이
    「눈물이들어 있었습니다」가 된다. krwrap 도 typeset 도 앞 공백을 지우므로 따로 받는다
    (2026-09-07 초벌 시험에서 잡았다). ⚠ 폭 검사는 **붙인 뒤**에 한다.
    """
    text = normalize(text)
    if (
        LB_RULES and not text.lstrip().startswith("「")
    ):  # 2-16 ① 문장 중간 손 개행은 공백으로 읽는다(문장 끝 개행은 아래 문장 단위 조판이 지킨다). 「…」로 연 표지판·비문 꼴은 손 개행을 둔다
        text = re.sub(r"(?<![.?!…」)])\n+(?=\S)", " ", text)
    for nm in NOBREAK_NAMES:
        text = text.replace(nm, nm.replace(" ", NOBREAK_SP))
    pages = []
    for chunk in text.split("\f"):
        chunk = chunk.strip()
        if not chunk:
            continue
        part = krwrap.wrap_pages(
            chunk,
            width=WIDTH,
            lines_per_page=LINES,
            strip_after="",
            cell_width=linebreak.cell_width,
        )
        part = [[ln.replace(NOBREAK_SP, " ") for ln in pg] for pg in part]
        if (
            LB_RULES
        ):  # 2-16 절째 내림 · 쪽 끝 고아 · 창 고르기(tools/linebreak.py) — 덩이(`\f` 사이) 단위
            part = linebreak.improve_pages(part, WIDTH)
        pages += part
    if lead and pages and pages[0]:
        pages[0][0] = lead + pages[0][0]
    for pg in pages:
        if len(pg) > LINES:
            raise SystemExit(f"페이지가 {LINES}줄을 넘는다: {pg}")
        for ln in pg:
            if krwrap.text_width(ln, linebreak.cell_width) > WIDTH:
                raise SystemExit(f"줄이 {WIDTH}칸을 넘는다: {ln!r}")
    return pages


JOIN_PAGED: list[
    str
] = []  # 이음 글이 쪽에 안 들어가 `<03>` → `<05>` 로 바꾼 자리(블록:키) — 빌드 끝에 알린다
WHERE = ""  # 지금 짜는 스트림(블록:키)


def typeset_after(
    body: str, lead: str, cur: float, lines: int
) -> tuple[list[list[str]], bool | str]:
    """앞 조각이 이미 `cur` 칸을 쓴 줄에 이어 찍히는 글의 조판 → (쪽 목록, 첫 줄을 새 줄로 시작하나).

    조판기는 첫 줄 폭을 못 바꾸므로 `cur` 칸을 채우는 앞붙이 낱말을 달아 짠 뒤 떼어 낸다(어림은 반 칸 넉넉한 쪽).
    첫 낱말조차 안 들어가면 앞붙이 줄만 남는다 — 그 줄을 지우고 `True`(새 줄로 시작)를 낸다.
    ⚠ 쪽 줄 수(`LINES`)를 넘으면 `"page"` — 부른 쪽이 앞의 `<03>` 을 `<05>` 로 바꾼다."""
    k = int(cur + 0.5) if cur % 1 == 0 else int(cur)  # 앞붙이 + 공백 한 칸(0.5)이 cur 이상이 되게
    fill = "가" * k
    pages = typeset(fill + " " + body.strip())
    first = pages[0][0]
    if first == fill:
        pages[0] = pages[0][1:]
        if not pages[0]:
            pages = pages[1:]
        used = lines + len(pages[0]) if pages else lines
        brk = True
    else:
        pages[0][0] = lead + first[k + 1 :] if lead else first[k + 1 :]
        used = lines - 1 + len(pages[0])
        brk = False
    if used > LINES:
        # 쪽에 안 들어간다 — 키 대기(`<03>`)를 쪽 넘김(`<05>`)으로 바꿔 새 쪽 머리에서 시작한다(키 입력은 그대로 한 번)
        return typeset(body, lead), "page"
    return pages, brk


def build_stream(
    st: scene.Stream, ours: str, cs: hangul.Charset, *, raw_text: bool = False
) -> list[scene.Token]:
    """정본 한 항목 → 새 토큰 목록. 참조 토큰은 원본 토큰을 그대로(오프셋은 재조립이 다시 잰다).

    `raw_text` 면 조판기를 안 태운다 — 여백까지 우리가 정한 자리(장 카드·HUD 제목)를 위해서다.
    조판기는 줄을 strip 하고 다시 감기 때문에 「30바이트 고정」 같은 계약을 조용히 깬다.
    """
    refs = [t for t in st.tokens if t.ref]
    end = next((t for t in st.tokens if t.kind == "end"), None)
    out: list[scene.Token] = []
    pending_text: list[str] = []
    # `<03>`(키 대기) 뒤 글은 **앞 글과 같은 줄에 이어 찍힌다**(원판도 그렇다). 조판기는 조각마다 줄 머리부터 짜므로
    # 앞 조각이 쓴 폭 `cur` 을 첫 줄 폭에서 빼 줘야 한다(10-23 밤샘 — 「30 Gold면 충분하다.」 뒤 「가자!!」가 18칸을 넘었다).
    # None = 모른다(이름·수치 삽입 뒤 등 — 그땐 지금까지처럼 줄 머리로 짠다). `lines` = 이 쪽에서 쓴 줄 수.
    st_join = {"cur": 0.0, "lines": 1}

    def trim_seam_space():
        # 이음새 공백(위 `want`)은 뒤 글이 같은 줄에 이어질 때만 쓴다 — 뒤 글이 넘쳐 줄·쪽이 바뀌면 앞 줄 끝에 남아
        # 폭만 먹는다(「디나 공주라고? ⏎ 그 여자라면」, 10-28 검수 줄 끝 공백 38행). 줄을 가르는 자리에서 되돌려 지운다.
        for i in range(len(out) - 1, -1, -1):
            t = out[i]
            if t.kind == "ctl" and t.code == 0x03:
                continue
            if t.kind == "text" and t.raw.endswith(b" "):
                if len(t.raw) > 1:
                    out[i] = scene.Token(t.off, t.raw[:-1], "text")
                else:
                    del out[i]
            return

    def flush_text(at_end: bool = False, join: bool = False, brk: bool = False):
        if not pending_text:
            return
        if raw_text:
            body = "".join(pending_text)
            pending_text.clear()
            for pi, pg in enumerate(body.split("\f")):
                if pi:
                    out.append(scene.Token(0, b"\x05", "ctl", 0x05))
                for li, ln in enumerate(pg.split("\n")):
                    if li:
                        out.append(scene.Token(0, b"\x01", "ctl", 0x01))
                    if ln:
                        out.append(scene.Token(0, cs.encode(ln), "text"))
            return
        body = "".join(pending_text)
        lead = " " if body[:1] == " " else ""
        pages = typeset(body, lead)
        cur = st_join["cur"]
        lead_break = False
        if cur and pages and cur + krwrap.text_width(pages[0][0], linebreak.cell_width) > WIDTH:
            pages, lead_break = typeset_after(body, lead, cur, st_join["lines"])
        if lead and not pages and not at_end:
            # 조각이 공백 하나뿐이면(`<ebf0> <0e>…` — 「일행은 」과 품목 이름 사이) 조판기가 빈 쪽으로 보고 버려
            # 「일행은약초를」로 붙는다(sfc-ed2 가 같은 결함을 찾았다 10-19). 끝 코드 앞 공백만 버린다.
            pages = [[lead]]
        # 조각 **끝** 공백도 조판기가 지운다(`제 이름은 <0901>입니다` 가 「이름은류난」으로 붙는다 — 10-19
        # 전수 검수). 뒤에 이름·품목 코드가 이어지는 자리라 되살린다. 줄이 가득 차 못 붙이면 줄바꿈이 대신한다.
        # `join` = 뒤에 같은 쪽의 글이 이어 찍히는 자리(참조 · 줄·쪽 넘김 아닌 모든 제어코드(`<03>`·`<11..>`·`<12..>`·`<14..>`…) · 되돌림 끝 `<06>`) —
        # 문장 끝 부호로 끝났으면 이음새에 공백 하나를 낸다(「찾아왔다.안으로」 — 원문엔 없던 이음새 공백).
        want = body.endswith(" ") or (join and body[-1:] in ".?!…")
        if (
            not at_end
            and not brk
            and want
            and body.strip()
            and pages
            and pages[-1]
            and not pages[-1][-1].endswith(" ")
            and krwrap.text_width(pages[-1][-1] + " ", linebreak.cell_width) <= WIDTH
        ):
            pages[-1][-1] += " "
        pending_text.clear()
        if lead_break == "page" and out and out[-1].kind == "ctl" and out[-1].code == 0x03:
            trim_seam_space()
            out[-1] = scene.Token(0, b"\x05", "ctl", 0x05)
            JOIN_PAGED.append(WHERE)
            st_join.update(cur=0.0, lines=1)
        elif lead_break:
            trim_seam_space()
            out.append(scene.Token(0, b"\x01", "ctl", 0x01))
            st_join["lines"] += 1
            st_join["cur"] = 0.0
        for pi, pg in enumerate(pages):
            if pi:
                out.append(scene.Token(0, b"\x05", "ctl", 0x05))
                st_join["lines"] = 1
                st_join["cur"] = 0.0
            for li, ln in enumerate(pg):
                if li:
                    out.append(scene.Token(0, b"\x01", "ctl", 0x01))
                    st_join["lines"] += 1
                    st_join["cur"] = 0.0
                out.append(scene.Token(0, cs.encode(ln), "text"))
                if st_join["cur"] is not None:
                    st_join["cur"] += krwrap.text_width(ln, linebreak.cell_width)

    parts = textmap.parse_ours(ours)
    for pi_, (kind, val) in enumerate(parts):
        if kind == "text":
            pending_text.append(val)
        elif (
            LB_RULES
            and kind == "ctl"
            and val[0] == 0x01
            and val[1] is None
            and pending_text
            and pi_ + 1 < len(parts)
            and parts[pi_ + 1][0] == "text"
            and not st_join.get("prev") in (0x04, 0x09)
            and not linebreak.sentence_end(("".join(pending_text).split(" ") or [""])[-1])
            and "".join(pending_text).strip()
        ):
            pending_text.append(" ")  # 규칙 2-16 ① 문장 중간 손 개행은 공백으로 읽는다
        elif kind == "page":
            # 🔴 예전엔 `\f` 를 본문에 이어 붙여 조판기에 맡겼는데, **뒤에 제어코드가 오면**
            # 조판기가 빈 쪽으로 보고 버려 `<05>` 가 통째로 사라졌다(2026-09-07 실측: 퍼거슨 대화에서
            # 왕자의 말과 퍼거슨의 대답이 한 창에 붙었다). 쪽 넘김은 **여기서** 토큰으로 낸다.
            flush_text(brk=True)
            out.append(scene.Token(0, b"\x05", "ctl", 0x05))
            st_join.update(cur=0.0, lines=1)
        else:
            code, tgt, raw = val
            if tgt is not None:
                m = next((t for t in refs if t.code == code and t.target == tgt), None)
                if m is None:
                    raise SystemExit(
                        f"정본의 참조 <{code:02x}:{tgt:04x}> 가 원본 스트림에 없다 @{st.start:#x}"
                    )
                refs.remove(m)
                flush_text(join=True)
                out.append(m)
                st_join["cur"] = None  # 호출·분기가 채우는 폭은 모른다
            elif code in scene.END:
                flush_text(at_end=code != 0x06, join=code == 0x06)
                out.append(scene.Token(0, bytes([code]), "end", code))
            else:
                flush_text(join=code not in (0x01, 0x05), brk=code in (0x01, 0x05))
                out.append(scene.Token(0, raw, "ctl", code))
                if code == 0x01:
                    if st_join.get("prev") not in (
                        0x04,
                        0x09,
                    ):  # 이름표(`<1e>…<04>`·`<09nn>`) 뒤 `<01>` 은 머리줄 — 글 줄이 아니다
                        st_join["lines"] += 1
                    st_join["cur"] = 0.0
                elif code == 0x05:
                    st_join.update(cur=0.0, lines=1)
                elif code != 0x03:
                    st_join["cur"] = None  # 이름·수치 삽입 등 — 폭을 모른다
                st_join["prev"] = code
    flush_text(at_end=True)
    if refs:
        raise SystemExit(
            f"원본의 참조 {[hex(t.target) for t in refs]} 가 정본에 없다 @{st.start:#x}"
        )
    if end is not None and not (out and out[-1].kind == "end"):
        out.append(scene.Token(0, end.raw, "end", end.code))
    if not raw_text:
        strip_dead_seam_space(out)
    return out


def strip_dead_seam_space(out: list[scene.Token]) -> None:
    """뒤에 같은 줄로 이어질 글이 없는 이음새 공백을 지운다 — 글 조각 끝 공백 뒤에 효과음(`0C`)·참조만 있고 그 다음이
    줄·쪽 넘김·이름표(`09nn`)·끝(되돌림 끝 `06` 은 호출한 쪽 글과 이어지므로 제외)이면 그 공백은 쓸 데가 없다(10-30 전수 촬영: 「혹시 아십니까? 」 줄 끝 공백 —
    화면엔 안 보이나 폭만 먹는다). 참조 뒤가 글이면 호출 대상이 이어 찍을 수 있어 그대로 둔다."""
    for i in range(len(out) - 1, -1, -1):
        t = out[i]
        if t.kind != "text" or not t.raw.endswith(b" "):
            continue
        j = i + 1
        while j < len(out) and (out[j].ref or (out[j].kind == "ctl" and out[j].code == 0x0C)):
            j += 1
        nxt = out[j] if j < len(out) else None
        # `09nn` 은 이름표(바로 뒤 `<01>`)일 수도, 문장 속 파티 이름(뒤에 글이 이어진다 — 「나는 <0903>이라고」)일 수도 있다.
        # 뒤에 글이 이어지면 그 공백은 이름 앞 띄어쓰기다 — 지우면 「나는게일이라고」로 붙는다(변수 줄 조판 검사로 잡음).
        after = out[j + 1] if j + 1 < len(out) else None
        inline_name = (
            nxt is not None
            and nxt.kind == "ctl"
            and nxt.code == 0x09
            and not (after is not None and after.kind == "ctl" and after.code in (0x01, 0x05))
        )
        if not inline_name and (
            (nxt is not None and nxt.kind == "end" and nxt.code != 0x06)
            or (nxt is not None and nxt.kind == "ctl" and nxt.code in (0x01, 0x05, 0x04, 0x09))
        ):
            if len(t.raw) > 1:
                out[i] = scene.Token(t.off, t.raw[:-1], "text")
            else:
                del out[i]


def encode_tagged(s: str, cs: hangul.Charset) -> bytes:
    """`<fe0c>` 같은 raw 태그를 섞은 표 문안 → 바이트."""
    out = b""
    pos = 0
    for m in re.finditer(r"<([0-9a-fA-F]+)>", s):
        out += cs.encode(s[pos : m.start()]) + bytes.fromhex(m.group(1))
        pos = m.end()
    return out + cs.encode(s[pos:])


def build_tables(orig: bytes, names: dict, cs: hangul.Charset) -> list[tuple[str, int, bytes]]:
    """표 → (라벨, 자리, 본문). 폭 = 원본 본문 길이. 넘치는 항목은 **전부 모아** 실패로 알린다."""
    out = []
    over = []
    for name, recs in tables.records(orig).items():
        tbl = names.get(name, {})
        align = tables.align_of(name)
        for i, (pos, raw) in enumerate(recs):
            ours = normalize(tbl.get(str(i), {}).get("ours", ""))
            if not ours:
                continue
            enc = encode_tagged(ours, cs)
            if name in tables.SLOT_CAP:  # 06 종결 칸 — 이름+06 만, 나머지는 원본
                if len(enc) > tables.SLOT_CAP[name]:
                    over.append(f"{name}[{i}] {ours!r} {len(enc)}B > {tables.SLOT_CAP[name]}B")
                    continue
                out.append((f"table:{name}", pos, enc + b"\x06"))
                continue
            w = len(raw)
            if len(enc) > w:
                over.append(f"{name}[{i}] {ours!r} {len(enc)}B > {w}B")
                continue
            n = w - len(enc)
            if align == "right":
                body = b" " * n + enc
            elif align == "center":
                # 🔴 `center` 를 안 다뤄 장 제목·지명이 **왼쪽에 붙어** 있었다(2026-09-06).
                # 원본이 앞뒤로 공백을 나눠 넣은 자리다 — 남는 칸은 뒤에 준다(반각 6px 단위).
                lead = n // 2 + (PLACE_SHIFT_B if name in ("place_a", "place_b") else 0)
                body = b" " * lead + enc + b" " * (n - lead)
            else:
                body = enc + b" " * n
            out.append((f"table:{name}", pos, body))
    if over:
        raise SystemExit(
            "표 항목이 폭을 넘는다 — 칸 배치(textmap/ui_layout.json)나 정본 값을 줄인다:\n    "
            + "\n    ".join(over)
        )
    return out


def _load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def load_textmaps() -> dict:
    """정본 전부 — 대본(script/*.json) · 표(사전·정본 + ui_layout.json) · 시스템 메시지 · 자막 · 전투(메시지·몬스터)."""
    return {
        "maps": textmap.load_all(),
        "names": dict_names.names(),
        "smap": _load(sysmsg.MAP_JSON),
        "cmap": _load(captions.MAP_JSON),
        "bmap": _load(battle.MAP_JSON),
        "monsters": battle.monsters(common.rom()),
    }


def collect_chars(tm: dict) -> set[str]:
    """정본 전체가 쓰는 글자 집합(태그 제거 · 부호 정규화 뒤) — 글꼴 표 0 과 코드 배정의 분모."""
    chars: set[str] = set()
    strip = lambda t: normalize(re.sub(r"<[^>]*>", "", t))
    for m in tm["maps"].values():
        for e in m["streams"].values():
            chars.update(strip(e.get("ours", "")))
    for t in tm["names"].values():
        for e in t.values():
            chars.update(normalize(e.get("ours", "")))
    for e in tm["smap"].values():
        chars.update(strip(e.get("ours", "")))
    for e in tm["cmap"].values():
        chars.update(strip(e.get("ours", "")))
    for e in tm["bmap"].values():
        chars.update(strip(battle.expand_names(e.get("ours", ""), tm["monsters"])))
    for e in tm["monsters"].values():
        chars.update(e.get("ours", ""))
    chars.update(field_hud.chars())  # 필드 HUD 뒷말·방위(문안을 안 거친다) — 늘 굽는다
    chars.update(josa.chars())  # 조사 훅이 그리는 글자(는은가이를을와과으로) — 늘 굽는다
    chars.update(halfspace.chars())  # 「의␣」 — 아이템 칸 14B 에 반각 공백을 녹인 합성 글자
    chars.update(field_names.chars())  # 대본 블록 91 지명 표(문안 스트림 밖) — 늘 굽는다
    chars.update(party_template.chars())  # 블록 141 파티 합류 레코드(소니아) — 늘 굽는다
    chars.update(actor_names.chars())  # 블록 161 배우 이름 레코드(문안 스트림 밖) — 늘 굽는다
    return chars


def main(check_only: bool = False) -> None:
    global WHERE
    orig = common.rom()
    tm = load_textmaps()
    maps, names, smap, cmap, bmap, monsters = (
        tm["maps"],
        tm["names"],
        tm["smap"],
        tm["cmap"],
        tm["bmap"],
        tm["monsters"],
    )
    chars = collect_chars(tm)
    cs = hangul.Charset(orig, chars)
    table_writes = build_tables(orig, names, cs)
    sys_writes = sysmsg.plan(
        orig,
        {k: dict(v, ours=normalize(v.get("ours", ""))) for k, v in smap.items()},
        cs.encode,
        tail_at=SYSMSG_TAIL_AT,
    )
    cap_writes = captions.plan(
        orig,
        {k: dict(v, ours=normalize(v.get("ours", ""))) for k, v in cmap.items()},
        cs.encode,
        tail_at=TAIL_HI - JOSA_RESERVE - WRAP_RESERVE - FIELD_HUD_RESERVE - CAPTION_RESERVE,
    )
    print(
        f"  정본 블록 {len(maps)} · 한글 {len(cs.hangul)}자 · 표 0 {len(cs.entries)}/{cs.r0['entries']}"
    )

    base = archives.ARCHIVES["script"][0]
    bl = archives.blocks(orig, base)
    new_blocks: dict[int, bytes] = {}
    posdump: dict[int, dict[int, int]] = {}
    for n, m in sorted(maps.items()):
        s, b, e = bl[n]
        mod = scene.parse_module(b)
        replace = {}
        for k, ent in m["streams"].items():
            if not ent.get("ours"):
                continue
            off = int(k, 16)
            st = mod.streams.get(off)
            if st is None:
                raise SystemExit(f"블록 {n}: 스트림 {k} 가 없다")
            if textmap.jp_key(st) != ent["jp"]:
                raise SystemExit(f"블록 {n} 스트림 {k}: 원문 해시가 갈렸다")
            WHERE = f"{n:03d}:{k}"
            replace[off] = build_stream(st, ent["ours"], cs, raw_text=bool(ent.get("raw")))
        if not replace:
            continue
        new = scene.reassemble(mod, replace)
        if os.environ.get("ED_DUMP_POS"):
            posdump[n] = dict(scene.LAST_POS)
        scene.verify_reassembly(mod, new, replace)
        new_blocks[n] = new
    if JOIN_PAGED:
        print(
            f"  이음 글 {len(JOIN_PAGED)}곳은 쪽에 안 들어가 `<03>` → `<05>` : {' '.join(JOIN_PAGED)}"
        )
    if (
        posdump
    ):  # 검수용(ED_DUMP_POS=1): 씬별 「원본 스트림 시작 → 새 자리」 — 롬 바이트에는 영향이 없다
        (common.BUILD_DIR / "pos.json").write_text(
            json.dumps({str(k): {hex(a): hex(b) for a, b in v.items()} for k, v in posdump.items()})
        )
    # 대본 블록 91 — 문안 스트림 밖의 지명 표(입장 배너). scene.py 로는 안 보여 별도 경로로 얹는다.
    fn_base = new_blocks.get(field_names.BLOCK, bl[field_names.BLOCK][1])
    new_blocks[field_names.BLOCK] = field_names.new_block(fn_base, cs)
    for dn in field_names.DEST_JP:  # 블록 92·93 목적지 표(같은 14B 칸 꼴)
        new_blocks[dn] = field_names.new_dest_block(dn, new_blocks.get(dn, bl[dn][1]), cs)
    # 블록 141 파티 합류 레코드(소니아) — 같은 길이로 덮는다
    new_blocks[party_template.BLOCK] = party_template.new_block(
        new_blocks.get(party_template.BLOCK, bl[party_template.BLOCK][1]), cs
    )
    # 블록 161 배우 이름 레코드 둘 — 같은 길이로 덮는다
    new_blocks[actor_names.BLOCK] = actor_names.new_block(
        new_blocks.get(actor_names.BLOCK, bl[actor_names.BLOCK][1]), cs
    )
    battle_blocks: dict[int, bytes] = {}
    for n, (_s, bb, _e) in enumerate(battle.blocks(orig)):
        nb = battle.plan_block(
            bb,
            n,
            {k: dict(v, ours=normalize(v.get("ours", ""))) for k, v in bmap.items()},
            monsters,
            cs.encode,
        )
        if nb is not None:
            battle_blocks[n] = nb
    if check_only:
        print(
            f"  게이트 OK — 바뀌는 블록 {len(new_blocks)} · 표 항목 {len(table_writes)} · 시스템 메시지 쓰기 {len(sys_writes)} · 자막 쓰기 {len(cap_writes)} · 전투 블록 {len(battle_blocks)}"
        )
        return

    rom = Rom(orig)
    # 1. 대본 아카이브 — 블록을 원 자리부터 차례로, 넘치면 꼬리로
    cur, region = SCRIPT_LO, "script"
    script_end = None
    table = bytearray(orig[base : base + 225 * 4])
    for n, (s, _b, e) in enumerate(bl):
        packed = lz.encode(new_blocks[n]) if n in new_blocks else orig[s:e]
        packed = packed + (b"\x00" if len(packed) & 1 else b"")
        if region == "script" and cur + len(packed) > SCRIPT_HI:
            script_end, cur, region = cur, TAIL_LO, "tail"
        if region == "tail" and cur + len(packed) > ARCHIVE_TOP:
            raise SystemExit("대본 아카이브가 꼬리 빈 공간도 넘는다")
        rom.write(region, cur, packed)
        table[n * 4 : n * 4 + 4] = struct.pack(">I", cur - base)
        cur += len(packed)
    rom.write("script-table", base, bytes(table))
    # 새 블록이 앞에서부터 채우고 남은 뒤쪽은 원판 압축 바이트가 죽은 채 남는다 — 통째 블록 하나가 남아 일본어 사본이 된다
    # (check_orphan_copies.py, 마스터 11-17 전 게임 점검). 참조가 없는 줄 알지만 「읽히는 길이 없다」는 증명이 아니라 지워 둔다.
    s_end = cur if script_end is None else script_end
    if s_end < SCRIPT_HI:
        rom.write("script", s_end, b"\xff" * (SCRIPT_HI - s_end))
    # 1b. 전투 아카이브 — 같은 규칙, 꼬리는 대본과 이어 쓴다
    bbase = battle.ARCHIVE
    bbl = battle.blocks(orig)
    btable = bytearray(orig[bbase : bbase + battle.COUNT * 4])
    bcur, bregion = BATTLE_LO, "battle"
    for n, (s, _b, e) in enumerate(bbl):
        packed = lz.encode(battle_blocks[n]) if n in battle_blocks else orig[s:e]
        packed = packed + (b"\x00" if len(packed) & 1 else b"")
        if bregion == "battle" and bcur + len(packed) > BATTLE_HI:
            bcur, bregion = (cur if region == "tail" else TAIL_LO), "tail"
        if bregion == "tail" and bcur + len(packed) > ARCHIVE_TOP:
            raise SystemExit("전투 아카이브가 꼬리 빈 공간도 넘는다")
        rom.write(bregion, bcur, packed)
        btable[n * 4 : n * 4 + 4] = struct.pack(">I", bcur - bbase)
        bcur += len(packed)
    if (
        bregion == "battle" and bcur < BATTLE_HI
    ):  # 전투 아카이브도 같다 — 남는 뒤쪽 원판 블록을 지운다
        rom.write("battle", bcur, b"\xff" * (BATTLE_HI - bcur))
    if bregion == "tail":
        cur, region = bcur, "tail"
    rom.write("battle-table", bbase, bytes(btable))
    # 2. 글꼴 리소스 0
    hdr, tbl, gl = cs.resource0()
    rom.write("font0-header", cs.r0["hdr"], hdr)
    rom.write("font0-table", cs.r0["table"], tbl)
    rom.write("font0-glyphs", cs.r0["desc"], orig[cs.r0["desc"] : cs.r0["desc"] + 4] + gl)
    for label, pos, body in hangul.resource1(cs, FONT_AT):  # 반각 쉼표 — 표 0 이 비운 자리에
        rom.write(label, pos, body)
    # 네오둥근모는 반각도 리소스 5 로 그리니 공백(0x20)도 표에 든다 — 빠지면 조회가 첫 항목(「!」)으로 떨어진다
    cap5 = {
        c
        for c in captions.font5_chars(cmap)
        if c.strip()
        or (c == " " and captions.FONT_SRC in ("neodgm", "galmuri14", "galmuri11bold", "galmuri11"))
    }
    if captions.FONT_ID and cap5:  # <fd85> 를 단 자막 전용 글꼴(리소스 5, Galmuri14 14×14)
        for label, pos, body in hangul.resource5(
            cs,
            cap5,
            hangul.layout_after_r1(cs, FONT_AT),
            cell=captions.FONT_CELL,
            source=captions.FONT_SRC,
            tail_end=FONT_AT + FONT_RESERVE,
        ):
            rom.write(label, pos, body)
    for label, pos, body in hangul.resource2_labels():  # HUD 「ｱﾄ」 → 「남다」 (8×8, 마스터 도안)
        rom.write(label, pos, body)
    hud_chars = set()
    for grp in ("party_rec", "party_name"):
        for e in names.get(grp, {}).values():
            hud_chars.update(re.sub(r"<[^>]*>", "", e.get("ours", "")))
    hud_chars.update(party_template.chars())  # 소니아(블록 141 레코드)도 HUD 이름칸에 그려진다
    for label, pos, body in hangul.resource4(cs, hud_chars):  # HUD 이름 12×12
        rom.write(label, pos, body)
    # 2b-3. 주문 레벨 숫자를 반각으로(「레지나1을」) — 이름 버퍼 빌더의 14B
    spell_digit.check(orig)
    for label, pos, body in spell_digit.plan():
        rom.write(label, pos, body)
    # 2b-2. HUD 상태이상 8칸(守跳毒眠黙乱気絶 → 수·반·독·잠·묵·혼·기·절) — 무압축 타일 교체(마스터 10-10)
    for label, pos, body in hud_status.plan():
        rom.write(label, pos, body)
    # 2c. 조사 훅 — 이름 뒤 조사를 런타임에 고른다(제어코드 EB·EC)
    for label, pos, body in josa.plan(orig, cs, TAIL_HI - JOSA_RESERVE):
        rom.write(label, pos, body)
    # 2d. 어절 줄넘김 — 렌더러($978C)가 넘칠 때 글자가 아니라 어절을 다음 줄로 보낸다(마스터 2026-09-30)
    for label, pos, body in wordwrap.plan(orig, TAIL_HI - JOSA_RESERVE - WRAP_RESERVE):
        rom.write(label, pos, body)
    for label, pos, body in halfspace.plan(cs, TAIL_HI - JOSA_RESERVE - WRAP_RESERVE):
        rom.write(label, pos, body)
    # 2d-2. 반각 부호(. , ! ?)는 줄 끝에서 4px 더 허용 — 엔진 자동 줄바꿈이 1px 로 꺾는 것을 없앤다(마스터 10-08)
    #       꼬리는 조사 훅 예약 **맨 끝**(훅 최대치 771B 뒤)에 둔다 — 겹치면 빌드가 막는다
    if josa.size(cs) > JOSA_RESERVE - punctwrap.CODE_LEN:
        raise SystemExit("조사 훅이 부호 줄바꿈 꼬리 자리를 침범한다 — JOSA_RESERVE 를 늘린다")
    for label, pos, body in punctwrap.plan(TAIL_HI - punctwrap.CODE_LEN):
        rom.write(label, pos, body)
    # ⚠ 합성 글리프(field_hud·field_names 의 PUA 콘덴스드 슬라이스)는 뺀다 — 일부러 큰 왼쪽
    # 여백을 구워 둔 자리라(공백을 그림 안에 녹였다) 정상 글자처럼 재면 문턱이 깨진다. 이
    # 글리프들은 로그 렌더러($978C)를 안 타는 고정폭 HUD 전용이라 애초에 안 재도 된다.
    normal_wide = {v for k, v in cs.hangul.items() if k not in hangul.CUSTOM_GLYPHS}
    gap, sp = wordwrap.gap_gate(bytes(rom.buf), normal_wide)
    print(
        f"  어절 줄넘김 — 글자 틈 최대 {gap}px < 문턱 {wordwrap.SPACE_PX}px ≤ 공백 틈 최소 {sp}px"
    )
    # 2e. 필드 HUD 뒷말(부근·입구)·방위(동서남북) — 문안을 안 거치고 코드가 SJIS 를 직접 찍는 여덟 자리
    field_hud_tramp_at = TAIL_HI - JOSA_RESERVE - WRAP_RESERVE - FIELD_HUD_RESERVE
    for label, pos, body in field_hud.plan(cs, field_hud_tramp_at):
        rom.write(label, pos, body)
    # 3. 고정 폭 표(아이템·주문·지명·메뉴 라벨) — 제자리
    for label, pos, body in table_writes:
        rom.write(label, pos, body)
    # 3a. 그래픽 문자(타이틀 메뉴 셀)
    for label, pos, body in gfxtext.plan(orig, names):
        rom.write(label, pos, body)
    # 3b. 시스템 메시지 묶음 + 참조 명령
    for label, pos, body in sys_writes:
        rom.write(label, pos, body)
    # 3c. 오프닝 자막 · 엔딩 문안 영역 + 표
    for label, pos, body in cap_writes:
        rom.write(label, pos, body)
    # 3c2. 디버그 진입 = 「기타」 메뉴의 「디버그」 항목(마스터 11-26) — 옛 숨은 키(Start+A+B)·QA 핫키(VBlank)는 걷었다(11-27 제품 디버그 전환)
    # 「기타」 메뉴 「디버그」 항목 — 서술자 이사 + 분기 스텁(꼬리 빈 자리 MENU_AT)
    _stub = _menu_debug_stub(MENU_AT)
    _desc_at = MENU_AT + len(_stub)
    _desc = _menu_desc(bytes(rom.buf))
    if set(rom.buf[MENU_AT : _desc_at + len(_desc)]) != {0xFF}:
        raise SystemExit("기타 메뉴 디버그 항목: 꼬리 빈 자리(MENU_AT)가 비어 있지 않다")
    if bytes(rom.buf[MENU_DESC_LEA_SITE : MENU_DESC_LEA_SITE + 4]) != MENU_DESC_OLD_AT.to_bytes(
        4, "big"
    ):
        raise SystemExit("기타 메뉴 서술자 주소(0x26044)의 원본 명령이 다르다")
    if bytes(rom.buf[MENU_DESC_COPY_SITE : MENU_DESC_COPY_SITE + 4]) != MENU_DESC_LEN.to_bytes(
        4, "big"
    ):
        raise SystemExit("기타 메뉴 서술자 복사 길이(0x26050)의 원본 명령이 다르다")
    if bytes(rom.buf[MENU_DISP_SITE : MENU_DISP_SITE + 8]) != MENU_DISP_OLD:
        raise SystemExit("기타 메뉴 분기(0x2609C)의 원본 명령이 다르다")
    rom.allowed["menu-debug-stub"] = (MENU_AT, _desc_at + len(_desc))
    rom.write("menu-debug-stub", MENU_AT, _stub + _desc)
    rom.allowed["menu-debug-lea"] = (MENU_DESC_LEA_SITE, MENU_DESC_LEA_SITE + 4)
    rom.write("menu-debug-lea", MENU_DESC_LEA_SITE, _desc_at.to_bytes(4, "big"))
    rom.allowed["menu-debug-len"] = (MENU_DESC_COPY_SITE, MENU_DESC_COPY_SITE + 4)
    rom.write("menu-debug-len", MENU_DESC_COPY_SITE, (MENU_DESC_LEN + 3).to_bytes(4, "big"))
    rom.allowed["menu-debug-disp"] = (MENU_DISP_SITE, MENU_DISP_SITE + 8)
    rom.write(
        "menu-debug-disp",
        MENU_DISP_SITE,
        bytes.fromhex("4ef9") + MENU_AT.to_bytes(4, "big") + bytes.fromhex("4e71"),
    )
    _menu_debug_rows(rom, cs)
    if bytes(rom.buf[SPELL_LIST_SITE : SPELL_LIST_SITE + 6]) != SPELL_LIST_OLD:
        raise SystemExit("주문 목록 줄 복사 루프(0x276E0)의 원본 명령이 다르다")
    rom.allowed["spell-list-stub"] = (SPELL_LIST_AT, SPELL_LIST_AT + len(SPELL_LIST_STUB))
    rom.write("spell-list-stub", SPELL_LIST_AT, SPELL_LIST_STUB)
    rom.allowed["spell-list-site"] = (SPELL_LIST_SITE, SPELL_LIST_SITE + len(SPELL_LIST_PATCH))
    rom.write("spell-list-site", SPELL_LIST_SITE, SPELL_LIST_PATCH)
    # 「경험치UP」 여섯째 줄은 원판 코드(0x26CDA)가 `$FF01B2`==0x62(디버그 켬)일 때만 더한다 — 숨기던 건너뛰기를 걷었다(마스터 11-07 「다 살려두자」).
    # 원판 고장 원인: 경험치 목록 창이 열릴 때 커서 줄 변수 `$FF1AF3`(앞 메뉴에서 쓰던 5)가 안 지워져 인물 번호 5 = 빈 슬롯을 읽고 무한 루프 → 창을 그리기 전에 0 으로.
    if bytes(rom.buf[EXPUP_SITE : EXPUP_SITE + 6]) != EXPUP_OLD:
        raise SystemExit("경험치UP 목록 창 호출(0x27258)의 원본 명령이 다르다")
    rom.allowed["expup-stub"] = (EXPUP_AT, EXPUP_AT + len(EXPUP_STUB))
    rom.write("expup-stub", EXPUP_AT, EXPUP_STUB)
    rom.allowed["expup-site"] = (EXPUP_SITE, EXPUP_SITE + len(EXPUP_PATCH))
    rom.write("expup-site", EXPUP_SITE, EXPUP_PATCH)
    if bytes(rom.buf[TITLE_SITE : TITLE_SITE + 6]) != TITLE_OLD:
        raise SystemExit("HUD 장 제목 그리기 호출(0x2550E)의 원본 명령이 다르다")
    rom.allowed["title-center-stub"] = (TITLE_AT, TITLE_AT + len(TITLE_STUB))
    rom.write("title-center-stub", TITLE_AT, TITLE_STUB)
    rom.allowed["title-center-site"] = (TITLE_SITE, TITLE_SITE + len(TITLE_PATCH))
    rom.write("title-center-site", TITLE_SITE, TITLE_PATCH)
    for lbl, site, old, new in (
        ("spellbook-suffix", SPELLBOOK_SITE, SPELLBOOK_OLD, SPELLBOOK_PATCH),
        ("slot-number-suffix", SLOTNO_SITE, SLOTNO_OLD, SLOTNO_PATCH),
    ):
        if bytes(rom.buf[site : site + len(old)]) != old:
            raise SystemExit(f"{lbl}: {site:#x} 의 원본 명령이 다르다")
        rom.allowed[lbl] = (site, site + len(new))
        rom.write(lbl, site, new)
    # 3d. 🔴 시험 빌드 전용 디버그 스위치(ED_DEBUG=1, 꼬리표 test-*) — 제품 롬에는 한 바이트도 안 닿는다
    if DEBUG_BUILD:
        if not common.BUILD_TAG.startswith(DEBUG_TAGS_OK):
            raise SystemExit(
                "ED_DEBUG=1 은 디버그 전용 꼬리표(debug · test-*)에서만 된다 — 예: ED_BUILD_TAG=debug"
            )
        rom.allowed["debug-flag"] = (DEBUG_SITE, DEBUG_SITE + len(DEBUG_PATCH))
        rom.write("debug-flag", DEBUG_SITE, DEBUG_PATCH)
        rom.allowed["debug-view-stub"] = (DEBUG_VIEW_AT, DEBUG_VIEW_AT + len(DEBUG_VIEW_STUB))
        rom.write("debug-view-stub", DEBUG_VIEW_AT, DEBUG_VIEW_STUB)
        rom.allowed["debug-view-site"] = (DEBUG_VIEW_SITE, DEBUG_VIEW_SITE + len(DEBUG_VIEW_PATCH))
        rom.write("debug-view-site", DEBUG_VIEW_SITE, DEBUG_VIEW_PATCH)
        rom.allowed["debug-header"] = (DEBUG_HDR_AT, DEBUG_HDR_AT + len(DEBUG_HDR))
        rom.write("debug-header", DEBUG_HDR_AT, DEBUG_HDR)
        print(
            "  ⚠ 디버그 빌드 — $FF01B2=0x62 (C+방향=고속 이동·벽 통과, 시스템 메뉴 「경험치UP」은 누르면 굳는다)"
        )
    # 4. 체크섬 · 대조 · 출력
    rom.write("checksum", 0x18E, struct.pack(">H", common.header_checksum(rom.buf)))
    rom.verify_no_overlap()
    nsame = hangul.verify_glyph_distinct(
        bytes(rom.buf), tuple((cs.hangul[p], cs.hangul[b]) for p, b in halfspace.COMPOSITES)
    )
    print(f"  구운 글리프 중복 — 허용된 같은 묶음 {nsame}(합성 글자·원판 줄표), 그 밖 0")
    _sc = archives.ARCHIVES["script"][0]
    nev = scene.verify_event_tables(
        [b for _s, b, _e in archives.blocks(orig, _sc)],
        [b for _s, b, _e in archives.blocks(bytes(rom.buf), _sc)],
    )
    print(f"  씬 이벤트 표 {nev}개 — 전부 원판과 바이트까지 같다")
    nwr = battle.verify_mid_writes(orig, bytes(rom.buf))
    print(
        f"  전투 블록 코드의 문안 한복판 쓰기 {nwr}곳 — 전부 우리 롬에서도 같은 제어 바이트를 가리킨다"
    )
    ncall = battle.verify_calls(orig, bytes(rom.buf))
    print(f"  전투 스트림 call·goto {ncall}개 — 전부 원판과 같은 골격의 스트림을 가리킨다")
    nslot = battle.verify_slot_plus3(orig, bytes(rom.buf))
    print(
        f"  전투 블록 {nslot}개 — 진짜 슬롯의 +3 정규화 값(−최솟값)이 전부 원판과 같다(그림 타일 계산)"
    )
    nsum = battle.verify_summon_letters(orig, bytes(rom.buf))
    print(
        f"  전투 소환 알파벳 쓰기 {nsum}곳 — 전부 우리 빈 슬롯 이름의 ASCII 알파벳 자리를 가리킨다"
    )
    rom.verify_immutable()
    out_dir = common.BUILD_DIR / common.BUILD_TAG.replace("/", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    # 🔴 지난 실패 표식을 지운다 — `pull-build.sh` 는 `.failed` 가 하나라도 있으면 **그 칸을 통째로**
    # 거부한다(유저 맥에서 실측 2026-09-06: 성공 이미지 옆에 아침의 .failed 가 남아 못 받았다).
    for stale in out_dir.glob("*.failed"):
        stale.unlink()
    out = out_dir / (DEBUG_OUT_NAME if DEBUG_BUILD else "ed1-kr.bin")
    out.write_bytes(bytes(rom.buf))
    # 쓰기 기록 — `check_diff_audit` 가 「원판과 다른 바이트 ⊆ 실제로 쓴 구간」을 본다(11-07). 빌드 칸이 아니라 derived 에 둔다(파일서버 목록에 안 나오게)
    common.OUT_DIR.mkdir(parents=True, exist_ok=True)
    (common.OUT_DIR / ("write_log_debug.json" if DEBUG_BUILD else "write_log.json")).write_text(
        json.dumps([[lb, at, len(d)] for lb, at, d in rom.log]), encoding="utf-8"
    )
    used = cur - SCRIPT_LO if region == "script" else (SCRIPT_HI - SCRIPT_LO) + (cur - TAIL_LO)
    print(
        f"  {out} — 바뀐 블록 {len(new_blocks)} · 아카이브 {used:,}B ({region}) · 쓰기 {len(rom.log)}건"
    )


if __name__ == "__main__":
    try:
        main("--check" in sys.argv)
    except SystemExit as e:
        out_dir = common.BUILD_DIR / common.BUILD_TAG.replace("/", "_")
        p = out_dir / (DEBUG_OUT_NAME if DEBUG_BUILD else "ed1-kr.bin")
        if p.exists():
            p.rename(p.with_suffix(".bin.failed"))
        raise SystemExit(f"❌ 빌드 실패: {e}") from e
