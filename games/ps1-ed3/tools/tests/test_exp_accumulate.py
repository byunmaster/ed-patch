"""디버그 「경험치 증가」 — 누를 때마다 다음 레벨 누적 경험치로 쌓는다(5번 = 5레벨). 원본 없이 해석기로 돈다."""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import debug_menu as D
import engine_patch as E
from mips_cpu import RA_END, Cpu

TABLE = [50, 134, 249, 400, 600, 800, 1100, 1500, 2000] + [3000 + 1000 * i for i in range(20)]
BASE = 0x80070000


def _src():
    with open(D.__file__, encoding="utf-8") as fh:
        s = fh.read()
    m = re.search(r"\nact_exp:\n(.*?\n jr ra\n nop\n)", s, re.S)
    body = "act_exp:\n" + m.group(1)
    g = {k: getattr(D, k) for k in dir(D)}
    return eval('f"""' + body + '"""', g)


def press(level, exp, times):
    w, _ = E.asm(_src(), BASE)
    prog = {BASE + 4 * i: x for i, x in enumerate(w)}
    cpu = Cpu(prog)
    for i, v in enumerate(TABLE):
        cpu.w16(D.EXP_TABLE + 2 * i, v)
    cpu.w16(D.PARTY, 0x8000)
    cpu.w16(D.PARTY + 0xC, level)
    cpu.w32(D.PARTY + 0x20, exp)
    cpu.w16(D.PARTY + 0x48, 0)  # 빈 슬롯 — 건드리지 않는다
    for _ in range(times):
        cpu.regs[31] = RA_END
        cpu.run(BASE)
    return cpu.r32(D.PARTY + 0x20)


class TestExpAccumulate(unittest.TestCase):
    def test_one_press_fills_to_next_level(self):
        self.assertEqual(press(1, 15, 1), 50)

    def test_five_presses_five_levels(self):
        self.assertEqual(press(1, 15, 5), TABLE[4])  # 레벨 1 → 6 에 필요한 누적

    def test_partial_exp_counts_from_current(self):
        self.assertEqual(press(3, 200, 2), TABLE[3])  # 200<249 → 249, 다음 400

    def test_cap_stops_at_table_end(self):
        self.assertEqual(press(1, 0, 100), TABLE[-1])


if __name__ == "__main__":
    unittest.main()
