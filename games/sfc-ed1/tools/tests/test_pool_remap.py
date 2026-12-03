"""인게임 슬롯 풀 확장(12-01) — 빈 타일 쌍 재배치 계획의 불변식. 원본 롬 없이 돈다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import text  # noqa: F401, I001
import hook
import tiles


class RemapPlan(unittest.TestCase):
    def test_쌍이_안_겹치고_범위_안이다(self):
        plan = tiles.remap_plan(list(range(120)), set())
        self.assertGreaterEqual(len(plan), 90)
        used: set[int] = set()
        for c, t in plan.items():
            self.assertGreaterEqual(t, 0x180, "업로드 범위(시트 타일 0~$17F) 밖이어야 한다")
            self.assertLess(t + 0x10, 1024)
            self.assertFalse({t, t + 0x10} & used, f"코드 {c:02X} 쌍이 겹친다")
            used.update((t, t + 0x10))

    def test_창_배치_타일은_피한다(self):
        lay = {tiles.REMAP_TOP_TILES[0], tiles.REMAP_TOP_TILES[1] + 0x10}
        plan = tiles.remap_plan(list(range(50)), lay)
        for t in plan.values():
            self.assertNotIn(t, lay)
            self.assertNotIn(t + 0x10, lay)

    def test_결정적이다(self):
        self.assertEqual(tiles.remap_plan(list(range(60)), set()), tiles.remap_plan(list(range(60)), set()))

    def test_표_포인터_자리_원본은_28바이트다(self):
        self.assertEqual(len(hook.TABLESEL_ORIG), 28)

    def test_화면_기준_변수는_게임이_안_쓰는_구간이다(self):
        # 12-01 전수 쓰기 감시(snes9x, 원판 JP, 장면 목록은 proof-1201-live-relocate/README): WRAM `$7E:F3B0~$FFFF` 는 한 번도 안 쓰였다(상점 안에서 `$F080~$F3AF` 를 쓴다 — `$4F00`→`$F100`→`$F200`→`$F800` 으로 세 번 옮겼다). 옛 `$4EB3~$5109` 는 맵 디코드가 쓴다(검은 띠).
        for a in (hook.LIVE_BASE, hook.LIVE_TMP, hook.LIVE_CUR, hook.LIVE_T, hook.LIVE_T2, hook.INVAL_D, hook.INVAL_E, hook.INVAL_V):
            self.assertTrue(0x7EF3B0 <= a <= 0x7EFFFF, hex(a))


if __name__ == "__main__":
    unittest.main()
