"""QA 디버그 메뉴를 실행파일에 얹는다 — **항상**(제품 빌드에 기본으로 든다(11-27 마스터)).

얹는 자리: 죽은 코드 구간(도달성 분석으로 찾았다 — 진입점·점프표·주소 상수에서 닿지 않는 명령 런, 같은 분석이 반각 동굴 둘을 정확히 되찾았다 → 검증됨.
헤드리스 덫 시험(필드 걷기·△ 메뉴·시스템 메뉴)에서 적중 0). 원판 바이트 sha1 을 핀으로 박아 둔다.
메뉴 진입 = 필드 메뉴 → 시스템 → 「디버그」(5번째 줄, `_menu_entry`) · 위/아래 = 커서 · ○ = 실행 · ✕ = 닫기. 코드는 `qa_debug.py`.
"""

import hashlib
import os
import struct

import halfwidth
import qa_debug as Q
import qa_list as LST
import uitext

REGION = (
    0x8006107C,
    1404,
    "534540bdbf27fc1c462e5712618ab8c94acca81f",
)  # 메뉴 코드·데이터(죽은 구간)
REGION2 = (
    0x8005D4A4,
    900,
    "1cbcbdc252d92f1ed3efeffe13fb9ffd13339e3a",
)  # 몬스터 무시 스텁 + 줄 글 덩이(죽은 구간)
REGION3 = (
    0x8005C790,
    796,
    "9706250aead8f54df39f471a80de0d0007c80a9e",
)  # 벽 뚫기 스텁(죽은 구간)
REGION4 = (
    0x800236C8,
    564,
    "813b06cb9b60d04194d4e584824aba3b698b62a4",
)  # 이름 목록 코드·자료(죽은 구간 — 밖에서 닿는 점프·주소 상수 0, 11-28 정적 확인)
REGION5 = (0x8005EA08, 504, "f594a1db99460e14117fc22762ac30964617c02f")
REGION6 = (
    0x8005E808,
    388,
    "deddfe35cefa19b3792a900e88c1e982a3b7b2f6",
)  # 벽 통과 복귀 코드·자료(죽은 구간 — 정적 참조 0 + 함정 채움 시험 5갈래 0회 12-02)
REGION7 = (
    0x8005E2C8,
    268,
    "114caa06b579febe217f71ab8500e091a1bbb0ab",
)  # 일곱째(죽은 구간 — 정적 참조 0 + 함정 채움 시험 5갈래 0회 12-02)
REGION8 = (0x8005D99C, 272, "ea8716c3c334e0cbfb1696ab7838f94cf529a94f")
REGION9 = (0x8005D19C, 216, "889ae497c4851d21654e802b1082dc62cf2a3f30")
REGION10 = (0x8005DFC8, 200, "e07cc5eccfabf666aebc45cb267345b37c2b6364")
REGION11 = (
    0x80064EB4,
    192,
    "0a0a4b2ddb0b854183c8ed647902c2270d6bfcdf",
)  # 여덟~열한째(죽은 구간 — 정적 참조 0 + 함정 채움 시험 5갈래 0회 12-02)
REGION12 = (0x800682F8, 332, "c9003da9db408f9bade59df5163f35de47a89b7e")
REGION14 = (0x8005B990, 296, "716062e1fd11f145486d305eb8c08cfaca0ecd0d")
REGION15 = (0x8006DFC4, 288, "74d9da9f43fb6f728c95ca3a8a8856ab76d6a378")
REGION16 = (0x8006D890, 236, "f32030ec29d210ad4f099374670c18c8d1a049d8")
REGION17 = (0x80069304, 216, "f380afe78b862e9b147cd69176c0df83bfc9ad46")
REGION18 = (
    0x80067824,
    156,
    "13d473e497fda772e24a8f1482d78926457239de",
)  # 열여덟~스물한째(죽은 구간 — 정적 참조 0 + 함정 채움 시험 여섯 갈래(메뉴·전투·워프 네 곳) 0회, 양성 대조 4~7회 12-03)
REGION19 = (0x8006EFA4, 156, "a6c58f6b658e241b8c630cbebed72bb3a063f7fe")
REGION20 = (0x8006A530, 144, "fbe3b08c7ec473a4c4a6ecbeaa16e9a888018200")
REGION21 = (0x80064AB4, 148, "a5040379c6ce55c9a066a6ef704f11c1bbf9393d")
# 열두~열일곱째(죽은 구간 — 정적 참조 0, 함정 채움 시험은 12-02 새벽 5갈래)
REGIONS_X = (
    REGION6,
    REGION7,
    REGION8,
    REGION9,
    REGION10,
    REGION11,
    REGION12,
    REGION14,
    REGION15,
    REGION16,
    REGION17,
    REGION18,
    REGION19,
    REGION20,
    REGION21,
)
HERO_ENT = 0x800924E0  # 주인공 개체(+6 x · +8 y · +0xa z 각 u16)
WALL_SITE, WALL_FN = (
    0x8001C564,
    0x8001AE68,
)  # 이동 한 칸 검사(`0x8001c4dc`) 안 `jal 0x8001ae68`(지형 높이 조회 — 0xFFFF 면 막힘)
WALL_SITE_ORIG = 0x0C006B9A
CHK_SITE, CHK_ORIG, CHK_RET = (
    0x8001C594,
    0x3042FFFF,
    0x8001C59C,
)  # 호출자가 조회 결과의 단차를 거르는 자리 `andi v0,v0,0xffff`(앞 줄 `addiu v0,a1,4`) — 지연 칸의 `sltiu v0,v0,6` 이 이어서 돈다
WALL_TOPZ = (
    int(os.environ.get("ED_WALL_TOPZ", "0x3f"), 16)
    if os.environ.get("ED_BUILD_TAG", "").startswith("test-")
    else 0x3F
)  # 벽 통과 때 높이 조회에 넘기는 시작 높이(맨 위층 찾기 — 위에서 아래로 훑어 처음 밟을 곳)
POST_ROW, POST_CNT = (
    37,
    38,
)  # ctl+37 = 도착 뒤 서는 자리 줄(0 = 없음, 줄 번호 + 1) · ctl+38 = 워프 뒤 지난 프레임(u16)
FRONT_A = 0x8001BF04  # 개체 그리기 깊이(a0) → 정렬 표 칸 계산 자리 둘(s6 · s1 = 개체)
FRONT_B = 0x8001C1EC
FRONT_DEPTH = (
    0x80  # 벽 통과 켬 때 주인공 깊이 — 지형 깊이(화면 줄 + 높이 ≲ 0x50)보다 크고 UI 칸보다는 뒤
)
WALL_OFF = 29  # ctl+29 = 벽 뚫기(1 이면 지형 조회 대신 제 높이를 돌려줘 늘 평지로 보이게 한다)
SPEED_SITE, SPEED_ORIG = (
    0x8003BB30,
    0x27BDFFB0,
)  # 보간 함수 `0x8003bb30` 첫 줄 `addiu sp,sp,-0x50` — j 로 바꾸면 지연 칸에 다음 줄 `move $a2,$a1`(a1 = 프레임당 진행량)이 실린다
SPEED_RET = 0x8003BB38
MAP2_BODY = 0x801F1AA0  # 필드형 맵의 배치표(`Map2`) 본문이 RAM 에 놓이는 자리(네 맵에서 디스크 값과 2560B 일치 실측)
FORCED_OFF = 41  # ctl+41 = 주인공이 원판 기준으로 설 수 없는 자리(벽·건물 속·공중)에 있다 — 이때만 맨 앞에 그린다. 프레임마다 `_clamp_fn` 의 `CPRE` 가 현재 자리로 판정한다(원판이 설 수 있는 칸·높이면 0 — 계단 난간·기둥·나무 지붕에 원판처럼 가려진다, 마스터 12-04)
STEPF_OFF = 42  # ctl+42 = 마지막으로 통과한 방향키 걸음이 강제 걸음(원판이 지형 때문에 막은 걸음)이었다 — 맨 앞 그리기는 이 값과 「발밑에 바닥 없음」이 함께일 때만(원판 걸음으로 오르내리는 계단에선 발밑 조회가 순간 비어도 안 튄다)
IDLE_OFF = 43  # ctl+43 = 벽 통과 켬 · 서 있는 채 방향키를 안 누른 연속 프레임 수 — 12 가 되면 한 번 그 자리 원판 땅 높이(높이가 둘이면 위쪽)로 맞춘다(마스터 12-06 밤 「설 수 있는 칸에 서면 높이는 원판 값」 — 계단 밑 이탈·절벽 왕복 뒤 대화 끊김, 망루에서 끄면 바닥 이동)
PADF_OFF = 40  # ctl+40 = 「지금 부른 이동이 방향키 걸음인가」 표시(보간 함수 입구가 주인공(a0=0) 호출 때만 갈무리 — 1 이면 방향키, 0 이면 이벤트 스크립트. NPC 호출은 건드리지 않는다: 같은 프레임 안에서 NPC 가 주인공 사이에 끼면 표시가 지워져 벽 통과가 샜다). 벽 통과는 1 일 때만 듣는다(마스터 12-03 「이벤트 중엔 다 off」)
SPEED_OFF = 30  # ctl+30 = 이동 속도 2배(1 이면 플레이어(개체 0) 걸음의 프레임당 진행량을 두 배로)
CAM_SITE, CAM_ORIG, CAM_RET = (
    0x8003C1C0,
    0x94C3346C,
    0x8003C1C8,
)  # 카메라 추적 함수(`0x8003c03c`~) 안 `lhu v1,0x346c(a2)` — 바로 뒤 `lbu a0,0x2e(v0)`(개체 걸음 길이 = 프레임당 카메라 최대 이동량)가 j 의 지연 칸에 실린다
PAD_SITE_ORIG = 0x0C019365  # jal 0x80064d94 — 원판
FIELD_SITE, FIELD_FN = (
    0x80057280,
    0x80041458,
)  # 필드 메인 루프의 `jal 0x80041458`(필드 접촉 → 전투 시작 판정, 마을은 `0x800975E8`=0 이라 통째로 건너뜀)
FIELD_SITE_ORIG = 0x0C010516
BATTLE_SITE, BATTLE_RET, BATTLE_ORIG = (
    0x80048B30,
    0x80048B38,
    0x27BDFFA0,
)  # 이벤트 VM 전투 연산(0x30·0x5B)의 핸들러 첫 줄 `addiu sp,sp,-0x60` — 위치 밟기 잡몹 전투도 보스·이야기 전투도 모두 이 핸들러로 온다. j 로 바꾸면 지연 칸에 다음 줄 `lui v0,0x801f`(해 없음)이 실린다
OPCODE_ADDR = 0x800C6666  # VM 이 지금 돌리는 연산 번호(루프 `0x80057018` 이 쓴다)
BLOCK_OP = (
    int(os.environ.get("ED_BLOCK_OP", "0x30"), 16)
    if os.environ.get("ED_BUILD_TAG", "").startswith("test-")
    else 0x30
)  # 전투없음이 막는 연산(0x30 = 위치 밟기 잡몹 · 0x5B = 보스·이야기 — 시험용으로만 바꾼다)
SKIP_OFF = (
    28  # ctl+28 = 전투 없음(필드 전투 없음 — 이벤트·보스 전투는 유지)(1 이면 접촉 판정을 안 부른다)
)

# 우선순위(마스터 11-27): ① 전투 무시·벽 뚫기·워프 ② 경험치·돈·아이템 ③ 이동 속도. 켜고 끄는 줄은 ○ 로 뒤집고 값을 줄 끝에 이 게임 표기(ＯＮ/ＯＦＦ)로 보인다(마스터 11-27 「기종마다 그 게임 메뉴 표기 따름」)
ROWS = [
    "고속 이동",
    "벽 통과",
    "전투 없음",
    "경험치 증가",
    "소지금 1만 증가",
    "워프",
    "아이템",
    "파티",
]
# 워프·아이템 = 이름 목록(위/아래·왼쪽/오른쪽 쪽 넘김 · ○ 고르기 · ✕ 돌아가기) — `qa_list`. 순서는 워프 → 아이템(마스터 11-28, III 과 같게)
MENU_LABEL = "디버그"  # 시스템 하위 메뉴(메시지 속도·애니메이션·세이브·로드) 5번째 줄


def declared():
    """쓰기 감사(`check_exe_writes`)용 선언 — (구역 [(시작, 끝)], 워드 집합). 죽은 구역 셋 + 원판 명령을 점프·상수로 바꾸는 자리 열."""
    ranges = [(a, a + n) for a, n, _ in (REGION, REGION2, REGION3, REGION4, REGION5, *REGIONS_X)]
    words = {
        WALL_SITE,
        CHK_SITE,
        SPEED_SITE,
        CAM_SITE,
        FIELD_SITE,
        BATTLE_SITE,
        Q.PAD_SITE,
        SYS_ROWS_SITE,
        SYS_DEFAULT_J,
        0x800290F4,
        0x800290FC,
        0x80029100,
        FRONT_A,
        FRONT_A + 4,
        FRONT_B,
        FRONT_B + 4,
    }
    return ranges, words


def kc(t):
    """줄 글 → 코드열. 「　」(전각 빈 글자)는 원본 코드 0 — 값 줄 정렬 채움에 쓴다."""
    out = []
    for i, part in enumerate(t.split("　")):
        if i:
            out.append(0)
        if part:
            out += uitext.kr_codes(part)
    return out


NODESC = "-"  # 설명이 없는 아이템 줄(마스터 12-07 「설명 없음」이 아니라 「-」 한 글자, 창은 그대로)


def chars():
    return "".join(ROWS) + MENU_LABEL + "".join(Q.SUFFIX) + NODESC + "+-"  # 「+-」 = 장비 능력치 줄 부호


PARTY_LIST = 0x801F00AC  # 파티 순서 4B(인물 번호, 0x80 = 빈 자리) — qa_list.PARTY 와 같은 칸


def _exp(label):
    """경험치 증가 — 누를 때마다 **지금 파티원**(파티 순서 4칸, 0x80 = 빈 자리)의 무술·마술 경험에 1000(= 한 레벨)을 **더한다**(누적, 마스터 12-02 「sfc 누적방식 전 기종」 · 12-07 「현재 파티원에 대해서만」). 인물 기록 = 0x8007BA30 + 번호 × 0x28(경험 +0x14·+0x18, 번호 0 = 어빈). 레벨은 승리 정산에서 1 + 경험/1000(최대 17)으로 한꺼번에 오른다(실측 12-02) — 5번 누르면 다음 승리 때 5레벨. 65535 를 넘기지 않는다."""
    # 0x8007BA44 = 0x80080000 − 0x45BC · 0x801F00AC = 0x801F0000 + 0xAC(+ 칸 번호) — ori 를 아끼려 즉치 오프셋으로 읽는다(디버그 본체 자리 한계)
    return f"""
    lui $t0, {Q.hi(PARTY_LIST):#x}
    addiu $t5, $zero, 3
{label}_P:
    lb $t6, {Q.lo(PARTY_LIST):#x}($t0)
    addiu $t0, $t0, 1
    bltz $t6, {label}_N
    sll $t1, $t6, 3
    sll $t7, $t6, 5
    addu $t1, $t1, $t7
    lui $t2, 0x8008
    addu $t1, $t1, $t2
    addiu $t8, $zero, 2
{label}_E:
    lhu $t2, -{0x80080000 - Q.EXP1:#x}($t1)
    addiu $t8, $t8, -1
    addiu $t2, $t2, 1000
    srl $t4, $t2, 16
    subu $t4, $zero, $t4
    or $t2, $t2, $t4
    sh $t2, -{0x80080000 - Q.EXP1:#x}($t1)
    bne $t8, $zero, {label}_E
    addiu $t1, $t1, 4
{label}_N:
    bne $t5, $zero, {label}_P
    addiu $t5, $t5, -1
"""


def _money(label):
    """소지금(로제) +10000 — 화면은 7자리(9,999,999)까지라 그 위로는 올리지 않는다(10,020,000 이 「0020000」 으로 돌았다, 11-28)."""
    return f"""
    lui $t1, {Q.hi(Q.MONEY):#x}
    ori $t1, $t1, {Q.lo(Q.MONEY):#x}
    lw $t2, 0($t1)
    nop
    addiu $t2, $t2, 10000
    lui $t3, 0x98
    ori $t3, $t3, 0x967f
    sltu $t4, $t3, $t2
    beq $t4, $zero, {label}_OK
    nop
    move $t2, $t3
{label}_OK:
    sw $t2, 0($t1)
"""


MAPTAB, NMAPS = 0x80087808, 371  # 8B 항목(이름 7자 + 1) — 끝 항목은 `ZZZZZZZ`
VMRUN = 0x80056F04  # 이벤트 VM 실행 함수(a0 = 스크립트 주소, a1 = -1, a2) — 필드 루프가 이벤트를 돌릴 때 부르는 그 함수
VM_PC, OP14 = (
    0x800C65E8,
    0x80046F88,
)  # 이벤트 VM 프로그램 카운터 · 맵 이동 연산(0x14) 핸들러 — 연산 바이트 다음부터 읽는다


def _warp_fn(dirtab, argtab, buf, wrec, wdat):
    """예약된 워프 실행 함수(a0 = 상태구역) — ctl+24 가 가리키는 자료(5B: 맵 번호 9비트+방향 번호 3비트 u16 · 입구 인자 3)대로 게임 자신의 이동 연산(0x14) 핸들러를 직접 불러 이동한다(조건 없음).
    핸들러는 VM PC 에서 [방향, 길이 7, 이름 7자, 인자 3] 을 읽는다 — 스택에 지어 PC 를 꽂고, 불러 뒤 PC 를 되돌린다(이름은 워드 정렬 복사, 인자는 이름 뒤 8번째 바이트부터)."""
    return f"""
WFN:
    addiu $sp, $sp, -32
    sw $ra, 28($sp)
    sw $s2, 24($sp)
    lw $t0, 24($a0)
    nop
    lhu $t1, 0($t0)
    lui $t2, {Q.hi(wrec):#x}
    ori $t2, $t2, {Q.lo(wrec):#x}
    subu $t2, $t0, $t2
    srl $t2, $t2, 1
    addiu $t2, $t2, 1
    sb $t2, {POST_ROW}($a0)
    sh $zero, {POST_CNT}($a0)
    lbu $t2, {SKIP_OFF}($a0)
    lui $t3, {wdat >> 16:#x}
    ori $t3, $t3, {wdat & 0xFFFF:#x}
    sb $t2, 17($t3)
    addiu $t2, $zero, 1
    sb $t2, {SKIP_OFF}($a0)
    lui $t4, {Q.hi(argtab):#x}
    ori $t4, $t4, {Q.lo(argtab):#x}
    srl $t3, $t1, 12
    sll $t2, $t3, 1
    addu $t3, $t3, $t2
    addu $t4, $t4, $t3
    lbu $t5, 0($t4)
    lbu $t6, 1($t4)
    lbu $t7, 2($t4)
    srl $t3, $t1, 9
    andi $t3, $t3, 7
    lui $t2, {Q.hi(dirtab):#x}
    ori $t2, $t2, {Q.lo(dirtab):#x}
    addu $t2, $t2, $t3
    lbu $t3, 0($t2)
    andi $t0, $t1, 0x1ff
    lui $t4, {Q.hi(MAPTAB):#x}
    ori $t4, $t4, {Q.lo(MAPTAB):#x}
    sll $t0, $t0, 3
    addu $t4, $t4, $t0
    lw $t0, 0($t4)
    lw $t1, 4($t4)
    lui $t8, {Q.hi(buf):#x}
    ori $t8, $t8, {Q.lo(buf):#x}
    sw $t0, 4($t8)
    sw $t1, 8($t8)
    sb $t5, 11($t8)
    sb $t6, 12($t8)
    sb $t7, 13($t8)
    sb $t3, 2($t8)
    addiu $t3, $zero, 7
    sb $t3, 3($t8)
    addiu $t3, $zero, 0x14
    sb $t3, 1($t8)
    lui $t7, 0x801f
    addiu $t3, $t8, 1
    sw $t3, 0x24c($t7)
    lw $s2, 24($sp)
    lw $ra, 28($sp)
    nop
    jr $ra
    addiu $sp, $sp, 32
"""


def _stub(ctl):
    """필드 접촉 판정 호출 자리의 대리인 — ctl+28 이 0 이면 원래 함수로 점프(ra 그대로), 아니면 그냥 돌아온다."""
    return f"""
STUB:
    lui $t0, {Q.hi_adj(ctl + SKIP_OFF):#x}
    lbu $t0, {Q.lo(ctl + SKIP_OFF):#x}($t0)
    nop
    beq $t0, $zero, GO
    nop
    jr $ra
    nop
GO:
    j {FIELD_FN:#x}
    nop
"""


def _battle_stub(ctl):
    """VM 전투 연산 핸들러 입구의 대리인 — 전투 없음(ctl+28)이 1 이고 지금 연산이 `BLOCK_OP` 이면 핸들러를 통째로 건너뛴다: 피연산자 한 바이트만 지나고 전투 결과 변수(`0x800C6F1C`)에 「이김」(3)을 넣고 돌아온다(핸들러가 파티 개체에 켜는 「전투 중」 표시 `0x2000` 도 안 켜서 걷기가 안 멎는다). 아니면 원래 첫 줄을 하고 핸들러 둘째 줄로 이어 간다."""
    return f"""
BSTUB:
    lui $t1, 0x800c
    lbu $t1, {OPCODE_ADDR & 0xFFFF:#x}($t1)
    lui $t0, {Q.hi_adj(ctl + SKIP_OFF):#x}
    lbu $t0, {Q.lo(ctl + SKIP_OFF):#x}($t0)
    addiu $t1, $t1, -{BLOCK_OP}
    sltiu $t1, $t1, 1
    and $t1, $t1, $t0
    beq $t1, $zero, BGO
    lui $t2, 0x800c
    lw $t3, 0x65e8($t2)
    addiu $t4, $zero, 3
    addiu $t3, $t3, 1
    sw $t3, 0x65e8($t2)
    sh $t4, 0x6f1c($t2)
    jr $ra
    move $v0, $zero
BGO:
    j {BATTLE_RET:#x}
    addiu $sp, $sp, -0x60
"""


def _wall_stub(ctl, fchk):
    """걸음 판정(`0x8001c4dc`)의 지형 높이 조회 대리인 — 벽 통과 켬 + 방향키 걸음일 때만 탄다(아니면 원판 조회로 점프).
    계약(마스터 12-04): 방향키 걸음은 지형·높이·바닥 유무와 무관하게 통과한다. 높이 h 를 고르고 도착 칸 검사(`WFCHK`, `_clamp_fn`)로 넘긴다.
    ① 원판 조회가 바닥을 내고 단차가 원판 허용(−4~+1)이면 그 값(끔과 같은 걸음 — 다리 밑·계단은 동선대로).
    ②′ 아니면 지금 높이 +1 부터 아래 여섯 층 안의 바닥(나무 지붕·처마 밑 지면처럼 **머리 위에 덩어리가 있어도 발 높이에 설 곳이 있으면 그 층** — 덮개 위로 올라서지 않는다, 마스터 12-04).
    ② 그것도 없으면 같은 땅 줄을 맨 위(`WALL_TOPZ`)부터 5씩 내려 훑어 찾은 첫 바닥(조회는 화면 줄 y 에서 땅 기둥을 6층 훑으므로 시작 높이 zs 로 물을 땐 y+(z−zs)).
    ③ 어느 높이에도 바닥이 없으면(공중·절벽 너머) 지금 높이 그대로.
    틀 56B: 28 ra · 32 x · 36 y · 40 강제 걸음 표시(0 = 원판이 허용한 걸음) · 44 dx · 48 돌려줄 값 · 52 되짚었나 · 72 dy(호출자 스택 인자, 16·20 에 복사)."""
    return f"""
WSTUB:
    lui $t0, {Q.hi_adj(ctl + WALL_OFF):#x}
    lbu $t0, {Q.lo(ctl + WALL_OFF):#x}($t0)
    lui $t1, {Q.hi_adj(ctl + PADF_OFF):#x}
    lbu $t1, {Q.lo(ctl + PADF_OFF):#x}($t1)
    nop
    and $t0, $t0, $t1
    beq $t0, $zero, WGO
    nop
    addiu $sp, $sp, -56
    sw $ra, 28($sp)
    sw $a0, 32($sp)
    sw $a1, 36($sp)
    sw $a3, 44($sp)
    sw $zero, 52($sp)
    sw $zero, 40($sp)
    lw $t0, 72($sp)
    lw $t1, 76($sp)
    sw $t0, 16($sp)
    jal {WALL_FN:#x}
    sw $t1, 20($sp)
    andi $t3, $v0, 0xffff
    ori $t4, $zero, 0xffff
    beq $t3, $t4, WSCAN
    sltiu $t5, $t3, 2
    bne $t5, $zero, WSCAN
    lhu $t6, 0xa($s0)
    nop
    subu $t7, $t3, $t6
    addiu $t7, $t7, 4
    andi $t7, $t7, 0xffff
    sltiu $t7, $t7, 6
    bne $t7, $zero, WCHK
    nop
WSCAN:
    lhu $t0, 0xa($s0)
    lw $a1, 36($sp)
    lw $a0, 32($sp)
    addiu $a1, $a1, -1
    lw $a3, 44($sp)
    sw $sp, 40($sp)
    jal {WALL_FN:#x}
    addiu $a2, $t0, 1
    andi $t3, $v0, 0xffff
    ori $t4, $zero, 0xffff
    beq $t3, $t4, WTOP
    sltiu $t5, $t3, 2
    beq $t5, $zero, WCHK
    nop
WTOP:
    addiu $t0, $zero, {WALL_TOPZ}
WSL:
    sw $t0, 40($sp)
    lhu $t6, 0xa($s0)
    lw $a1, 36($sp)
    lw $a0, 32($sp)
    addu $a1, $a1, $t6
    subu $a1, $a1, $t0
    lw $a3, 44($sp)
    jal {WALL_FN:#x}
    move $a2, $t0
    andi $t3, $v0, 0xffff
    ori $t4, $zero, 0xffff
    beq $t3, $t4, WSN
    sltiu $t5, $t3, 2
    beq $t5, $zero, WCHK
    nop
WSN:
    lw $t0, 40($sp)
    nop
    addiu $t0, $t0, -5
    slti $t1, $t0, 2
    beq $t1, $zero, WSL
    nop
    lhu $v0, 0xa($s0)
    nop
    move $t3, $v0
WCHK:
    j {fchk:#x}
    sw $v0, 48($sp)
WGO:
    j {WALL_FN:#x}
    nop
"""


def _clamp_fn(cnt, ent):
    """`CLAMPFN` = 프레임 훅 사슬의 자리(a0 = 상태구역, 걸음 뒤 좌표 보정은 없다) — `CPRE`(벽 통과 켬이고 **걸음이 끝나 서 있는 프레임**(개체 +0x18 = 걸음 진행 셈이 0)에만 — 걸음·낙하 도중엔 좌표가 칸 사이라 발밑 조회가 빈 칸을 읽어 계단에서 순간적으로 맨 앞으로 튀었다, 마스터 12-04): **지금 선 칸·지금 높이가 원판 기준으로 설 수 있는 자리인가**를 원판 높이 조회(제자리 dx=dy=0)로 묻고, 발밑 여섯 층 안에 바닥이 없고(벽·건물 속, 공중) 마지막 걸음이 강제 걸음(`STEPF_OFF`)이었으면 「맨 앞 그리기」(`FORCED_OFF`)를 켜고 아니면 끈다(낙하 중에도 착지 뒤와 같은 그림) — 강제 걸음을 기억하는 대신 현재 자리로 판정하므로 계단 전환·낙하·맵 전환 뒤에 남지 않는다(마스터 12-04 두 캡처). 그 뒤 `_post_fn` 으로 넘긴다.
    `WFCHK`(CLAMPFN+8) = 도착 칸 검사 앞 절반. 틀은 `_wall_stub` 것, t3 = 고른 높이 h, s0 = 개체. 거부는 0xFFFF 를 돌려주고 틀을 걷는다(`FREF`).
    ① 방향: 누른 방향 성분이 하나도 없는 걸음(엔진이 막힌 걸음 대신 시도하는 옆·뒤 미끄러짐)은 거부 — 켬에선 곧장 가는 걸음이 지형에 안 막히므로 미끄러짐은 한계에 닿았을 때만 나오고, 그게 맵 끝을 따라 오가는 흔들림이었다.
    ② 도착 칸 = (x+dx, y+dy−(h−z)) — 좌표 y 는 높이만큼 위로 투영된 줄이다. 맵 밖([왼쪽 끝, 오른쪽 끝) × [위 끝, 아래 끝))이면 거부.
    ③ 화면: 도착 칸의 화면 좌표(칸×16 − 카메라 `0x801F346A`·`346C` − 높이×2)가 x [0, 304] · y [−40, 224] 밖이고 그 바깥쪽으로 가는 걸음이면 거부(주인공이 화면에서 사라지지 않게).
    ②′ 개체: **강제 걸음**(원판이 지형 때문에 막은 걸음, 틀 40 ≠ 0)의 도착 칸에 개체(NPC·보물상자·문 — 원판 겹침 검사와 같은 표지 `(표지 & 0x8480) == 0x8000`)가 같은 화면 칸(줄이 같고 x 차 ≤ 1)에 있으면 거부 — 높이가 다르면 원판 겹침 검사(높이 ±2)가 안 걸려 사람 위에 겹쳐 섰다(마스터 12-04 「사람 위에서 말걸면 사람을 덮어버리네」). 원판이 허용한 걸음은 원판 겹침 검사가 그대로 막는다(벽 통과가 넘는 것은 지형뿐).
    뒤 절반(`_chk2_fn`)이 그림 있는 칸을 본다.
    거부(`FREF`)는 한 번 되짚는다: 고른 높이(맨 위 층)로 간 도착 칸이 한계에 걸리면 **지금 높이 그대로**(벽 속·건물 속을 같은 높이로 지나감)로 다시 검사하고, 그것도 걸리면 그때 거부(틀 52 = 되짚었나). 높은 건물·절벽은 맨 위 층이 화면 위로 나가 거부되던 것(CT01000 (82,35) 실측)을 지나가게 한다."""
    return f"""
CLAMPFN:
    j CPRE
    nop
WFCHK:
    lhu $t6, 0xa($s0)
    lw $a0, 32($sp)
    lw $t0, 44($sp)
    lw $a1, 36($sp)
    lw $t1, 72($sp)
    lui $t7, 0x801f
    lw $t2, 0x250($t7)
    beq $t0, $zero, PY
    andi $t4, $t0, 0x8000
    beq $t4, $zero, PX1
    andi $t5, $t2, 0x2000
    andi $t5, $t2, 0x8000
PX1:
    bne $t5, $zero, POK
    nop
PY:
    beq $t1, $zero, FREF
    andi $t4, $t1, 0x8000
    beq $t4, $zero, PY1
    andi $t5, $t2, 0x4000
    andi $t5, $t2, 0x1000
PY1:
    beq $t5, $zero, FREF
    nop
POK:
    addu $a0, $a0, $t0
    sll $a0, $a0, 16
    sra $a0, $a0, 16
    addu $a1, $a1, $t1
    subu $t4, $t3, $t6
    subu $a1, $a1, $t4
    sll $a1, $a1, 16
    sra $a1, $a1, 16
    lh $t2, -0x38e($t7)
    lh $t4, -0x352($t7)
    slt $t5, $a0, $t2
    bne $t5, $zero, FREF
    slt $t5, $a0, $t4
    beq $t5, $zero, FREF
    lh $t2, -0x12e($t7)
    lh $t4, -0x3c0($t7)
    slt $t5, $a1, $t2
    bne $t5, $zero, FREF
    slt $t5, $a1, $t4
    beq $t5, $zero, FREF
    nop
    j {ent:#x}
    nop
FREF:
    lw $t4, 52($sp)
    lhu $t3, 0xa($s0)
    bne $t4, $zero, FREF2
    nop
    sw $sp, 52($sp)
    j WFCHK
    sw $t3, 48($sp)
FREF2:
    lw $ra, 28($sp)
    ori $v0, $zero, 0xffff
    jr $ra
    addiu $sp, $sp, 56
CPRE:
    lbu $t0, {WALL_OFF}($a0)
    lui $t1, {HERO_ENT >> 16:#x}
    beq $t0, $zero, CJ
    ori $t1, $t1, {HERO_ENT & 0xFFFF:#x}
    lh $t2, 0x18($t1)
    nop
    bne $t2, $zero, CJ
    nop
    addiu $sp, $sp, -40
    sw $ra, 28($sp)
    sw $a0, 32($sp)
    sw $zero, 16($sp)
    sw $zero, 20($sp)
    lhu $a0, 6($t1)
    lhu $a1, 8($t1)
    lhu $a2, 0xa($t1)
    jal {WALL_FN:#x}
    move $a3, $zero
    lui $t1, {HERO_ENT >> 16:#x}
    ori $t1, $t1, {HERO_ENT & 0xFFFF:#x}
    lhu $t2, 0xa($t1)
    lw $a0, 32($sp)
    andi $v0, $v0, 0xffff
    addiu $v0, $v0, -2
    sltiu $t3, $v0, 0x7ffe
    sltiu $t3, $t3, 1
    lbu $t4, {STEPF_OFF}($a0)
    nop
    and $t3, $t3, $t4
    sb $t3, {FORCED_OFF}($a0)
    lw $ra, 28($sp)
    nop
    addiu $sp, $sp, 40
CJ:
    j {cnt:#x}
    nop
"""


DESC_OFF = 37  # ctl+37 = 아이템 설명 창 번호 + 1(0 = 안 떠 있음)
DESC_FN = {
    "CLOSE": 0x80016074,
    "OPEN": 0x80015B20,
    "WAIT": 0x8005805C,
    "LINES": 0x80025084,
    "DRAW": 0x8003EF08,
}
ITEMFLAG = 0x8007E5F0  # 아이템 구조체 표(10B 항목) — +2 의 윗 니블이 0 이 아니면 장비류(가방 「보기」가 장비 보기 창으로 보낸다)
EQ_NAME_SITE = (0x800255BC, 0x800255C0, 0x800255D8)  # 장비 보기 창이 능력치 이름 표(u16 오프셋)를 싣는 `lui v1` · `addiu v1,v1,표` · 이름 기준 보정 `addiu v1,v1,-0x5c`
EQ_TYPE_SITE = (0x8002518C, 0x800251B0)  # 같은 함수가 「한손용」「양손용」 글(4코드 둘)을 싣는 `lui v0` · `addiu t2,v0,글`


DESC_SITE = (0x80025A40, 0x80025A44)  # 원판 가방 「보기」가 설명 표 기준 주소를 싣는 `lui a1` · `addiu a1,a1,기준` — 한글판은 표를 옮겨 값이 다르다(빌드 결과에서 읽는다)


def desc_tab(exe):
    """설명 표(줄 글 포인터 표) 기준 주소 — 이 빌드의 「보기」가 쓰는 값을 그대로 읽는다."""
    lui = struct.unpack_from("<I", exe, halfwidth._off(DESC_SITE[0]))[0]
    add = struct.unpack_from("<I", exe, halfwidth._off(DESC_SITE[1]))[0]
    assert lui >> 16 == 0x3C05 and add >> 16 == 0x24A5, "설명 표 기준 주소 자리가 예상과 다르다"
    imm = add & 0xFFFF
    return ((lui & 0xFFFF) << 16) + (imm - 0x10000 if imm >= 0x8000 else imm)


DESC_ENTRIES, DESC_FMT = 0x80081B50, 0x80081E88  # 설명 항목 표(8B × 103 — 번호·퀘스트 변수·플래그 비트·시작 줄)·줄 제어 표(바이트 — 낮은 반바이트 1 줄바꿈 · 2 쪽 넘김, 0xFF 끝)


def check_desc_pages(exe):
    """모든 설명 항목의 첫 쪽(쪽 넘김 앞)이 4줄 이하인지 — 줄 목록은 [줄·제어]쌍 + 끝 줄이라 쪽 넘김이 없으면 제어 수 + 1 줄이 그려진다. `DLINESFN` 은 4줄 창에서 키를 안 기다리게 쪽 넘김에서만 자르므로, 4줄을 넘는 항목이 있으면 중단(줄 수로도 잘라야 한다)."""
    t = halfwidth._off(DESC_ENTRIES)
    f = halfwidth._off(DESC_FMT)
    for i in range(103):
        start = struct.unpack_from("<H", exe, t + 8 * i + 6)[0]
        n, j, broke = 0, start, False
        while exe[f + j] != 0xFF:
            n += 1
            if exe[f + j] & 0xF == 2:
                broke = True
                break
            j += 1
        lines = n if broke else n + 1
        if lines > 4:
            raise SystemExit(f"🔴 설명 항목 {i}(시작 줄 {start}) 의 첫 쪽이 {lines}줄 — DLINESFN 이 줄 수로도 잘라야 한다")


REP_OFF = 39  # ctl+39 = 방향키 자동 반복 세기(원판 메뉴와 같다 — 눌린 방향이 바뀌면 24, 같은 방향이 이어지면 줄어 0 에서 한 번 입력 + 3 으로 다시)


def _rep_fn():
    """`REPFN(a0 = ctl, a1 = 지금 패드 상태, a2 = 앞 프레임 패드 상태)` → v0 = 이번 프레임에 **반복으로** 더 눌린 것으로 칠 방향 비트. 원판 패드 갱신 함수(0x80057E48)의 방향키 자동 반복을 그대로 옮겼다 — 처음 누르면 즉시 한 번(호출쪽 새로 눌림 비트), 24프레임 뒤 한 번, 그 뒤 4프레임마다(마스터 12-07 「디버그 메뉴 커서도 누르고 있으면 계속 움직이게」 — 원판 입력은 디버그 창이 입력을 가져가는 동안 0 이라 못 빌린다). 실측 원판: 0·25·29·33… 프레임."""
    return f"""
REPFN:
    andi $t0, $a1, 0xf000
    andi $t1, $a2, 0xf000
    lbu $t2, {REP_OFF}($a0)
    bne $t0, $t1, RPCH
    move $v0, $zero
    bne $t2, $zero, RPDEC
    addiu $t2, $t2, -1
    addiu $t2, $zero, 3
    sb $t2, {REP_OFF}($a0)
    jr $ra
    move $v0, $t0
RPDEC:
    sb $t2, {REP_OFF}($a0)
    jr $ra
    nop
RPCH:
    addiu $t2, $zero, 24
    sb $t2, {REP_OFF}($a0)
    jr $ra
    nop
"""


def _name_tab(exe):
    """장비 보기 창이 쓰는 능력치 이름 — (u16 오프셋 표 주소, 이름 기준 보정). 이름 = 표 주소 + 보정 + (오프셋 & 0xFFFE) — 이 빌드의 함수가 쓰는 값을 그대로 읽는다(한글판이 표를 옮겼으면 그 값)."""

    def imm(a):
        w = struct.unpack_from("<I", exe, halfwidth._off(a))[0]
        v = w & 0xFFFF
        return w, v - 0x10000 if v >= 0x8000 else v

    lui, add, adj = EQ_NAME_SITE
    wl, _ = imm(lui)
    wa, ia = imm(add)
    wj, ij = imm(adj)
    assert wl >> 16 == 0x3C03 and wa >> 16 == 0x2463 and wj >> 16 == 0x2463, "능력치 이름 표 자리가 예상과 다르다"
    return ((wl & 0xFFFF) << 16) + ia, ij


def _type_str(exe):
    """「한손용」「양손용」 글(4코드 둘, 8B 간격) 주소."""
    wl = struct.unpack_from("<I", exe, halfwidth._off(EQ_TYPE_SITE[0]))[0]
    wa = struct.unpack_from("<I", exe, halfwidth._off(EQ_TYPE_SITE[1]))[0]
    assert wl >> 16 == 0x3C02 and wa >> 16 == 0x244A, "한손용 글 자리가 예상과 다르다"
    return ((wl & 0xFFFF) << 16) + (wa & 0xFFFF)


def check_equip_lines(exe):
    """모든 장비 구조체가 일반 설명 창(4줄)에 들어가는지 — 줄 = (무기면 한손용·양손용) + 기본 능력치(+4 바이트 ≠ 0) + 능력치 쌍 둘(값 ≠ 0). 최대 4. 아니면 중단(한 줄에 둘씩 묶기가 필요하다)."""
    t = halfwidth._off(ITEMFLAG)
    worst = 0
    for i in range(1, 220):
        b = exe[t + 10 * i : t + 10 * i + 10]
        if not b[2] & 0xF0:
            continue
        n = (1 if b[2] & 0x80 else 0) + (1 if b[4] else 0) + (1 if b[6] else 0) + (1 if b[8] else 0)
        worst = max(worst, n)
        if n > 4:
            raise SystemExit(f"🔴 장비 {i} 의 줄이 {n}개 — 일반 설명 창(4줄)을 넘는다")
    return worst


def _desc_fn(lines_fn, draw_fn, eq_fn, nth):
    """`DESCFN(a0 = ctl, v0 = 반환값, ra)` — 목록 다시 그리기(`LISTFILL`) 끝에서 이어받는다. 아이템 모드(2)면 커서 아이템의 설명을 하단 창에 보인다(마스터 12-07): 장비류면 한손용·능력치 줄(`DEQFN`, 이름·아이콘 줄 없이 — 일반 설명 창 하나로), 아니면 줄 목록(`DLINESFN`) → 그리기(`DDRAWFN` — 창이 이미 떠 있으면 닫지 않고 **내용만 바꿔 그린다**). 설명이 없는 아이템은 「-」 한 줄. 아이템 모드가 아니면 닫는다. 반환값 v0 는 그대로. 창 표시 바이트(ctl+37) = 창 번호 + 1."""
    f = DESC_FN
    return f"""
DESCFN:
    addiu $sp, $sp, -0xc8
    sw $ra, 0xc4($sp)
    sw $s0, 0xc0($sp)
    sw $s1, 0xbc($sp)
    sw $s2, 0xb8($sp)
    sw $s3, 0xb4($sp)
    move $s0, $a0
    move $s3, $v0
    lw $t0, 20($s0)
    addiu $t1, $zero, 2
    bne $t0, $t1, DCUR
    move $s1, $zero
    jal {nth:#x}
    lw $a3, 12($s0)
    move $s1, $v0
DCUR:
    lbu $s2, {DESC_OFF}($s0)
    beq $s1, $zero, DCLOSE
    sll $t1, $s1, 2
    addu $t1, $t1, $s1
    sll $t1, $t1, 1
    lui $t2, 0x8008
    addiu $t2, $t2, {ITEMFLAG - 0x80080000}
    addu $t1, $t1, $t2
    lbu $t1, 2($t1)
    move $a0, $s1
    andi $t1, $t1, 0xf0
    beq $t1, $zero, DL1
    addiu $a1, $sp, 0x18
    jal {eq_fn:#x}
    nop
    bne $v0, $zero, DFOUND
    move $a0, $s1
DL1:
    jal {lines_fn:#x}
    addiu $a1, $sp, 0x18
DFOUND:
    move $a1, $v0
    move $a0, $s0
    jal {draw_fn:#x}
    move $a2, $v1
    j DEND
    nop
DCLOSE:
    beq $s2, $zero, DEND
    andi $a0, $s2, 0x7f
    addiu $a0, $a0, -1
    sb $zero, {DESC_OFF}($s0)
    jal {f["CLOSE"]:#x}
    nop
DEND:
    move $v0, $s3
    lw $ra, 0xc4($sp)
    lw $s0, 0xc0($sp)
    lw $s1, 0xbc($sp)
    lw $s2, 0xb8($sp)
    lw $s3, 0xb4($sp)
    jr $ra
    addiu $sp, $sp, 0xc8
"""


def _equip_lines_fn(typestr, stat_fn):
    """`DEQFN(a0 = 아이템 번호, a1 = 버퍼 0x98B)` → v0 = 줄 글 표(버퍼 자체: u16 오프셋 + 글 — 줄이 하나도 없으면 0 = 호출쪽이 「-」 로), v1 = 줄 목록. 장비 구조체(10B)에서 원판 장비 보기 창과 같은 줄을 만든다 — 무기(+2 비트 0x80)면 「한손용·양손용」(+9 의 비트 7), 기본 능력치(+4 ≠ 0: 무기 공격력 · 0x60 방어력 · 그 밖 마방어 자리 4), 쌍 둘(+5 번호 · +6 값, +7 · +8 — 값 ≠ 0). 한 줄 = 이름 · 공백 · 부호 · 숫자 그리기 연산(0xEEEE 값 0)이라 일반 설명 창 줄 그대로 그려진다. 줄 수 최대 4(`check_equip_lines`)."""
    return f"""
DEQFN:
    addiu $sp, $sp, -32
    sw $ra, 28($sp)
    sw $s0, 24($sp)
    sw $s1, 20($sp)
    sw $s2, 16($sp)
    sw $s3, 12($sp)
    sw $s4, 8($sp)
    move $s0, $a1
    sll $t0, $a0, 2
    addu $t0, $t0, $a0
    sll $t0, $t0, 1
    lui $s1, 0x8008
    addiu $s1, $s1, {ITEMFLAG - 0x80080000}
    addu $s1, $s1, $t0
    addiu $s2, $s0, 12
    addiu $s3, $s0, 0x80
    lbu $t0, 2($s1)
    move $s4, $zero
    andi $t1, $t0, 0x80
    beq $t1, $zero, DQMAIN
    nop
    subu $t2, $s2, $s0
    sll $t3, $s4, 1
    addu $t3, $t3, $s0
    sh $t2, 0($t3)
    sh $s4, 0($s3)
    addiu $t2, $zero, 0x8001
    sh $t2, 2($s3)
    addiu $s3, $s3, 4
    addiu $s4, $s4, 1
    lbu $t1, 9($s1)
    lui $t2, {Q.hi_adj(typestr):#x}
    srl $t1, $t1, 7
    sll $t1, $t1, 3
    addiu $t2, $t2, {Q.lo(typestr) - (0x10000 if Q.lo(typestr) >= 0x8000 else 0)}
    addu $t2, $t2, $t1
    lw $t3, 0($t2)
    lw $t4, 4($t2)
    sw $t3, 0($s2)
    sw $t4, 4($s2)
    addiu $t3, $zero, -1
    sh $t3, 8($s2)
    addiu $s2, $s2, 10
DQMAIN:
    lbu $a1, 4($s1)
    lbu $t0, 2($s1)
    beq $a1, $zero, DQP1
    nop
    andi $t1, $t0, 0x80
    bne $t1, $zero, DQM0
    move $a0, $zero
    andi $t1, $t0, 0x60
    bne $t1, $zero, DQM0
    addiu $a0, $zero, 1
    addiu $a0, $zero, 4
DQM0:
    jal {stat_fn:#x}
    nop
DQP1:
    lb $a1, 6($s1)
    lbu $a0, 5($s1)
    beq $a1, $zero, DQP2
    nop
    jal {stat_fn:#x}
    nop
DQP2:
    lb $a1, 8($s1)
    lbu $a0, 7($s1)
    beq $a1, $zero, DQEND
    nop
    jal {stat_fn:#x}
    nop
DQEND:
    addiu $s3, $s3, -2
    addiu $t0, $zero, -1
    sh $t0, 0($s3)
    move $v0, $s0
    bne $s4, $zero, DQRET
    addiu $v1, $s0, 0x80
    move $v0, $zero
DQRET:
    lw $ra, 28($sp)
    lw $s0, 24($sp)
    lw $s1, 20($sp)
    lw $s2, 16($sp)
    lw $s3, 12($sp)
    lw $s4, 8($sp)
    jr $ra
    addiu $sp, $sp, 32
"""


def _equip_stat_fn(ntab, nadj, spc, plus, minus):
    """`DQSTAT(a0 = 능력치 번호, a1 = 값)` — `DEQFN` 이 부르는 줄 하나 만들기(저장 레지스터 s0 버퍼 · s2 글 쓰는 곳 · s3 목록 쓰는 곳 · s4 줄 수를 호출쪽과 나눠 쓴다): 줄 시작(오프셋 표·목록) → 이름 복사 → 공백 · 부호 · 숫자 그리기 연산."""
    return f"""
DQSTAT:
    subu $t2, $s2, $s0
    sll $t3, $s4, 1
    addu $t3, $t3, $s0
    sh $t2, 0($t3)
    sh $s4, 0($s3)
    addiu $t2, $zero, 0x8001
    sh $t2, 2($s3)
    addiu $s3, $s3, 4
    addiu $s4, $s4, 1
    lui $t1, {Q.hi_adj(ntab):#x}
    sll $t0, $a0, 1
    addiu $t1, $t1, {Q.lo(ntab) - (0x10000 if Q.lo(ntab) >= 0x8000 else 0)}
    addu $t0, $t0, $t1
    lhu $t0, 0($t0)
    nop
    andi $t0, $t0, 0xfffe
    addu $t0, $t0, $t1
    addiu $t0, $t0, {nadj}
DQNM:
    lhu $t2, 0($t0)
    addiu $t0, $t0, 2
    andi $t3, $t2, 0x8000
    bne $t3, $zero, DQSG
    sh $t2, 0($s2)
    j DQNM
    addiu $s2, $s2, 2
DQSG:
    addiu $t2, $zero, {spc}
    sh $t2, 0($s2)
    slt $t3, $a1, $zero
    addiu $t2, $zero, {plus}
    beq $t3, $zero, DQNUM
    nop
    addiu $t2, $zero, {minus}
    subu $a1, $zero, $a1
DQNUM:
    sh $t2, 2($s2)
    ori $t2, $zero, 0xeeee
    sh $t2, 4($s2)
    sh $a1, 6($s2)
    sh $zero, 8($s2)
    addiu $t2, $zero, -1
    sh $t2, 10($s2)
    jr $ra
    addiu $s2, $s2, 12
"""


def _desc_lines_fn(tab, txt):
    """`DLINESFN(a0 = 아이템 번호, a1 = 버퍼)` — 원판 줄 목록(0x80025084)은 [줄·제어]쌍 + 끝 줄 하나와 -1 이다 — 쪽 넘김(제어 2)이 나오는 쌍에서 목록을 자른다(끝 -1 을 만나면 그대로)(그리기 함수가 키를 기다리지 않게 — 첫 쪽만. 쪽 넘김 앞이 4줄을 넘는 설명이 없는 것은 빌드 때 `check_desc_pages` 가 확인한다). 설명이 없으면 「-」 한 줄 목록을 쓴다. 반환 v0 = 그릴 줄 표 주소(설명 표 또는 「-」 자료)."""
    f = DESC_FN
    return f"""
DLINESFN:
    addiu $sp, $sp, -24
    sw $ra, 20($sp)
    sw $s0, 16($sp)
    sw $s1, 12($sp)
    move $s0, $a1
    addiu $t0, $zero, -1
    jal {f["LINES"]:#x}
    sh $t0, 0($a1)
    lui $s1, {Q.hi_adj(tab):#x}
    beq $v0, $zero, DLNONE
    addiu $s1, $s1, {Q.lo(tab) - (0x10000 if Q.lo(tab) >= 0x8000 else 0)}
    move $t0, $s0
    addiu $t3, $zero, -1
DTW:
    lh $t2, 0($t0)
    nop
    beq $t2, $t3, DLRET
    nop
    lh $t4, 2($t0)
    nop
    beq $t4, $t3, DLRET
    andi $t5, $t4, 0xf
    addiu $t5, $t5, -2
    bne $t5, $zero, DTW
    addiu $t0, $t0, 4
    ori $t5, $zero, 0x8005
    sh $t5, -2($t0)
    j DLRET
    sh $t3, 0($t0)
DLNONE:
    lui $s1, {Q.hi_adj(txt):#x}
    addiu $s1, $s1, {Q.lo(txt) - (0x10000 if Q.lo(txt) >= 0x8000 else 0)}
    addiu $s0, $s1, {4 + 2 * len(kc(NODESC))}
DLRET:
    move $v0, $s1
    move $v1, $s0
    lw $ra, 20($sp)
    lw $s0, 16($sp)
    lw $s1, 12($sp)
    jr $ra
    addiu $sp, $sp, 24
"""


def _desc_draw_fn():
    """`DDRAWFN(a0 = ctl, a1 = 표, a2 = 줄 목록)` — 설명 창이 안 떠 있으면 열고(원판 가방 「보기」와 같은 4·0x9e·0x18·4), 그리기 함수(바로 그리기 모드)를 부른다 — 떠 있으면 그 창에 그대로 다시 그린다(그리기 함수가 창을 비우고 쓴다 = 내용만 바뀜)."""
    f = DESC_FN
    return f"""
DDRAWFN:
    addiu $sp, $sp, -40
    sw $ra, 36($sp)
    sw $s0, 32($sp)
    sw $s1, 28($sp)
    sw $s2, 24($sp)
    move $s0, $a0
    move $s1, $a1
    move $s2, $a2
    lbu $t0, {DESC_OFF}($s0)
    nop
    bne $t0, $zero, DDGOT
    addiu $v0, $t0, -1
DDOPEN:
    addiu $a0, $zero, 4
    addiu $a1, $zero, 0x9e
    addiu $a2, $zero, 0x18
    jal {f["OPEN"]:#x}
    move $a3, $a0
    sll $v0, $v0, 16
    sra $v0, $v0, 16
    bltz $v0, DDRET
    nop
DDNEW:
    addiu $t0, $v0, 1
    sb $t0, {DESC_OFF}($s0)
DDGOT:
    sll $t0, $v0, 2
    addu $t0, $t0, $v0
    sll $t0, $t0, 2
    addu $t0, $t0, $v0
    sll $t0, $t0, 1
    lui $a0, 0x801f
    addiu $a0, $a0, -0x638
    addu $a0, $a0, $t0
    move $a1, $s1
    move $a2, $s2
    addiu $a3, $sp, 0x14
    addiu $t0, $zero, -1
    sh $t0, 0x14($sp)
    addiu $t0, $zero, 1
    jal {f["DRAW"]:#x}
    sw $t0, 0x10($sp)
DDRET:
    lw $ra, 36($sp)
    lw $s0, 32($sp)
    lw $s1, 28($sp)
    lw $s2, 24($sp)
    jr $ra
    addiu $sp, $sp, 40
"""


def _count_fn(pst, snap):
    """`CNTFN` — 프레임 훅 사슬 끝(`CLAMPFN` 이 넘긴다, a0 = 상태구역). 벽 통과 켬 · 서 있음(걸음 셈 0) · 방향키 안 누름이 12프레임 이어지면 한 번 `SNAPFN`(그 자리 원판 땅 높이로 맞춤), 아니면 세기를 0 으로. 그 뒤 `_post_fn` 으로."""
    return f"""
CNTFN:
    lbu $t0, {WALL_OFF}($a0)
    lui $t1, {HERO_ENT >> 16:#x}
    ori $t1, $t1, {HERO_ENT & 0xFFFF:#x}
    beq $t0, $zero, CSX
    lh $t2, 0x18($t1)
    lui $t7, 0x801f
    bne $t2, $zero, CSX
    lw $t2, 0x250($t7)
    lbu $t3, {IDLE_OFF}($a0)
    andi $t2, $t2, 0xf000
    bne $t2, $zero, CSX
    addiu $t3, $t3, 1
    addiu $t4, $t3, -12
    bne $t4, $zero, CSP
    sb $t3, {IDLE_OFF}($a0)
    j {snap:#x}
    nop
CSX:
    sb $zero, {IDLE_OFF}($a0)
CSP:
    j {pst:#x}
    nop
"""


def _snap_fn(pst):
    """`SNAPFN` — 벽 통과 켬이고 12프레임 서 있으면(`CLAMPFN` 의 `CPRE` 가 센다) 주인공 위쪽에서 가장 가까운 땅 높이로 올라선다(지금 높이 +6 부터 6 씩 +60 까지 지형 조회, 처음 잡힌 바닥이 지금 높이 +1 보다 높을 때만 — 이미 땅이면 그대로. 위에 바닥이 없으면 지금 높이 +1 부터 5 씩 내려 훑어 처음 잡히는 바닥으로 내려선다 = 높이만 높게 남아 뜬 경우). 계단 밑 층으로 벽을 빠져나온 뒤 높이가 낮게 남아 NPC 대화(높이 ±2)가 안 되던 것(마스터 12-06). 맞추면 맨 앞 표시를 끈다 = 원판 그리기 순서."""
    return f"""
SNAPFN:
    addiu $sp, $sp, -48
    sw $ra, 44($sp)
    sw $a0, 40($sp)
    sw $s0, 36($sp)
    sw $s1, 32($sp)
    sw $s3, 28($sp)
    lui $s3, {HERO_ENT >> 16:#x}
    ori $s3, $s3, {HERO_ENT & 0xFFFF:#x}
    move $s1, $zero
    lhu $t0, 0xa($s3)
    nop
    addiu $s0, $t0, 6
CSL:
    lhu $t0, 0xa($s3)
    lhu $a0, 6($s3)
    lhu $t1, 8($s3)
    bne $s1, $zero, CSDN
    nop
    addiu $t2, $t0, 60
    slt $t2, $t2, $s0
    beq $t2, $zero, CSP
    nop
    addiu $s1, $zero, 1
    j CSL
    addiu $s0, $t0, 1
CSDN:
    slti $t2, $s0, 2
    bne $t2, $zero, CSD
    nop
CSP:
    addu $a1, $t1, $t0
    subu $a1, $a1, $s0
    sw $zero, 16($sp)
    sw $zero, 20($sp)
    move $a3, $zero
    jal {WALL_FN:#x}
    move $a2, $s0
    andi $v0, $v0, 0xffff
    ori $t0, $zero, 0xffff
    beq $v0, $t0, CSN
    sltiu $t1, $v0, 2
    bne $t1, $zero, CSN
    lhu $t0, 0xa($s3)
    lhu $t1, 8($s3)
    bne $s1, $zero, CSC
    addiu $t2, $t0, 1
    slt $t2, $t2, $v0
    beq $t2, $zero, CSD
    nop
CSC:
    addu $t1, $t1, $t0
    subu $t1, $t1, $v0
    sh $t1, 8($s3)
    sh $v0, 0xa($s3)
    lw $a0, 40($sp)
    nop
    sb $zero, {FORCED_OFF}($a0)
    j CSD
    nop
CSN:
    beq $s1, $zero, CSL
    addiu $s0, $s0, 6
    j CSL
    addiu $s0, $s0, -11
CSD:
    lw $ra, 44($sp)
    lw $a0, 40($sp)
    lw $s0, 36($sp)
    lw $s1, 32($sp)
    lw $s3, 28($sp)
    j {pst:#x}
    addiu $sp, $sp, 48
"""


def _ent_fn(chk2, fref):
    """`WFCHK` 가운데 토막(자리 때문에 가른다) — 개체 검사(②′)와 화면 한계(③). 레지스터·틀은 `_clamp_fn` 독스트링. 통과면 `chk2`, 거부면 `fref`(`_clamp_fn` 의 `FREF`)."""
    return f"""
ENTFN:
    lw $t2, 40($sp)
    lui $t4, {HERO_ENT >> 16:#x}
    beq $t2, $zero, ENO
    ori $t4, $t4, {HERO_ENT & 0xFFFF:#x}
    addiu $t5, $zero, 63
EL:
    addiu $t4, $t4, 0x4c
    lhu $t2, 0($t4)
    lh $t8, 8($t4)
    andi $t2, $t2, 0x8480
    addiu $t2, $t2, -0x8000
    bne $t2, $zero, EN
    nop
    bne $t8, $a1, EN
    lh $t8, 6($t4)
    nop
    subu $t8, $t8, $a0
    addiu $t8, $t8, 1
    sltiu $t8, $t8, 3
    bne $t8, $zero, EREF
    nop
EN:
    addiu $t5, $t5, -1
    bne $t5, $zero, EL
    nop
ENO:
    lh $t2, 0x346a($t7)
    sll $t8, $a0, 4
    subu $t8, $t8, $t2
    sll $t0, $t0, 16
    slti $t2, $t8, 0
    beq $t2, $zero, SX1
    nop
    bltz $t0, EREF
    nop
SX1:
    slti $t2, $t8, 305
    bne $t2, $zero, SY
    nop
    blez $t0, SY
    nop
    j EREF
    nop
SY:
    lh $t2, 0x346c($t7)
    sll $t8, $a1, 4
    subu $t8, $t8, $t2
    sll $t2, $t3, 1
    subu $t8, $t8, $t2
    sll $t1, $t1, 16
    slti $t2, $t8, -40
    beq $t2, $zero, SY1
    nop
    bltz $t1, EREF
    nop
SY1:
    slti $t2, $t8, 225
    bne $t2, $zero, SOK
    nop
    blez $t1, SOK
    nop
EREF:
    j {fref:#x}
    nop
SOK:
    j {chk2:#x}
    nop
"""


def _chk2_fn(tilefn, fref, ctl):
    """`WFCHK` 뒤 절반(자리 때문에 가른다) — 도착 칸(a0, a1)에 그림이 없으면(`tilefn`) 거부 갈래(`fref` = `_clamp_fn` 의 `FREF`, 한 번 되짚음), 있으면 고른 높이(틀 48)를 돌려주고, 이 걸음이 강제 걸음(틀 40 ≠ 0)인지 `STEPF_OFF` 에 적는다.
    단 지금 칸이 이미 그림 밖이면 통과시킨다 — 밖에 놓였을 때 걸어서 돌아올 수 있어야 한다(계약: 「맵밖으로 밀려나더라도 되돌아올 수 있어야」). 안에서 밖으로 나가는 걸음은 막고, **밖에서 밖으로** 가는 걸음 가운데 강제 걸음(원판이 막은 걸음 — 원판이 허용한 걸음은 그대로)은 그림 쪽으로 가는 것만 통과시킨다(그림이 걸음 방향 곧장 1·2·4 블록 앞에 있을 때 — 필드형이 아닌 맵(칸 배열 128×80)도 같은 거리(32·16칸 단위 1·2·4 앞)로 본다. 밖에서 아무 데로나 가면 맵 크기(맵 한계 = 512×256 칸 전체) 끝까지 흰 배경으로 걸어 나갔다, 마스터 12-06 「끝으로 가다보니 흰배경」)."""
    return f"""
CHK2:
    jal {tilefn:#x}
    nop
    beq $v0, $zero, CACC
    lhu $a0, 6($s0)
    jal {tilefn:#x}
    lhu $a1, 8($s0)
    bne $v0, $zero, COUT
    nop
    j {fref:#x}
    nop
COUT:
    lui $t0, 0x801f
    lbu $t1, -0x35f($t0)
    lw $t2, 40($sp)
    addiu $t1, $t1, -82
    beq $t2, $zero, CACC
    lw $t2, 44($sp)
    lw $t3, 72($sp)
    sll $t2, $t2, 16
    sll $t3, $t3, 16
    sra $t4, $t2, 31
    sltu $t7, $zero, $t2
    or $t7, $t7, $t4
    sra $t4, $t3, 31
    sltu $t5, $zero, $t3
    or $t5, $t5, $t4
    sll $t7, $t7, 5
    sll $t5, $t5, 4
    move $t6, $zero
    addiu $t8, $zero, 128
    bne $t1, $zero, CK
    addiu $t9, $zero, 80
    addiu $t8, $zero, 512
    addiu $t9, $zero, 256
CK:
    lh $a0, 6($s0)
    lh $a1, 8($s0)
    sllv $t0, $t7, $t6
    sllv $t1, $t5, $t6
    addu $a0, $a0, $t0
    addu $a1, $a1, $t1
    sltu $t4, $a0, $t8
    beq $t4, $zero, CNX
    sltu $t4, $a1, $t9
    beq $t4, $zero, CNX
    nop
    jal {tilefn:#x}
    nop
    beq $v0, $zero, CACC
    nop
CNX:
    slti $t4, $t6, 2
    bne $t4, $zero, CK
    addiu $t6, $t6, 1
    j {fref:#x}
    nop
CACC:
    lw $t3, 48($sp)
    lhu $t6, 0xa($s0)
    andi $t3, $t3, 0xffff
    sltiu $t0, $t3, 2
    bne $t0, $zero, CLN
    slt $t0, $t3, $t6
    beq $t0, $zero, CLN
    lhu $t1, 8($s0)
    nop
    addu $t1, $t1, $t6
    subu $t1, $t1, $t3
    sh $t1, 8($s0)
    sh $t3, 0xa($s0)
CLN:
    lw $t4, 40($sp)
    lui $t5, {Q.hi_adj(ctl + STEPF_OFF):#x}
    sltu $t4, $zero, $t4
    sb $t4, {Q.lo(ctl + STEPF_OFF):#x}($t5)
    lw $ra, 28($sp)
    lw $v0, 48($sp)
    jr $ra
    addiu $sp, $sp, 56
"""


def _front_fn(ctl):
    """개체 그리기 두 자리(`FRONT_A`·`FRONT_B`)의 깊이 값 대리 — 벽 통과 켬 **이고 강제 상태(`FORCED_OFF`)** 면 주인공 깊이를 `FRONT_DEPTH` 로 올려 지형·덮개 앞에 그린다 — 원판이 허용한 걸음으로 선 칸(계단·다리 밑)에선 원판 순서 그대로(정렬 표 칸 = 0x1f8 − 깊이, 작을수록 앞)."""
    return f"""
FRA:
    lui $v0, {HERO_ENT >> 16:#x}
    ori $v0, $v0, {HERO_ENT & 0xFFFF:#x}
    bne $s6, $v0, FRA1
    lui $v0, {Q.hi_adj(ctl + WALL_OFF):#x}
    lbu $v1, {Q.lo(ctl + WALL_OFF):#x}($v0)
    lbu $v0, {Q.lo(ctl + FORCED_OFF) - (Q.hi_adj(ctl + WALL_OFF) - Q.hi_adj(ctl + FORCED_OFF)) * 0x10000:#x}($v0)
    nop
    and $v0, $v0, $v1
    nop
    beq $v0, $zero, FRA1
    nop
    addiu $a0, $zero, {FRONT_DEPTH}
FRA1:
    andi $v0, $a0, 0xffff
    j {FRONT_A + 8:#x}
    addiu $v1, $zero, 0x1f8
FRB:
    lui $v0, {HERO_ENT >> 16:#x}
    ori $v0, $v0, {HERO_ENT & 0xFFFF:#x}
    bne $s1, $v0, FRB1
    lui $v0, {Q.hi_adj(ctl + WALL_OFF):#x}
    lbu $v1, {Q.lo(ctl + WALL_OFF):#x}($v0)
    lbu $v0, {Q.lo(ctl + FORCED_OFF) - (Q.hi_adj(ctl + WALL_OFF) - Q.hi_adj(ctl + FORCED_OFF)) * 0x10000:#x}($v0)
    nop
    and $v0, $v0, $v1
    nop
    beq $v0, $zero, FRB1
    nop
    addiu $a0, $zero, {FRONT_DEPTH}
FRB1:
    lui $v0, 0x8009
    lw $v1, 0x3834($v0)
    j {FRONT_B + 8:#x}
    nop
"""


def _tile_fn():
    """도착 칸(a0, a1)에 맵 그림이 없으면 1 — 흰 배경으로 못 나가게.
    필드형 맵(맵 이름 `0x801EFCA0` 의 둘째 글자가 R — 배치표를 쓰는 맵 77곳이 전부 이 꼴이다. `0x801F0260` &0x40 은 필드 맵에서도 꺼져 있을 때가 있어 못 쓴다): 엔진이 RAM 에 풀어 둔 맵 배치표(`Map2` 본문 `0x801F1AA0`, 10B × 256 = 16×16 블록, 블록 = 32×16칸, 첫 바이트 0xFF = 그림 없음)를 직접 읽는다 — 디스크 `..\\MAP\\<맵>.MPZ` 와 같은 값이라 어림이 없다.
    그 밖의 맵: 지형 배열(`*0x80098C14`, 줄 128칸 × u16)의 칸 값이 정확히 6 이면 그림 없는 흰 칸(FT06000 실측)."""
    return f"""
TILEFN:
    lui $t0, 0x801f
    lbu $t1, -0x35f($t0)
    nop
    addiu $t1, $t1, -82
    bne $t1, $zero, TNF
    srl $t2, $a1, 4
    sll $t2, $t2, 4
    srl $t3, $a0, 5
    addu $t2, $t2, $t3
    sll $t3, $t2, 3
    sll $t2, $t2, 1
    addu $t2, $t2, $t3
    addu $t2, $t2, $t0
    lbu $t4, {MAP2_BODY & 0xFFFF:#x}($t2)
    nop
    addiu $t4, $t4, -255
    jr $ra
    sltiu $v0, $t4, 1
TNF:
    lui $t2, 0x800a
    lw $t2, -0x73ec($t2)
    sll $t3, $a1, 7
    addu $t3, $t3, $a0
    sll $t3, $t3, 1
    addu $t3, $t3, $t2
    lhu $t4, 0($t3)
    nop
    addiu $t4, $t4, -6
    jr $ra
    sltiu $v0, $t4, 1
"""


def _wall_sync(wsync):
    """「벽 통과」 줄 뒤처리 — 방금 값(ctl+29)을 인자로 `WSYNC` 를 부른다(켬 = 지금 자리를 기억 · 끔 = 높이 올려 보기, 안 되면 기억한 자리로)."""
    return f"""
    lbu $a0, {WALL_OFF}($s1)
    jal {wsync:#x}
    nop
"""


def _wall_sync_fn(dat):
    """「벽 통과」를 끌 때 부른다(a0 = 새 값). 끔(0)이면 주인공이 갇혔는지 본다 — **높이를 제 자리부터 12 칸 올려 가며** 네 이웃 칸의 지형 조회(`0x8001ae68`, 아래로 여섯 칸만 훑는다)가 한 번이라도 걸리면, 그 높이로 올려 준다(켠 채 낮은 층·낭떠러지 밑에 내려선 높이는 끈 뒤 이웃이 안 보여 한 걸음도 못 갔다, 12-02).
    훅의 줄 조각이 부르므로 쓰는 s 레지스터는 전부 스택에 맡긴다. 자료 `dat` = 이웃 (dx,dy) u16 네 쌍(+1,0)(−1,0)(0,+1)(0,−1) 16B + 켤 때 기억한 자리(유효 w@16 · x,y,z u16@20 · 맵 이름 두 워드@28)). 켠 채 낮은 층·벽 속(바닥 없는 칸)에서 끄면 높이를 올려도 이웃이 안 걸려 못 걷는다 — 그땐 켠 순간의 자리(같은 맵일 때)로 되돌린다."""
    return f"""
WSYNC:
    bne $a0, $zero, WSON
    nop
    addiu $sp, $sp, -64
    sw $ra, 60($sp)
    sw $s0, 56($sp)
    sw $s1, 52($sp)
    sw $s3, 44($sp)
    sw $s4, 40($sp)
    sw $s5, 36($sp)
    sw $s6, 32($sp)
    sw $s7, 28($sp)
    lui $s3, {HERO_ENT >> 16:#x}
    ori $s3, $s3, {HERO_ENT & 0xFFFF:#x}
    lhu $s4, 6($s3)
    lhu $s5, 8($s3)
    lhu $s6, 0xa($s3)
    lui $s1, {dat >> 16:#x}
    ori $s1, $s1, {dat & 0xFFFF:#x}
    move $s7, $zero
WSK:
    move $s0, $zero
WSD:
    addu $t0, $s1, $s0
    lhu $a3, 0($t0)
    lhu $t1, 2($t0)
    move $a0, $s4
    sw $t1, 16($sp)
    sw $zero, 20($sp)
    move $a1, $s5
    jal {WALL_FN:#x}
    addu $a2, $s6, $s7
    andi $v0, $v0, 0xffff
    ori $t0, $zero, 0xffff
    beq $v0, $t0, WSNX
    sltiu $t1, $v0, 2
    bne $t1, $zero, WSNX
    addu $t2, $s6, $s7
    subu $t2, $v0, $t2
    addiu $t2, $t2, 4
    andi $t2, $t2, 0xffff
    sltiu $t2, $t2, 6
    bne $t2, $zero, WSHIT
    nop
WSNX:
    slti $t0, $s0, 12
    bne $t0, $zero, WSD
    addiu $s0, $s0, 4
    slti $t0, $s7, 12
    bne $t0, $zero, WSK
    addiu $s7, $s7, 1
    lw $t0, 16($s1)
    nop
    beq $t0, $zero, WSDONE
    lui $t1, 0x801f
    lw $t2, -0x360($t1)
    lw $t3, -0x35c($t1)
    lw $t0, 28($s1)
    nop
    bne $t0, $t2, WSDONE
    lw $t0, 32($s1)
    nop
    bne $t0, $t3, WSDONE
    lhu $t0, 20($s1)
    lhu $t1, 22($s1)
    lhu $t2, 24($s1)
    sh $t0, 6($s3)
    sh $t1, 8($s3)
    j WSDONE
    sh $t2, 0xa($s3)
WSHIT:
    beq $s7, $zero, WSDONE
    addu $t0, $s6, $s7
    sh $t0, 0xa($s3)
WSDONE:
    lw $ra, 60($sp)
    lw $s0, 56($sp)
    lw $s1, 52($sp)
    lw $s3, 44($sp)
    lw $s4, 40($sp)
    lw $s5, 36($sp)
    lw $s6, 32($sp)
    lw $s7, 28($sp)
    jr $ra
    addiu $sp, $sp, 64
WSON:
    lui $v0, {dat >> 16:#x}
    ori $v0, $v0, {dat & 0xFFFF:#x}
    lui $v1, 0x801f
    lui $a2, {HERO_ENT >> 16:#x}
    ori $a2, $a2, {HERO_ENT & 0xFFFF:#x}
    lw $a1, -0x360($v1)
    lw $a3, -0x35c($v1)
    lhu $t0, 6($a2)
    lhu $t1, 8($a2)
    lhu $t2, 0xa($a2)
    sh $t0, 20($v0)
    sh $t1, 22($v0)
    sh $t2, 24($v0)
    sw $a1, 28($v0)
    sw $a3, 32($v0)
    addiu $t0, $zero, 1
    sw $t0, 16($v0)
    jr $ra
    nop
"""


def _post_fn(spot, wdat, pmv, pcam):
    """워프 도착 뒤 서는 자리 쓰기(마스터 12-02 「마을 밖에서 들어왔을 때의 위치로」) — 훅이 창이 닫힌 프레임마다 부른다(a0 = 상태구역).
    워프 실행 함수가 ctl+37 에 줄 번호+1 을 쓰고 프레임 수(ctl+38)를 0 으로 한다 → 여기서 호출 수를 센다 — 훅은 맵을 불러오는 동안엔 안 불리고 도착부터 프레임마다 불린다(실측 12-02: 도착 뒤 1호출 ≈ 1프레임). 도착 뒤 150 호출이 지나고 이벤트·대사가 없을 때(`0x800B30A4` = 0) 줄의 자리를 주인공에 쓴다(자리 없음 = 0xFFFFFFFF 이면 그대로). 1800 호출을 넘으면 포기한다. 쓴 뒤 카메라(`0x801F346A`·`346C` = 화면 왼쪽 위 칸 ×16)도 같은 자리에 맞춘다 — 카메라는 프레임당 2픽셀씩만 따라가서 먼 칸이면 한참 안 보였다(마스터 「뉴보른 캐릭터 안 보임」). 임시로 켠 전투 없음은 주인공이 처음 움직일 때(또는 3600 호출 뒤) 되돌린다 — 필드 맵에서 도착 직후 몬스터에 닿아 전투가 뜨는 것을 막는다."""
    return f"""
PSTFN:
    lbu $t0, {POST_ROW}($a0)
    nop
    beq $t0, $zero, PRET
    addiu $t2, $t0, -255
    bne $t2, $zero, PCONT
    lhu $t1, {POST_CNT}($a0)
    j {pmv:#x}
    nop
PCONT:
    lui $t3, 0x800b
    addiu $t1, $t1, 1
    sh $t1, {POST_CNT}($a0)
    slti $t2, $t1, 150
    bne $t2, $zero, PRET
    lw $t3, 0x30a4($t3)
    nop
    bne $t3, $zero, PWAIT
    lui $t4, {spot >> 16:#x}
    ori $t4, $t4, {spot & 0xFFFF:#x}
    addiu $t0, $t0, -1
    sll $t2, $t0, 1
    addu $t2, $t2, $t0
    addu $t4, $t4, $t2
    lbu $t5, 0($t4)
    lbu $t6, 1($t4)
    lbu $t7, 2($t4)
    sll $t6, $t6, 8
    or $t5, $t5, $t6
    sll $t7, $t7, 16
    or $t5, $t5, $t7
    lui $a1, {HERO_ENT >> 16:#x}
    ori $a1, $a1, {HERO_ENT & 0xFFFF:#x}
    srl $t2, $t5, 17
    andi $t2, $t2, 0x1f
    beq $t2, $zero, PDONE
    andi $t6, $t5, 0x1ff
    srl $t7, $t5, 9
    andi $t7, $t7, 0xff
    srl $t5, $t5, 22
    sh $t6, 6($a1)
    sh $t7, 8($a1)
    sh $t2, 0xa($a1)
    lui $t9, 0x801e
    sh $t6, 0x7c7c($t9)
    sh $t7, 0x7c7e($t9)
    sh $t2, 0x7c80($t9)
    sh $t5, 0x32($a1)
    addiu $sp, $sp, -16
    sw $ra, 12($sp)
    sw $a0, 8($sp)
    jal {pcam:#x}
    nop
    lui $a0, {HERO_ENT >> 16:#x}
    ori $a0, $a0, {HERO_ENT & 0xFFFF:#x}
    lui $t9, 0x801e
    jal 0x800140d8
    lh $a1, 0x7c78($t9)
    lw $a0, 8($sp)
    lw $ra, 12($sp)
    addiu $sp, $sp, 16
PDONE:
    lui $t3, {wdat >> 16:#x}
    ori $t3, $t3, {wdat & 0xFFFF:#x}
    lui $a1, {HERO_ENT >> 16:#x}
    ori $a1, $a1, {HERO_ENT & 0xFFFF:#x}
    lhu $t4, 6($a1)
    lhu $t5, 8($a1)
    sh $t4, 36($t3)
    sh $t5, 38($t3)
    addiu $t2, $zero, 255
    sb $t2, {POST_ROW}($a0)
    jr $ra
    sh $zero, {POST_CNT}($a0)
PWAIT:
    slti $t2, $t1, 1800
    beq $t2, $zero, PDONE
    nop
PRET:
    jr $ra
    nop
"""


def _pcam_fn():
    """서는 자리를 쓴 뒤 카메라(`0x801F346A`·`346C`)를 그 칸에 맞춘다 — t6 = x · t7 = y(칸), 맵 크기로 자른다. `_post_fn` 이 `jal` 로 부른다(코드 자리 때문에 따로 뺐다 12-03)."""
    return """
PCAMFN:
    lui $t8, 0x801f
    lh $t9, -0x352($t8)
    addiu $t0, $t6, -10
    sll $t0, $t0, 4
    addiu $t9, $t9, -20
    sll $t9, $t9, 4
    slt $v0, $t9, $t0
    beq $v0, $zero, PC1
    nop
    move $t0, $t9
PC1:
    bgez $t0, PC2
    nop
    move $t0, $zero
PC2:
    sh $t0, 0x346a($t8)
    lh $t9, -0x3c0($t8)
    addiu $t1, $t7, -7
    sll $t1, $t1, 4
    addiu $t9, $t9, -15
    sll $t9, $t9, 4
    slt $v0, $t9, $t1
    beq $v0, $zero, PC3
    nop
    move $t1, $t9
PC3:
    bgez $t1, PC4
    nop
    move $t1, $zero
PC4:
    jr $ra
    sh $t1, 0x346c($t8)
"""


def _post_move_fn(wdat):
    """서는 자리를 쓴 뒤 주인공이 처음 움직일 때까지(또는 3600 호출) 임시 전투 없음을 유지한다 — `_post_fn` 이 부른다(a0 = 상태구역)."""
    return f"""
PMVFN:
    lui $t3, {wdat >> 16:#x}
    ori $t3, $t3, {wdat & 0xFFFF:#x}
    lui $a1, {HERO_ENT >> 16:#x}
    ori $a1, $a1, {HERO_ENT & 0xFFFF:#x}
    lhu $t4, 6($a1)
    lhu $t5, 8($a1)
    lhu $t6, 36($t3)
    lhu $t7, 38($t3)
    bne $t4, $t6, PMV
    lhu $t1, {POST_CNT}($a0)
    bne $t5, $t7, PMV
    addiu $t1, $t1, 1
    sh $t1, {POST_CNT}($a0)
    slti $t2, $t1, 3600
    bne $t2, $zero, PMRET
    nop
PMV:
    sb $zero, {POST_ROW}($a0)
    lbu $t2, 17($t3)
    nop
    sb $t2, {SKIP_OFF}($a0)
PMRET:
    jr $ra
    nop
"""


def _chk_stub(ctl):
    """호출자의 단차 검사(결과 − 현재 높이가 −4~+1 이어야 걷기 성립) 대리인 — 벽 통과가 켜져 있으면 무조건 통과시켜 **한 번에 맨 위층까지** 오르내린다(마스터 12-01).
    진입은 `j`(지연 칸에 `sltiu v0,v0,6`) — 꺼져 있으면 그 결과 그대로 원래 흐름으로 돌아간다."""
    return f"""
CSTK:
    lui $t0, {Q.hi_adj(ctl + WALL_OFF):#x}
    lbu $t0, {Q.lo(ctl + WALL_OFF):#x}($t0)
    lui $t1, {Q.hi_adj(ctl + PADF_OFF):#x}
    lbu $t1, {Q.lo(ctl + PADF_OFF):#x}($t1)
    nop
    and $t0, $t0, $t1
    or $v0, $v0, $t0
    j {CHK_RET:#x}
    nop
"""


def _speed_stub(ctl):
    """보간 함수 입구의 대리인 — ctl+30 이 1 이고 a0(개체 번호) 가 0(플레이어)이면 a2(= a1, 지연 칸에서 복사됨)를 두 배로 한다. 거기에 부른 곳이 방향키 걸음 두 자리(돌아갈 주소 0x80041d60·0x80047a70·0x80047ab4 — a0 를 0 으로 박아 부르는 자리 셋)일 때만 — 이벤트 스크립트(자동이동)가 주인공을 옮길 땐 원판 속도(마스터 11-30)."""
    return f"""
SSTUB:
    addiu $sp, $sp, -0x50
    move $t2, $zero
    bne $a0, $zero, SGO
    lui $t1, 0x8004
    ori $t0, $t1, 0x1d60
    beq $ra, $t0, SDO
    ori $t0, $t1, 0x7a70
    beq $ra, $t0, SDO
    ori $t0, $t1, 0x7ab4
    bne $ra, $t0, SSET
    nop
SDO:
    addiu $t2, $zero, 1
SSET:
    lui $t0, {Q.hi_adj(ctl + PADF_OFF):#x}
    sb $t2, {Q.lo(ctl + PADF_OFF):#x}($t0)
    lui $t0, {Q.hi_adj(ctl + SPEED_OFF):#x}
    lbu $t0, {Q.lo(ctl + SPEED_OFF):#x}($t0)
    nop
    and $t0, $t0, $t2
    beq $t0, $zero, SGO
    nop
    sll $a2, $a2, 1
SGO:
    j {SPEED_RET:#x}
    nop
"""


def _cam_stub(ctl):
    """카메라 추적 보정 — 고속 이동이 켜져 있으면 프레임당 카메라 최대 이동량(a0)을 두 배로 한다(주인공이 두 배로 걷는데 카메라는 원래 한도라 화면이 늦던 것, 마스터 11-28).
    진입: `j` 의 지연 칸에서 원래 `lbu a0,0x2e(v0)` 가 실렸다 — 첫 줄은 a0 를 쓰지 않는다(적재 지연)."""
    return f"""
CSTUB:
    lhu $v1, 0x346c($a2)
    lui $t2, {Q.hi_adj(ctl + SPEED_OFF):#x}
    lbu $t2, {Q.lo(ctl + SPEED_OFF):#x}($t2)
    nop
    beq $t2, $zero, CGO
    nop
    sll $a0, $a0, 1
CGO:
    j {CAM_RET:#x}
    nop
"""


def _toggle(off):
    return f"""
    lbu $t2, {off}($s1)
    nop
    addiu $t3, $zero, 1
    xor $t2, $t2, $t3
    sb $t2, {off}($s1)
"""


def _mode(m):
    """워프(1)·아이템(2) 줄 — 목록 모드로 들어간다(커서·맨 윗줄 0). 다시 그리기는 공통 경로(`ACT_DONE`)가 한다."""
    return f"""
    addiu $t0, $zero, {m}
    sw $t0, 20($s1)
    sw $zero, 12($s1)
    sw $zero, 16($s1)
"""


def _check_pins(exe):
    """얹는 자리 다섯과 호출 자리들이 원판인지 — 아니면 중단."""
    for reg, nm in (
        (REGION, "본체"),
        (REGION2, "둘째"),
        (REGION3, "셋째"),
        (REGION4, "넷째"),
        (REGION5, "다섯째"),
        (REGION6, "여섯째"),
        (REGION7, "일곱째"),
        (REGION8, "여덟째"),
        (REGION9, "아홉째"),
        (REGION10, "열째"),
        (REGION11, "열한째"),
        (REGION12, "REGION12"),
        (REGION14, "REGION14"),
        (REGION15, "REGION15"),
        (REGION16, "REGION16"),
        (REGION17, "REGION17"),
        (REGION18, "REGION18"),
        (REGION19, "REGION19"),
        (REGION20, "REGION20"),
        (REGION21, "REGION21"),
    ):
        b, n, sha = reg
        o = halfwidth._off(b)
        if hashlib.sha1(bytes(exe[o : o + n])).hexdigest() != sha:
            raise SystemExit(
                f"🔴 QA 디버그 {nm} 자리 {b:#x} 가 원판이 아니다(다른 패치가 먼저 썼다)"
            )
    for site, want, nm in (
        (Q.PAD_SITE, PAD_SITE_ORIG, "패드 읽기 호출"),
        (FIELD_SITE, FIELD_SITE_ORIG, "필드 접촉 판정 호출"),
        (BATTLE_SITE, BATTLE_ORIG, "VM 전투 본체 호출"),
        (WALL_SITE, WALL_SITE_ORIG, "지형 높이 조회 호출"),
        (CHK_SITE, CHK_ORIG, "조회 결과 단차 검사"),
        (SPEED_SITE, SPEED_ORIG, "이동 보간 함수 입구"),
        (CAM_SITE, CAM_ORIG, "카메라 추적 함수"),
    ):
        o = halfwidth._off(site)
        if int.from_bytes(exe[o : o + 4], "little") != want:
            raise SystemExit(f"🔴 {nm} 자리가 원판이 아니다")


class _PackBudget(Exception):
    pass


def _pack_seeded(order, free):
    """깊이 우선이 한도를 넘으면 정수계획(scipy HiGHS)으로 배치한다 — 목적 없이 「들어가는 배치」만 찾는다(결정적: 같은 입력 = 같은 배치). 자리 합계가 남아도 조각이 흩어져 있으면 깊이 우선·무작위는 못 찾는다(12-07 실측: 항목 31 · 자리 22 · 여유 87B). 칸마다 4정렬 항목을 먼저 놓고 2·1정렬 항목을 뒤에 둔다."""
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    bins = [(k, v[0], v[1]) for k, v in free.items() if v[1] > v[0]]
    items = list(order)
    ni, nb = len(items), len(bins)
    rows, lo, hi = [], [], []
    for i in range(ni):
        r = np.zeros(ni * nb)
        r[i * nb : (i + 1) * nb] = 1
        rows.append(r)
        lo.append(1)
        hi.append(1)
    for b, (_k, a, e) in enumerate(bins):
        r = np.zeros(ni * nb)
        for i, (_nm, n, al) in enumerate(items):
            r[i * nb + b] = (n + 3) // 4 * 4 if al == 4 else n
        rows.append(r)
        lo.append(0)
        hi.append(e - _align(a, 4))
    res = milp(
        np.zeros(ni * nb),
        constraints=LinearConstraint(np.array(rows), lo, hi),
        integrality=np.ones(ni * nb),
        bounds=Bounds(0, 1),
        options={"time_limit": 120},
    )
    if res.x is None:
        return None
    acc = {}
    cur = {k: a for k, a, _e in bins}
    for b, (k, _a, e) in enumerate(bins):
        mine = [items[i] for i in range(ni) if res.x[i * nb + b] > 0.5]
        for nm, n, al in sorted(mine, key=lambda x: (-x[2], -x[1], x[0])):
            st = _align(cur[k], al)
            if st + n > e:
                return None
            acc[nm] = st
            cur[k] = st + n
    return acc if len(acc) == ni else None


def _core(exe, lst, tabs, extra, wfn=(0x80000000,) * 6):
    """본체·스텁·메뉴 줄을 쓴다 — lst = (LISTIN, LISTFILL) 주소 · dirtab = 방향표 주소 · extra = (주소, 바이트) 목록(이름 목록 코드·자료). 반환 = 빈 꼬리 구간 [(이름, 시작, 끝)](쓴 뒤 남은 자리)."""
    dirtab, argtab, buf, wrec = tabs
    wdat = wfn[2]
    base, size, _ = REGION
    o = halfwidth._off(base)
    b2, s2, _ = REGION2
    o2 = halfwidth._off(b2)
    b3, s3, _ = REGION3
    o3 = halfwidth._off(b3)
    so = halfwidth._off(Q.PAD_SITE)
    fo = halfwidth._off(FIELD_SITE)
    wo = halfwidth._off(WALL_SITE)
    so2 = halfwidth._off(SPEED_SITE)
    flags = {0: SPEED_OFF, 1: WALL_OFF, 2: SKIP_OFF}
    codes = {t: kc(t) for t in ROWS}
    for i in flags:
        for st in (0, 1):
            tx = Q.value_text(ROWS[i], st, kc)
            codes[tx] = kc(tx)
    for v in Q.SUFFIX:
        codes[v] = kc(v)
    by_label = {
        "고속 이동": _toggle(SPEED_OFF),
        "전투 없음": _toggle(SKIP_OFF),
        "벽 통과": _toggle(WALL_OFF) + _wall_sync(wfn[1]),
        "경험치 증가": _exp("EXPOK"),
        "소지금 1만 증가": _money("MNY"),
        "워프": _mode(1),
        "아이템": _mode(2),
        "파티": _mode(3),
    }
    acts = [(i, by_label[t]) for i, t in enumerate(ROWS)]
    pool_at = b2 + 64
    wf, _wfl = Q.asm(
        _warp_fn(dirtab, argtab, buf, wrec, wdat), b3
    )  # 셋째 구간 맨 앞 = 워프 실행 함수(훅이 예약을 보고 부른다)
    Q.verify(wf, b3)
    wfblob = b"".join(w.to_bytes(4, "little") for w in wf)
    blob, entry, ctl, _lab, pool = Q.build(
        base,
        ROWS,
        acts,
        lambda t: codes[t] if t in codes else kc(t),
        pool_at,
        pend=b3,
        flags=flags,
        lst=lst,
        post=wfn[5],
    )
    stub, _slab = Q.asm(_stub(ctl), b2)
    Q.verify(stub, b2)
    stub_b = b"".join(w.to_bytes(4, "little") for w in stub)
    if len(blob) > size or 64 < len(stub_b) or 64 + len(pool) > s2:
        raise SystemExit(
            f"🔴 QA 디버그 자리 초과 — 본체 {len(blob)}/{size} · 스텁 {len(stub_b)}/64 · 글 {len(pool)}/{s2 - 64}"
        )
    exe[o : o + size] = blob + bytes(size - len(blob))
    exe[o2 : o2 + s2] = stub_b.ljust(64, b"\0") + pool + bytes(s2 - 64 - len(pool))
    wsb = b3 + len(wfblob)
    ws, _wl = Q.asm(_wall_stub(ctl, wfn[5] + 8), wsb)
    Q.verify(ws, wsb)
    csb = wsb + 4 * len(ws)
    cs2, _cl2 = Q.asm(_chk_stub(ctl), csb)
    Q.verify(cs2, csb)
    wblob = (
        wfblob
        + b"".join(w.to_bytes(4, "little") for w in ws)
        + b"".join(w.to_bytes(4, "little") for w in cs2)
    )
    sb3 = b3 + len(wblob)
    ss, _sl = Q.asm(_speed_stub(ctl), sb3)
    Q.verify(ss, sb3)
    sblob = b"".join(w.to_bytes(4, "little") for w in ss)
    cb3 = sb3 + len(sblob)
    cs, _cl = Q.asm(_cam_stub(ctl), cb3)
    Q.verify(cs, cb3)
    cblob = b"".join(w.to_bytes(4, "little") for w in cs)
    sblob += cblob
    if len(wblob) + len(sblob) > s3:
        raise SystemExit(
            f"🔴 QA 디버그 셋째 자리 초과 — {len(wblob) + len(sblob)}/{s3} (워프 {len(wfblob)} · 벽 {4 * len(ws)} · 단차 {4 * len(cs2)} · 속도·카메라 {len(sblob)})"
        )
    co = halfwidth._off(CAM_SITE)
    exe[co : co + 4] = (0x08000000 | ((cb3 >> 2) & 0x3FFFFFF)).to_bytes(
        4, "little"
    )  # j (원판 다음 줄 lbu a0 가 지연 칸)
    exe[o3 : o3 + s3] = (wblob + sblob).ljust(s3, b"\0")
    exe[so2 : so2 + 4] = (0x08000000 | ((sb3 >> 2) & 0x3FFFFFF)).to_bytes(4, "little")  # j(ra 보존)
    exe[wo : wo + 4] = Q.site_word(wsb).to_bytes(4, "little")
    ko = halfwidth._off(CHK_SITE)
    exe[ko : ko + 4] = (0x08000000 | ((csb >> 2) & 0x3FFFFFF)).to_bytes(
        4, "little"
    )  # j (지연 칸 sltiu 가 먼저 돈다)
    exe[so : so + 4] = Q.site_word(entry).to_bytes(4, "little")
    exe[fo : fo + 4] = Q.site_word(b2).to_bytes(4, "little")
    end3 = _menu_entry(exe, ctl, len(wblob) + len(sblob), b3, s3, o3)
    for addr, data in extra:
        oo = halfwidth._off(addr)
        exe[oo : oo + len(data)] = data
    redraw, se = _lab["REDRAW"], _lab["SE"]
    free = {
        "R1": [base + len(blob), base + size],
        "R2": [b2 + 64 + len(pool), b2 + s2],
        "R3": [end3, b3 + s3],
        "R4": [REGION4[0], REGION4[0] + REGION4[1]],
        "R5": [REGION5[0], REGION5[0] + REGION5[1]],
        "R6": [REGION6[0], REGION6[0] + REGION6[1]],
        "R7": [REGION7[0], REGION7[0] + REGION7[1]],
        "R8": [REGION8[0], REGION8[0] + REGION8[1]],
        "R9": [REGION9[0], REGION9[0] + REGION9[1]],
        "R10": [REGION10[0], REGION10[0] + REGION10[1]],
        "R11": [REGION11[0], REGION11[0] + REGION11[1]],
        "R12": [REGION12[0], REGION12[0] + REGION12[1]],
        "R14": [REGION14[0], REGION14[0] + REGION14[1]],
        "R15": [REGION15[0], REGION15[0] + REGION15[1]],
        "R16": [REGION16[0], REGION16[0] + REGION16[1]],
        "R17": [REGION17[0], REGION17[0] + REGION17[1]],
        "R18": [REGION18[0], REGION18[0] + REGION18[1]],
        "R19": [REGION19[0], REGION19[0] + REGION19[1]],
        "R20": [REGION20[0], REGION20[0] + REGION20[1]],
        "R21": [REGION21[0], REGION21[0] + REGION21[1]],
    }
    # 게시판 4줄 안(`board4.apply`)이 쓰고 남은 죽은 자료·글리프 arena 자리 — 이 빌드에서만 빈 자리라 원판 지문 대신 `board4` 가 알려 준 값을 쓴다(12-07 장비 보기 창 코드 자리)
    import board4

    for i, (a, b) in enumerate(board4.FREE_LEFT):
        ra = a - halfwidth.common.EXE_HDR + halfwidth.common.EXE_TADDR
        rb = b - halfwidth.common.EXE_HDR + halfwidth.common.EXE_TADDR
        ra += -ra % 4
        rb -= rb % 4
        if rb - ra >= 24:
            free[f"A{i}"] = [ra, rb]
    return free, (redraw, se, ctl)


def _align(a, n=4):
    return a + (-a) % n


def apply(exe):
    """exe(bytearray)에 훅을 얹는다 — 구간이 원판이 아니면 중단한다. 이름 목록(워프·아이템) 코드와 자료는 빈 꼬리·넷째·다섯째 구간에 크기 순으로 흩어 놓는다(`_core` 를 두 번 — 첫 번은 사본에 크기만 재고, 둘째가 진짜)."""
    _check_pins(exe)
    check_desc_pages(exe)
    check_equip_lines(exe)
    off_of = halfwidth._off
    wtab, nwarp, nargs = LST.warp_table(exe, off_of)
    ids = LST.item_ids(exe, off_of)
    nitem = len(ids)
    idbytes = LST.item_skips(ids)
    dummy = 0x80000000
    ptab = LST.place_tab(exe, off_of)
    ntab = LST.name_tab(exe, off_of)
    nrows = len(ROWS)
    srcs = LST.lst_source(
        dummy,
        dummy,
        dummy,
        dummy,
        nwarp,
        dummy,
        nitem,
        ptab,
        ntab,
        dummy,
        nrows,
        pkey=dummy,
        descfn=dummy,
        descwrap=dummy,
        lpage=dummy,
    )
    sizes = {}
    for nm, t in zip(("LISTIN", "LISTFILL", "LGIVE", "LPARTY", "LCELL", "NTH", "LPAGE"), srcs, strict=True):
        w, _l = Q.asm(t, dummy)
        sizes[nm] = 4 * len(w)
    w, _l = Q.asm(_wall_sync_fn(dummy), dummy)
    sizes["WSYNCFN"] = 4 * len(w)
    sizes["WDAT"] = 40
    w, _l = Q.asm(_tile_fn(), dummy)
    sizes["TILEFN"] = 4 * len(w)
    w, _l = Q.asm(_clamp_fn(dummy, dummy), dummy)
    sizes["CLAMPFN"] = 4 * len(w)
    w, _l = Q.asm(_count_fn(dummy, dummy), dummy)
    sizes["CNTFN"] = 4 * len(w)
    w, _l = Q.asm(_snap_fn(dummy), dummy)
    sizes["SNAPFN"] = 4 * len(w)
    w, _l = Q.asm(_desc_fn(dummy, dummy, dummy, dummy), dummy)
    sizes["DESCFN"] = 4 * len(w)
    w, _l = Q.asm(_equip_lines_fn(dummy, dummy), dummy)
    sizes["DEQFN"] = 4 * len(w)
    w, _l = Q.asm(_equip_stat_fn(dummy, 0, 0, 0, 0), dummy)
    sizes["DQSTAT"] = 4 * len(w)
    w, _l = Q.asm(_rep_fn(), dummy)
    sizes["REPFN"] = 4 * len(w)
    w, _l = Q.asm(_desc_lines_fn(dummy, dummy), dummy)
    sizes["DLINESFN"] = 4 * len(w)
    w, _l = Q.asm(_desc_draw_fn(), dummy)
    sizes["DDRAWFN"] = 4 * len(w)
    w, _l = Q.asm(_ent_fn(dummy, dummy), dummy)
    sizes["ENTFN"] = 4 * len(w)
    w, _l = Q.asm(_chk2_fn(dummy, dummy, dummy), dummy)
    sizes["CHK2FN"] = 4 * len(w)
    w, _l = Q.asm(_front_fn(dummy), dummy)
    sizes["FRONTFN"] = 4 * len(w)
    w, _l = Q.asm(_pcam_fn(), dummy)
    sizes["PCAMFN"] = 4 * len(w)
    w, _l = Q.asm(_post_fn(dummy, dummy, dummy, dummy), dummy)
    sizes["PSTFN"] = 4 * len(w)
    w, _l = Q.asm(_post_move_fn(dummy), dummy)
    sizes["PMVFN"] = 4 * len(w)
    sizes["SPOT"] = 3 * nwarp
    free, (_r0, _s0, ctl0) = _core(bytearray(exe), (dummy, dummy, dummy), (dummy, dummy, dummy, dummy), [])
    bw, _bl = Q.asm(_battle_stub(ctl0), dummy)
    sizes["BSTUB"] = 4 * len(bw)
    wrg = wtab[2 * nwarp :]
    buf_off = 14  # 스트림 버퍼(4정렬, 쓰는 곳은 +1~+13)가 앞, 입구 인자 표·방향표가 뒤 — 뒤에 정렬 여백을 안 둔다
    wrg_size = buf_off + len(wrg)
    pkeys = LST.warp_keys()
    assert len(pkeys) == nwarp
    items = [
        ("WREC", 2 * nwarp, 2),
        ("WARG", wrg_size, 4),
        ("MISS", len(idbytes), 1),
        ("PKEY", nwarp, 1),
        ("DESCTXT", 10 + 2 * len(kc(NODESC)), 2),
    ] + [(nm, n, 4) for nm, n in sizes.items()]
    order = sorted(items, key=lambda x: -x[1])

    dead_states = set()
    budget = [20_000]  # 깊이 우선 탐색 한도 — 맞는 배치가 없으면 끝없이 돈다(12-07 27분)

    def pack(i, fr, acc):
        """크기 순 깊이 우선 배치 — 탐욕(가장 꼭 맞는 자리)이 놓치는 짜맞춤도 찾는다. 안 되는 상태(항목 번호 + 자리별 남은 칸)는 외워 다시 안 찾는다(안 맞는 배치에서 끝없이 도는 것을 막는다)."""
        if i == len(order):
            return acc
        budget[0] -= 1
        if budget[0] < 0:
            raise _PackBudget
        key = (i, tuple(v[0] for v in fr.values()))
        if key in dead_states:
            return None
        nm, n, al = order[i]
        tried = set()
        for rn, (a, b) in fr.items():
            st = _align(a, al)
            if st + n > b or (a, b) in tried:
                continue
            tried.add((a, b))
            nf = {k: list(v) for k, v in fr.items()}
            nf[rn][0] = st + n
            got = pack(i + 1, nf, {**acc, nm: st})
            if got is not None:
                return got
        dead_states.add(key)
        return None

    try:
        place = pack(0, free, {})
    except _PackBudget:
        place = _pack_seeded(order, free)
    if place is None:
        raise SystemExit(
            f"🔴 이름 목록 코드·자료를 둘 빈 자리가 없다 — 남은 {free} · 크기 {[(a, b) for a, b, _ in items]}"
        )
    lst = (place["LISTIN"], place["LISTFILL"], place["REPFN"])
    argtab = place["WARG"] + buf_off
    dirtab = argtab + 3 * nargs
    tabs = (dirtab, argtab, place["WARG"], place["WREC"])
    wfn = (0, place["WSYNCFN"], place["WDAT"], place["PSTFN"], place["TILEFN"], place["CLAMPFN"])
    _, (redraw, se, _c) = _core(
        bytearray(exe), lst, tabs, [], wfn
    )  # 훅 라벨(REDRAW·SE) 주소를 얻는다 — 크기는 같다
    srcs = LST.lst_source(
        redraw,
        se,
        place["LGIVE"],
        place["WREC"],
        nwarp,
        place["MISS"],
        nitem,
        ptab,
        ntab,
        place["LPARTY"],
        nrows,
        place["LCELL"],
        place["NTH"],
        place["PKEY"],
        descfn=place["DESCFN"],
        descwrap=place["DESCFN"],
        lpage=place["LPAGE"],
    )
    nd = kc(NODESC)
    extra = [
        (place["DESCTXT"], struct.pack(f"<{len(nd) + 5}H", 2, *nd, 0xFFFF, 0, 0x8005, 0xFFFF)),
        (place["PKEY"], pkeys),
        (place["WREC"], wtab[: 2 * nwarp]),
        (place["WARG"], bytes(buf_off) + wrg),
        (place["MISS"], idbytes),
    ]
    for nm, t in zip(("LISTIN", "LISTFILL", "LGIVE", "LPARTY", "LCELL", "NTH", "LPAGE"), srcs, strict=True):
        w, _l = Q.asm(t, place[nm])
        Q.verify(w, place[nm])
        extra.append((place[nm], b"".join(x.to_bytes(4, "little") for x in w)))
    bw, _bl = Q.asm(_battle_stub(_c), place["BSTUB"])
    Q.verify(bw, place["BSTUB"])
    extra.append((place["BSTUB"], b"".join(x.to_bytes(4, "little") for x in bw)))
    for nm, t in (("WSYNCFN", _wall_sync_fn(place["WDAT"])),):
        w, _l = Q.asm(t, place[nm])
        Q.verify(w, place[nm])
        extra.append((place[nm], b"".join(x.to_bytes(4, "little") for x in w)))
    w, _l = Q.asm(_tile_fn(), place["TILEFN"])
    Q.verify(w, place["TILEFN"])
    extra.append((place["TILEFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    w, _l = Q.asm(_clamp_fn(place["CNTFN"], place["ENTFN"]), place["CLAMPFN"])
    Q.verify(w, place["CLAMPFN"])
    extra.append((place["CLAMPFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    _fref = _l["FREF"]
    w, _l2 = Q.asm(_count_fn(place["PSTFN"], place["SNAPFN"]), place["CNTFN"])
    Q.verify(w, place["CNTFN"])
    extra.append((place["CNTFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    ntab_eq, nadj_eq = _name_tab(exe)
    desc_type = _type_str(exe)
    desc_fns = [
        ("REPFN", _rep_fn()),
        ("DESCFN", _desc_fn(place["DLINESFN"], place["DDRAWFN"], place["DEQFN"], place["NTH"])),
        ("DEQFN", _equip_lines_fn(desc_type, place["DQSTAT"])),
        ("DQSTAT", _equip_stat_fn(ntab_eq, nadj_eq, kc(" ")[0], kc("+")[0], kc("-")[0])),
        ("DLINESFN", _desc_lines_fn(desc_tab(exe), place["DESCTXT"])),
        ("DDRAWFN", _desc_draw_fn()),
    ]
    for nm, t in desc_fns:
        w, _l2 = Q.asm(t, place[nm])
        Q.verify(w, place[nm])
        extra.append((place[nm], b"".join(x.to_bytes(4, "little") for x in w)))
    w, _l2 = Q.asm(_snap_fn(place["PSTFN"]), place["SNAPFN"])
    Q.verify(w, place["SNAPFN"])
    extra.append((place["SNAPFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    w, _l = Q.asm(_ent_fn(place["CHK2FN"], _fref), place["ENTFN"])
    Q.verify(w, place["ENTFN"])
    extra.append((place["ENTFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    w, _l = Q.asm(_chk2_fn(place["TILEFN"], _fref, _c), place["CHK2FN"])
    Q.verify(w, place["CHK2FN"])
    extra.append((place["CHK2FN"], b"".join(x.to_bytes(4, "little") for x in w)))
    w, _l = Q.asm(_front_fn(_c), place["FRONTFN"])
    Q.verify(w, place["FRONTFN"])
    extra.append((place["FRONTFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    for site, lab, orig in (
        (FRONT_A, "FRA", (0x3082FFFF, 0x240301F8)),
        (FRONT_B, "FRB", (0x3C028009, 0x8C433834)),
    ):
        o = off_of(site)
        got = struct.unpack_from("<2I", exe, o)
        if got != orig:
            raise SystemExit(
                f"🔴 그리기 깊이 자리 {site:#x} 가 원판과 다르다 {[hex(g) for g in got]}"
            )
        jw, _ = Q.asm(f"j {_l[lab]:#x}\n    nop", site)
        extra.append((site, b"".join(x.to_bytes(4, "little") for x in jw)))
    w, _l = Q.asm(_post_move_fn(place["WDAT"]), place["PMVFN"])
    Q.verify(w, place["PMVFN"])
    extra.append((place["PMVFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    w, _l = Q.asm(
        _post_fn(place["SPOT"], place["WDAT"], place["PMVFN"], place["PCAMFN"]), place["PSTFN"]
    )
    Q.verify(w, place["PSTFN"])
    extra.append((place["PSTFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    w, _l = Q.asm(_pcam_fn(), place["PCAMFN"])
    Q.verify(w, place["PCAMFN"])
    extra.append((place["PCAMFN"], b"".join(x.to_bytes(4, "little") for x in w)))
    extra.append((place["SPOT"], LST.spot_table()))
    extra.append((place["WDAT"], struct.pack("<8H", 1, 0, 0xFFFF, 0, 0, 1, 0, 0xFFFF) + bytes(24)))
    extra.append(
        (BATTLE_SITE, (0x08000000 | ((place["BSTUB"] >> 2) & 0x3FFFFFF)).to_bytes(4, "little"))
    )
    for b4, n4, _sha in (
        REGION4,
        REGION5,
        *REGIONS_X,
    ):  # 죽은 구간은 통째로 비우고 새 코드·자료만 둔다
        exe[halfwidth._off(b4) : halfwidth._off(b4) + n4] = bytes(n4)
    _, (_r, _s, ctl) = _core(exe, lst, tabs, extra, wfn)
    print(
        "  디버그 이름 목록 자리: "
        + " · ".join(f"{k} {v:#x}" for k, v in sorted(place.items()))
        + f" · 상태구역 {ctl:#x} · 워프 {nwarp}곳 · 아이템 {nitem}종"
    )


SYS_ROWS_SITE, SYS_ROWS_ORIG = (
    0x800290A0,
    0x24070004,
)  # 시스템 창을 여는 호출 지연 칸 `addiu a3,zero,4`(줄 수)
SYS_DEFAULT_J, SYS_DEFAULT_ORIG = (
    0x80029168,
    0x0800A441,
)  # 비교 사슬의 「그 밖」 갈래 `j 0x80029104`(줄 4 이상 — 원판엔 안 닿는다)
SYS_LIST = (
    0x800290F4,
    0x9462000C,
    0x800290FC,
    0x3042FFFE,
    0x80029100,
    0x0043A021,
)  # s4 = 목록 시작 `lhu/andi/addu` 셋
LIST_TAB, LIST_OFF = 0x8007D380, 0xC  # 시스템 하위 메뉴 줄 글 목록 시작 = 표 + (u16 @ +0xC & ~1)


def _menu_entry(exe, ctl, used, b3, s3, o3):
    """시스템 하위 메뉴에 5번째 줄 「디버그」를 더하고, 고르면 훅에 열기 요청(ctl+31)을 쓴다 — 훅이 다음 패드 갱신에서 디버그 창을 연다(창 닫히면 시스템 메뉴가 그대로 남아 있다)."""
    import struct

    def w(addr):
        o = halfwidth._off(addr)
        return o, int.from_bytes(exe[o : o + 4], "little")

    for a, want in (
        (SYS_ROWS_SITE, SYS_ROWS_ORIG),
        (SYS_DEFAULT_J, SYS_DEFAULT_ORIG),
        (SYS_LIST[0], SYS_LIST[1]),
        (SYS_LIST[2], SYS_LIST[3]),
        (SYS_LIST[4], SYS_LIST[5]),
    ):
        if w(a)[1] != want:
            raise SystemExit(f"🔴 시스템 메뉴 디버그 줄 자리 {a:#x} 가 원판이 아니다")
    # 목록 복사 — 4줄(마지막 끝표시 0x8002)을 읽어 끝 줄 표시를 0x8000 으로, 5번째 줄을 덧붙인다
    lo_ = halfwidth._off(LIST_TAB + LIST_OFF)
    off = int.from_bytes(exe[lo_ : lo_ + 2], "little") & 0xFFFE
    src = halfwidth._off(LIST_TAB + off)
    words = []
    while True:
        x = int.from_bytes(exe[src + 2 * len(words) : src + 2 * len(words) + 2], "little")
        words.append(x)
        if x == 0x8002:
            break
        if len(words) > 64:
            raise SystemExit("🔴 시스템 메뉴 줄 글 목록이 끝나지 않는다")
    words[-1] = 0x8000
    words += uitext.kr_codes(MENU_LABEL) + [0x8002]
    blob = struct.pack(f"<{len(words)}H", *words)
    pad = (-used) % 4
    list_at = b3 + used + pad
    ent = list_at + len(blob)
    ent += (-ent) % 4
    # 분기 스텁: ctl+31 = 1 → 원래 사슬 루프(0x80029104)로. 지연 칸의 `sh v0,0x10(s1)`(원판 0x8002916c)은 그대로 실행된다
    stub, _l = Q.asm(
        f"""
DSTUB:
    lui $t0, {Q.hi_adj(ctl + Q.REQ_OFF):#x}
    addiu $t1, $zero, 1
    sb $t1, {Q.lo(ctl + Q.REQ_OFF):#x}($t0)
    j 0x80029104
    nop
""",
        ent,
    )
    Q.verify(stub, ent)
    sb_ = b"".join(x.to_bytes(4, "little") for x in stub)
    end = ent + len(sb_)
    if os.environ.get("ED_SPACE"):
        print(f"셋째 구간 {end - b3}/{s3}")
    if end - b3 > s3:
        raise SystemExit(f"🔴 시스템 메뉴 디버그 줄 자리 초과(셋째 구간) — {end - b3}/{s3}")
    o = o3 + (list_at - b3)
    exe[o : o + len(blob)] = blob
    exe[o3 + (ent - b3) : o3 + (ent - b3) + len(sb_)] = sb_
    exe[halfwidth._off(SYS_ROWS_SITE) : halfwidth._off(SYS_ROWS_SITE) + 4] = (0x24070005).to_bytes(
        4, "little"
    )
    exe[halfwidth._off(SYS_DEFAULT_J) : halfwidth._off(SYS_DEFAULT_J) + 4] = (
        0x08000000 | ((ent >> 2) & 0x3FFFFFF)
    ).to_bytes(4, "little")
    # s4 = 새 목록 주소(상수) — `lhu v0,0xc(v1)` → `lui s4,hi`, `andi v0,v0,0xfffe` → `ori s4,s4,lo`, `addu s4,v0,v1` → nop (v1·v0 는 뒤에서 다시 쓴다)
    for a, word in (
        (SYS_LIST[0], 0x3C140000 | Q.hi(list_at)),
        (SYS_LIST[2], 0x36940000 | Q.lo(list_at)),
        (SYS_LIST[4], 0),
    ):
        exe[halfwidth._off(a) : halfwidth._off(a) + 4] = word.to_bytes(4, "little")
    return end
