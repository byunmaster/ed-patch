"""QA 디버그 메뉴의 이름 목록(워프·아이템, 11-28 마스터 「워프/아이템도 가능하면 추가」) — 코드·자료 생성만(얹는 자리는 `qa_patch`).

디버그 창(`qa_debug` 훅)이 열려 있는 채로 **모드**(ctl+20: 1 워프 · 2 아이템)만 바꿔 같은 창에 이름 7줄을 보인다.
  · `LISTFILL(ctl)` — 보이는 7줄(ctl+16 = 맨 윗줄 번호)의 이름을 **게임 자신의 이름 표에서 런타임에** 읽어 줄 글 칸에 채운다. 반환 = 커서 줄(cur − top).
      워프 = 지명 표(`PLACE_TAB`, u16 오프셋 100개 — 필드 HUD 지명과 같은 표) · 아이템 = 이름 표(`NAMETAB`) · 이름 끝(최상위 비트 코드)까지 복사.
  · `LISTIN(ctl, 새로 눌린 버튼)` — 위/아래 한 줄 · 왼쪽/오른쪽 한 쪽(7줄) · ○ 고르기 · ✕ 메인 메뉴로. 반환 v0 = 0 이면 훅이 그대로 두고, 아니면 그 값을 효과음으로 창을 닫는다(워프를 고른 경우).
  · 워프 = 번호(ctl+12) → 자료 5B(맵 번호+방향 코드 u16 · 입구 인자 3)를 가리키는 주소를 ctl+24 에 넣고 예약(ctl+36) — 실제 이동은 `qa_patch._warp_fn`.
  · 아이템 = 번호 → `ITEMIDS`(이름 있는 번호 목록) → 가방에 하나 더한다(이미 있으면 개수 +1, 상한 99, 없으면 끝에 덧붙임, 32칸).
지명 → 맵 자료는 `qa_warp_places.json`(측정: 맵 372개를 하나씩 이동시켜 지명 번호 바이트 `0x801EFEA6` 를 읽었다 — 번호마다 들어갈 맵과 조작되는 입구).
"""

import json
import os
import struct

import qa_debug as Q

HERE = os.path.dirname(os.path.abspath(__file__))
PLACE_SITE_LUI, PLACE_SITE = (
    0x8003CF44,
    0x8003CF50,
)  # 지명 표 기준 주소를 싣는 `lui v1,0x8008` · `addiu v1,v1,기준` — 원판은 0x80086F40, 한글판은 표를 옮겨 값이 다르다(그래서 빌드 결과에서 읽는다)
PLACE_DROP = 10  # 목록에서 뺀 지명(도착 때 맵 입장 독백이 떠서 — 11-29)
PLACE_DROP2 = 97  # 목록에서 뺀 둘째 지명(배 위 — 도착 때마다 갑판 대사 이벤트가 떠서, 마스터 11-30)
# 목록에서 뺀 일반 필드 지명(길·가도·산길·숲·다리 — 마스터 12-01 「랜드마크만 남기고 일반 필드는 빼」). 줄 → 지명 번호는 번호 바이트표(`PKEY`)로 읽는다
PLACE_FIELDS = frozenset(
    (51, 55, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70) + tuple(range(72, 92))
)
PLACE_DROP3 = 57  # 목록에서 뺀 셋째 지명(정기선 — 마스터 12-02 「정기선은 빼자」)
PLACE_DROP4 = {
    53,
    56,
    92,
    94,
    95,
    98,
    96,
}  # 마스터 12-03 「해저 동굴·용암 지대·명부의 영굴·정적의 미궁·노토스 미궁·성스러운 미궁은 빼도 될 것 같네」 · 「시공간 미궁도 뺄까? 랜드마크는 아니어서」
PLACE_HIDDEN = PLACE_FIELDS | {PLACE_DROP, PLACE_DROP2, PLACE_DROP3} | PLACE_DROP4
PLACE_SKIP = 71  # 이름이 빈 번호(한 글자 — 측정에서도 어떤 맵도 안 들어옴)
NAMETAB = 0x8007EFF0
MAPTAB = 0x80087808
ITEM_MAX = 220
DIRS = (0, 1, 2, 3, 8, 0x88)  # 이동 연산 방향 바이트 — 자료에는 이 표의 번호(3비트)만 둔다
ROWS_SHOWN = 7  # 옛 값(디버그 창 줄 수는 `lst_source(nrows)` 가 정한다)
NAMES_LUI, NAMES_ADD = (
    0x8002719C,
    0x800271A4,
)  # 인물 이름 표 기준 주소를 싣는 `lui v1,0x8008` · `addiu v1,v1,기준`(유닛 이름 그리는 함수) — 표 = u16 오프셋(번호순 인물)
PARTY = 0x801F00AC  # 파티 순서 4B(인물 번호, 0x80 = 빈 자리). 첫 칸은 어빈(주인공) — 손대지 않는다
NPARTY = 11  # 고를 수 있는 동료 = 번호 1~11(마일·뮤즈·마티·루키어스·엘레노아·알첸·더글라스·라엘·콘로드·루티스·가웨인)
FORM = 0x8007BA54  # 인물 표(0x28B 레코드) 번호 0 의 대열 칸 바이트(+0x24) — 칸 0~3 이 전투 대열 변경 창의 네 자리
MARK_ON = 0x18  # 파티에 든 사람 줄 앞에 붙는 ○ (원판 코드)


def _load_places():
    with open(os.path.join(HERE, "qa_warp_places.json")) as f:
        return json.load(f)


def warp_entries(exe_off_of):
    """[(맵 번호, 방향 번호, 입구 인자 3B)] — 지명 번호 순(`PLACE_SKIP` 번 건너뜀). `exe_off_of(주소)` = 실행파일 오프셋 변환(맵 표를 읽는다)."""
    places = _load_places()
    return places


def place_tab(exe, off_of):
    """지명 표(u16 오프셋 × 100 — 필드 HUD 가 `0x801EFEA6` 번째 항목을 읽는다)의 기준 주소 — 이 빌드의 아이템 이름 함수가 쓰는 값을 그대로 읽는다."""
    lui = struct.unpack_from("<I", exe, off_of(PLACE_SITE_LUI))[0]
    add = struct.unpack_from("<I", exe, off_of(PLACE_SITE))[0]
    assert lui >> 16 == 0x3C03 and add >> 16 == 0x2463, "지명 표 기준 주소 자리가 예상과 다르다"
    imm = add & 0xFFFF
    return ((lui & 0xFFFF) << 16) + (imm - 0x10000 if imm >= 0x8000 else imm)


def name_tab(exe, off_of):
    """인물 이름 표(u16 오프셋 — 번호순) 기준 주소 — 이 빌드의 유닛 이름 함수가 쓰는 값을 그대로 읽는다."""
    lui = struct.unpack_from("<I", exe, off_of(NAMES_LUI))[0]
    add = struct.unpack_from("<I", exe, off_of(NAMES_ADD))[0]
    assert lui >> 16 == 0x3C03 and add >> 16 == 0x2463, (
        "인물 이름 표 기준 주소 자리가 예상과 다르다"
    )
    imm = add & 0xFFFF
    return ((lui & 0xFFFF) << 16) + (imm - 0x10000 if imm >= 0x8000 else imm)


def item_ids(exe, off_of):
    """이름 있는 아이템 번호 목록(이름 표 오프셋 차 > 2) — 빌드 결과 실행파일 기준."""
    o = off_of(NAMETAB)
    offs = [struct.unpack_from("<H", exe, o + 2 * i)[0] for i in range(ITEM_MAX + 1)]
    return [i for i in range(1, ITEM_MAX) if offs[i + 1] - offs[i] > 2]


def item_skips(ids):
    """목록 줄 번호 → 아이템 번호를 계산하는 데 쓰는 「이름 없는 번호」 표 — 1 부터 위로 빠진 번호를 오름차순으로 적고 0 으로 끝낸다(`NTH` 가 줄 번호 + 1 에서 시작해 빠진 번호를 만날 때마다 하나씩 건너뛴다)."""
    have = set(ids)
    miss = bytes(i for i in range(1, max(ids) + 1) if i not in have) + b"\0"
    # 검산 — 같은 규칙으로 줄 → 번호를 다시 만들어 본 값이 목록과 같아야 한다
    for row, want in enumerate(ids):
        v = row + 1
        for m in miss:
            if m == 0 or v < m:
                break
            v += 1
        assert v == want, (row, v, want)
    return miss


def spot_table():
    """도착 뒤 서는 자리 표 — 줄 순서(`warp_keys` 와 같다)마다 3바이트(리틀엔디언 24비트) = x(9비트) | y << 9(8비트) | z << 17(5비트) | 방향 << 22(2비트: 0 위 · 1 오른쪽 · 2 아래 · 3 왼쪽). 자리가 없는 곳(`qa_spots.json` 에 없음)은 0(z=0 은 쓰지 않는 값 — 그대로 둔다). 항목은 [x,y,z] 또는 [x,y,z,방향](없으면 아래)."""
    try:
        with open(os.path.join(HERE, "qa_spots.json")) as f:
            spots = json.load(f)
    except FileNotFoundError:
        spots = {}
    out = bytearray()
    for p in sorted(int(k) for k in _load_places()):
        if p in PLACE_HIDDEN:
            continue
        if str(p) in spots:
            x, y, z, *rest = spots[str(p)]
            d = rest[0] if rest else 2
            assert 0 <= x < 512 and 0 <= y < 256 and 0 < z < 32 and 0 <= d < 4, (p, x, y, z, d)
            out += struct.pack("<I", x | (y << 9) | (z << 17) | (d << 22))[:3]
        else:
            out += bytes(3)
    return bytes(out)


def spot_decode(table, row):
    """`spot_table` 의 한 줄을 서는 자리 함수와 같은 규칙으로 푼다 — (x, y, z) 또는 None. 단위 시험이 압축 전 값과 대조한다."""
    v = table[3 * row] | (table[3 * row + 1] << 8) | (table[3 * row + 2] << 16)
    if (v >> 17) & 0x1F == 0:
        return None
    return (v & 0x1FF, (v >> 9) & 0xFF, (v >> 17) & 0x1F, v >> 22)


def mask_entries():
    """필드 맵 「그림이 있는 칸」 표(12-02, 벽 통과 켠 채 흰 배경으로 못 나가게) — 항목 12B = 맵 키(u16: 첫 글자−A 를 9비트 위로 | 숫자 셋/ 100 자리 · 두 글자째 R 필수) + 32칸 줄 묶음 8개 × (시작 칸, 끝 칸) 5비트씩(묶음마다 10비트 비트열, 16칸 단위, 묶음 안에 그림이 없으면 31·0). 근거 측정 `qa_masks.json`(맵마다 걸어 나가며 흰 화면 비율, 정본 = 측정 도구가 낸 값)."""
    with open(os.path.join(HERE, "qa_masks.json")) as f:
        masks = json.load(f)
    out = []
    for name, bands in sorted(masks.items()):
        assert name[1] == "R" and len(bands) == 8, name
        key = ((ord(name[0]) - 65) << 9) | int(name[2:5])
        bits = 0
        for i, (st, en) in enumerate(bands):
            assert 0 <= st < 32 and 0 <= en < 32, (name, st, en)
            bits |= (st | (en << 5)) << (10 * i)
        out.append((key, struct.pack("<H", key) + bits.to_bytes(10, "little")))
    out.sort()
    return [e for _k, e in out]


def warp_keys():
    """줄 번호 → 지명 번호 바이트표(`warp_table` 줄 순서와 같다)."""
    return bytes(p for p in sorted(int(k) for k in _load_places()) if p not in PLACE_HIDDEN)


def warp_table(exe, off_of):
    """(바이트, 개수, 인자 가짓수) — u16 × N(맵 번호 9비트 · 방향 번호 3비트 · 입구 인자 번호 4비트) + 입구 인자 표(3B × 가짓수) + 방향표 6B. 맵 번호 = 맵 표(`MAPTAB`) 안 순번."""
    places = _load_places()
    o = off_of(MAPTAB)
    names = []
    i = 0
    while True:
        nm = bytes(exe[o + 8 * i : o + 8 * i + 7])
        if nm[:1] == b"Z":
            break
        names.append(nm.decode())
        i += 1
    args = sorted({a for _n, _d, a in places.values()})
    assert len(args) <= 16
    out = bytearray()
    n = 0
    for p in sorted(int(k) for k in places):
        assert p != PLACE_SKIP
        if p in PLACE_HIDDEN:
            continue
        name, d, a = places[str(p)]
        out += struct.pack("<H", names.index(name) | (DIRS.index(d) << 9) | (args.index(a) << 12))
        n += 1
    for a in args:
        out += bytes.fromhex(a)
    return bytes(out) + bytes(DIRS), n, len(args)


def lst_source(
    redraw,
    se,
    lgive,
    warptab,
    nwarp,
    miss,
    nitem,
    placetab,
    nametab,
    lparty,
    nrows=7,
    lcell=0,
    nth=0,
    pkey=0,
    descfn=0,
    descwrap=0,
    lpage=0,
):
    """목록 모드 코드 — (LISTIN, LISTFILL, LGIVE, LPARTY, LCELL, NTH) 소스 여섯. 함수마다 따로 어셈블해 빈 구역에 흩어 놓는다(서로는 절대 주소로 부른다)."""
    ROWS_SHOWN = nrows
    listoff = Q.TAB + 16 * nrows + ((nrows + 3) // 4) * 4
    text = f"""
LISTIN:
    addiu $sp, $sp, -32
    sw $ra, 28($sp)
    sw $s1, 24($sp)
    sw $s2, 20($sp)
    sw $s3, 16($sp)
    move $s1, $a0
    move $s2, $a1
    lw $t0, 20($s1)
    addiu $s3, $zero, {nwarp}
    addiu $t1, $zero, 1
    beq $t0, $t1, LN
    addiu $t1, $zero, 3
    addiu $s3, $zero, {nitem}
    bne $t0, $t1, LN
    nop
    addiu $s3, $zero, {NPARTY}
LN:
    andi $t1, $s2, 0x40
    beq $t1, $zero, LNOX
    nop
    sw $zero, 20($s1)
    addiu $t0, $t0, 4
    sw $t0, 12($s1)
    move $a0, $s1
    jal {descfn:#x}
    move $a1, $zero
    j LSR
    addiu $a0, $zero, 0xcc
LNOX:
    lw $t0, 12($s1)
    lw $t2, 16($s1)
    move $t1, $t0
    andi $t3, $s2, 0x1000
    beq $t3, $zero, LNUP
    nop
    addiu $t1, $t0, -1
    bgez $t1, LNUP
    nop
    move $t1, $t0
LNUP:
    andi $t3, $s2, 0x4000
    beq $t3, $zero, LNDN
    nop
    addiu $t1, $t0, 1
    slt $t3, $t1, $s3
    bne $t3, $zero, LNDN
    nop
    move $t1, $t0
LNDN:
    jal {lpage:#x}
    nop
    beq $t1, $t0, LNOMOVE
    sw $t1, 12($s1)
    slt $t3, $t1, $t2
    beq $t3, $zero, LNT1
    nop
    move $t2, $t1
LNT1:
    addiu $t3, $t2, {ROWS_SHOWN}
    slt $t3, $t1, $t3
    bne $t3, $zero, LNT2
    nop
    addiu $t2, $t1, -{ROWS_SHOWN - 1}
LNT2:
    sw $t2, 16($s1)
    j LSR
    addiu $a0, $zero, 0xca
LNOMOVE:
    andi $t3, $s2, 0x20
    beq $t3, $zero, LRET0
    lw $t0, 20($s1)
    addiu $t1, $zero, 1
    bne $t0, $t1, LITEM
    lw $t5, 12($s1)
    lui $t4, {Q.hi(warptab):#x}
    sll $t1, $t5, 1
    ori $t4, $t4, {Q.lo(warptab):#x}
    addu $t1, $t1, $t4
    sw $t1, 24($s1)
    addiu $t1, $zero, 1
    sb $t1, {Q.PEND_OFF}($s1)
    sw $zero, 20($s1)
    j LRETV
    addiu $v0, $zero, 0xcb
LITEM:
    addiu $t1, $zero, 3
    beq $t0, $t1, LPTY
    move $a3, $t5
    jal {nth:#x}
    nop
    move $a0, $v0
    jal {lgive:#x}
    nop
    jal {se:#x}
    addiu $a0, $zero, 0xcb
    j LRET0
    nop
LPTY:
    addiu $a1, $t5, 1
    jal {lparty:#x}
    move $a2, $zero
    addiu $a0, $zero, 0xcb
LSR:
    jal {se:#x}
    nop
    jal {redraw:#x}
    nop
LRET0:
    move $v0, $zero
LRETV:
    lw $ra, 28($sp)
    lw $s1, 24($sp)
    lw $s2, 20($sp)
    lw $s3, 16($sp)
    jr $ra
    addiu $sp, $sp, 32

LISTFILL:
    lw $t0, 20($a0)
    lw $t1, 16($a0)
    addiu $t3, $a0, {listoff}
    move $t4, $zero
    addiu $t5, $zero, {nwarp}
    addiu $t7, $zero, 1
    beq $t0, $t7, FLN
    addiu $t7, $zero, 3
    addiu $t5, $zero, {nitem}
    bne $t0, $t7, FLN
    nop
    addiu $t5, $zero, {NPARTY}
FLN:
FLROW:
    addu $t6, $t1, $t4
    slt $t7, $t6, $t5
    beq $t7, $zero, FLEND
    addiu $t7, $zero, 1
    bne $t0, $t7, FLITEM
    lui $t7, {Q.hi_adj(pkey):#x}
    addu $t7, $t7, $t6
    lbu $t6, {Q.lo(pkey):#x}($t7)
FLP:
    lui $t8, {Q.hi(placetab):#x}
    j FLPTR
    ori $t8, $t8, {Q.lo(placetab):#x}
FLITEM:
    addiu $t7, $zero, 3
    bne $t0, $t7, FLITEM2
    nop
    addiu $t6, $t6, 1
    move $t2, $ra
    move $a1, $t6
    jal {lparty:#x}
    addiu $a2, $zero, 1
    move $ra, $t2
    sh $v0, 0($t3)
    addiu $t3, $t3, 2
    lui $t8, {Q.hi(nametab):#x}
    j FLPTR
    ori $t8, $t8, {Q.lo(nametab):#x}
FLITEM2:
    move $t2, $ra
    jal {nth:#x}
    move $a3, $t6
    move $ra, $t2
    move $t6, $v0
    lui $t8, {Q.hi(NAMETAB):#x}
    ori $t8, $t8, {Q.lo(NAMETAB):#x}
FLPTR:
    sll $t9, $t6, 1
    addu $t9, $t9, $t8
    lhu $t9, 0($t9)
    nop
    andi $t9, $t9, 0xfffe
    addu $t9, $t9, $t8
FLCOPY:
    lhu $v1, 0($t9)
    addiu $t9, $t9, 2
    andi $a1, $v1, 0x8000
    bne $a1, $zero, FLEND
    sh $v1, 0($t3)
    j FLCOPY
    addiu $t3, $t3, 2
FLEND:
    addiu $t4, $t4, 1
    slti $a1, $t4, {ROWS_SHOWN}
    bne $a1, $zero, FLMORE
    addiu $v1, $zero, 0x8000
    addiu $v1, $zero, 0x8002
FLMORE:
    sh $v1, 0($t3)
    addiu $t3, $t3, 2
    bne $a1, $zero, FLROW
    lw $v0, 12($a0)
    j {descwrap:#x}
    subu $v0, $v0, $t1

LGIVE:
    lui $t1, {Q.hi(0x801EFC68):#x}
    ori $t1, $t1, {Q.lo(0x801EFC68):#x}
    lbu $t2, 0($t1)
    lui $t3, {Q.hi(0x801F33F8):#x}
    ori $t3, $t3, {Q.lo(0x801F33F8):#x}
    move $t4, $zero
GFIND:
    slt $t5, $t4, $t2
    beq $t5, $zero, GAPP
    sll $t5, $t4, 1
    addu $t5, $t5, $t3
    lbu $t6, 0($t5)
    nop
    bne $t6, $a0, GFIND
    addiu $t4, $t4, 1
    lbu $t6, 1($t5)
    nop
    addiu $t6, $t6, 1
    slti $t7, $t6, 100
    beq $t7, $zero, GDONE
    nop
    j GDONE
    sb $t6, 1($t5)
GAPP:
    slti $t5, $t2, 32
    beq $t5, $zero, GDONE
    sll $t5, $t2, 1
    addu $t5, $t5, $t3
    sb $a0, 0($t5)
    addiu $t6, $zero, 1
    sb $t6, 1($t5)
    addiu $t2, $t2, 1
    sb $t2, 0($t1)
GDONE:
    jr $ra
    nop

LPARTY:
    lui $v0, {Q.hi(PARTY):#x}
    ori $v0, $v0, {Q.lo(PARTY):#x}
    move $v1, $zero
PF:
    addu $a3, $v0, $v1
    lbu $a3, 0($a3)
    nop
    beq $a3, $a1, PFOUND
    addiu $a3, $a3, -0x80
    beq $a3, $zero, PEMPTY
    addiu $v1, $v1, 1
    slti $a3, $v1, 4
    bne $a3, $zero, PF
    nop
PNO:
    jr $ra
    move $v0, $zero
PEMPTY:
    bne $a2, $zero, PNO
    addu $a3, $v0, $v1
    sb $a1, -1($a3)
    j {lcell:#x}
    move $v1, $zero
PFOUND:
    bne $a2, $zero, PYES
    nop
    beq $v1, $zero, PNO
    nop
PSH:
    slti $a3, $v1, 3
    beq $a3, $zero, PFIN
    addu $a3, $v0, $v1
    lbu $a1, 1($a3)
    nop
    sb $a1, 0($a3)
    j PSH
    addiu $v1, $v1, 1
PFIN:
    addiu $a3, $zero, 0x80
    sb $a3, 3($v0)
    jr $ra
    move $v0, $zero
PYES:
    jr $ra
    addiu $v0, $zero, {MARK_ON}
LCELL:
PCL:
    addu $a3, $v0, $v1
    lbu $a3, 0($a3)
    addiu $t8, $zero, 0x80
    beq $a3, $t8, PCN
    nop
    sll $t8, $a3, 3
    sll $t9, $a3, 5
    addu $t8, $t8, $t9
    lui $t9, {Q.hi(FORM):#x}
    ori $t9, $t9, {Q.lo(FORM):#x}
    addu $t8, $t8, $t9
    sb $v1, 0($t8)
PCN:
    addiu $v1, $v1, 1
    slti $a3, $v1, 4
    bne $a3, $zero, PCL
    nop
    jr $ra
    move $v0, $zero

NTH:
    lui $a1, {Q.hi(miss):#x}
    ori $a1, $a1, {Q.lo(miss):#x}
    addiu $v0, $a3, 1
NL:
    lbu $a2, 0($a1)
    addiu $a1, $a1, 1
    beq $a2, $zero, NR
    slt $v1, $v0, $a2
    bne $v1, $zero, NR
    nop
    j NL
    addiu $v0, $v0, 1
NR:
    jr $ra
    nop
LPAGE:
    andi $t3, $s2, 0x8000
    beq $t3, $zero, LNLF
    nop
    addiu $t1, $t0, -{ROWS_SHOWN}
    bgez $t1, LNLA
    nop
    move $t1, $zero
LNLA:
    addiu $t2, $t2, -{ROWS_SHOWN}
    bgez $t2, LNLF
    nop
    move $t2, $zero
LNLF:
    andi $t3, $s2, 0x2000
    beq $t3, $zero, LNRT
    nop
    addiu $t1, $t0, {ROWS_SHOWN}
    slt $t3, $t1, $s3
    bne $t3, $zero, LNRA
    nop
    addiu $t1, $s3, -1
LNRA:
    addiu $t2, $t2, {ROWS_SHOWN}
    addiu $t4, $s3, -{ROWS_SHOWN}
    bgez $t4, LNRB
    nop
    move $t4, $zero
LNRB:
    slt $t3, $t4, $t2
    beq $t3, $zero, LNRT
    nop
    move $t2, $t4
LNRT:
    jr $ra
    nop
"""
    a, rest = text.split("\nLISTFILL:\n")
    b, rest = rest.split("\nLGIVE:\n")
    c, rest = rest.split("\nLPARTY:\n")
    d, rest = rest.split("\nLCELL:\n")
    e, f = rest.split("\nNTH:\n")
    f, g = f.split("\nLPAGE:\n")
    return a, "LISTFILL:\n" + b, "LGIVE:\n" + c, "LPARTY:\n" + d, "LCELL:\n" + e, "NTH:\n" + f, "LPAGE:\n" + g
