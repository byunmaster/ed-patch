"""디버그 메뉴 — **제품 빌드에 기본으로 들어간다**(마스터 11-27 「이제 제품판으로 디버그할거여」). 시험 스위치·옛 숨은 키 없음.

진입: 필드 시스템 창(전투설정/장비/도구/마법/시스템 → 시스템) 맨 아래 5번째 줄 「디버그」(원판 문자열 풀의 쓰이지 않던 다섯째 칸 「게임끝내기」를 바꾼다).
디버그 창(원판 시스템 창 함수를 통째로 복사한 것 — 테두리·글꼴·커서·소리·취소가 원판과 같다): 벽 통과 · 전투 없음 · 워프 장 · 워프 장소 ·
경험치 ＋1000 · 돈 ＋10000 · 아이템 얻기 · 이동 속도. 켬/끔 글자는 「꺼짐/켜짐」(이 게임 메뉴엔 켬/끔 형식이 없고 글꼴에 「켬」이 없다).
조우 끄기는 **필드 지점 전투만**(전투 연산 첫 피연산자 `c0 7x` = 0x70~0x7F)을 건너뛴다 — 이야기·보스 전투(0x40 등)는 그대로.

구조: 복사본·분배기·동작·스텁은 **EXE 뒤에 붙인 적재 구간**에 실려 시작 때 낮은 RAM 으로 옮겨진다(`exe_relocate.py` 가 ED3.EXE 를 이미지 끝으로 옮기고
적재 크기를 늘린다 — 원판 EXE 바로 뒤가 M01.DAT 라 제자리에선 못 늘린다). 상태 변수는 낮은 RAM `STATE`(0x80008400~).
"""

import struct

import engine_patch as E
import tile_hook as T

M5 = 0x8000DC00  # 파티 반영 틱(낮은 RAM 0xDC00~0xDF9F 는 0 — 실측 11-29)
STATE = 0x80008400  # 낮은 RAM — 실행 중 0 이고 안 변하는 자리(실측). 복사기가 시작 직후 채운다
PARTY_PS = STATE + 0x108  # ⚠ 0x80008528~0x800086D0 은 BIOS 커널 자료다(12-01 상태 대조) — 이 칸들은 그 앞(0x80008400~0x80008527 은 늘 0)으로 옮겼다. # 0 없음 · 1 연출 맵 기다림 · 2 연출 중 · 3 떠난 뒤 세는 중
PARTY_CNT = STATE + 0x10C
PARTY_PACK = STATE + 0x110  # 번호+1 을 바이트로 꾸린 값(0 이면 하지 않음)
ITEM = STATE + 4  # 마지막으로 준 아이템 번호
MONEY_ADDR = 0x800C11D0
MONEY_CAP = 99_999_999  # 소지금 상한(이벤트 가산 코드가 자르는 값 0x05F5E0FF) — 넘으면 돌아가 버리므로 여기서 자른다(11-28 PS1 IV 결함 통지)
MONEY_ADD = 10000
EXP_TABLE = 0x800A7D4E  # 레벨 누적 경험치 표(u16 × 29: 50·134·249·… 인덱스 = 레벨−1) — 쥬리오 Lv1 경험치 15 → 「남음 35」와 맞는다
EXP_TABLE_N = 29
PARTY = 0x800C05F0  # 레코드 간격 0x48, +0 0x8000 = 사용 중, +0x20 u32 경험치
PARTY_SLOTS = 8
WARP = 0x80008000  # 스텁(조우·벽·속도)이 사는 낮은 RAM — 시작 코드가 복사해 온다
PAYLOAD_SRC = 0x800BEA00  # 늘린 적재 구간 안 — 복사기(COPIER)가 시작 직후 이 자리에서 옮긴다
COPIER = 0x800BE800
BASE = 0x80010000
BASE_HI = "0x8001"
EXTRA = 0x4000  # 늘리는 적재 크기(8섹터 — 12-01 에 파티 창·VRAM 대리인(SLOT)을 걷었지만 크기는 그대로: 섹터 수가 바뀌면 카드 해시 이름이 바뀐다(5→6 때 실측))
WARP_BLOB = b""
MAP_TABLE_RAM = 0x800A9C8C
MAP_COUNT = 443
PTR = 0x800DD6F8  # 이벤트 스크립트 포인터 — 우리 버퍼를 가리키면 엔진이 제 문맥에서 돌린다(워프 실측 10-18)
DEPTH = 0x800DE48A  # 메뉴 깊이 i16 — 창 함수가 동작 뒤 음수면 닫고 돌아간다. 루트 메뉴는 닫힐 때 -1 이면 1, 그보다 작으면 2 를 돌려준다(0x800346AC)
IDX = STATE + 0x18  # 고른 맵 번호(표 인덱스)
BUF = STATE + 0x30  # 스크립트 버퍼 16B(0 으로 끝난다)
TOG = STATE + 0x40  # 조우 끄기 토글(0/1)
WALL = STATE + 0x44  # 모드(0~3): bit0 벽 뚫기 · bit1 이동 속도 ×2
KSTUB = 0x8000FE00  # 속도·표지 스텁 자리 — 낮은 RAM 0xF1CC~0xFFFF 는 0(실측), 도구 설명 이름 스텁(item_stub)과 버퍼 뒤
KEYFLAG = KSTUB + 0x80  # 방향키 처리가 마지막으로 돈 프레임 번호(TICK)
TICK = 0x800B57BC  # 프레임마다 +1 되는 전역 카운터(12-01 실측 — 이벤트 중에도 센다, 상태 파일 3장 대조)
SPEED_HOOKS = (
    0x8003CA4C,
    0x8007CF10,
    0x80081448,
)  # 엔티티 프레임 이동 jal 0x8003abec(a0=번호, a1=속도 — 한 걸음 16 을 2×속도씩 깎는다)
SPEED_FN = 0x8003ABEC
WALL_HOOK = 0x8003BC2C  # 플레이어 이동의 충돌 판정 호출 jal 0x80036ec8 (막힘=-1)
WALL_FN = 0x80036EC8
LOG = (
    STATE + 0x50
)  # 조우 기록 링(16B × 8 + 앞 16B 카운터 — 16칸이면 0x80008528 BIOS 커널 자료를 덮는다, 12-01) — 이벤트 VM 전투 연산(0x30/0x5B) 핸들러가 지날 때마다 한 줄(QA 용 RAM 기록)
ENC_HOOK = 0x80070498  # 전투 핸들러 안 「이미 치른 지점이면 건너뜀」 분기(beqz v1) — 피연산자를 다 읽은 뒤라 건너뛰어도 스크립트 커서가 맞는다
ENC_TEMP_LO = 0x70  # 첫 피연산자(플래그 번호)가 0x70~0x7F 인 전투만 끈다 — 맵마다 되쓰는 임시 플래그 = 필드 지점 전투(전 맵 정적 전수 442건)
ENC_SKIP = 0x800712D4  # 핸들러 끝(에필로그)
ENC_CONT = 0x800704A8  # 원판 분기가 안 건너뛸 때 가는 곳


def _o(a):
    return a - BASE  # BASE 기준 부호 있는 오프셋


ENC_STUB = 0
# 조우 기록 + 끄기 스텁 — 핸들러가 0x80070498 에서 여기로 온다(v1 = 「이미 치른」 비트, fp = 핸들러 프레임). v1·fp·s0·s1 은 건드리지 않는다.
ENC_SRC = f"""
 lui t0,0x8000
 ori t0,t0,{LOG & 0xFFFF:#x}
 lw t1,0(t0)
 nop
 andi t2,t1,7
 sll t2,t2,4
 addu t2,t2,t0
 addiu t2,t2,16
 addiu t1,t1,1
 sw t1,0(t0)
 lui t3,0x801e
 lbu t3,-0x7a24(t3)
 nop
 sb t3,0(t2)
 lh t3,0x38(fp)
 nop
 sb t3,1(t2)
 lh t3,0x18(fp)
 nop
 sh t3,2(t2)
 lh t3,0x1a(fp)
 nop
 sh t3,4(t2)
 lw t1,{TOG - LOG}(t0)
 nop
 beq t1,zero,orig
 nop
 lh t1,0x18(fp)
 nop
 addiu t1,t1,-{ENC_TEMP_LO}
 sltiu t1,t1,16
 beq t1,zero,orig
 nop
 j {ENC_SKIP:#x}
 nop
orig:
 beq v1,zero,go
 nop
 j {ENC_SKIP:#x}
 nop
go:
 j {ENC_CONT:#x}
 nop
"""

WALL_STUB = 0
# 파일 읽기 함수(0x800131E4) 아홉 갈래 중 인물 번호로 이름을 짓는 갈래(종류 1~5 — `..\TIM\C_nnn`·`..\ANM\P_nnn` 등, 번호 = 0x12($fp))가 「없음」으로 끝나는 자리 여덟(0x800121B4 는 다른 함수)에서
# 원판은 파일 없음 화면 + 무한 루프(0x80011F28)로 간다. 디버그 파티로 그 구역에 없는 인물이 들어오면(메뉴 열기·전투설정·전투 진입) 서는 멈춤의 뿌리 — 번호를 0(쥬리오 것)으로 바꿔 갈래 선택(0x80013294)부터 다시 읽게 하고(오류 뒤 코드는 읽은 항목을 쓰므로 돌아가면 안 된다),
# 이미 0 이거나 번호가 1000 이상(몬스터)이면 원판 오류 그대로.
FALL_SITES = (0x80013468, 0x800135D0, 0x80013774, 0x80013864, 0x80013A08, 0x80013B34, 0x80013C60, 0x80013D6C)
FALL_ERR = 0x80011F28
FALL_SRC = f"""
 lh t0,0x10(fp)
 nop
 addiu t2,t0,-1
 sltiu t1,t2,5
 beq t1,zero,freal
 nop
 lh t3,0x12(fp)
 nop
 beq t3,zero,freal
 nop
 slti t4,t3,1000
 beq t4,zero,freal
 nop
 sh zero,0x12(fp)
 sh zero,0x16(fp)
 j 0x80013294
 nop
freal:
 j {FALL_ERR:#x}
 nop
"""
SNAP_STUB = 0x8000F260
CHK_STUB = 0x8000CC40  # 걸음 검사의 단차 판정(0x80036B7C) 대리인 — 강제 걸음(H_STUB 이 표지를 세움)이면 단차 검사를 건너뛰고 통과
CHK_SITE = 0x80036B7C
SAFE_STUB = 0x8000F200  # 마지막 정상 자리 기록(벽 뚫기 판정이 손대지 않은 걸음에서 현재 칸을 적는다)
# 벽 뚫기 스텁: 플레이어 방향키 걸음의 충돌 판정 호출(0x8003BC2C — 이벤트·NPC 걸음은 다른 자리에서 부른다)을 감싼다. 켜짐 + 주인공이면 표지(0x844C)를 세우고 누른 방향(0x8420)을 적은 뒤
# 원판 판정을 그대로 부른다 — 걸음 판단은 H_SRC 가 한다. 걸음이 받아들여지면(−1 아님) H_SRC 가 세운 표지(0x8422 — 2 = 바닥이 안 그려진 칸으로 간 걸음(공중·벽 속), 0 = 그 밖)를 맨 앞 그리기 표지(0x8423)와 0x8424 로 옮긴다(0x8424 는 값 1 일 때만 옛 「땅에 서기」를 켠다 — 지금은 안 쓴다).
WALL_SRC = f"""
 addiu sp,sp,-48
 sw ra,16(sp)
 sw a0,24(sp)
 sw a1,28(sp)
 sw a2,32(sp)
 sw a3,36(sp)
 lui t0,0x8000
 ori t0,t0,0x8448
 sw a2,0(t0)
 lui t0,0x8000
 ori t0,t0,{WALL & 0xFFFF:#x}
 lw t1,0(t0)
 nop
 andi t1,t1,1
 beq t1,zero,wk1
 nop
 lw t2,0x38(fp)
 lui t4,0x800c
 addiu t4,t4,-0x19b8
 beq t2,t4,wk1
 nop
 move t1,zero
wk1:
 lui t0,0x8000
 ori t0,t0,0x844c
 sb t1,0(t0)
 lh t3,0x20(fp)
 nop
 sb t3,-44(t0)
 sb zero,-43(t0)
 sw t1,40(sp)
 sb zero,2(t0)
 bne t1,zero,wdirty
 nop
 lbu t2,1(t0)
 nop
 beq t2,zero,wcall
 nop
 sb zero,1(t0)
 jal {SNAP_STUB:#x}
 nop
 beq zero,zero,wcall
 nop
wdirty:
 ori t2,zero,1
 sb t2,1(t0)
wcall:
 lw a0,24(sp)
 lw a1,28(sp)
 lw a2,32(sp)
 lw a3,36(sp)
 jal {WALL_FN:#x}
 nop
 jal {SAFE_STUB:#x}
 nop
 lw t1,40(sp)
 addiu t2,zero,-1
 beq t1,zero,wend
 lui t0,0x8000
 beq v0,t2,wend
 ori t0,t0,0x8420
 lbu t3,2(t0)
 nop
 sb t3,3(t0)
 sb t3,4(t0)
wend:
 lw ra,16(sp)
 nop
 addiu sp,sp,48
 jr ra
 nop
"""

# 지형 높이 대리인(걸음 검사 0x80036A50 안 `jal 0x80035904`, 0x80036B24) — 벽 통과 판정의 본체. 표지(0x844C)가 선 주인공 걸음만 탄다: 원판 조회가 통과(단차 −5~+1)면 그 값 그대로 · 누른 방향(0x8420) 성분이 없는 걸음은 거부 ·
# 원판 조회가 한 층 이내(−1~+1)면 원판 그대로. 그 밖(막힘 · 2층 이상 내림)은 **도착 화면 칸 (x+dx, y+dy) 에 그려진 바닥**(그 칸 복셀 열의 맨 위 칸)의 높이를 그 걸음에서 바로 쓰고 줄(y)은 안 바꾼다 — 화면 자리는 줄이 정하므로 높이가 바뀌어도 화면·카메라가 안 움직인다(IV 의 「같은 땅 줄 맨 위 바닥 + 높이 바로 쓰기」를 III 좌표계로, 12-08). 그 칸에 아무것도 안 그려져 있으면 지금 높이 그대로 지나가고 맨 앞에 그린다(0x8422=2). 맵 한계 밖(위는 +2, 오른쪽은 −1)은 거부(0xFFFF). 통과면 단차 검사 건너뜀 표지(0x8421).
H_HOOK = 0x80036B24
H_STUB = 0x8000C940  # 워프 창(M2) 뒤 빈 자리 — M2 줄 글은 0xC938 에서 끝난다 · 나머지 대리인(기록·되붙이기·얼굴 확인)은 아이템 창(M3) 뒤 0x8000F200~(M3 는 0xF1CC 에서 끝나고 0xFFFF 까지 0 — 실측)
TOP_STUB = 0x8000F900  # 칸 (a0=x, a1=y) 의 땅 높이 → v0 (칸 배열 기본 높이 하위 6비트 + 바닥부터 이어진 단단한 복셀 수 − 1 — 서 있는 주인공 높이와 늘 같다) · t7~t9 만 쓴다
SNAP_SRC = """
 addiu sp,sp,-48
 sw ra,16(sp)
 lw a0,0x38(fp)
 move a1,zero
 move a2,zero
 lui a3,0x8000
 ori a3,a3,0x8448
 lw a3,0(a3)
 jal 0x80035904
 nop
 beq v0,zero,schk
 ori t5,zero,0xFFFF
 beq v0,t5,schk
 nop
 lw t3,0x38(fp)
 nop
 sh v0,0xa(t3)
schk:
 sw zero,20(sp)
sloop:
 lw t0,20(sp)
 nop
 sll t1,t0,2
 lui t2,0x800b
 addiu t2,t2,0x45c4
 addu t2,t2,t1
 lh a1,0(t2)
 lh a2,2(t2)
 lw a0,0x38(fp)
 lui a3,0x8000
 ori a3,a3,0x8448
 lw a3,0(a3)
 jal 0x80035904
 nop
 beq v0,zero,snext
 ori t5,zero,0xFFFF
 beq v0,t5,snext
 nop
 lw t3,0x38(fp)
 nop
 lhu t4,0xa(t3)
 nop
 subu t6,v0,t4
 slti t7,t6,2
 beq t7,zero,snext
 nop
 slti t7,t6,-5
 beq t7,zero,sdone
 nop
snext:
 lw t0,20(sp)
 nop
 addiu t0,t0,1
 sw t0,20(sp)
 slti t1,t0,8
 bne t1,zero,sloop
 nop
 lui t7,0x8000
 ori t7,t7,0x8500
 lhu t8,6(t7)
 nop
 beq t8,zero,sdone
 nop
 lw t3,0x38(fp)
 nop
 lhu t4,0(t7)
 nop
 sh t4,6(t3)
 lhu t4,2(t7)
 nop
 sh t4,8(t3)
 lhu t4,4(t7)
 nop
 sh t4,0xa(t3)
 sh zero,0x12(t3)
 sh zero,0x14(t3)
 sh zero,0x16(t3)
sdone:
 lw ra,16(sp)
 nop
 addiu sp,sp,48
 jr ra
 nop
"""
SAFE_SRC = """
 lui t0,0x8000
 ori t0,t0,0x844e
 sb zero,-2(t0)
 lbu t1,0(t0)
 nop
 bne t1,zero,sfout
 nop
 bne v0,zero,sfout
 nop
 lw t3,0x38(fp)
 nop
 lhu t4,6(t3)
 lhu t5,8(t3)
 lhu t6,0xa(t3)
 lui t7,0x8000
 ori t7,t7,0x8500
 sh t4,0(t7)
 sh t5,2(t7)
 sh t6,4(t7)
 ori t8,zero,1
 sh t8,6(t7)
sfout:
 jr ra
 nop
"""
H_SRC = f"""
 addiu sp,sp,-48
 sw ra,28(sp)
 sw a0,16(sp)
 sw a1,20(sp)
 sw a2,24(sp)
 sw a3,32(sp)
 jal 0x80035904
 nop
 lw a0,16(sp)
 lui t0,0x8000
 ori t0,t0,0x8440
 lbu t1,12(t0)
 lui t2,0x800c
 beq t1,zero,hret
 addiu t2,t2,-0x19b8
 bne a0,t2,hret
 lhu t3,0xa(a0)
 lb t6,-32(t0)
 lw a1,20(sp)
 lw a2,24(sp)
 sll t6,t6,2
 lui t7,0x800b
 addiu t7,t7,0x45c4
 addu t6,t6,t7
 lh t7,0(t6)
 lh t8,2(t6)
 mult a1,t7
 mflo t9
 mult a2,t8
 mflo t5
 slt t9,zero,t9
 slt t5,zero,t5
 or t9,t9,t5
 beq t9,zero,hrej
 nop
 andi t4,v0,0xffff
 ori t5,zero,0xffff
 beq t4,t5,hforce
 nop
 beq t4,zero,hforce
 subu t6,t4,t3
 addiu t6,t6,1
 sltiu t6,t6,3
 bne t6,zero,hret
 sb zero,-30(t0)
hforce:
 lw a0,16(sp)
 lw a1,20(sp)
 lw a2,24(sp)
 lh t4,6(a0)
 lh t6,8(a0)
 addu t4,t4,a1
 addu t6,t6,a2
 lui t1,0x801d
 lh t2,0x65d8(t1)
 nop
 slt t2,t4,t2
 bne t2,zero,hrej
 nop
 lh t2,0x65f4(t1)
 nop
 addiu t2,t2,-1
 slt t2,t4,t2
 beq t2,zero,hrej
 nop
 lh t5,0x6602(t1)
 lh t8,0x65a0(t1)
 addiu t5,t5,2
 slt t9,t6,t5
 bne t9,zero,hrej
 slt t9,t6,t8
 beq t9,zero,hrej
 lui t8,0x801e
 lh t8,0x5d18(t8)
 lw t9,-0x2be8(t1)
 mult t6,t8
 mflo t8
 nop
 addu t8,t8,t4
 sll t8,t8,1
 addu t9,t9,t8
 lhu t9,0(t9)
 sll t8,t4,2
 andi t2,t9,0x3f
 addu t8,t8,t4
 sll t8,t8,6
 sll t5,t6,2
 addu t8,t8,t5
 lui t5,0x801e
 addiu t5,t5,-0x5478
 addu t8,t8,t5
 lw t8,0(t8)
 addiu t2,t2,15
 ori t9,zero,16
hpk:
 srl t5,t8,30
 bne t5,zero,hfound
 nop
 sll t8,t8,2
 addiu t9,t9,-1
 bne t9,zero,hpk
 addiu t2,t2,-1
 lui t0,0x8000
 ori t0,t0,0x8440
 ori t1,zero,1
 sb t1,14(t0)
 sb t1,-31(t0)
 ori t1,zero,2
 sb t1,-30(t0)
 beq zero,zero,hret
 move v0,t3
hfound:
 lui t0,0x8000
 ori t0,t0,0x8440
 ori t1,zero,1
 sb t1,14(t0)
 sb t1,-31(t0)
 sb zero,-30(t0)
 lw a0,16(sp)
 move v0,t2
 sh t2,0xa(a0)
 beq zero,zero,hret
 nop
hrej:
 ori v0,zero,0xffff
hret:
 lw ra,28(sp)
 nop
 addiu sp,sp,48
 jr ra
 nop
"""
CHK_SRC = """
 lui t0,0x8000
 ori t0,t0,0x8440
 lbu t1,-31(t0)
 nop
 beq t1,zero,cnorm
 nop
 sb zero,-31(t0)
 j 0x80036bb8
 nop
cnorm:
 lh v0,0x16(fp)
 j 0x80036b84
 nop
"""

# 주인공 그리기 대리: 벽 통과 켬이면 ① 그림자 높이(개체 +0x26·+0x2E, 개수 +0x24)를 몸 높이로 덮고(그림자 발밑) ② 공중·벽 속 표지(0x8423) 또는 선 칸의 발 위 두 칸 안에 단단한 복셀(HEAD_SRC — 머리 둘 자리가 없는 칸)이면 깊이를 FRONT_DEPTH 로 올려 맨 앞에 그린다. 그 밖은 원판 순서.
FRONT_SITE = 0x80084C38  # 오브젝트 그리기의 깊이 읽기 `lh v1,0x1e($fp)`(정렬 표 칸 = 0x1f8 − 깊이, 다음 워드 `addiu a0,zero,0x1f8` 는 지연 칸에서 그대로 돈다)
FRONT_STUB = KSTUB + 0x100
FRONT_DEPTH = 0x80
DESC_STUB = 0x8000CD00  # 디버그 아이템 목록 설명창 루틴(apply 안 DESC_SRC)
HEAD_STUB = 0x8000FA00  # 주인공(t0)이 「벽 속 칸」에 서 있나 — 선 칸(x, 화면 줄 y)의 복셀 열에서 발 높이 바로 위 두 칸 중 하나라도 단단하면(머리 둘 자리가 없다 = 원판이 못 서는 칸) t4 에 1 을 더한다. t4~t9 만 쓴다(v0·v1 보존)
HEAD_SRC = """
 lh t5,6(t0)
 lh t6,8(t0)
 lui t8,0x801e
 lh t8,0x5d18(t8)
 lui t9,0x801d
 mult t6,t8
 lw t9,-0x2be8(t9)
 mflo t8
 nop
 addu t8,t8,t5
 sll t8,t8,1
 addu t9,t9,t8
 lhu t9,0(t9)
 lhu t7,0xa(t0)
 andi t9,t9,0x3f
 subu t7,t7,t9
 sltiu t9,t7,13
 beq t9,zero,hdout
 sll t8,t5,2
 addu t8,t8,t5
 sll t8,t8,6
 sll t9,t6,2
 addu t8,t8,t9
 lui t9,0x801e
 addiu t9,t9,-0x5478
 addu t8,t8,t9
 lw t8,0(t8)
 addiu t7,t7,1
hdl:
 srl t8,t8,2
 addiu t7,t7,-1
 bne t7,zero,hdl
 nop
 andi t8,t8,0xa
 beq t8,zero,hdout
 nop
 ori t4,zero,1
hdout:
 jr ra
 nop
"""
FRONT_SRC = f"""
 lw t0,0x48(fp)
 lui t1,0x800c
 addiu t1,t1,-0x19b8
 lh v1,0x1e(fp)
 bne t0,t1,fout
 lui t2,0x8001
 lw t3,{(WALL & 0xFFFF) - 0x10000:d}(t2)
 nop
 andi t3,t3,1
 beq t3,zero,fout
 nop
 lhu t4,0xa(t0)
 lhu t5,0x24(t0)
 nop
 sltiu t6,t5,5
 bne t6,zero,fsh
 move t6,t0
 ori t5,zero,4
fsh:
 beq t5,zero,fsd
 addiu t5,t5,-1
 sh t4,0x26(t6)
 sh t4,0x2e(t6)
 beq zero,zero,fsh
 addiu t6,t6,2
fsd:
 lbu t4,-0x7bdd(t2)
 jal {HEAD_STUB:#x}
 nop
 beq t4,zero,fout
 nop
 addiu v1,zero,{FRONT_DEPTH}
fout:
 j {FRONT_SITE + 8:#x}
 nop
"""
# NPC·오브젝트는 어느 주인공 걸음으로도 못 밟는다(마스터 12-06) — 걸음 검사의 개체 충돌은 「땅 줄이 같고 높이 차 −2~+2」일 때만 막아, 높이가 다른 주인공은 화면에서 겹쳐 선다. 주인공 방향키 걸음(0x844C)이면 원판 줄이나 화면 줄 어느 쪽이 같아도 맞닿음으로 보고 높이 차 판정은 건너뛴다.
ROW_SITE = 0x80036CF8  # `lh v0,0x1a($fp)` · 다음 `lw a0,0x2c($fp)` 는 지연 칸
ROW_STUB = 0x8000FB80
ROW_SRC = """
 lh v0,0x1a(fp)
 lh v1,8(a0)
 lh a1,0xa(a0)
 lh t4,0x1c(fp)
 lui t0,0x8000
 ori t0,t0,0x844c
 lbu t1,2(t0)
 lbu t2,0(t0)
 subu a1,a1,t4
 move t1,t2
 beq t1,zero,rorig
 addu a1,v1,a1
 beq v0,v1,rhit
 nop
rorig:
 bne v0,a1,rmiss
 nop
rhit:
 j 0x80036d2c
 nop
rmiss:
 j 0x80036e80
 nop
"""
NPC_SITE = 0x80036E3C  # `lh v0,0x22($fp)` · 다음 `nop` 은 지연 칸
NPC_STUB = 0x8000FC00
NPC_SRC = """
 lui t0,0x8000
 ori t0,t0,0x844c
 lbu t1,2(t0)
 lbu t2,0(t0)
 nop
 move t1,t2
 beq t1,zero,nnorm
 nop
 j 0x80036e64
 nop
nnorm:
 lh v0,0x22(fp)
 j 0x80036e44
 nop
"""
# 방향키 처리(0x8003BB.. — 조작 중 매 프레임, 걸음 도중이 아닐 때 패드를 읽는 자리)에 끼운다: 벽 통과 켬이고 주인공이 맵 한계 밖에 서 있으면(벽 통과로 밟은 출구가 다음 맵의 한계 밖 칸에 내려놓는다 —
# 카메라 밖이라 안 보이고 모든 걸음이 거부됐다) 한계 안으로 옮기고(오른쪽은 화면에 온전히 보이게 한 칸 더 안쪽) 맨 앞 그리기를 켠다.
# 이어서 「땅에 서기」(옛 처리 — 0x8424 가 1 일 때만 돈다. 12-08 부터 H_SRC 가 1 을 세우지 않아 안 돈다; 맵 한계 보정만 산다).
PAD_SITE = 0x8003BBB0  # `lui v1,0x801d` · `lw v1,0x6da8(v1)`
PAD_STUB = 0x8000F500  # 낮은 RAM 0xF500~0xFDFF 는 0(실측 12-04)
PAD_SRC = f"""
 lui t0,0x8001
 lw t1,{(WALL & 0xFFFF) - 0x10000:d}(t0)
 lw t2,0x38(fp)
 andi t1,t1,1
 beq t1,zero,pout
 lui t4,0x800c
 addiu t4,t4,-0x19b8
 bne t2,t4,pout
 lui t5,0x801d
 lh t6,6(t2)
 lh t7,0x65d8(t5)
 lh t8,0x65f4(t5)
 slt t9,t6,t7
 beq t9,zero,pc1
 addiu t8,t8,-1
 move t6,t7
pc1:
 slt t9,t8,t6
 beq t9,zero,pc2
 lh t7,0x6602(t5)
 addiu t6,t8,-1
pc2:
 lh t3,8(t2)
 lh t8,0x65a0(t5)
 nop
 slt t9,t3,t7
 beq t9,zero,pc3
 addiu t8,t8,-1
 move t3,t7
pc3:
 slt t9,t8,t3
 beq t9,zero,pc4
 lh t7,6(t2)
 move t3,t8
pc4:
 lh t8,8(t2)
 subu t7,t7,t6
 subu t8,t8,t3
 or t7,t7,t8
 beq t7,zero,pland
 nop
 sh t6,6(t2)
 sh t3,8(t2)
 ori t8,zero,1
 sb t8,-0x7bdd(t0)
 sb t8,-0x7bdc(t0)
pland:
 lbu t1,-0x7bdc(t0)
 nop
 addiu t1,t1,-1
 bne t1,zero,pout
 nop
 addiu sp,sp,-56
 sw ra,0(sp)
 sw a0,4(sp)
 sw a1,8(sp)
 sw a2,12(sp)
 sw a3,16(sp)
 sw t0,20(sp)
 sw t2,24(sp)
 lh t3,8(t2)
 lhu t4,0xa(t2)
 lui t7,0x801d
 sw t3,40(sp)
 sw t4,44(sp)
 addu t5,t3,t4
 lh t8,0x6602(t7)
 sw t5,28(sp)
 addiu t8,t8,3
 subu t6,t5,t8
 slti t9,t6,64
 bne t9,zero,pz0
 nop
 ori t6,zero,63
pz0:
 sw t6,36(sp)
 sw zero,48(sp)
 addiu t9,t4,6
 slt t8,t6,t9
 beq t8,zero,pup1
 nop
 move t9,t6
pup1:
 slt t8,t4,t9
 bne t8,zero,pup2
 nop
 ori t8,zero,1
 sw t8,48(sp)
 move t9,t6
pup2:
 move t6,t9
 slt t9,zero,t6
 beq t9,zero,prest
 nop
ploop:
 sw t6,32(sp)
 lw t2,24(sp)
 lw t5,28(sp)
 nop
 subu t8,t5,t6
 sh t8,8(t2)
 sh t6,0xa(t2)
 move a0,t2
 move a1,zero
 move a2,zero
 lui a3,0x8000
 ori a3,a3,0x8448
 lw a3,0(a3)
 jal 0x80035904
 nop
 andi v0,v0,0xffff
 ori t7,zero,0xffff
 beq v0,t7,pnext
 nop
 beq v0,zero,pnext
 nop
 lw t2,24(sp)
 lw t5,28(sp)
 nop
 subu t8,t5,v0
 sh t8,8(t2)
 sh v0,0xa(t2)
 lw t9,44(sp)
 sw v0,48(sp)
 slt t9,t9,v0
 beq t9,zero,pcam
 nop
 ori t9,zero,6
 sw t9,52(sp)
psl:
 lw t2,24(sp)
 nop
 lh t8,8(t2)
 nop
 addiu t8,t8,1
 sh t8,8(t2)
 move a0,t2
 move a1,zero
 move a2,zero
 lui a3,0x8000
 ori a3,a3,0x8448
 lw a3,0(a3)
 jal 0x80035904
 nop
 andi v0,v0,0xffff
 lw t9,48(sp)
 lw t2,24(sp)
 bne v0,t9,psb
 nop
 lw t9,52(sp)
 nop
 addiu t9,t9,-1
 sw t9,52(sp)
 bne t9,zero,psl
 nop
 beq zero,zero,pcam
 nop
psb:
 lh t8,8(t2)
 nop
 addiu t8,t8,-1
 sh t8,8(t2)
pcam:
 lw t2,24(sp)
 lw v0,48(sp)
 lh t8,8(t2)
 lw t9,40(sp)
 lw t6,44(sp)
 subu t8,t8,v0
 subu t9,t9,t6
 subu t9,t8,t9
 sll t9,t9,3
 lui t7,0x801e
 lh t6,0x4c58(t7)
 nop
 addu t6,t6,t9
 sh t6,0x4c58(t7)
 lw t0,20(sp)
 nop
 sb zero,-0x7bdc(t0)
 sb zero,-0x7bdd(t0)
 beq zero,zero,pend
 nop
pnext:
 lw t6,32(sp)
 lw t8,48(sp)
 lw t9,36(sp)
 bne t8,zero,pdn
 nop
 slt t8,t6,t9
 beq t8,zero,pswitch
 addiu t6,t6,6
 slt t8,t9,t6
 beq t8,zero,ploop
 nop
 move t6,t9
 beq zero,zero,ploop
 nop
pswitch:
 ori t8,zero,1
 sw t8,48(sp)
 move t6,t9
 slt t9,zero,t6
 bne t9,zero,ploop
 nop
 beq zero,zero,prest
 nop
pdn:
 addiu t6,t6,-6
 slt t9,zero,t6
 bne t9,zero,ploop
 nop
prest:
 lw t2,24(sp)
 lw t3,40(sp)
 lw t4,44(sp)
 nop
 sh t3,8(t2)
 sh t4,0xa(t2)
pend:
 lw ra,0(sp)
 lw a0,4(sp)
 lw a1,8(sp)
 lw a2,12(sp)
 lw a3,16(sp)
 addiu sp,sp,56
pout:
 lui v1,0x801d
 j {PAD_SITE + 8:#x}
 lw v1,0x6da8(v1)
"""
TOP_SRC = """
 lui t8,0x801d
 lw t7,-0x2be8(t8)
 lui t8,0x801e
 lh t8,0x5d18(t8)
 sll t9,a0,1
 addu t7,t7,t9
 mult a1,t8
 mflo t9
 nop
 sll t9,t9,1
 addu t7,t7,t9
 lhu t7,0(t7)
 sll t9,a0,2
 addu t9,t9,a0
 sll t9,t9,6
 lui t8,0x801e
 addiu t8,t8,-0x5478
 addu t9,t9,t8
 sll t8,a1,2
 addu t9,t9,t8
 lw t9,0(t9)
 andi v0,t7,0x3f
 move t8,zero
tl:
 andi t7,t9,2
 beq t7,zero,td
 nop
 addiu t8,t8,1
 slti t7,t8,16
 bne t7,zero,tl
 srl t9,t9,2
td:
 beq t8,zero,tn
 nop
 addiu t8,t8,-1
tn:
 jr ra
 addu v0,v0,t8
"""
SPEED_STUB = 0
# 고속 이동은 **플레이어 방향키 걸음에만**(마스터 11-30 「이벤트로 이동할 땐 고속 적용 안 되게」 · 전 기종): 이동 호출은 이벤트 걸음도 같은 길(0x8003ABEC)이라
# 호출 자리만으론 못 가른다. 플레이어 방향키 처리(0x8003BF5C — 걸음 속도 2, □ 달리기 4 를 엔티티 0 의 속도 바이트에 쓴다)가 돌 때만 표지(KEYFLAG)를 세우고,
# 이동 호출 스텁은 엔티티 0 이고 **방향키 걸음이 시작된 뒤 한 걸음 길이(두 배 속도로 8÷속도 프레임) 안**일 때만 속도를 곱한다(표지 = 걸음 시작 프레임 번호 TICK). ⚠ 방향키 처리는 걸음 **시작에만** 돌고 걸음 도중 프레임은 다른 코드가 이어 가므로, 표지를 프레임마다 지우면 첫 프레임만 두 배가 된다(12-01 마스터 「고속이동이 안되네」: 켬 20px/끔 16px). 이벤트 걸음은 방향키 걸음이 끝난 뒤 시작해 표지가 낡아 원판 속도.
KEY_SITE = 0x8003BF64  # 원래 `sb v0,-0x79e1($at)`(걸음 속도 2) — 한 걸음을 **시작할 때만** 지난다(걸음 도중엔 +0x3a 가 남아 이 처리를 건너뛴다). □ 달리기(4) 쓰기(0x8003BF88)는 늘 이 뒤라 여기서만 표지를 세운다
KEY_RET = 0x8003BF68
KEY_SB = 0xA022861F  # sb v0,-0x79e1($at)
KEY_STUB = KSTUB + 0x60
# 표지 자리는 스텁 바로 뒤 0 칸 — ⚠ STATE+0x210(0x80008610)은 쓰지 않는다: 낮은 RAM 0x8000 8500~ 은 원판이 쓰는 변수가 있어 거기에 1을 쓰면 고속 끔에서도 걸음이 느려졌다(실측 12-01, 걸음 8프레임 16px→8px)
FALL_STUB = KSTUB + 0xA0  # 파일 없음 대체(위 FALL_SRC)
KEY_SRC = f"""
 sb v0,-0x79e1(at)
 lui t0,0x8001
 lui t2,0x800b
 lw t1,{TICK & 0xFFFF:#x}(t2)
 nop
 sw t1,{(KEYFLAG & 0xFFFF) - 0x10000:d}(t0)
 j {KEY_RET:#x}
 nop
"""
SPEED_SRC = f"""
 lui t0,0x8001
 lw t1,{(WALL & 0xFFFF) - 0x10000:d}(t0)
 nop
 andi t1,t1,2
 beq t1,zero,sout
 nop
 bne a0,zero,sout
 nop
 lw t1,{(KEYFLAG & 0xFFFF) - 0x10000:d}(t0)
 lui t2,0x800b
 lw t3,{TICK & 0xFFFF:#x}(t2)
 nop
 subu t3,t3,t1
 sltiu t4,a1,3
 ori t5,zero,2
 beq t4,zero,wset
 nop
 ori t5,zero,4
wset:
 sltu t3,t3,t5
 beq t3,zero,sout
 nop
 sll a1,a1,1
sout:
 j {SPEED_FN:#x}
 nop
"""

# 카메라 추적 한계(11-28 마스터 「□ 달리기+고속이동이면 화면이 못 따라온다」): 필드 카메라 함수(…0x8003b3a0~0x8003b700, 카메라 x·y = u16 0x801E4C56·0x801E4C58)가
# 프레임당 이동 한도(x 0xc($fp) · y 0xe($fp))를 4 로 두고(y 는 주인공 속도≥3 이고 차이가 크면 2배) 그 이상은 못 따라간다. 고속 이동이면 한도를 ×4 로(×2 는 □ 달리기에서 x 가 48px 뒤처졌다 — 실측 11-28).
CAM_HOOK = 0x8003B594  # 원래 `sh v0,0xe($fp)` (앞 워드 `addiu v0,zero,4` 가 v0=4) — j 로 바꾸고(잎 함수라 $ra 보존), 지연 슬롯의 `addiu v0,zero,4`(0x8003B598)가 v0 를 다시 4 로 둔다
CAM_SRC = f"""
 lui t0,0x8000
 ori t0,t0,{WALL & 0xFFFF:#x}
 lw t1,0(t0)
 nop
 andi t1,t1,2
 beq t1,zero,cout
 nop
 sll v0,v0,2
cout:
 sh v0,0xe($fp)
 addiu sp,sp,-72
 sw ra,0(sp)
 sw v0,4(sp)
 sw v1,8(sp)
 sw a0,12(sp)
 sw a1,16(sp)
 sw a2,20(sp)
 sw a3,24(sp)
 sw t0,28(sp)
 sw t1,32(sp)
 sw t2,36(sp)
 sw t3,40(sp)
 sw t4,44(sp)
 sw t5,48(sp)
 sw t6,52(sp)
 sw t7,56(sp)
 sw t8,60(sp)
 sw t9,64(sp)
 jal {M5:#x}
 nop
 lw ra,0(sp)
 lw v0,4(sp)
 lw v1,8(sp)
 lw a0,12(sp)
 lw a1,16(sp)
 lw a2,20(sp)
 lw a3,24(sp)
 lw t0,28(sp)
 lw t1,32(sp)
 lw t2,36(sp)
 lw t3,40(sp)
 lw t4,44(sp)
 lw t5,48(sp)
 lw t6,52(sp)
 lw t7,56(sp)
 lw t8,60(sp)
 lw t9,64(sp)
 addiu sp,sp,72
 j 0x8003b59c
 nop
"""
CAM_STUB = 0
# 장 끝 띠 제목 고정(마스터 11-29 「띠 제목이 배경 스크롤과 함께 움직임」): 띠 글자는 지도 레이어가 아니라 **오브젝트(스프라이트) 그리기**(0x80084490 — 화면 x = 월드 x − (카메라 X − 16) − 0xA0)가 그린다.
# ⚠ 6장 끝(맵 GT42V0, 7장 진입)은 제외한다 — 그 연출은 스크립트가 띠 글자 오브젝트의 월드 x 를 카메라와 함께 +32 옮겨 원판이 이미 띠를 고정해 두는데, 이 훅이 카메라 항까지 고정하면 그 +32 가 그대로 화면 +32px 로 나온다(마스터 11-30 「7장 제목띠」).
# 카메라 X 읽기(`lhu v1,0x4c56(v1)` 0x800844D4)를 가로채, 현재 지도 이름 5·6째 글자가 「V0」(장 끝 연출 맵)이고 이 오브젝트의 화면 y 가 띠 높이(≥0x48, 화면 y ≥ 192)면 카메라 X 를 연출 시작 위치 0x0480 으로 고정한다. 그 밖엔 원판 그대로.
BAND_HOOK = 0x800844D4
BAND_RET = 0x800844DC
BAND_CAM = 0x480
BAND_STUB = 0
BAND_SRC = f"""
 lhu v1,0x4c56(v1)
 lui t0,0x801d
 lhu t1,0x65fc(t0)
 nop
 li t2,0x3056
 bne t1,t2,bdone
 nop
 lui a0,0x8001
 lw a1,{PARTY_PS - 0x80010000}(a0)
 nop
 addiu a1,a1,-1
 bne a1,zero,bnopty
 nop
 li a1,2
 sw a1,{PARTY_PS - 0x80010000}(a0)
bnopty:
 lbu t1,0x65f8(t0)
 nop
 li t2,0x47
 beq t1,t2,bdone
 nop
 lw t0,0x48($fp)
 nop
 lh t1,8(t0)
 nop
 sll t1,t1,4
 lhu t2,0xe(t0)
 lhu t3,0x10(t0)
 nop
 addu t1,t1,t2
 subu t1,t1,t3
 lui t2,0x801e
 lhu t2,0x4c58(t2)
 nop
 addiu t2,t2,-15
 subu t1,t1,t2
 addiu t1,t1,-0x78
 slti t2,t1,0x48
 bne t2,zero,bdone
 nop
 li v1,{BAND_CAM:#x}
bdone:
 j {BAND_RET:#x}
 nop
"""
_PAYLOAD = b""


def _blob(segs):
    """[(적재 구간 안 원본 주소, 낮은 RAM 목적지, 바이트)] → 복사기 + 바이트들(WARP_BLOB). 구간마다 단어 단위로 옮긴다."""
    src = ""
    for k, (s_, d_, data) in enumerate(segs):
        src += f"""
 lui t0,{s_ >> 16:#x}
 ori t0,t0,{s_ & 0xFFFF:#x}
 lui t1,{d_ >> 16:#x}
 ori t1,t1,{d_ & 0xFFFF:#x}
 li t2,{len(data) // 4}
cp{k}:
 lw t3,0(t0)
 addiu t0,t0,4
 sw t3,0(t1)
 sw zero,-4(t0)
 addiu t2,t2,-1
 bne t2,zero,cp{k}
 addiu t1,t1,4
"""
    copier, _ = E.asm(src + " j 0x80011bc8\n nop\n", COPIER)
    E.verify(copier, COPIER)
    head = b"".join(struct.pack("<I", w) for w in copier)
    out = head
    at = COPIER + len(head)
    # 원본 주소는 호출자가 맞춘 값이어야 한다 — 이어 붙은 순서와 같다
    assert at <= PAYLOAD_SRC
    out = out.ljust(PAYLOAD_SRC - COPIER, b"\0")
    for s_, _d, data in segs:
        assert s_ == PAYLOAD_SRC + len(out) - (PAYLOAD_SRC - COPIER), (
            "구간 원본 주소가 이어 붙은 자리와 다르다"
        )
        out += data
    assert len(out) <= EXTRA, f"늘린 구간(EXTRA)을 넘었다 {len(out)}B > {EXTRA}B · 구간 {[(hex(d), len(x)) for _s, d, x in segs]}"
    return out


def _apply_bss_skip(exe):
    """시작 코드(0x80011B98)가 0x800B79F0~0x801F8CB8 을 0 으로 민다 — 늘린 적재 구간(0x800BE800~)의 코드도 지워진다(11-18 실측).
    그 구간 중 파일에 든 0x800B79F0~0x800BE800(28,176B)은 **원판에서 전부 0** 이라 시작을 0x800BF800 으로 미뤄도 시작 직후 RAM 이 바이트까지 같다."""
    E._expect(exe, 0x80011B98, (0x3C02800B, 0x244279F0), "시작 코드 bss 지우기 시작")
    end = 0x800BE800 + EXTRA  # 늘린 구간 끝 — 이 뒤부터 시작 코드가 0 으로 민다
    words, _ = E.asm(
        f"lui v0,{(end + 0x8000) >> 16:#x}\naddiu v0,v0,{((end & 0xFFFF) ^ 0x8000) - 0x8000}",
        0x80011B98,
    )
    for k, w in enumerate(words):
        struct.pack_into("<I", exe, E._off(0x80011B98) + 4 * k, w)
    E._expect(exe, 0x80011BC0, (0, 0), "시작 코드 빈 자리(복사기 호출)")
    jw, _ = E.asm(f"j {COPIER:#x}", 0x80011BC0)
    struct.pack_into("<I", exe, E._off(0x80011BC0), jw[0])


def _build_stubs():
    """조우·벽·속도 스텁을 낮은 RAM(WARP)에 앉힐 바이트로 만든다."""
    global ENC_STUB, WALL_STUB, SPEED_STUB, _PAYLOAD
    at = WARP
    sw, _ = E.asm(ENC_SRC, at)
    E.verify(sw, at)
    payload = b"".join(struct.pack("<I", w) for w in sw)
    ENC_STUB = at
    at += len(sw) * 4
    ww, _ = E.asm(WALL_SRC, at)
    E.verify(ww, at)
    payload += b"".join(struct.pack("<I", w) for w in ww)
    WALL_STUB = at
    at += len(ww) * 4
    SPEED_STUB = KSTUB
    cw, _ = E.asm(CAM_SRC, at)
    E.verify(cw, at)
    payload += b"".join(struct.pack("<I", w) for w in cw)
    global CAM_STUB
    CAM_STUB = at
    at += len(cw) * 4
    bw, _ = E.asm(BAND_SRC, at)
    E.verify(bw, at)
    payload += b"".join(struct.pack("<I", w) for w in bw)
    global BAND_STUB
    BAND_STUB = at
    payload = payload.ljust((len(payload) + 3) // 4 * 4, b"\0")
    if len(payload) > STATE - WARP:
        raise SystemExit(f"🔴 스텁이 자리를 넘었다 — {len(payload)}B > {STATE - WARP}B")
    _PAYLOAD = payload


def apply(exe):
    """스텁 훅을 거는 첫 단계 — 시작 코드(bss 지우기 시작 · 복사기 호출)와 전투·충돌·이동 호출 자리를 고친다."""
    _build_stubs()
    _apply_bss_skip(exe)
    E._expect(exe, ENC_HOOK, (0x10600003, 0), "전투 핸들러 건너뜀 분기")
    ew, _ = E.asm(f"j {ENC_STUB:#x}", ENC_HOOK)
    struct.pack_into("<I", exe, E._off(ENC_HOOK), ew[0])
    E._expect(exe, WALL_HOOK, (0x0C000000 | ((WALL_FN >> 2) & 0x3FFFFFF),), "충돌 판정 호출")
    ww, _ = E.asm(f"jal {WALL_STUB:#x}", WALL_HOOK)
    struct.pack_into("<I", exe, E._off(WALL_HOOK), ww[0])
    for sh_ in SPEED_HOOKS:
        E._expect(exe, sh_, (0x0C000000 | ((SPEED_FN >> 2) & 0x3FFFFFF),), "엔티티 이동 호출")
        spw, _ = E.asm(f"jal {SPEED_STUB:#x}", sh_)
        struct.pack_into("<I", exe, E._off(sh_), spw[0])
    E._expect(exe, KEY_SITE, (KEY_SB,), "플레이어 방향키 걸음 속도 쓰기")
    kw, _ = E.asm(f"j {KEY_STUB:#x}", KEY_SITE)
    struct.pack_into("<I", exe, E._off(KEY_SITE), kw[0])
    E._expect(exe, CAM_HOOK, (0xA7C2000E,), "카메라 y 한도 쓰기")
    E._expect(exe, CAM_HOOK + 4, (0x24020004,), "카메라 한도 기본값 4")
    cw, _ = E.asm(
        f"j {CAM_STUB:#x}", CAM_HOOK
    )  # 카메라 함수는 잎 함수라 $ra 를 안 저장한다 — jal 금지, j 로 갔다가 j 로 돌아온다
    struct.pack_into("<I", exe, E._off(CAM_HOOK), cw[0])
    for _site in MENU_CALLS:
        E._expect(exe, _site, (0x0C000000 | ((MENU_FN & 0x0FFFFFFF) >> 2),), "필드 메뉴 열기 호출")
        _mw, _ = E.asm(f"jal {M5_MENU:#x}", _site)
        struct.pack_into("<I", exe, E._off(_site), _mw[0])
    for _fl in FALL_SITES:
        E._expect(exe, _fl, (0x0C000000 | ((FALL_ERR & 0x0FFFFFFF) >> 2),), "파일 없음 오류 호출")
        flw, _ = E.asm(f"jal {FALL_STUB:#x}", _fl)
        struct.pack_into("<I", exe, E._off(_fl), flw[0])
    E._expect(
        exe, H_HOOK, (0x0C000000 | ((0x80035904 & 0x0FFFFFFF) >> 2),), "충돌 안 지형 높이 조회 호출"
    )
    hw, _ = E.asm(f"jal {H_STUB:#x}", H_HOOK)
    struct.pack_into("<I", exe, E._off(H_HOOK), hw[0])
    E._expect(exe, FRONT_SITE, (0x87C3001E, 0x240401F8), "오브젝트 그리기 깊이 읽기")
    fw, _ = E.asm(f"j {FRONT_STUB:#x}", FRONT_SITE)
    struct.pack_into("<I", exe, E._off(FRONT_SITE), fw[0])
    E._expect(exe, PAD_SITE, (0x3C03801D, 0x8C636DA8), "방향키 처리의 패드 읽기")
    pw, _ = E.asm(f"j {PAD_STUB:#x}", PAD_SITE)
    struct.pack_into("<I", exe, E._off(PAD_SITE), pw[0])
    E._expect(exe, ROW_SITE, (0x87C2001A, 0x8FC4002C), "걸음 검사 개체 줄 읽기")
    rw, _ = E.asm(f"j {ROW_STUB:#x}", ROW_SITE)
    struct.pack_into("<I", exe, E._off(ROW_SITE), rw[0])
    E._expect(exe, NPC_SITE, (0x87C20022, 0), "걸음 검사 개체 높이 차 읽기")
    nw, _ = E.asm(f"j {NPC_STUB:#x}", NPC_SITE)
    struct.pack_into("<I", exe, E._off(NPC_SITE), nw[0])
    E._expect(exe, CHK_SITE, (0x87C20016,), "걸음 검사 단차 읽기")
    cw2, _ = E.asm(f"j {CHK_STUB:#x}", CHK_SITE)
    struct.pack_into("<I", exe, E._off(CHK_SITE), cw2[0])
    E._expect(exe, BAND_HOOK, (0x94634C56,), "오브젝트 그리기 카메라 X 읽기")
    bw, _ = E.asm(f"j {BAND_STUB:#x}", BAND_HOOK)
    struct.pack_into("<I", exe, E._off(BAND_HOOK), bw[0])
    return f"스텁 {len(_PAYLOAD)}B(낮은 RAM {WARP:#x})"


# ══ 디버그 메뉴(11-27, 마스터 「pce제외 디버그 진행하자」 · 자리 (나) = 시스템 창 5번째 줄 「디버그」) ══════════════════════════════════
# 원판 시스템 창 함수(`0x80033C94`, 4줄: 메시지속도·리더변경·키설정변경·세이브/로드)를 **통째로 복사**해 디버그 창으로 쓴다 — 창·커서·소리·취소가
# 원판과 같다. 복사본은 낮은 RAM 에 실리고(워프 코드와 같은 복사기), 줄 라벨은 우리 목록을 읽고, 「고름」은 우리 분배기가 맡는다.
# 시스템 창은 5줄로 키우고(높이 4→5 · 커서 한계 · 마지막 줄 점프) 5번째 줄(원판 문자열 풀에 이미 있던 「게임끝내기」 자리)을 「디버그」로 바꾼다.
# 워프 목록(장 시작 맵)은 같은 복사를 한 번 더 한다(줄 9개).
SYS_FN = 0x80033C94
SYS_LEN = 0x3FC
SYS_LABEL = "디버그"  # 마스터 11-28 「반각공백 왼쪽정렬이면 디버그 모드는 다시 디버그로」
SYS_LABEL_SHORT = "디버그"  # 원래 풀 5번째 칸(5코드) 채움용
SYSPOOL = 0x8000AE00  # 시스템 창 새 문자열 풀(1~4번째 줄 + 「디버그 모드」)
M1 = 0x8000A000  # 디버그 창: 복사본 · 분배기/동작 · 문자열 (낮은 RAM 0xA000~0xAFFF — 실행 중 상태에서 0 이고 안 변하는 4KB, 11-27 실측)
M1_ASM = M1 + 0x400
M1_STR = M1 + 0xA00
M2 = 0x8000C000  # 워프(장 시작) 목록 창 (0xC000~0xDBFF 도 0)
M2_ASM = M2 + 0x400
M2_STR = M2 + 0x900
# 종류 · 라벨(상태 있는 줄은 끝이 「꺼짐」 — 마스터 11-27: 켬/끔 값은 오른쪽 같은 열에 맞추려 이름과 값 사이를 공백으로 채운다. 이 창은 목록 모드라 공백이 반 칸(6px) — 줄 폭 9칸(cursor_hook.LIST_COLS 7~11 안). 맞춤 공백은 전각 공백(U+3000 — 반각 처리 대상이 아니다)) — 우선순위(마스터 11-27): ① 조우 끄기·벽 뚫기·워프 ② 경험치·돈·아이템 ③ 이동 속도
OFF = "\ue050\ue051\ue051"  # 값 글자 = 원판 Ｏ·Ｆ·Ｎ 을 오른쪽 3열 민 추가 글리프(font.FULL_DOTS) — 줄 끝이 커서 상자 오른쪽에 붙는다(IV 와 같은 규칙, 11-28)
M1_ITEMS = [  # 마스터 11-27 전 기종 순서: 고속 이동 → 벽 통과 → 전투 없음(켜고 끄기) → 경험치 → 소지금 → 목록형(장 이동). 워프 장소·아이템 줄은 이름 목록 UI 가 생길 때까지 뺐다 — 동작 코드(act_place·act_item·M3 창)는 남겨 둔다
    (
        "speed",
        "고속 이동" + "　" + OFF,
    ),  # 마스터 11-28 「OFF 를 오른쪽에 붙여」 — 값 앞 간격에 반 칸(공백 한 개)씩 더해 줄 끝을 창 오른쪽 끝(9칸)에 맞춘다
    ("wall", "벽 통과" + "　　" + OFF),
    ("enc", "전투 없음" + "　" + OFF),
    ("exp", "경험치 증가"),
    ("gold", "소지금\ue021만 증가"),
    ("item", "아이템"),
    ("warp", "장 변경"),
]
# 5장·8장은 목록에서 뺀다(마스터 11-28 「못 움직이는 곳이면 빼는 게 낫다」 — 둘 다 도착하면 주인공이 안 그려진다: 5장은 맵 동쪽 끝 출구 칸 시작(원판 그대로),
# 8장은 카메라가 맵 왼쪽 위에 서고 파티가 안 나온다. 의미 있는 시작 좌표로 옮기는 길이 생기면 되살린다). 줄 i → 장 CHAPTERS[i].
# 장 변경(마스터 11-28): 장 k 로 가는 길 = **앞 장의 끝 요약 연출 맵(`*V0`)** 을 원판 스크립트 `14 88 06 <맵> …`(맵 이동, 장 끝 맵에서 쓰는 것과 같은 연산)으로 부른다.
# 연출이 끝나면 원판 이벤트가 장 번호를 올리고 다음 장 첫 장면으로 보내므로 도착 지점·파티·카메라는 원판이 처리한다(5장·종장도 되살아난다).
# 서장은 연출이 없어 옛 길(`14 02 FF 00`). 종장(8)은 시작 맵 FR5005 로 직접(원판 SC800 이 쓰는 인자 그대로).
V0 = [
    "MT70V0",
    "MR43V0",
    "AT09V0",
    "CT22V0",
    "OT12V0",
    "ST12V0",
    "GT42V0",
]  # 장 0~6 의 끝 연출 맵 → 장 1~7 로 들어간다
CHAPTER_ROWS = (
    [("서장", None, 0)]
    + [(f"{k}장", V0[k - 1], k - 1) for k in range(1, 8)]
    + [("최종장", "FR5005", 8)]
)  # (라벨, 맵, 장 변수 값)
# 장 시작 파티(번호: 0 쥬리오 · 1 크리스 · 4 루레) — 공략집(게임피아 부록) HUD 근거 쪽: 서장 p.7(크리스) · 1장 p.13 · 2장 p.16(루레) · 3·4장 p.18 · 5장 p.20·21 · 6장 p.21 = 쥬리오·크리스(루레는 2장 시작에만).
# 7장·최종장 = 쥬리오·크리스·(3번 슬롯 비움)·스텔라(10) 4번 슬롯(마스터 판정 11-29 — 명단 −1 은 원판 합류 루틴이 그 슬롯만 비우고 다음 칸을 잇는다, 0x8005B07C). None = 지금 파티 유지. ⚠ 공략집은 PC판이라 PS1 과 다를 수 있다. CHAPTER_ROWS 줄 순서.
# 반영 순서(마스터 11-29): 장 끝 연출을 먼저 돌리고(합류 루틴을 먼저 돌리면 연출이 시작하지 않는다 — 실측), 연출 맵(V0)을 떠난 뒤 TICK 프레임 수가 지나면 명단을 쓰고 합류 루틴(스탯 보존)을 돌린다.
# 마스터 11-30: 2장 로디 · 4장 모리슨·구스 · 5장 휘리가 장 시작 파티에 빠졌다(DOS 캡처) — 합류 순서가 슬롯 순서(새턴 줄거리표 `story-bible.md`: 1장 +로디 +루레 · 3장 +모리슨 +구스 · 4장 +휘리).
# 최종장은 듀르젤(12)을 3번 슬롯에 둔다 — 원판 도착 이벤트가 이야기 도중 스스로 더하는 자리(3번)와 같고, 우리 반영이 그 뒤에 와서 그를 지우던 것을 막는다.
CHAPTER_PARTY = [
    [0, 1],
    [0, 1],
    [0, 1, 4, 3],  # 원판 스크립트 대조 11-30: 루레 2번·로디 3번 슬롯
    [0, 1],
    [0, 1, 5, 6],
    [0, 1, 8],
    [0, 1],
    [0, 1, -1, 10],
    [0, 1, 12, 10],
]
M5_APPLY = M5 + 0x100  # 명단 쓰기 + 합류 루틴(스탯 보존) — 메뉴 열기 훅이 부른다
M5_MENU = (
    M5 + 0x240
)  # 필드 메뉴 열기(`jal 0x80034090`) 앞 훅 — 대기 중(PS=4)이면 메뉴 함수 안에서 명단을 바꾼다
MENU_FN = 0x80034090
MENU_CALLS = (0x8006E4A4, 0x8006E63C)
M2_ITEMS = [(f"ch{i}", t) for i, (t, _m, _v) in enumerate(CHAPTER_ROWS)]
M1_XYWH = (0x1C, 0x2B, 9, len(M1_ITEMS))
M2_XYWH = (0x60, 0x10, 4, len(M2_ITEMS))
M3 = 0x8000E800  # 장소 번호 고르기 창(0xE800~0xFFFF 도 0)
M3_ASM = M3 + 0x400
M3_STR = (
    M3 + 0x800
)  # 줄 글 작업 칸(8줄 × (12코드 + 종결)) — 스크롤 때마다 아이템 이름을 이 칸에 복사한다
M3_VALID = M3 + 0x8E0  # 이름이 있는 아이템 번호 목록(u16 × M3_CNT)
M3_ROWS = 7  # 아이템 목록 창 줄 수(이름 목록 · 위/아래 스크롤 — IV 와 같은 7줄 — 끝에서 멈춘다, 원판 도구 목록과 같다 11-30)
M3_NAME = 10  # 줄당 글자 코드 수 상한(창 열 수 — 넘으면 줄이 접힌다)
M3_XYWH = (0x50, 0x10, 10, M3_ROWS)
# 합류 루틴(apply_party) 자리와 저장 칸 — 낮은 RAM 0xCC00~0xDBFF 는 0(런타임 실측 11-29 — M2 뒤 빈 곳). 저장 칸 = 레코드 10개 0x48B.
# 12-01 마스터 판정으로 디버그 「파티」 줄·목록 창은 걷었다(합류 루틴만 남음).
M4 = 0x8000CC00
M4_ASM = M4 + 0x400
M4_SAVE = M4 + 0xA00  # 합류 루틴 호출 전 레코드 저장 칸(720B)
ROSTER = 0x801D67F0  # 파티 명단 u16[4](번호, 0xFFFF = 빈 슬롯) — ⚠ 4칸뿐이다: 뒤(0x801D67F8~)는 다른 변수(스크립트 포인터 등)라 쓰면 메뉴·이벤트가 얼어붙는다(마스터 11-29 「파티 변경 후 프리징」 진짜 원인)
ACTIVE4 = 0x801E5D10
SETUP_PARTY = 0x8005AEA4  # 명단으로 레코드(0x800C05F0, 0x48×10)를 기본표에서 다시 짓는다(합류 루틴)
ITEM_TBL = 0x800A6736  # 아이템 이름 표(u16 오프셋 × 번호, 파일 0x96F36) — 기준은 ITEM_BASE, 문자열은 0xFFFF 종결(「이름 0 접미」는 0 에서 자른다)
ITEM_BASE = 0x800A682C  # (파일 0x9702C)
ITEM_TBL_FILE = 0x96F36
_STATE_BITS = {"wall": ("WALL", 1), "speed": ("WALL", 2), "enc": ("TOG", 1)}


def _w(*ws):
    return b"".join(struct.pack("<I", w) for w in ws)


def _clone(exe, base, n, xywh, str_addr, disp_addr, lr=None, scroll=None, frame=None, cancel=None):
    """원판 시스템 창 함수의 복사본(줄 수 n · 창 x y w · 문자열 목록 · 분배기 주소를 바꾼 것)."""
    sp = E._off(SYS_FN)
    code = bytearray(exe[sp : sp + SYS_LEN])
    assert struct.unpack_from("<I", code, 0)[0] == 0x27BDFFC8, "시스템 창 함수 머리가 다르다"

    def at(a):
        return a - SYS_FN

    def put(a, words):
        for k, w in enumerate(words):
            struct.pack_into("<I", code, at(a) + 4 * k, w)

    def get(a):
        return struct.unpack_from("<I", code, at(a))[0]

    # 복사본 안 절대 점프(`j`) 재배치 — 먼저 한다(아래 우리 점프는 그대로 둔다)
    for o in range(0, SYS_LEN, 4):
        wd = struct.unpack_from("<I", code, o)[0]
        if wd >> 26 == 2:
            t = (SYS_FN & 0xF0000000) | ((wd & 0x3FFFFFF) << 2)
            if SYS_FN <= t < SYS_FN + SYS_LEN:
                struct.pack_into(
                    "<I", code, o, 0x08000000 | (((t - SYS_FN + base) >> 2) & 0x3FFFFFF)
                )
    assert (
        get(0x80033CCC) == 0x2404002E
        and get(0x80033CD0) == 0x24050033
        and get(0x80033CD4) == 0x24060006
        and get(0x80033CD8) == 0x24070004
    ), "시스템 창 만들기 인자"
    x, y, w_, h_ = xywh
    put(
        0x80033CCC,
        E.asm(f"addiu a0,zero,{x}\naddiu a1,zero,{y}\naddiu a2,zero,{w_}\naddiu a3,zero,{h_}", 0)[
            0
        ],
    )
    strptr = E.asm(f"lui v0,{str_addr >> 16:#x}\nori v0,v0,{str_addr & 0xFFFF:#x}", 0)[0]
    for a in (0x80033D90, 0x80033E44):
        assert (get(a), get(a + 4)) == (0x3C02801E, 0x8C424BA0), "문자열 목록 읽기 자리가 다르다"
        put(a, strptr)
    assert (
        get(0x80033F18) == 0x24020003
        and get(0x80033F48) == 0x24020003
        and get(0x80033F3C) == 0x28430004
    )
    put(0x80033F18, E.asm(f"addiu v0,zero,{n - 1}", 0)[0])
    put(0x80033F48, E.asm(f"addiu v0,zero,{n - 1}", 0)[0])
    put(0x80033F3C, E.asm(f"slti v1,v0,{n}", 0)[0])
    assert get(0x80033F80) == 0x87C20016, "고름 분기 자리가 다르다"  # lh v0,0x16(fp)
    put(0x80033F80, [0x08000000 | ((disp_addr >> 2) & 0x3FFFFFF), 0])
    if lr:  # ← → 를 「첫·끝 줄로 점프」 대신 우리 루틴으로(왼쪽은 지연 슬롯이 다음 워드 lui v1 이라 무해)
        assert get(0x80033EFC) == 0xA7C00016 and get(0x80033F1C) == 0xA7C20016, (
            "← → 처리 자리가 다르다"
        )
        put(0x80033EFC, [0x0C000000 | ((lr[0] >> 2) & 0x3FFFFFF)])
        put(0x80033F18, [0x0C000000 | ((lr[1] >> 2) & 0x3FFFFFF), 0])
    if scroll:  # 맨 윗줄에서 ↑ / 맨 아랫줄에서 ↓ — 원판은 거기서 커서를 멈춘다 → 우리 스크롤 루틴으로(잎이 아니라 $ra 는 프레임에 저장돼 있다)
        assert get(0x80033F30) == 0xA7C00016 and get(0x80033F48) == 0x24020000 + n - 1
        put(0x80033F30, [0x0C000000 | ((scroll[0] >> 2) & 0x3FFFFFF)])
        put(0x80033F48, [0x0C000000 | ((scroll[1] >> 2) & 0x3FFFFFF)])
    if frame:  # 프레임 고리 끝(`j 고리 머리`) → 우리 루틴(끝에서 고리 머리로 돌아간다)
        assert get(0x80033F50) >> 26 == 2
        put(0x80033F50, [0x08000000 | ((frame >> 2) & 0x3FFFFFF)])
    if cancel:  # ✕ 로 닫는 길의 효과음 호출 → 우리 루틴(설명창을 닫고 효과음으로 이어 간다)
        assert get(0x80033DE4) == 0x0C000000 | ((0x80015798 >> 2) & 0x3FFFFFF)
        put(0x80033DE4, [0x0C000000 | ((cancel >> 2) & 0x3FFFFFF)])
    return bytes(code)


def _strings(items, enc, base):
    """[(줄 시작 주소, 코드열)] + 바이트 — 원판 풀과 같은 꼴(`코드… 0x8000` 이어 붙임)."""
    out, at = b"", []
    for _k, text in items:
        c = enc(text)
        at.append((base + len(out), c))
        out += b"".join(struct.pack("<H", x) for x in c) + struct.pack("<H", 0x8000)
    return out.ljust((len(out) + 3) // 4 * 4, b"\0"), at


def _list_asm(cnt, rows, valid, strbuf, cont, space, disp, name):
    """목록 창 분배기·스크롤·갱신 asm(아이템 목록·파티 목록 공용) — disp = ○ 눌렀을 때(`disp:` 부터 `dend` 앞까지), name = 줄 이름 글자를 t6(원천 포인터)·t8(최대 코드 수)·t9(목적지)로 준비하는 조각."""
    wb = lambda a: a - BASE
    return f"""{disp}dend:
 j {cont:#x}
 nop
scru:
 addiu sp,sp,-8
 sw ra,0(sp)
 lui t0,0x8001
 lw t1,{wb(IDX)}(t0)
 nop
 blez t1,su_w
 nop
 addiu t1,t1,-1
 sw t1,{wb(IDX)}(t0)
 jal refresh
 nop
 beq zero,zero,su_e
 move t7,zero
su_w:
 move t7,zero
su_e:
 lw ra,0(sp)
 nop
 addiu sp,sp,8
 addiu t6,zero,-1
 sh t6,0x18(fp)
 sh t7,0x16(fp)
 jr ra
 move v0,t7
scrd:
 addiu sp,sp,-8
 sw ra,0(sp)
 lui t0,0x8001
 lw t1,{wb(IDX)}(t0)
 nop
 addiu t2,t1,{rows}
 slti t3,t2,{cnt}
 beq t3,zero,sd_w
 nop
 addiu t1,t1,1
 sw t1,{wb(IDX)}(t0)
 jal refresh
 nop
 beq zero,zero,sd_e
 addiu t7,zero,{rows - 1}
sd_w:
 addiu t7,zero,{rows - 1}
sd_e:
 lw ra,0(sp)
 nop
 addiu sp,sp,8
 addiu t6,zero,-1
 sh t6,0x18(fp)
 sh t7,0x16(fp)
 jr ra
 move v0,t7
adjl:
 addiu sp,sp,-8
 sw ra,0(sp)
 lui t0,0x8001
 lw t1,{wb(IDX)}(t0)
 nop
 bgtz t1,al0
 nop
 sh zero,0x16(fp)
al0:
 addiu t1,t1,-{rows}
 bgez t1,al1
 nop
 move t1,zero
al1:
 sw t1,{wb(IDX)}(t0)
 jal refresh
 nop
 lw ra,0(sp)
 nop
 addiu sp,sp,8
 addiu t6,zero,-1
 sh t6,0x18(fp)
 jr ra
 nop
adjr:
 addiu sp,sp,-8
 sw ra,0(sp)
 lui t0,0x8001
 lw t1,{wb(IDX)}(t0)
 nop
 slti t2,t1,{max(cnt - rows, 0)}
 bne t2,zero,ar0
 nop
 addiu t2,zero,{min(rows, cnt) - 1}
 sh t2,0x16(fp)
ar0:
 addiu t1,t1,{rows}
 slti t2,t1,{max(cnt - rows + 1, 1)}
 bne t2,zero,ar1
 nop
 addiu t1,zero,{max(cnt - rows, 0)}
ar1:
 sw t1,{wb(IDX)}(t0)
 jal refresh
 nop
 lw ra,0(sp)
 nop
 addiu sp,sp,8
 addiu t6,zero,-1
 sh t6,0x18(fp)
 jr ra
 nop
refresh:
 lui t0,0x8001
 lw t1,{wb(IDX)}(t0)
 lui t2,{strbuf >> 16:#x}
 ori t2,t2,{strbuf & 0xFFFF:#x}
 move t3,zero
 lui a1,0
 ori a1,a1,0xFFFF
rloop:
 addu t4,t1,t3
 slti t5,t4,{cnt}
 beq t5,zero,rblank
 nop
 sll t4,t4,1
 lui t5,{valid >> 16:#x}
 ori t5,t5,{valid & 0xFFFF:#x}
 addu t5,t5,t4
 lhu t5,0(t5)
 nop
{name}ncopy:
 lhu a0,0(t6)
 nop
 beq a0,zero,pad
 nop
 beq a0,a1,pad
 nop
 sh a0,0(t9)
 addiu t6,t6,2
 addiu t9,t9,2
 addiu t8,t8,-1
 bne t8,zero,ncopy
 nop
pad:
 beq t9,t2,rblank
 nop
 li a0,0x8000
 sh a0,0(t9)
 addiu t2,t9,2
 beq zero,zero,rdone
 nop
rblank:
 li a0,{space}
 sh a0,0(t2)
 li a0,0x8000
 sh a0,2(t2)
 addiu t2,t2,4
rdone:
 addiu t3,t3,1
 slti a2,t3,{rows}
 bne a2,zero,rloop
 nop
 jr ra
 nop
"""


def apply_menu(exe, enc):
    """(`build.py` 가 UI 글 반영·검증이 끝난 뒤 부른다) 디버그 메뉴를 심는다 — exe 를 고치고 WARP_BLOB 에 복사본·분배기·동작·문자열을 싣는다."""
    n1, n2 = len(M1_ITEMS), len(M2_ITEMS)
    wb = lambda a: a - BASE  # BASE(0x80010000) 기준 부호 있는 오프셋
    str1, at1 = _strings(M1_ITEMS, enc, M1_STR)
    str2, _at2 = _strings(M2_ITEMS, enc, M2_STR)
    space = enc(" ")[0]
    pool = b"".join(struct.pack("<HH", space, 0x8000) for _ in range(M3_ROWS))
    ents = struct.unpack_from("<131H", exe, ITEM_TBL_FILE)
    # 이름 표 번호 i = 아이템 번호 i+1(단검 = 표 0 번 = 1번 — 11-28 마스터 「하나씩 밀렸다」). 이름이 빈 칸(구분용 더미)은 목록에서 뺀다.
    valid = [
        i
        for i in range(122)
        if ents[i] and struct.unpack_from("<H", exe, ITEM_TBL_FILE + 0xF6 + ents[i])[0]
    ]
    # 표시 순서만 바꾼다(지급 번호 = 표 번호+1 은 그대로) — 사피 제1권은 원판 표에서 맨 뒤(118)라 제2권(107) 앞으로 당겨 제1~9권이 이어지게(마스터 11-29)
    if 118 in valid and 107 in valid:
        valid.remove(118)
        valid.insert(valid.index(107), 118)
    m3_cnt = len(valid)
    str3 = pool.ljust(M3_VALID - M3_STR, b"\0") + b"".join(struct.pack("<H", i) for i in valid)
    str3 = str3.ljust((len(str3) + 3) // 4 * 4, b"\0")
    cont3 = M3 + 0x384
    off_cc, on_cc = (
        enc("\ue051\ue051"),
        enc("\ue052　"),
    )  # 값 칸 = 「ＯＦＦ」 3칸 중 뒤 두 글자 — 켬은 「ＯＮ　」(짧은 값은 같은 시작 x, 뒤를 전각 공백)
    var = {"WALL": WALL, "TOG": TOG}
    state_at = {
        k: at1[i][0] + 2 * (len(at1[i][1]) - 2)
        for i, (k, _t) in enumerate(M1_ITEMS)
        if k in _STATE_BITS
    }

    # ── 아이템 목록 창(11-28 마스터 「워프/아이템도 가능하면 추가」) — 이름 목록 · 위/아래 가장자리 스크롤 · ○ = 1개 지급(목록 유지) · ✕ 닫기
    #    이름은 게임 아이템 이름 표(ITEM_TBL)에서 런타임에 읽는다. IDX = 맨 윗줄의 목록 인덱스.
    DISP3 = f"""disp:
 lh v0,0x16(fp)
 nop
 lui t0,0x8001
 lw t1,{wb(IDX)}(t0)
 nop
 addu t1,t1,v0
 slti t2,t1,{m3_cnt}
 beq t2,zero,dend
 nop
 sll t1,t1,1
 lui t2,{M3_VALID >> 16:#x}
 ori t2,t2,{M3_VALID & 0xFFFF:#x}
 addu t2,t2,t1
 lhu t3,0(t2)
 lui t0,0x801d
 addiu t3,t3,1
 lhu t1,0x65d0(t0)
 ori t0,t0,0xab40
 sltiu v1,t1,0x20
 beq v1,zero,dend
 nop
 sll v1,t1,1
 addu v1,v1,t0
 sh t3,0(v1)
 lui t0,0x801d
 addiu t1,t1,1
 sh t1,0x65d0(t0)
"""
    NAME3 = f""" sll t5,t5,1
 lui t6,{ITEM_TBL >> 16:#x}
 ori t6,t6,{ITEM_TBL & 0xFFFF:#x}
 addu t6,t6,t5
 lhu t6,0(t6)
 lui t7,{ITEM_BASE >> 16:#x}
 ori t7,t7,{ITEM_BASE & 0xFFFF:#x}
 addu t6,t6,t7
 li t8,{M3_NAME}
 move t9,t2
"""
    L3 = [_list_asm(m3_cnt, M3_ROWS, M3_VALID, M3_STR, cont3, space, DISP3, NAME3)]
    words3, lab3 = E.asm("\n".join(L3), M3_ASM)
    E.verify(words3, M3_ASM)
    asm3 = _w(*words3)
    assert len(asm3) <= M3_STR - M3_ASM, f"장소 창 분배기가 자리를 넘었다 {len(asm3)}B"
    # ── 합류 루틴(apply_party) — 명단(ROSTER)을 SetupParty 로 레코드에 다시 지으면서 같은 번호 레코드는 옛 것을 되돌려 레벨·경험치·장비를 보존한다.
    #    12-01 마스터 「ed3 는 파티 변경 뺀다」로 디버그 파티 목록 창(M4)은 걷었다 — 이 루틴은 **장 변경**(CHAPTER_PARTY)의 파티 꾸리기가 그대로 쓴다.
    APPLY = f"""
apply_party:
 addiu sp,sp,-24
 sw ra,16(sp)
 lui t0,{PARTY >> 16:#x}
 ori t0,t0,{PARTY & 0xFFFF:#x}
 lui t1,{M4_SAVE >> 16:#x}
 ori t1,t1,{M4_SAVE & 0xFFFF:#x}
 li t2,180
sv:
 lw t3,0(t0)
 addiu t0,t0,4
 sw t3,0(t1)
 addiu t2,t2,-1
 bne t2,zero,sv
 addiu t1,t1,4
 lui a0,{ROSTER >> 16:#x}
 ori a0,a0,{ROSTER & 0xFFFF:#x}
 lui a1,{ACTIVE4 >> 16:#x}
 ori a1,a1,{ACTIVE4 & 0xFFFF:#x}
 jal {SETUP_PARTY:#x}
 nop
 lui t0,{PARTY >> 16:#x}
 ori t0,t0,{PARTY & 0xFFFF:#x}
 lui t1,{M4_SAVE >> 16:#x}
 ori t1,t1,{M4_SAVE & 0xFFFF:#x}
 move t4,zero
rj:
 lhu t5,0(t0)
 nop
 andi t5,t5,0x8000
 beq t5,zero,rnext
 nop
 lhu t6,2(t0)
 move t7,t1
 li t8,10
ro:
 lhu t5,0(t7)
 nop
 andi t5,t5,0x8000
 beq t5,zero,ronext
 nop
 lhu t9,2(t7)
 nop
 bne t9,t6,ronext
 nop
 li a2,18
 move a0,t7
 move a1,t0
cp:
 lw v0,0(a0)
 addiu a0,a0,4
 sw v0,0(a1)
 addiu a2,a2,-1
 bne a2,zero,cp
 addiu a1,a1,4
 beq zero,zero,rnext
 nop
ronext:
 addiu t7,t7,0x48
 addiu t8,t8,-1
 bne t8,zero,ro
 nop
rnext:
 addiu t0,t0,0x48
 addiu t4,t4,1
 slti t5,t4,10
 bne t5,zero,rj
 nop
 lw ra,16(sp)
 nop
 addiu sp,sp,24
 jr ra
 nop
"""
    words4, lab4 = E.asm(APPLY, M4_ASM)
    E.verify(words4, M4_ASM)
    asm4 = _w(*words4)
    assert len(asm4) <= M4_SAVE - M4_ASM, f"합류 루틴이 자리를 넘었다 {len(asm4)}B"
    # ── 분배기·동작(디버그 창)
    cont1 = M1 + 0x384  # 복사본 안 「창 가리기 해제 · 한 바퀴 더」 자리(원판 0x80034018)
    cont2 = M2 + 0x384
    L = ["disp:\n lh v0,0x16(fp)\n nop"]
    for i, (k, _t) in enumerate(M1_ITEMS):
        L.append(
            f" li v1,{i}\n bne v0,v1,nx{i}\n nop\n jal act_{k}\n nop\n j {cont1:#x}\n nop\nnx{i}:"
        )
    L.append(f" j {cont1:#x}\n nop")
    L.append(f"""
entry:
 jal refresh
 nop
 jal {M1:#x}
 nop
 j 0x80034018
 nop
refresh:
 lui t0,0x8001
 lui t3,0x8001""")
    for j, (k, _t) in enumerate(x for x in M1_ITEMS if x[0] in _STATE_BITS):
        v, mask = _STATE_BITS[k]
        L.append(f""" lw t1,{wb(var[v])}(t0)
 nop
 andi t1,t1,{mask}
 li t2,{off_cc[0]}
 li t4,{off_cc[1]}
 beq t1,zero,rf{j}
 nop
 li t2,{on_cc[0]}
 li t4,{on_cc[1]}
rf{j}:
 sh t2,{wb(state_at[k])}(t3)
 sh t4,{wb(state_at[k]) + 2}(t3)""")
    L.append(" jr ra\n nop")
    for k, (v, mask) in _STATE_BITS.items():
        L.append(f"""act_{k}:
 lui t0,0x8001
 lw t1,{wb(var[v])}(t0)
 nop
 xori t1,t1,{mask}
 sw t1,{wb(var[v])}(t0)
 j refresh
 nop""")
    L.append(f"""act_warp:
 addiu sp,sp,-8
 sw ra,0(sp)
 jal {M2:#x}
 nop
 lw ra,0(sp)
 nop
 addiu sp,sp,8
 jr ra
 nop
act_item:
 addiu sp,sp,-8
 sw ra,0(sp)
 lui t0,0x8001
 sw zero,{wb(IDX)}(t0)
 jal {lab3["refresh"]:#x}
 nop
 jal {M3:#x}
 nop
 lw ra,0(sp)
 nop
 addiu sp,sp,8
 jr ra
 nop
act_gold:
 lui t0,{MONEY_ADDR >> 16:#x}
 lw v1,{MONEY_ADDR & 0xFFFF:#x}(t0)
 nop
 addiu v1,v1,{MONEY_ADD}
 lui t1,{MONEY_CAP >> 16:#x}
 ori t1,t1,{MONEY_CAP & 0xFFFF:#x}
 sltu t2,t1,v1
 beq t2,zero,gok
 nop
 move v1,t1
gok:
 jr ra
 sw v1,{MONEY_ADDR & 0xFFFF:#x}(t0)
act_exp:
 lui t0,{PARTY >> 16:#x}
 ori t0,t0,{PARTY & 0xFFFF:#x}
 li v1,{PARTY_SLOTS}
 lui t6,{EXP_TABLE >> 16:#x}
 ori t6,t6,{EXP_TABLE & 0xFFFF:#x}
xl:
 lh t1,0(t0)
 nop
 bgez t1,xn
 nop
 lhu t2,0xC(t0)
 nop
 addiu t2,t2,-1
 lw t1,0x20(t0)
xi:
 sltiu t3,t2,{EXP_TABLE_N}
 beq t3,zero,xn
 sll t5,t2,1
 addu t4,t6,t5
 lhu t4,0(t4)
 nop
 sltu t3,t1,t4
 bne t3,zero,xf
 nop
 beq zero,zero,xi
 addiu t2,t2,1
xf:
 sw t4,0x20(t0)
xn:
 addiu v1,v1,-1
 bne v1,zero,xl
 addiu t0,t0,0x48
 jr ra
 nop
""")
    words1, lab1 = E.asm("\n".join(L), M1_ASM)
    E.verify(words1, M1_ASM)
    asm1 = _w(*words1)
    assert len(asm1) <= M1_STR - M1_ASM, f"디버그 창 분배기·동작이 자리를 넘었다 {len(asm1)}B"
    # ── 워프 목록 창(장 시작 맵) — 줄 i 를 고르면 `14 02 FF i` 스크립트를 꽂는다(원판 이벤트 VM, 11-18 워프와 같은 길)
    L2 = ["disp:\n lh v0,0x16(fp)\n nop\n jal act_ch\n nop\n j " + f"{cont2:#x}\n nop"]
    ch_asm = ["act_ch:\n lui t0,0x8001"]
    for i in range(len(CHAPTER_ROWS)):
        ch_asm.append(f" addiu t3,zero,{i}\n beq v0,t3,rw{i}\n nop")
    ch_asm.append(" jr ra\n nop")
    for i, (_t, mp, cv) in enumerate(CHAPTER_ROWS):
        scr = (
            bytes([0x14, 0x02, 0xFF, 0x00])
            if mp is None
            else bytes([0x14, 0x88, 0x06])
            + mp.encode()
            + (bytes([0x02, 0, 0, 0x0E, 0x12]) if mp == "FR5005" else bytes(5))
        )
        scr = scr.ljust(16, b"\0")
        ch_asm.append(f"rw{i}:")
        for j in range(4):
            w = struct.unpack_from("<I", scr, 4 * j)[0]
            if w:
                ch_asm.append(
                    f" lui t1,{w >> 16:#x}\n ori t1,t1,{w & 0xFFFF:#x}\n sw t1,{wb(BUF) + 4 * j}(t0)"
                )
            else:
                ch_asm.append(f" sw zero,{wb(BUF) + 4 * j}(t0)")
        if mp is not None:
            ch_asm.append(f" lui t4,0x801d\n addiu t5,zero,{cv}\n sh t5,0x6468(t4)")
        ids = CHAPTER_PARTY[i]
        if ids is not None:
            packed = sum(
                (n + 1) << (8 * k) for k, n in enumerate(ids)
            )  # −1(빈 슬롯) → 0 바이트 → 명단 0xFFFF
            ch_asm.append(
                f" lui t1,{packed >> 16:#x}\n ori t1,t1,{packed & 0xFFFF:#x}\n sw t1,{wb(PARTY_PACK)}(t0)"
            )
        else:
            ch_asm.append(f" sw zero,{wb(PARTY_PACK)}(t0)")
        # PS: 1 = 장 끝 연출(V0) 보기를 기다림 · 2 = 연출 중 · 4 = 대기 — **다음 필드 메뉴를 여는 순간** 메뉴 함수 안에서 명단을 바꾼다(디버그 파티 창과 같은 자리).
        # ⚠ 맵 옮기기 전(이 줄)이나 필드 한복판(카메라 틱)에서 바꾸면 안 된다 — 옮기기 전에 바꾸면 도착 장면이 수천 프레임 안 시작하고, 필드 한복판에서 바꾸면 메뉴 첫 호출이 얼어붙은 듯 멎는다(실측 11-29).
        ps = 1 if mp in V0 else (4 if ids is not None else 0)
        ch_asm.append(
            f" addiu t1,zero,{ps}\n sw t1,{wb(PARTY_PS)}(t0)\n sw zero,{wb(PARTY_CNT)}(t0)"
        )
        ch_asm.append(" j act_tail\n nop")
    ch_asm.append(f"""act_tail:
 addiu t1,t0,{wb(BUF)}
 lui t2,0x800e
 sw t1,{PTR - 0x800E0000}(t2)
 addiu t1,zero,-2
 sh t1,{DEPTH - 0x800E0000}(t2)
 jr ra
 nop
""")
    L2.append("\n".join(ch_asm))
    words2, _lab2 = E.asm("\n".join(L2), M2_ASM)
    E.verify(words2, M2_ASM)
    asm2 = _w(*words2)
    assert len(asm2) <= M2_STR - M2_ASM, f"워프 창 분배기가 자리를 넘었다 {len(asm2)}B"
    # ── 아이템 목록 설명창(마스터 12-07) — 커서 줄이 바뀐 프레임에 원판 도구 「보기」 그리기(0x80021A64)를 불러 아래 창에 이름·설명을 띄운다. 창 번호+1 = 0x8438 · 마지막 줄+1 = 0x843A · 아이템 번호 = 0x843C
    # 책(사피·검사교본, 번호 108~119) 본문 = 원판 책 읽기(0x8002390C)가 쓰는 본문 그리기 0x80022C90(창, 본문, 표) — 본문 기준·표 주소는 **구운 실행파일의 명령에서** 읽는다(읽을거리 풀을 옮기면 달라진다)
    def _la(a):
        w1, w2 = struct.unpack_from("<2I", exe, E._off(a))
        assert w1 >> 26 == 0x0F and w2 >> 26 == 0x09, f"책 본문 주소 명령이 다르다 {a:#x}"
        return ((w1 & 0xFFFF) << 16) + ((w2 & 0xFFFF) ^ 0x8000) - 0x8000

    _bk_txt, _bk_tab = _la(0x80023C28), _la(0x80023C40)
    DESC_SRC = f"""
 lui t0,0x8001
 lw t1,{wb(IDX)}(t0)
 lh t2,0x16(fp)
 lui t3,0x8000
 ori t3,t3,0x8438
 addu t1,t1,t2
 lh t4,2(t3)
 addiu t5,t1,1
 beq t4,t5,dout
 nop
 sh t5,2(t3)
 sll t1,t1,1
 lui t6,{M3_VALID >> 16:#x}
 ori t6,t6,{M3_VALID & 0xFFFF:#x}
 addu t6,t6,t1
 lhu t6,0(t6)
 lh t4,0(t3)
 addiu t6,t6,1
 sh t6,4(t3)
 addiu sp,sp,-16
 bne t4,zero,dhave
 nop
 addiu a0,zero,4
 addiu a1,zero,0x9e
 addiu a2,zero,0x18
 jal 0x800174a0
 addiu a3,zero,4
 lui t3,0x8000
 ori t3,t3,0x8438
 addiu t4,v0,1
 sh t4,0(t3)
dhave:
 addiu t4,t4,-1
 sll t5,t4,1
 addu t5,t5,t4
 sll t7,t5,2
 subu t7,t7,t4
 sll t7,t7,1
 lui a0,0x801d
 addiu a0,a0,0x6498
 addu a0,a0,t7
 jal 0x80016a48
 sw a0,0(sp)
 lw a1,0(sp)
 lui t3,0x8000
 ori t3,t3,0x8438
 sh zero,0x12(a1)
 sh zero,0x14(a1)
 ori t5,zero,1
 sb t5,6(t3)
 lhu a0,4(t3)
 jal 0x80021a64
 nop
 lui t3,0x8000
 ori t3,t3,0x8438
 lhu t6,4(t3)
 nop
 addiu t7,t6,-108
 sltiu t8,t7,12
 beq t8,zero,dnb
 nop
 lui a1,{_bk_txt >> 16:#x}
 ori a1,a1,{_bk_txt & 0xFFFF:#x}
 addiu t8,t6,-116
 sltiu t8,t8,3
 bne t8,zero,dbk
 nop
 sll t7,t7,1
 lui t8,0x8001
 addiu t8,t8,0x218
 addu t8,t8,t7
 lhu t8,0(t8)
 nop
 sll t8,t8,1
 addu a1,a1,t8
dbk:
 lw a0,0(sp)
 lui a2,{_bk_tab >> 16:#x}
 jal 0x80022c90
 ori a2,a2,{_bk_tab & 0xFFFF:#x}
dnb:
 lui t3,0x8000
 ori t3,t3,0x8438
 sb zero,6(t3)
 lui t0,0x801d
 sw zero,-0x2dbc(t0)
 sw zero,-0x2dc0(t0)
 addiu sp,sp,16
dout:
 j {M3 + (0x80033D6C - SYS_FN):#x}
 nop
dclose:
 lui t3,0x8000
 ori t3,t3,0x8438
 lh t4,0(t3)
 sh zero,2(t3)
 beq t4,zero,dc1
 sh zero,0(t3)
 addiu sp,sp,-8
 sw ra,0(sp)
 jal 0x800181dc
 addiu a0,t4,-1
 lw ra,0(sp)
 nop
 addiu sp,sp,8
dc1:
 addiu a0,zero,4
 j 0x80015798
 addiu a1,zero,1
dwait:
 lui t0,0x8000
 ori t0,t0,0x8438
 lbu t1,6(t0)
 nop
 bne t1,zero,dcut
 nop
 j 0x800184d0
 nop
dcut:
 move sp,fp
 lw ra,0xa8(sp)
 lw s0,0xa0(sp)
 lw fp,0xa4(sp)
 nop
 jr ra
 addiu sp,sp,0xb0
dwait2:
 lui t0,0x8000
 ori t0,t0,0x8438
 lbu t1,6(t0)
 nop
 bne t1,zero,dcut2
 nop
 j 0x800184d0
 nop
dcut2:
 move sp,fp
 lw ra,0x2c(sp)
 lw fp,0x28(sp)
 nop
 jr ra
 addiu sp,sp,0x30
dfr:
 lui t0,0x8000
 ori t0,t0,0x8438
 lbu t1,6(t0)
 nop
 bne t1,zero,dfr1
 nop
 j 0x80085c24
 nop
dfr1:
 jr ra
 nop
"""
    _desc_words, _desc_lab = E.asm(DESC_SRC, DESC_STUB)
    E.verify(_desc_words, DESC_STUB)
    # 원판 설명 그리기(0x80021A64) 안의 「쪽 넘김 기다리기」 호출(0x80022A74) → 우리 판별(목록 설명창이 부른 중이면 거기서 함수를 끝낸다 = 쪽 넘김 앞에서 자름, 책은 첫 장만)
    E._expect(exe, 0x80022A74, (0x0C000000 | ((0x800184D0 >> 2) & 0x3FFFFFF),), "설명 쪽 넘김 기다리기 호출")
    struct.pack_into("<I", exe, E._off(0x80022A74), 0x0C000000 | ((_desc_lab["dwait"] >> 2) & 0x3FFFFFF))
    E._expect(exe, 0x80022D98, (0x0C000000 | ((0x800184D0 >> 2) & 0x3FFFFFF),), "책 본문 쪽 넘김 기다리기 호출")
    struct.pack_into("<I", exe, E._off(0x80022D98), 0x0C000000 | ((_desc_lab["dwait2"] >> 2) & 0x3FFFFFF))
    for _a in (0x80022D7C, 0x80023120):  # 본문 그리기의 타자 지연(프레임 기다리기) — 목록이 부르는 중이면 건너뛰어 한 번에 그린다
        E._expect(exe, _a, (0x0C000000 | ((0x80085C24 >> 2) & 0x3FFFFFF),), "책 본문 타자 지연 호출")
        struct.pack_into("<I", exe, E._off(_a), 0x0C000000 | ((_desc_lab["dfr"] >> 2) & 0x3FFFFFF))
    # ── 복사본 둘
    clone1 = _clone(exe, M1, n1, M1_XYWH, M1_STR, M1_ASM)
    clone2 = _clone(exe, M2, n2, M2_XYWH, M2_STR, M2_ASM)
    clone3 = _clone(
        exe,
        M3,
        M3_ROWS,
        M3_XYWH,
        M3_STR,
        M3_ASM,
        lr=(lab3["adjl"], lab3["adjr"]),
        scroll=(lab3["scru"], lab3["scrd"]),
        frame=DESC_STUB,
        cancel=_desc_lab["dclose"],
    )

    # ── 시스템 창(원판 함수) 5줄 + 진입
    def exe_put(a, words):
        for k, w in enumerate(words):
            struct.pack_into("<I", exe, E._off(a) + 4 * k, w)

    E._expect(exe, 0x80033CD8, (0x24070004,), "시스템 창 높이")
    exe_put(0x80033CD8, E.asm("addiu a3,zero,5", 0)[0])
    E._expect(exe, 0x80033F18, (0x24020003,), "시스템 창 마지막 줄 점프")
    exe_put(0x80033F18, E.asm("addiu v0,zero,4", 0)[0])
    E._expect(exe, 0x80033F48, (0x24020003,), "시스템 창 커서 한계")
    exe_put(0x80033F48, E.asm("addiu v0,zero,4", 0)[0])
    E._expect(exe, 0x80033F3C, (0x28430004,), "시스템 창 커서 한계 비교")
    exe_put(0x80033F3C, E.asm("slti v1,v0,5", 0)[0])
    E._expect(exe, 0x80033FC4, (0x0800D004,), "시스템 창 기본 분기(j 0x80034010)")
    exe_put(0x80033FC4, [0x08000000 | ((lab1["entry"] >> 2) & 0x3FFFFFF)])
    # 5번째 줄 라벨 — 우리 번역은 문자열을 **붙여 놓는다**(칸 고정 아님) — 목록 시작부터 종결(≥0x8000)을 세어 다섯째 줄 시작을 찾는다
    q = E._off(0x800B096C)
    for _ in range(4):
        while struct.unpack_from("<H", exe, q)[0] < 0x8000:
            q += 2
        q += 2
    lo, old = q, []
    while struct.unpack_from("<H", exe, q)[0] < 0x8000:
        old.append(struct.unpack_from("<H", exe, q)[0])
        q += 2
    # 🔴 5번째 줄 이름은 원문 자리(5코드)에 안 들어가면(「디버그 모드」 6코드) 문자열 풀이 순차라 뒤가 밀린다 — 그래서 **풀 이사**:
    #    시스템 창 함수가 문자열 풀 기준 포인터를 `*0x801E4BA0` 에서 읽는 두 자리(0x80033D90·0x80033E44, 디버그 창 복사본이 이미 같은 자리를 바꿔 쓴다)를
    #    낮은 RAM 의 새 풀(SYSPOOL: 1~4번째 줄 그대로 + 새 5번째 줄)로 돌린다. 원래 풀의 5번째 칸은 5코드 붙임 이름으로 채워 둔다(안 읽힘).
    new = enc(SYS_LABEL)
    fill = enc(SYS_LABEL_SHORT)
    assert len(fill) <= len(old), f"5번째 칸 채움 이름이 원문 자리({len(old)}코드)보다 길다"
    for k, c in enumerate(fill + [enc(" ")[0]] * (len(old) - len(fill))):
        struct.pack_into("<H", exe, lo + 2 * k, c)
    pool0 = E._off(0x800B096C)
    term = struct.unpack_from("<H", exe, q)[0]  # 5번째 줄 끝 종결 코드
    sys_pool = (
        bytes(exe[pool0:lo]) + b"".join(struct.pack("<H", c) for c in new) + struct.pack("<H", term)
    )
    sys_pool = sys_pool.ljust((len(sys_pool) + 3) // 4 * 4, b"\0")
    ptr = E.asm(f"lui v0,{SYSPOOL >> 16:#x}\nori v0,v0,{SYSPOOL & 0xFFFF:#x}", 0)[0]
    for a_ in (0x80033D90, 0x80033E44):
        assert (
            struct.unpack_from("<I", exe, E._off(a_))[0],
            struct.unpack_from("<I", exe, E._off(a_ + 4))[0],
        ) == (0x3C02801E, 0x8C424BA0), "문자열 목록 읽기 자리가 다르다(시스템 창)"
        for k, w in enumerate(ptr):
            struct.pack_into("<I", exe, E._off(a_) + 4 * k, w)
    # ── 실을 것
    seg2 = clone1.ljust(M1_ASM - M1, b"\0") + asm1.ljust(M1_STR - M1_ASM, b"\0") + str1
    assert len(seg2) <= SYSPOOL - M1, f"디버그 창 문자열이 시스템 풀 자리를 넘었다 ({len(seg2)}B)"
    seg2 = seg2.ljust(SYSPOOL - M1, b"\0") + sys_pool
    assert len(seg2) <= 0x1000, f"M1 구역(0xA000~0xAFFF)을 넘었다 ({len(seg2)}B)"
    seg3 = clone2.ljust(M2_ASM - M2, b"\0") + asm2.ljust(M2_STR - M2_ASM, b"\0") + str2
    seg4 = clone3.ljust(M3_ASM - M3, b"\0") + asm3.ljust(M3_STR - M3_ASM, b"\0") + str3
    seg5 = asm4
    tick_src = f"""
tick:
 lui t0,0x8001
 lw t1,{wb(PARTY_PS)}(t0)
 nop
 beq t1,zero,tout
 nop
 lui t2,0x801d
 lbu t3,0x65fc(t2)
 lbu t4,0x65fd(t2)
 nop
 move t5,zero
 li t6,0x56
 bne t3,t6,tv
 nop
 li t6,0x30
 bne t4,t6,tv
 nop
 li t5,1
tv:
 li t6,1
 bne t1,t6,tst2
 nop
 beq t5,zero,tout
 nop
 li t6,2
 sw t6,{wb(PARTY_PS)}(t0)
 sw zero,{wb(PARTY_CNT)}(t0)
 jr ra
 nop
tst2:
 li t6,2
 bne t1,t6,tout
 nop
 bne t5,zero,tout
 nop
 li t6,4
 sw t6,{wb(PARTY_PS)}(t0)
tout:
 jr ra
 nop
"""
    apply_src = f"""
do_apply:
 lui t0,0x8001
 sw zero,{wb(PARTY_PS)}(t0)
 lw t5,{wb(PARTY_PACK)}(t0)
 nop
 beq t5,zero,dout
 nop
 addiu sp,sp,-24
 sw ra,16(sp)
 lui t8,{ROSTER >> 16:#x}
 ori t8,t8,{ROSTER & 0xFFFF:#x}
 lui t4,0
 ori t4,t4,0xFFFF
 move t9,zero
tl:
 andi t2,t5,0xFF
 srl t5,t5,8
 bne t2,zero,tv2
 nop
 move t2,t4
 beq zero,zero,ts2
 nop
tv2:
 addiu t2,t2,-1
ts2:
 sh t2,0(t8)
 addiu t9,t9,1
 slti t3,t9,4
 bne t3,zero,tl
 addiu t8,t8,2
 jal {lab4["apply_party"]:#x}
 nop
 lw ra,16(sp)
 nop
 addiu sp,sp,24
dout:
 jr ra
 nop
"""
    menu_src = f"""
mhook:
 addiu sp,sp,-32
 sw ra,16(sp)
 lui t0,0x8001
 lw t1,{wb(PARTY_PS)}(t0)
 li t2,4
 bne t1,t2,mh1
 nop
 jal {M5_APPLY:#x}
 nop
mh1:
 jal {MENU_FN:#x}
 nop
 lw ra,16(sp)
 nop
 addiu sp,sp,32
 jr ra
 nop
"""
    words5, _l5 = E.asm(tick_src, M5)
    E.verify(words5, M5)
    words6, _l6 = E.asm(apply_src, M5_APPLY)
    E.verify(words6, M5_APPLY)
    words7, _l7 = E.asm(menu_src, M5_MENU)
    E.verify(words7, M5_MENU)
    seg6 = _w(*words5)
    assert len(seg6) <= 0x100, f"파티 틱이 자리를 넘었다 {len(seg6)}B"
    seg6 = seg6.ljust(0x100, b"\0") + _w(*words6)
    assert len(seg6) <= 0x240, f"파티 반영이 자리를 넘었다 {len(seg6)}B"
    seg6 = seg6.ljust(0x240, b"\0") + _w(*words7)
    assert len(seg6) <= 0x380, f"파티 틱·반영·메뉴 훅이 자리를 넘었다 {len(seg6)}B"
    words8, _l8 = E.asm(H_SRC, H_STUB)
    E.verify(words8, H_STUB)
    words9, _l9 = E.asm(SNAP_SRC, SNAP_STUB)
    E.verify(words9, SNAP_STUB)
    words11, _l11 = E.asm(SAFE_SRC, SAFE_STUB)
    E.verify(words11, SAFE_STUB)
    wordsv, _lv = E.asm(CHK_SRC, CHK_STUB)
    E.verify(wordsv, CHK_STUB)
    seg7 = _w(*words8)
    assert len(seg7) <= CHK_STUB - H_STUB, f"지형 높이 대리인이 단차 대리인 자리를 넘었다 {len(seg7)}B"
    seg7 = seg7.ljust(CHK_STUB - H_STUB, b"\0") + _w(*wordsv)
    assert len(seg7) <= DESC_STUB - H_STUB
    seg7 = seg7.ljust(DESC_STUB - H_STUB, b"\0") + _w(*_desc_words)
    assert len(seg7) <= M4_ASM - H_STUB, f"M2 뒤 빈 자리를 넘었다 {len(seg7)}B"
    seg8 = _w(*words11)
    assert len(seg8) <= SNAP_STUB - SAFE_STUB
    seg8 = seg8.ljust(SNAP_STUB - SAFE_STUB, b"\0") + _w(*words9)
    # 도구 설명 창 이름·라벨 색 경계 스텁 — 얼굴 대리인 바로 뒤. 🔴 영구 패치지만 자리가 낮은 RAM 의 이 디버그 구간뿐이다(원판 EXE 에서 「호출자 없음」으로 정적 확인만 한 SDK 함수 자리 둘은
    #   먹통이었고, R2 꼬리는 문자열 자리였다 — 11-30). 디버그 구간을 끄는 시험(`ED_NO_DEBUG_MENU`)에선 훅도 안 건다.
    item_stub = (SNAP_STUB + len(seg8) - (SNAP_STUB - SAFE_STUB) + 15) & ~15  # 옛 얼굴 대리인(FACE_SRC)을 걷어 낸 자리(12-01) — 스냅 대리인 바로 뒤
    words12 = T.itemname_words(item_stub, space)
    seg8 = seg8.ljust(item_stub - SAFE_STUB, b"\0") + _w(*words12) + b"\0" * T.ITEMNAME_BUFLEN  # 뒤 = 스텁 자기 이름 버퍼
    assert item_stub + len(words12) * 4 + T.ITEMNAME_BUFLEN <= KSTUB
    E._expect(
        exe,
        T.ITEMNAME_SITE,
        (0x0C000000 | ((T.DRAW_FN >> 2) & 0x3FFFFFF), 0),
        "도구 설명 이름 그리기 호출",
    )
    struct.pack_into("<I", exe, E._off(T.ITEMNAME_SITE), (3 << 26) | ((item_stub >> 2) & 0x3FFFFFF))
    assert len(seg3) <= H_STUB - M2, f"워프 창이 높이 대리인 자리를 넘었다 {len(seg3)}B"
    assert len(seg7) <= M4_ASM - H_STUB, f"높이 대리인이 자리를 넘었다 {len(seg7)}B"
    global WARP_BLOB
    pay = _PAYLOAD
    s2 = PAYLOAD_SRC + len(pay)
    s3 = s2 + len(seg2)
    s4 = s3 + len(seg3)
    s5 = s4 + len(seg4)
    s6 = s5 + len(seg5)
    s7 = s6 + len(seg6)
    s8 = s7 + len(seg7)
    _sp, _ = E.asm(SPEED_SRC, KSTUB)
    E.verify(_sp, KSTUB)
    _ky, _ = E.asm(KEY_SRC, KEY_STUB)
    E.verify(_ky, KEY_STUB)
    assert len(_sp) * 4 <= KEY_STUB - KSTUB
    assert len(_ky) * 4 <= KEYFLAG - KEY_STUB  # 표지 칸을 스텁이 덮지 않게
    segK = _w(*_sp).ljust(KEY_STUB - KSTUB, b"\0") + _w(*_ky)
    _fa, _ = E.asm(FALL_SRC, FALL_STUB)
    E.verify(_fa, FALL_STUB)
    assert FALL_STUB + len(_fa) * 4 <= 0x80010000
    segK = segK.ljust(FALL_STUB - KSTUB, b"\0") + _w(*_fa)
    _fr, _ = E.asm(FRONT_SRC, FRONT_STUB)
    E.verify(_fr, FRONT_STUB)
    assert len(segK) <= FRONT_STUB - KSTUB and FRONT_STUB + len(_fr) * 4 <= 0x80010000
    segK = segK.ljust(FRONT_STUB - KSTUB, b"\0") + _w(*_fr)
    _pd, _ = E.asm(PAD_SRC, PAD_STUB)
    E.verify(_pd, PAD_STUB)
    _tp, _ = E.asm(TOP_SRC, TOP_STUB)
    E.verify(_tp, TOP_STUB)
    segP = _w(*_pd)
    assert len(segP) <= TOP_STUB - PAD_STUB
    segP = segP.ljust(TOP_STUB - PAD_STUB, b"\0") + _w(*_tp)
    _rw, _ = E.asm(ROW_SRC, ROW_STUB)
    E.verify(_rw, ROW_STUB)
    _np, _ = E.asm(NPC_SRC, NPC_STUB)
    E.verify(_np, NPC_STUB)
    _hd, _ = E.asm(HEAD_SRC, HEAD_STUB)
    E.verify(_hd, HEAD_STUB)
    assert TOP_STUB + len(_tp) * 4 <= HEAD_STUB and HEAD_STUB + len(_hd) * 4 <= ROW_STUB and ROW_STUB + len(_rw) * 4 <= NPC_STUB
    segP = segP.ljust(HEAD_STUB - PAD_STUB, b"\0") + _w(*_hd)
    assert HEAD_STUB + len(_hd) * 4 <= ROW_STUB
    segP = segP.ljust(ROW_STUB - PAD_STUB, b"\0") + _w(*_rw)
    segP = segP.ljust(NPC_STUB - PAD_STUB, b"\0") + _w(*_np)
    assert PAD_STUB + len(segP) <= KSTUB
    sP = s8 + len(seg8)
    sK = sP + len(segP)
    WARP_BLOB = _blob(
        [
            (PAYLOAD_SRC, WARP, pay),
            (s2, M1, seg2),
            (s3, M2, seg3),
            (s4, M3, seg4),
            (s5, M4_ASM, seg5),
            (s6, M5, seg6),
            (s7, H_STUB, seg7),
            (s8, SAFE_STUB, seg8),
            (sP, PAD_STUB, segP),
            (sK, KSTUB, segK),
        ]
    )
    return f"디버그 메뉴 {len(seg2) + len(seg3) + len(seg4) + len(seg5)}B(낮은 RAM {M1:#x}·{M2:#x}) · 줄 {n1} · 워프 {n2}"
