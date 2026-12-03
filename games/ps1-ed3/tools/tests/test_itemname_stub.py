"""도구 설명 창 이름 스텁 — 이름 줄 폭이 12px 칸의 반에서 끝나면(반 칸 글자 홀수) 반 칸 공백을 하나 더한다. 원본 없이 해석기로 돈다."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine_patch as E
import tile_hook as T
from mips_cpu import RA_END, Cpu

AT = 0x8000F440
HALF = 0x8008CDDC
BUF = 0x801FFDF0
SPACE = 0x00E5


def run(tokens):
    prog = {}
    w = T.itemname_words(AT, SPACE)
    for i, wd in enumerate(w):
        prog[AT + 4 * i] = wd
    ret, _ = E.asm("jr ra\nnop", T.DRAW_FN)  # 원 그리기 함수 — 바로 돌아온다
    for i, wd in enumerate(ret):
        prog[T.DRAW_FN + 4 * i] = wd
    cpu = Cpu(prog)
    cpu.regs[29] = 0x801FF000
    cpu.regs[31] = RA_END
    cpu.regs[4] = 0x801D64DA
    cpu.regs[5] = BUF
    cpu.regs[6] = 8
    for i, c in enumerate(
        [SPACE, 0x28, 0x29, 0x01, 0x02, 0x04, 0x05, 0]
    ):  # 반 칸 목록(공백 · 괄호 · 부호), 0 종결
        cpu.w16(HALF + 2 * i, c)
    for i, c in enumerate(tokens + [0xFFFF]):
        cpu.w16(BUF + 2 * i, c)
    cpu.run(AT)
    src = cpu.regs[5]
    out = []
    i = 0
    while cpu.r16(src + 2 * i) != 0xFFFF:
        out.append(cpu.r16(src + 2 * i))
        i += 1
    return out, cpu


class TestItemNameStub(unittest.TestCase):
    def test_odd_half_gets_pad(self):
        toks = [0x0F, 0x14D, 0x122, SPACE, 0x28F, 0x10]
        out, cpu = run(toks)
        self.assertEqual(out, toks + [SPACE])
        self.assertEqual(cpu.regs[4], 0x801D64DA)
        self.assertEqual(cpu.regs[5], AT + 4 * len(T.itemname_words(AT, SPACE)))  # 자기 버퍼
        self.assertEqual([cpu.r16(BUF + 2 * i) for i in range(len(toks))], toks)  # 원 버퍼 불변
        self.assertEqual(cpu.regs[6], 8)

    def test_even_half_untouched(self):
        toks = [0x0F, 0x14D, 0x122, 0x10]  # 반 칸 0개
        self.assertEqual(run(toks)[0], toks)
        toks = [0x0F, 0x14D, SPACE, 0x122, SPACE, 0x10]  # 반 칸 2개
        self.assertEqual(run(toks)[0], toks)

    def test_eleven_tokens_padded(self):
        toks = [0x0F] + [0x14D] * 8 + [SPACE, 0x10]  # 토큰 11개(마법저항의 반지 꼴) + 공백 홀수 → 12개
        out, cpu = run(toks)
        self.assertEqual(out, toks + [SPACE])
        self.assertEqual([cpu.r16(BUF + 2 * i) for i in range(len(toks))], toks)


if __name__ == "__main__":
    unittest.main()
