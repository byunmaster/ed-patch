"""디버그 벽 통과 대리인 셋(`WALL_SRC`·`H_SRC`·`CHK_SRC`) — 원판이 허용한 걸음은 원판 값 그대로, 막힌 걸음만 억지로 통과, 맵 밖·누르지 않은 방향은 걸음 전에 거부. 원본 없이 해석기로 돈다."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import debug_menu as D
import engine_patch as E
from mips_cpu import RA_END, Cpu

H_AT = D.H_STUB
HQ = 0x80035904  # 지형 높이 조회(원판) — 시험에서는 「바닥 높이 floor 하나」를 흉내 낸다
ENT = 0x800BE648  # 주인공(개체 0)
TBL = 0x800B45C4  # 방향표(dx, dy)
B = 0x801D0000
GATE, PRESS, BYPASS, AIR, FRONT = 0x8000844C, 0x80008420, 0x80008421, 0x80008422, 0x80008423
DIRS = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]
NOFLOOR = 0xFFFF


def _put(prog, src, at):
    w, _ = E.asm(src, at)
    for i, wd in enumerate(w):
        prog[at + 4 * i] = wd


def _mock_floors(floors):
    """원판 조회 흉내 — 시작 높이(개체 +0xA)+1 에서 아래 여섯 층 안의 가장 높은 바닥, 없으면 0xFFFF."""
    body = "".join(
        f""" addiu t2,t0,{-f}
 sltiu t1,t2,7
 bne t1,zero,hit{f}
 nop
"""
        for f in sorted(floors, reverse=True)
    )
    hits = "".join(f"hit{f}:\n ori v0,zero,{f}\n jr ra\n nop\n" for f in sorted(floors, reverse=True))
    return f" lhu t0,0xa(a0)\n nop\n addiu t0,t0,1\n{body} ori v0,zero,0xffff\n jr ra\n nop\n{hits}"


def _mock_query(floor):
    """시작 높이(개체 +0xA)+1 에서 아래 여섯 층 안에 floor 가 있으면 floor, 아니면 0xFFFF."""
    if floor == NOFLOOR:
        return "ori v0,zero,0xffff\njr ra\nnop"
    return f"""
 lhu t0,0xa(a0)
 nop
 addiu t0,t0,1
 addiu t0,t0,{-floor}
 sltiu t1,t0,6
 bne t1,zero,ok
 nop
 ori v0,zero,0xffff
 jr ra
 nop
ok:
 ori v0,zero,{floor}
 jr ra
 nop
"""


ARR = (
    0x80310000  # 시험용 칸 배열(기본 높이, 줄 간격 128칸) — 복셀 표는 비워 두어 땅 높이 = 기본 높이
)


def run_h(
    floor, z=5, pos=(10, 10), d=(1, 0), press=2, gate=1, ent=ENT, bounds=(0, 80, 0, 70), ground=None, vox=None
):
    """floor = 원판 조회 흉내의 답 · ground = {(x, y): 땅 높이} (억지 걸음이 읽는 칸)."""
    prog = {}
    _put(prog, D.H_SRC, H_AT)
    _put(prog, D.TOP_SRC, D.TOP_STUB)
    _put(prog, _mock_query(floor), HQ)
    cpu = Cpu(prog)
    cpu.w32(B - 0x2BE8, ARR)
    cpu.w16(0x801E5D18, 128)
    for (gx, gy), h in (ground or {}).items():
        cpu.w16(ARR + 2 * gx + 2 * gy * 128, h)
        cpu.w32(0x801E0000 - 0x5478 + gx * 320 + gy * 4, 3)  # 복셀 열: 맨 아래 칸만 단단함 = 바닥 높이 h
    for (gx, gy), v in (vox or {}).items():
        cpu.w32(0x801E0000 - 0x5478 + gx * 320 + gy * 4, v)
    cpu.regs[31] = RA_END
    cpu.regs[29] = 0x801FF000
    cpu.regs[4], cpu.regs[5], cpu.regs[6], cpu.regs[7] = (
        ent,
        d[0] & 0xFFFFFFFF,
        d[1] & 0xFFFFFFFF,
        0,
    )
    cpu.w16(ent + 6, pos[0])
    cpu.w16(ent + 8, pos[1])
    cpu.w16(ent + 0xA, z)
    cpu.w32(GATE, gate)
    cpu.w32(PRESS, press)
    for k, (dx, dy) in enumerate(DIRS):
        cpu.w16(TBL + 4 * k, dx & 0xFFFF)
        cpu.w16(TBL + 4 * k + 2, dy & 0xFFFF)
    for off, v in zip((0x65D8, 0x65F4, 0x6602, 0x65A0), bounds, strict=True):
        cpu.w16(B + off, v)
    cpu.run(H_AT)
    return cpu


def ret(cpu):
    return cpu.regs[2] & 0xFFFF


class TestHeight(unittest.TestCase):
    def test_original_step_untouched(self):
        """원판이 허용하는 한 층 이내 걸음(단차 −1~+1)은 원판 값 그대로 — 계단·비탈은 끔과 같은 걸음."""
        for floor in (4, 5, 6):
            cpu = run_h(floor)
            self.assertEqual(ret(cpu), floor)
            self.assertEqual(cpu.r8(BYPASS), 0)
            self.assertEqual(cpu.r8(AIR), 0)

    def test_accepted_big_descent_uses_screen_pick(self):
        """원판이 허용해도 두 층 이상 내려가는 걸음은 「도착 화면 칸(x+dx, y+dy)에 그려진 바닥」으로 — 줄(y)은 그대로 두고 높이만 바로 쓴다. 화면 자리는 줄이 정하므로 낙하·화면 튐·카메라 이동이 없다(IV 의 「높이 바로 쓰기」)."""
        cpu = run_h(1, z=5, pos=(10, 10), ground={(11, 10): 1})
        self.assertEqual((ret(cpu), cpu.r16(ENT + 0xA), cpu.r16(ENT + 8)), (1, 1, 10))
        cpu = run_h(1, z=5, pos=(10, 10))
        self.assertEqual((ret(cpu), cpu.r8(AIR)), (5, 2), "그 화면 자리에 바닥이 없으면 지금 높이 그대로(맨 앞)")

    def test_gate_off_or_other_entity_is_original(self):
        self.assertEqual(ret(run_h(20, gate=0)), 0xFFFF)
        self.assertEqual(ret(run_h(20, ent=ENT + 100)), 0xFFFF)

    def test_blocked_step_takes_floor_drawn_at_screen_spot(self):
        """막힌 걸음 = 도착 화면 칸(x+dx, y+dy)에 그려진 바닥의 높이 — 줄은 안 바꾸고 높이만 그 걸음에서 바로 쓴다."""
        cpu = run_h(NOFLOOR, pos=(10, 30), ground={(11, 30): 20})
        self.assertEqual(ret(cpu), 20)
        self.assertEqual(cpu.r8(BYPASS), 1, "단차 검사 건너뜀 표지")
        self.assertEqual(cpu.r8(AIR), 0, "바닥에 선 걸음은 원판 그리기 순서")
        self.assertEqual((cpu.r16(ENT + 0xA), cpu.r16(ENT + 8)), (20, 30))

    def test_topmost_floor_at_screen_spot_wins(self):
        """같은 화면 자리에 바닥이 겹치면 맨 위(= 화면에서 보이는 앞쪽) 것."""
        cpu = run_h(NOFLOOR, pos=(10, 30), ground={(11, 30): 8})
        cpu2 = run_h(NOFLOOR, pos=(10, 30), ground={(11, 30): 8}, vox={(11, 30): 3 | (3 << 24)})
        self.assertEqual((ret(cpu), ret(cpu2)), (8, 20), "복셀 열에 바닥이 둘(0칸·12칸)이면 위쪽")

    def test_no_floor_keeps_height_in_air(self):
        cpu = run_h(NOFLOOR)
        self.assertEqual(ret(cpu), 5)
        self.assertEqual(cpu.r8(AIR), 2, "바닥 없는 화면 자리 = 지금 높이 그대로 · 맨 앞 그리기(값 2 — 멈춘 뒤 땅 훑기는 안 켠다)")

    def test_edges_rejected_before_step(self):
        self.assertEqual(ret(run_h(NOFLOOR, pos=(79, 10))), 0xFFFF, "오른쪽 끝")
        self.assertEqual(
            ret(run_h(NOFLOOR, pos=(78, 10))), 0xFFFF, "오른쪽 끝 칸은 억지 걸음 금지(반쯤 걸침)"
        )
        self.assertEqual(ret(run_h(NOFLOOR, pos=(77, 10))), 5)
        self.assertEqual(ret(run_h(NOFLOOR, pos=(0, 10), d=(-1, 0), press=6)), 0xFFFF, "왼쪽 끝")
        self.assertEqual(
            ret(run_h(NOFLOOR, pos=(10, 2), d=(0, -1), press=0)),
            0xFFFF,
            "위 두 줄은 억지 걸음 금지",
        )
        self.assertEqual(ret(run_h(NOFLOOR, pos=(10, 69), d=(0, 1), press=4)), 0xFFFF, "아래 끝")

    def test_lower_ground_taken(self):
        cpu = run_h(NOFLOOR, z=12, pos=(10, 30), ground={(11, 30): 2})
        self.assertEqual(ret(cpu), 2, "그 화면 자리의 바닥이 낮으면 내려선다")

    def test_slide_without_pressed_component_rejected(self):
        self.assertEqual(
            ret(run_h(NOFLOOR, d=(0, 1), press=2)),
            0xFFFF,
            "오른쪽을 눌렀는데 아래로 미끄러지는 걸음",
        )
        self.assertEqual(ret(run_h(NOFLOOR, d=(1, 0), press=3)), 5, "대각선의 한 성분은 허용")


class TestChk(unittest.TestCase):
    def _run(self, bypass):
        prog = {}
        _put(prog, D.CHK_SRC, D.CHK_STUB)
        _put(prog, "ori v1,zero,1\njr ra\nnop", 0x80036BB8)  # 통과 갈래
        _put(prog, "ori v1,zero,2\njr ra\nnop", 0x80036B84)  # 원판 단차 검사
        cpu = Cpu(prog)
        cpu.regs[31] = RA_END
        cpu.regs[30] = 0x801F0000
        cpu.w16(0x801F0016, 9)
        cpu.w32(PRESS, bypass << 8)
        cpu.run(D.CHK_STUB)
        return cpu

    def test_forced_step_skips_gap_check_once(self):
        cpu = self._run(1)
        self.assertEqual(cpu.regs[3], 1)
        self.assertEqual(cpu.r8(BYPASS), 0, "표지는 한 번 쓰고 지운다")

    def test_normal_step_keeps_original_check(self):
        cpu = self._run(0)
        self.assertEqual((cpu.regs[3], cpu.regs[2]), (2, 9))


class TestNpc(unittest.TestCase):
    def _run(self, forced, gate=1, dz=7):
        prog = {}
        _put(prog, D.NPC_SRC, D.NPC_STUB)
        _put(prog, "ori v1,zero,1\njr ra\nnop", 0x80036E64)  # 막음 갈래
        _put(prog, "ori v1,zero,2\njr ra\nnop", 0x80036E44)  # 원판 높이 차 판정
        cpu = Cpu(prog)
        cpu.regs[31] = RA_END
        cpu.regs[30] = 0x801F0000
        cpu.w16(0x801F0022, dz)
        cpu.w32(GATE, gate | (forced << 16))
        cpu.run(D.NPC_STUB)
        return cpu

    def test_hero_step_always_blocked(self):
        """켬의 주인공 걸음은 강제든 원판 허용이든 NPC 칸을 못 밟는다(12-06)."""
        self.assertEqual(self._run(1).regs[3], 1)
        self.assertEqual(self._run(0).regs[3], 1)

    def test_other_entities_original(self):
        cpu = self._run(1, gate=0)
        self.assertEqual((cpu.regs[3], cpu.regs[2]), (2, 7))


class TestRow(unittest.TestCase):
    def _run(self, forced, gate=1, row=20, other=(20, 2), h=6):
        prog = {}
        _put(prog, D.ROW_SRC, D.ROW_STUB)
        _put(prog, "ori v1,zero,1\njr ra\nnop", 0x80036D2C)  # 같은 줄 — 가로·칸 판정으로
        _put(prog, "ori v1,zero,2\njr ra\nnop", 0x80036E80)  # 다른 줄 — 다음 개체
        cpu = Cpu(prog)
        cpu.regs[31] = RA_END
        cpu.regs[30] = 0x801F0000
        npc = ENT + 200
        cpu.regs[4] = npc
        cpu.w16(npc + 8, other[0])
        cpu.w16(npc + 0xA, other[1])
        cpu.w16(0x801F001A, row)
        cpu.w16(0x801F001C, h)
        cpu.w32(GATE, gate | (forced << 16))
        cpu.run(D.ROW_STUB)
        return cpu.regs[3]

    def test_hero_step_also_compares_screen_rows(self):
        self.assertEqual(self._run(1), 1, "화면 줄이 같으면 높이가 달라도 맞닿음")
        self.assertEqual(self._run(1, row=16), 1, "원판 줄도 그대로")
        self.assertEqual(self._run(1, row=24), 2)
        self.assertEqual(self._run(0), 1, "원판 허용 걸음도 같은 판정")

    def test_other_entities_original(self):
        self.assertEqual(self._run(1, gate=0), 2, "원판: 줄 + (개체 높이 − 걸음 높이)")
        self.assertEqual(self._run(0, gate=0, row=16), 1)



class TestWall(unittest.TestCase):
    def _run(self, wall_on=1, ent=ENT, result=0, air=1, pos=(10, 10)):
        at = 0x80008100
        prog = {}
        _put(prog, D.WALL_SRC, at)
        _put(prog, "jr ra\nnop", D.SAFE_STUB)
        _put(prog, "jr ra\nnop", D.SNAP_STUB)
        # 원판 판정 흉내: 불리는 동안의 표지를 0x80008428 에 남기고 result 를 돌려준다
        _put(
            prog,
            f"lui t0,0x8001\nlbu t1,-0x7bb4(t0)\nnop\nsb t1,-0x7bd8(t0)\naddiu v0,zero,{result}\njr ra\nnop",
            D.WALL_FN,
        )
        cpu = Cpu(prog)
        cpu.regs[31] = RA_END
        cpu.regs[29] = 0x801FF000
        cpu.regs[30] = 0x801F0000
        cpu.w32(0x801F0038, ent)
        cpu.w16(0x801F0020, 6)
        cpu.w32(D.WALL, wall_on)
        cpu.w32(PRESS, air << 16)
        cpu.w16(ent + 6, pos[0] & 0xFFFF)
        cpu.w16(ent + 8, pos[1] & 0xFFFF)
        for off, v in zip((0x65D8, 0x65F4, 0x6602, 0x65A0), (0, 64, 0, 80), strict=True):
            cpu.w16(B + off, v)
        cpu.run(at)
        return cpu

    def test_gate_only_for_hero_with_wall_on(self):
        self.assertEqual(self._run().r8(0x80008428), 1)
        self.assertEqual(self._run(wall_on=0).r8(0x80008428), 0)
        self.assertEqual(self._run(ent=ENT + 100).r8(0x80008428), 0, "이벤트·NPC 걸음은 원판")
        self.assertEqual(self._run(wall_on=2).r8(0x80008428), 0, "고속만 켬")

    def test_pressed_direction_recorded(self):
        self.assertEqual(self._run().r8(PRESS), 6)

    def test_front_latched_only_on_accepted_step(self):
        self.assertEqual(self._run(result=0, air=1).r8(FRONT), 1)
        self.assertEqual(
            self._run(result=-1, air=1).r8(FRONT), 0, "거부된 걸음은 그리기 상태를 안 바꾼다"
        )


class TestPad(unittest.TestCase):
    """조작 중 매 프레임 도는 방향키 처리에 끼운 보정(`PAD_SRC`) — 맵 한계 밖에 서 있으면 한계 안으로 옮기고 맨 앞에 그린다."""

    def _run(self, pos, wall_on=1, ent=ENT, z=5, land=0, floors=()):
        prog = {}
        _put(prog, D.PAD_SRC, D.PAD_STUB)
        _put(prog, _mock_floors(floors), 0x80035904)
        _put(prog, "jr ra\nnop", D.PAD_SITE + 8)
        cpu = Cpu(prog)
        cpu.regs[31] = RA_END
        cpu.regs[30] = 0x801F0000
        cpu.w32(0x801F0038, ent)
        cpu.w32(D.WALL, wall_on)
        cpu.w32(PRESS, 0)
        cpu.w32(B + 0x6DA8, 0x1234)
        cpu.w16(ent + 6, pos[0] & 0xFFFF)
        cpu.w16(ent + 8, pos[1] & 0xFFFF)
        cpu.w16(ent + 0xA, z)
        cpu.w32(PRESS + 4, land)
        cpu.w32(PRESS, land << 24)  # 맨 앞 그리기 표지(0x8423) — 억지 걸음 뒤면 켜져 있다
        for off, v in zip((0x65D8, 0x65F4, 0x6602, 0x65A0), (0, 64, 0, 80), strict=True):
            cpu.w16(B + off, v)
        arr = 0x80310000  # 칸 배열(기본 높이) — 줄 간격 128칸
        cpu.w32(B - 0x2BE8, arr)
        cpu.w16(0x801E5D18, 128)
        cpu.run(D.PAD_STUB)
        return cpu, (cpu.r16(ent + 6), cpu.r16(ent + 8))

    def test_outside_pulled_in(self):
        cpu, p = self._run((100, 79))
        self.assertEqual(p, (62, 79), "오른쪽 밖 → 화면에 온전히 보이는 칸(한계 −2)")
        self.assertEqual(cpu.r8(FRONT), 1)
        self.assertEqual(cpu.regs[3], 0x1234, "원래 하던 패드 읽기는 그대로")
        self.assertEqual(self._run((10, 90))[1], (10, 79))

    def test_inside_untouched(self):
        for pos in ((10, 0), (63, 79), (0, 40)):
            cpu, p = self._run(pos)
            self.assertEqual(p, pos, "한계 안(맨 윗줄 출구·오른쪽 끝 칸 포함)은 그대로")
            self.assertEqual(cpu.r8(FRONT), 0)

    def test_off_or_other_entity_untouched(self):
        self.assertEqual(self._run((100, 79), wall_on=0)[1], (100, 79))
        self.assertEqual(self._run((100, 79), wall_on=2)[1], (100, 79))
        self.assertEqual(self._run((100, 79), ent=ENT + 100)[1], (100, 79))

    def test_forced_step_stands_on_top_floor(self):
        """억지 걸음 뒤 첫 조작 프레임: 원판 조회로 그 칸의 가장 위 바닥을 찾아 몸도 올라선다(마스터 12-06 「그림자만 올라가지 말고 캐릭터도」) — 6칸 창 없음, 줄 y+z 불변."""
        cpu, p = self._run((10, 10), z=12, land=1, floors=[8])
        self.assertEqual((cpu.r16(ENT + 0xA), p[1]), (8, 14), "뜬 높이 12 → 땅 8")
        self.assertEqual(cpu.r8(FRONT), 0, "땅에 올라서면 원판 그리기 순서로 돌아온다(마스터 12-07 「아래층인데 망루 그림 앞으로 보임」)")
        self.assertEqual(cpu.r8(PRESS + 4), 0, "내려서기는 한 번")
        cpu, p = self._run((10, 10), z=30, land=1, floors=[8])
        self.assertEqual(cpu.r16(ENT + 0xA), 8, "6칸 창 밖(22칸 아래)도 돌아온다")
        cpu, p = self._run((10, 10), z=5, land=1, floors=[9])
        self.assertEqual((cpu.r16(ENT + 0xA), p[1]), (9, 12), "절벽·벽 속이면 꼭대기로 몸도 올라서고(줄 6), 같은 높이 바닥이 이어지는 동안 화면 아래쪽 끝(절벽 끝)으로 최대 6줄 내려 선다 — 흉내 조회는 줄을 안 가려 6줄 다 간다(마스터 12-07 「절벽 끝이 아니라 저 위치」)")
        cpu, _ = self._run((10, 10), z=12, land=0, floors=[8])
        self.assertEqual(cpu.r16(ENT + 0xA), 12, "원판이 허용한 걸음 뒤는 손대지 않는다")

    def test_two_floors_upper_wins(self):
        cpu, _ = self._run((10, 10), z=6, land=1, floors=[8, 4])
        self.assertEqual(cpu.r16(ENT + 0xA), 8, "높이 둘이면 위쪽")

    def test_three_floors_nearest_above_wins(self):
        cpu, _ = self._run((10, 10), z=6, land=1, floors=[40, 12, 3])
        self.assertEqual(cpu.r16(ENT + 0xA), 12, "억지 걸음 뒤엔 지금 높이에서 가장 가까운 위쪽 바닥 — 화면에서 멀리 튀지 않는다")

    def test_front_mark_three_does_not_resnap(self):
        cpu, _ = self._run((10, 10), z=6, land=3, floors=[12])
        self.assertEqual(cpu.r16(ENT + 0xA), 6, "순간 착지 표지(3)는 땅 훑기를 켜지 않는다")

    def test_void_stays(self):
        cpu, p = self._run((10, 10), z=12, land=1, floors=[])
        self.assertEqual((cpu.r16(ENT + 0xA), p[1]), (12, 10), "바닥 없는 칸 — 공중 그대로")
        self.assertEqual((cpu.r8(FRONT), cpu.r8(PRESS + 4)), (1, 1), "맨 앞 그대로·다음 프레임에 다시 찾는다")

    def test_snap_skipped_near_map_top(self):
        cpu, p = self._run((10, 2), z=3, land=1, floors=[5])
        self.assertEqual((cpu.r16(ENT + 0xA), p[1]), (3, 2), "올라서면 위 한계 +3 안으로 들어가는 칸은 그대로 — 화면에 온전히 남는다")


if __name__ == "__main__":
    unittest.main()
