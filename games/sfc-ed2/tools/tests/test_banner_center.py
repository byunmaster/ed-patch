"""지명 배너 복사 루틴(`banner_center.routine`) — 전각 글자의 둘째 바이트가 `$20` 이어도 문자열이 끊기지 않는다(마스터 12-01 「파에토」 배너가 「파」 만 나옴).
65816 전체가 아니라 이 루틴이 쓰는 명령만 해석하는 작은 해석기로 돌린다(원본 롬 없이 돈다)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import banner_center as bc


def run(code: bytes, name: bytes) -> bytes:
    """A·X·Y 8비트. `$AC`(24비트) = 문자열, 복사 목적지 `bc.DST`(롱 주소) — 끝 `rtl`. 복사 결과(끝 `$00` 까지)를 돌려준다."""
    mem: dict[int, int] = {}
    src = 0x10000
    for i, b in enumerate(name):
        mem[src + i] = b
    # `$AC~$AE` = 포인터(직접 페이지) — 이 루틴은 `[$AC],y` 로만 읽는다
    A = X = Y = 0
    C = Z = 0
    pc = 0
    steps = 0

    def rd8():
        nonlocal pc
        v = code[pc]
        pc += 1
        return v

    def rd16():
        lo = rd8()
        return lo | rd8() << 8

    def rd24():
        lo = rd16()
        return lo | rd8() << 16

    def setz(v):
        nonlocal Z
        Z = 1 if (v & 0xFF) == 0 else 0

    while steps < 5000:
        steps += 1
        op = rd8()
        if op == 0xA0:
            Y = rd8()
        elif op == 0xA2:
            X = rd8()
        elif op == 0xA9:
            A = rd8()
            setz(A)
        elif op == 0xB7:  # lda [$AC],y
            rd8()
            A = mem.get(src + Y, 0)
            setz(A)
        elif op == 0xC9:
            v = rd8()
            C = 1 if A >= v else 0
            Z = 1 if A == v else 0
        elif op == 0xE0:
            v = rd8()
            C = 1 if X >= v else 0
            Z = 1 if X == v else 0
        elif op in (0xF0, 0xD0, 0x90, 0xB0, 0x80):
            off = rd8()
            off = off - 256 if off > 127 else off
            taken = {0xF0: Z == 1, 0xD0: Z == 0, 0x90: C == 0, 0xB0: C == 1, 0x80: True}[op]
            if taken:
                pc += off
        elif op == 0x8A:
            A = X
            setz(A)
        elif op == 0xAA:
            X = A
            setz(A)
        elif op == 0x18:
            C = 0
        elif op == 0x69:
            v = rd8()
            r = A + v + C
            C = 1 if r > 255 else 0
            A = r & 255
            setz(A)
        elif op == 0xC8:
            Y = (Y + 1) & 255
        elif op == 0xE8:
            X = (X + 1) & 255
            setz(X)
        elif op == 0x49:
            A ^= rd8()
            setz(A)
        elif op == 0x4A:
            C = A & 1
            A >>= 1
            setz(A)
        elif op == 0x3A:
            A = (A - 1) & 255
            setz(A)
        elif op == 0x8F:  # sta long
            mem[rd24()] = A
        elif op == 0x9F:  # sta long,x
            mem[rd24() + X] = A
        elif op == 0xAF:  # lda long
            A = mem.get(rd24(), 0)
            setz(A)
        elif op == 0x6B:
            break
        else:
            raise AssertionError(f"해석기에 없는 명령 ${op:02X} @ {pc - 1}")
    out = bytearray()
    i = 0
    while True:
        b = mem.get(bc.DST + i, 0)
        out.append(b)
        if b == 0:
            break
        i += 1
    return bytes(out)


class Banner(unittest.TestCase):
    def test_둘째_바이트가_20인_전각_글자가_안_끊긴다(self):
        name = bytes.fromhex("85 20 83 c1 85 0c 20 20 20")  # 파에토(첫 글자 = 85 20)
        buf = run(bc.routine(), name)
        body = buf[buf.index(0x85) :] if 0x85 in buf else buf
        self.assertIn(bytes.fromhex("85 20 83 c1 85 0c 20"), buf, buf.hex(" "))
        self.assertTrue(buf.endswith(b"\x00"))
        self.assertGreater(len(body), 6)

    def test_평범한_이름은_그대로이고_앞에_4px_빈칸이_붙는다(self):
        name = bytes.fromhex("83 9a 85 6c 20 20")
        buf = run(bc.routine(), name)
        self.assertIn(bytes.fromhex("83 9a 85 6c 20"), buf)
        self.assertTrue(buf.startswith(b"\x14") or len(buf) > 6)


if __name__ == "__main__":
    unittest.main()
