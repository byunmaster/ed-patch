"""디버그 창 — 시스템 창과 같은 꼴(마스터 11-30 「PCE I·II 둘 다」 · 「이런 형식으로 … 창도 넓혀서」).

원판·옛 우리 창(영문 한 글자 라벨 일곱 줄)을 걷어내고, 뱅크 0x6E 옛 디버그 창 코드 자리(`$64CB~$6634`)에 새 창을 둔다:
  · 이름 왼쪽(한글) · 값 오른쪽(ＯＮ/ＯＦＦ) · 줄 전체 커서(종류 0x67 = 시스템 창과 같은 가장 넓은 박스 — `$82EF` 의 `$FD=$0B`) · 시스템 창과 같은 틀(`$5BAA` 폭 색인 0x0B, 7줄) · 제목 상자 「디버그」(`$96B7`).
  · 순서: 고속이동 → 벽통과 → 전투없음 → 경험치 증가 → 소지금 1만 증가 → 워프 → 아이템(마스터 11-27 가이드 「켜고 끄는 줄 맨 위 → 레벨/경험치 → 소지금 → 워프 → 아이템」).
  · 토글(고속이동 `$3EA0`=5A · 벽통과 `$37A6` · 전투없음 `$37A7`)은 **글자만 다시 쓴다** — 틀은 그대로, 타일 번호 배정을 `$5B9C`(제목 뒤 저장 상태 복원)로 되돌려 같은 타일에 같은 순서로 쓰므로 새 타일이 안 는다(마스터 11-29 「창이 다시 그려지지 않아야」).
  · E(`$621B`)·G(`$6276`)·W(`$7450`, `$37A5`=5)·I(목록 엔진 `entry`)는 뱅크 0x70 의 원래 핸들러를 먼 호출로 부른다. W·I 목록이 닫힐 때 부르는 「창 전체 그리기」 `$6541` 는 이 창의 전체 그리기로 돌린다.
글자는 RAM 버퍼(`NAME_BUF`)로 복사해 그린다 — 그리기 루틴(뱅크 0x6C)이 MPR3 를 바꿔 이 뱅크의 글자를 못 읽는다(`debug_item_list` 와 같은 함정).
"""

import hook

BANK = 0x6E
ORG = 0x64CB
END = 0x6634  # 이 앞까지가 옛 창 코드(뒤 `$6634~` 는 I 핸들러 먼 호출 스텁 — 건드리지 않는다)
FULL_SITE = 0x6541  # 옛 창 전체 그리기(W·I 목록이 닫힐 때 먼 호출)
NAME_BUF = 0xCFF1
FAR = 0x4FD8
CUR_VAR = 0x37A5
SPEED, KEY = 0x3EA0, 0x5A
P_VAR = 0x37A6  # `$37A5 + X` 로 P(X=1)·M(X=2) 를 고른다
ROWS = 7
ROW_NAMES = ("고속이동", "벽통과", "전투없음", "경험치 증가", "소지금 1만 증가", "워프", "아이템")
TITLE = "디버그"
ON_S = bytes.fromhex("826e826d814000")  # ＯＮ　 — 세 글자 폭(OFF 와 같다)
OFF_S = bytes.fromhex("826e82658265" "00")
FRAME_BAT = 0x0145
ROW_BAT = 0x0186
WIDTH_IDX = 0x0B
SCENE_VAR = 0xC009
BLOCK_SCENE = 0x29  # 워프가 막힌 맵 — W 줄을 빨갛게(옛 `wdraw` 와 같은 뜻)
RED = 2
ROWV = 0x3EB1  # 줄 번호 — 그리기·복사 호출이 레지스터를 망가뜨려 줄 번호를 RAM 에 둔다(`debug_item_list` 의 ROW 와 같은 사정). 원판 코드가 안 읽는 칸(`$3E80~$3EEF` 정적 검색: `$3E95·$3EB9·$3EBD` 만 참조)
E_ADDR, G_ADDR, W_ADDR = 0x621B, 0x6276, 0x7450  # 뱅크 0x70


def encode_all(table: dict) -> tuple[bytes, list[bytes]]:
    import font

    def enc(t: str) -> bytes:
        b = font.encode(t, table, half_space=True)  # 이름 안 공백은 반각(마스터 11-30)
        assert 0 not in b[::2] and b.count(0) == 0, (t, b.hex())  # 복사 끝 표지가 00 이라 글자 코드에 00 이 있으면 안 된다
        return b + b"\x00"

    return enc(TITLE), [enc(t) for t in ROW_NAMES]


def code(entry_addr: int, cur_tab: int, cp_addr: int, ofs: list[int], vo: tuple[int, int], org: int = ORG) -> hook.Asm:
    a = hook.Asm(org)
    op = a.op

    def far(addr: int, bank: int = 0x70) -> None:
        a.out += bytes([0x20, FAR & 0xFF, FAR >> 8, bank - 0x68, addr & 0xFF, addr >> 8])

    def imm_to(zp: int, v: int) -> None:
        op("LDA", "imm", v)
        op("STA", "zp", zp)

    # ── 진입 (`JSR $64CB` · 부 메뉴 표)
    a.label("entry")
    op("STZ", "abs", CUR_VAR)
    op("JSR", "abs", "full")
    a.label("loop")
    imm_to(0x10, CUR_VAR & 0xFF)
    imm_to(0x11, CUR_VAR >> 8)
    imm_to(0xFA, cur_tab & 0xFF)
    imm_to(0xFB, cur_tab >> 8)
    imm_to(0xFC, ROWS)
    imm_to(0xFD, 0x0B)  # 커서 종류 `$8398[$0B]` = 0x67 — 시스템 창과 같다
    imm_to(0xF8, 0x53)
    op("STZ", "zp", 0xF9)
    op("JSR", "abs", 0x82EF)
    op("BCC", "rel", "sel")
    op("RTS")  # II — 부 메뉴로
    a.label("sel")
    op("LDA", "zp", 0xF8)
    op("AND", "imm", 1)
    op("BEQ", "rel", "loop")
    op("LDX", "abs", CUR_VAR)
    op("CPX", "imm", 3)
    op("BCS", "rel", "act")
    op("CPX", "imm", 0)
    op("BNE", "rel", "tp")
    op("LDA", "abs", SPEED)
    op("EOR", "imm", KEY)
    op("STA", "abs", SPEED)
    op("BRA", "rel", "tg")
    a.label("tp")
    op("LDA", "absx", P_VAR - 1)  # $37A5 + X
    op("EOR", "imm", 1)
    op("STA", "absx", P_VAR - 1)
    a.label("tg")
    # 🔴 12-01 값 칸만 다시 쓴다 — 전체 글자를 다시 쓰면 「소지금」 「지」 타일이 쓰는 도중 잠깐 깨져 보였다(마스터 「고속이동 토글하다보면 순간적으로 지 글자가 깨진다」).
    #   값 세 칸을 이름보다 **먼저** 같은 순서로 그려 두었기에(`text`) 타일 배정을 되돌려(`$5B9C`) 값 셋만 다시 쓰면 같은 타일이고 이름 타일은 안 건드린다
    op("JSR", "abs", 0x5B9C)
    op("JSR", "abs", "vals")
    op("JMP", "abs", "loop")
    a.label("act")
    op("CPX", "imm", 5)
    op("BCC", "rel", "ac")
    op("JSR", "abs", "fr")  # 목록을 열기 전에 틀을 다시 그려 안쪽을 비운다(값 자리에 옛 ON/OFF 가 안 남게)
    op("LDX", "abs", CUR_VAR)
    a.label("ac")
    op("CPX", "imm", 3)
    op("BNE", "rel", "a4")
    far(E_ADDR)
    op("JMP", "abs", "loop")
    a.label("a4")
    op("CPX", "imm", 4)
    op("BNE", "rel", "a5")
    far(G_ADDR)
    op("JMP", "abs", "loop")
    a.label("a5")
    op("CPX", "imm", 5)
    op("BNE", "rel", "a6")
    far(W_ADDR)
    op("JMP", "abs", "loop")
    a.label("a6")
    far(entry_addr)
    op("JMP", "abs", "loop")
    # ── 창 전체 그리기 (W·I 목록이 닫힐 때도 여기로 — `$6541` 자리가 `JMP full`)
    a.label("full")
    op("JSR", "abs", 0x5BA3)
    op("LDY", "imm", 0)  # 제목 글자 → 버퍼
    op("JSR", "abs", "cp")
    imm_to(0x10, NAME_BUF & 0xFF)
    imm_to(0x11, NAME_BUF >> 8)
    op("JSR", "abs", 0x96B7)
    op("JSR", "abs", 0x5B95)
    op("JSR", "abs", 0x5B9C)
    op("JSR", "abs", "fr")
    # ── 글자만 (이름 왼쪽 · 값 오른쪽)
    a.label("text")
    op("JSR", "abs", 0x5B9C)
    op("JSR", "abs", "vals")  # 값 칸 셋을 먼저(타일 배정 첫머리 — 토글이 이것만 다시 쓴다)
    imm_to(0x12, ROW_BAT & 0xFF)
    imm_to(0x13, ROW_BAT >> 8)
    op("LDA", "imm", 0)
    op("STA", "abs", ROWV)
    a.label("row")
    imm_to(0x8A, 7)
    op("LDX", "abs", ROWV)
    op("CPX", "imm", 5)
    op("BNE", "rel", "nw")
    op("LDA", "abs", SCENE_VAR)
    op("CMP", "imm", BLOCK_SCENE)
    op("BNE", "rel", "nw")
    imm_to(0x8A, RED)
    a.label("nw")
    a.out.append(0xBC)  # LDY NOFS,X
    a.fix.append((len(a.out), "NOFS", "abs"))
    a.out += b"\0\0"
    op("JSR", "abs", "cp")
    op("JSR", "abs", "dr")
    op("LDA", "zp", 0x12)
    op("CLC")
    op("ADC", "imm", 0x80)
    op("STA", "zp", 0x12)
    op("BCC", "rel", "n2")
    op("INC", "zp", 0x13)
    a.label("n2")
    op("INC", "abs", ROWV)
    op("LDA", "abs", ROWV)
    op("CMP", "imm", ROWS)
    op("BNE", "rel", "row")
    op("RTS")
    # ── 값 칸 셋(줄 0~2) — 오른쪽 열
    a.label("vals")
    imm_to(0x12, (ROW_BAT + 0x0C) & 0xFF)
    imm_to(0x13, (ROW_BAT + 0x0C) >> 8)
    op("LDA", "imm", 0)
    op("STA", "abs", ROWV)
    a.label("vrow")
    imm_to(0x8A, 7)
    op("LDX", "abs", ROWV)
    op("BNE", "rel", "v1")
    op("LDA", "abs", SPEED)
    op("EOR", "imm", KEY)  # 0 이면 켬
    op("BEQ", "rel", "von")
    op("BRA", "rel", "voff")
    a.label("v1")
    op("LDA", "absx", P_VAR - 1)
    op("BNE", "rel", "von")
    a.label("voff")
    op("LDY", "imm", vo[1])
    op("BRA", "rel", "vg")
    a.label("von")
    op("LDY", "imm", vo[0])
    a.label("vg")
    op("JSR", "abs", "cp")
    op("JSR", "abs", "dr")
    op("CLC")
    op("LDA", "zp", 0x12)
    op("ADC", "imm", 0x80)
    op("STA", "zp", 0x12)
    op("BCC", "rel", "vn")
    op("INC", "zp", 0x13)
    a.label("vn")
    op("INC", "abs", ROWV)
    op("LDA", "abs", ROWV)
    op("CMP", "imm", 3)
    op("BNE", "rel", "vrow")
    op("RTS")
    # ── 도우미
    a.label("fr")  # 틀(안쪽은 빈칸)
    imm_to(0xFA, FRAME_BAT & 0xFF)
    imm_to(0xFB, FRAME_BAT >> 8)
    imm_to(0xF8, WIDTH_IDX)
    imm_to(0xF9, ROWS)
    op("JSR", "abs", 0x5BAA)
    op("JMP", "abs", 0x5BCD)
    a.label("dr")  # 버퍼의 글자를 그린다
    imm_to(0x10, NAME_BUF & 0xFF)
    imm_to(0x11, NAME_BUF >> 8)
    op("JMP", "abs", 0x5BB1)
    a.label("cp")  # 뱅크 0x70 의 글자 모음에서 Y 번지부터 00 까지를 버퍼로(먼 호출 — 글자는 뱅크 0x70 에 둔다: 이 자리가 모자라서)
    a.out += bytes([0x20, FAR & 0xFF, FAR >> 8, 0x70 - 0x68, cp_addr & 0xFF, cp_addr >> 8])
    op("RTS")
    a.label("NOFS")
    a.data(bytes(ofs))
    return a


def part_b(org: int, table: dict | None = None) -> tuple[bytes, int, list[int], tuple[int, int]]:
    """뱅크 0x70 쪽 — 복사 루틴 + 글자 모음. (바이트, 복사 루틴 주소, 이름 오프셋 일곱, (ON 오프셋, OFF 오프셋))."""
    title, names = encode_all(table) if table is not None else (b"\xf1\x01" * 3 + b"\x00", [b"\xf1\x01" * 4 + b"\x00"] * ROWS)
    a = hook.Asm(org)
    op = a.op
    a.label("cp")  # Y = 글자 모음 안 번지 → 버퍼, X 보존
    op("PHX")
    op("LDX", "imm", 0)
    a.label("c1")
    op("LDA", "absy", "BLOB")
    op("STA", "absx", NAME_BUF)
    op("INX")
    op("INY")
    op("CMP", "imm", 0)
    op("BNE", "rel", "c1")
    op("PLX")
    op("RTS")
    a.label("BLOB")
    a.data(title)
    ofs = []
    for n in names:
        ofs.append(a.pc - a.labels["BLOB"])
        a.data(n)
    on = a.pc - a.labels["BLOB"]
    a.data(ON_S)
    off = a.pc - a.labels["BLOB"]
    a.data(OFF_S)
    assert off < 256
    return a.bytes(), a.labels["cp"], ofs, (on, off)


def build(entry_addr: int, cur_tab: int, b_org: int, table: dict | None = None) -> tuple[bytes, bytes]:
    """(뱅크 0x6E 코드, 뱅크 0x70 자료+복사 루틴)."""
    bb, cp, ofs, vo = part_b(b_org, table)
    a = code(entry_addr, cur_tab, cp, ofs, vo)
    return a.bytes(), bb


if __name__ == "__main__":
    ba, bb = build(0x74D0, 0x9F87, 0x7890)
    print(len(ba), "B(뱅크 0x6E) 필요 /", END - ORG, "자리 ·", len(bb), "B(뱅크 0x70)")


def full_addr() -> int:
    """창 전체 그리기의 논리 주소(뱅크 0x6E) — 목록 엔진·W 취소가 먼 호출로 부른다. 코드 크기는 인자 값에 안 달려 있어 더미로 한 번 조립하면 알 수 있다."""
    return code(0, 0, 0, [0] * ROWS, (0, 0)).labels["full"]


def patches(table: dict | None = None):
    """`(라벨, rel, 오프셋, 기대 바이트, 새 바이트)` — 뱅크 0x6E 옛 창 자리 + 뱅크 0x70 자료."""
    import common
    import debug_item_list as L
    import debug_labels
    import debug_warp
    import transient_fallback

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

    org, blob, entry, _entry_w = L.assemble(L.titles(table) if table is not None else L.DUMMY_TITLES)
    assert debug_warp.assemble()[3] == W_ADDR, hex(debug_warp.assemble()[3])
    b_org = (org + len(blob) + 15) & ~15
    cur_tab = 0x8000 + debug_labels.LABEL_OFF
    ba, bb = build(entry, cur_tab, b_org, table)
    assert b_org + len(bb) <= transient_fallback.ORG, (hex(b_org + len(bb)), len(bb))
    n = END - ORG
    assert len(ba) <= n, (len(ba), n)
    orig = common.track_data(34 + (BANK - 0x68) * 4, 4)
    put("debug menu code", BANK, ORG - 0x6000, orig[ORG - 0x6000 : END - 0x6000], ba + b"\xea" * (n - len(ba)))
    put("debug menu strings", 0x70, b_org - 0x6000, b"\xff" * len(bb), bb)
    return out
