"""디버그 훅 기계어에 MIPS 로드 지연 위반이 없다 — `lw rX` 바로 다음 명령이 rX 를 읽으면 옛 값을 읽는다(R3000 은 로드 결과가 한 칸 늦게 들어온다).
실사고(11-29 마스터 QA): 아이템 목록 그리기의 `lw t9 ; beq t9` 가 lui 값(≠0)을 읽어 아이템 목록이 늘 지명표로 그려졌다."""

import pathlib
import struct
import sys

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import patch_debug as D

LOADS = {0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26}  # lb lh lwl lw lbu lhu lwr


def sources(w):
    """명령이 읽는 레지스터 집합."""
    op = w >> 26
    rs, rt = (w >> 21) & 31, (w >> 16) & 31
    if op in (2, 3, 0x0F):  # j jal lui
        return set()
    if op == 0:
        fn = w & 63
        if fn in (0, 2, 3):  # sll srl sra — rt 만
            return {rt}
        if fn in (8, 9):  # jr jalr
            return {rs}
        if fn in (0x0C, 0x0D):
            return set()
        return {rs, rt}
    if op == 1:
        return {rs}
    if op in (4, 5):
        return {rs, rt}
    if op in (6, 7):
        return {rs}
    if op >= 0x28:  # 저장 — 기준·값 둘 다
        return {rs, rt}
    return {rs}  # 즉시값 연산·적재


def hazards(code):
    ws = struct.unpack("<%dI" % (len(code) // 4), code[: len(code) // 4 * 4])
    bad = []
    for i in range(len(ws) - 1):
        w = ws[i]
        if (w >> 26) in LOADS and ((w >> 16) & 31) != 0:
            rt = (w >> 16) & 31
            nxt = ws[i + 1]
            if nxt != 0 and rt in sources(nxt) and not ((w >> 26) in (0x22, 0x26) and (nxt >> 26) in (0x22, 0x26)):
                bad.append((i, hex(w), hex(nxt)))
    return bad


def test_detector_sees_hazard():
    lw_t9 = 0x8D390000 | 0  # lw $t9,0($t1)
    beq = 0x13200001  # beq $t9,$zero,+1
    assert hazards(struct.pack("<2I", lw_t9, beq))
    assert not hazards(struct.pack("<3I", lw_t9, 0, beq))


def test_debug_menu_code_has_no_load_delay_hazard():
    for st in (D.ED1, D.ED2):
        ids = list(range(1, 100))
        on_, off_ = b"ON\0\0\0\0\0\0", b"OFF\0\0\0\0\0"
        for part in range(6):
            out = D.build_menu_code(st, (0x80100000,) * 6, 0x80100000, on_, off_, part, ids)
            code = out[0] if isinstance(out, tuple) else out
            bad = hazards(bytes(code))
            assert not bad, (part, bad)
        assert not hazards(bytes(D._fast_stub(0x80100000, 0x80100000, st)))
        assert not hazards(bytes(D._lamp_fn(0x80100000, 0x80100000, st)))
        assert not hazards(bytes(D._lamp_save_fn(0x80100000, 0x80100000, st)))
        stub = D.build_stub(st, 0x80100000)
        code = stub[0] if isinstance(stub, tuple) else stub
        assert not hazards(bytes(code))


if __name__ == "__main__":
    test_detector_sees_hazard()
    test_debug_menu_code_has_no_load_delay_hazard()
    print("ok")
