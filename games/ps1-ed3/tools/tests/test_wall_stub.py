"""디버그 벽 통과 스텁 — 켜짐이어도 **맵 밖 칸은 통과시키지 않는다**(11-27 mednafen: 맵 끝을 넘어 y 0xB2 까지 나갔다). 원본 없이 해석기로 돈다."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import debug_menu as D
import engine_patch as E
from mips_cpu import RA_END, Cpu

STUB = 0x80008100
FP = 0x801F0000
ENT = 0x800BE648  # 플레이어(엔티티 0) — 벽 통과는 플레이어 방향키 걸음에만
TICK_NOW = 5000
TBL = 0x800B45C4
B = 0x801D0000


HQ = 0x80035904  # 지형 높이 질의(원판) — 시험에서는 목표 높이를 돌려주는 모의


def make(x, y, direction, wall_on=1, bounds=(0, 80, 0, 70), dxdy=(1, 0), target_h=0x11, ent=ENT, key_age=0):
    prog = {}
    w, _ = E.asm(D.WALL_SRC, STUB)
    for i, wd in enumerate(w):
        prog[STUB + 4 * i] = wd
    for src, at in ((D.SAFE_SRC, D.SAFE_STUB), (D.SNAP_SRC, D.SNAP_STUB)):
        sw, _ = E.asm(src, at)
        for i, wd in enumerate(sw):
            prog[at + 4 * i] = wd
    f, _ = E.asm("addiu v0,zero,-1\njr ra\nnop", D.WALL_FN)  # 원 충돌 판정: 늘 막힘(-1)
    for i, wd in enumerate(f):
        prog[D.WALL_FN + 4 * i] = wd
    q, _ = E.asm(f"ori v0,zero,{target_h:#x}\njr ra\nnop", HQ)
    for i, wd in enumerate(q):
        prog[HQ + 4 * i] = wd
    cpu = Cpu(prog)
    cpu.regs[30] = FP
    cpu.regs[31] = RA_END
    cpu.w32(FP + 0x38, ent)
    cpu.w32(D.TICK, TICK_NOW)
    cpu.w32(D.KEYFLAG, TICK_NOW - key_age)
    cpu.w16(FP + 0x20, direction)
    cpu.w16(ent + 6, x)
    cpu.w16(ent + 8, y)
    cpu.w16(ent + 0x12, 0)
    cpu.w16(ent + 0x14, 0)
    cpu.w16(ent + 0xA, 5)
    cpu.w32(D.WALL, wall_on)
    for d in range(8):
        cpu.w16(TBL + 4 * d, dxdy[0] & 0xFFFF)
        cpu.w16(TBL + 4 * d + 2, dxdy[1] & 0xFFFF)
    xmin, xmax, ymin, ymax = bounds
    cpu.w16(B + 0x65D8, xmin)
    cpu.w16(B + 0x65F4, xmax)
    cpu.w16(B + 0x6602, ymin)
    cpu.w16(B + 0x65A0, ymax)
    cpu.run(STUB)
    return cpu


class TestWall(unittest.TestCase):
    def test_inside_passes(self):
        cpu = make(10, 10, 0)
        self.assertEqual(cpu.regs[2], 0, "맵 안 막힌 칸은 통과")

    def test_height_untouched_when_forced(self):
        """오브젝트에 막혀 억지로 통과해도 높이는 판정(지형 높이 대리인)이 정한다 — 스텁이 덮어쓰면 내려갈 때 높이가 안 따라와 공중에 뜬다(마스터 11-30)."""
        cpu = make(10, 10, 0, target_h=9)
        self.assertEqual(cpu.r16(ENT + 0xA), 5)

    def test_height_kept_when_no_ground(self):
        for h in (0, 0xFFFF):
            cpu = make(10, 10, 0, target_h=h)
            self.assertEqual(cpu.r16(ENT + 0xA), 5, f"질의가 {h:#x} 면 높이를 안 바꾼다")

    def test_event_walk_not_passed(self):
        """이벤트 자동 이동(방향키 걸음 표지가 오래됨)은 켜짐이어도 원판대로 막힌다 — 이벤트가 벽에 부딪혀 방향을 바꾸는 경로가 안 꼬이게(마스터 12-03)."""
        cpu = make(10, 10, 0, key_age=30)
        self.assertEqual(cpu.regs[2] & 0xFFFFFFFF, 0xFFFFFFFF)

    def test_key_walk_window_edge(self):
        self.assertEqual(make(10, 10, 0, key_age=5).regs[2], 0, "걸음 창 안(<6)은 통과")
        self.assertEqual(make(10, 10, 0, key_age=6).regs[2] & 0xFFFFFFFF, 0xFFFFFFFF)

    def test_other_entity_not_passed(self):
        cpu = make(10, 10, 0, ent=0x801E0000)
        self.assertEqual(cpu.regs[2] & 0xFFFFFFFF, 0xFFFFFFFF, "NPC·다른 엔티티는 원판대로")

    def test_event_walk_leaves_height_alone(self):
        cpu = make(10, 10, 0, key_age=30, target_h=9)
        self.assertEqual(cpu.r16(ent_h := ENT + 0xA), 5)

    def test_off_when_disabled(self):
        cpu = make(10, 10, 0, wall_on=0)
        self.assertEqual(cpu.regs[2] & 0xFFFFFFFF, 0xFFFFFFFF, "꺼짐이면 원판대로 막힘")

    def test_east_edge_blocked(self):
        cpu = make(79, 10, 0, dxdy=(1, 0))  # 목표 x=80 = 한계
        self.assertEqual(cpu.regs[2] & 0xFFFFFFFF, 0xFFFFFFFF, "맵 오른쪽 끝 밖은 막힘")

    def test_south_edge_blocked(self):
        cpu = make(10, 69, 0, dxdy=(0, 1))
        self.assertEqual(cpu.regs[2] & 0xFFFFFFFF, 0xFFFFFFFF)

    def test_west_edge_blocked(self):
        cpu = make(0, 10, 0, dxdy=(-1, 0))
        self.assertEqual(cpu.regs[2] & 0xFFFFFFFF, 0xFFFFFFFF)

    def test_north_edge_blocked(self):
        cpu = make(10, 0, 0, dxdy=(0, -1))
        self.assertEqual(cpu.regs[2] & 0xFFFFFFFF, 0xFFFFFFFF)


H_AT = 0x8000CA00
PLAYER = 0x800BE648  # 엔티티 0 — 대리인은 플레이어만 다룬다
MAPBASE = 0x80300000  # 시험용 맵 칸 배열
STRIDE = 100


def make_h(base=5, solid=(), cur=5, flag=1, pos=(10, 10), d=(1, 0), bounds=(0, 80, 0, 70), ent=PLAYER, q=0x22):
    """지형 높이 대리인(`H_SRC`) — 목표 칸 기둥(기본 높이 base, 단단한 복셀 위치 solid)에서 대리인이 무엇을 돌려주고 엔티티 높이를 어떻게 두나."""
    prog = {}
    w, _ = E.asm(D.H_SRC, H_AT)
    for i, wd in enumerate(w):
        prog[H_AT + 4 * i] = wd
    qq, _ = E.asm(f"ori v0,zero,{q:#x}\njr ra\nnop", HQ)
    for i, wd in enumerate(qq):
        prog[HQ + 4 * i] = wd
    cpu = Cpu(prog)
    cpu.regs[31] = RA_END
    cpu.regs[29] = 0x801FF000
    cpu.regs[4] = ent
    cpu.regs[5] = d[0] & 0xFFFFFFFF
    cpu.regs[6] = d[1] & 0xFFFFFFFF
    cpu.w16(ent + 6, pos[0])
    cpu.w16(ent + 8, pos[1])
    cpu.w16(ent + 0xA, cur)
    cpu.w32(0x8000844C, flag)
    xmin, xmax, ymin, ymax = bounds
    cpu.w16(B + 0x65D8, xmin)
    cpu.w16(B + 0x65F4, xmax)
    cpu.w16(B + 0x6602, ymin)
    cpu.w16(B + 0x65A0, ymax)
    cpu.w32(B - 0x2BE8, MAPBASE)
    cpu.w16(0x801E0000 + 0x5D18, STRIDE)
    tx, ty = pos[0] + d[0], pos[1] + d[1]
    cpu.w16(MAPBASE + tx * 2 + ty * STRIDE * 2, base)
    mask = 0
    for i in solid:
        mask |= 2 << (2 * i)
    cpu.w32(0x801E0000 - 0x5478 + tx * 320 + ty * 4, mask)
    cpu.run(H_AT)
    return cpu.regs[2] & 0xFFFF, cpu.r16(ent + 0xA)


class TestHeightProxy(unittest.TestCase):
    def test_top_of_grounded_run(self):
        # 바닥(0번)에서 이어진 단단한 복셀 0~3 → 맨 위 번호 3 → 기본 5 + 3 = 8. 한 번에 올라간다(계단식 X).
        self.assertEqual(make_h(base=5, solid=(0, 1, 2, 3)), (8, 8))

    def test_canopy_is_passed_under(self):
        # 🔴 12-01 마스터: 바닥 위 허공 + 그 위 복셀(캐노피·아치)은 오르지 않고 아래로 통과 — 바닥에서 이어진 덩어리만 오른다
        self.assertEqual(make_h(base=5, solid=(0, 2, 3)), (5, 5))
        self.assertEqual(make_h(base=5, solid=(1, 3)), (5, 5))

    def test_roof_walk_when_standing_on_it(self):
        # 지붕 위(현재 높이가 지붕 덩어리 안·위)에서 지붕 안쪽(바닥 위 허공 + 지붕) 칸으로 걸어도 지붕 높이를 유지
        self.assertEqual(make_h(base=5, solid=(0, 3, 4), cur=8), (9, 9))
        self.assertEqual(make_h(base=5, solid=(0, 3, 4), cur=5), (5, 5), "바닥에서 접근하면 아래로 통과")

    def test_flat_ground_is_base(self):
        self.assertEqual(make_h(base=5, solid=()), (5, 5))

    def test_goes_down_at_once(self):
        self.assertEqual(make_h(base=2, solid=(), cur=9), (2, 2))

    def test_other_entities_untouched(self):
        # 다른 엔티티(NPC)는 원판 판정 그대로 — 높이도 안 건드린다
        self.assertEqual(make_h(base=5, solid=(2,), ent=0x801E0100, q=0x22, cur=5), (0x22, 5))

    def test_off_is_raw(self):
        self.assertEqual(make_h(flag=0, q=0xFFFF), (0xFFFF, 5))
        self.assertEqual(make_h(flag=0, q=9), (9, 5))

    def test_outside_map_still_blocked(self):
        self.assertEqual(make_h(pos=(79, 10), d=(1, 0), q=0xFFFF)[0], 0xFFFF, "맵 밖은 그대로 막힘")


if __name__ == "__main__":
    unittest.main()
