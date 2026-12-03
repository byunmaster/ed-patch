"""고속 이동 스텁 — 플레이어 방향키 걸음(표지가 선 프레임의 엔티티 0)에만 속도를 곱하고, 이벤트 걸음은 원판 속도. 원본 없이 해석기로 돈다."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import debug_menu as D
import engine_patch as E
from mips_cpu import RA_END, Cpu


TICK_NOW = 1000


def run_speed(a0, a1, fast, stamp):
    prog = {}
    w, _ = E.asm(D.SPEED_SRC, D.KSTUB)
    for i, wd in enumerate(w):
        prog[D.KSTUB + 4 * i] = wd
    f, _ = E.asm("jr ra\nnop", D.SPEED_FN)  # 원 이동 함수 — 바로 돌아온다
    for i, wd in enumerate(f):
        prog[D.SPEED_FN + 4 * i] = wd
    cpu = Cpu(prog)
    cpu.regs[31] = RA_END
    cpu.regs[4] = a0
    cpu.regs[5] = a1
    cpu.w32(D.WALL, 2 if fast else 0)
    cpu.w32(D.TICK, TICK_NOW)
    cpu.w32(D.KEYFLAG, stamp)
    cpu.run(D.KSTUB)
    return cpu.regs[5]


class TestSpeedStub(unittest.TestCase):
    def test_key_walk_doubles_through_the_step(self):
        # 걸음 시작 프레임(표지)부터 한 걸음이 끝날 때까지(속도 2 → 4프레임) 모든 이동 호출이 두 배
        for d in range(4):
            self.assertEqual(run_speed(0, 2, True, TICK_NOW - d), 4, d)

    def test_walk_window_for_run_speed(self):
        self.assertEqual(run_speed(0, 4, True, TICK_NOW - 1), 8)
        self.assertEqual(run_speed(0, 4, True, TICK_NOW - 2), 4)  # 달리기 한 걸음은 2프레임 — 그 뒤는 이벤트로 본다

    def test_event_walk_untouched_even_when_fast_on(self):
        self.assertEqual(run_speed(0, 4, True, TICK_NOW - 30), 4)  # 방향키 걸음이 끝난 뒤 시작한 이벤트 걸음
        self.assertEqual(run_speed(0, 2, True, TICK_NOW - 4), 2)

    def test_other_entity_untouched(self):
        self.assertEqual(run_speed(3, 2, True, TICK_NOW), 2)

    def test_fast_off_untouched(self):
        self.assertEqual(run_speed(0, 2, False, TICK_NOW), 2)

    def test_key_stub_stamps_tick_and_writes_speed(self):
        prog = {}
        w, _ = E.asm(D.KEY_SRC, D.KEY_STUB)
        for i, wd in enumerate(w):
            prog[D.KEY_STUB + 4 * i] = wd
        r, _ = E.asm("jr ra\nnop", D.KEY_RET)
        for i, wd in enumerate(r):
            prog[D.KEY_RET + 4 * i] = wd
        cpu = Cpu(prog)
        cpu.regs[31] = RA_END
        cpu.regs[2] = 2
        cpu.regs[1] = 0x801E0000
        cpu.w32(D.TICK, TICK_NOW)
        cpu.run(D.KEY_STUB)
        self.assertEqual(cpu.r32(D.KEYFLAG), TICK_NOW)
        self.assertEqual(cpu.r8(0x801E0000 - 0x79E1), 2)


class TestKeyflagPlace(unittest.TestCase):
    def test_keyflag_not_in_state_area(self):
        # 12-01: STATE+0x210 은 원판이 쓰는 칸이라 1 을 쓰면 고속 끔에서도 걸음이 느려졌다
        self.assertFalse(D.STATE <= D.KEYFLAG < D.STATE + 0x400)
        self.assertGreaterEqual(D.KEYFLAG, D.KEY_STUB + 0x20)


if __name__ == "__main__":
    unittest.main()
