"""QA 디버그 메뉴(제품 빌드에 기본으로 든다) — 원판 창 엔진(`0x80015B20` 열기 · `0x80017334` 글 그리기)을 재사용한 작은 목록 메뉴.

원리: 프레임마다 도는 패드 갱신 함수(`0x80057E50`)의 `jal 0x80064D94`(패드 읽기, 반환 = 버튼 비트)를 이 훅(`HOOK`)으로 돌려, 시스템 메뉴 「디버그」 줄이 쓴 열기 요청(`ctl+31`)이 있으면 메뉴를 열고 열려 있는 동안 게임에는 **버튼 0** 을 돌려준다(이동·대화 안 됨). 닫을 땐 버튼이 다 떼어질 때까지 0 을 돌려
○·✕ 가 게임에 새는 걸 막는다. 패드 비트: L2 1 · R2 2 · L1 4 · R1 8 · △ 0x10 · ○ 0x20 · ✕ 0x40 · □ 0x80 · SELECT 0x100 · START 0x800 · 위 0x1000 · 오른 0x2000 · 아래 0x4000 · 왼 0x8000.
창 글은 한 번 그리면 남는다(타일 캐시) — 커서가 움직이면 창을 닫고(첫 u16 = 0) 다시 연다. 줄은 열 수만큼 채워 써 줄바꿈 없이 다음 줄로 넘어간다.
이 파일은 코드 생성만 한다 — 얹는 자리·패치는 `qa_patch` 가 맡는다(제품 빌드에서 안 부른다).
"""

import struct

from mipsasm import asm, verify

PAD_CALL = 0x80064D94  # 패드 읽기(반환 = 버튼 비트)
PAD_SITE = 0x80057E68  # `jal 0x80064d94` — 패드 갱신 함수 안, 이 훅으로 돌린다(지연 슬롯 `sw v0,0x288(s0)` 은 그대로)
FN_OPEN, FN_DRAW, FN_CLOSE = (
    0x80015B20,
    0x80017334,
    0x80016074,
)  # 열기 · 글 · 닫기(창 번호 a0 — 사용 수 0x800b30a4 를 줄인다)
FN_LIST, FN_SE = (
    0x80023074,
    0x80012C8C,
)  # 시스템 창이 쓰는 줄 목록 그리기(a0 창 · a1 목록 · a2 커서 줄 · a3 12 = 줄 전체 틀) · 효과음(a0 번호: 0xCA 커서 · 0xCB 결정 · 0xCC 취소)
TAB = 44  # 상태구역 안 줄 글 포인터 표의 시작(앞 44B = 상태 · 창 번호 @32 · ctl+40 = 방향키 걸음 표시)
WIN_TAB = 0x801EF9C8  # 창 표(42B × 번호)
EXP1, EXP2, MONEY = 0x8007BA44, 0x8007BA48, 0x801F3440  # MONEY = 로제(환전 후 화폐 — 필드 메뉴 첫째 줄·상점·여관·영입이 쓰는 값, u32). 옛 0x80095C58 은 환전 전 피스카(12-02 마스터)
PEND_OFF = 36  # ctl+36 = 워프 예약(창이 다 닫혀 필드일 때 훅이 실행)
REQ_OFF = 31  # ctl+31 = 열기 요청(시스템 메뉴 「디버그」 줄이 1 로 쓴다 — 훅이 다음 패드 갱신에서 창을 연다)
SUFFIX = ("ｏｆｆ", "ｏｎ")  # 켬/끔 값 표기 — 이 게임 애니메이션 설정 창이 쓰는 꼴(ＯＮ/ＯＦＦ)
COLS, X, Y = 11, 151, 8  # 창 위치·열 수 — 오른쪽 끝 여백 = 루트 메뉴 왼쪽 여백(마스터 11-27)
LISTSZ = 256  # 줄 목록 작업 칸 크기(B)
SPACE = 610


def hi(a):
    return (a >> 16) & 0xFFFF


def hi_adj(a):
    """`lui` + 부호 있는 16비트 오프셋 짝용 상위 — 하위가 0x8000 이상이면 1 을 더한다."""
    return ((a + 0x8000) >> 16) & 0xFFFF


def lo(a):
    return a & 0xFFFF


def hook_source(ctl, nrows, actions, pend=None, lst=None, post=None):
    LIST = (
        TAB + 16 * nrows + ((nrows + 3) // 4) * 4
    )  # 줄 목록 작업 칸(그릴 때마다 줄 글을 이어 붙인다)
    FLT = TAB + 16 * nrows  # 줄별 「켬/끔 값 위치」(ctl 안 오프셋, 0 = 값 없음) 바이트 표
    """훅 어셈블리 — ctl = 상태 구역 주소. `actions` = [(줄 번호, 어셈블리 조각)] — 조각은 t0~t3 만 쓰고 끝에 `j ACT_DONE` 가 붙는다."""
    act = []
    for i, body in actions:
        act.append(
            f"    addiu $t0, $zero, {i}\n    bne $t9, $t0, ACT{i}_N\n    nop\n{body}\n    j ACT_DONE\n    nop\nACT{i}_N:"
        )
    # 목록 모드(워프·아이템 이름 목록, 11-28): ctl+20 = 모드(0 없음 · 1 워프 · 2 아이템) — 입력은 LISTIN(바깥 구역 코드), 그리기는 LISTFILL 이 줄 글 칸을 채운다
    lst_in = (
        f"""    lw $t0, 20($s1)
    nop
    beq $t0, $zero, NOLIST
    nop
    move $a0, $s1
    jal {lst[0]:#x}
    move $a1, $s2
    beq $v0, $zero, RETZERO
    nop
    j DOCLOSEV
    nop
NOLIST:"""
        if lst
        else ""
    )
    lst_fill = (
        f"""    lw $t0, 20($t8)
    nop
    beq $t0, $zero, RDMAIN
    nop
    jal {lst[1]:#x}
    move $a0, $t8
    lui $t8, {hi(ctl):#x}
    ori $t8, $t8, {lo(ctl):#x}
    j RDCALL
    move $a2, $v0
RDMAIN:"""
        if lst
        else ""
    )
    pend_src = (
        f"""    lbu $t1, {PEND_OFF}($s1)
    nop
    beq $t1, $zero, NOPEND
    nop
    lui $t2, 0x800b
    lw $t2, 0x30a4($t2)
    nop
    bne $t2, $zero, PENDWAIT
    nop
    sb $zero, {PEND_OFF}($s1)
    jal {pend:#x}
    move $a0, $s1
    j NOPEND
    nop
PENDWAIT:
    addiu $t1, $t1, 1
    andi $t1, $t1, 0xff
    sb $t1, {PEND_OFF}($s1)
    andi $t3, $t1, 1
    beq $t3, $zero, NOPEND
    nop
    ori $s0, $s0, 0x40
NOPEND:""" + (f"""
    jal {post:#x}
    move $a0, $s1""" if post else "")
        if pend
        else ""
    )
    return f"""
HOOK:
    addiu $sp, $sp, -32
    sw $ra, 28($sp)
    sw $s0, 24($sp)
    sw $s1, 20($sp)
    sw $s2, 16($sp)
    jal {PAD_CALL:#x}
    move $a0, $zero
    andi $s0, $v0, 0xffff
    lui $s1, {hi(ctl):#x}
    ori $s1, $s1, {lo(ctl):#x}
    lw $t0, 0($s1)
    nop
    beq $t0, $zero, CLOSED
    nop
    addiu $t1, $zero, 2
    beq $t0, $t1, WAITREL
    nop
    lw $t2, 4($s1)
    sw $s0, 4($s1)
    nor $t3, $t2, $zero
    and $s2, $s0, $t3
    move $a0, $s1
    move $a1, $s0
    jal {lst[2]:#x}
    move $a2, $t2
    or $s2, $s2, $v0
{lst_in}
    andi $t4, $s2, 0x40
    bne $t4, $zero, DOCLOSE
    nop
    move $t7, $zero
    andi $t4, $s2, 0x1000
    beq $t4, $zero, NOUP
    nop
    lw $t5, 12($s1)
    nop
    addiu $t5, $t5, -1
    bgez $t5, UPOK
    nop
    addiu $t5, $zero, {nrows - 1}
UPOK:
    sw $t5, 12($s1)
    addiu $t7, $zero, 1
NOUP:
    andi $t4, $s2, 0x4000
    beq $t4, $zero, NODN
    nop
    lw $t5, 12($s1)
    nop
    addiu $t5, $t5, 1
    slti $t6, $t5, {nrows}
    bne $t6, $zero, DNOK
    nop
    move $t5, $zero
DNOK:
    sw $t5, 12($s1)
    addiu $t7, $zero, 1
NODN:
    andi $t4, $s2, 0x8000
    beq $t4, $zero, NOLT
    nop
    sw $zero, 12($s1)
    addiu $t7, $zero, 1
NOLT:
    andi $t4, $s2, 0x2000
    beq $t4, $zero, NORT
    addiu $t5, $zero, {nrows - 1}
    sw $t5, 12($s1)
    addiu $t7, $zero, 1
NORT:
    beq $t7, $zero, NOMV
    nop
    jal SE
    addiu $a0, $zero, 0xca
    jal REDRAW
    nop
NOMV:
    andi $t4, $s2, 0x20
    beq $t4, $zero, RETZERO
    nop
    lw $t9, 12($s1)
    nop
{chr(10).join(act)}
ACT_DONE:
    jal SE
    addiu $a0, $zero, 0xcb
    jal REDRAW
    nop
    j RETZERO
    nop
CLOSED:
{pend_src}
    lbu $t1, {REQ_OFF}($s1)
    nop
    beq $t1, $zero, CHKCMB
    nop
    sb $zero, {REQ_OFF}($s1)
    j OPEN
    nop
CHKCMB:
    j RETRAW
    nop
OPEN:
    addiu $t0, $zero, 1
    sw $t0, 0($s1)
    sw $s0, 4($s1)
    sw $zero, 12($s1)
    jal REDRAW
    nop
    j RETZERO
    nop
WAITREL:
    bne $s0, $zero, RETZERO
    nop
    sw $zero, 0($s1)
    j RETZERO
    nop
DOCLOSE:
    addiu $v0, $zero, 0xcc
DOCLOSEV:
    jal SE
    move $a0, $v0
    lw $t0, 8($s1)
    nop
    beq $t0, $zero, DCL2
    nop
    lw $a0, 32($s1)
    jal {FN_CLOSE:#x}
    nop
DCL2:
    sw $zero, 8($s1)
    addiu $t0, $zero, 2
    sw $t0, 0($s1)
RETZERO:
    move $v0, $zero
    j RET
    nop
RETRAW:
    move $v0, $s0
RET:
    lw $ra, 28($sp)
    lw $s0, 24($sp)
    lw $s1, 20($sp)
    lw $s2, 16($sp)
    jr $ra
    addiu $sp, $sp, 32

REDRAW:
    addiu $sp, $sp, -24
    sw $ra, 20($sp)
    lui $t8, {hi(ctl):#x}
    ori $t8, $t8, {lo(ctl):#x}
    lw $t0, 8($t8)
    nop
    bne $t0, $zero, RDLIST
    nop
    addiu $a0, $zero, {X}
    addiu $a1, $zero, {Y}
    addiu $a2, $zero, {COLS}
    addiu $a3, $zero, {nrows}
    jal {FN_OPEN:#x}
    nop
    sll $v0, $v0, 16
    sra $v0, $v0, 16
    bgez $v0, RD0
    nop
    lw $ra, 20($sp)
    nop
    jr $ra
    addiu $sp, $sp, 24
RD0:
    sll $t2, $v0, 4
    sll $t3, $v0, 2
    addu $t2, $t2, $t3
    addu $t2, $t2, $v0
    sll $t2, $t2, 1
    lui $t4, {hi(WIN_TAB):#x}
    ori $t4, $t4, {lo(WIN_TAB):#x}
    addu $t4, $t4, $t2
    lui $t8, {hi(ctl):#x}
    ori $t8, $t8, {lo(ctl):#x}
    sw $t4, 8($t8)
    sw $v0, 32($t8)
RDLIST:
{lst_fill}
    addiu $t5, $t8, {LIST}
    move $t0, $zero
RDL1:
    addu $t3, $t8, $t0
    lbu $t3, {FLT}($t3)
    move $t4, $zero
    beq $t3, $zero, RDL2
    nop
    addu $t3, $t3, $t8
    lbu $t4, 0($t3)
    nop
RDL2:
    sll $t2, $t0, 4
    sll $t4, $t4, 3
    addu $t2, $t2, $t4
    addu $t2, $t2, $t8
    lw $t6, {TAB}($t2)
    nop
RDL3:
    lhu $t7, 0($t6)
    addiu $t6, $t6, 2
    sh $t7, 0($t5)
    addiu $t5, $t5, 2
    andi $t9, $t7, 0x8000
    beq $t9, $zero, RDL3
    nop
    addiu $t0, $t0, 1
    slti $t1, $t0, {nrows}
    bne $t1, $zero, RDL1
    nop
    lw $a2, 12($t8)
RDCALL:
    lw $a0, 8($t8)
    addiu $a1, $t8, {LIST}
    jal {FN_LIST:#x}
    addiu $a3, $zero, 12
    lw $ra, 20($sp)
    nop
    jr $ra
    addiu $sp, $sp, 24

SE:
    addiu $sp, $sp, -24
    sw $ra, 20($sp)
    jal {FN_SE:#x}
    addiu $a1, $zero, 1
    lw $ra, 20($sp)
    nop
    jr $ra
    addiu $sp, $sp, 24
"""


WPX = 132  # 줄 글 폭(px) — 값 줄은 이 폭이 되게 채워 값 끝이 창 안쪽 오른쪽 끝에 닿는다(창 열 수·폭에서 실측)


def px(codes):
    """줄 글 폭(px) — 반각 글리프(공백·숫자·부호)는 6, 나머지(한글·전각 영문·전각 빈 글자 코드 0)는 12."""
    import hangul

    half = set(hangul.half_codes())
    return sum(6 if c in half else 12 for c in codes)


def value_text(label, s, kr_codes):
    """켬/끔 줄 문안 — 값 열은 긴 값(ＯＦＦ) 기준으로 창 안쪽 오른쪽 끝에 맞추고, 짧은 값(ＯＮ)은 같은 시작 x 에서 시작하게 뒤를 전각 빈 글자로 채운다(마스터 11-27 「ON 일 때 OFF 와 같은 위치에서 시작」).

    줄 글은 `COLS` 코드까지만 그려지므로 그 안에서 폭을 WPX 에 최대한 맞춘다: 줄 이름 뒤를 전각 빈 글자(12px, 「　」 = 코드 0)로 채우고,
    남는 폭이 6 이상이면 반각 공백을 더하되 코드 수가 넘치면 뺀다(그래서 ＯＦＦ 끝이 안쪽 끝에서 약 6px 남는다 — 마스터가 감수).
    """
    wmax = max(px(kr_codes(v)) for v in SUFFIX)
    val = SUFFIX[s] + "　" * ((wmax - px(kr_codes(SUFFIX[s]))) // 12)
    best = None
    for lab in (
        label,
    ):  # 줄 이름의 반각 공백은 그대로(마스터 11-27 — 전각으로 바꾸면 이름 가운데가 벌어진다)
        rest = WPX - px(kr_codes(lab)) - wmax
        full, half = max(rest // 12, 0), 1 if rest % 12 >= 6 else 0
        n = len(kr_codes(lab)) + full + half + len(kr_codes(val))
        if n > COLS:  # 반각 공백이 코드를 넘치게 하면 뺀다
            half = 0
            n -= 1
        if n > COLS:
            continue
        err = abs(rest - 12 * full - 6 * half)
        if best is None or err < best[0] or (err == best[0] and lab == label):
            best = (err, lab + "　" * full + " " * half + val)
    return best[1]


def row_codes(text, last, kr_codes):
    """한 줄 = 글 코드 + 줄 끝 0x8000(마지막 줄은 0x8002) — 시스템 창 목록과 같은 꼴(`0x80023074` 가 읽는다)."""
    return kr_codes(text) + [0x8002 if last else 0x8000]


def build(base, rows, actions, kr_codes, pool_at=None, pend=None, flags=None, lst=None, post=None):
    """(바이트, 진입 주소, 상태구역 주소, 라벨[, 줄 글 덩이 + 상태구역]) — `base` 에 놓일 코드+데이터. rows = [줄 문안], actions = [(줄 번호, 어셈블리)].

    flags = {줄 번호: ctl 안 값 위치} — 그 줄은 켬/끔 값을 줄 끝에 이 게임 표기(ＯＮ/ＯＦＦ — 애니메이션 창과 같은 꼴)로 보여 준다(그릴 때마다 값을 읽어 글을 고른다).
    pool_at 을 주면 줄 글 덩이와 상태구역(ctl)을 거기(다른 죽은 구간)에 잇대어 두고 `base` 엔 코드만 남긴다 — 반환 마지막 값 = 그 자리에 쓸 바이트.
    """
    flags = flags or {}
    n = len(rows)
    dlen = TAB + 16 * n + ((n + 3) // 4) * 4 + LISTSZ
    pool = (
        base + 4 * len(asm(hook_source(0x80000000, n, actions, pend, lst, post), base)[0]) + dlen
        if pool_at is None
        else pool_at
    )
    blob = bytearray()
    ptrs = []
    seen = {}  # 같은 글(켬/끔 값이 없는 줄의 두 상태)은 한 덩이를 같이 가리킨다
    for i, t in enumerate(rows):
        for s in (0, 1):
            txt = value_text(t, s, kr_codes) if i in flags else t
            for _cur in (
                False,
                True,
            ):  # 커서 꼴 따로 없음 — 시스템 창처럼 게임이 줄 전체 틀을 그린다
                key = (txt, i == n - 1)
                if key not in seen:
                    c = row_codes(txt, i == n - 1, kr_codes)
                    seen[key] = pool + len(blob)
                    blob += struct.pack(f"<{len(c)}H", *c)
                    blob += b"\0\0" if len(blob) % 4 else b""
                ptrs.append(seen[key])
    if pool_at is None:
        words, labels = asm(hook_source(0x80000000, n, actions, pend, lst, post), base)
        ctl = base + 4 * len(words)
    else:
        ctl = pool_at + len(blob)
        ctl += (-ctl) % 4
    words, labels = asm(hook_source(ctl, n, actions, pend, lst, post), base)
    verify(words, base)
    data = bytearray(dlen)
    for j, p in enumerate(ptrs):
        struct.pack_into("<I", data, TAB + 4 * j, p)
    for i, off in flags.items():
        data[TAB + 16 * n + i] = off
    code = b"".join(struct.pack("<I", w) for w in words)
    if pool_at is None:
        return code + bytes(data) + bytes(blob), base, ctl, labels
    return code, base, ctl, labels, bytes(blob) + bytes(ctl - pool_at - len(blob)) + bytes(data)


def site_word(entry):
    return 0x0C000000 | ((entry >> 2) & 0x3FFFFFF)
